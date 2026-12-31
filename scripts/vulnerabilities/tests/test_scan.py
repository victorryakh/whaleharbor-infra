import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scan import load_snapshot, summarize
from select_run import select


class Scan(unittest.TestCase):
    def test_findings(self):
        match = {"vulnerability": {"severity": "Critical", "id": "A", "fix": {"state": "fixed"}}}
        counts, ids = summarize([match, match])
        self.assertEqual(counts["critical_fixable"], 2)
        self.assertEqual(ids, {"A"})
        self.assertFalse(summarize([])[0])

    def test_invalid_snapshots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for data in [{"schema_version": 2}, {"schema_version": 1, "images": []},
                         {"schema_version": 1, "images": [{"id": "a"*64, "status": "generated",
                                                           "sbom": {"syft": "../bad"}}]}]:
                (root / "index.json").write_text(json.dumps(data))
                with self.assertRaises(ValueError):
                    load_snapshot(root)

    def test_trusted_snapshots_only(self):
        now = datetime.now(timezone.utc)
        run = dict(head_repository={"full_name": "org/repo"}, head_branch="main", id=1,
                   path=".github/workflows/sbom.yml", event="push", conclusion="success",
                   created_at=now.isoformat())
        self.assertEqual(select([run], "org/repo", now), run)
        for change in [dict(event="pull_request"), dict(head_branch="feature"),
                       dict(conclusion="failure"), dict(path="other"), dict(head_repository=None)]:
            with self.assertRaises(ValueError):
                select([run | change], "org/repo", now, "1")
        run["created_at"] = "2020-01-01T00:00:00Z"
        with self.assertRaises(ValueError):
            select([run], "org/repo", now)
        self.assertEqual(select([run], "org/repo", now, "1"), run)
