"""Exercise failure cases without downloading HAProxy or opening a listener."""
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
RUNNER = runpy.run_path(str(ROOT / "scripts/reproduce.py"))


class RunnerTests(unittest.TestCase):
    def test_complete_config_set(self):
        recorded = ROOT / "reference/results/config"
        with tempfile.TemporaryDirectory() as tmp:
            generated = shutil.copytree(recorded, Path(tmp) / "config")
            check = RUNNER["check_configs"]
            check(recorded, generated)
            extra = generated / "extra.cfg"
            extra.write_bytes(b"")
            with self.assertRaises(ValueError):
                check(recorded, generated)
            extra.unlink()
            changed = generated / "3.4.6.cfg"
            changed.write_bytes(b"")
            with self.assertRaises(ValueError):
                check(recorded, generated)
            changed.unlink()
            with self.assertRaises(ValueError):
                check(recorded, generated)

    @unittest.skipUnless(sys.platform == "linux" and all(
        shutil.which(tool) for tool in ("bash", "gcc", "tar", "gzip", "make", "flock", "sha256sum")
    ), "Requires Linux build prerequisites")
    def test_bad_download_never_enters_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT / "scripts", root / "scripts")
            # Use a local stub instead of the network. Stop before extraction.
            curl = root / "curl"
            curl.write_text('#!/bin/sh\nwhile [ "$1" != "-o" ]; do shift; done\necho damaged > "$2"\n')
            curl.chmod(0o700)
            env = dict(os.environ, PATH=f"{root}:{os.environ['PATH']}", LC_ALL="C")
            result = subprocess.run(["bash", "scripts/build.sh"], cwd=root, env=env,
                                    text=True, capture_output=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("FAILED", result.stdout)
            self.assertEqual({p.name for p in (root / ".build").iterdir()}, {"lab.lock"})
