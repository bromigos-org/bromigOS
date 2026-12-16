// pkgs.bromigos.org credentials: GitHub's OIDC token traded for short-lived R2 keys (action.yml).
// No dependencies: it runs with the runner's own Node, inside container jobs too.
"use strict";
const fs = require("node:fs");

const input = (name, fallback = "") => (process.env[`INPUT_${name.toUpperCase()}`] || fallback).trim();
const say = (line) => process.stdout.write(line + "\n");
const fail = (why) => { say(`::error title=pkgs.bromigos.org credentials::${why}`); process.exitCode = 1; };
const single = (value) => typeof value === "string" && value.length > 0 && !/[\r\n]/.test(value);

async function main() {
  const exchange = input("exchange_url");
  if (!exchange) {
    say("::notice title=pkgs.bromigos.org credentials::Fallback: the stored PKGS_PUBLIC_* key is used. " +
        "Set the PKGS_OIDC_URL variable to publish with short-lived credentials (docs/public.md).");
    return;
  }
  if (!/^https:\/\//.test(exchange)) return fail("PKGS_OIDC_URL must be an https:// address.");
  const { ACTIONS_ID_TOKEN_REQUEST_URL: url, ACTIONS_ID_TOKEN_REQUEST_TOKEN: bearer, GITHUB_ENV: envFile } = process.env;
  if (!url || !bearer) return fail("This job has no OIDC token: give it `permissions: id-token: write`.");
  const audience = input("audience", "pkgs.bromigos.org");
  const ttl = Number.parseInt(input("ttl", "7200"), 10);
  if (!Number.isInteger(ttl) || ttl < 60) return fail("ttl must be at least 60 seconds.");

  const issued = await fetch(`${url}&audience=${encodeURIComponent(audience)}`, { headers: { authorization: `Bearer ${bearer}` } });
  if (!issued.ok) return fail(`GitHub gave no OIDC token (HTTP ${issued.status}).`);
  const token = (await issued.json()).value;
  if (!single(token)) return fail("GitHub's OIDC answer had no token.");
  say(`::add-mask::${token}`);

  const traded = await fetch(exchange, {
    method: "POST",
    headers: { authorization: `Bearer ${token}`, "content-type": "application/json" },
    body: JSON.stringify({ ttl }),
  });
  let answer = {};
  try { answer = await traded.json(); } catch { /* the status says enough */ }
  if (!traded.ok) return fail(`The exchange refused (HTTP ${traded.status}): ${single(answer.error) ? answer.error : "no reason given"}.`);
  const values = {
    PKGS_PUBLIC_ACCESS_KEY_ID: answer.access_key_id,
    PKGS_PUBLIC_SECRET_ACCESS_KEY: answer.secret_access_key,
    PKGS_PUBLIC_SESSION_TOKEN: answer.session_token,
  };
  if (!Object.values(values).every(single)) return fail("The exchange's answer is missing a credential.");
  for (const value of Object.values(values)) say(`::add-mask::${value}`);
  fs.appendFileSync(envFile, Object.entries(values).map(([k, v]) => `${k}=${v}\n`).join("") + "PKGS_PUBLIC_CREDENTIALS=oidc\n");
  say(`Short-lived credentials for the public bucket, valid until ${single(answer.expires_at) ? answer.expires_at : `${ttl} s from now`}.`);
}

main().catch((error) => fail(`The exchange could not be reached: ${error.message}`));
