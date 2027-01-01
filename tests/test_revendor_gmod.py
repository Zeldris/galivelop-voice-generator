"""scripts/revendor-gmod.sh on a minimal copy of the tree and a fake galivelop-models (P-x4ncn6)."""
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OLD_PIN = "sha256:" + "0" * 64
NEW_PIN = "sha256:" + "1" * 64

# Stands for gmod.export: `mode` (committed in the fake repo) says how the export goes.
EXPORT = '''import json, subprocess, sys
from pathlib import Path


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()


mode = Path("mode").read_text().strip()
out = Path(sys.argv[1])
(out / "catalog").mkdir(parents=True)
(out / "catalog" / "data.json").write_text(Path("payload").read_text())
if mode == "half":
    sys.exit("export.copy_failed: the disk is full")
if mode == "dirty":
    Path("stray").write_text("x")
commit = git("rev-parse", "--short", "HEAD") + ("-dirty" if git("status", "--porcelain") else "")
(out / "VENDOR.json").write_text(json.dumps({"source": {"commit": commit}, "version": "9.9.9", "digest": "%s"}))
''' % NEW_PIN

# An `mv` that, moving onto $FAIL_ONTO (except when putting the old copy back), fails or signals the script.
MV = '''#!/bin/sh
for last; do :; done
if [ "$last" = "$FAIL_ONTO" ]; then
  case "$1" in
    *.old) ;;
    *) if [ -n "$FAIL_SIGNAL" ]; then kill -s "$FAIL_SIGNAL" "$PPID"; exit 0; fi
       echo "fake mv: No space left on device" >&2; exit 1 ;;
  esac
fi
exec "$REAL_MV" "$@"
'''

ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


class RevendorGmodTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.tree = self.tmp / "voice tree"
        self.dest = self.tree / "gvoice" / "vendor" / "gmod"
        self.pin = self.tree / "tests" / "test_gmod_vendor.py"
        for part in ("scripts/revendor-gmod.sh", "tests/test_gmod_vendor.py"):
            (self.tree / part).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / part, self.tree / part)
        text = self.pin.read_text(encoding="utf-8")
        self.pin.write_text("".join('PINNED = "%s"\n' % OLD_PIN if line.startswith("PINNED = ") else line
                                    for line in text.splitlines(True)), encoding="utf-8")
        self.dest.mkdir(parents=True)
        (self.dest / "old.json").write_text("old")
        self.models = self.tmp / "fake models"
        (self.models / "gmod").mkdir(parents=True)
        (self.models / "gmod" / "__init__.py").write_text("")
        (self.models / "gmod" / "export.py").write_text(EXPORT)
        self.git("init", "-q")
        self.first = self.release("first", "ok")
        self.git("tag", "v0.7.2")

    def git(self, *args):
        config = ("user.name=t", "user.email=t@t", "commit.gpgsign=false", "core.hooksPath=/dev/null")
        return subprocess.run(["git", "-C", str(self.models), *(a for c in config for a in ("-c", c)), *args],
                              capture_output=True, text=True, check=True, env=ENV).stdout.strip()

    def release(self, payload, mode):
        (self.models / "payload").write_text(payload)
        (self.models / "mode").write_text(mode)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", payload)
        return self.git("rev-parse", "--short", "HEAD")

    def run_script(self, *args, **env):
        return subprocess.run(["bash", str(self.tree / "scripts" / "revendor-gmod.sh"), *args], capture_output=True,
                              text=True, timeout=60, env={**ENV, "GMOD_MODELS_REPO": str(self.models), **env})

    def snapshot(self):
        return {p.relative_to(self.tree).as_posix(): p.read_bytes() if p.is_file() else None
                for p in self.tree.rglob("*")}

    def assert_fails(self, reason, *args, code=1, **env):
        before = self.snapshot()
        done = self.run_script(*args, **env)
        self.assertEqual(done.returncode, code, done.stderr)
        self.assertIn(reason, done.stderr)
        self.assertEqual(self.snapshot(), before)  # copy and pin as they were, nothing left over

    def assert_vendored(self, ref, payload, commit):
        done = self.run_script(ref)
        self.assertEqual(done.returncode, 0, done.stderr)
        found = {p.relative_to(self.dest).as_posix() for p in self.dest.rglob("*") if p.is_file()}
        self.assertEqual(found, {"VENDOR.json", "catalog/data.json"})
        self.assertEqual((self.dest / "catalog" / "data.json").read_text(), payload)
        text = self.pin.read_text(encoding="utf-8")
        self.assertIn('\nPINNED = "%s"\n' % NEW_PIN, text)
        self.assertIn("(source galivelop-models@%s, gmod 9.9.9)." % commit, text)
        self.assertEqual([p.name for p in self.dest.parent.iterdir()], ["gmod"])
        self.assertEqual([p.name for p in self.pin.parent.iterdir()], [self.pin.name])

    def test_vendors_a_tag_replacing_the_copy_and_the_pin(self):
        self.release("second", "ok")
        mode = stat.S_IMODE(self.pin.stat().st_mode)
        self.assert_vendored("v0.7.2", "first", self.first)
        self.assertEqual(stat.S_IMODE(self.pin.stat().st_mode), mode)

    def test_vendors_a_commit(self):
        self.release("second", "ok")
        self.assert_vendored(self.first, "first", self.first)

    def test_vendors_a_branch_that_is_not_checked_out(self):
        self.git("checkout", "-q", "-b", "side")
        commit = self.release("side", "ok")
        self.git("checkout", "-q", "-")
        self.assert_vendored("side", "side", commit)

    def test_without_a_ref_prints_the_usage(self):
        self.assert_fails("usage: bash scripts/revendor-gmod.sh <ref>", code=2)
        self.assert_fails("usage: bash scripts/revendor-gmod.sh <ref>", "", code=2)

    def test_unknown_ref(self):
        self.assert_fails("revendor-gmod: unknown ref 'v0.0.0'", "v0.0.0")

    def test_dirty_export(self):
        commit = self.release("second", "dirty")
        self.assert_fails("does not know its commit (%s-dirty)" % commit, "HEAD")

    def test_export_that_fails_halfway(self):
        self.release("second", "half")
        self.assert_fails("export.copy_failed: the disk is full", "HEAD")

    def failing_mv(self):
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        (bin_dir / "mv").write_text(MV)
        (bin_dir / "mv").chmod(0o755)
        return {"PATH": "%s%s%s" % (bin_dir, os.pathsep, ENV["PATH"]), "REAL_MV": shutil.which("mv")}

    def test_failed_move_keeps_the_previous_copy_and_pin(self):
        env = self.failing_mv()
        # preparing the copy, putting it in place, writing the pin
        for onto in (Path("%s.new" % self.dest), self.dest, self.pin):
            with self.subTest(onto=onto.name):
                self.assert_fails("fake mv: No space left on device", "v0.7.2", FAIL_ONTO=str(onto), **env)

    def test_interruption_keeps_the_previous_copy_and_pin(self):
        env = self.failing_mv()
        for name, code in (("INT", 130), ("TERM", 143)):
            with self.subTest(signal=name):
                self.assert_fails("", "v0.7.2", code=code, FAIL_ONTO=str(self.dest), FAIL_SIGNAL=name, **env)

    def test_leftover_of_a_killed_run_is_not_overwritten(self):
        Path("%s.old" % self.dest).mkdir()
        self.assert_fails("is left from a run that was killed", "v0.7.2")


if __name__ == "__main__":
    unittest.main()
