"""Measure healthcheck coverage of tracked Compose services without running images."""

import argparse
import json
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sbom.discover import normalize, tracked


EXCEPTIONS = Path("scripts/healthcheck/exceptions.yml")
PLATFORMS = Path("scripts/sbom/platforms.yml")
COVERED = {"compose", "image"}


def inventory():
    return tracked(), yaml.safe_load(PLATFORMS.read_text())["hosts"], yaml.safe_load(EXCEPTIONS.read_text()) or {}


def check_source(config):
    """An absent test (even with disable: false) inherits the image default."""
    test = config.get("test")
    disable = config.get("disable", False)
    if isinstance(disable, str):
        disable = disable.lower()
    if disable is True or disable in ("true", "yes", "on"):
        return "disabled"
    if disable is not False and disable not in ("false", "no", "off"):
        raise ValueError("healthcheck.disable must be a literal boolean")
    if test == ["NONE"]:
        return "disabled"
    if test is None or test == []:
        return None
    if isinstance(test, str) and test.strip():
        return "compose"
    if (isinstance(test, list) and len(test) >= 2 and test[0] in ("CMD", "CMD-SHELL")
            and isinstance(test[1], str) and test[1].strip()):
        return "compose"
    raise ValueError(f"Invalid healthcheck test: {test!r}")


def inspect_image(key):
    image, platform = key
    os_name, arch, *variant = platform.split("/")
    command = ["skopeo", "--override-os", os_name, "--override-arch", arch]
    if variant:
        command.extend(["--override-variant", variant[0]])
    # Without --raw, conversion to OCI can silently discard Docker's Healthcheck.
    command.extend(["inspect", "--no-creds", "--config", "--raw", f"docker://{image}"])
    try:
        result = subprocess.run(command, capture_output=True, check=True, timeout=60)
        data = json.loads(result.stdout)
        if data["architecture"] != arch or data["os"] != os_name:
            raise ValueError("wrong platform")
        health = data["config"].get("Healthcheck") or {}
        return check_source({"test": health.get("Test")}) == "compose"
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        detail = exc.stderr.decode(errors="replace").strip() if isinstance(exc, subprocess.CalledProcessError) else str(exc)
        print(f"{image} ({platform}): {detail}", file=sys.stderr)
        return None


def stats(statuses):
    counts = Counter(statuses)
    total = sum(counts.values())
    if not total:
        raise ValueError("Empty healthcheck inventory")
    covered = counts["compose"] + counts["image"]
    percent = None if counts["unknown"] else round(100 * covered / total, 1)
    return dict(total=total, covered=covered, percent=percent, counts=dict(counts))


def measure(files, hosts, exceptions, offline=False):
    services, pending, dependencies = {}, {}, []
    excluded = {}
    by_project = {}
    for path, doc in sorted(files.items()):
        host = path.split("/")[0]
        # Each common module is a standalone project; tenant modules share names.
        project = path if host == "common" else str(Path(path).parent)
        for name, spec in (doc or {}).get("services", {}).items():
            key = f"{path}:{name}"
            if (project, name) in by_project:
                raise ValueError(f"Duplicate service {project}/{name}")
            by_project[project, name] = key
            deps = spec.get("depends_on", {})
            if isinstance(deps, dict):
                for target, condition in deps.items():
                    if condition.get("condition") == "service_healthy":
                        dependencies.append((key, project, target))
            if key in exceptions:
                reason = exceptions[key]
                if spec.get("restart") != "no" or not isinstance(reason, str) or not reason.strip():
                    raise ValueError(f'{key}: exclusion needs restart: "no" and a reason')
                excluded[key] = reason
                continue
            try:
                source = check_source(spec.get("healthcheck") or {})
            except ValueError as exc:
                raise ValueError(f"{key}: {exc}") from exc
            if source:
                services[key] = source
            elif "build" in spec:
                services[key] = "build"
            else:
                image = normalize(spec.get("image"))
                platform = spec.get("platform") or hosts.get(host)
                platforms = [platform] if platform else []
                if not platform and host == "common":
                    platforms = sorted(set(hosts.values()))
                if not image or not platforms:
                    raise ValueError(f"{key}: missing pinned image or platform")
                pending[key] = [(image, p) for p in platforms]
    stale = set(exceptions) - set(excluded)
    if stale:
        raise ValueError(f"Stale exclusions: {sorted(stale)}")
    cache = {}
    if not offline:
        images = sorted({k for keys in pending.values() for k in keys})
        with ThreadPoolExecutor(max_workers=4) as pool:
            cache.update(zip(images, pool.map(inspect_image, images)))
            retry = [key for key in images if cache[key] is None]
            cache.update(zip(retry, pool.map(inspect_image, retry)))
    for key, refs in pending.items():
        checks = [cache.get(ref) for ref in refs]
        services[key] = "unknown" if None in checks else "image" if all(checks) else "missing"
    warnings = []
    for key, project, name in dependencies:
        status = services.get(by_project.get((project, name)))
        if status not in COVERED and status != "unknown":
            warnings.append(f"{key}: service_healthy requires a check on {name}")
    groups = defaultdict(list)
    for key, status in services.items():
        groups[key.split("/")[0]].append(status)
    return dict(**stats(services.values()), hosts={h: stats(s) for h, s in sorted(groups.items())},
                services=dict(sorted(services.items())), excluded=excluded, warnings=warnings)


