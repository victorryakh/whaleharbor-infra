"""Read a v1 snapshot and run Grype with a single, pre-updated database."""
import argparse
import json
import os
import re
import subprocess
from collections import Counter
from pathlib import Path


def load_snapshot(root):
    data = json.loads((root / "index.json").read_text())
    if data["schema_version"] != 1 or not data["images"]:
        raise ValueError("Expected a non-empty v1 SBOM index")
    for item in data["images"]:
        key = item["id"]
        if not re.fullmatch("[a-f0-9]{64}", key) or item["status"] != "generated":
            raise ValueError("Incomplete snapshot or invalid image id")
        if item["sbom"]["syft"] != f"images/{key}/sbom.syft.json":
            raise ValueError("Unexpected SBOM path")
    if any(s["status"] == "unresolved" for s in data["skipped"]):
        raise ValueError("Unresolved declarations")
    return data


def summarize(matches):
    counts = Counter()
    ids = set()
    for match in matches:
        vuln = match["vulnerability"]
        ids.add(vuln["id"])
        counts[vuln["severity"]] += 1
        if vuln.get("fix", {}).get("state") == "fixed":
            counts["fixable"] += 1
            if vuln["severity"] == "Critical":
                counts["critical_fixable"] += 1
    return counts, ids


def scan(root, out):
    data = load_snapshot(root)
    out.mkdir(parents=True)
    db = json.loads(subprocess.check_output(["grype", "db", "status", "-o", "json"]))
    if not db["valid"]:
        raise ValueError("Invalid Grype database")
    version = json.loads(subprocess.check_output(["grype", "version", "-o", "json"]))["version"]
    report = dict(commit=data["commit"], generated_at=data["generated_at"], grype=version,
                  database=db, images=[], skipped=data["skipped"])
    lines = ["## Container vulnerabilities", "",
             f"SBOM `{data['commit']}` · {data['generated_at']}",
             f"Grype {version} · database {db.get('built', 'unknown')}", "",
             "| Image | Platform | Critical | High | Medium | Low | Other | Fixable |",
             "|---|---|---|---|---|---|---|---|"]
    unique, totals = set(), Counter()
    failed = 0
    for item in data["images"]:
        result = {k: item[k] for k in ("id", "image", "platform", "references")}
        report["images"].append(result)
        label = f"| `{item['image']}` | {item['platform']} |"
        try:
            path = root / item["sbom"]["syft"]
            if not isinstance(json.loads(path.read_text())["artifacts"], list):
                raise ValueError("Invalid Syft document")
            target = out / (item["id"] + ".grype.json")
            with target.open("w") as stream:
                subprocess.run(["grype", f"sbom:{path}", "-o", "json"], check=True,
                               stdout=stream, timeout=300,
                               env={**os.environ, "GRYPE_DB_AUTO_UPDATE": "false"})
            matches = json.loads(target.read_text())["matches"]
            counts, ids = summarize(matches)
            unique.update(ids)
            totals.update(counts)
            result.update(status="scanned", counts=counts, matches=len(matches), report=target.name)
            main = [counts[k] for k in ("Critical", "High", "Medium", "Low")]
            cells = main + [len(matches) - sum(main), counts["fixable"]]
            lines.append(label + " " + " | ".join(map(str, cells)) + " |")
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as error:
            failed += 1
            result.update(status="failed", error=str(error))
            lines.append(label + " failed | — | — | — | — | — |")
    total = sum(r.get("matches", 0) for r in report["images"])
    report.update(unique_ids=len(unique), matches=total, failed=failed)
    lines.extend(["", f"{total} matches · {len(unique)} unique vulnerability IDs · "
                  f"{failed} failed scans · {len(data['skipped'])} excluded declarations"])
    if totals["Critical"] or totals["High"]:
        print(f"::warning::Critical: {totals['Critical']}, High: {totals['High']}")
    if totals["critical_fixable"]:
        print(f"::warning::Critical with a fix: {totals['critical_fixable']}")
    (out / "index.json").write_text(json.dumps(report, indent=2))
    (out / "summary.md").write_text("\n".join(lines) + "\n")
    return not failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    raise SystemExit(not scan(args.snapshot, args.output))
