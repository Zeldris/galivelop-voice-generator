"""The ``check`` job (0.3.0, C6a): the take filter after each take the queue generates, against `tests.fake_verif`."""
import contextlib
import io
import json
import os
import shutil
import threading
import unittest
from pathlib import Path
from unittest import mock

from gvoice import cli, engine, limits, machine_lock, orders, queue, verifier
from tests.test_orders import make_wav
from tests.test_verifier import gone
from tests.test_worker import WorkerBase

FAKE = Path(__file__).resolve().parent / "fake_verif.py"


class CheckBase(WorkerBase):
    def setUp(self):
        super().setUp()
        self.log = self.tmp / "verif.jsonl"
        self.pidfile = self.tmp / "verif.pids"
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for name in [n for n in os.environ if n.startswith("FAKE_VERIF_")]:
            del os.environ[name]
        os.environ.update({verifier.SCRIPT_ENV: str(FAKE), "FAKE_VERIF_LOG": str(self.log),
                           "FAKE_VERIF_PIDFILE": str(self.pidfile)})
        self.profile(check="required")

    def profile(self, **changes):
        """Rewrite the machine profile of the test; ``check=None`` leaves the key out."""
        path = self.tmp / "cfg" / "machine.json"
        data = json.loads(path.read_text())
        data.update(changes)
        path.write_text(json.dumps({k: v for k, v in data.items() if v is not None}))

    def requests(self):
        if not self.log.exists():
            return []
        return [json.loads(line)["request"]["items"] for line in self.log.read_text().splitlines()]

    def entries(self):
        return [(e["kind"], e["state"]) for e in queue.list_entries()]

    def narrator(self, take=1):
        return self.attempt("narrator", take)

    def one_take(self, **order):
        """A voice take made, its ``check`` still queued."""
        self.push(**order)
        self.assertEqual(self.run_worker(once=True), 1)
        self.assertEqual(self.entries(), [("voice", "done"), ("check", "queued")])

    def error_of(self, entry=-1):
        return queue.list_entries()[entry]["error"]["code"]

    def assert_error_verdict(self, code, take=1):
        check = self.narrator(take)["check"]
        self.assertEqual((check["verdict"], [r["code"] for r in check["reasons"]]), ("error", [code]))
        self.assertTrue(check["reasons"][0]["detail"])


class VerdictTests(CheckBase):
    def test_a_voice_take_is_checked_after_it_is_made(self):
        self.push(seed=3)
        self.assertEqual(self.run_worker(), 2)
        self.assertEqual(self.entries(), [("voice", "done"), ("check", "done")])
        self.assertEqual((queue.list_entries()[1]["take"], queue.list_entries()[1]["attemptId"]), (1, 1))
        check = self.narrator()["check"]
        self.assertEqual((check["verdict"], check["reasons"], check["verifier"]), ("pass", [], "fake_verif/1"))
        self.assertEqual(sorted(check), ["at", "enqueuedAt", "metrics", "queueEntry", "reasons", "verdict",
                                         "verifier", "warnings"])
        (item,), = self.requests()
        self.assertTrue(os.path.isabs(item["audio"]))
        self.assertEqual(Path(item["audio"]), orders.attempt_audio(self.p, "narrator", self.narrator()))
        self.assertEqual(item["text"], self.narrator()["text"])

    def test_a_line_take_is_checked_with_its_text_not_what_the_engine_was_given(self):
        self.voice_done()
        orders.submit(self.p, self.line(say="Lohng agoh."))
        queue.new_takes(self.p, "narrator/intro-01")
        self.run_worker()
        take, = orders.get(self.p, "narrator/intro-01")["attempts"]
        self.assertEqual(take["check"]["verdict"], "pass")
        item, = self.requests()[-1]
        self.assertEqual((item["text"], take["said"]), (take["text"], "Lohng agoh."))

    def test_a_take_that_does_not_pass(self):
        os.environ["FAKE_VERIF_VERDICT"] = "fail"
        self.push()
        self.run_worker()
        self.assertEqual(self.entries(), [("voice", "done"), ("check", "done")])
        self.assertEqual(self.narrator()["check"]["verdict"], "fail")
        self.assertEqual([r["code"] for r in self.narrator()["check"]["reasons"]], ["wer"])

    def test_a_clip_take_is_not_checked(self):
        (self.root / "clips").mkdir()
        make_wav(self.root / "clips" / "a.wav", ms=4000)
        order = {"key": "human", "type": "voice", "locale": "es-ES", "clip": {"audio": "clips/a.wav", "text": "Hola."}}
        queue.submit_order(self.p, order)
        queue.choose(self.p, "human", 1)
        self.run_worker()
        self.assertEqual(self.entries(), [("prints", "done")])
        self.assertNotIn("check", self.attempt("human", 1))
        self.assertEqual(self.requests(), [])

    def test_the_check_holds_the_machine_lock(self):
        held, real = [], verifier.check

        def spy(*args, **kwargs):
            held.append(machine_lock.held_fds())
            return real(*args, **kwargs)

        self.one_take()
        with mock.patch.object(verifier, "check", spy):
            self.run_worker()
        self.assertTrue(held[0])


