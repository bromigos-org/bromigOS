// node --test tools/pkgs-oidc/: the exchange (worker.js) and the workflows' action
// (.github/actions/pkgs-credentials) against stand-ins for GitHub and Cloudflare.
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { createServer } from "node:http";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import worker, { refuse, verify } from "./worker.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const ENV = { AUDIENCE: "pkgs.bromigos.org", REPOSITORIES: "bromigos-org/bromigOS", WORKFLOWS: "packages.yml release.yml",
              REFS: "refs/heads/main refs/tags/v*", PULL_REQUEST_WORKFLOWS: "release.yml", FORGE_ACTORS: "forge-engine forge-release", ACCOUNT_ID: "acct",
              BUCKET: "bromigos-pkgs", PARENT_ACCESS_KEY_ID: "parent", CF_API_TOKEN: "cf-secret", MAX_TTL: "10800" };
const pair = await crypto.subtle.generateKey({ name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]),
                                              hash: "SHA-256" }, true, ["sign", "verify"]);
const jwk = { ...(await crypto.subtle.exportKey("jwk", pair.publicKey)), kid: "k1" };
const enc = (o) => Buffer.from(JSON.stringify(o)).toString("base64url");

const forgePair = await crypto.subtle.generateKey({ name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]),
                                                   hash: "SHA-256" }, true, ["sign", "verify"]);
const FORGE = "https://forge.example/api/actions";
ENV.FORGE_ISSUER = FORGE;
ENV.FORGE_KEYS = JSON.stringify({ keys: [{ ...(await crypto.subtle.exportKey("jwk", forgePair.publicKey)), kid: "forge" }] });

async function jwt(overrides = {}, { kid = "k1", key = pair.privateKey } = {}) {
  const now = Math.floor(Date.now() / 1000);
  const claims = { iss: "https://token.actions.githubusercontent.com", aud: "pkgs.bromigos.org", exp: now + 300, nbf: now - 5,
                   repository: "bromigos-org/bromigOS", ref: "refs/heads/main", event_name: "push", run_id: "1",
                   workflow_ref: "bromigos-org/bromigOS/.github/workflows/packages.yml@refs/heads/main", ...overrides };
  const head = `${enc({ alg: "RS256", kid })}.${enc(claims)}`;
  const sig = await crypto.subtle.sign("RSASSA-PKCS1-v1_5", key, new TextEncoder().encode(head));
  return `${head}.${Buffer.from(sig).toString("base64url")}`;
}

const minted = [];
globalThis.fetch = async (url, init = {}) => {
  if (String(url).endsWith("/.well-known/jwks")) return Response.json({ keys: [jwk] });
  if (String(url).includes("/r2/temp-access-credentials")) {
    minted.push({ url: String(url), auth: init.headers.authorization, body: JSON.parse(init.body) });
    return Response.json({ success: true, result: { accessKeyId: "tmp-id", secretAccessKey: "tmp-secret", sessionToken: "tmp-session" } });
  }
  throw new Error(`unexpected fetch ${url}`);
};
const call = async (token, body = { ttl: 7200 }, env = ENV) =>
  worker.fetch(new Request("https://x/", { method: "POST", headers: { authorization: `Bearer ${token}` }, body: JSON.stringify(body) }), env);

test("an allowed workflow on main gets short-lived bucket credentials", async () => {
  const answer = await call(await jwt());
  assert.equal(answer.status, 200);
  const doc = await answer.json();
  assert.deepEqual([doc.access_key_id, doc.secret_access_key, doc.session_token], ["tmp-id", "tmp-secret", "tmp-session"]);
  const last = minted.at(-1);
  assert.equal(last.url, "https://api.cloudflare.com/client/v4/accounts/acct/r2/temp-access-credentials");
  assert.equal(last.auth, "Bearer cf-secret");
  assert.deepEqual(last.body, { bucket: "bromigos-pkgs", parentAccessKeyId: "parent", permission: "object-read-write", ttlSeconds: 7200 });
});

