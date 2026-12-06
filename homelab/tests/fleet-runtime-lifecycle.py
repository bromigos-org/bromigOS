#!/usr/bin/env python3
"""Run the shipped control-plane settings against real engine images and a durable database."""
import argparse
import json
import secrets
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml
from bromigos_homelab.fleetsetup.controlplane import settings


def docker(args: list[str]) -> str:
    return subprocess.run(["docker", *args], check=True, text=True, capture_output=True, timeout=120).stdout.strip()


def wait(url: str) -> dict:
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                return json.load(response)
        except (OSError, urllib.error.URLError):
            time.sleep(1)
    raise RuntimeError("Service readiness deadline expired")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sessions-image", required=True)
    parser.add_argument("--broker-image", required=True)
    parser.add_argument("--postgres-image", default="postgres:17")
    parser.add_argument("--evidence", required=True, type=Path)
    args = parser.parse_args()
    evidence = args.evidence.resolve()
    evidence.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parents[2]
    name = "fleet-proof-" + secrets.token_hex(5)
    names: list[str] = []
    network = name + "-net"
    volume = name + "-data"
    with tempfile.TemporaryDirectory(prefix="fleet-proof-") as temporary:
        private = Path(temporary)
        private.chmod(0o755)
        values = settings(root / "homelab/tests/fixtures/business/example-co.yaml")
        values["images"] = {k: "example.invalid/" + k + "@sha256:" + "a" * 64 for k in ("postgres", "sessions", "broker")}
        values_path = private / "values.json"
        values_path.write_text(json.dumps(values))
        rendered = subprocess.run(["helm", "template", "fleet-proof", str(root / "homelab/share/fleet-runtime/charts/control-plane"),
                                   "-f", str(values_path)], capture_output=True, text=True, check=True).stdout
        documents = list(yaml.safe_load_all(rendered))
        init = next(d for d in documents if d["kind"] == "ConfigMap" and d["metadata"]["name"] == "fleet-postgres-init")
        (private / "init.sh").write_text(init["data"]["10-sessions.sh"])
        (private / "init.sh").chmod(0o755)
        for key, filename in (("sessionsConfig", "sessions.json"), ("brokerConfig", "broker.json")):
            (private / filename).write_text(json.dumps(values[key]))
        credentials = private / "credentials"
        credentials.mkdir(mode=0o755)
        for key in ("db_password", "writer_broker", "writer_broker_ghosts", "gateway_db_password"):
            (credentials / key).write_text(secrets.token_urlsafe(32))
        env = private / "postgres.env"
        env.write_text("POSTGRES_PASSWORD=" + (credentials / "db_password").read_text() + "\nSESSIONS_DB_PASSWORD=" + (credentials / "db_password").read_text() + "\nLITELLM_DB_PASSWORD=" + (credentials / "gateway_db_password").read_text() + "\n")
        env.chmod(0o600)
        docker(["network", "create", network])
        docker(["volume", "create", volume])
        try:
            database = name + "-db"
            names.append(database)
            docker(["run", "-d", "--pull=never", "--name", database, "--network", network,
                    "--env-file", str(env), "-v", volume + ":/var/lib/postgresql/data",
                    "-v", str(private / "init.sh") + ":/docker-entrypoint-initdb.d/10-sessions.sh:ro", args.postgres_image])
            sessions = name + "-sessions"
            names.append(sessions)
            docker(["run", "-d", "--pull=never", "--name", sessions, "--network", network,
                    "-p", "127.0.0.1::8093", "-p", "127.0.0.1::8091", "-p", "127.0.0.1::8092", "--read-only", "--tmpfs", "/tmp",
                    "-e", "SESSIONS_DB_HOST=" + database, "-e", "SESSIONS_DB_PASSWORD_FILE=/runtime-secrets/db_password",
                    "-e", "SESSIONS_CONFIG=/proof/sessions.json", "-v", str(private) + ":/proof:ro",
                    "-v", str(credentials) + ":/runtime-secrets:ro", args.sessions_image])
            health_url = "http://" + docker(["port", sessions, "8093/tcp"]) + "/readyz"
            ready = wait(health_url)
            (evidence / "initial-health.json").write_text(json.dumps(ready))
            reader = "http://" + docker(["port", sessions, "8092/tcp"]) + "/v1/me"
            try:
                urllib.request.urlopen(reader, timeout=10)
            except urllib.error.HTTPError as error:
                assert error.code in (401, 403), error.code
                (evidence / "person-api-rejected.json").write_text(json.dumps({"status": error.code, "members": values["sessionsConfig"]["tenants"]["example-co"]["members"]}))
            else:
                raise AssertionError("Person API unexpectedly accepted an unauthenticated caller")
            event = {"type": "attempt.started", "session": {"anchor": "github:456#7", "kind": "fleet_task", "title": "Durability proof",
                     "display": "example-org/app#7", "url": "https://github.com/example-org/app/issues/7"},
                     "occurred_at": "2026-12-05T10:00:00Z", "actor": {"kind": "planner", "id": "tick"},
                     "source": {"adapter": "gh-ledger", "key": "1001/2001"}, "class": "index",
                     "payload": {"repo": "app", "issue": 7, "mode": "new", "run_id": 555}}
            url = "http://" + docker(["port", sessions, "8091/tcp"]) + "/v1/append"
            request = urllib.request.Request(url, data=json.dumps({"schema": 1, "events": [event]}).encode(),
                      headers={"Authorization": "Bearer " + (credentials / "writer_broker").read_text(), "Session-Tenant": "example-co", "Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=10) as response:
                receipt = json.load(response)
            (evidence / "append.json").write_text(json.dumps(receipt))
            assert receipt["receipts"][0]["status"] == "appended", receipt
            count = docker(["exec", database, "psql", "-U", "postgres", "-d", "sessions", "-Atc", "SELECT count(*) FROM session WHERE anchor='github:456#7'"])
            assert count == "1", count
            docker(["restart", database])
            docker(["restart", sessions])
            health_url = "http://" + docker(["port", sessions, "8093/tcp"]) + "/readyz"
            restarted = wait(health_url)
            persisted = docker(["exec", database, "psql", "-U", "postgres", "-d", "sessions", "-Atc", "SELECT count(*) FROM session WHERE anchor='github:456#7'"])
            assert persisted == "1", persisted
            assert restarted["schema"] == ready["schema"]
            (evidence / "restart.json").write_text(json.dumps({"health": restarted, "persisted_sessions": int(persisted)}))
            state = private / "broker-state"
            state.mkdir(mode=0o777)
            state.chmod(0o777)
            broker = name + "-broker"
            names.append(broker)
            docker(["run", "-d", "--pull=never", "--name", broker, "--network", network, "--read-only", "--tmpfs", "/tmp", "-p", "127.0.0.1::8081",
                    "-e", "BROKER_CONFIG=/proof/broker.json", "-e", "BROKER_STATE_DIR=/state",
                    "-e", "BROKER_SESSIONS_URL=http://" + sessions + ":8091/v1/append",
                    "-e", "BROKER_SESSIONS_TOKEN_FILE=/runtime-secrets/writer_broker",
                    "-v", str(state) + ":/state", "-v", str(private) + ":/proof:ro",
                    "-v", str(credentials) + ":/runtime-secrets:ro", args.broker_image])
            broker_health = wait("http://" + docker(["port", broker, "8081/tcp"]) + "/healthz")
            (evidence / "broker-health.json").write_text(json.dumps(broker_health))
            print("PASS: actual session append survives database and service restart; actual broker healthy")
        finally:
            for container in reversed(names):
                logs = subprocess.run(["docker", "logs", container], text=True, capture_output=True, timeout=15, check=False)
                (evidence / (container.rsplit("-", 1)[1] + ".log")).write_text(logs.stdout + logs.stderr)
                subprocess.run(["docker", "rm", "-f", container], capture_output=True, timeout=30, check=False)
            docker(["volume", "rm", volume])
            docker(["network", "rm", network])


if __name__ == "__main__":
    main()
