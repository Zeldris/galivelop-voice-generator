"""gvoice/verifier.py (0.3.0, C5): the filter process, with `fake_verif.py`; no venv and no models."""
import ast
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from gvoice import i18n, verifier
from gvoice.engine import Cancelled, EngineError
from tests.test_orders import make_wav

ROOT = Path(__file__).resolve().parent.parent
FAKE = ROOT / "tests" / "fake_verif.py"

# `flatpak-spawn --host` as seen from outside: the host command runs in another session, only gets the signals the
# spawner forwards (to it, not to its group) and only the environment passed with --env.
FAKE_SPAWN = """#!%s
import json, os, signal, subprocess, sys
args, env = sys.argv[1:], dict(os.environ)
with open(env["FAKE_SPAWN_LOG"], "w") as fh:
    json.dump(args, fh)
while args and args[0].startswith("--"):
    if args[0].startswith("--env="):
        name, value = args[0][6:].split("=", 1)
        env[name] = value
    args = args[1:]
child = None
signal.signal(signal.SIGTERM, lambda *a: child and child.send_signal(signal.SIGTERM))
child = subprocess.Popen(args, env=env, start_new_session=True)
code = child.wait()
sys.exit(code if code >= 0 else 128 - code)
""" % sys.executable

# A `timeout` that, unlike GNU's, signals only its child and not the group (what CI's Ubuntu 26.04 appears to do).
NARROW_TIMEOUT = """#!%s
import signal, subprocess, sys
child = subprocess.Popen(sys.argv[4:])
def stop(*a):
    child.send_signal(signal.SIGTERM)
    signal.signal(signal.SIGALRM, lambda *a: child.kill())
    signal.alarm(int(sys.argv[2]))
signal.signal(signal.SIGTERM, stop)
sys.exit(child.wait() & 255)
""" % sys.executable


def gone(pid, wait_s=5.0):
    """True once `pid` no longer runs (a zombie counts as gone)."""
    limit = time.monotonic() + wait_s
    while time.monotonic() < limit:
        try:
            if Path("/proc/%d/stat" % pid).read_text().rsplit(")", 1)[1].split()[0] == "Z":
                return True
        except (FileNotFoundError, ProcessLookupError):
            return True
        time.sleep(0.05)
    return False


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.pidfile = self.dir / "pids"
        env = mock.patch.dict(os.environ, {verifier.SCRIPT_ENV: str(FAKE), "FAKE_VERIF_PIDFILE": str(self.pidfile)})
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(self.kill_leftovers)

    def kill_leftovers(self):
        if self.pidfile.exists():
            for pid in self.pidfile.read_text().split():
                try:
                    os.kill(int(pid), 9)
                except ProcessLookupError:
                    pass

    def items(self, *ids):
        return [{"id": i, "audio": str(self.dir / ("toma ñ %s.wav" % i)), "text": "Ola, ñandú", "locale": "es-ES"}
                for i in ids or ("a", "b")]

    def error(self, code, items=None, **kw):
        with self.assertRaises(verifier.VerifierError) as caught:
            verifier.check(items or self.items(), **kw)
        self.assertEqual(caught.exception.code, code, caught.exception.params)
        for lang in ("es", "en"):
            self.assertNotIn("error.verifier", caught.exception.message(lang))
        return caught.exception

    def pids(self):
        return [int(p) for p in self.pidfile.read_text().split()]

    def expire_once_started(self):
        """A clock for `verifier` that stands still until the pidfile has its two pids and then jumps past any limit,
        so a time limit cannot expire before the processes it has to kill exist (60 real seconds at most)."""
        cap = time.monotonic() + 60

        def monotonic():
            started = self.pidfile.exists() and len(self.pidfile.read_text().split()) == 2
            return 1000.0 if started or time.monotonic() > cap else 0.0

        return mock.patch.object(verifier, "time", mock.Mock(monotonic=monotonic, sleep=time.sleep))


