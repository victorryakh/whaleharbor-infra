"""Проверка закрепления образов для pre-commit и CI (без сети).

Запуск из корня репозитория:
    python scripts/check-image-digests.py
    python scripts/check-image-digests.py path/to/compose.yml path/to/Dockerfile
    pre-commit run check-image-digests --all-files

Без аргументов проверяет YAML и стандартные имена Dockerfile из git ls-files.
Читает рабочее дерево; при коммите pre-commit временно убирает unstaged-правки.
Прямой запуск проверяет текущее содержимое отслеживаемых файлов, не только индекс.
Зависимость: PyYAML==6.0.3 (pre-commit устанавливает её в своё окружение).

ERROR: отсутствует буквальный repository[:tag]@sha256:<64 lowercase hex>,
есть подстановка переменной, файл не читается или синтаксис не поддерживается.
WARNING: digest корректен, но нет распознаваемого версионного тега. Версионным
считается тег, начинающийся с цифры, v<цифра> или version-<цифра>. Это эвристика
читаемости, а не проверка существования тега или его соответствия digest.
Код возврата: 1 при ошибках; 0 при успехе, в том числе с предупреждениями.
Диагностика пишется в stderr; verbose: true делает warnings видимыми в pre-commit.

Compose: services.*.image, в том числе aliases/merge и отключённые профили.
Dockerfile: FROM, COPY --from, inline Dockerfile; scratch и локальные стадии
исключены. Heredoc отклоняется. Поддерживаются имена Dockerfile, Dockerfile.*
и *.dockerfile; произвольные имена, удалённые build contexts, RUN-загрузки
и другие способы получения зависимостей не входят в область проверки.
Источник digest, миграция и правила обновления описаны в CONTRIBUTE.md.
"""

import re
import subprocess
import sys
from pathlib import Path

import yaml
from yaml.nodes import MappingNode, ScalarNode, SequenceNode


PINNED_IMAGE = re.compile(r"[^@\s$]+@sha256:[0-9a-f]{64}")
VERSION_TAG = re.compile(r"(?:v|version-)?[0-9]")
MERGE_TAG = "tag:yaml.org,2002:merge"


def image_error(image, location, warnings=None, *, record_image=None, platform=None):
    if not isinstance(image, str) or not PINNED_IMAGE.fullmatch(image):
        return (
            f"{location}: ERROR: образ {image!r} должен содержать буквальный "
            "repository[:tag]@sha256:<64 hex>; переменные запрещены"
        )
    tag = image.split("@", 1)[0].rsplit("/", 1)[-1].partition(":")[2]
    if not VERSION_TAG.match(tag) and warnings is not None:
        warnings.append(
            f"{location}: WARNING: у {image!r} нет версионного тега; "
            "добавьте проверенный :version перед @sha256 для читаемости"
        )
    if record_image is not None:
        record_image(image, location, platform)
    return None


def mapping_entries(node):
    """Inspect every declaration, including YAML aliases and merge sources."""
    pending = [node]
    seen = set()
    while pending:
        mapping = pending.pop()
        if not isinstance(mapping, MappingNode) or mapping in seen:
            continue
        seen.add(mapping)
        merges = []
        for key, value in mapping.value:
            if key.tag != MERGE_TAG:
                yield key, value
            elif isinstance(value, SequenceNode):
                merges.extend(value.value)
            else:
                merges.append(value)
        pending.extend(reversed(merges))


def check_compose(source, path, warnings=None, *, record_image=None):
    document = yaml.compose(source, Loader=yaml.SafeLoader)
    for key, services in mapping_entries(document):
        if key.value != "services":
            continue
        for name, service in mapping_entries(services):
            fields = list(mapping_entries(service))
            platform = next(
                (value.value for field, value in fields if field.value == "platform"), None
            )
            for field, value in fields:
                location = f"{path}:{field.start_mark.line + 1}: services.{name.value}"
                if field.value == "image":
                    image = value.value if isinstance(value, ScalarNode) else None
                    error = image_error(
                        image, location, warnings, record_image=record_image, platform=platform
                    )
                    if error:
                        yield error
                elif field.value == "build":
                    for option, content in mapping_entries(value):
                        if option.value == "dockerfile_inline":
                            if not isinstance(content, ScalarNode):
                                yield f"{location}: dockerfile_inline должен быть строкой"
                            else:
                                yield from check_dockerfile(
                                    content.value, location, warnings,
                                    record_image=record_image, default_platform=platform,
                                )


