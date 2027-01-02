# net.whaleharbor / infra

[![Ask DeepWiki](https://deepwiki.com/badge.svg)](https://deepwiki.com/victorryakh/whaleharbor-infra)
[![Healthcheck coverage](https://raw.githubusercontent.com/victorryakh/whaleharbor-infra/badges/healthcheck.svg)](./scripts/healthcheck/README.md)

Данный репозиторий содержит основные сервисы homelab сети Whaleharbor. Это единая точка правды для контейнерных стеков на `lighthouse`, `g580`, `rpi3`, `rpi4` и `overseas`. Каждый сервис декларативно описан в Git и поднимается локально через `docker compose`.

Просьба перед редактированием ознакомиться с [`./CONTRIBUTE.md`](./CONTRIBUTE.md).

## Текстовое обозначение Whaleharbor

В текстах, документации и интерфейсах допускаются два варианта написания бренда:

- `∿ whaleharbor ∿` (U+223F, Sine Wave)
- `≋ whaleharbor ≋` (U+224B, Triple Tilde)

Оба варианта равноправны. Символы используются только для отображения, а не в технических идентификаторах, доменных именах и путях.

## Принципы

1. **Один репозиторий — весь реестр сервисов.** Любая единица декларативно описана здесь; на хостах нет сервисов «только руками».
2. **Хост = каталог верхнего уровня.** `lighthouse/`, `g580/`, `rpi3/`, `rpi4/`, `overseas/` — корни соответствующих машин. Внутри — подкаталоги-тенанты.
3. **Тенант = владелец/проект.** `victorryakh` (личное), `whaleharbor` (общесетевое), `aiesecmoscow` (рабочее), `mediaserver` (домашний медиастек). Имя тенанта — префикс compose-проекта и метка в домене. Служебный тенант `entrypoint` (только `lighthouse`) живёт отдельно: Traefik + статические Netbird-маршруты для cross-host сервисов.
4. **Compose по модулям.** Сервисы описываются в `<project>.compose.yml`. Корневой `compose.yml` тенанта подключает все модули через `include:` и не содержит `services:`.
5. **Публичный HTTPS — через Traefik.** Основной прокси на `lighthouse` использует Docker-лейблы и статические cross-host маршруты. У Telegram Promotion Bot UI на `overseas` отдельный Traefik, обслуживающий только этот проект.
6. **TLS — через Cloudflare DNS-01.** Traefik на `lighthouse` использует SAN для общих доменов, а Traefik на `overseas` выпускает отдельный сертификат для Telegram Promotion Bot UI.
7. **Netbird — приватная mesh-сеть между хостами.** Хосты видят друг друга по именам `lighthouse.netbird.cloud`, `g580.netbird.cloud`, `rpi3-22-137.netbird.cloud`, `rpi4.netbird.cloud`. Сейчас клиент Netbird ставится нативно в ОС; `common/netbird.compose.yml` — заготовка под контейнерный вариант.
8. **Секреты — `*.env.example` + локальный `*.env`.** Оба файла лежат в каталоге проекта. В Git добавляются шаблоны; вольюмы с локальными данными исключены через `.gitignore`.
9. **Развёртывание — вручную: `git pull` + `docker compose up -d` на каждом хосте.** Каждый compose автономен; автоматической доставки нет — CI/CD отложен в отдельную ветку (см. «Автоматическая доставка»).

## Структура репозитория

```
.
├── README.md                # этот файл
├── CONTRIBUTE.md            # правила внесения изменений
├── .gitignore               # глобальные исключения (.env и пр.)
├── common/                  # общие куски, переносимые на любой хост
│   ├── netbird.compose.yml
│   ├── netbird-client/netbird-client.env.example
│   ├── snowflake.compose.yml
│   └── urnetwork.compose.yml
├── lighthouse/              # VPS в облаке — публичный вход (Traefik) + статические стеки
│   ├── entrypoint/          # Traefik v3.3 + ACME/Cloudflare
│   ├── whaleharbor/         # сайт, syncthing relay/discovery, rustdesk, yggdrasil
│   ├── victorryakh/         # личная страница victorryakh.name
│   └── aiesecmoscow/        # planka, nocodb, hub-redirect
├── g580/                    # домашний «metal»-хост — тяжёлые/ёмкие сервисы
│   ├── aiesecmoscow/        # immich, homebox
│   ├── mediaserver/         # qbittorrent, jellyfin
│   ├── victorryakh/         # firefly
│   └── whaleharbor/         # uptime-kuma, prometheus, grafana
├── rpi3/
│   └── whaleharbor/         # Vaultwarden, ngIRCd
├── rpi4/                    # домашний мини-сервер — эксперименты/AI
│   ├── victorryakh/         # hermes, searxng + valkey, crawl4ai, litellm + postgres, hindsight + alloydb
│   └── whaleharbor/         # webdav для superproductivity (сервер синхронизации Super Productivity)
└── overseas/
    └── aiesecmoscow/        # aiesecmoscow-bot, telegram-promotion-bot-ui
```

## Сетевая схема

На схеме показан основной вход через `lighthouse:443` → Traefik → контейнеры. Telegram Promotion Bot UI принимает HTTPS напрямую через свой Traefik на `overseas:443`. Отдельному боту `aiesecmoscow-bot` нужен только исходящий доступ к Telegram.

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
            Netbird mesh (lighthouse ⇄ g580 ⇄ rpi3 ⇄ rpi4)
                 ▲                     ▲                     ▲
                 │                     │                     │
        ┌────────┴─────────┐  ┌────────┴─────────┐  ┌────────┴─────────┐
        │ g580             │  │ rpi3             │  │ rpi4             │
        │ immich, homebox   │  │ Vaultwarden      │  │ hermes (public)  │
        │ qbittorrent,      │  │ ngIRCd (LAN)     │  │ SearXNG + Valkey │
        │ jellyfin         │  └──────────────────┘  │ Crawl4AI, WebDAV │
        │                  │                        │ (LAN)            │
        └──────────────────┘                        └──────────────────┘
```

Внутри mesh Traefik обращается к контейнерам по адресам вида `http://<host>.netbird.cloud:<port>`. Эти адреса зафиксированы в `lighthouse/entrypoint/traefik.compose.yml → configs.traefik.content` (Immich `:2283`, Homebox `:3100`, Vaultwarden `:8000`, Hermes `:9119`).

## Сервисы, тенанты и домены

| Хост | Тенант | Сервис | Доступ | Домен / адрес |
|------|--------|--------|--------|---------------|
| lighthouse | entrypoint | Traefik v3.3 + ACME/Cloudflare | public | — |
| lighthouse | whaleharbor | Caddy + `website/caddy/index.html` | public | `whaleharbor.net` |
| lighthouse | whaleharbor | Syncthing relay + discovery (остановлены) | public при запуске | `syncthing.whaleharbor.net:22067/8443` |
| lighthouse | whaleharbor | RustDesk hbbs + hbbr (остановлены) | public при запуске (host net) | `rustdesk.whaleharbor.net` |
| lighthouse | whaleharbor | Yggdrasil-go (остановлен) | public при запуске (host net) | self-assigned ygg IPv6 · admin: Unix-сокет или `localhost:9001` |
| lighthouse | whaleharbor | OONI Probe | исходящие измерения | — |
| lighthouse | victorryakh | Caddy + `personal-site/caddy/index.html` | public | `victorryakh.name` |
| lighthouse | aiesecmoscow | Planka + Postgres | public | `planka.aiesecmoscow.whaleharbor.net` |
| lighthouse | aiesecmoscow | NocoDB + Postgres | public | `nocodb.aiesecmoscow.whaleharbor.net` |
| lighthouse | aiesecmoscow | hub-redirect (nginx) | public | `hub.aiesecmoscow.ru` |
| g580 | aiesecmoscow | Immich (server, ML, Redis, Postgres) | public (через Traefik) | `gallery.whaleharbor.net` |
| g580 | aiesecmoscow | Homebox | public (через Traefik) | `inventory.aiesecmoscow.whaleharbor.net` |
| g580 | whaleharbor | Uptime Kuma | public (через Traefik) | `uptime.whaleharbor.net` |
| g580 | whaleharbor | Grafana | public (через Traefik) | `monitor.whaleharbor.net` |
| g580 | whaleharbor | Prometheus | LAN | `:9090` |
| g580 | mediaserver | qBittorrent | LAN | `:8080` |
| g580 | mediaserver | Jellyfin | LAN (host net) | `:8096` |
| g580 | victorryakh | Firefly III + MariaDB + cron | LAN / Netbird | `:8085` |
| rpi3 | whaleharbor | Vaultwarden | public (через Traefik) | `vw.whaleharbor.net` |
| rpi3 | whaleharbor | ngIRCd | LAN | `rpi3.local:6667` (TCP) |
| rpi4 | victorryakh | Hermes (agent gateway) | public (через Traefik) | `hermes.whaleharbor.net` |
| rpi4 | victorryakh | SearXNG + Valkey | LAN | `:8080` |
| rpi4 | victorryakh | Crawl4AI | LAN | `:11235` |
| rpi4 | victorryakh | LiteLLM + Postgres (остановлены) | LAN при запуске | `:4000` |
| rpi4 | victorryakh | Hindsight + AlloyDB Omni (ScaNN) | loopback на `rpi4` | API `127.0.0.1:8888`, UI `127.0.0.1:9999` |
| common | whaleharbor | Snowflake proxy (Tor anti-censorship) | host net | без входящего порта — клиенты приходят через broker |
| common | whaleharbor | URnetwork provider | extender | `:443/tcp`, `:443/udp`, `:4053/udp` |
| rpi4 | whaleharbor | webdav (сервер синхронизации Super Productivity) | LAN | `:2345` |
| overseas | aiesecmoscow | [AIESEC Moscow Telegram Bot](https://github.com/aiesecmoscow/aiesecmoscow-bot) + SQLite | Telegram polling | — |
| overseas | aiesecmoscow | [Telegram Promotion Bot UI](https://github.com/aiesecmoscow/telegram-promotion-bot-ui) + Traefik | public HTTPS | `promotion-bot.aiesecmoscow.whaleharbor.net` |

Образ бота публично доступен в GHCR для `linux/amd64`. Для запуска на `overseas`
подготовьте env и каталоги из `overseas/aiesecmoscow`:

```bash
umask 077
cp aiesecmoscow-bot/aiesecmoscow-bot.env.example aiesecmoscow-bot/aiesecmoscow-bot.env
mkdir -p aiesecmoscow-bot/aiesecmoscow-bot/{assets,data}
```

Заполните `AIESECMOSCOW_BOT_TELEGRAM_TOKEN` и добавьте бота в администраторы
канала `@aiesecmoscow`. Положите раздаваемый файл в
`aiesecmoscow-bot/aiesecmoscow-bot/assets/` под именем из
`AIESECMOSCOW_BOT_SUBSCRIBE_FILE`. В стандартном rootful Docker пользователь
контейнера (UID/GID `1000:1000`) должен иметь доступ на чтение файла и запись в
`aiesecmoscow-bot/aiesecmoscow-bot/data/`, где хранится `aiesecmoscow.sqlite3`.
Затем выполните `docker compose up -d` из `overseas/aiesecmoscow`.

Для Telegram Promotion Bot UI на `overseas` (образы `linux/amd64`) из того же каталога:

```bash
umask 077
cp telegram-promotion-bot-ui/telegram-promotion-bot-ui.env.example telegram-promotion-bot-ui/telegram-promotion-bot-ui.env
cp telegram-promotion-bot-ui/promotion-bot-backend.env.example telegram-promotion-bot-ui/promotion-bot-backend.env
mkdir -p telegram-promotion-bot-ui/promotion-bot-traefik/acme
```

Заполните `API_ID` и `API_HASH` из `my.telegram.org` в `promotion-bot-backend.env`,
а также `PROMOTION_BOT_CF_DNS_API_TOKEN` с доступом на чтение зоны
`whaleharbor.net` и изменение её DNS-записей. Опубликуйте DNS-запись
`promotion-bot.aiesecmoscow.whaleharbor.net` на публичный адрес `overseas`
и убедитесь, что порты `80/tcp` и `443/tcp` свободны и доступны извне.
Запустите `docker compose up -d promotion-bot-traefik`: Compose поднимет
frontend и backend как зависимости. Состояние ACME хранится в
`telegram-promotion-bot-ui/promotion-bot-traefik/acme/`.

Для запуска Firefly III на `g580/victorryakh`
скопируйте `firefly/firefly.env.example` в `firefly/firefly.env`: задайте разные
случайные 32-символьные `APP_KEY` и `STATIC_CRON_TOKEN` и заполните `DB_PASSWORD`.
Compose передаёт один и тот же пароль приложению и MariaDB. `firefly/db.env`
нужен только для дополнительных настроек MariaDB.
В `firefly.compose.yml` задан `APP_URL=http://g580.netbird.cloud:8085`;
при развёртывании на другом хосте укажите его адрес в `environment`.
Затем из `g580/victorryakh` выполните `docker compose up -d`; cron обращается
к приложению ежедневно в 03:00 по времени контейнера.

Для запуска Hindsight в `rpi4/victorryakh` скопируйте оба шаблона из `hindsight/`
в файлы без суффикса `.example`. Задайте пароль БД в `hindsight.env`
(`openssl rand -hex 32`), ключ и имя модели LLM в `hindsight-app.env`. Затем выполните
`docker compose up -d hindsight-app`. При запуске всего тенанта включите профиль
`hindsight` через `docker compose --profile hindsight up -d`. Из контейнеров
этого тенанта API доступен по `http://hindsight-app:8888`.

Для запуска Crawl4AI скопируйте `rpi4/victorryakh/crawl4ai/crawl4ai.env.example`
в `crawl4ai.env` в том же каталоге, задайте случайный `CRAWL4AI_API_TOKEN`
и установите права `0600` на файл. Клиенты передают токен в заголовке
`Authorization: Bearer <токен>`.

Для запуска LiteLLM скопируйте `rpi4/victorryakh/litellm/litellm.env.example`
в `litellm.env` в том же каталоге, задайте ключи и URL-безопасный пароль БД
и установите права `0600` на файл. На существующей базе меняйте пароль роли
PostgreSQL вместе с `LITELLM_DB_PASSWORD`; сохраните действующий
`LITELLM_SALT_KEY`, чтобы не потерять доступ к сохранённым ключам провайдеров.

Cross-host маршруты (`immich`, `homebox`, `vaultwarden`, `hermes`, `kuma`, `grafana`) описаны статически в `lighthouse/entrypoint/traefik.compose.yml` — Traefik подхватывает их через `--providers.file.directory=/config/dynamic`.

## Домены и TLS

| Домен | Назначение |
|-------|------------|
| `whaleharbor.net` и `*.whaleharbor.net` | Главный публичный домен сети. Сертификат через `myresolver`. |
| `aiesecmoscow.whaleharbor.net` и `*.aiesecmoscow.whaleharbor.net` | Поддомен для рабочих сервисов AIESEC Moscow. |
| `promotion-bot.aiesecmoscow.whaleharbor.net` | Отдельный сертификат через Cloudflare DNS-01 на `overseas`. |
| `victorryakh.name` и `*.victorryakh.name` | Личный домен автора. |
| `hub.aiesecmoscow.ru` | Сторонний домен для hub-redirect (см. «Известные ограничения»). |

Traefik слушает entrypoint `web` (`:80`, 301-редирект на `websecure`) и `websecure` (`:443`, TLS). На `lighthouse` токен Cloudflare берётся из `lighthouse/entrypoint/traefik/traefik.env`, на `overseas` — из env модуля Telegram Promotion Bot UI.

## Развёртывание

Подразумевается, что на хосте уже установлены Docker Engine, Docker Compose v2 и Git, а на `lighthouse` дополнительно настроен Netbird-клиент, дающий хостнейм `lighthouse.netbird.cloud` (аналогично для `g580`, `rpi3` и `rpi4`).

### Свежий хост

```bash
sudo mkdir -p /opt/infra
sudo chown -R "$USER":"$USER" /opt/infra
git clone https://github.com/victorryakh/whaleharbor-infra.git /opt/infra
cd /opt/infra/<host>/<tenant>
# Для каждого нужного сервиса скопировать его *.env.example в *.env
# в том же каталоге и заполнить значения.
docker compose up -d
```

### Обновление вручную

При первом обновлении на модульную структуру сначала выполните [перенос данных и env](#первый-переход-на-модульную-структуру). При обычном обновлении указывайте имена сервисов, если часть модулей должна остаться выключенной:

Если на `g580` ещё работает удалённый из Compose Nextcloud, перед обновлением
из `/opt/infra/g580/mediaserver` остановите `docker compose stop nextcloud-app nextcloud-db`.
Обычный `docker compose up -d` эти контейнеры не остановит. Данные оставьте в `nextcloud/`.

```bash
cd /opt/infra && git pull
cd <node>/<tenant>
docker compose pull
docker compose up -d
```

Если обновление переносит настройку из рабочего env в `environment`, сравните
её значение на хосте со значением в Compose перед перезапуском.
Значение в `environment` имеет приоритет над `env_file`; перенесите свои
переопределения в Compose и удалите дубликаты из рабочего env.

Перед обновлением с обязательными проверками паролей заполните новые поля
в рабочих файлах. Для существующей БД укажите пароль, который она уже принимает:
перезапуск Compose не меняет пароль роли в БД.

| Сервис | Рабочий файл | Что заполнить |
| --- | --- | --- |
| NocoDB | `lighthouse/aiesecmoscow/nocodb/nocodb.env` | `NOCODB_DB_PASSWORD` и `NC_ADMIN_PASSWORD` |
| LiteLLM | `rpi4/victorryakh/litellm/litellm.env` | `LITELLM_DB_PASSWORD` |

Для новых БД NocoDB и LiteLLM используйте URL-безопасный пароль,
например 32 случайных байта в hex: он подставляется в строку подключения.
При проверке паролей выводите только результат: `docker compose config --quiet`.

### Первый переход на модульную структуру

1. На старой версии проверьте имя действующего Compose-проекта и реальные источники bind mounts. Особенно это важно для Vaultwarden на `rpi3`, который запускался из отдельного файла, и для каталогов, заданных через env, симлинки или точки монтирования.
2. Сохраните старую ревизию и рабочие env, остановите затронутые сервисы из старой конфигурации и сделайте резервную копию данных с сохранением владельца и прав. Для сайта Whaleharbor сохраните также локальные файлы в `website/`, включая игнорируемые изображения.
3. Обновите checkout. Скопируйте данные и рабочие env по таблице, сохраняя старые копии до проверки. Для уже заполненного каталога назначения сначала разберите расхождение; файлы сайта, уже отслеживаемые по новому пути, берите из новой ревизии.
4. В корне каждого затронутого тенанта выполните `docker compose config --quiet` и проверьте новые источники bind mounts и наличие прежних данных. Запустите `docker compose up -d`; если часть сервисов должна остаться остановленной, укажите имена нужных сервисов. Проверьте `docker compose ps` и приложенческие данные. При откате остановите новый стек; если он уже принял записи, сохраните их перед возвратом старой конфигурации и данных.

Все пути в таблице указаны **от каталога тенанта**:

| Тенант | Старый путь → новый путь |
| --- | --- |
| `g580/aiesecmoscow` | `immich/model-cache/` → `immich/immich-machine-learning/`; `immich/postgres/` → `immich/database/`; `immich/library/` → `immich/immich-server/` только при локальном хранении фото |
| `g580/mediaserver` | `qbittorrent-data/` → `qbittorrent/qbittorrent/`; `jellyfin-config/` → `jellyfin/jellyfin/config/`; `jellyfin-cache/` → `jellyfin/jellyfin/cache/`; `nextcloud-data/` → `nextcloud/nextcloud-app/`; `nextcloud-db/` → `nextcloud/nextcloud-db/` |
| `g580/victorryakh` | `firefly/firefly-app.env` → `firefly/firefly.env`; `firefly/firefly-db.env` → `firefly/db.env`; `firefly/upload/` → `firefly/app/` |
| `g580/whaleharbor` | `kuma/` → `uptime-kuma/uptime-kuma/`; `prometheus/data/` → `prometheus/prometheus/`; `grafana/data/` → `grafana/grafana/` |
| `lighthouse/aiesecmoscow` | `nocodb/app-data/` → `nocodb/nocodb-app/`; `nocodb/db-data/` → `nocodb/nocodb-db/`; `planka/app-data/` → `planka/planka-app/`; `planka/db-data/` → `planka/planka-db/` |
| `lighthouse/entrypoint` | `entrypoint.env` → `traefik/traefik.env`; `acme/` → `traefik/traefik/` |
| `lighthouse/victorryakh` | `static/` → `personal-site/caddy/`. Перенесите содержимое, которое сейчас раздаёт Caddy; не подменяйте его содержимым сабмодуля `website/` без проверки. |
| `lighthouse/whaleharbor` | Локальные файлы из `website/` → `website/caddy/`; `yggdrasil/data/` → `yggdrasil/yggdrasil/` |
| `rpi3/whaleharbor` | `vaultwarden/data/` → `vaultwarden/vaultwarden/` |
| `rpi4/victorryakh` | `hermes/data/` → `hermes/hermes/`; `litellm/postgres/` → `litellm/litellm-db/`; `searxng/core-config/` → `searxng/searxng-core/config/`; `searxng/core-data/` → `searxng/searxng-core/data/`; `searxng/valkey-data/` → `searxng/searxng-valkey/` |

Для Immich после переноса локальной БД замените `DB_DATA_LOCATION=./postgres` на `DB_DATA_LOCATION=./database` в рабочем `immich/immich.env`. Если локальные фото перенесены из `library/`, укажите `UPLOAD_LOCATION=./immich-server`. Внешние пути к данным Immich, общий `media/` в `g580/mediaserver` и `rustdesk/data/` остаются на своих местах.

Если хост ещё на версии до переименования env, используйте его фактические рабочие файлы: `immich/.env` → `immich/immich.env`, `grafana/.env` → `grafana/grafana.env`, `.planka.env` → `planka/planka.env`, `.env` в `lighthouse/entrypoint/` → `traefik/traefik.env`, `hermes/.env` → `hermes/hermes.env`, `litellm/.env` → `litellm/litellm.env`.

#### `g580`: перенос выполнен 2026-12-11

`/opt/infra` обновлён с `72eadd2` до `1a0fd67` через Git bundle. Immich и Homebox переведены из отдельных проектов в `g580/aiesecmoscow`; `mediaserver` и `whaleharbor` сохранили имена проектов. Все 12 контейнеров этих трёх тенантов работают из корневых `compose.yml` на прежних образах. Firefly на момент этого переноса ещё не был развёрнут.

Homebox использует заполненную базу `/opt/infra/g580/aiesecmoscow/homebox/homebox/` с 5 пользователями, 4 группами и 162 вложениями. Пустая база из `/opt/whaleharbor` сохранена отдельно. Фото Immich остались на `/mnt/sdc3/aiesecmoscow/photos`, общий каталог `mediaserver/media/` остался на месте. Данные Valkey для Immich перенесены в новый том.

После запуска сверены строки в проверенных таблицах Postgres Immich и Nextcloud. Проверены HTTP на локальных портах, HTTPS Immich, Homebox, Uptime Kuma и Grafana, а также чтение исторических метрик Prometheus. На `g580` архивы данных, `data/SHA256SUMS`, прежние env и конфигурации для отката лежат в `~/infra-backups/g580-compose-20261211T025142Z.e4J0qP/`.

#### `lighthouse`: перенос выполнен 2026-12-11

`/opt/infra` обновлён с `56920f5` до `1a0fd67` через Git bundle. Traefik, оба сайта Caddy и стек AIESEC Moscow работают с новыми путями. Traefik использует прежнюю bridge-сеть `entrypoint_default` и направляет запросы к Vaultwarden на `rpi3-22-137.netbird.cloud:8000`.

У NocoDB и Planka количество строк совпало во всех проверенных таблицах Postgres. Planka сохранила четыре тома вложений и ресурсов. Проверены оба сайта и изображения Whaleharbor, HTTPS-ответы приложений AIESEC Moscow и `/alive` Vaultwarden. У `hub.aiesecmoscow.ru` сертификат был просрочен до переноса; редирект отвечает HTTP 301. Маршруты к `g580` возвращали HTTP 502 до и после переключения, когда порты на `g580` были недоступны.

RustDesk, Syncthing и Yggdrasil оставлены выключенными. При обновлении `lighthouse/whaleharbor` запускайте `docker compose up -d caddy`. На `lighthouse` не используйте `--remove-orphans`: в проектах остаются `ntfy` и `authelia`, которых нет в новых модулях. `ntfy` продолжает обслуживать `push.whaleharbor.net`; Authelia уже перезапускалась с ошибкой до переноса.

Snowflake переведён из `common` в проект `net-whaleharbor-snowflake` с прежним образом `v2.15.4`. Старый контейнер остановлен. Метрики проверены на `http://lighthouse.netbird.cloud:9999/internal/metrics`.

Архивы данных, контрольные суммы и Compose-конфигурации для отката лежат на `lighthouse` в `~/infra-backups/lighthouse-modular-20261211T025248Z.FLprW4/`.

#### Vaultwarden на `rpi3`: перенос выполнен 2026-12-11

Vaultwarden запущен из `/opt/infra/rpi3/whaleharbor/compose.yml` в прежнем проекте `whaleharbor`. Данные перенесены в `vaultwarden/vaultwarden/`, старый каталог `vaultwarden/data/` сохранён. На `rpi3` архив данных, контрольная сумма и рабочий Compose-файл для отката лежат в `~/infra-backups/rpi3-vaultwarden-20261211T021925Z.o4WvaK/`.

Порт хоста `8000` ведёт на порт `80` контейнера. После переноса контейнер перешёл в `healthy`, проверка целостности SQLite прошла, количество записей в проверенных таблицах совпало. `/alive` вернул HTTP 200 по `http://rpi3.local:8000/alive` и `https://vw.whaleharbor.net/alive`.

#### ngIRCd на `rpi3`

Модуль `ngircd.compose.yml` подключён к общему проекту `whaleharbor`. [Конфигурация ngIRCd](rpi3/whaleharbor/ngircd/ngircd/ngircd.conf) хранится в Git: серверных операторов нет, а клиенты автоматически входят в постоянный канал `#general`. На `rpi3` резервная копия прежней конфигурации лежит в `~/infra-backups/rpi3-ngircd-20261211T022913Z.ysS8GE/`.

#### `rpi4`: перенос выполнен 2026-12-11

`/opt/infra` обновлён с `6bbdf6d` до `e52e5ad`. Hermes, SearXNG и Valkey запущены с новыми bind mounts. После переноса проверены панель Hermes через публичный домен, SearXNG на `:8080`, `PING` Valkey, `/health` Crawl4AI и запрос аутентификации WebDAV на `:2345`.

Прежние каталоги и env сохранены. Резервная копия перед переносом лежит на `rpi4` в `~/infra-rpi4-migration-2026-12-11.PKTeOP/data.tar`. Ревизия доставлена через Git bundle: GitHub отклонил SSH-аутентификацию с хоста.

Данные и env LiteLLM перенесены; LiteLLM и его Postgres остаются остановленными. Пока они не нужны, в `rpi4/victorryakh` запускайте рабочие сервисы командой `docker compose up -d hermes searxng-core searxng-valkey crawl4ai`. Для включения LiteLLM используйте `docker compose up -d litellm-app`, чтобы Compose применил новые пути.

### Поднятие всего стека на хосте

Каждый тенант на хосте автономен. Чтобы поднять, например, всё `lighthouse/aiesecmoscow`, достаточно перейти в `lighthouse/aiesecmoscow/` и выполнить `docker compose up -d` — `include:` соберёт все подстекли. Полный проход используйте только там, где нужно запустить все модули и удалить контейнеры, отсутствующие в Compose. Для `lighthouse` см. инструкции в записи о переносе выше.

```bash
cd /opt/infra
find "$(hostname -s)" -mindepth 2 -maxdepth 2 -type f -name compose.yml -print0 \
  | xargs -0 -r -I{} sh -c 'cd "$(dirname "$1")" && docker compose pull && docker compose up -d --remove-orphans' sh '{}'
```

(`-name compose.yml` — точное совпадение имени, поэтому include-модули `*.compose.yml` пропускаются.)

Если RustDesk, Syncthing, Yggdrasil, Homebox или Immich ещё запущены отдельными Compose-проектами из прежних подкаталогов, остановите их оттуда до обновления checkout. Затем перенесите данные по таблице выше и запустите стек из корня тенанта.

### Автоматическая доставка

GitHub Actions проверяет структуру репозитория и сборку Compose. Развёртывание выполняется вручную на каждом хосте; материалы для автодеплоя остаются в ветке [`feat/cicd-parked`](https://github.com/victorryakh/whaleharbor-infra/tree/feat/cicd-parked).

## Как добавить новый сервис

1. Выбрать хост и тенант. Если подходящего каталога нет — создать `<host>/<tenant>/`.
2. Добавить сервис в существующий подходящий `<project>.compose.yml` или создать новый модуль и подключить его через `include:` в корневом `compose.yml`.
3. **Секреты и данные.** Если нужен env, добавить в `<project>/` шаблон `<service>.env.example` или общий `<project>.env.example`. Рабочий env создаётся локально. Данные для bind mount хранить в `<project>/<service>/` и исключить через `.gitignore`. Подробности и исключения — в [CONTRIBUTE.md](CONTRIBUTE.md#6-секреты-и-gitignore).
4. **Если сервис должен быть виден снаружи и живёт на `lighthouse`:**
   - навесить labels:
     ```
     traefik.enable=true
     traefik.http.routers.<name>.rule=Host(`<fqdn>`)
     traefik.http.routers.<name>.entrypoints=websecure
     traefik.http.routers.<name>.tls.certresolver=myresolver
     ```
   - для Docker-маршрутизации явно подключить контейнер к `entrypoint_default` (см. CONTRIBUTE.md §4).
5. **Если сервис живёт на другом хосте (`g580`, `rpi3`, `rpi4`):**
   - открыть порт контейнера на хосте (`ports: ...`);
   - добавить в `lighthouse/entrypoint/traefik.compose.yml → configs.traefik.content` блок:
     ```
     http.routers.<name>.rule = "Host(`<fqdn>`)"
     http.routers.<name>.service = "<name>"
     http.routers.<name>.entryPoints = ["websecure"]
     http.routers.<name>.tls.certResolver = "myresolver"
     http.services.<name>.loadBalancer.servers = [{ url = "http://<host>.netbird.cloud:<port>" }]
     ```
   - при необходимости — добавить домен в SAN-лист `--entrypoints.websecure.http.tls.domains[0]` (main + sans).
6. Вписать сервис в таблицу «Сервисы, тенанты и домены» этого README.
7. По возможности использовать штатный `HEALTHCHECK` образа или задать `healthcheck.test` средствами образа. Сервис можно добавить и без проверки. См. [CONTRIBUTE.md](./CONTRIBUTE.md#healthchecks).

## Секреты и данные

- Шаблон `*.env.example` хранится в каталоге проекта. Секретные значения оставляются пустыми.
- Рабочий `*.env` хранится там же и исключён корневым `.gitignore`.
- Homebox читает `HBOX_AUTH_API_KEY_PEPPER` из `g580/aiesecmoscow/homebox/homebox.env`. Для существующего инстанса перенесите действующее значение: его смена делает ранее выпущенные API-ключи недействительными.
- `mcp_settings.json` для MCPHub идёт по той же схеме: `mcp_settings.json.example` в репозитории, `mcp_settings.json` локально.
- Пути к вольюмам с данными (Postgres, SQLite, фото, конфиги) исключены корневым `.gitignore`.
- ACME-сертификаты Traefik лежат в `lighthouse/entrypoint/traefik/traefik/` (исключено).

## Покрытие healthcheck

Бейдж показывает долю долгоживущих сервисов в `main`, для которых есть проверка
в Compose или в закреплённом образе. В расчёт входят `common/`, профили и остановленные
сервисы. Отсутствие проверки и снижение процента не блокируют коммит или PR.
Текущий статус контейнеров смотрите на хосте через `docker compose ps`.
[Методика и локальный запуск](./scripts/healthcheck/README.md) ·
[Отчёты GitHub Actions](https://github.com/victorryakh/whaleharbor-infra/actions/workflows/healthcheck-coverage.yml).

## Состав и уязвимости контейнеров

[Container SBOM](./scripts/sbom/README.md) формирует перечень пакетов по закреплённым
образам из Compose в форматах Syft JSON и CycloneDX. [Container vulnerabilities](./scripts/vulnerabilities/README.md)
проверяет готовый снимок через Grype. В GitHub Actions доступны сводки и артефакты за 30 дней.

Покрытие относится к декларациям Git. Локальные сборки и неподключённые модули
перечислены отдельно. Проверка известных уязвимостей не определяет наличие вредоносного ПО.

## Известные ограничения и TODO

2. `hub-redirect.compose.yml` обслуживает `hub.aiesecmoscow.ru`, которого нет в SAN-листе Traefik. Либо добавить домен в DNS-зону и SAN, либо задокументировать ограничение.
3. Traefik dashboard слушает `127.0.0.1:8080` с `--api.insecure=true` — доступен только на loopback `lighthouse`. Снаружи не открыт.
4. `rpi4/victorryakh/hermes/Dockerfile.hermes` и `entrypoint.sh` содержат закомментированные заготовки для аутентификации `gh`/`glab` — TODO на случай интеграции с GitLab.
5. `common/netbird.compose.yml` пока не подключён к стекам хостов. Задел под контейнерный вариант Netbird (сейчас клиент ставится нативно в ОС).
6. `common/snowflake.compose.yml` запускается отдельно, как проект `net-whaleharbor-snowflake`. При переходе со старого проекта `common` сначала остановите старый контейнер Snowflake. Метрики прокси доступны на порту `9999` по пути `/internal/metrics`.
