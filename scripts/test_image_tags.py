"""Regression tests for registry checks and selection against the base commit."""

import hashlib
import importlib
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

CHECK = importlib.import_module("check-image-tags")
NAME = "registry.example:5000/team/app"
TAG = f"{NAME}:1.2.3"
MANIFEST = b'{"schemaVersion":2,"manifests":[]}'
DIGEST = "sha256:" + hashlib.sha256(MANIFEST).hexdigest()
OTHER = "sha256:" + "b" * 64
PIN = f"{TAG}@{DIGEST}"


class ImageTagTests(unittest.TestCase):
    @patch.object(CHECK.subprocess, "run")
    def test_resolves_tag_without_digest_and_hashes_raw_manifest(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, MANIFEST, b"")
        self.assertEqual(CHECK.check_references({PIN: ["compose.yml:4"]}), [])
        run.assert_called_once_with(
            ["skopeo", "inspect", "--no-creds", "--raw", f"docker://{TAG}"],
            capture_output=True,
            timeout=30,
        )

    @patch.object(CHECK, "resolve_tag", return_value=DIGEST)
    def test_rejects_mismatch_and_resolves_each_tag_once(self, resolve):
        errors = CHECK.check_references({PIN: ["compose.yml:4"], f"{TAG}@{OTHER}": ["Dockerfile:1"]})
        self.assertEqual(len(errors), 1)
        self.assertIn("Dockerfile:1", errors[0])
        self.assertIn(DIGEST, errors[0])
        self.assertIn(OTHER, errors[0])
        resolve.assert_called_once_with(TAG)

    @patch.object(CHECK.subprocess, "run")
    def test_distinguishes_missing_tag_from_registry_errors(self, run):
        for detail, diagnostic in (
            (b"manifest unknown", "тег не найден"),
            (b"too many requests", "сбой запроса к реестру"),
            (b"unauthorized", "сбой запроса к реестру"),
        ):
            with self.subTest(detail=detail):
                run.return_value = subprocess.CompletedProcess([], 1, b"", detail)
                errors = CHECK.check_references({PIN: ["compose.yml:4"]})
                self.assertEqual(len(errors), 1)
                self.assertIn(diagnostic, errors[0])

    @patch.object(CHECK.subprocess, "run", side_effect=subprocess.TimeoutExpired("skopeo", 30))
    def test_timeout_is_a_registry_error(self, _run):
        errors = CHECK.check_references({PIN: ["compose.yml:4"]})
        self.assertIn("сбой запроса к реестру", errors[0])
        self.assertIn("timed out", errors[0])

    def test_ignores_line_shifts_and_removals_but_checks_changed_pins(self):
        compose, dockerfile = Path("compose.yml"), Path("Dockerfile")
        old_pin = f"{TAG}@{OTHER}"
        base = {
            compose: {PIN: ["compose.yml:4"]},
            dockerfile: {old_pin: ["Dockerfile:1"], f"{NAME}:old@{DIGEST}": ["Dockerfile:2"]},
        }
        current = {
            compose: {PIN: ["compose.yml:5"]},
            dockerfile: {PIN: ["Dockerfile:1"]},
        }
        self.assertEqual(CHECK.changed_references(current, base), {PIN: ["Dockerfile:1"]})

    @patch.object(CHECK, "image_files", return_value=[Path("compose.yml"), Path("Dockerfile")])
    @patch.object(Path, "read_text")
    def test_inventory_excludes_digest_only_references(self, read_text, _image_files):
        read_text.side_effect = [
            f"services:\n  app:\n    image: {NAME}@{DIGEST}\n",
            f"FROM {PIN}\n",
        ]
        inventory = CHECK.inventory()
        self.assertEqual(inventory[Path("compose.yml")], {})
        self.assertEqual(inventory[Path("Dockerfile")], {PIN: ["Dockerfile:1"]})


if __name__ == "__main__":
    unittest.main()