class ListTests(CheckBase):
    def test_queue_list_shows_the_take_of_a_check(self):
        self.one_take()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["queue", "list", "--lang", "en"]), 0)
        line, = [row for row in out.getvalue().splitlines() if " check " in row]
        self.assertTrue(line.endswith("take 1"), line)


class OffTests(CheckBase):
    def test_check_off_stores_the_verdict_with_the_take_and_queues_nothing(self):
        self.profile(check="off")
        self.push()
        self.assertEqual(self.run_worker(), 1)
        self.assertEqual(self.entries(), [("voice", "done")])
        self.assertEqual((self.narrator()["check"]["verdict"], self.narrator()["check"]["reasons"]), ("off", []))
        self.assertEqual(self.requests(), [])

    def test_turned_off_while_the_check_was_queued(self):
        self.one_take()
        self.profile(check="off")
        self.run_worker()
        self.assertEqual(self.entries(), [("voice", "done"), ("check", "done")])
        self.assertEqual(self.narrator()["check"]["verdict"], "off")
        self.assertEqual(self.requests(), [])

    def test_a_profile_that_does_not_say_requires_the_check(self):
        self.profile(check=None)
        self.assertNotIn("check", limits.load_machine())
        self.push()
        self.run_worker()
        self.assertEqual(self.narrator()["check"]["verdict"], "pass")

    def test_the_steam_deck_requires_it(self):
        self.assertEqual(limits.load_machine("steam-deck")["check"], "required")


class FailureTests(CheckBase):
    def test_a_filter_that_is_not_installed_leaves_error_and_the_worker_goes_on(self):
        os.environ[verifier.SCRIPT_ENV] = str(self.tmp / "no-such-filter.py")
        self.push(count=2)
        self.assertEqual(self.run_worker(), 4)
        self.assertEqual(self.entries(), [("voice", "done"), ("voice", "done"), ("check", "failed"),
                                          ("check", "failed")])
        self.assertEqual(self.error_of(), "verifier.missing")
        self.assert_error_verdict("verifier.missing", take=1)
        self.assert_error_verdict("verifier.missing", take=2)

    def test_a_filter_that_crashes(self):
        os.environ["FAKE_VERIF_CRASH"] = "1"
        self.push()
        self.run_worker()
        self.assertEqual(self.error_of(), "verifier.failed")
        self.assert_error_verdict("verifier.failed")
        self.assertIn("it broke", self.narrator()["check"]["reasons"][0]["detail"])

    def test_an_answer_out_of_schema(self):
        os.environ["FAKE_VERIF_OUTPUT"] = "schema"
        self.push()
        self.run_worker()
        self.assertEqual(self.error_of(), "verifier.bad_output")
        self.assert_error_verdict("verifier.bad_output")

    def test_low_memory_while_the_filter_runs(self):
        os.environ["FAKE_VERIF_HANG"] = "1"
        meminfo = self.tmp / "meminfo"
        meminfo.write_text("MemAvailable: %d kB\n" % (9000 * 1024))
        eng = engine.FakeEngine()
        self.one_take()
        eng.watches_memory = True

        def starve():
            while not self.pidfile.exists() or len(self.pidfile.read_text().split()) != 2:
                threading.Event().wait(0.05)
            meminfo.write_text("MemAvailable: %d kB\n" % (100 * 1024))

        thread = threading.Thread(target=starve, daemon=True)
        thread.start()
        with mock.patch.dict(os.environ, {"GRUN_MEMINFO": str(meminfo)}):
            self.run_worker(engine=eng)
        thread.join(10)
        self.assertEqual(self.error_of(), "engine.low_memory")
        self.assert_error_verdict("engine.low_memory")
        for pid in map(int, self.pidfile.read_text().split()):
            self.assertTrue(gone(pid), pid)

    def test_a_take_whose_audio_is_gone(self):
        self.one_take()
        orders.attempt_audio(self.p, "narrator", self.narrator()).unlink()
        self.run_worker()
        self.assert_error_verdict("worker.take_without_audio")
        self.assertEqual(self.requests(), [])

    def test_a_check_that_cannot_be_queued_says_so_and_keeps_the_take(self):
        self.push()
        err = io.StringIO()
        with mock.patch.object(queue, "enqueue_check", side_effect=OSError("disk full")), mock.patch("sys.stderr", err):
            self.run_worker()
        self.assertEqual(self.entries(), [("voice", "done")])
        self.assertIn("disk full", err.getvalue())
        self.assertNotIn("check", self.narrator())


