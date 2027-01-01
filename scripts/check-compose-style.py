"""Check the repository's Compose YAML rules."""

import re
import sys
from pathlib import Path

import yaml
from yaml.nodes import MappingNode, ScalarNode, SequenceNode


FORBIDDEN_KEYS = {"container_name", "hostname", "version"}
DOCUMENT_START = re.compile(r"^---(?:[ \t\n]|$)")
MERGE_TAG = "tag:yaml.org,2002:merge"
REGISTRY_HOST = re.compile(
    r"(?:localhost|[a-z0-9-]+(?:\.[a-z0-9-]+)+|[a-z0-9-]+(?=:\d)|\[[a-f0-9:]+\])(?::[0-9]+)?",
    re.IGNORECASE,
)


def mapping_entries(node):
    """Yield entries from a mapping and from its YAML merge sources."""
    pending = [node]
    seen = set()
    while pending:
        mapping = pending.pop()
        if not isinstance(mapping, MappingNode) or mapping in seen:
            continue
        seen.add(mapping)
        for key, value in mapping.value:
            if key.tag != MERGE_TAG:
                yield key, value
            elif isinstance(value, SequenceNode):
                pending.extend(value.value)
            else:
                pending.append(value)


def check_service_fields(path, document):
    checked = set()
    for key, services in mapping_entries(document):
        if not isinstance(key, ScalarNode) or key.value != "services":
            continue
        for name, service in mapping_entries(services):
            for field, value in mapping_entries(service):
                if not isinstance(field, ScalarNode) or field.value not in {"environment", "image"}:
                    continue
                if field in checked:
                    continue
                checked.add(field)
                line = field.start_mark.line + 1
                if field.value == "image":
                    image = value.value if isinstance(value, ScalarNode) else ""
                    host, _, repository = image.partition("/")
                    if not repository or not REGISTRY_HOST.fullmatch(host):
                        yield (
                            f"{path}:{line}: services.{name.value}.image: укажите явный "
                            "реестр образа, например `docker.io/ollama/ollama`"
                        )
                    continue
                if not isinstance(value, MappingNode):
                    yield f"{path}:{line}: `environment` должен быть YAML mapping (`ИМЯ: \"значение\"`)"
                    continue
                for variable, setting in mapping_entries(value):
                    if not isinstance(setting, ScalarNode) or setting.style != '"':
                        variable_line = variable.start_mark.line + 1
                        yield f"{path}:{variable_line}: значения `environment` должны быть строками в двойных кавычках"


def check_file(path):
    source = path.read_text(encoding="utf-8")
    if not DOCUMENT_START.match(source):
        yield f"{path}:1: файл должен начинаться с `---`"

    document = yaml.compose(source, Loader=yaml.SafeLoader)
    yield from check_service_fields(path, document)

    pending = [document]
    seen = set()
    while pending:
        node = pending.pop()
        if node in seen:
            continue
        seen.add(node)
        if isinstance(node, MappingNode):
            for key, value in node.value:
                if isinstance(key, ScalarNode) and key.value in FORBIDDEN_KEYS:
                    line = key.start_mark.line + 1
                    yield f"{path}:{line}: ключ `{key.value}` запрещён"
                pending.append(value)
        elif isinstance(node, SequenceNode):
            pending.extend(node.value)


def main(paths):
    failed = False
    for filename in paths:
        try:
            for error in check_file(Path(filename)):
                print(error, file=sys.stderr)
                failed = True
        except yaml.YAMLError as error:
            mark = getattr(error, "problem_mark", None)
            line = mark.line + 1 if mark is not None else 1
            print(f"{filename}:{line}: некорректный YAML", file=sys.stderr)
            failed = True
        except (OSError, UnicodeError) as error:
            print(f"{filename}: {error}", file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
