# Вклад в net.whaleharbor / infra

Этот документ фиксирует правила, по которым стоит добавлять и изменять сервисы в репозитории. Нормализует стиль, чтобы каждое изменение проходило локальную валидацию и не ломалось при ручном развёртывании.

> Шпаргалка «как добавить новый сервис» продублирована в `README.md` (`Как добавить новый сервис`) — она остаётся точкой входа; здесь — нормативная база.

---

## 1. Структура каталога сервиса

- **Узел** — каталог хоста: `lighthouse/`, `g580/`, `rpi3/`, `rpi4/`, `overseas/`. `common/` содержит общие самостоятельные Compose-файлы и не считается узлом; каталоги узла с префиксом `_` зарезервированы для вспомогательных файлов.
- **Тенант** — точка запуска Compose на узле, например `victorryakh`, `whaleharbor`, `aiesecmoscow` или `mediaserver`.
- **Проект** — модуль `<project>.compose.yml` с одним или несколькими сервисами. `<service>` — точный ключ сервиса в его `services:`.

```text
<node>/
  <tenant>/
    compose.yml  # подключает каждый соседний модуль ровно один раз; без services:
    <project>.compose.yml
    <project>/
      <service>.env          # рабочий env; вместо него допустим <project>.env
      <service>.env.example  # отслеживаемый шаблон соответствующего env
      <service>/             # локальные данные сервиса для bind mount
```

Корневой `compose.yml` может содержать общие `networks:`, `configs:` и другие объявления. Подкаталоги нужны только при наличии файлов или локальных данных; `.gitkeep` не используется.

---

## 2. Именование файлов

| Файл | Назначение |
|------|-----------|
| `compose.yml` | Root-файл тенанта. Точное имя — иначе сплошной проход по хосту (`find … -name compose.yml`) его не подхватит. |
| `<project>.compose.yml` | Модуль рядом с `compose.yml` тенанта, подключаемый через его `include:`. |
| `<project>/<service>.env` | Рабочий env отдельного сервиса, если он нужен. Можно использовать `<project>/<project>.env` для всего модуля. Игнорируется Git. |
| `<project>/<name>.env.example` | Отслеживаемый шаблон для соответствующего `<name>.env`, без секретных значений. |

---

## 3. Стиль YAML

