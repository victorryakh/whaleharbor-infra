# yggdrasil-go (lighthouse / whaleharbor)

Single public peer node for the Yggdrasil IPv6 overlay network. Intentionally NOT
deployed to g580 or rpi4 — this node only joins the public yggdrasil mesh and
exposes no domain on whaleharbor.net.

## Files

| File | Purpose |
|---|---|
| `../yggdrasil.compose.yml` | Service definition included by the tenant's `../compose.yml`. |
| `entrypoint.sh` | Idempotent first-boot generator (`yggdrasil -genconf`) and admin-listen lock to localhost. |
| `yggdrasil/yggdrasil.conf` | Persistent HJSON config, generated on first run. Contains the node's persistent `PrivateKey`. Not in git. |
| [`/.gitignore`](../../../.gitignore) | Excludes the persistent config directory. |

## Network & capabilities

`network_mode: host` with `cap_drop: [ALL]` and `cap_add: [NET_ADMIN, NET_RAW]`
is intentional — yggdrasil creates a TUN device (`ygg0`) and speaks IPv6 link-local
multicast for peer discovery. Neither works inside a normal bridge network.

## Admin API

The pinned image defaults to `unix:///var/run/yggdrasil.sock`. For existing
configs with a quoted `"AdminListen"` field, `entrypoint.sh` sets it to
`tcp://127.0.0.1:9001`. The healthcheck uses `yggdrasilctl` and requires
an address in the JSON response because a failed connection can return exit code 0.
From the tenant directory on lighthouse, use the matching endpoint:

```bash
docker compose exec yggdrasil yggdrasilctl -endpoint=unix:///var/run/yggdrasil.sock getSelf
docker compose exec yggdrasil yggdrasilctl -endpoint=tcp://127.0.0.1:9001 getSelf
```

NOT exposed through Traefik — admin JSON leaks fingerprint-derived identifiers.

## Upgrade

```bash
cd /opt/infra/lighthouse/whaleharbor
sed -i 's|v0\.[0-9]*\.[0-9]*|vX.Y.Z|' yggdrasil.compose.yml   # or edit + git commit
docker compose pull yggdrasil && docker compose up -d yggdrasil
```

## Why not on g580 / rpi4?

Adding a second overlay alongside Netbird on every host means concurrent entries
in each host's routing table and a second set of firewall rules. The current
scope is "one public peer visible from the internet". Each node holds its own
`PrivateKey`, so they cannot be shared by binding the same volume.
