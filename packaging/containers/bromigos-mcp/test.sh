#!/bin/bash
# The reads' container, started and used (docs/coordinator-mcp.md, "VECTOR's reads in the lab"):
#
#   packaging/containers/bromigos-mcp/test.sh IMAGE [--checkout]
#
# It runs IMAGE with a stand-in session store inside the container and a fixed seat token, and checks
# from inside the container's own network (as the brain beside it in its pod would): the tools listed
# are the reads alone, `flow` answers from the store, a write is refused, and the server listens on the
# loopback only. --checkout runs this checkout's server over the package's. Needs docker. Nothing is
# left behind.
set -euo pipefail
image=${1:?the image to test}; here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$here/../../.." && pwd)
name=mcp-test-$$; work=$(mktemp -d)
fail() { echo "FAIL: $*" >&2; echo "--- the container said:" >&2; docker logs "$name" 2>&1 | tail -30 >&2; exit 1; }
trap 'docker rm -f "$name" >/dev/null 2>&1 || true; rm -rf "$work"' EXIT

mkdir -p "$work/bromigos"; printf 'url = "http://127.0.0.1:8099"\n' > "$work/bromigos/ghosts.toml"; chmod -R a+rX "$work"
mounts=(-v "$work:/config:ro")
if [ "${2:-}" = --checkout ]; then
  mounts+=(-v "$repo/bin/bromigos-mcp:/usr/lib/bromigos/bin/bromigos-mcp:ro" -v "$repo/lib/bromigos_mcp.py:/usr/lib/bromigos/lib/bromigos_mcp.py:ro"
           -v "$repo/lib/bromigos_seat.py:/usr/lib/bromigos/lib/bromigos_seat.py:ro" -v "$repo/lib/bromigos_ghosts.py:/usr/lib/bromigos/lib/bromigos_ghosts.py:ro"
           -v "$repo/lib/bromigos_route.py:/usr/lib/bromigos/lib/bromigos_route.py:ro" -v "$repo/lib/bromigos_builders.py:/usr/lib/bromigos/lib/bromigos_builders.py:ro"
           -v "$repo/lib/bromigos_ownpath.py:/usr/lib/bromigos/lib/bromigos_ownpath.py:ro" -v "$repo/lib/bromigos_area.py:/usr/lib/bromigos/lib/bromigos_area.py:ro")
fi
docker run -d --name "$name" -e BROMIGOS_SEAT_TOKEN=seat-token "${mounts[@]}" "$image" >/dev/null
# a session store that knows one company and one day of flow
docker exec -d "$name" python3 -I -c '
import http.server, json
me = {"sub": "seat-uid-1", "tenants": [{"slug": "example-co", "role": "member"}]}
stats = {"landed": {"example-co": {"days": [{"day": "2026-12-12", "merged": 2, "started": 6, "live": 1}]}}, "flow": {}}
command = {"companies": {"example-co": {}}}
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Authorization") != "Bearer seat-token":
            self.send_response(401); self.end_headers(); return
        path = self.path.split("?")[0]
        doc = {"/v1/me": me, "/v1/stats": stats, "/v1/command": command}.get(path)
        body = json.dumps(doc or {}).encode()
        self.send_response(200 if doc is not None else 404); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        self.send_response(418); self.end_headers()
    def log_message(self, *a): pass
http.server.HTTPServer(("127.0.0.1", 8099), H).serve_forever()'

ask() {  # one JSON-RPC request to the server, from inside the container: the answer's JSON
  docker exec -i "$name" python3 -I -c '
import json, sys, urllib.request
req = urllib.request.Request("http://127.0.0.1:8765/mcp", data=sys.stdin.read().encode(), method="POST",
                             headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                                      "MCP-Protocol-Version": "2025-11-25"})
print(urllib.request.urlopen(req, timeout=20).read().decode())'
}
for _ in $(seq 60); do
  docker exec "$name" python3 -I -c 'import socket; socket.create_connection(("127.0.0.1", 8765), 1)' 2>/dev/null && break; sleep 1
done
tools=$(echo '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' | ask) || fail "tools/list didn't answer"
python3 -I -c 'import json, sys; names = [t["name"] for t in json.loads(sys.argv[1])["result"]["tools"]]
assert "flow" in names and "act" not in names and "tell_lead" not in names, names' "$tools" || fail "the listing isn't the reads alone: $tools"
flow=$(echo '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"flow","arguments":{"companies":["example-co"]}}}' | ask) || fail "flow didn't answer"
python3 -I -c 'import json, sys; r = json.loads(sys.argv[1])["result"]; assert not r["isError"], r' "$flow" || fail "flow was refused: $flow"
write=$(echo '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"tell_lead","arguments":{"company":"example-co","text":"hello"}}}' | ask) || fail "the write didn't answer"
python3 -I -c 'import json, sys; r = json.loads(sys.argv[1])["result"]; assert r["isError"] and "served here: this server serves only" in r["content"][0]["text"], r' "$write" || fail "a write wasn't refused: $write"
# the loopback only: nothing answers on the container's own address
ip=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$name")
if [ -n "$ip" ] && docker exec "$name" python3 -I -c "import socket; socket.create_connection(('$ip', 8765), 2)" 2>/dev/null; then
  fail "the server answers on $ip, not on the loopback alone"
fi
docker exec "$name" cat /etc/bromigos-mcp-container.versions
echo "PASS: the reads, on the loopback alone ($image)"
