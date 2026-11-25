# net.whaleharbor / infra

Данный репозиторий содержит основные сервисы homelab сети Whaleharbor. Это единая точка правды для всех контейнерных стеков, развёрнутых на хостах `lighthouse`, `g580` и `rpi4`. Каждый сервис декларативно описан в Git и поднимается локально через `docker compose`.

Просьба перед редактированием ознакомиться с [`./CONTRIBUTE.md`](./CONTRIBUTE.md).

## Принципы

1. **Один репозиторий — весь реестр сервисов.** Любая единица декларативно описана здесь; на хостах нет сервисов «только руками».
2. **Хост = каталог верхнего уровня.** `lighthouse/`, `g580/`, `rpi4/` — корни соответствующих машин. Внутри — подкаталоги-тенанты.
3. **Тенант = владелец/проект.** `victorryakh` (личное), `whaleharbor` (общесетевое), `aiesecmoscow` (рабочее), `mediaserver` (домашний медиастек). Имя тенанта — префикс compose-проекта и метка в домене. Служебный тенант `entrypoint` (только `lighthouse`) живёт отдельно: Traefik + статические Netbird-маршруты для cross-host сервисов.
4. **Compose как модульный артефакт.** Большие стеки разнесены по нескольким файлам и собираются через `include:` (`lighthouse/whaleharbor/compose.yml`, `lighthouse/aiesecmoscow/compose.yml`).
5. **Traefik — единственный публичный вход.** Один обратный прокси на `lighthouse` обслуживает всю внешнюю HTTPS-зону. Сервисы либо сами ставят Traefik-лейблы, либо описаны статически в динамической конфигурации Traefik для cross-host маршрутов.
6. **TLS — через Cloudflare DNS-01.** Один ACME-резолвер `myresolver`; SAN-лист покрывает все публичные домены.
7. **Netbird — приватная mesh-сеть между хостами.** Хосты видят друг друга по именам `lighthouse.netbird.cloud`, `g580.netbird.cloud`, `rpi4.netbird.cloud`. Сейчас клиент Netbird ставится нативно в ОС; `common/netbird.compose.yml` — заготовка под контейнерный вариант.
8. **Секреты — `.env.example` + локальный `.env`.** Реальные секреты никогда не коммитятся; заготовки лежат рядом в `*.env.example`. Вольюмы с данными (Postgres, SQLite, фото, конфиги) вынесены в `.gitignore`.
9. **Развёртывание — вручную: `git pull` + `docker compose up -d` на каждом хосте.** Каждый compose автономен; автоматической доставки нет — CI/CD отложен в отдельную ветку (см. «Автоматическая доставка»).

## Структура репозитория

```
.
├── README.md                # этот файл
├── CONTRIBUTE.md            # правила внесения изменений
├── .gitignore               # глобальные исключения (.env и пр.)
├── common/                  # общие куски, переносимые на любой хост
│   ├── netbird.compose.yml
│   ├── netbird-client.env.example
│   └── snowflake.compose.yml
├── lighthouse/              # VPS в облаке — публичный вход (Traefik) + статические стеки
│   ├── entrypoint/          # Traefik v3.3 + ACME/Cloudflare
│   ├── whaleharbor/         # сайт, kuma, syncthing relay/discovery, rustdesk
│   ├── victorryakh/         # личная страница victorryakh.name
│   └── aiesecmoscow/        # planka, docmost, nocodb, hub-redirect
├── g580/                    # домашний «metal»-хост — тяжёлые/ёмкие сервисы
│   ├── aiesecmoscow/        # immich, homebox
│   └── mediaserver/         # qbittorrent, jellyfin, nextcloud + postgres
└── rpi4/                    # домашний мини-сервер — эксперименты/AI
    ├── victorryakh/         # hermes, mcphub, searxng + valkey
    └── whaleharbor/         # supersync (сервер синхронизации Super Productivity)
```