class Answers(Base):
    def test_one_verdict_per_id_and_the_whole_batch_on_stdin(self):
        log = self.dir / "log"
        os.environ.update(FAKE_VERIF_LOG=str(log), FAKE_VERIF_VERDICTS=json.dumps({"b": "fail", "c": "error"}))
        found = verifier.check(self.items("a", "b", "c"))
        self.assertEqual({k: v["verdict"] for k, v in found.items()}, {"a": "pass", "b": "fail", "c": "error"})
        runs = log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(runs), 1)
        self.assertEqual(json.loads(runs[0])["request"], {"version": 1, "items": self.items("a", "b", "c")})

    def test_relative_audio_and_paths_are_sent_absolute(self):
        log = self.dir / "log"
        os.environ["FAKE_VERIF_LOG"] = str(log)
        verifier.check([{"id": "a", "audio": Path("x.wav"), "text": "t", "locale": "gl"}])
        sent = json.loads(log.read_text(encoding="utf-8"))["request"]["items"][0]["audio"]
        self.assertEqual(sent, os.path.abspath("x.wav"))

    def test_the_global_verdict(self):
        for verdict in ("fail", "error"):
            os.environ["FAKE_VERIF_VERDICT"] = verdict
            self.assertEqual({v["verdict"] for v in verifier.check(self.items()).values()}, {verdict})

    def test_empty_batch_starts_nothing(self):
        os.environ[verifier.SCRIPT_ENV] = str(self.dir / "nothing")
        self.assertEqual(verifier.check([]), {})

    def test_repeated_ids_in_the_request_are_a_bug(self):
        with self.assertRaisesRegex(ValueError, "repeated id"):
            verifier.check(self.items("a", "a"))

    def test_bad_output_is_never_a_verdict(self):
        reasons = {"empty": "Expecting value", "garbage": "Expecting value", "noise": "Expecting value",
                   "trailing": "Extra data", "binary": "utf-8", "schema": "check-result.schema.json",
                   "pass-with-reasons": "check-result.schema.json", "missing": "missing ids: b",
                   "extra": "unknown ids: nobody", "repeated": "repeated ids: a", "duplicate-key": "repeated key"}
        for mode, reason in reasons.items():
            with self.subTest(mode):
                os.environ["FAKE_VERIF_OUTPUT"] = mode
                self.assertIn(reason, self.error("verifier.bad_output").params["reason"])

    def test_non_zero_exit_beats_a_good_answer(self):
        os.environ["FAKE_VERIF_CRASH"] = "1"
        message = self.error("verifier.failed").params["message"]
        self.assertIn("exit code 1", message)
        self.assertIn("it broke", message)

    def test_killed_by_a_signal(self):
        os.environ["FAKE_VERIF_KILL_SELF"] = "1"
        self.assertIn("exit code -9", self.error("verifier.failed").params["message"])


class Processes(Base):
    def test_timeout_kills_the_group(self):
        os.environ["FAKE_VERIF_HANG"] = "1"
        started = time.monotonic()
        with self.expire_once_started():
            self.error("verifier.timeout", timeout_s=1)
        self.assertLess(time.monotonic() - started, 10)
        for pid in self.pids():
            self.assertTrue(gone(pid), pid)

    def test_timeout_kills_what_ignores_sigterm(self):
        os.environ["FAKE_VERIF_HANG"] = "ignore-term"
        with mock.patch.object(verifier, "KILL_GRACE_S", 0.2), self.expire_once_started():
            self.error("verifier.timeout", timeout_s=1)
        for pid in self.pids():
            self.assertTrue(gone(pid), pid)

    def test_cancel_kills_the_group(self):
        os.environ["FAKE_VERIF_HANG"] = "1"
        with self.assertRaises(Cancelled):
            verifier.check(self.items(), should_cancel=self.pidfile.exists)
        for pid in self.pids():
            self.assertTrue(gone(pid), pid)

    def test_an_error_of_on_tick_kills_the_group(self):
        os.environ["FAKE_VERIF_HANG"] = "1"

        def watch(proc):
            if self.pidfile.exists() and len(self.pidfile.read_text().split()) == 2:
                raise EngineError("low", "engine.low_memory", free=1, min=2)

        with self.assertRaisesRegex(EngineError, "low"):
            verifier.check(self.items(), timeout_s=20, on_tick=watch)
        for pid in self.pids():
            self.assertTrue(gone(pid), pid)

    def test_a_child_left_behind_dies_with_the_run(self):
        os.environ["FAKE_VERIF_ORPHAN"] = "1"
        self.assertEqual(len(verifier.check(self.items())), 2)
        self.assertTrue(gone(self.pids()[1]))