test("the lifetime is clamped to MAX_TTL", async () => {
  await call(await jwt({ ref: "refs/tags/v1.2.3", workflow_ref: "bromigos-org/bromigOS/.github/workflows/packages.yml@refs/tags/v1.2.3" }), { ttl: 999999 });
  assert.equal(minted.at(-1).body.ttlSeconds, 10800);
  const odd = "refs/tags/v1@rc1";   // an @ is allowed in a tag's name
  assert.equal((await call(await jwt({ ref: odd, workflow_ref: `bromigos-org/bromigOS/.github/workflows/packages.yml@${odd}` }))).status, 200);
});

test("other repositories, workflows, refs and audiences are refused", async () => {
  for (const [claims, status] of [
    [{ repository: "someone/fork", workflow_ref: "someone/fork/.github/workflows/packages.yml@refs/heads/main" }, 403],
    [{ workflow_ref: "bromigos-org/bromigOS/.github/workflows/evil.yml@refs/heads/main" }, 403],
    [{ ref: "refs/heads/feature" }, 403],
    [{ event_name: "pull_request", base_ref: "main", ref: "refs/pull/5/merge" }, 403],   // packages.yml isn't a PR workflow
    [{ aud: "sts.amazonaws.com" }, 401],
    [{ exp: Math.floor(Date.now() / 1000) - 10 }, 401],
  ]) {
    const before = minted.length;
    assert.equal((await call(await jwt(claims))).status, status, JSON.stringify(claims));
    assert.equal(minted.length, before);
  }
});

test("a pull request publishes only from release.yml and only once merged into main", async () => {
  const claims = (change = {}) => {
    const ref = change.ref || "refs/heads/main", file = change.file || "release.yml";
    return { repository: "bromigos-org/bromigOS", event_name: "pull_request", base_ref: "main", head_ref: "release/v1.2.3", ref,
             workflow_ref: `bromigos-org/bromigOS/.github/workflows/${file}@${ref}`, ...change };
  };
  assert.equal(refuse(claims(), ENV), "");   // GitHub's ref for a merged one is the branch it was merged into
  assert.equal((await call(await jwt(claims()))).status, 200);
  for (const change of [
    { ref: "refs/pull/9/merge" },                                 // open, or closed without a merge
    { ref: "refs/heads/release/v1.2.3", base_ref: "release/v1.2.3" },   // merged into another branch
    { ref: "refs/tags/v1.2.3" },
    { base_ref: "next" },
    { file: "packages.yml" },
    { event_name: "pull_request_target" },                        // main's ref, nothing merged
    { event_name: "pull_request_review" },
    { event_name: "push" },                                       // a push has no base
    { event_name: undefined, base_ref: undefined },
    { workflow_ref: "bromigos-org/bromigOS/.github/workflows/release.yml@refs/pull/9/merge" },
  ]) {
    const before = minted.length;
    assert.equal((await call(await jwt(claims(change)))).status, 403, JSON.stringify(change));
    assert.equal(minted.length, before);
  }
});

/** A token as Forgejo 15 makes it: empty base_ref and head_ref, the actor, .forgejo's workflow. */
const forged = (change = {}, by = { kid: "forge", key: forgePair.privateKey }) => {
  const ref = change.ref || "refs/heads/main", file = change.file || "packages.yml";
  return jwt({ iss: FORGE, ref, event_name: "push", actor: "forge-queue", base_ref: "", head_ref: "",
               workflow_ref: `bromigos-org/bromigOS/.forgejo/workflows/${file}@${ref}`, ...change }, by);
};

test("the forge: a push to main or of a version tag, and a dispatch by a named account", async () => {
  for (const change of [
    {},
    { ref: "refs/tags/v1.2.3", actor: "forge-release" },
    { event_name: "workflow_dispatch", actor: "forge-engine", file: "release.yml" },
    { workflow_ref: "bromigos-org/bromigOS/.github/workflows/packages.yml@refs/heads/main" },
  ]) assert.equal((await call(await forged(change))).status, 200, JSON.stringify(change));
});

