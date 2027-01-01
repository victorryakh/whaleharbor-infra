import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from healthcheck import coverage as hc


MODULE = "host/tenant/app.compose.yml"
HOSTS = {"host": "linux/amd64", "pi": "linux/arm64"}
IMAGE = "docker.io/example/app@sha256:" + "a" * 64
CHECK = {"healthcheck": {"test": ["CMD", "check"]}}


def measure(services, **kwargs):
    return hc.measure({MODULE: {"services": services}}, HOSTS, {}, **kwargs)


class CoverageTest(unittest.TestCase):
    def test_declarations(self):
        for test in ("check", ["CMD", "check"], ["CMD-SHELL", "check"]):
            self.assertEqual(hc.check_source({"test": test}), "compose")
        for invalid in (" ", ["CMD"], ["CMD-SHELL", ""], ["RUN", "check"]):
            with self.assertRaises(ValueError):
                hc.check_source({"test": invalid})
        self.assertIsNone(hc.check_source({"disable": False, "interval": "1m"}))

    def test_disable_literals(self):
        for value in (True, "true", "True", "ON", "yes"):
            self.assertEqual(hc.check_source({"disable": value, "test": "check"}), "disabled")
        for value in (False, "false", "FALSE", "off", "no"):
            self.assertIsNone(hc.check_source({"disable": value}))
        for value in ("${DISABLED:-true}", "1", 0, None):
            with self.assertRaisesRegex(ValueError, "literal boolean"):
                hc.check_source({"disable": value})

    @patch.object(hc, "inspect_image", return_value=True)
    def test_overrides_and_profiles(self, inspect):
        report = measure({
            "explicit": {**CHECK, "image": IMAGE},
            "inherit": {"image": IMAGE, "healthcheck": {"disable": False}},
            "profile": {"image": IMAGE, "profiles": ["optional"]},
            "off": {"image": IMAGE, "healthcheck": {"disable": True}},
            "none": {"image": IMAGE, "healthcheck": {"test": ["NONE"]}},
            "local": {"build": "."},
            "checked": {**CHECK, "build": "."},
        })
        inspect.assert_called_once_with((IMAGE, "linux/amd64"))
        self.assertEqual(report["counts"], {"compose": 2, "image": 2, "disabled": 2, "build": 1})
        self.assertEqual(report["percent"], 57.1)
        self.assertIn("57.1%", ElementTree.fromstring(hc.badge(report)).get("aria-label"))

    @patch.object(hc, "inspect_image", side_effect=lambda key: key[1] == "linux/amd64")
    def test_common_requires_all_architectures_and_counts_once(self, inspect):
        files = {
            "common/tool.compose.yml": {"services": {"tool": {"image": IMAGE}}},
            MODULE: {"services": {"tool": {"image": IMAGE}}},
            "host/other/app.compose.yml": {"services": {"tool": CHECK}},
            "host/tenant/compose.yml": {"include": [{"path": ["./app.compose.yml"]}]},
        }
        report = hc.measure(files, HOSTS, {})
        self.assertEqual(inspect.call_count, 2)
        self.assertEqual(report["total"], 3)
        self.assertEqual(report["hosts"]["common"]["percent"], 0)
        self.assertEqual(report["hosts"]["host"]["percent"], 100)

    def test_exclusions(self):
        services = {"app": CHECK, "init": {"restart": "no", "image": IMAGE}}
        files = {MODULE: {"services": services}}
        key = MODULE + ":init"
        self.assertEqual(hc.measure(files, HOSTS, {key: "migration"})["total"], 1)
        services["init"]["depends_on"] = {"db": {"condition": "service_healthy"}}
        self.assertTrue(hc.measure(files, HOSTS, {key: "migration"})["warnings"])
        for invalid in ({key: ""}, {"missing": "old"}, {MODULE + ":app": "long-running"}):
            with self.assertRaises(ValueError):
                hc.measure(files, HOSTS, invalid, offline=True)
        with self.assertRaises(ValueError):
            measure({})

    @patch.object(hc, "inspect_image", return_value=False)
    def test_dependencies_and_offline(self, inspect):
        app = {**CHECK, "depends_on": {"db": {"condition": "service_healthy"}}}
        services = {"app": app, "db": {"image": IMAGE}}
        report = measure(services, offline=True)
        self.assertIsNone(report["percent"])
        self.assertFalse(report["warnings"])
        inspect.assert_not_called()
        self.assertTrue(measure(services)["warnings"])
        self.assertTrue(measure({"app": app}, offline=True)["warnings"])
        services["db"]["healthcheck"] = {"disable": "true"}
        self.assertTrue(measure(services, offline=True)["warnings"])
        services["db"] = CHECK
        self.assertFalse(measure(services)["warnings"])

    @patch.object(hc, "inspect_image", return_value=None)
    def test_registry_error_is_not_missing(self, inspect):
        report = measure({"api": {"image": IMAGE}})
        self.assertEqual(inspect.call_count, 2)
        self.assertIsNone(report["percent"])
        self.assertIn("unknown", hc.summary(report))

    @patch.object(subprocess, "run")
    def test_raw_image_config(self, run):
        for test, expected in ((["CMD", "check"], True), (["NONE"], False), (None, False)):
            run.return_value.stdout = json.dumps({
                "architecture": "arm64", "os": "linux", "config": {"Healthcheck": {"Test": test}},
            })
            self.assertIs(hc.inspect_image((IMAGE, "linux/arm64")), expected)
        command = run.call_args.args[0]
        for option in ("--no-creds", "--config", "--raw", "arm64", f"docker://{IMAGE}"):
            self.assertIn(option, command)

    @patch.object(hc, "inspect_image")
    def test_pre_commit_only_warns_and_never_inspects_images(self, inspect):
        services = {
            "api": {"image": IMAGE},
            "local": {"build": "."},
            "off": {"healthcheck": {"disable": "true"}},
            "checked": CHECK,
        }
        files = {
            MODULE: {"services": services},
            "common/other.compose.yml": {"services": {"other": {"image": IMAGE}}},
        }
        with (
            patch.object(hc, "inventory", return_value=(files, HOSTS, {})),
            patch.object(sys, "argv", ["coverage.py", "--pre-commit", MODULE]),
            redirect_stdout(StringIO()) as out,
        ):
            self.assertEqual(hc.main(), 0)
        inspect.assert_not_called()
        for name in ("api", "local", "off"):
            self.assertIn(f"WARNING: {MODULE}:{name}:", out.getvalue())
        self.assertNotIn(":checked:", out.getvalue())
        self.assertNotIn(":other:", out.getvalue())

    @patch.object(hc, "inspect_image", return_value=False)
    def test_uncovered_services_do_not_block_report(self, inspect):
        services = {
            "db": {"image": IMAGE},
            "app": {"build": ".", "depends_on": {"db": {"condition": "service_healthy"}}},
        }
        files = {MODULE: {"services": services}}
        with (
            tempfile.TemporaryDirectory() as dest,
            patch.object(hc, "inventory", return_value=(files, HOSTS, {})),
            patch.object(sys, "argv", ["coverage.py", "--output", dest]),
            redirect_stdout(StringIO()) as out,
        ):
            self.assertEqual(hc.main(), 0)
            self.assertIn("service_healthy", out.getvalue())
            self.assertIn("0%", (Path(dest) / "healthcheck.svg").read_text())
            inspect.return_value = None
            self.assertEqual(hc.main(), 1)
            self.assertFalse((Path(dest) / "healthcheck.svg").exists())

    def test_firefly_cron_requires_active_job_and_matching_token(self):
        path = Path(__file__).resolve().parents[3] / "g580/victorryakh/firefly.compose.yml"
        cron = yaml.safe_load(path.read_text())["services"]["cron"]
        command = cron["healthcheck"]["test"].replace("$$", "$")
        script = 'pidof() { return 0; }; crontab() { echo "$LINE"; }; ' + command
        job = "0 3 * * * wget -qO- http://app:8080/api/v1/cron/secret; echo"
        for line, token, success in (
            (job, "secret", True), ("# " + job, "secret", False), ("1" + job, "secret", False),
            (job, "wrong", False), (job.replace("secret", ""), "", False),
        ):
            result = subprocess.run(
                ["sh", "-c", script], env={"STATIC_CRON_TOKEN": token, "LINE": line}, capture_output=True,
            )
            self.assertEqual(result.returncode == 0, success)
            self.assertEqual(result.stdout + result.stderr, b"")
