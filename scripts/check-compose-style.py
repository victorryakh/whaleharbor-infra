"""Check the repository's Compose YAML rules."""

import re
import sys
from pathlib import Path

import yaml
from yaml.nodes import MappingNode, ScalarNode, SequenceNode


FORBIDDEN_KEYS = {"container_name", "hostname", "version"}
DOCUMENT_START = re.compile(r"^---(?:[ \t\n]|$)")


def check_file(path):
    source = path.read_text(encoding="utf-8")
    if not DOCUMENT_START.match(source):
        yield f"{path}:1: файл должен начинаться с `---`"

    pending = [yaml.compose(source, Loader=yaml.SafeLoader)]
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
