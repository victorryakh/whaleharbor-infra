import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import discover
import generate

PIN = "alpine:3@sha256:" + "a" * 64


class Discovery(unittest.TestCase):
    def test_includes_and_platforms(self):
        module = {"services": {"a": {"image": PIN, "profiles": ["opt"]},
                               "b": {"image": "docker.io/library/" + PIN, "platform": "linux/amd64"}}}
        files = {"x/t/compose.yml": {"include": [{"path": ["../../common/m.compose.yml"]}]},
                 "y/t/compose.yml": {"include": ["../../common/m.compose.yml"]},
                 "common/m.compose.yml": module}
        images, skipped = discover.discover(files, {"x": "linux/amd64", "y": "linux/arm64"})
        self.assertFalse(skipped)
        self.assertEqual([len(i["references"]) for i in images], [3, 1])
        self.assertEqual(images[1]["references"][0]["profiles"], ["opt"])

    def test_exclusions(self):
        files = {"x/t/compose.yml": {"services": {"local": {"build": ".", "image": PIN},
                                                 "missing": {"image": PIN},
                                                 "tag": {"image": "alpine:3"}}},
                 "common/m.compose.yml": {"services": {"unused": {"image": PIN}}}}
        images, skipped = discover.discover(files, {})
        self.assertEqual(images, [])
        self.assertEqual([s["status"] for s in skipped],
                         ["local_build", "unresolved", "unresolved", "unattached"])
        self.assertIsNone(discover.normalize("alpine:3"))
        self.assertIsNone(discover.normalize("alpine@${DIGEST}"))

    def test_missing_include(self):
        with self.assertRaises(ValueError):
            discover.discover({"x/t/compose.yml": {"include": ["missing.yml"]}}, {})

    @patch("generate.subprocess.check_output", side_effect=["commit", '{"version":"test"}'])
    def test_partial_report(self, _):
        items = [dict(image=PIN, platform="linux/amd64") for _ in range(2)]
        with tempfile.TemporaryDirectory() as tmp, patch("generate.generate") as gen:
            gen.side_effect = [ValueError("bad image"), None]
            items[1]["status"] = "generated"
            out = Path(tmp) / "result"
            self.assertFalse(generate.run(items, [], out))
            self.assertEqual(gen.call_count, 2)
            self.assertEqual(json.loads((out / "index.json").read_text())["images"][0]["status"], "failed")
