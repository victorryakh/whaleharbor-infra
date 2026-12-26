"""Enforce the node/tenant/project layout using files in the Git index."""

import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from posixpath import normpath

import yaml


MODULE_SUFFIX = ".compose.yml"
ENV_EXAMPLE_SUFFIX = ".env.example"
# Exact module, service and source. Shared data and host-supplied paths need review.
BIND_EXCEPTIONS = {
    ("g580/aiesecmoscow/immich.compose.yml", "immich-server"): {
        "${UPLOAD_LOCATION}", "/etc/localtime",
    },
    ("g580/aiesecmoscow/immich.compose.yml", "database"): {"${DB_DATA_LOCATION}"},
    ("g580/mediaserver/qbittorrent.compose.yml", "qbittorrent"): {"./media"},
    ("g580/mediaserver/jellyfin.compose.yml", "jellyfin"): {"./media"},
    ("g580/mediaserver/nextcloud.compose.yml", "nextcloud-app"): {"./media"},
    ("g580/whaleharbor/uptime-kuma.compose.yml", "uptime-kuma"): {"/var/run/docker.sock"},
    ("lighthouse/entrypoint/traefik.compose.yml", "traefik"): {"/var/run/docker.sock"},
    ("lighthouse/whaleharbor/rustdesk.compose.yml", "hbbs"): {"./rustdesk/data"},
    ("lighthouse/whaleharbor/rustdesk.compose.yml", "hbbr"): {"./rustdesk/data"},
    ("rpi4/victorryakh/hermes.compose.yml", "hermes"): {"/opt/infra"},
}
SHORT_BIND_SOURCE = re.compile(r"^((?:\$\{[^}]*\}|[^:])+):")


def compose_file(path):
    return path.name == "compose.yml" or path.name.endswith(MODULE_SUFFIX)


def alternate_compose_file(path):
    automatic_names = {"compose.yaml", "docker-compose.yml", "docker-compose.yaml"}
    return path.name in automatic_names or path.name.endswith(".compose.yaml")


def load_mapping(path):
    if path.is_symlink():
        raise ValueError(f"{path}: Compose-файл должен быть обычным файлом")
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        mark = getattr(error, "problem_mark", None)
        line = mark.line + 1 if mark is not None else 1
        raise ValueError(f"{path}:{line}: некорректный YAML") from error
    if not isinstance(document, dict):
        raise ValueError(f"{path}: ожидается YAML-объект")
    return document


def as_list(value):
    return value if isinstance(value, list) else [value]


def relative_path(base, value):
    if not isinstance(value, str) or not value or value.startswith("/") or "$" in value:
        return None
    return Path(normpath(base / value))


def ignored(path):
    result = subprocess.run(
        ["git", "-c", "core.excludesFile=/dev/null", "check-ignore", "-q", "--no-index", "--", str(path)],
        check=False,
    )
    if result.returncode not in (0, 1):
        raise ValueError(f"{path}: не удалось проверить правила .gitignore")
    return result.returncode == 0


def check_includes(root, document, modules, examples, errors):
    entries = document.get("include", [])
    if not isinstance(entries, list):
        errors.append(f"{root}: include должен быть списком")
        return {}

    tenant = root.parent
    includes = {}
    counts = Counter()
    for entry in entries:
        fields = entry if isinstance(entry, dict) else {"path": entry}
        allowed_env = set()
        for source in as_list(fields.get("path")):
            module = relative_path(tenant, source)
            if module not in modules:
                errors.append(f"{root}: include должен ссылаться на соседний отслеживаемый модуль: {source!r}")
                continue
            project_dir = tenant / module.name.removesuffix(MODULE_SUFFIX)
            allowed_env.add(project_dir / f"{project_dir.name}.env")
            base = relative_path(tenant, fields.get("project_directory", "."))
            if base not in (tenant, project_dir):
                errors.append(f"{root}: {module.name}: project_directory должен быть {tenant} или {project_dir}")
                base = tenant
            includes[module] = base
            counts[module] += 1
        check_env(fields.get("env_file", []), tenant, allowed_env, root, examples, errors)

    for module in sorted(modules):
        if counts[module] != 1:
            errors.append(f"{root}: {module.name} должен быть подключён ровно один раз (сейчас: {counts[module]})")
    return includes


def check_env(value, base, allowed, context, examples, errors, checked_file=None):
    for entry in as_list(value):
        source = entry.get("path") if isinstance(entry, dict) else entry
        path = relative_path(base, source)
        if checked_file is not None and path == checked_file:
            continue
        if path not in allowed:
            expected = ", ".join(str(item) for item in sorted(allowed))
            errors.append(f"{context}: неверный путь env {source!r}; ожидается {expected}")
            continue
        examples.add(Path(f"{path}.example"))


def bind_source(mount):
    if isinstance(mount, dict):
        return mount.get("source") if mount.get("type") == "bind" else None
    if isinstance(mount, str):
        match = SHORT_BIND_SOURCE.match(mount)
        if match and match[1].startswith((".", "/", "$", "~")):
            return match[1]
    return None


