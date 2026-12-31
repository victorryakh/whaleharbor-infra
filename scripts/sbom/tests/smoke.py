"""Opt-in integration test. Requires registry access and an initialized Grype DB."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from discover import discover
from generate import run

image = "alpine@sha256:69447917796609cfd4bc55d0e4989e311549510ca3c5ee4eb768e25dce5f78bc"
files = {"test/demo/compose.yml": {"services": {"alpine": {"image": image}}}}
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    if not run(*discover(files, {"test": "linux/amd64"}), root / "sbom"):
        raise RuntimeError((root / "sbom/index.json").read_text())
    subprocess.run([sys.executable, "scripts/vulnerabilities/scan.py", root / "sbom", root / "report"],
                   check=True)
    report = json.loads((root / "report/index.json").read_text())
    assert report["images"][0]["status"] == "scanned"
    print((root / "report/summary.md").read_text())