def percentage(row):
    return "unknown" if row["percent"] is None else f'{row["percent"]:g}%'


def summary(report):
    lines = [f"## Healthcheck coverage: {percentage(report)}", ""]
    lines += ["| Host | Compose | Image | Uncovered | Unknown | Total | Coverage |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for name, row in [*report["hosts"].items(), ("**Total**", report)]:
        c = Counter(row["counts"])
        missing = row["total"] - row["covered"] - c["unknown"]
        lines.append(f'| {name} | {c["compose"]} | {c["image"]} | {missing} | '
                     f'{c["unknown"]} | {row["total"]} | {percentage(row)} |')
    lines.append("")
    for key, status in report["services"].items():
        if status not in COVERED:
            lines.append(f"- `{key}`: {status}")
    for key, reason in report["excluded"].items():
        lines.append(f"- `{key}`: excluded — {reason}")
    lines.extend(f"- **Warning:** {warning}" for warning in report["warnings"])
    return "\n".join(lines) + "\n"


def badge(report):
    pct = report["percent"]
    color = "#4c1" if pct >= 90 else "#97ca00" if pct >= 75 else "#dfb317" if pct >= 50 else "#e05d44"
    value = percentage(report)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="177" height="20" role="img"
  aria-label="healthcheck coverage: {value}">
  <title>healthcheck coverage: {value} ({report['covered']}/{report['total']})</title>
  <clipPath id="r"><rect width="177" height="20" rx="3"/></clipPath>
  <g clip-path="url(#r)">
    <rect width="127" height="20" fill="#555"/>
    <rect x="127" width="50" height="20" fill="{color}"/>
  </g>
  <g font-family="Verdana,DejaVu Sans,sans-serif" font-size="11" fill="white" text-anchor="middle">
    <text x="63.5" y="14" textLength="115" lengthAdjust="spacingAndGlyphs">healthcheck coverage</text>
    <text x="152" y="14">{value}</text>
  </g>
</svg>
"""


def warn_changed(paths):
    """Only flag missing Compose commands in changed modules; images may provide their own."""
    try:
        report = measure(*inventory(), offline=True)
    except (OSError, subprocess.SubprocessError, ValueError, yaml.YAMLError) as exc:
        print(f"WARNING: {exc}")
        return
    for key, status in report["services"].items():
        if key.rsplit(":", 1)[0] not in paths or status in COVERED:
            continue
        if status == "unknown":
            print(f"WARNING: {key}: no Compose healthcheck; image HEALTHCHECK not checked offline")
        elif status == "disabled":
            print(f"WARNING: {key}: healthcheck disabled")
        else:
            print(f"WARNING: {key}: no Compose healthcheck for local build")
    for warning in report["warnings"]:
        print(f"WARNING: {warning}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--pre-commit", nargs="+", metavar="FILE", help="Warn about changed modules offline")
    mode.add_argument("--offline", action="store_true", help="Only validate local declarations")
    parser.add_argument("--output", type=Path, help="Directory for JSON, Markdown and SVG")
    args = parser.parse_args()
    if args.pre_commit:
        warn_changed(set(args.pre_commit))
        return 0
    report = measure(*inventory(), offline=args.offline)
    text = summary(report)
    print(text, end="")
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "coverage.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        (args.output / "summary.md").write_text(text)
        svg = args.output / "healthcheck.svg"
        if not args.offline and report["percent"] is not None:
            svg.write_text(badge(report))
        else:
            svg.unlink(missing_ok=True)
    return int(not args.offline and report["percent"] is None)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, subprocess.SubprocessError, ValueError, yaml.YAMLError) as error:
        sys.exit(str(error))
