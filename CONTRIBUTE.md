# Вклад в net.whaleharbor / infra

Этот документ фиксирует правила, по которым стоит добавлять и изменять сервисы в репозитории. Нормализует стиль, чтобы каждое изменение проходило локальную валидацию и не ломалось при ручном развёртывании.

> Шпаргалка «как добавить новый сервис» продублирована в `README.md` (`Как добавить новый сервис`) — она остаётся точкой входа; здесь — нормативная база.

---

## 1. Структура каталога сервиса

- **Хост = каталог верхнего уровня.** `lighthouse/`, `g580/`, `rpi4/` — корни соответствующих машин. Внутри — подкаталоги-тенанты.
- **Тенант = владелец/проект.** `victorryakh` (личное), `whaleharbor` (общесетевое), `aiesecmoscow` (рабочее), `mediaserver` (домашний медиастек). Имя тенанта — префикс compose-проекта и метка в домене.
- **Полный путь:** `<host>/<tenant>/<service>/` (для односервисного тенанта) или `<host>/<tenant>/` (для многосервисного тенанта с `compose.yml` в корне и `include:`-модулями рядом).

### Многосервисный тенант: один стиль на тенант

Используйте **один** из двух стилей; не смешивайте в одном тенанте:

| Стиль | Когда | Пример |
|-------|-------|--------|
| **Root + `*.compose.yml`** | Модули лежат рядом с `compose.yml`, импортируются через `include: - path:` | `lighthouse/aiesecmoscow/` |
| **Root + `<service>/compose.yml`** | У каждого сервиса свой подкаталог с собственным `compose.yml` | `lighthouse/whaleharbor/{kuma,syncthing,rustdesk}/` |

> В `lighthouse/whaleharbor/` сейчас смешаны оба стиля (root `*.compose.yml` для kuma/website + subdir `compose.yml` для syncthing/rustdesk). Это **drift**, который план фиксирует как «допустимо в рамках исторического наследия»; новые модули приводятся к единому стилю при ближайшем изменении.

---

## 2. Именование файлов

| Файл | Назначение |
|------|-----------|
| `compose.yml` | Root-файл тенанта. Точное имя — иначе сплошной проход по хосту (`find … -name compose.yml`) его не подхватит. |
| `<service>.compose.yml` | Модуль, подключаемый через `include:` из root. |
| `<service>/compose.yml` | Альтернативный вариант — модуль в собственном подкаталоге. |
| `env.example` | Bare-форма, единая на тенант. Используется в `common/`, `lighthouse/entrypoint/`, `g580/aiesecmoscow/immich/`. |
| `<service>.env.example` | Допустимо только если в одном тенанте несколько сервисов с разными env-пространствами (например, `.planka.env` / `.docmost.env`). |
| `<service>.env` | Реальный секретный файл. Не коммитится (см. `.gitignore`). |
| `env.example` + `.env` (dotfile-style) | Тоже допустимо (как в `lighthouse/aiesecmoscow/.planka.env` / `.docmost.env`). Главное — не смешивать bare и dotfile для одного сервиса. |

> Если переименовываете `*.env.example` ↔ `env.example`, проверьте `git grep` на старые ссылки в `compose.yml`:

---

## 3. Стиль YAML

- **Отступ — 2 пробела.** 4 пробела и табы — запрещены.
- **Без `version:`** в compose-файлах (поле устарело в Compose v2).
- **`include:` — только новая форма:**
  ```yaml
  include:
    - path:
      - ./mod1.compose.yml
      - ./mod2.compose.yml
  ```
- **Trailing spaces** в YAML-строках запрещены (проверять `grep -n ' $' файл`).

---

## 4. Traefik-лейблы

Сервисы на `lighthouse` используют **docker-labels** для маршрутизации; cross-host сервисы (`immich`, `homebox`, `hermes`) — статические TOML-роутеры в `lighthouse/entrypoint/compose.yml`.

### Минимальный набор лейблов для docker-routing

Эталонный блок — `lighthouse/_common/traefik-labels.yml`. Скопируйте его в свой compose-файл, замените `<name>` и `<fqdn>`:

```yaml
labels:
  - "traefik.enable=true"
  - "traefik.http.routers.<name>.rule=Host(`<fqdn>`)"
  - "traefik.http.routers.<name>.entrypoints=websecure"
  - "traefik.http.routers.<name>.tls.certresolver=myresolver"
```

`<name>` — стабильный идентификатор роутера; `${COMPOSE_PROJECT_NAME}-<service>` для уникальности в проектах с include-модулями.

> **Почему это не DRY через YAML-anchor.** Docker Compose не поддерживает merge YAML-списков через `<<:` — merge key работает только для mappings. Блок повторяется в каждом сервисе с подстановкой `<name>`/`<fqdn>`. Файл `_common/traefik-labels.yml` существует как канонический сниппет, а не как активный anchor.

### Сеть

Traefik и все сервисы на `lighthouse` подключены к **одной общей внешней сети** `entrypoint_default` (объявлена в `lighthouse/entrypoint/compose.yml`, создаётся вручную на хосте командой `docker network create entrypoint_default`).

Каждый тенант на `lighthouse` декларирует её у себя в root-`compose.yml`:

```yaml
networks:
  entrypoint_default:
    external: true
```

И **каждый сервис** тенанта обязан явно присоединиться к ней:

```yaml
services:
  <service>:
    networks:
      - entrypoint_default
```