def check_service(module, project_dir, service, definition, base, paths, examples, errors):
    context = f"{module}: {service}"
    project = project_dir.name
    service_dir = project_dir / service
    allowed_env = {project_dir / f"{name}.env" for name in (project, service)}
    required_env = project_dir / f"{project}.env.required"
    checked_file = required_env if required_env in paths and required_env.is_file() and not required_env.is_symlink() else None
    check_env(definition.get("env_file", []), base, allowed_env, context, examples, errors, checked_file)

    exceptions = BIND_EXCEPTIONS.get((str(module), service), set())
    for mount in as_list(definition.get("volumes", [])):
        source = bind_source(mount)
        if source is None:
            continue
        if not isinstance(source, str) or not source:
            errors.append(f"{context}: источник bind mount должен быть строкой")
            continue
        if source in exceptions:
            continue
        if source.endswith(".env"):
            check_env(source, base, allowed_env, context, examples, errors)
            continue
        path = relative_path(base, source)
        # A tracked config or script may live directly in the project folder.
        if path in paths and path.is_file() and not path.is_symlink() and path.is_relative_to(project_dir):
            continue
        if path is None or not path.is_relative_to(service_dir):
            errors.append(f"{context}: источник bind mount {source!r} должен быть под {service_dir}")
            continue
        if any(item.is_relative_to(path) for item in paths):
            continue
        if not ignored(path) and not ignored(path / "local-data"):
            errors.append(f"{context}: добавьте путь локальных данных {path} в .gitignore")


def check_tenant(tenant, modules, paths, examples, errors):
    root = tenant / "compose.yml"
    if root not in paths:
        errors.append(f"{root}: отсутствует в Git")
        return
    document = load_mapping(root)
    if "services" in document:
        errors.append(f"{root}: верхнеуровневый services запрещён")
    if not modules:
        errors.append(f"{root}: у тенанта должен быть хотя бы один модуль *.compose.yml")

    includes = check_includes(root, document, modules, examples, errors)
    for module in sorted(modules):
        project = module.name.removesuffix(MODULE_SUFFIX)
        project_dir = tenant / project
        base = includes.get(module, tenant)

        definition = load_mapping(module)
        services = definition.get("services")
        if not isinstance(services, dict) or not services:
            errors.append(f"{module}: требуется непустой services")
            continue
        if "include" in definition:
            errors.append(f"{module}: подключайте модули в {root}")
        for service, service_definition in services.items():
            if not isinstance(service, str) or not isinstance(service_definition, dict):
                errors.append(f"{module}: services должен содержать именованные определения сервисов")
                continue
            check_service(module, project_dir, service, service_definition, base, paths, examples, errors)


def check_repository(paths):
    errors = []
    examples = set()
    candidates = {
        path for path in paths
        if (compose_file(path) or alternate_compose_file(path))
        and path.parts[0] != "common" and not path.parts[0].startswith(".")
    }
    compose_paths = {path for path in candidates if compose_file(path)}
    nodes = {path.parts[0] for path in candidates if len(path.parts) > 1}
    tenants = {
        Path(*path.parts[:2]) for path in paths
        if len(path.parts) >= 3 and path.parts[0] in nodes and not path.parts[1].startswith("_")
    }

    if Path(".gitignore") not in paths:
        errors.append(".gitignore: отсутствует в Git")
    for path in sorted(compose_paths):
        if path.parent not in tenants:
            errors.append(f"{path}: Compose-файл узла должен находиться прямо в каталоге тенанта")
    for tenant in sorted(tenants):
        modules = {path for path in compose_paths if path.parent == tenant and path.name != "compose.yml"}
        try:
            check_tenant(tenant, modules, paths, examples, errors)
        except (OSError, UnicodeError, ValueError) as error:
            errors.append(str(error))

    for example in sorted(examples):
        env = example.with_suffix("")
        if example not in paths or not example.is_file() or example.is_symlink():
            errors.append(f"{example}: требуется обычный отслеживаемый шаблон")
        elif ignored(example):
            errors.append(f"{example}: шаблон env не должен игнорироваться Git")
        if not ignored(env):
            errors.append(f"{env}: рабочий env должен игнорироваться Git")
    for path in sorted(paths):
        if path.name.endswith(".env"):
            errors.append(f"{path}: рабочий env не должен отслеживаться Git")
        if path.parts[0] not in nodes:
            continue
        if path.name.endswith(ENV_EXAMPLE_SUFFIX) and path not in examples:
            errors.append(f"{path}: нет ссылки на соответствующий env в Compose")
        if alternate_compose_file(path):
            errors.append(f"{path}: используйте имя compose.yml или <project>.compose.yml")
        if path.name == ".gitkeep":
            errors.append(f"{path}: каталоги bind mount не требуют .gitkeep")
    return errors


def main():
    output = subprocess.check_output(["git", "ls-files", "-z"], text=True)
    paths = {Path(name) for name in output.split("\0") if name}
    errors = check_repository(paths)
    for error in errors:
        print(error, file=sys.stderr)
    return bool(errors)


if __name__ == "__main__":
    sys.exit(main())