class BeforeTheCheckTests(CheckBase):
    def test_a_discarded_take_is_not_checked(self):
        self.one_take()
        orders.mark(self.p, "narrator", 1, "discarded")
        self.run_worker()
        self.assertEqual(self.entries(), [("voice", "done"), ("check", "done")])
        self.assertNotIn("check", self.narrator())
        self.assertEqual(self.requests(), [])

    def test_the_order_deleted(self):
        self.one_take()
        shutil.rmtree(orders._order_dir(self.p, "narrator"))
        self.assertEqual(self.run_worker(), 1)
        self.assertEqual((self.entries()[-1], self.error_of()), (("check", "failed"), "order.unknown"))
        self.assertEqual(self.requests(), [])

    def test_a_take_that_is_not_in_the_order(self):
        self.one_take()
        path = orders._order_file(self.p, "narrator")
        record = json.loads(path.read_text())
        record["attempts"] = []
        path.write_text(json.dumps(record))
        self.run_worker()
        self.assertEqual(self.error_of(), "order.attempt_unknown")

    def test_a_queued_check_cancelled(self):
        self.one_take()
        queue.cancel(2)
        self.assertEqual(self.run_worker(), 0)
        self.assertNotIn("check", self.narrator())

    def test_cancelling_a_running_check_kills_the_filter(self):
        os.environ["FAKE_VERIF_HANG"] = "1"
        self.one_take()

        def cancel():
            while not self.pidfile.exists() or len(self.pidfile.read_text().split()) != 2:
                threading.Event().wait(0.05)
            queue.cancel(2)

        thread = threading.Thread(target=cancel, daemon=True)
        thread.start()
        self.run_worker()
        thread.join(10)
        self.assertEqual(self.entries(), [("voice", "done"), ("check", "cancelled")])
        self.assertNotIn("check", self.narrator())
        for pid in map(int, self.pidfile.read_text().split()):
            self.assertTrue(gone(pid), pid)


class RestartTests(CheckBase):
    def test_a_worker_that_died_with_the_check_running(self):
        self.one_take()
        entry = queue.claim()  # running, and its worker is not there any more
        self.assertEqual(entry["kind"], "check")
        self.assertIsNone(queue.clean_pending(entry))
        self.assertEqual(self.run_worker(), 1)
        self.assertEqual(self.entries(), [("voice", "done"), ("check", "done")])
        self.assertEqual(self.narrator()["check"]["verdict"], "pass")

    def test_a_worker_that_died_after_storing_the_take_queues_its_check_once(self):
        self.push()
        entry = queue.claim()
        spec = dict(seed=entry["seed"], text=entry["text"], instruction=entry["instruction"])
        take = orders.add_attempt(self.p, "narrator", spec, entry_id=entry["id"])
        audio = orders.attempt_audio(self.p, "narrator", self.narrator(take))
        audio.parent.mkdir(parents=True, exist_ok=True)
        make_wav(audio)
        self.assertEqual(self.run_worker(), 2)
        self.assertEqual(self.entries(), [("voice", "done"), ("check", "done")])

    def test_one_check_per_take(self):
        self.one_take()
        self.assertIsNone(queue.enqueue_check(self.p, "narrator", 1))  # one is queued
        self.run_worker()
        self.assertIsNone(queue.enqueue_check(self.p, "narrator", 1))  # it has its verdict
        self.assertEqual(len(queue.list_entries()), 2)

    def test_an_old_queue_entry_and_a_voice_without_locale(self):
        self.push()
        path = queue.queue_path()
        data = json.loads(path.read_text())
        for name in ("sampling", "locale"):
            data["entries"][0].pop(name, None)
        path.write_text(json.dumps(data))
        self.run_worker()
        self.assertEqual(self.entries(), [("voice", "done"), ("check", "done")])
        item, = self.requests()[0]
        self.assertEqual(item["locale"], self.narrator().get("locale") or "und")


if __name__ == "__main__":
    unittest.main()
