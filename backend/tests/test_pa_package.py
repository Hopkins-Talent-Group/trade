"""Regression checks for the checked-in PythonAnywhere release artifact."""

import hashlib
from pathlib import Path
import re
import unittest
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "build/pythonanywhere/trade-backend.zip"


class ReleasePackageTests(unittest.TestCase):
    def test_deployment_script_pins_this_archive(self):
        script = (ROOT / "docs/google/deploy_verified_zip.sh").read_text(encoding="utf-8")
        digest = hashlib.sha256(PACKAGE.read_bytes()).hexdigest()
        self.assertEqual(re.findall(r'^EXPECTED_SHA="([a-f0-9]{64})"$', script, re.M), [digest])

    def test_packaged_sign_in_and_launcher_match_source(self):
        # The same version string can hide different Google verification timeouts.
        with ZipFile(PACKAGE) as package:
            for name in ("backend/app/api/v1/endpoints/account.py", "backend/pa_site.py",
                         "backend/requirements-pythonanywhere.txt"):
                with self.subTest(path=name):
                    self.assertEqual(package.namelist().count(name), 1)
                    installed = package.read(name).decode("utf-8").splitlines()
                    source = (ROOT / name).read_text(encoding="utf-8").splitlines()
                    self.assertEqual(installed, source)
