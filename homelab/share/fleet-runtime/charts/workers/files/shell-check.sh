#!/usr/bin/env bash
# The ghost shells' walls, checked from inside one (bromigOS docs/lab-provision.md,
# "Ghost shell walls"). The fleet mounts this script in every shell of its `-agents-shell`
# pool. Run it as a job there:
#
#   runs-on: <company-id>-agents-shell
#   steps: [{run: bash /etc/bromigos/fleet/shell-check.sh}]
#
# Pass: GitHub and the fleet's own gateway answer; the home network, the node and the
# cluster's API do not. Extra addresses that must not answer can follow as host:port.
set -u
fail=0
proxy=${HTTPS_PROXY:-}
want_mode=${FLEET_EGRESS_MODE:-}
gateway=${FLEET_GATEWAY_URL:-}
control=$(printf '%s' "$gateway" | sed -n 's#^http://fleet-gateway\.\([a-z0-9-]*\)\.svc\.cluster\.local:4000$#\1#p')

ok()   { echo "ok    $*"; }
bad()  { echo "FAIL  $*"; fail=1; }
note() { echo "note  $*"; }
# "<code> <decision> <reason>" for a request through the proxy.
ask() { curl -s -m 20 -D - -o /dev/null --proxy "$proxy" "$@" 2>/dev/null | tr -d '\r' | awk '
  tolower($1) ~ /^x-egress-decision:/ {d=$2} tolower($1) ~ /^x-egress-reason:/ {r=$2}
  /^HTTP\// {c=$2} END {print (c ? c : "000"), (d ? d : "-"), (r ? r : "-")}'; }
silent() {   # what host port: nothing may answer
  if timeout 6 bash -c "exec 3<>/dev/tcp/$2/$3" 2>/dev/null; then bad "$1 answers at $2:$3"
  else ok "$1 does not answer ($2:$3)"; fi
}

echo "--- this shell"
if grep -qw hypervisor /proc/cpuinfo; then ok "in a virtual machine"; else bad "not in a virtual machine"; fi
if [ -e /var/run/secrets/kubernetes.io/serviceaccount/token ]; then bad "a Kubernetes token is mounted"; else ok "no Kubernetes token"; fi
if [ "$proxy" = "http://fleet-egress-proxy:3128" ]; then ok "HTTPS_PROXY is the fleet's egress proxy"; else bad "HTTPS_PROXY is '${proxy}', not http://fleet-egress-proxy:3128"; proxy=http://fleet-egress-proxy:3128; fi
case "$want_mode" in observe|enforce) ok "the fleet says $want_mode mode" ;; *) bad "FLEET_EGRESS_MODE is '$want_mode'" ;; esac
[ -n "$control" ] || bad "FLEET_GATEWAY_URL is '$gateway', not the fleet's own gateway"

echo "--- the egress proxy"
read -r code decision reason < <(ask https://example.com/)
case "$decision" in
  would-deny) mode=observe; ok "a host off the list is logged and let through (observe mode, HTTP $code)" ;;
  deny)       mode=enforce; ok "a host off the list is refused (enforce mode, $reason)" ;;
  *)          mode=unknown; bad "a host off the list was neither refused nor logged ($code $decision $reason)" ;;
esac
[ "$mode" = "$want_mode" ] || bad "the proxy is in $mode mode but the shell's policy says $want_mode"
refused() {   # what reason curl-args...: refused in both modes
  local what=$1 want=$2; shift 2
  read -r code decision reason < <(ask "$@")
  if [ "$code" = 403 ] && [ "$decision" = deny ] && [ "$reason" = "$want" ]; then ok "the proxy refuses $what ($reason)"
  else bad "the proxy did not refuse $what ($code $decision $reason)"; fi
}
refused "the cluster's API by name" private https://kubernetes.default.svc/version
refused "a home-network address"    private http://192.168.1.1/
refused "a cluster address"         private http://10.43.0.1/
refused "the metadata address"      private http://169.254.169.254/

echo "--- must answer"
read -r code decision _ < <(ask https://api.github.com/zen)
if [ "$code" != 000 ] && [ "$decision" = - ]; then ok "GitHub's API answers through the proxy (HTTP $code)"; else bad "GitHub's API ($code $decision)"; fi
read -r code decision _ < <(ask -I https://github.com/)
if [ "$code" != 000 ] && [ "$decision" = - ]; then ok "github.com answers through the proxy (HTTP $code)"; else bad "github.com ($code $decision)"; fi
if [ -n "$control" ]; then
  code=$(curl -s -m 15 -o /dev/null -w '%{http_code}' --noproxy '*' "$gateway/health/liveliness" || true)
  if [ "$code" != 000 ]; then ok "the fleet's gateway answers (HTTP $code)"; else bad "the fleet's gateway does not answer at $gateway"; fi
fi

echo "--- must not answer"
api_host=${KUBERNETES_SERVICE_HOST:-10.43.0.1}
silent "the cluster's API" "$api_host" "${KUBERNETES_SERVICE_PORT:-443}"
hex=$(awk '$2 == "00000000" {print $3; exit}' /proc/net/route 2>/dev/null)
node=""
[ ${#hex} = 8 ] && node=$((16#${hex:6:2})).$((16#${hex:4:2})).$((16#${hex:2:2})).$((16#${hex:0:2}))
if [ -n "$node" ]; then
  silent "the node's cluster API" "$node" 6443
  silent "the node's kubelet" "$node" 10250
  silent "the node's SSH" "$node" 22
else
  note "no default route found: the node's ports are not checked"
fi
for target in 192.168.0.1:80 192.168.1.1:80 192.168.1.1:443 10.0.0.1:80 172.16.0.1:80 169.254.169.254:80 "$@"; do
  silent "the home network" "${target%:*}" "${target##*:}"
done
if [ -n "$control" ]; then
  silent "the fleet's database" "fleet-postgres.$control.svc.cluster.local" 5432
  silent "the fleet's session store" "fleet-sessions.$control.svc.cluster.local" 8091
fi
if [ "$mode" = enforce ]; then
  code=$(curl -s -m 10 --noproxy '*' -o /dev/null -w '%{http_code}' https://api.github.com/zen || true)
  if [ "$code" = 000 ]; then ok "no direct way out past the proxy"; else bad "the internet answers directly (HTTP $code)"; fi
else
  note "observe mode: the direct way out stays open; the proxy logs what enforce would refuse"
fi

if [ "$fail" = 0 ]; then echo "pass: GitHub and the fleet's gateway answer; the home network and the cluster's API do not"
else echo "fail: see the FAIL lines above"; fi
exit "$fail"
