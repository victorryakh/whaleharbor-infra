"""Regression tests for pinning policy and its common bypasses."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import image_digests as CHECK

PIN = "registry.example:5000/team/app:1.2.3@sha256:" + "a" * 64


class ImageDigestTests(unittest.TestCase):
    def test_literal_digest_required(self):
        for image in ("app", "app:latest", "app:main", "app:lts", "app:1.2.3",
                      "${IMAGE}", "app@sha256:${DIGEST}", PIN + "a",
                      PIN[:-1], PIN.replace("sha256", "sha512"),
                      "${REPO}@sha256:" + "a" * 64, None):
            with self.subTest(image=image):
                self.assertIsNotNone(CHECK.image_error(image, "test"))
        for image in (PIN, "app@sha256:" + "0" * 64):
            self.assertIsNone(CHECK.image_error(image, "test"))

    def test_missing_version_is_only_a_warning(self):
        for tag in ("", ":latest", ":main", ":main-stable", ":lts", ":release"):
            with self.subTest(tag=tag):
                warnings = []
                image = "registry.example:5000/app" + tag + "@sha256:" + "a" * 64
                self.assertIsNone(CHECK.image_error(image, "test", warnings))
                self.assertEqual(len(warnings), 1)
                self.assertIn("WARNING", warnings[0])
        for tag in ("1.2.3", "v1.2.3", "version-1.2.3", "2026.10.2-abcdef", "16-alpine"):
            warnings = []
            image = f"app:{tag}@sha256:" + "a" * 64
            self.assertIsNone(CHECK.image_error(image, "test", warnings))
            self.assertEqual(warnings, [])

    def test_compose_aliases_merges_and_duplicate_declarations(self):
        source = f"""---
x-base: &base
  image: app:latest
services:
  alias: *base
  merged:
    <<: [*base]
    image: {PIN}
  duplicate:
    image: app:main
    image: {PIN}
"""
        errors = list(CHECK.check_compose(source, "compose.yaml"))
        self.assertEqual(len(errors), 3)
        self.assertTrue(any("services.alias" in error for error in errors))
        self.assertTrue(any("services.merged" in error for error in errors))
        self.assertTrue(any("services.duplicate" in error for error in errors))

    def test_compose_comments_profiles_and_build_only(self):
        source = f"""---
services:
  app:
    # image: app:latest
    image: "{PIN}"
    environment:
      image: "not an image reference"
  local:
    build: .
  disabled:
    profiles: [disabled]
    image: app:lts
"""
        errors = list(CHECK.check_compose(source, "compose.yml"))
        self.assertEqual(len(errors), 1)
        self.assertIn("services.disabled", errors[0])

    def test_invalid_image_node(self):
        errors = list(CHECK.check_compose(
            "services:\n  app:\n    image: [app, latest]\n", "compose.yml"
        ))
        self.assertEqual(len(errors), 1)

    def test_inline_dockerfile(self):
        errors = list(CHECK.check_compose(
            "services:\n  app:\n    build:\n      dockerfile_inline: |\n"
            "        FROM alpine:latest\n", "compose.yml"
        ))
        self.assertEqual(len(errors), 1)

    def test_inventory_uses_service_platform_with_merge_precedence(self):
        source = f"""---
x-arm: &arm {{platform: linux/arm64}}
x-amd: &amd {{platform: linux/amd64}}
services:
  profiled:
    <<: [*arm, *amd]
    profiles: [optional]
    image: {PIN}
  overridden:
    <<: *arm
    platform: linux/amd64
    build:
      dockerfile_inline: |
        FROM --platform=$TARGETPLATFORM {PIN}
        COPY --from={PIN} /out /app
        FROM --platform=linux/arm64 {PIN}
"""
        seen = []

        def record(image, location, platform):
            seen.append((image, platform))

        errors = list(CHECK.check_compose(source, "compose.yml", record_image=record))
        self.assertEqual(errors, [])
        self.assertEqual(seen, [
            (PIN, "linux/arm64"), (PIN, "linux/amd64"),
            (PIN, "linux/amd64"), (PIN, "linux/arm64"),
        ])

    def test_multistage_dockerfile_and_external_copy(self):
        source = (
            f"FROM --platform=$BUILDPLATFORM {PIN} AS builder\n"
            "RUN echo hello \\\n"
            "    && echo 'FROM app:latest'\n"
            "FROM builder AS intermediate\n"
            "FROM scratch\n"
            "COPY --from=builder /out /app\n"
            "COPY --from=0 /out /app\n"
            f"COPY --from={PIN} /out /app\n"
        )
        self.assertEqual(list(CHECK.check_dockerfile(source, "Dockerfile")), [])
        errors = list(CHECK.check_dockerfile(
            source + "COPY --from=app:latest /out /app\n", "Dockerfile"
        ))
        self.assertEqual(len(errors), 1)

    def test_from_continuation_comments_and_argument_override(self):
        source = (
            f"ARG BASE={PIN}\n"
            "FROM \\\n"
            "# ignored comment\n"
            "  ${BASE} AS build\n"
        )
        errors = list(CHECK.check_dockerfile(source, "Dockerfile"))
        self.assertEqual(len(errors), 1)
        self.assertIn("Dockerfile:2:", errors[0])
        self.assertIn("${BASE}", errors[0])

    def test_alternate_escape_and_case(self):
        source = f"# escape=`\nfrom\t`\n  {PIN} as build\nFROM build\n"
        self.assertEqual(list(CHECK.check_dockerfile(source, "Dockerfile")), [])

    def test_fail_closed_on_unsupported_heredoc(self):
        errors = list(CHECK.check_dockerfile(
            "FROM scratch\nCOPY <<EOF /file\nFROM app:latest\nEOF\n", "Dockerfile"
        ))
        self.assertEqual(len(errors), 1)
        self.assertIn("heredoc", errors[0])

    def test_yaml_extensions_and_dockerfile_names(self):
        for name in ("Dockerfile", "Dockerfile.prod", "app.dockerfile"):
            self.assertTrue(CHECK.is_dockerfile(Path(name)))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "docker-compose.yaml"
            path.write_text(f"services:\n  app:\n    image: {PIN}\n")
            self.assertEqual(CHECK.main([str(path)]), 0)

    def test_repository_scan_rejects_unpinned_tracked_files(self):
        script = str(Path(__file__).with_name("check-image-digests.py").resolve())
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run(["git", "init", "-q", directory], check=True)
            path = Path(directory) / "stack.yaml"
            path.write_text("services:\n  app:\n    image: app:latest\n")
            subprocess.run(["git", "add", "stack.yaml"], cwd=directory, check=True)
            result = subprocess.run(
                [sys.executable, script], cwd=directory, capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("stack.yaml:3", result.stderr)
            path.write_text(f"services:\n  app:\n    image: {PIN}\n")
            result = subprocess.run(
                [sys.executable, script], cwd=directory, capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_malformed_yaml_fails(self):
        script = str(Path(__file__).with_name("check-image-digests.py").resolve())
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "compose.yaml"
            path.write_text("services: [\n")
            result = subprocess.run(
                [sys.executable, script, str(path)], capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("compose.yaml", result.stderr)

    def test_warning_exit_status_and_output(self):
        script = str(Path(__file__).with_name("check-image-digests.py").resolve())
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "compose.yml"
            path.write_text("services:\n  app:\n    image: app@sha256:" + "a" * 64 + "\n")
            result = subprocess.run(
                [sys.executable, script, str(path)], capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0)
            self.assertIn("WARNING", result.stderr)


if __name__ == "__main__":
    unittest.main()