test("the forge: everything else is refused", async () => {
  for (const [change, status] of [
    [{ event_name: "workflow_dispatch", actor: "forgejo-actions" }, 403],   // a job's own token started it, a pull request's perhaps
    [{ event_name: "workflow_dispatch", actor: "ghost-builder" }, 403],
    [{ event_name: "workflow_dispatch", actor: undefined }, 403],
    [{ event_name: "workflow_dispatch", actor: "" }, 403],
    [{ event_name: "pull_request", base_ref: "main", head_ref: "release/v1.2.3", file: "release.yml" }, 403],   // GitHub's way for a merged one
    [{ event_name: "pull_request_target", base_ref: "main", head_ref: "x" }, 403],
    [{ event_name: "push", head_ref: "x" }, 403],
    [{ ref: "refs/tags/v1.2.3", actor: "ghost-builder" }, 403],   // its commit may be on no branch of ours
    [{ ref: "refs/tags/v1.2.3", actor: undefined }, 403],
    [{ event_name: "workflow_call", actor: "forge-engine" }, 403],
    [{ event_name: undefined, actor: "forge-engine" }, 403],
    [{ ref: "refs/heads/x" }, 403],
    [{ ref: "refs/tags/x1" }, 403],
    [{ file: "evil.yml" }, 403],
    [{ repository: "bromigos-org/other", workflow_ref: "bromigos-org/other/.forgejo/workflows/packages.yml@refs/heads/main" }, 403],
    [{ aud: "previews" }, 401],
    [{ iss: "https://other.example/api/actions" }, 401],
  ]) {
    const before = minted.length;
    assert.equal((await call(await forged(change))).status, status, JSON.stringify(change));
    assert.equal(minted.length, before);
  }
});

test("neither issuer signs for the other, and .forgejo counts on the forge alone", async () => {
  assert.equal((await call(await forged({ iss: "https://token.actions.githubusercontent.com" }))).status, 401);
  assert.equal((await call(await forged({}, { kid: "k1", key: pair.privateKey }))).status, 401);
  // The same key id at both: each token is held to its own issuer's key.
  const same = { ...ENV, FORGE_KEYS: ENV.FORGE_KEYS.replace('"kid":"forge"', '"kid":"k1"') };
  assert.notEqual(same.FORGE_KEYS, ENV.FORGE_KEYS);
  assert.equal((await call(await forged({}, { kid: "k1", key: forgePair.privateKey }), undefined, same)).status, 200);
  assert.equal((await call(await jwt(), undefined, same)).status, 200);
  assert.equal((await call(await forged({}, { kid: "k1", key: pair.privateKey }), undefined, same)).status, 401);
  assert.equal((await call(await jwt({}, { kid: "k1", key: forgePair.privateKey }), undefined, same)).status, 401);
  assert.equal((await call(await jwt({ workflow_ref: "bromigos-org/bromigOS/.forgejo/workflows/packages.yml@refs/heads/main" }))).status, 403);
});

test("without a forge in its settings the exchange knows GitHub only", async () => {
  for (const change of [{ FORGE_ISSUER: undefined }, { FORGE_ISSUER: "" }, { FORGE_KEYS: undefined }])
    assert.equal((await call(await forged(), undefined, { ...ENV, ...change })).status, 401, JSON.stringify(change));
  assert.equal((await call(await jwt(), undefined, { ...ENV, FORGE_ISSUER: undefined, FORGE_KEYS: undefined })).status, 200);
  // GitHub's own address as the forge's changes nothing for GitHub's tokens
  assert.equal((await call(await jwt({ event_name: "workflow_dispatch" }), undefined, { ...ENV, FORGE_ISSUER: "https://token.actions.githubusercontent.com" })).status, 200);
});

test("a token signed by another key is refused", async () => {
  const other = await crypto.subtle.generateKey({ name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]),
                                                 hash: "SHA-256" }, true, ["sign", "verify"]);
  const [head, body] = (await jwt()).split(".");
  const sig = await crypto.subtle.sign("RSASSA-PKCS1-v1_5", other.privateKey, new TextEncoder().encode(`${head}.${body}`));
  await assert.rejects(verify(`${head}.${body}.${Buffer.from(sig).toString("base64url")}`, "pkgs.bromigos.org", ENV), /bad signature/);
});