class TimeLimit(Base):
    def test_it_grows_with_the_takes_and_their_audio(self):
        short, long = self.dir / "short.wav", self.dir / "long.wav"
        make_wav(short, ms=2000)
        make_wav(long, ms=60000)
        one = verifier.batch_timeout_s([{"audio": str(short)}])
        two = verifier.batch_timeout_s([{"audio": str(short)}] * 2)
        self.assertGreater(two, one)
        self.assertEqual(verifier.batch_timeout_s([{"audio": str(long)}]) - one, 58 * verifier.TIMEOUT_PER_AUDIO_S)
        self.assertEqual(verifier.batch_timeout_s([{"audio": str(self.dir / "none.wav")}]),
                         verifier.TIMEOUT_BASE_S + verifier.TIMEOUT_TAKE_S)

    def test_a_limit_that_is_not_finite_takes_the_limit_of_its_batch(self):
        for bad in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(timeout_s=bad), mock.patch.object(verifier, "batch_timeout_s", return_value=30.0) as limit:
                self.assertEqual(len(verifier.check(self.items(), timeout_s=bad)), 2)
                self.assertEqual(len(limit.call_args[0][0]), 2)

    def test_a_run_without_one_takes_the_limit_of_its_batch(self):
        with mock.patch.object(verifier, "batch_timeout_s", return_value=1.0) as limit:
            os.environ["FAKE_VERIF_HANG"] = "1"
            self.error("verifier.timeout")
        self.assertEqual(len(limit.call_args[0][0]), 2)


class Command(Base):
    def setUp(self):
        super().setUp()
        del os.environ[verifier.SCRIPT_ENV]
        os.environ[verifier.HOME_ENV] = str(self.dir / "verif")
        self.python = self.dir / "verif" / "venv" / "bin" / "python"
        patch = mock.patch.object(verifier, "in_flatpak", return_value=False)
        self.flatpak = patch.start()
        self.addCleanup(patch.stop)

    def link(self, target):
        self.python.parent.mkdir(parents=True)
        self.python.symlink_to(target)

    def test_default_folder_is_under_the_engine_folder(self):
        del os.environ[verifier.HOME_ENV]
        os.environ["GVOICE_DATA_HOME"] = str(self.dir / "data")
        self.assertEqual(self.error("verifier.missing").params["path"],
                         str(self.dir / "data" / "engine" / "verif" / "venv" / "bin" / "python"))

    def test_venv_python_and_repo_script(self):
        self.link(sys.executable)
        self.assertEqual(verifier.command(60), [str(self.python), str(ROOT / "verif" / "gvoice_check.py")])

    def test_missing_venv(self):
        self.assertEqual(self.error("verifier.missing").params["path"], str(self.python))

    def test_dangling_venv_python_is_missing_outside_a_flatpak_only(self):
        self.link(self.dir / "only-on-the-host")
        self.error("verifier.missing")
        self.flatpak.return_value = True
        self.assertEqual(verifier.command(60)[:2], ["flatpak-spawn", "--host"])

    def test_missing_override_script(self):
        os.environ[verifier.SCRIPT_ENV] = str(self.dir / "no.py")
        self.assertEqual(self.error("verifier.missing").params["path"], str(self.dir / "no.py"))

    def test_the_real_script_end_to_end(self):
        """Smoke test of the contract: a locale without filter loads no library and no model."""
        self.link(sys.executable)
        found = verifier.check([{"id": "a", "audio": "x.wav", "text": "t", "locale": "xx-XX"}], timeout_s=60)
        self.assertEqual(found["a"]["verdict"], "error")

    def test_flatpak_detection(self):
        mock.patch.stopall()
        with mock.patch.dict(os.environ, {"FLATPAK_ID": "com.visualstudio.code"}):
            self.assertTrue(verifier.in_flatpak())
        with mock.patch.dict(os.environ, {"FLATPAK_ID": ""}), mock.patch("os.path.exists", return_value=False):
            self.assertFalse(verifier.in_flatpak())


