// The publish-credentials exchange for pkgs.bromigos.org (docs/public.md, "Short-lived publish
// credentials"). A Cloudflare Worker: a release workflow POSTs its job's OIDC token; when the
// token is GitHub's or the lab forge's, for this audience, from an allowed repository, workflow
// and ref, the Worker asks R2 for temporary credentials on the package bucket and returns them. The
// long-lived Cloudflare API token stays a secret of this Worker; nothing long-lived is in CI.
//
// Settings (wrangler.toml [vars], and `wrangler secret put CF_API_TOKEN`):
//   ACCOUNT_ID            the Cloudflare account that holds the bucket
//   BUCKET                the bucket (bromigos-pkgs)
//   PARENT_ACCESS_KEY_ID  the R2 API token's access key ID the temporary credentials derive from
//   CF_API_TOKEN          secret: a Cloudflare API token with R2 write on that account
//   AUDIENCE              the audience the workflows ask for (pkgs.bromigos.org)
//   REPOSITORIES          allowed repositories, space separated (bromigos-org/bromigOS)
//   WORKFLOWS             allowed workflow files, space separated (packages.yml manual.yml …)
//   REFS                  allowed refs, space separated; a trailing * matches any rest
//                         (refs/heads/main refs/tags/v*)
//   PULL_REQUEST_WORKFLOWS  workflow files that may publish from a pull_request event, once that
//                         pull request is merged into main (release.yml: it runs when a release PR is merged)
//   FORGE_ISSUER          a private Forgejo whose jobs may publish too: its tokens' `iss`. Unset: GitHub only
//   FORGE_KEYS            that Forgejo's public signing keys, the JSON of its
//                         /api/actions/.well-known/keys: the Worker can't reach a private forge
//   FORGE_ACTORS          the accounts whose tags and workflow_dispatch count on the forge, space separated
//   MAX_TTL               the longest lifetime handed out, seconds (default 14400)

const GITHUB = "https://token.actions.githubusercontent.com";
const words = (text) => (text || "").split(/\s+/).filter(Boolean);
const matches = (value, patterns) =>
  patterns.some((p) => (p.endsWith("*") ? value.startsWith(p.slice(0, -1)) : value === p));