## Сетевая схема

Все хосты подключены к Netbird mesh-сети и доступны друг другу по именам `<host>.netbird.cloud`. `lighthouse` дополнительно имеет публичный IP, на котором слушает Traefik. Весь входящий HTTPS проходит через `lighthouse:443` → Traefik → контейнеры на любом из хостов.

```
                     Internet
                        │  80, 443
                        ▼
              ┌──────────────────┐
              │   lighthouse     │  VPS (Traefik v3.3, ACME/Cloudflare)
              │   entrypoint/    │  ── единый публичный вход
              └──────────────────┘
                  ▲    ▲    ▲
        whaleharbor│    │aiesecmoscow
        victorryakh│    │file-provider
                  │    │    │
            Netbird mesh (lighthouse ⇄ g580 ⇄ rpi4)
                  ▲                ▲
                  │                │
        ┌─────────┴────────┐  ┌────┴──────────────┐
        │       g580       │  │       rpi4        │
        │  immich, homebox │  │ hermes (public)   │
        │  qbittorrent,    │  │ mcphub, searxng,  │
        │  jellyfin,       │  │ valkey (LAN)      │
         │  nextcloud       │  │ supersync (public)│
        └──────────────────┘  └───────────────────┘
```

Внутри mesh Traefik обращается к контейнерам по адресам вида `http://<host>.netbird.cloud:<port>`. Эти адреса зафиксированы в `lighthouse/entrypoint/compose.yml → configs.traefik.content` (Immich `:2283`, Homebox `:3100`, Hermes `:9119`, SuperSync `:1900`).

## Сервисы, тенанты и домены

| Хост | Тенант | Сервис | Доступ | Домен / адрес |
|------|--------|--------|--------|---------------|
| lighthouse | entrypoint | Traefik v3.3 + ACME/Cloudflare | public | — |
| lighthouse | whaleharbor | Caddy + `website/index.html` | public | `whaleharbor.net` |
| lighthouse | whaleharbor | Uptime Kuma | public | `uptime.whaleharbor.net` |
| lighthouse | whaleharbor | Syncthing relay + discovery | public | `syncthing.whaleharbor.net:22067/8443` |
| lighthouse | whaleharbor | RustDesk hbbs + hbbr | public (host net) | `rustdesk.whaleharbor.net` |
| lighthouse | whaleharbor | Yggdrasil-go (IPv6 overlay peer) | public (host net) | self-assigned ygg IPv6 · API: `localhost:9001` (admin) |
| lighthouse | victorryakh | Caddy + `static/index.html` | public | `victorryakh.name` |
| lighthouse | aiesecmoscow | Planka + Postgres | public | `planka.aiesecmoscow.whaleharbor.net` |
| lighthouse | aiesecmoscow | NocoDB + Postgres | public | `nocodb.aiesecmoscow.whaleharbor.net` |
| lighthouse | aiesecmoscow | Docmost + Postgres + Redis | public | `docs.aiesecmoscow.whaleharbor.net` |
| lighthouse | aiesecmoscow | hub-redirect (nginx) | public | `hub.aiesecmoscow.ru` |
| g580 | aiesecmoscow | Immich (server, ML, Redis, Postgres) | public (через Traefik) | `gallery.whaleharbor.net` |
| g580 | aiesecmoscow | Homebox | public (через Traefik) | `inventory.aiesecmoscow.whaleharbor.net` |
| g580 | mediaserver | qBittorrent | LAN | `:8080` |
| g580 | mediaserver | Jellyfin | LAN (host net) | `:8096` |
| g580 | mediaserver | Nextcloud + Postgres | LAN | `:8081` / `:5433` |
| rpi4 | victorryakh | Hermes (agent gateway) | public (через Traefik) | `hermes.whaleharbor.net` |
| rpi4 | victorryakh | MCPHub | LAN | `:3000` |
| rpi4 | victorryakh | SearXNG + Valkey | LAN | `:8080` |
| common | whaleharbor | Snowflake proxy (Tor anti-censorship) | host net | без входящего порта — клиенты приходят через broker |
| rpi4 | whaleharbor | SuperSync (сервер синхронизации Super Productivity) + Postgres | public (через Traefik) | `superproductivity-sync.whaleharbor.net` |

