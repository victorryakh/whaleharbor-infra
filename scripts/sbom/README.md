# Инвентаризация контейнеров

Из корня репозитория с Python 3.12 и Syft 1.58.0 выполните команды ниже.
Используйте новый каталог вывода за пределами рабочей копии.

```sh
python -m pip install -r scripts/sbom/requirements.txt
python scripts/sbom/discover.py
python -m unittest discover -s scripts/sbom/tests
python scripts/sbom/generate.py ../sbom
```

Первая команда Python после установки зависимостей показывает список без сети.
Генератор скачивает слои из registry по digest. Он не запускает контейнеры,
не собирает Dockerfile и не читает рабочие env-файлы. Используйте чистую
рабочую копию, поскольку индекс записывает SHA текущего HEAD.

## Границы покрытия

Точки входа имеют вид `<host>/<tenant>/compose.yml`. Из отслеживаемых Git
модулей `*.compose.yml` читаются объявления сервисов, включая профили.
Поддерживаются статические include со строкой, path и списком путей.
Файлы рассматриваются по отдельности без слияния override и интерполяции Compose.
Это инвентаризация объявлений. Запущенные на хостах версии могут отличаться.

`platform` сервиса имеет приоритет над [platforms.yml](platforms.yml).
Платформы сверены с Docker Engine: `lighthouse` и `g580` — `linux/amd64`,
`rpi3` и `rpi4` — `linux/arm64`. Этот же список использует [расчёт покрытия healthcheck](../healthcheck/README.md).
Одинаковые ссылки после нормализации имени, удаления тега и выбора платформы
обрабатываются один раз. Индекс сохраняет все исходные ссылки и digest манифеста.

## Контракт артефакта sbom, версия 1

- `index.json` содержит schema_version, commit, generated_at (UTC), generator
  (версия Syft), images и skipped.
- В images каждая запись содержит id (SHA256 строки «образ@digest пробел платформа»),
  image, platform, references и status. Для generated также записываются
  manifest_digest, packages и пути sbom.syft и sbom.cyclonedx относительно корня.
- `images/<id>/sbom.syft.json` используется Grype. Файл `sbom.cdx.json` рядом
  предназначен для обмена в формате CycloneDX.
- В skipped отдельно перечислены local_build (включая build вместе с image),
  unattached (вне графа include) и unresolved (нет платформы или литерального digest).
- `summary.md` показывает покрытие готовых образов и исключения.

При failed, unresolved и пустой выборке команда завершается ошибкой.
При сбое одного образа остальные продолжают обрабатываться. Неполный индекс
может содержать pending. Для повторного анализа используйте только успешные снимки.

В PR выполняются тесты и чтение деклараций. Полный запуск на main выполняется
при изменении входных файлов, по понедельникам в 01:17 UTC и вручную.
Артефакт доступен 30 дней. Сквозной тест с закреплённым Alpine требует сети,
Grype 0.124.0 и предварительного `grype db update`.

```sh
python scripts/sbom/tests/smoke.py
```
