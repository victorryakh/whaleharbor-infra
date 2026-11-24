#!/bin/sh
# entrypoint.sh for net-whaleharbor-yggdrasil
#
# Idempotent: generate persistent HJSON config on first boot, force the
# admin HTTP API onto localhost only (genconf defaults to [::] which would
# leak peer identity on a public host), then exec yggdrasil.
set -eu

CONF=/var/lib/yggdrasil/yggdrasil.conf

if [ ! -s "$CONF" ]; then
    echo "[yggdrasil] no config at $CONF — generating fresh keypair + defaults"
    if ! yggdrasil -genconf > "$CONF"; then
        echo "[yggdrasil] FATAL: -genconf failed" >&2
        exit 1
    fi
fi

# Force AdminListen onto localhost regardless of what genconf produced.
# yggdrasilctl-style endpoints /admin/... expose private key fingerprint
# and peer list — never reachable from the public internet.
if grep -q '"AdminListen"' "$CONF"; then
    sed -i 's|"AdminListen"[[:space:]]*:[[:space:]]*"[^"]*"|"AdminListen" : "tcp://127.0.0.1:9001"|' "$CONF"
    echo "[yggdrasil] AdminListen pinned to tcp://127.0.0.1:9001 (localhost-only)"
fi

echo "[yggdrasil] starting with $CONF"
exec yggdrasil -useconf -loglevel info
