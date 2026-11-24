# yggdrasil-go (lighthouse / whaleharbor)

Single public peer node for the Yggdrasil IPv6 overlay network. Intentionally NOT
deployed to g580 or rpi4 — this node only joins the public yggdrasil mesh and
exposes no domain on whaleharbor.net.

## Files

| File | Purpose |
|---|---|
| `compose.yml` | Service definition. Subdir-style module — picked up by the host-wide sweep (`find … -name compose.yml`). Project name: `net-whaleharbor-yggdrasil`. |
| `entrypoint.sh` | Idempotent first-boot generator (`yggdrasil -genconf`) and admin-listen lock to localhost. |
| `data/yggdrasil.conf` | Persistent HJSON config, generated on first run. Contains the node's persistent `PrivateKey`. Not in git. |
| `.gitignore` | Excludes `data/`. |

## Network & capabilities

`network_mode: host` with `cap_drop: [ALL]` and `cap_add: [NET_ADMIN, NET_RAW]`
is intentional — yggdrasil creates a TUN device (`ygg0`) and speaks IPv6 link-local
multicast for peer discovery. Neither works inside a normal bridge network.

## Admin API

Locked to `tcp://127.0.0.1:9001` by `entrypoint.sh`. Endpoints:

- `GET /api/self`
- `GET /api/peers`
- `GET /api/paths`
- `GET /api/multicastInterfaces`
- `GET /api/sessions`

Reachable from lighthouse with:

```bash
ssh -L 9001:127.0.0.1:9001 yourname@lighthouse
curl -s http://127.0.0.1:9001/api/peers | jq .
```

NOT exposed through Traefik — admin JSON leaks fingerprint-derived identifiers.

## Upgrade

```bash
cd /opt/infra/lighthouse/whaleharbor/yggdrasil
sed -i 's|v0\.[0-9]*\.[0-9]*|vX.Y.Z|' compose.yml   # or edit + git commit
docker compose pull && docker compose up -d
```

## Why not on g580 / rpi4?

Adding a second overlay alongside Netbird on every host means concurrent entries
in each host's routing table and a second set of firewall rules. The current
scope is "one public peer visible from the internet" — extra nodes can be added
later by mirroring this directory onto the target host. Each node holds its own
`PrivateKey`, so they cannot be shared by binding the same volume.
