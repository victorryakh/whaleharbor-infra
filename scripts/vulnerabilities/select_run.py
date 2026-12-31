"""Resolve only successful snapshots produced on main by the SBOM workflow."""
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone


def select(runs, repo, now, requested=""):
    for run in runs:
        if (run["head_repository"] and run["head_repository"]["full_name"] == repo
                and run["head_branch"] == "main" and run["conclusion"] == "success"
                and run["event"] in ("push", "schedule", "workflow_dispatch")
                and run["path"] == ".github/workflows/sbom.yml"):
            if requested:
                if str(run["id"]) == requested:
                    return run
            elif now - datetime.fromisoformat(run["created_at"]) <= timedelta(days=8):
                return run
    raise ValueError("No trusted SBOM run found. Generate a fresh snapshot on main.")


def api(path):
    return json.loads(subprocess.check_output(["gh", "api", path]))


if __name__ == "__main__":
    repo = os.environ["GITHUB_REPOSITORY"]
    explicit = os.getenv("REQUESTED", "")
    wanted = explicit or os.getenv("TRIGGER", "")
    base = f"repos/{repo}/actions"
    if wanted:
        runs = [api(f"{base}/runs/{int(wanted)}")]
    else:
        runs = api(f"{base}/workflows/sbom.yml/runs?branch=main&status=success&per_page=100")["workflow_runs"]
    run = select(runs, repo, datetime.now(timezone.utc), explicit)
    if not explicit:
        subprocess.run(["git", "diff", "--exit-code", "--quiet", run["head_sha"], "HEAD",
                        "--", "*/compose.yml", "*.compose.yml", "scripts/sbom/platforms.yml"],
                       check=True)
    with open(os.environ["GITHUB_OUTPUT"], "a") as stream:
        print(f"run_id={run['id']}", file=stream)
        print(f"commit={run['head_sha']}", file=stream)
