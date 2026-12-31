"""Run from the repository root with a new output directory."""
import argparse
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from discover import inventory


def generate(item, out):
    folder = Path("images") / item["id"]
    (out / folder).mkdir(parents=True)
    syft = folder / "sbom.syft.json"
    cdx = folder / "sbom.cdx.json"
    subprocess.run(["syft", "scan", "registry:" + item["image"], "--platform", item["platform"],
                    "-o", f"syft-json={out / syft}", "-o", f"cyclonedx-json={out / cdx}"],
                   check=True, timeout=600)
    data = json.loads((out / syft).read_text())
    metadata = data["source"]["metadata"]
    actual = metadata["os"] + "/" + metadata["architecture"]
    if actual != "/".join(item["platform"].split("/")[:2]):
        raise ValueError(f"Unexpected platform: {actual}")
    if json.loads((out / cdx).read_text())["bomFormat"] != "CycloneDX":
        raise ValueError("Invalid CycloneDX output")
    item.update(status="generated", manifest_digest=metadata["manifestDigest"],
                sbom={"syft": str(syft), "cyclonedx": str(cdx)},
                packages=len(data["artifacts"]))


def run(images, skipped, out):
    out.mkdir(parents=True)
    index = dict(schema_version=1, generated_at=datetime.now(timezone.utc).isoformat(),
                 commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                 generator=json.loads(subprocess.check_output(["syft", "version", "-o", "json"]))["version"],
                 images=images, skipped=skipped)
    for item in images:
        try:
            generate(item, out)
        except (subprocess.SubprocessError, OSError, KeyError, ValueError) as error:
            item.update(status="failed", error=str(error))
        (out / "index.json").write_text(json.dumps(index, indent=2))
    count = sum(i["status"] == "generated" for i in images)
    lines = ["## Container SBOM", "", f"Commit `{index['commit']}` · Syft {index['generator']}",
             "", f"Generated **{count}/{len(images)}** unique image/platform SBOMs.",
             "", "| Image | Platform | Status | Packages |", "|---|---|---|---|"]
    for i in images:
        lines.append(f"| `{i['image']}` | {i['platform']} | {i['status']} | {i.get('packages', '-')} |")
    lines.extend(["", "### Outside coverage", ""])
    for s in skipped:
        lines.append(f"- `{s['file']}` · {s['service']} · {s['status']}")
    (out / "summary.md").write_text("\n".join(lines) + "\n")
    return count > 0 and count == len(images) and not any(s["status"] == "unresolved" for s in skipped)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    raise SystemExit(not run(*inventory(), args.output))