@unittest.skipUnless(shutil.which("timeout"), "needs coreutils timeout")
class Flatpak(Base):
    def setUp(self):
        super().setUp()
        del os.environ[verifier.SCRIPT_ENV]
        bin_dir = self.dir / "bin"
        bin_dir.mkdir()
        (bin_dir / "flatpak-spawn").write_text(FAKE_SPAWN)
        (bin_dir / "flatpak-spawn").chmod(0o755)
        (bin_dir / "timeout").write_text(NARROW_TIMEOUT)
        (bin_dir / "timeout").chmod(0o755)
        venv = self.dir / "verif" / "venv" / "bin"
        venv.mkdir(parents=True)
        (venv / "python").symlink_to(sys.executable)
        self.log = self.dir / "spawn.json"
        os.environ.update({verifier.HOME_ENV: str(self.dir / "verif"), "GVOICE_DATA_HOME": str(self.dir / "data"),
                           "GVOICE_WHISPER_CLI": "/opt/w", "FAKE_SPAWN_LOG": str(self.log),
                           "PATH": "%s%s%s" % (bin_dir, os.pathsep, os.environ["PATH"])})
        os.environ.pop("GVOICE_MODELS_HOME", None)
        for name, value in (("in_flatpak", mock.Mock(return_value=True)), ("SCRIPT", FAKE)):
            patch = mock.patch.object(verifier, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_runs_on_the_host_with_its_folders_and_a_limit(self):
        self.assertEqual(len(verifier.check(self.items(), timeout_s=30.5)), 2)
        argv = json.loads(self.log.read_text())
        self.assertEqual(argv[:2], ["--host", "--watch-bus"])
        for pair in ("GVOICE_DATA_HOME=%s" % (self.dir / "data"), "GVOICE_VERIF_HOME=%s" % (self.dir / "verif"),
                     "GVOICE_MODELS_HOME=%s" % (self.dir / "data" / "models"), "GVOICE_WHISPER_CLI=/opt/w"):
            self.assertIn("--env=" + pair, argv)
        start = argv.index("-c")
        self.assertEqual(argv[start + 1:start + 4], [verifier.HOST_SUPERVISOR, "41", "1"])

    def test_a_normal_end_leaves_nothing_on_the_host(self):
        os.environ["FAKE_VERIF_ORPHAN"] = "1"
        self.assertEqual(len(verifier.check(self.items())), 2)
        for pid in self.pids():
            self.assertTrue(gone(pid), pid)

    def test_timeout_also_kills_the_host_processes(self):
        for mode in ("1", "ignore-term"):
            with self.subTest(mode):
                os.environ["FAKE_VERIF_HANG"] = mode
                self.pidfile.unlink(missing_ok=True)
                with self.expire_once_started():
                    self.error("verifier.timeout", timeout_s=1)
                for pid in self.pids():
                    self.assertTrue(gone(pid), pid)
                self.kill_leftovers()

    def test_no_flatpak_spawn(self):
        os.environ["PATH"] = str(self.dir / "empty")
        self.assertEqual(self.error("verifier.missing").params["path"], "flatpak-spawn")


class Package(unittest.TestCase):
    def test_gvoice_imports_nothing_from_verif(self):
        theirs = {p.stem for p in (ROOT / "verif").glob("*.py")}
        for path in (ROOT / "gvoice").rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    names = [node.module]
                else:
                    continue
                self.assertFalse({n.split(".")[0] for n in names} & (theirs | {"verif"}), path)

    def test_texts_in_both_languages(self):
        for code in ("missing", "failed", "timeout", "bad_output"):
            for lang in ("es", "en"):
                self.assertNotEqual(i18n.t("error.verifier." + code, lang, path="p", message="m", seconds="1",
                                           reason="r"), "error.verifier." + code)


if __name__ == "__main__":
    unittest.main()