Cross-host маршруты (например, `immich`, `homebox`, `hermes`, `supersync`) описаны статически в `lighthouse/entrypoint/compose.yml` — Traefik подхватывает их через `--providers.file.directory=/config/dynamic`.

## Домены и TLS

| Домен | Назначение |
|-------|------------|
| `whaleharbor.net` и `*.whaleharbor.net` | Главный публичный домен сети. Сертификат через `myresolver`. |
| `superproductivity-sync.whaleharbor.net` | SuperSync. TLS через `myresolver` на роутере `supersync`. |
| `aiesecmoscow.whaleharbor.net` и `*.aiesecmoscow.whaleharbor.net` | Поддомен для рабочих сервисов AIESEC Moscow. |
| `victorryakh.name` и `*.victorryakh.name` | Личный домен автора. |
| `hub.aiesecmoscow.ru` | Сторонний домен для hub-redirect (см. «Известные ограничения»). |

Traefik слушает entrypoint `web` (`:80`, 301-редирект на `websecure`) и `websecure` (`:443`, TLS). DNS-зоны и ACME DNS-01 обслуживаются Cloudflare — токен `CF_DNS_API_TOKEN` берётся из `lighthouse/entrypoint/.env`.

## Развёртывание

Подразумевается, что на хосте уже установлены Docker Engine, Docker Compose v2 и Git, а на `lighthouse` дополнительно настроен Netbird-клиент, дающий хостнейм `lighthouse.netbird.cloud` (аналогично для `g580` и `rpi4`).

### Свежий хост

```bash
sudo mkdir -p /opt/infra
sudo chown -R "$USER":"$USER" /opt/infra
git clone git@github.com:victorryakh/infra.git /opt/infra
cd /opt/infra/<host>/<tenant>
cp .env.example .env           # если есть
$EDITOR .env                  # вписать реальные секреты
docker compose up -d
```

### Обновление вручную

```bash
cd /opt/infra && git pull
cd <host>/<tenant>
docker compose pull
docker compose up -d
```

### Поднятие всего стека на хосте

Каждый тенант на хосте автономен. Чтобы поднять, например, всё `lighthouse/aiesecmoscow`, достаточно перейти в `lighthouse/aiesecmoscow/` и выполнить `docker compose up -d` — `include:` соберёт все подстекли. Полный проход по хосту одной командой:

```bash
cd /opt/infra
find "$(hostname -s)" -type f -name compose.yml -print0 \
  | xargs -0 -n1 -I{} sh -c 'cd "$(dirname {})" && docker compose pull && docker compose up -d --remove-orphans'
```

(`-name compose.yml` — точное совпадение имени, поэтому include-модули `*.compose.yml` пропускаются.)

### Автоматическая доставка

