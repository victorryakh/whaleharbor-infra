"""Resolve new or changed image tags anonymously; keep offline pinning separate."""

import argparse
import hashlib
import subprocess
import sys
from collections import defaultdict

import yaml

from image_digests import check_compose, check_dockerfile, image_files, is_dockerfile


def inventory(revision=None):
    references = {}
    for path in image_files(revision):
        if revision is None:
            source = path.read_text(encoding="utf-8")
        else:
            source = subprocess.check_output(
                ["git", "show", f"{revision}:{path.as_posix()}"], encoding="utf-8"
            )
        locations = defaultdict(list)

        def record(image, location, _platform):
            name = image.partition("@")[0]
            if ":" in name.rsplit("/", 1)[-1]:
                locations[image].append(location)

        check = check_dockerfile if is_dockerfile(path) else check_compose
        try:
            errors = list(check(source, path, record_image=record))
        except yaml.YAMLError as error:
            raise ValueError(f"{path}: {error}") from error
        if errors and revision is None:
            raise ValueError("\n".join(errors))
        references[path] = locations
    return references


def changed_references(current, base):
    selected = defaultdict(list)
    for path, references in current.items():
        previous = base.get(path, {})
        for image, locations in references.items():
            if len(locations) > len(previous.get(image, [])):
                selected[image].extend(locations)
    return selected


def resolve_tag(name):
    result = subprocess.run(
        ["skopeo", "inspect", "--no-creds", "--raw", f"docker://{name}"],
        capture_output=True,
        timeout=30,
    )
    if result.returncode:
        detail = result.stderr.decode(errors="replace").strip()
        # Only treat an explicit registry error as a missing tag.
        if any(code in detail.lower() for code in ("manifest unknown", "name unknown")):
            raise LookupError(f"тег не найден: {detail}")
        raise OSError(detail or f"skopeo завершился с кодом {result.returncode}")
    return "sha256:" + hashlib.sha256(result.stdout).hexdigest()


def check_references(references):
    resolved = {}
    errors = []
    for image, locations in sorted(references.items()):
        name, expected = image.split("@", 1)
        if name not in resolved:
            try:
                resolved[name] = (resolve_tag(name), None)
            except LookupError as error:
                resolved[name] = (None, str(error))
            except (OSError, subprocess.TimeoutExpired) as error:
                resolved[name] = (None, f"сбой запроса к реестру: {error}")
        actual, error = resolved[name]
        if error is None and actual != expected:
            error = f"тег указывает на {actual}, закреплён {expected}"
        if error is not None:
            errors.append(f"{', '.join(locations)}: {name}: {error}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="Git revision; omit to check every explicit tag")
    args = parser.parse_args()
    try:
        base = {}
        if args.base:
            revision = subprocess.check_output(
                ["git", "rev-parse", "--verify", "--end-of-options", f"{args.base}^{{commit}}"],
                text=True,
            ).strip()
            base = inventory(revision)
        references = changed_references(inventory(), base)
        errors = check_references(references)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Не удалось подготовить проверку тегов: {error}", file=sys.stderr)
        return 1
    for error in errors:
        print(error, file=sys.stderr)
    print(f"Ссылок с тегом для проверки: {len(references)}, ошибок: {len(errors)}")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