- **Отступ — 2 пробела.** 4 пробела и табы — запрещены.
- **Начало файла — `---`.** Маркер YAML-документа должен стоять с первой строки.
- **Без `container_name:` и `hostname:`** в compose-файлах.
- **Без `version:`** в compose-файлах (поле устарело в Compose v2).
- **`environment:` — только [YAML mapping](https://docs.docker.com/compose/how-tos/environment-variables/set-environment-variables/).** Используйте `ИМЯ: "значение"`. Все значения заключайте в двойные кавычки, включая числа, логические значения, пустые строки и выражения `${...}`:
  ```yaml
  environment:
    APP_PORT: "8080"
    FEATURE_ENABLED: "true"
    APP_LABEL: ""
    LOG_LEVEL: "${LOG_LEVEL:-info}"
  ```
- **`include:` — форма с `path:`.** Модули с межмодульными зависимостями указывайте в одном списке:
  ```yaml
  include:
    - path:
        - ./mod1.compose.yml
        - ./mod2.compose.yml
  ```
  По умолчанию относительные пути модуля считаются от каталога тенанта. Если базой должен быть каталог проекта, укажите `project_directory: ./<project>`. Для `${...}` из файла укажите общий `<project>.env` в `env_file` записи `include:` (пример: `g580/aiesecmoscow/compose.yml`).
- **Trailing spaces** в YAML-строках запрещены (проверять `grep -n ' $' файл`).

---

## 4. Traefik-лейблы

Сервисы на `lighthouse` используют **docker-labels** для маршрутизации; cross-host сервисы (`immich`, `homebox`, `hermes`) — статические TOML-роутеры в `lighthouse/entrypoint/traefik.compose.yml`.

### Минимальный набор лейблов для docker-routing

Добавьте блок в определение сервиса, заменив `<name>` и `<fqdn>`:

```yaml
labels:
  - "traefik.enable=true"
  - "traefik.http.routers.<name>.rule=Host(`<fqdn>`)"
  - "traefik.http.routers.<name>.entrypoints=websecure"
  - "traefik.http.routers.<name>.tls.certresolver=myresolver"
```

`<name>` — стабильный идентификатор роутера; `${COMPOSE_PROJECT_NAME}-<service>` для уникальности в проектах с include-модулями.

Compose-лейблы в форме списка указываются отдельно у каждого сервиса.

### Сеть

Для единообразия модулей предпочитайте общую сеть Compose-проекта (`default`).
Отдельную сеть объявляйте только при необходимости, например для изоляции
сервисов или подключения к внешней сети.

Docker-маршрутизация Traefik на `lighthouse` использует общую сеть `entrypoint_default` (см. `lighthouse/entrypoint/traefik.compose.yml`). Сервисы с `network_mode: host` к ней не добавляются.

Объявите сеть в собранной конфигурации тенанта — в его `compose.yml` или в подключаемом модуле:

```yaml
networks:
  entrypoint_default:
    external: true
```

Явно подключите к ней сервисы, которым нужна эта сеть:

```yaml
services:
  <service>:
    networks:
      - entrypoint_default
```

Верхнеуровневый `networks:` объявляет сеть. Подключение контейнера задаётся в `networks:` самого сервиса.

Проверка после правки:

```bash
docker compose config --format json | jq '.services | to_entries[] | {(.key): (.value.networks // {} | keys)}'
```

У сервисов, маршрутизируемых через Docker-провайдер Traefik, в списке должна быть `entrypoint_default`.

### Cross-host

Для сервисов на другом узле откройте порт контейнера на хосте (`ports: ...`) и добавьте блок в `lighthouse/entrypoint/traefik.compose.yml → configs.traefik.content`:

```toml
http.routers.<name>.rule = "Host(`<fqdn>`)"
http.routers.<name>.service = "<name>"
http.routers.<name>.entryPoints = ["websecure"]
http.routers.<name>.tls.certResolver = "myresolver"
http.services.<name>.loadBalancer.servers = [{ url = "http://<host>.netbird.cloud:<port>" }]
```

Добавьте домен в SAN-лист Traefik, если его не покрывает действующий сертификат.

---

## 5. Политики сервисов

### Docker labels Whaleharbor

Метки `net.whaleharbor.*` описывают сервисы для инвентаризации, каталога Whaleharbor и анализа рисков при обновлениях. Указывайте их в `services.<service>.labels` соответствующего модуля `*.compose.yml` в форме списка строк `"ключ=значение"`. Метки могут соседствовать с метками Traefik.

| Метка | Описание | Значения / формат |
|---|---|---|
| `net.whaleharbor.id` | Стабильный идентификатор логического приложения, не зависящий от имени контейнера, версии и хоста. | Строчные латинские буквы, цифры, дефисы и разделитель `.`; например, `aiesecmoscow.planka`. Уникален для логических приложений в Whaleharbor. |
| `net.whaleharbor.name` | Человекочитаемое название приложения. | Непустая строка; например, `Planka`. |
| `net.whaleharbor.description` | Краткое описание назначения приложения. | Одна строка, одно короткое предложение; без переводов строки и развёрнутых текстов. |
| `net.whaleharbor.upstream` | Ссылка на официальный исходный проект, используемая в том числе при поиске сведений об обновлениях. | Абсолютный URL (HTTPS) репозитория исходного кода или официального сайта проекта. |
| `net.whaleharbor.icon` | Ссылка на изображение иконки приложения для каталога. | Абсолютный URL (HTTPS) изображения иконки (SVG, PNG, WebP и т. п.), а не название иконки или URL страницы с изображением. |
| `net.whaleharbor.audience` | Целевая аудитория сервиса. | `personal` — администратор; `friends` — друзья; `family` — семья; `ngo` — НКО; `community` — сообщество; `public` — широкая аудитория. Допустимо несколько значений через запятую без пробелов. |
| `net.whaleharbor.catalog.visibility` | Видимость записи в каталоге. | `public` — публичный каталог; `private` — только закрытый каталог; `hidden` — не отображать в каталоге. При отсутствии метки запись не публикуется. |
| `net.whaleharbor.criticality` | Критичность сервиса с точки зрения последствий простоя или нарушения его работы. | `low` — незначительные последствия; `medium` — ощутимое, но ограниченное нарушение работы; `high` — существенное нарушение важных функций; `critical` — отказ ключевой инфраструктуры или наиболее серьёзные последствия. |
| `net.whaleharbor.state` | Наличие значимого постоянного состояния, которое необходимо сохранять при обновлении или восстановлении. | `stateless` — контейнер можно восстановить из образа и конфигурации без потери значимых данных; `stateful` — требуется сохранить данные (например, БД, загруженные файлы или иное невоспроизводимое состояние). |

Правила применения:

- Для компонентов одного приложения (например, приложения и его БД) используйте общий `id`. Вспомогательные контейнеры, которые не должны отображаться отдельно, помечайте `catalog.visibility=hidden`. Критичность и состояние определяйте для каждого контейнера отдельно.
- `audience` описывает назначение, а `catalog.visibility` — публикацию метаданных, но ни одна из этих меток не меняет фактические права доступа к сервису.
- Не включайте в метки секреты, внутренние адреса и сведения, не предназначенные для публикации. Публичный каталог должен использовать только явно разрешённые поля.
- Классифицируйте состояние по необходимости сохранения данных, а не только по наличию `volumes:`: воспроизводимый кеш сам по себе не делает сервис `stateful`.
- Метки `criticality` и `state` служат входными данными для будущего анализа обновлений; сами по себе не разрешают автоматическое обновление и не являются политикой CI/CD.

Пример блока меток для условного приложения (URL иконки приведён для иллюстрации):

```yaml
labels:
  - "net.whaleharbor.id=aiesecmoscow.example"
  - "net.whaleharbor.name=Example"
  - "net.whaleharbor.description=Collaborative project management."
  - "net.whaleharbor.upstream=https://example.org/project"
  - "net.whaleharbor.icon=https://example.org/assets/icon.svg"
  - "net.whaleharbor.audience=ngo"
  - "net.whaleharbor.catalog.visibility=public"
  - "net.whaleharbor.criticality=medium"
  - "net.whaleharbor.state=stateful"
```

Изменение Docker labels существующего контейнера применяется при его пересоздании. На данном этапе стандарт не вводит обязательную проверку наличия этих меток в CI.

### `restart:`

- **По умолчанию `unless-stopped`.** Осознанные исключения (`always`) — помечать комментарием.

### Healthchecks

- Сохраняйте штатный `HEALTHCHECK` образа. Если его нет, по возможности задайте
  `healthcheck.test` в Compose с помощью уже доступных в образе команд.
  Сервис можно добавить без проверки, например если в минимальном образе нет
  подходящих утилит. Такой сервис остаётся в расчёте покрытия.
  Для `build:` учитывается только явная команда в Compose: CI не собирает образы.
- Проверяйте локальный API, протокол или свежесть результата фонового задания.
  Проверьте команду в закреплённом образе, включая код возврата при сбое.
  Не выводите секреты и не запускайте задание из healthcheck.
- Ориентир для HTTP: `interval: 30s`, `timeout: 5s`, `retries: 3`, `start_period: 30s`.
  Учитывайте время миграций и загрузки данных. Переменные контейнера в `CMD-SHELL`
  экранируйте через `$$`. `disable: false` сохраняет проверку из образа, если она есть.
- Для одноразовой задачи задайте `restart: "no"` и укажите причину исключения
  в [exceptions.yml](./scripts/healthcheck/exceptions.yml). Зависимости `service_healthy`
  проверяются и у таких задач.
- Для Postgres рекомендуется штатная проверка или `pg_isready`, как в `lighthouse/aiesecmoscow/planka.compose.yml`.
  Если другой сервис ждёт `condition: service_healthy`, без работающей проверки
  зависимости Compose не сможет запустить его:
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

- В `services.*.image` файлов `*compose.yml` явно указывайте реестр: `docker.io/ollama/ollama` вместо `ollama/ollama`, `docker.io/postgres` вместо `postgres`. Другие реестры, например `ghcr.io` и `quay.io`, также допустимы. Ссылка без реестра блокирует коммит и проверку в CI.
- Все `services.*.image` и внешние образы в Dockerfile (`FROM`, `COPY --from`) обязаны содержать **буквальный `@sha256:` с 64 строчными hex-символами**. Допустимы `repository@sha256:…` и `repository:version@sha256:…`. Тег без digest запрещён, даже точный `1.2.3`: издатель может его перезаписать.
- Для читаемости добавляйте подтверждённый версионный тег перед digest. Если тега нет или он не начинается с цифры, `v<цифра>` либо `version-<цифра>` (например, `latest`, `main`, `lts`), hook выдаёт **WARNING**, но разрешает коммит при корректном digest. При добавлении или изменении ссылки с тегом CI проверяет, что этот тег существует в реестре и указывает на закреплённый digest.
- Если издатель переназначил тег, найдите версионный тег, который указывает на исходный digest. Если такого тега нет, оставьте `repository@sha256:…`. Меняйте digest только при намеренном обновлении образа.
- Переменные в ссылках на образы запрещены, включая `${VERSION}` и `${DIGEST}`. Обновление образа — изменение закреплённого digest в Git. Это относится и к сервисам под отключёнными профилями.
- Для работающего контейнера получите `.Image` через `docker inspect`, затем `RepoDigests` через `docker image inspect` **по этому ID**, а не по текущему тегу. В Compose записывается соответствующий репозиторию **RepoDigest**, не image ID. Для нового образа digest можно получить через `docker buildx imagetools inspect repository:tag`.
- Для общих образов на разных архитектурах используйте digest multi-platform index, содержащего нужные платформы. При миграции сверяйте его с образами на каждом хосте.
- Сервисы только с `build:` допустимы; их Dockerfile тоже проверяется. `FROM scratch` и ссылки на стадии сборки не требуют digest. `dockerfile_inline` проверяется; heredoc в Dockerfile пока отклоняется как неподдерживаемый синтаксис.
- Проверка `check-image-digests` работает без сети и проверяет форму ссылки. Сетевая проверка тегов в CI не проверяет доступность ссылок без тега. Эти проверки не делают воспроизводимыми незакреплённые пакеты и загрузки внутри `RUN`.

#### Источники digest при миграции 2026-12-27

- Запущенные контейнеры на `g580`, `lighthouse`, `rpi3`, `rpi4`: `RepoDigests` образов по ID контейнеров. Общий `node-exporter` имеет один RepoDigest на `g580`, `lighthouse` и `rpi4`; Snowflake сверён на `lighthouse`.
- Остановленные контейнеры: LiteLLM и его Postgres на `rpi4`.
- Локальный кэш без контейнеров: RustDesk и оба Syncthing на `lighthouse`; закомментированные Ollama/MCPHub в `hermes.compose.yml` — кэш `rpi4`.
- Registry по существующему тегу: `common/{sing-box,netbird,ollama,urnetwork}.compose.yml`, Yggdrasil, Hindsight и AlloyDB Omni. Для Sing-box без тега использован `latest`, затем записан digest.
- Базовый образ Hermes `v0.22.2` закреплён по registry: работающий Hermes собран локально, его digest не является digest базового образа. Соответствие базы работающей сборке не установлено.
- Версионные теги восстановлены там, где реестр подтвердил совпадение digest, включая OONIProbe, NocoDB и LiteLLM (`v1.105.1`). Для Caddy, Nginx, MariaDB и Postgres в стеке LiteLLM проверенные теги указывают на другие digest. Эти ссылки оставлены без тегов. У закомментированного Ollama подтверждённый версионный тег не установлен.

---

## 6. Секреты и `.gitignore`

- Храните постоянные нечувствительные настройки сервиса в `environment:` его Compose-файла. В рабочих env оставляйте секреты и параметры развёртывания, для которых нет общего значения.
- Храните рабочий env и шаблон в каталоге проекта. Например, в `planka.compose.yml` укажите `env_file: ./planka/planka.env` и добавьте `planka/planka.env.example` в Git. При развёртывании скопируйте шаблон в том же каталоге, убрав суффикс `.example`, и заполните значения.
- Проверяйте обязательные пароли и строки подключения с паролями до запуска контейнеров. В `environment:` используйте, например, `POSTGRES_PASSWORD: "${DB_PASSWORD:?DB_PASSWORD environment missing}"`, без запасного значения. Форма `:?` отклоняет и отсутствующее, и пустое значение. Для подстановки подключайте рабочий env через `include.env_file` (один файл на модуль, в том числе при общем `path:`). В шаблонах `*.env.example` оставляйте пароли пустыми.
- Для сервиса с необязательным профилем используйте отслеживаемый `<project>.env.required` с такими же проверками и подключайте его последним в `services.<service>.env_file`, после рабочего env. Тогда Compose проверит пароли только при выборе сервиса или его профиля. Пример: `rpi4/victorryakh/hindsight/hindsight.env.required`.
- Корневой `.gitignore` исключает `.env` и `*.env` во всём репозитории и оставляет `*.env.example` доступными Git.
- Bind mounts с локальными данными кладите в `<project>/<service>/` и добавляйте точные пути в корневой `.gitignore`. Например, данные БД Planka находятся в `lighthouse/aiesecmoscow/planka/planka-db/`, сертификаты Traefik — в `lighthouse/entrypoint/traefik/traefik/`. Отслеживаемый файл конфигурации или скрипт можно монтировать прямо из каталога проекта.
- Исключения задаются для конкретных модуля, сервиса и источника в `BIND_EXCEPTIONS` в `scripts/check-compose-structure.py`. Сейчас это общие `mediaserver/media/` и `rustdesk/data/`, пути Immich из окружения, `/etc/localtime`, Docker socket и `/opt/infra` у Hermes. При добавлении исключения объясните, почему данные общие или почему путь задаётся хостом.

---

## 7. README

После добавления или удаления сервиса **обязательно**:

1. Обновить таблицу «Сервисы, тенанты и домены» (`README.md:71-93`).
2. Если сервис публичный и cross-host — добавить маршрут в `lighthouse/entrypoint/traefik.compose.yml` и при необходимости в SAN-лист.
3. Если у сервиса есть домен — добавить в таблицу «Домены и TLS» (`README.md:99-103`).

---

## 8. Проверки перед коммитом и мерджем

Установите хуки командой `pre-commit install`. Конфигурация находится в `.pre-commit-config.yaml`.

- `check-healthchecks` без сети предупреждает об отсутствии явной проверки в изменённых
  модулях и разрешает коммит. Штатные проверки образов учитывает полный расчёт:
  `python3 scripts/healthcheck/coverage.py` (PyYAML и Skopeo).
  В PR нет минимального процента или сравнения с базовой веткой.
  [Подробности](./scripts/healthcheck/README.md).
- `check-compose-style` проверяет маркер `---`, явный реестр в `image`, запрещённые ключи и оформление `environment` в Compose-файлах. `check-compose-structure` на каждом коммите проверяет все проиндексированные тенанты, в том числе когда меняются только шаблоны env или `.gitignore`. Для полной локальной проверки: `pre-commit run --all-files`.
- `check-image-digests` на каждом коммите проверяет все отслеживаемые YAML-файлы с `services:` и файлы `Dockerfile`, `Dockerfile.*`, `*.dockerfile`. Та же проверка и её регрессионные тесты запускаются в CI. Локально: `python scripts/check-image-digests.py` (нужен PyYAML). Для отдельных файлов передайте пути аргументами. Код `1` блокирует коммит при ошибке, код `0` допускает warnings. Подробности и границы проверки — в docstring `scripts/image_digests.py`.
- `check-image-tags.py` в CI сравнивает ссылки с базой PR, базой очереди слияния или состоянием ветки до push. Для новых и изменённых ссылок с тегом он анонимно запрашивает манифест или индекс по `repository:tag` и сверяет его digest. Отсутствующий тег, несовпадение и сбой запроса блокируют проверку и имеют разные сообщения. Для локального запуска нужны PyYAML и Skopeo: `python scripts/check-image-tags.py --base origin/main`. Без `--base` проверяются все явно указанные теги. Тесты обеих проверок: `python -m unittest discover -s scripts -p 'test_image_*.py'`.
- `./scripts/validate-compose.sh` собирает конфигурацию всех тенантов и самостоятельных файлов `common/` через `docker compose config --quiet`. По умолчанию он проверяет временную копию файлов из индекса Git со всеми профилями и заполняет пустые пароли и токены тестовыми значениями только в этой копии. Добавьте проверяемые изменения в индекс перед запуском. Режим `--worktree` использует рабочие env; для одного тенанта достаточно выполнить `docker compose config --quiet` в его каталоге.
  ```bash
  ./scripts/validate-compose.sh
  ./scripts/validate-compose.sh --worktree
  ```

GitHub Actions запускает проверки Compose, digest и тегов в задании **Compose validation**. Чтобы проверка блокировала мердж в `main`, отметьте её обязательной в правилах ветки GitHub.


---

## 9. Известные ограничения и drift

- **`hub.aiesecmoscow.ru`** отсутствует в SAN-листе Traefik — TODO, требует решения по DNS/Cloudflare-токенам (см. `README.md:190`).
- **Inlined-секреты** в нескольких модулях — отдельная миграция с ротацией значений.