Автоматического деплоя на проде нет. GitHub Actions-воркфлоу, self-hosted runner и связанные с ними compose-файлы убраны из `main` и отложены в ветку [`feat/cicd-parked`](https://github.com/victorryakh/infra/tree/feat/cicd-parked) — вернуть их можно merge'ем этой ветки, когда доставка понадобится.

Пока ветка не слита, развёртывание выполняется вручную на каждом хосте (см. «Обновление вручную» и «Поднятие всего стека на хосте» выше).

### SuperSync (`rpi4/whaleharbor`)

Сервер синхронизации Super Productivity: готовый образ `ghcr.io/super-productivity/supersync` (linux/arm64 есть) + Postgres 16.

Публичный адрес — `https://superproductivity-sync.whaleharbor.net`. Traefik на `lighthouse` завершает TLS и передаёт запросы на `http://rpi4.netbird.cloud:1900` через Netbird. Клиентам Netbird не нужен. Порт `1900` привязан к Netbird IPv4 узла `rpi4`; Postgres не публикует порт.

1. На хосте `rpi4`:
   ```bash
   cd /opt/infra/rpi4/whaleharbor
   test -f .env || cp env.example .env
   chmod 600 .env
   # JWT_SECRET: openssl rand -base64 32   (минимум 32 символа, иначе сервер не стартует)
   # POSTGRES_PASSWORD: openssl rand -hex 24
   # SUPERSYNC_BIND_IP: IPv4-адрес rpi4 в NetBird, не LAN-адрес и не 0.0.0.0
   # TRUST_PROXY: Netbird IPv4 узла lighthouse (заменить старое loopback,uniquelocal)
   # ALLOWED_EMAILS: список разрешённых адресов или правил *@domain
   $EDITOR .env
   docker compose up -d
   ```
   Каталоги данных (`data/`, `postgres-data/`) Docker создаст сам; `postgres-data` принадлежит uid 70 и закрыт правами 0700, поэтому бэкап — через `sudo`.
   Миграции БД выполняет сам контейнер при старте (`RUN_MIGRATIONS_ON_STARTUP=true`) — отдельного шага деплоя не нужно. При первом запуске в логах будут ошибки `P3018` от `CREATE INDEX CONCURRENTLY`: это штатная авто-восстановительная ветка мигратора, успех — `All migrations have been successfully applied`.
   При обновлении существующего `.env` сохраните JWT-секрет и пароль БД. До запуска замените старые `PUBLIC_URL`, `WEBAUTHN_RP_ID` и `WEBAUTHN_ORIGIN` значениями из `env.example`. Настройте рабочий SMTP: регистрация, вход и восстановление используют magic-link из письма. После смены RP ID старые passkey не работают.
2. В политике Netbird разрешите `lighthouse` доступ к TCP `1900` на `rpi4` и ограничьте прямой доступ других узлов к этому порту. На `lighthouse` примените `lighthouse/entrypoint/compose.yml`. Укажите DNS-запись `superproductivity-sync.whaleharbor.net` на публичный IP `lighthouse`. Проверьте с внешней сети: `curl -fsS https://superproductivity-sync.whaleharbor.net/health`.
3. В клиенте Super Productivity: Settings → Sync → SuperSync → server URL `https://superproductivity-sync.whaleharbor.net`.

`TEST_MODE` из upstream E2E-compose не включается: он открывает неаутентифицированные `/api/test/*`, которые стирают всех пользователей и операции.

## Как добавить новый сервис

1. Выбрать хост и тенант. Если подходящего каталога нет — создать `<host>/<tenant>/<service>/`.
2. Положить туда `compose.yml` (для больших стеков — несколько файлов, склеенных `include:` в корне тенанта).
3. **Секреты.** Если есть — добавить `env.example` со всеми ключами; реальный `.env` создаётся локально. Вольюмы с данными зафиксировать в `<host>/.gitignore` (или в локальном подкаталоге, если тенант уже игнорируется).
4. **Если сервис должен быть виден снаружи и живёт на `lighthouse`:**
   - навесить labels:
     ```
     traefik.enable=true
     traefik.http.routers.<name>.rule=Host(`<fqdn>`)
     traefik.http.routers.<name>.entrypoints=websecure
     traefik.http.routers.<name>.tls.certresolver=myresolver
     ```
   - контейнер должен быть в сети `entrypoint_default` — все тенанты на `lighthouse` совместно используют одну внешнюю сеть, объявленную в `lighthouse/entrypoint/compose.yml` (Traefik подключён к ней же). У **каждого** сервиса тенанта должно быть `networks: [entrypoint_default]`; одно объявление `networks: entrypoint_default: external: true` в корне тенанта — только декларация, сервисы в сеть не подключает (см. CONTRIBUTE.md §4).
5. **Если сервис живёт на другом хосте (`g580`, `rpi4`):**
   - открыть порт контейнера на хосте (`ports: ...`);
   - добавить в `lighthouse/entrypoint/compose.yml → configs.traefik.content` блок:
     ```
     http.routers.<name>.rule = "Host(`<fqdn>`)"
     http.routers.<name>.service = "<name>"
     http.routers.<name>.entryPoints = ["websecure"]
     http.routers.<name>.tls.certResolver = "myresolver"
     http.services.<name>.loadBalancer.servers = [{ url = "http://<host>.netbird.cloud:<port>" }]
     ```
   - при необходимости — добавить домен в SAN-лист `--entrypoints.websecure.http.tls.domains[0]` (main + sans).
6. Вписать сервис в таблицу «Сервисы, тенанты и домены» этого README.

## Секреты и данные

- Шаблон: `*.env.example` рядом с compose-файлом. Содержит все ключи с пустыми значениями.
- Реальный: `*.env` локально, не коммитится (глобально и тенант-локально в `.gitignore`).
- `mcp_settings.json` для MCPHub идёт по той же схеме: `mcp_settings.json.example` в репозитории, `mcp_settings.json` локально.
- Вольюмы с данными (Postgres, SQLite, фото, конфиги) — в `.gitignore` соответствующего хоста/тенанта.
- ACME-сертификаты Traefik лежат в `lighthouse/entrypoint/acme/` (исключено).

## Известные ограничения и TODO

1. `g580/aiesecmoscow/immich/.env` всё ещё в репозитории и не покрыт `g580/.gitignore`. Стоит добавить в `.gitignore` и при необходимости удалить из истории.
2. `nocodb.compose.yml` и `homebox.compose.yml` содержат inlined-секреты (`NC_ADMIN_PASSWORD`, `POSTGRES_PASSWORD`, `HBOX_AUTH_API_KEY_PEPPER`). Желательно вынести в `.env` по аналогии с planka/docmost.
3. `hub-redirect.compose.yml` обслуживает `hub.aiesecmoscow.ru`, которого нет в SAN-листе Traefik. Либо добавить домен в DNS-зону и SAN, либо задокументировать ограничение.
4. Traefik dashboard слушает `127.0.0.1:8080` с `--api.insecure=true` — доступен только на loopback `lighthouse`. Снаружи не открыт.
5. `rpi4/victorryakh/hermes/Dockerfile.hermes` и `entrypoint.sh` содержат закомментированные заготовки для аутентификации `gh`/`glab` — TODO на случай интеграции с GitLab.
6. `common/netbird.compose.yml` пока не подключён к стекам хостов. Задел под контейнерный вариант Netbird (сейчас клиент ставится нативно в ОС).
7. `g580/mediaserver/nextcloud` хранит данные в `./nextcloud-data` и `./nextcloud-db` — локально на диске хоста, без бэкапа вне машины. Стоит добавить в план резервного копирования.
8. `common/snowflake.compose.yml` развёрнут на хосте `v15-g5-irl` как часть compose-проекта `common` (вместе с `node_exporter` и `sing-box`); на `lighthouse`/`g580`/`rpi4` не подключён. Файл не включён в `common/compose.yml` через `include:`, поэтому `up -d --remove-orphans` от корневого `compose.yml` его удалит — как и `up -d --remove-orphans` от самого модуля удалит остальные контейнеры проекта.
9. Upstream считает схему SuperSync за сторонним reverse proxy непротестированной. После деплоя проверьте не только `/health`, но и вход по ссылке из письма и синхронизацию клиента.
10. SuperSync в статусе beta, self-hosting поддерживается частично. Данные лежат в bind mount `rpi4/whaleharbor/postgres-data` (uid 70, права 0700) — бэкапа вне машины нет, копировать с `sudo`.