Модули `<service>.compose.yml` дополнительно объявляют сеть у себя на верхнем уровне — иначе они не проходят `scripts/validate-compose.sh`, который проверяет каждый файл standalone:

```yaml
networks:
  entrypoint_default:
    external: true
```

> **Почему нужны оба блока.** Top-level `networks:` — это только декларация доступной сети, она ни к чему не подключает. Сервис без своего `networks:` попадает в неявную сеть `<tenant>_default`. Traefik берёт адрес бэкенда из первой сети контейнера (`pkg/provider/docker → getIPAddress`), поэтому при расхождении сетей он дёргает IP чужого docker-моста, а `DOCKER-ISOLATION-STAGE-*` дропает такой трафик — отсюда `504 ... i/o timeout`.

> Старые per-tenant сети (`<tenant>_default`) больше не используются — единая сеть устраняет необходимость править `entrypoint/compose.yml` при добавлении нового тенанта. БД/Redis тенанта тоже переводятся на `entrypoint_default`, иначе приложение перестанет видеть их.

Проверка после правки:

```bash
docker compose config --format json | jq '.services | to_entries[] | {(.key): (.value.networks | keys)}'
```

Все сервисы должны показывать `["entrypoint_default"]`.

### Cross-host

Для сервисов на `g580` / `rpi4` — открыть порт контейнера на хосте (`ports: ...`) и добавить блок в `lighthouse/entrypoint/compose.yml → configs.traefik.content`:

```toml
http.routers.<name>.rule = "Host(`<fqdn>`)"
http.routers.<name>.service = "<name>"
http.routers.<name>.entryPoints = ["websecure"]
http.routers.<name>.tls.certResolver = "myresolver"
http.services.<name>.loadBalancer.servers = [{ url = "http://<host>.netbird.cloud:<port>" }]
```

Не забыть про домен в SAN-листе Traefik (`entrypoint/compose.yml` → `--entrypoints.websecure.http.tls.domains`).

---

## 5. Политики сервисов

### `restart:`

- **По умолчанию `unless-stopped`.** Осознанные исключения (`always`) — помечать комментарием.

### Healthchecks

- **Postgres-сервисы обязаны** иметь healthcheck по образцу `lighthouse/aiesecmoscow/planka.compose.yml:27-31`:
  ```yaml
  healthcheck:
    test: ["CMD-SHELL", "pg_isready -U <user> -d <db>"]
    interval: 10s
    timeout: 5s
    retries: 5
  ```

### `network_mode: host`

- Допустимо **только** с поясняющим комментарием:
  ```yaml
  # host network intentional: <причина>
  network_mode: host
  ```
  Причины: TURN/STUN (rustdesk-hbbr), прямой доступ к сетевым интерфейсам хоста (jellyfin hw-transcoding), VPN-туннель (netbird-client).

### Монтирование Docker socket

- **Всегда с `:ro`**:
  ```yaml
  - /var/run/docker.sock:/var/run/docker.sock:ro
  ```

### Pin образа

- Избегать `:latest`, если есть стабильная версия.

---

## 6. Секреты и `.gitignore`

- Шаблон: `*.env.example` рядом с compose-файлом; реальный `*.env` — локально, не коммитится.
- Вольюмы с данными (Postgres, SQLite, фото, конфиги) — в `.gitignore` соответствующего хоста/тенанта.
- ACME-сертификаты Traefik — в `lighthouse/entrypoint/acme/` (исключено).
- Шаблон `.gitignore` для нового тенанта:
  ```gitignore
  .env
  *.env
  !*.env.example
  data/
  !data/.gitkeep
  ```

---

## 7. README

После добавления или удаления сервиса **обязательно**:

1. Обновить таблицу «Сервисы, тенанты и домены» (`README.md:71-93`).
2. Если сервис публичный и cross-host — добавить маршрут в `lighthouse/entrypoint/compose.yml` и SAN-лист.
3. Если у сервиса есть домен — добавить в таблицу «Домены и TLS» (`README.md:99-103`).

---

## 8. Валидация перед коммитом (pre-commit)

Перед коммитом запускается pre-commit-хук (см. `.pre-commit-config.yaml` в корне):

- `docker compose config --quiet` для каждого `compose.yml` и `*.compose.yml`.
- Хук требует Docker Engine + Compose v2 локально. Если их нет — установить или запустить вручную:
  ```bash
  find . \( -name 'compose.yml' -o -name '*.compose.yml' \) -not -path './.git/*' \
    -exec sh -c 'cd "$(dirname "$1")" && docker compose -f "$(basename "$1")" config --quiet' _ {} \;
  ```

Коммит невозможен, если хотя бы один файл невалиден — это автоматически закрывает класс ошибок «не выровнены отступы», «битая ссылка в `include:`», «отсутствует том».

---

## 9. Известные ограничения и drift

- **`hub.aiesecmoscow.ru`** отсутствует в SAN-листе Traefik — TODO, требует решения по DNS/Cloudflare-токенам (см. `README.md:190`).
- **Inlined-секреты** в `nocodb.compose.yml`, `homebox/compose.yml`, `docmost.compose.yml`, `mediaserver/compose.yml` — отдельный план с ротацией значений.
- **`g580/aiesecmoscow/immich/.env`** — коммит секрета; см. `README.md:188`.
- **Стиль каталогов в `lighthouse/whaleharbor/`** — смешение root-modules и subdir-modules; допустимо в рамках исторического наследия.
