# Copyright © 2026 Devin B. Royal. All Rights Reserved.
"""
JAVA1KIND™ AI Application Deployment Toolkit — Test Suite
Product ID: J1K-ADT-007
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from core.deployment_toolkit import (
    CloudflarePagesGenerator,
    DeploymentOrchestrator,
    DeploymentReadinessChecker,
    DockerComposeGenerator,
    DockerfileGenerator,
    NginxConfigGenerator,
    ProjectDetector,
    ProjectProfile,
)


class TestProjectDetector(unittest.TestCase):

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()

    def _write(self, path, content):
        full = os.path.join(self.tmpdir, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        Path(full).write_text(content)

    def test_detects_flask_project(self):
        self._write("app.py", "from flask import Flask\napp = Flask(__name__)\n")
        self._write("requirements.txt", "flask>=3.0\n")
        detector = ProjectDetector()
        profile = detector.detect(self.tmpdir)
        self.assertEqual(profile.runtime, "python")
        self.assertEqual(profile.framework, "flask")
        self.assertTrue(profile.has_requirements)

    def test_detects_node_project(self):
        self._write("package.json", json.dumps({"name": "test", "dependencies": {"express": "^4.18.0"}, "scripts": {"start": "node index.js"}}))
        self._write("index.js", "const express = require('express');\n")
        detector = ProjectDetector()
        profile = detector.detect(self.tmpdir)
        self.assertEqual(profile.runtime, "node")
        self.assertTrue(profile.has_package_json)

    def test_detects_dockerfile_exists(self):
        self._write("Dockerfile", "FROM python:3.11\n")
        self._write("app.py", "pass\n")
        detector = ProjectDetector()
        profile = detector.detect(self.tmpdir)
        self.assertTrue(profile.has_dockerfile)

    def test_detects_port_from_flask_app(self):
        self._write("app.py", "app.run(host='0.0.0.0', port=5000)\n")
        self._write("requirements.txt", "flask\n")
        detector = ProjectDetector()
        profile = detector.detect(self.tmpdir)
        self.assertEqual(profile.detected_port, 5000)

    def test_detects_sqlite_database(self):
        self._write("app.py", "import sqlite3\nconn = sqlite3.connect('app.db')\n")
        self._write("requirements.txt", "flask\n")
        detector = ProjectDetector()
        profile = detector.detect(self.tmpdir)
        self.assertEqual(profile.database_type, "sqlite")
        self.assertTrue(profile.has_database)


class TestDockerfileGenerator(unittest.TestCase):

    def _make_python_profile(self, tmpdir):
        return ProjectProfile(
            root_path=tmpdir, framework="flask", runtime="python",
            runtime_version="3.11", has_dockerfile=False, has_requirements=True,
            has_package_json=False, has_database=False, database_type="none",
            env_file_exists=True, detected_port=5000, static_output_dir=None,
            build_command=None, start_command="python app.py", test_command="pytest",
        )

    def test_generates_python_dockerfile(self):
        with tempfile.TemporaryDirectory() as tmp:
            profile = self._make_python_profile(tmp)
            gen = DockerfileGenerator()
            dockerfile = gen.generate(profile)
            self.assertIn("FROM python:", dockerfile)
            self.assertIn("EXPOSE 5000", dockerfile)
            self.assertIn("Copyright © 2026 Devin B. Royal", dockerfile)

    def test_python_dockerfile_has_healthcheck(self):
        with tempfile.TemporaryDirectory() as tmp:
            profile = self._make_python_profile(tmp)
            gen = DockerfileGenerator()
            dockerfile = gen.generate(profile)
            self.assertIn("HEALTHCHECK", dockerfile)

    def test_python_dockerfile_has_nonroot_user(self):
        with tempfile.TemporaryDirectory() as tmp:
            profile = self._make_python_profile(tmp)
            gen = DockerfileGenerator()
            dockerfile = gen.generate(profile)
            self.assertIn("appuser", dockerfile)


class TestDeploymentReadinessChecker(unittest.TestCase):

    def _make_ready_profile(self, tmpdir):
        return ProjectProfile(
            root_path=tmpdir, framework="flask", runtime="python",
            runtime_version="3.11", has_dockerfile=True, has_requirements=True,
            has_package_json=False, has_database=False, database_type="none",
            env_file_exists=True, detected_port=5000, static_output_dir=None,
            build_command=None, start_command="python app.py", test_command="pytest",
        )

    def test_ready_project_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            profile = self._make_ready_profile(tmp)
            checker = DeploymentReadinessChecker()
            report = checker.check(profile)
            self.assertTrue(report.is_deployment_ready)
            self.assertEqual(report.blocking_issues, 0)

    def test_missing_requirements_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            profile = self._make_ready_profile(tmp)
            profile.has_requirements = False
            profile.has_package_json = False
            checker = DeploymentReadinessChecker()
            report = checker.check(profile)
            self.assertFalse(report.is_deployment_ready)
            self.assertGreater(report.blocking_issues, 0)

    def test_all_checks_have_messages(self):
        with tempfile.TemporaryDirectory() as tmp:
            profile = self._make_ready_profile(tmp)
            checker = DeploymentReadinessChecker()
            report = checker.check(profile)
            for check in report.checks:
                self.assertIsNotNone(check.message)
                self.assertGreater(len(check.message), 0)


class TestDeploymentOrchestrator(unittest.TestCase):

    def test_generates_docker_package(self):
        with tempfile.TemporaryDirectory() as proj_dir:
            with tempfile.TemporaryDirectory() as out_dir:
                Path(os.path.join(proj_dir, "app.py")).write_text(
                    "from flask import Flask\napp = Flask(__name__)\napp.run(port=5000)\n"
                )
                Path(os.path.join(proj_dir, "requirements.txt")).write_text("flask>=3.0\n")
                Path(os.path.join(proj_dir, ".env.example")).write_text("PORT=5000\n")

                orch = DeploymentOrchestrator()
                package = orch.prepare(proj_dir, target="docker", output_dir=out_dir)

                self.assertIsNotNone(package)
                self.assertGreater(len(package.files_generated), 0)
                # At minimum, deployment guide should be generated
                guide_files = [f for f in package.files_generated if "DEPLOYMENT_GUIDE" in f]
                self.assertGreater(len(guide_files), 0)

    def test_generates_linux_nginx_config(self):
        with tempfile.TemporaryDirectory() as proj_dir:
            with tempfile.TemporaryDirectory() as out_dir:
                Path(os.path.join(proj_dir, "app.py")).write_text("app.run(port=8000)\n")
                Path(os.path.join(proj_dir, "requirements.txt")).write_text("flask\n")

                orch = DeploymentOrchestrator()
                package = orch.prepare(proj_dir, target="linux", output_dir=out_dir)

                nginx_files = [f for f in package.files_generated if "nginx" in f.lower()]
                self.assertGreater(len(nginx_files), 0)
                content = Path(nginx_files[0]).read_text()
                self.assertIn("proxy_pass", content)


class TestTargetSpecificGuide(unittest.TestCase):
    def _project(self, tmp):
        Path(tmp, "app.py").write_text("from flask import Flask\napp = Flask(__name__)\n")
        Path(tmp, "requirements.txt").write_text("flask>=3.0\n")

    def test_guide_matches_chosen_target_only(self):
        cases = {
            "docker": ("docker build", ["podman build", "wrangler pages", "certbot"]),
            "podman": ("podman build", ["docker build", "wrangler pages", "certbot"]),
            "cloudflare": ("wrangler pages deploy", ["docker build", "podman build", "certbot"]),
            "linux": ("certbot --nginx", ["docker build", "podman build", "wrangler pages"]),
        }
        for target, (want, unwanted) in cases.items():
            with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as out:
                self._project(tmp)
                pkg = DeploymentOrchestrator().prepare(tmp, target=target, output_dir=out)
                self.assertIn(want, pkg.guide, target)
                for bad in unwanted:
                    self.assertNotIn(bad, pkg.guide, (target, bad))
                guide_file = Path(out, "DEPLOYMENT_GUIDE.generated.md")
                self.assertEqual(guide_file.read_text(), pkg.guide)

    def test_unknown_target_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._project(tmp)
            with self.assertRaises(ValueError):
                DeploymentOrchestrator().prepare(tmp, target="kubernetes")


if __name__ == "__main__":
    unittest.main(verbosity=2)

# Copyright © 2026 Devin B. Royal. All Rights Reserved.