const b64url = (text) => Uint8Array.from(atob(text.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
const json = (body, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", "cache-control": "no-store" } });

const fromForge = (claims, env) => Boolean(env.FORGE_ISSUER) && claims.iss === env.FORGE_ISSUER && claims.iss !== GITHUB;

/** The token's claims when the issuer it names, GitHub or the forge, signed it and it is current; otherwise throws. */
export async function verify(token, audience, env = {}, now = Date.now() / 1000, fetcher = fetch) {
  const parts = token.split(".");
  if (parts.length !== 3) throw new Error("not a JWT");
  const header = JSON.parse(new TextDecoder().decode(b64url(parts[0])));
  const claims = JSON.parse(new TextDecoder().decode(b64url(parts[1])));
  if (header.alg !== "RS256" || !header.kid) throw new Error("unexpected signature algorithm");
  // Only that issuer's own keys count, so neither can sign for the other.
  if (claims.iss !== GITHUB && !fromForge(claims, env)) throw new Error("not GitHub's or the forge's token");
  const keys = fromForge(claims, env) ? JSON.parse(env.FORGE_KEYS || "{}") : await (await fetcher(`${GITHUB}/.well-known/jwks`)).json();
  const jwk = (keys.keys || []).find((k) => k.kid === header.kid);
  if (!jwk) throw new Error("unknown signing key");
  const key = await crypto.subtle.importKey("jwk", jwk, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
  const signed = new TextEncoder().encode(`${parts[0]}.${parts[1]}`);
  if (!(await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, b64url(parts[2]), signed))) throw new Error("bad signature");
  if (![].concat(claims.aud).includes(audience)) throw new Error("wrong audience");
  if (!(claims.exp > now && (claims.nbf ?? 0) <= now + 60)) throw new Error("expired");
  return claims;
}

/** Why these claims may not publish, or "" when they may.
 *
 * A pull request's event counts only after its merge into main. GitHub says so in the ref it
 * signs: refs/pull/N/merge while a pull request is open or closed unmerged, and the branch it
 * was merged into once it is merged. Only then is the workflow that runs main's own, not the
 * pull request's. pull_request_target has main's ref without any merge, so it never counts.
 *
 * On the forge no pull request's event counts, merged or not. A push to main does: main is
 * protected there. A tag counts only when one of FORGE_ACTORS made it: the token doesn't say
 * whether its commit is on main, so whoever makes tags as that account checks that first. A
 * dispatch counts only from FORGE_ACTORS too: any job of the repository,
 * a pull request's too, can start main's workflows with its own token, and with inputs of its
 * choice. Such a token differs in its actor alone. */
export function refuse(claims, env) {
  if (!words(env.REPOSITORIES).includes(claims.repository)) return `repository ${claims.repository} may not publish`;
  const workflow = String(claims.workflow_ref || "").split("@")[0];
  const forge = fromForge(claims, env);
  const folders = forge ? [".forgejo", ".github"] : [".github"];   // the forge reads .github when there is no .forgejo
  const file = folders.some((f) => workflow.startsWith(`${claims.repository}/${f}/workflows/`)) ? workflow.split("/").pop() : "";
  if (!file || !words(env.WORKFLOWS).includes(file)) return `workflow ${file || "?"} may not publish`;
  if (!matches(String(claims.ref || ""), words(env.REFS)) || claims.workflow_ref !== `${workflow}@${claims.ref}`) return `ref ${claims.ref} may not publish`;
  if (forge) {
    if (claims.base_ref || claims.head_ref) return "a pull request may not publish";
    const named = words(env.FORGE_ACTORS).includes(claims.actor);
    const pushed = claims.event_name === "push" && (named || claims.ref === "refs/heads/main");
    return pushed || (named && claims.event_name === "workflow_dispatch") ? "" : `event ${claims.event_name} of ${claims.actor} may not publish`;
  }
  if (String(claims.event_name || "pull_request").startsWith("pull_request") || claims.base_ref) {
    const merged = claims.event_name === "pull_request" && claims.base_ref === "main" && claims.ref === "refs/heads/main";
    if (!merged || !words(env.PULL_REQUEST_WORKFLOWS).includes(file)) return "a pull request may not publish before it is merged into main";
  }
  return "";
}

export default {
  async fetch(request, env) {
    if (request.method !== "POST") return json({ error: "POST a job's OIDC token" }, 405);
    const token = (request.headers.get("authorization") || "").replace(/^Bearer\s+/i, "");
    let claims;
    try {
      claims = await verify(token, env.AUDIENCE || "pkgs.bromigos.org", env);
    } catch (error) {
      return json({ error: `token refused: ${error.message}` }, 401);
    }
    const why = refuse(claims, env);
    if (why) return json({ error: why }, 403);
    const body = await request.json().catch(() => ({}));
    const max = Number(env.MAX_TTL || 14400);
    const ttl = Math.max(900, Math.min(max, Number.isInteger(body.ttl) ? body.ttl : 3600));
    const minted = await fetch(`https://api.cloudflare.com/client/v4/accounts/${env.ACCOUNT_ID}/r2/temp-access-credentials`, {
      method: "POST",
      headers: { authorization: `Bearer ${env.CF_API_TOKEN}`, "content-type": "application/json" },
      body: JSON.stringify({ bucket: env.BUCKET, parentAccessKeyId: env.PARENT_ACCESS_KEY_ID,
                             permission: "object-read-write", ttlSeconds: ttl }),
    });
    const answer = await minted.json().catch(() => ({}));
    if (!minted.ok || !answer.success) return json({ error: "R2 gave no temporary credentials" }, 502);
    console.log(`credentials for ${claims.repository} ${claims.workflow_ref} run ${claims.run_id}, ${ttl} s`);
    return json({ access_key_id: answer.result.accessKeyId, secret_access_key: answer.result.secretAccessKey,
                  session_token: answer.result.sessionToken,
                  expires_at: new Date(Date.now() + ttl * 1000).toISOString() });
  },
};