def dockerfile_lines(source):
    """Join continuations; reject heredocs rather than silently misparse them."""
    escape = "\\"
    pending = ""
    start = 1
    for number, line in enumerate(source.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("#"):
            directive = re.fullmatch(r"#\s*escape\s*=\s*([\\`])", stripped, re.I)
            if directive:
                escape = directive[1]
            continue
        if not stripped:
            continue
        if not pending:
            start = number
        if stripped.endswith(escape):
            pending += stripped[:-1] + " "
            continue
        yield start, pending + stripped
        pending = ""
    if pending:
        raise ValueError(f"строка {start}: незавершённое продолжение Dockerfile")


def check_dockerfile(source, path, warnings=None, *, record_image=None, default_platform=None):
    stages = set()
    stage_count = 0
    for number, line in dockerfile_lines(source):
        location = f"{path}:{number}"
        # split() also accepts tabs between the instruction and its arguments.
        words = line.split()
        instruction = words[0].upper()
        arguments = words[1:]
        if "<<" in line and instruction in {"RUN", "COPY", "ADD"}:
            yield f"{location}: heredoc пока не поддерживается проверкой digest"
            return
        if instruction == "ONBUILD" and arguments:
            instruction = arguments.pop(0).upper()
        if instruction == "FROM":
            platform = default_platform
            if arguments and arguments[0].startswith("--platform="):
                specified = arguments.pop(0).partition("=")[2]
                if specified not in {"$TARGETPLATFORM", "${TARGETPLATFORM}"}:
                    platform = specified
            if not arguments or len(arguments) not in {1, 3}:
                yield f"{location}: некорректный FROM"
                continue
            image = arguments[0]
            if image != "scratch" and image.lower() not in stages:
                error = image_error(
                    image, location, warnings, record_image=record_image, platform=platform
                )
                if error:
                    yield error
            if len(arguments) == 3:
                if arguments[1].upper() != "AS":
                    yield f"{location}: некорректный FROM AS"
                else:
                    stages.add(arguments[2].lower())
            stage_count += 1
        elif instruction == "COPY":
            for argument in arguments:
                if not argument.startswith("--"):
                    break
                if argument.startswith("--from="):
                    image = argument.split("=", 1)[1]
                    if image.lower() in stages:
                        continue
                    if image.isdigit() and int(image) < stage_count - 1:
                        continue
                    error = image_error(
                        image, location, warnings, record_image=record_image, platform=default_platform
                    )
                    if error:
                        yield error


def is_dockerfile(path):
    return (
        path.name == "Dockerfile"
        or path.name.startswith("Dockerfile.")
        or path.name.lower().endswith(".dockerfile")
    )


def image_files(revision=None):
    command = ["git", "ls-files", "-z"]
    if revision is not None:
        command = ["git", "ls-tree", "-rz", "--name-only", revision]
    paths = subprocess.check_output(command, text=True).split("\0")
    return [
        Path(name) for name in paths
        if name and (Path(name).suffix in {".yml", ".yaml"} or is_dockerfile(Path(name)))
    ]


def main(paths):
    failed = False
    warnings = []
    for path in map(Path, paths or image_files()):
        try:
            source = path.read_text(encoding="utf-8")
            check = check_dockerfile if is_dockerfile(path) else check_compose
            for error in check(source, path, warnings):
                print(error, file=sys.stderr)
                failed = True
        except (OSError, UnicodeError, ValueError, yaml.YAMLError) as error:
            print(f"{path}: {error}", file=sys.stderr)
            failed = True
    for warning in dict.fromkeys(warnings):
        print(warning, file=sys.stderr)
    return int(failed)