// ── the action ───────────────────────────────────────────────────────────────────────────
function action(env) {
  return new Promise((resolve) => execFile(process.execPath, [join(HERE, "../../.github/actions/pkgs-credentials/index.js")],
    { env: { PATH: process.env.PATH, ...env } }, (error, stdout) => resolve({ code: error ? error.code : 0, stdout })));
}

test("the action falls back to the stored key when no exchange is set", async () => {
  const dir = mkdtempSync(join(tmpdir(), "pkgs-")), file = join(dir, "env");
  writeFileSync(file, "");
  const run = await action({ GITHUB_ENV: file });
  assert.equal(run.code, 0);
  assert.match(run.stdout, /Fallback: the stored PKGS_PUBLIC_\* key is used/);
  assert.equal(readFileSync(file, "utf8"), "");
});

test("the action trades the OIDC token and exports masked credentials", async () => {
  const seen = {};
  const server = createServer((req, res) => {
    let body = "";
    req.on("data", (c) => { body += c; });
    req.on("end", () => {
      if (req.url.startsWith("/token")) {
        seen.audience = new URL(req.url, "http://x").searchParams.get("audience");
        seen.requestAuth = req.headers.authorization;
        return res.end(JSON.stringify({ value: "github-jwt" }));
      }
      seen.exchangeAuth = req.headers.authorization;
      seen.body = JSON.parse(body);
      res.end(JSON.stringify({ access_key_id: "AK", secret_access_key: "SK", session_token: "ST", expires_at: "later" }));
    });
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}`;
  const dir = mkdtempSync(join(tmpdir(), "pkgs-")), file = join(dir, "env");
  writeFileSync(file, "");
  // the action refuses a plain-http exchange; the stand-in is reached through a test-only https alias below
  const refused = await action({ GITHUB_ENV: file, INPUT_EXCHANGE_URL: `${base}/exchange`, ACTIONS_ID_TOKEN_REQUEST_URL: `${base}/token?x=1`,
                                 ACTIONS_ID_TOKEN_REQUEST_TOKEN: "req" });
  assert.equal(refused.code, 1);
  assert.match(refused.stdout, /must be an https/);
  const run = await new Promise((resolve) => execFile(process.execPath, ["--import", "data:text/javascript," + encodeURIComponent(
    `const f = globalThis.fetch; globalThis.fetch = (u, o) => f(String(u).replace("https://exchange.test", "${base}"), o);`),
    join(HERE, "../../.github/actions/pkgs-credentials/index.js")],
    { env: { PATH: process.env.PATH, GITHUB_ENV: file, INPUT_EXCHANGE_URL: "https://exchange.test/exchange", INPUT_TTL: "5400",
             ACTIONS_ID_TOKEN_REQUEST_URL: `${base}/token?x=1`, ACTIONS_ID_TOKEN_REQUEST_TOKEN: "req" } },
    (error, stdout) => resolve({ code: error ? error.code : 0, stdout })));
  server.close();
  assert.equal(run.code, 0, run.stdout);
  assert.deepEqual(seen, { audience: "pkgs.bromigos.org", requestAuth: "Bearer req", exchangeAuth: "Bearer github-jwt", body: { ttl: 5400 } });
  for (const secret of ["github-jwt", "AK", "SK", "ST"]) assert.match(run.stdout, new RegExp(`::add-mask::${secret}`));
  assert.equal(readFileSync(file, "utf8"), "PKGS_PUBLIC_ACCESS_KEY_ID=AK\nPKGS_PUBLIC_SECRET_ACCESS_KEY=SK\nPKGS_PUBLIC_SESSION_TOKEN=ST\nPKGS_PUBLIC_CREDENTIALS=oidc\n");
});

test("the action fails without id-token permission instead of falling back", async () => {
  const run = await action({ GITHUB_ENV: "/dev/null", INPUT_EXCHANGE_URL: "https://exchange.test/" });
  assert.equal(run.code, 1);
  assert.match(run.stdout, /id-token: write/);
});
