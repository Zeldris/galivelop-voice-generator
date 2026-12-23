import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path
from unittest import mock

from grun import queue as grun_queue
from gvoice import engine, errors, limits, log, machine_lock, orders, paths, queue, replay, wavjoin, worker
from gvoice.errors import GvoiceError
from tests.test_machine_lock import HOLDER, ROOT
from tests.test_orders import make_wav
from tests.test_queue import QueueBase


def log_lines(project="world"):
    return list(log._lines(log.log_path(project)))


class WorkerBase(QueueBase):
    def run_worker(self, **kw):
        return worker.run(engine=kw.pop("engine", engine.FakeEngine()), lang="en", **kw)

    def attempt(self, key, take):
        return next(a for a in orders.get(self.p, key)["attempts"] if a["id"] == take)

    def voice_done(self):
        """A voice take made by the worker and chosen, its prints made too; returns the take id."""
        orders.submit(self.p, self.voice())
        queue.enqueue(self.p, "narrator", orders.attempt_specs(self.p, "narrator", seed=7))
        self.run_worker()
        take = orders.get(self.p, "narrator")["attempts"][0]["id"]
        queue.choose(self.p, "narrator", take)
        self.run_worker()
        return take

    def foreign_holder(self):
        path = paths.machine_lock_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.Popen([sys.executable, "-c", HOLDER, str(path)], stdout=subprocess.PIPE, text=True)
        self.addCleanup(proc.stdout.close)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        self.assertEqual(proc.stdout.readline().strip(), "held")
        return proc


class VoiceTakeTests(WorkerBase):
    def test_voice_take_in_arrival_order(self):
        self.push("narrator", count=2, seed=5)
        self.assertEqual(self.run_worker(), 2)
        entries = queue.list_entries()
        self.assertEqual([(e["id"], e["state"], e["attemptId"]) for e in entries], [(1, "done", 1), (2, "done", 2)])
        attempts = orders.get(self.p, "narrator")["attempts"]
        self.assertEqual([a["seed"] for a in attempts], [5, 6])
        for a in attempts:
            self.assertTrue(orders.attempt_audio(self.p, "narrator", a).is_file())
        self.assertLessEqual(entries[0]["finishedAt"], entries[1]["finishedAt"])
        self.assertLessEqual(entries[0]["startedAt"], entries[1]["startedAt"])

    def test_no_pending_leftovers(self):
        self.push()
        self.run_worker()
        self.assertFalse(orders.pending_audio_path(self.p, "narrator", 1).exists())
        self.assertTrue(orders.attempt_audio(self.p, "narrator", orders.get(self.p, "narrator")["attempts"][0]).is_file())

    def test_once_handles_one(self):
        self.push(count=2)
        self.assertEqual(self.run_worker(once=True), 1)
        self.assertEqual([e["state"] for e in queue.list_entries()], ["done", "queued"])

    def test_empty_queue(self):
        self.assertEqual(self.run_worker(), 0)

    def test_d16_log_line(self):
        self.push(seed=42)
        self.run_worker()
        line, = log_lines()
        self.assertEqual(line["gen_ai.operation.name"], log.OP_DESIGN)
        self.assertEqual(line["gen_ai.provider.name"], "fake")
        self.assertEqual(line["gen_ai.request.model"], "1.7b-voicedesign")
        self.assertEqual((line["app.task"], line["app.voice.key"], line["app.voice.seed"]), ("voice", "narrator", 42))
        self.assertEqual(line["app.machine_profile"], "steam-deck")
        self.assertEqual(line["app.voice.device"], "Vulkan0")
        self.assertEqual(line["app.voice.engine_commit"], engine.FAKE_COMMIT)
        self.assertNotIn("app.error", line)

    def test_engine_failure_is_recorded_with_its_reason(self):
        self.push()
        self.run_worker(engine=engine.FakeEngine(fail_with="boom"))
        entry = queue.get(1)
        self.assertEqual(entry["state"], "failed")
        self.assertIn("boom", queue.error_text(entry["error"], "en"))
        self.assertEqual(orders.get(self.p, "narrator")["attempts"], [])
        line, = log_lines()
        self.assertIn("boom", line["app.error"])
        self.assertFalse(orders.pending_audio_path(self.p, "narrator", 1).exists())

    def test_one_failure_does_not_stop_the_next(self):
        self.push(count=2)
        real = engine.FakeEngine.design
        calls = []

        def flaky(self_, job, should_cancel):
            calls.append(1)
            if len(calls) == 1:
                raise engine.EngineError("first")
            return real(self_, job, should_cancel)

        with mock.patch.object(engine.FakeEngine, "design", flaky):
            self.assertEqual(self.run_worker(), 2)
        self.assertEqual([e["state"] for e in queue.list_entries()], ["failed", "done"])

    def test_timeout(self):
        self.push()
        machine = dict(limits.load_machine(), timeoutS=1)
        with mock.patch("gvoice.limits.load_machine", return_value=machine):
            self.run_worker(engine=engine.FakeEngine(delay_s=5))
        entry = queue.get(1)
        self.assertEqual((entry["state"], entry["error"]["code"]), ("failed", "engine.timeout"))

    def test_unexpected_exception_fails_the_entry_not_the_loop(self):
        self.push(count=2)
        real = engine.FakeEngine.design
        calls = []

        def bad(self_, job, should_cancel):
            calls.append(1)
            if len(calls) == 1:
                raise ZeroDivisionError("bug")
            return real(self_, job, should_cancel)

        with mock.patch.object(engine.FakeEngine, "design", bad):
            self.assertEqual(self.run_worker(), 2)
        first = queue.get(1)
        self.assertEqual((first["state"], first["error"]["code"]), ("failed", "worker.unexpected"))
        self.assertEqual(queue.get(2)["state"], "done")

    def test_unknown_kind_fails_the_entry_as_a_corrupt_queue(self):
        self.push()
        path = paths.data_dir() / "queue.json"
        data = json.loads(path.read_text())
        data["entries"][0]["kind"] = "bogus"
        path.write_text(json.dumps(data))
        self.run_worker()
        error = queue.get(1)["error"]
        self.assertEqual((queue.get(1)["state"], error["code"], error["params"]["path"]), ("failed", "queue.corrupt", str(path)))

    def test_order_removed_fails_the_entry(self):
        self.push()
        with mock.patch.object(orders, "get", side_effect=GvoiceError("order.unknown", key="narrator")):
            self.run_worker()
        self.assertEqual(queue.get(1)["error"]["code"], "order.unknown")

    def test_a_take_already_stored_is_not_made_twice(self):
        # a worker that died between add_attempt and finish: recovery requeues, the retry adds nothing
        self.push()
        with mock.patch.object(grun_queue.Queue, "finish", side_effect=GvoiceError("queue.unknown", id=1)):
            self.run_worker()
        self.assertEqual(len(orders.get(self.p, "narrator")["attempts"]), 1)
        self.run_worker()  # entry 1 is running without a live worker: recovered and redone
        self.assertEqual(len(orders.get(self.p, "narrator")["attempts"]), 1)
        self.assertEqual(queue.get(1)["state"], "done")


class CancelTests(WorkerBase):
    def test_cancel_while_the_engine_runs(self):
        self.push()
        thread = threading.Thread(target=self.run_worker, kwargs={"engine": engine.FakeEngine(delay_s=10)})
        thread.start()
        for _ in range(100):
            if queue.get(1)["state"] == "running":
                break
            time.sleep(0.02)
        time.sleep(0.2)
        queue.cancel(1)
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(queue.get(1)["state"], "cancelled")
        self.assertEqual(orders.get(self.p, "narrator")["attempts"], [])
        self.assertEqual(log_lines(), [])

    def test_cancel_while_waiting_for_the_machine(self):
        self.foreign_holder()
        self.push()
        thread = threading.Thread(target=self.run_worker)
        thread.start()
        for _ in range(100):
            if queue.get(1)["state"] == "running":
                break
            time.sleep(0.02)
        time.sleep(0.2)
        self.assertEqual(queue.get(1)["state"], "running")
        queue.cancel(1)
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(queue.get(1)["state"], "cancelled")

    def test_cancelled_queued_entry_is_skipped(self):
        self.push(count=2)
        queue.cancel(1)
        self.assertEqual(self.run_worker(), 1)
        self.assertEqual([e["state"] for e in queue.list_entries()], ["cancelled", "done"])


class SingleWorkerTests(WorkerBase):
    def test_second_worker_is_refused(self):
        self.push()
        self.hold_worker_lock()
        with self.assertRaises(GvoiceError) as cm:
            self.run_worker()
        self.assertEqual(cm.exception.code, "worker.already_running")
        self.assertEqual(queue.get(1)["state"], "queued")

    def test_lock_failed_is_told_in_both_languages(self):
        """grun (runtime 0.6, grun 0.1.0) raises ``worker.lock_failed`` when the worker lock cannot be opened or flock fails (ENOLCK...)."""
        from grun.errors import GrunError
        exc = errors.from_grun(GrunError("worker.lock_failed", path="/d/worker.lock", reason="ENOLCK"))
        for lang in ("es", "en"):
            text = exc.message(lang)
            self.assertNotIn("error.worker", text, lang)
            self.assertIn("/d/worker.lock", text)
            self.assertIn("ENOLCK", text)

    def test_two_processes_one_wins(self):
        code = ("from gvoice import worker, engine\n"
                "import sys\n"
                "try:\n"
                "    worker.run(engine=engine.FakeEngine(delay_s=1.5))\n"
                "except Exception as e:\n"
                "    print(getattr(e, 'code', e)); sys.exit(3)\n")
        self.push()
        env = dict(os.environ)
        first = subprocess.Popen([sys.executable, "-c", code], env=env, cwd=str(ROOT), stdout=subprocess.PIPE,
                                 text=True)
        self.addCleanup(first.stdout.close)
        self.addCleanup(first.wait)
        self.addCleanup(first.kill)
        for _ in range(200):
            if queue.worker_alive():
                break
            time.sleep(0.02)
        second = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True,
                                cwd=str(ROOT))
        self.assertEqual((second.returncode, second.stdout.strip()), (3, "worker.already_running"))
        first.wait(10)
        self.assertEqual(queue.get(1)["state"], "done")

    def test_restart_after_a_crash_resumes(self):
        self.push(count=2)
        queue.claim()  # a worker that took entry 1 and died: running, no worker lock
        self.assertEqual(self.run_worker(), 2)
        self.assertEqual([e["state"] for e in queue.list_entries()], ["done", "done"])

    def test_killed_worker_leaves_no_lock_and_the_job_is_redone(self):
        code = ("from gvoice import worker, engine\n"
                "worker.run(engine=engine.FakeEngine(delay_s=30))\n")
        self.push()
        proc = subprocess.Popen([sys.executable, "-c", code], env=dict(os.environ), cwd=str(ROOT))
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        deadline = time.monotonic() + 60  # a loaded CI runner took more than 5 s to start the worker
        # "running" too: the recovery at startup holds the lock for a moment and lets it go before claiming the job
        while (not (queue.get(1)["state"] == "running" and machine_lock.busy())
               and proc.poll() is None and time.monotonic() < deadline):
            time.sleep(0.02)
        self.assertTrue(machine_lock.busy(), f"the worker never took the lock (exit code {proc.poll()})")
        self.assertTrue(queue.worker_alive())
        proc.kill()
        proc.wait()
        self.assertFalse(machine_lock.busy())  # the kernel let go of both locks
        self.assertFalse(queue.worker_alive())
        self.assertEqual(self.run_worker(), 1)
        self.assertEqual(queue.get(1)["state"], "done")


class MachineLockTests(WorkerBase):
    def test_busy_lock_makes_the_job_wait_not_fail(self):
        proc = self.foreign_holder()
        self.push()
        thread = threading.Thread(target=self.run_worker)
        thread.start()
        time.sleep(0.5)
        self.assertEqual(queue.get(1)["state"], "running")
        self.assertEqual(orders.get(self.p, "narrator")["attempts"], [])
        proc.kill()
        proc.wait()
        thread.join(10)
        self.assertEqual(queue.get(1)["state"], "done")
        self.assertEqual(len(orders.get(self.p, "narrator")["attempts"]), 1)

    def test_the_lock_is_held_during_the_engine_and_freed_after(self):
        self.push()
        seen = []
        real = engine.FakeEngine.design

        def spy(self_, job, should_cancel):
            seen.append(machine_lock.busy())
            return real(self_, job, should_cancel)

        with mock.patch.object(engine.FakeEngine, "design", spy):
            self.run_worker()
        self.assertEqual(seen, [True])
        self.assertFalse(machine_lock.busy())

    def test_the_lock_is_freed_after_a_failure(self):
        self.push()
        self.run_worker(engine=engine.FakeEngine(fail_with="x"))
        self.assertFalse(machine_lock.busy())

    def test_unwritable_state_folder_fails_the_job_with_its_reason(self):
        blocker = self.tmp / "file"
        blocker.write_text("x")
        self.push()
        with mock.patch.dict(os.environ, {"GALIVELOP_STATE_HOME": str(blocker / "sub")}):
            self.run_worker()
        entry = queue.get(1)
        self.assertEqual((entry["state"], entry["error"]["code"]), ("failed", "machine_lock.unavailable"))
        self.assertIn("gpu.lock", queue.error_text(entry["error"], "en"))


class PrintsTests(WorkerBase):
    def test_choosing_makes_a_print_per_model(self):
        take = self.voice_done()
        attempt = self.attempt("narrator", take)
        self.assertEqual(orders.missing_prints(self.p, "narrator", take), [])
        for model in ("0.6b-base", "1.7b-base"):
            for path in orders.print_paths(self.p, "narrator", attempt, model):
                self.assertTrue(path.is_file(), path)
        jobs = [e for e in queue.list_entries() if e["kind"] == "prints"]
        self.assertEqual([(e["state"], e["take"]) for e in jobs], [("done", take)])
        lines = [l for l in log_lines() if l["gen_ai.operation.name"] == log.OP_PRINT]
        self.assertEqual(sorted(l["gen_ai.request.model"] for l in lines), ["0.6b-base", "1.7b-base"])
        self.assertTrue(all(l["app.task"] == "prints" and l["app.voice.engine_commit"] for l in lines))

    def test_only_the_missing_print_is_made(self):
        orders.submit(self.p, self.voice())
        take = self.take(prints=("0.6b-base",))
        orders.choose(self.p, "narrator", take)
        queue.enqueue_prints(self.p, "narrator", take)
        self.run_worker()
        lines = [l for l in log_lines() if l["gen_ai.operation.name"] == log.OP_PRINT]
        self.assertEqual([l["gen_ai.request.model"] for l in lines], ["1.7b-base"])

    def test_failing_print_is_logged_and_nothing_is_stored(self):
        orders.submit(self.p, self.voice())
        take = self.take()
        queue.choose(self.p, "narrator", take)
        self.run_worker(engine=engine.FakeEngine(fail_with="no gpu"))
        entry = queue.get(1)
        self.assertEqual(entry["state"], "failed")
        self.assertIn("no gpu", queue.error_text(entry["error"], "en"))
        self.assertEqual(orders.missing_prints(self.p, "narrator", take),
                         ["0.6b-base", "1.7b-base"])
        line, = log_lines()
        self.assertIn("no gpu", line["app.error"])

    def test_prints_job_for_a_take_that_vanished(self):
        orders.submit(self.p, self.voice())
        take = self.take()
        queue.choose(self.p, "narrator", take)
        with mock.patch.object(orders, "missing_prints", side_effect=GvoiceError("order.attempt_unknown", take=take)):
            self.run_worker()
        self.assertEqual(queue.get(1)["error"]["code"], "order.attempt_unknown")

    def test_prints_job_with_no_audio(self):
        orders.submit(self.p, self.voice())
        take = self.take()
        queue.choose(self.p, "narrator", take)
        os.remove(orders.attempt_audio(self.p, "narrator", self.attempt("narrator", take)))
        self.run_worker()
        self.assertEqual(queue.get(1)["error"]["code"], "worker.take_without_audio")


    def test_set_prints_failure_is_logged(self):
        orders.submit(self.p, self.voice())
        take = self.take()
        queue.choose(self.p, "narrator", take)
        boom = GvoiceError("order.attempt_unknown", attempt=take, order="narrator")
        with mock.patch.object(orders, "set_prints", side_effect=boom):
            self.run_worker()
        self.assertEqual(queue.get(1)["state"], "failed")
        line, = log_lines()
        self.assertEqual(line["gen_ai.operation.name"], log.OP_PRINT)
        self.assertIn(queue.error_text(queue.make_error(boom.code, **boom.params), "en"), line["app.error"])


class CorrectedClipTests(WorkerBase):
    def clip(self, text):
        path = self.tmp / "world" / "voz.wav"
        path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(b"\x10\x00" * 8000 * 4)
        orders.submit(self.p, {"key": "narrator", "type": "voice", "locale": "es-ES", "clip": {"audio": "voz.wav", "text": text}})

    def test_text_corrected_while_the_prints_job_runs_redoes_them(self):
        self.clip("viejo")
        queue.choose(self.p, "narrator", 1)
        made, again = [], []
        test = self

        class Spy(engine.FakeEngine):
            def voiceprint(self, job, should_cancel):
                made.append((job.model, job.text))
                if len(made) == 1:
                    test.clip("nuevo")
                    again.extend(queue.choose(test.p, "narrator", 1)["entries"])
                return super().voiceprint(job, should_cancel)

        self.run_worker(engine=Spy())
        self.assertEqual(len(again), 1)  # the running job does not stand for the new text
        first, second = queue.list_entries()
        self.assertEqual((first["state"], first["error"]["code"]), ("failed", "order.print_text_changed"))
        self.assertEqual(second["state"], "done")
        self.assertEqual(made[1:], [("0.6b-base", "nuevo"), ("1.7b-base", "nuevo")])
        self.assertEqual(orders.missing_prints(self.p, "narrator", 1), [])

    def test_text_corrected_while_the_job_runs_leaves_no_old_print(self):
        self.clip("viejo")
        queue.choose(self.p, "narrator", 1)
        test = self

        class Spy(engine.FakeEngine):
            def voiceprint(self, job, should_cancel):
                test.clip("nuevo")
                return super().voiceprint(job, should_cancel)

        self.run_worker(engine=Spy())
        self.assertEqual(orders.missing_prints(self.p, "narrator", 1), ["0.6b-base", "1.7b-base"])
        self.assertEqual(self.attempt("narrator", 1)["prints"], {})

    def make_line(self):
        queue.enqueue(self.p, "narrator/intro-01", orders.attempt_specs(self.p, "narrator/intro-01", seed=3))
        self.run_worker()
        orders.choose(self.p, "narrator/intro-01", orders.get(self.p, "narrator/intro-01")["attempts"][-1]["id"])

    def test_lines_made_before_a_corrected_text_are_stale(self):
        self.clip("viejo")
        queue.choose(self.p, "narrator", 1)
        self.run_worker()
        orders.submit(self.p, self.line())
        self.make_line()
        self.clip("viejo")
        self.assertFalse(orders.is_stale(self.p, "narrator/intro-01"))
        self.clip("nuevo")
        queue.choose(self.p, "narrator", 1)
        self.run_worker()
        self.assertTrue(orders.is_stale(self.p, "narrator/intro-01"))
        self.assertEqual(orders.stale_lines(self.p, "narrator"), ["narrator/intro-01"])
        self.make_line()
        self.assertFalse(orders.is_stale(self.p, "narrator/intro-01"))


class LineTests(WorkerBase):
    def test_line_take_uses_the_print_of_the_production_model(self):
        self.voice_done()
        orders.submit(self.p, self.line())
        queue.enqueue(self.p, "narrator/intro-01", orders.attempt_specs(self.p, "narrator/intro-01", seed=3))
        self.run_worker()
        entry = [e for e in queue.list_entries() if e["kind"] == "line"][0]
        self.assertEqual(entry["state"], "done")
        attempt = orders.get(self.p, "narrator/intro-01")["attempts"][0]
        self.assertEqual(attempt["seed"], 3)
        line = log_lines()[-1]
        self.assertEqual((line["gen_ai.operation.name"], line["gen_ai.request.model"], line["app.task"]),
                         (log.OP_LINE, "0.6b-base", "line"))

    def test_line_job_carries_the_text_of_the_reference_take(self):
        take = self.voice_done()
        orders.submit(self.p, self.line())
        queue.enqueue(self.p, "narrator/intro-01", orders.attempt_specs(self.p, "narrator/intro-01", seed=3))
        seen = []

        class Spy(engine.FakeEngine):
            def line(self, job, should_cancel):
                seen.append(job)
                return super().line(job, should_cancel)

        self.run_worker(engine=Spy())
        self.assertEqual([j.reference_text for j in seen], [self.attempt("narrator", take)["text"]])
        self.assertTrue(seen[0].reference_text)

    def test_line_of_a_print_only_voice_runs_without_rvq_or_text(self):
        spk = self.tmp / "world" / "lectora.spk"
        spk.parent.mkdir(parents=True, exist_ok=True)
        spk.write_bytes(b"FAKE-SPK\nabc\n")
        orders.submit(self.p, {"key": "narrator", "type": "voice", "locale": "es-ES", "print": {"spk": "lectora.spk", "model": "0.6b-base"}})
        orders.submit(self.p, self.line())
        queue.enqueue(self.p, "narrator/intro-01", orders.attempt_specs(self.p, "narrator/intro-01", seed=3))
        seen = []

        class Spy(engine.FakeEngine):
            def line(self, job, should_cancel):
                seen.append(job)
                return super().line(job, should_cancel)

        self.run_worker(engine=Spy())
        self.assertEqual([(j.rvq, j.reference_text) for j in seen], [(None, "")])
        self.assertEqual(queue.list_entries()[-1]["state"], "done")
        self.assertEqual(orders.get(self.p, "narrator/intro-01")["attempts"][0]["reference"], 1)

    def test_line_of_a_print_of_another_model_fails_naming_it(self):
        spk = self.tmp / "world" / "lectora.spk"
        spk.parent.mkdir(parents=True, exist_ok=True)
        spk.write_bytes(b"FAKE-SPK\nabc\n")
        orders.submit(self.p, {"key": "narrator", "type": "voice", "locale": "es-ES", "print": {"spk": "lectora.spk", "model": "1.7b-base"}})
        orders.submit(self.p, self.line())
        queue.enqueue(self.p, "narrator/intro-01", orders.attempt_specs(self.p, "narrator/intro-01", seed=3))
        self.run_worker()
        entry = queue.get(1)
        self.assertEqual((entry["state"], entry["error"]["code"]), ("failed", "worker.print_other_model"))
        self.assertEqual((entry["error"]["params"]["printed"], entry["error"]["params"]["model"]),
                         ("1.7b-base", "0.6b-base"))
        self.assertIn("1.7b-base", queue.error_text(entry["error"], "en"))
        self.assertIn("1.7b-base", queue.error_text(entry["error"], "es"))

    def test_line_of_a_print_whose_file_is_lost_says_to_import_it_again(self):
        spk = self.tmp / "world" / "lectora.spk"
        spk.parent.mkdir(parents=True, exist_ok=True)
        spk.write_bytes(b"FAKE-SPK\nabc\n")
        record = orders.submit(self.p, {"key": "narrator", "type": "voice", "locale": "es-ES",
                                        "print": {"spk": "lectora.spk", "model": "0.6b-base"}})
        orders.submit(self.p, self.line())
        queue.enqueue(self.p, "narrator/intro-01", orders.attempt_specs(self.p, "narrator/intro-01", seed=3))
        orders.print_paths(self.p, "narrator", record["attempts"][0], "0.6b-base")[0].unlink()
        self.run_worker()
        entry = queue.get(1)
        self.assertEqual((entry["state"], entry["error"]["code"]), ("failed", "worker.print_lost"))
        for lang in ("en", "es"):
            self.assertIn("voice import-print", queue.error_text(entry["error"], lang))

    def test_line_uses_the_voice_it_was_queued_for(self):
        self.voice_done()
        orders.submit(self.p, self.voice(key="orc"))
        orders.choose(self.p, "orc", self.take("orc", seed=4))  # same take id 1, no prints
        orders.submit(self.p, self.line())
        entry, = queue.new_takes(self.p, "narrator/intro-01")
        orders.submit(self.p, self.line(voice="orc"))  # resubmitted before the worker runs
        self.run_worker()
        self.assertEqual(queue.get(entry["id"])["state"], "done")
        attempt = orders.get(self.p, "narrator/intro-01")["attempts"][0]
        self.assertEqual((attempt["voice"], attempt["reference"]), ("narrator", 1))

    def _spy_line(self, **changes):
        self.voice_done()
        orders.submit(self.p, self.line(**changes))
        queue.enqueue(self.p, "narrator/intro-01", orders.attempt_specs(self.p, "narrator/intro-01", seed=3))
        seen = []

        class Spy(engine.FakeEngine):
            def line(self, job, should_cancel):
                seen.append(job.text)
                return super().line(job, should_cancel)

        self.run_worker(engine=Spy())
        return seen, orders.get(self.p, "narrator/intro-01")["attempts"][0]

    def test_say_is_what_the_engine_gets_and_text_stays_on_the_attempt(self):
        seen, attempt = self._spy_line(text="Dr. Gómez", say="Doctor Gómez")
        self.assertEqual(seen, ["Doctor Gómez"])
        self.assertEqual((attempt["text"], attempt["said"]), ("Dr. Gómez", "Doctor Gómez"))
        self.assertNotIn("split", attempt)

    def test_the_checks_of_a_line_with_say_count_what_was_spoken(self):
        said = "mil novecientos noventa y nueve"
        _, attempt = self._spy_line(text="1999", say=said)
        self.assertEqual(attempt["checks"]["chars"], len(said))

    def test_split_line_speaks_each_sentence_and_joins_them(self):
        seen, attempt = self._spy_line(text="Uno. Dos tres. Cuatro", split=True)
        self.assertEqual(seen, ["Uno.", "Dos tres.", "Cuatro"])
        self.assertTrue(attempt["split"])
        ms = sum(engine._audio_ms(t) for t in seen) + 2 * wavjoin.GAP_MS
        self.assertEqual(attempt["audioMs"], ms)
        folder = orders.attempt_dir(self.p, "narrator/intro-01", attempt)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["audio.wav"])

    def test_split_line_keeps_a_load_of_zero_ms_and_is_unknown_only_without_data(self):
        class Eng:
            def __init__(self, loads):
                self.loads = iter(loads)

            def line(self, job, should_cancel):
                Path(job.output).write_bytes(engine.wav_bytes(b"xxxxxxxx", "ab"))
                return engine.EngineResult(duration_ms=5, engine_version="t", load_ms=next(self.loads))

        for loads, expected in (([0, 0], 0), ([0, 7], 7), ([None, None], None), ([None, 3], 3)):
            with tempfile.TemporaryDirectory() as tmp:
                job = engine.LineJob(spk="s", rvq=None, text="A. B.", seed=1, output=os.path.join(tmp, "out.wav"),
                                     model="m", machine={}, timeout_s=1, sampling={}, reference_text="r")
                result = worker._split_line(["A.", "B."], job, Eng(loads), lambda: False)
                self.assertEqual(result.load_ms, expected, loads)

    def test_replay_of_a_split_line_with_say_gives_the_same_audio(self):
        _, attempt = self._spy_line(text="Dr. Uno. Dos", say="Doctor Uno. Dos tres.", split=True)
        self.assertTrue(attempt["split"])
        self.assertTrue(replay.replay(self.p, "narrator/intro-01", attempt["id"])["same"])

    def test_replay_of_a_line_uses_the_locale_it_was_spoken_in(self):
        make_wav(self.tmp / "world" / "voz.wav", ms=5000)
        clip = {"key": "narrator", "type": "voice", "locale": "es-ES", "clip": {"audio": "voz.wav", "text": "Hola."}}
        orders.submit(self.p, clip)
        queue.choose(self.p, "narrator", 1)
        orders.submit(self.p, self.line())
        queue.enqueue(self.p, "narrator/intro-01", orders.attempt_specs(self.p, "narrator/intro-01", seed=3))
        self.run_worker()
        orders.submit(self.p, dict(clip, locale="en-US"))  # the reference take is now in another language
        spy = engine.FakeEngine()
        with mock.patch.object(spy, "line", wraps=spy.line) as line:
            replay.replay(self.p, "narrator/intro-01", 1, engine=spy)
        self.assertEqual(line.call_args[0][0].language, "Spanish")

    def test_an_imported_take_cannot_be_replayed(self):
        make_wav(self.tmp / "world" / "voz.wav", ms=5000)
        orders.submit(self.p, {"key": "narrator", "type": "voice", "locale": "es-ES", "clip": {"audio": "voz.wav", "text": "Hola."}})
        with self.assertRaises(GvoiceError) as ctx:
            replay.replay(self.p, "narrator", 1)
        self.assertEqual(ctx.exception.code, "take.replay_imported")

    def test_split_of_one_sentence_is_a_plain_line(self):
        seen, attempt = self._spy_line(text="Una sola frase", split=True)
        self.assertEqual(seen, ["Una sola frase"])
        self.assertNotIn("split", attempt)

    def test_line_fails_with_its_reason_without_the_print(self):
        orders.submit(self.p, self.voice())
        take = self.take()
        orders.choose(self.p, "narrator", take)  # chosen, but its prints were never made
        orders.submit(self.p, self.line())
        queue.enqueue(self.p, "narrator/intro-01", orders.attempt_specs(self.p, "narrator/intro-01"))
        self.run_worker()
        entry = queue.get(1)
        self.assertEqual((entry["state"], entry["error"]["code"]), ("failed", "worker.print_missing"))
        self.assertEqual(entry["error"]["params"]["model"], "0.6b-base")
        self.assertIn("0.6b-base", queue.error_text(entry["error"], "en"))
        self.assertEqual(orders.get(self.p, "narrator/intro-01")["attempts"], [])
        line, = log_lines()
        self.assertEqual(line["gen_ai.operation.name"], log.OP_LINE)
        self.assertIn("0.6b-base", line["app.error"])

    def test_line_fails_if_the_model_is_not_in_print_models(self):
        self.voice_done()
        orders.submit(self.p, self.line())
        queue.enqueue(self.p, "narrator/intro-01", orders.attempt_specs(self.p, "narrator/intro-01"))
        self.write_config(printModels=["1.7b-base"])  # changed after queueing
        self.run_worker()
        entry = [e for e in queue.list_entries() if e["kind"] == "line"][0]
        self.assertEqual((entry["state"], entry["error"]["code"]), ("failed", "queue.model_not_printed"))

    def test_line_of_a_voice_with_no_chosen_take_is_refused_on_submit(self):
        orders.submit(self.p, self.voice())
        self.assertEqual(self.code(orders.submit, self.p, self.line()).code, "order.voice_not_fixed")


class MemoryTests(WorkerBase):
    def setUp(self):
        super().setUp()
        patch = mock.patch.dict(os.environ, {"GRUN_MEMINFO": str(self.tmp_meminfo())})
        patch.start()
        self.addCleanup(patch.stop)
        poll = mock.patch.object(worker, "MEMORY_POLL_S", 0.05)
        poll.start()
        self.addCleanup(poll.stop)
        self.set_free(2000)

    def tmp_meminfo(self):
        import tempfile
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return os.path.join(tmp.name, "meminfo")

    def set_free(self, mb):
        with open(os.environ["GRUN_MEMINFO"], "w") as fh:
            fh.write("MemAvailable: %d kB\n" % (mb * 1024))

    def watching_engine(self):
        eng = engine.FakeEngine()
        eng.watches_memory = True
        return eng

    def test_wait_for_memory_outside_the_worker_says_it_once_and_ends_on_cancel(self):
        machine = dict(limits.load_machine(), minFreeMemoryMb=1500)
        say = lambda free, need: "replay waits: %d of %d" % (free, need)
        self.set_free(500)
        worker.wait_for_memory(engine.FakeEngine(), machine, lambda: True, say)  # does not watch
        calls = []

        def cancel_on_third():
            calls.append(1)
            return len(calls) >= 3

        err = io.StringIO()
        with mock.patch("sys.stderr", err), self.assertRaises(machine_lock.WaitCancelled):
            worker.wait_for_memory(self.watching_engine(), machine, cancel_on_third, say)
        self.assertEqual(len(calls), 3)
        self.assertEqual(err.getvalue().count("\n"), 1)
        self.assertIn("replay", err.getvalue())
        self.set_free(2000)
        worker.wait_for_memory(self.watching_engine(), machine, lambda: True, say)  # enough: no wait

    def start(self):
        self.push()
        err = io.StringIO()
        with mock.patch.object(sys, "stderr", err):
            thread = threading.Thread(target=self.run_worker, kwargs={"engine": self.watching_engine()})
            thread.start()
            time.sleep(0.4)
        return thread, err

    def test_low_memory_makes_the_job_wait_and_it_starts_when_memory_rises(self):
        thread, err = self.start()
        self.assertEqual(queue.get(1)["state"], "running")
        self.assertTrue(thread.is_alive())
        self.assertEqual(orders.get(self.p, "narrator")["attempts"], [])
        self.assertIn("waiting for memory", err.getvalue())
        self.assertIn("2000 MB", err.getvalue())
        self.assertIn("4096 MB", err.getvalue())
        self.assertEqual(err.getvalue().count("waiting for memory"), 1)
        self.set_free(8000)
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(queue.get(1)["state"], "done")
        self.assertEqual(len(orders.get(self.p, "narrator")["attempts"]), 1)

    def test_the_wait_holds_the_machine_lock(self):
        thread, _ = self.start()
        self.assertTrue(machine_lock.busy())
        queue.cancel(1)
        thread.join(5)
        self.assertFalse(machine_lock.busy())

    def test_cancel_while_waiting_for_memory(self):
        thread, _ = self.start()
        queue.cancel(1)
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(queue.get(1)["state"], "cancelled")
        self.assertEqual(orders.get(self.p, "narrator")["attempts"], [])
        self.assertEqual(log_lines(), [])

    def test_a_take_already_stored_does_not_wait_for_memory(self):
        self.push()
        spec = orders.attempt_specs(self.p, "narrator", seed=1)[0]
        spec["result"] = engine.EngineResult(duration_ms=5, engine_version="fake-1", audio_ms=900)
        orders.add_attempt(self.p, "narrator", spec, entry_id=1)  # a worker died before it closed the entry
        thread = threading.Thread(target=self.run_worker, kwargs={"engine": self.watching_engine()}, daemon=True)
        thread.start()
        thread.join(5)
        stuck = thread.is_alive()
        if stuck:
            queue.cancel(1)  # frees a worker that waits for memory
            thread.join(5)
        self.assertFalse(stuck)  # 2000 MB are free and the profile asks for 4096
        self.assertEqual((queue.get(1)["state"], queue.get(1)["attemptId"]), ("done", 1))

    def test_the_fake_engine_does_not_wait(self):
        self.push()
        self.run_worker()
        self.assertEqual(queue.get(1)["state"], "done")

    def test_unknown_memory_does_not_wait(self):
        os.environ["GRUN_MEMINFO"] = os.environ["GRUN_MEMINFO"] + ".missing"
        self.push()
        self.run_worker(engine=self.watching_engine())
        self.assertEqual(queue.get(1)["state"], "done")

    def test_low_memory_error_of_the_engine_is_the_reason_of_the_entry(self):
        class Aborting(engine.FakeEngine):
            def design(self, job, should_cancel):
                raise engine.EngineError("memory fell", "engine.low_memory", free=900, min=1536)

        self.push()
        self.run_worker(engine=Aborting())
        entry = queue.get(1)
        self.assertEqual(entry["state"], "failed")
        self.assertEqual(entry["error"]["code"], "engine.low_memory")
        self.assertEqual(entry["error"]["params"], {"free": 900, "min": 1536})
        self.assertIn("900 MB", queue.error_text(entry["error"], "en"))
        self.assertIn("900 MB", queue.error_text(entry["error"], "es"))
        self.assertIn("900 MB", log_lines()[0]["app.error"])

    def test_stats_of_the_result_reach_the_log_line(self):
        class Measured(engine.FakeEngine):
            def design(self, job, should_cancel):
                result = super().design(job, should_cancel)
                result.min_free_mb, result.peak_rss_mb = 3100, 2048
                return result

        self.push()
        self.run_worker(engine=Measured())
        line = log_lines()[0]
        self.assertEqual((line["app.voice.min_free_mb"], line["app.voice.peak_rss_mb"]), (3100, 2048))

    def test_start_deletes_the_workdirs_a_killed_run_left(self):
        base = paths.project_data_dir(self.p) / "attempts" / "q3"
        stale = [base / ".qwentts-abc123", paths.project_data_dir(self.p) / "voices" / ".qwentts-zz"]
        for d in stale:
            d.mkdir(parents=True)
            (d / "out.wav").write_bytes(b"x")
        keep = base / "audio.wav"
        keep.write_bytes(b"x")
        other = base / "qwentts-not-hidden"
        other.mkdir()
        self.assertEqual(self.run_worker(), 0)
        for d in stale:
            self.assertFalse(d.exists(), d)
        self.assertTrue(keep.is_file())
        self.assertTrue(other.is_dir())

    def test_a_failed_job_logs_the_memory_figures_of_the_engine(self):
        class Dies(engine.FakeEngine):
            def design(self, job, should_cancel):
                exc = engine.EngineError("exited with code -9")
                exc.stats = {"min_free_mb": 1700, "peak_rss_mb": 5000}
                raise exc

        self.set_free(8000)
        self.push()
        self.run_worker(engine=Dies())
        line, = log_lines()
        self.assertIn("exited with code -9", line["app.error"])
        self.assertEqual((line["app.voice.min_free_mb"], line["app.voice.peak_rss_mb"]), (1700, 5000))

    def test_a_failed_print_logs_the_memory_figures_too(self):
        class Dies(engine.FakeEngine):
            def voiceprint(self, job, should_cancel):
                exc = engine.EngineError("no gpu")
                exc.stats = {"min_free_mb": 1800, "peak_rss_mb": 4000}
                raise exc

        orders.submit(self.p, self.voice())
        take = self.take()
        queue.choose(self.p, "narrator", take)
        self.set_free(8000)
        self.run_worker(engine=Dies())
        line, = log_lines()
        self.assertIn("no gpu", line["app.error"])
        self.assertEqual((line["app.voice.min_free_mb"], line["app.voice.peak_rss_mb"]), (1800, 4000))

    def test_start_keeps_the_workdirs_while_the_machine_lock_is_held(self):
        stale = paths.project_data_dir(self.p) / "attempts" / "q3" / ".qwentts-live"
        stale.mkdir(parents=True)
        (stale / "out.wav").write_bytes(b"x")
        self.foreign_holder()  # an orphaned engine (or the image generator) holds the machine
        self.assertEqual(self.run_worker(), 0)
        self.assertTrue(stale.is_dir())


class ReplayCancelTests(WorkerBase):
    def setUp(self):
        super().setUp()
        orders.submit(self.p, self.voice())
        queue.enqueue(self.p, "narrator", orders.attempt_specs(self.p, "narrator", seed=7))
        self.run_worker()
        self.folder = orders.attempt_dir(self.p, "narrator", self.attempt("narrator", 1))

    def assert_cancelled(self, eng, should_cancel):
        with self.assertRaises(GvoiceError) as ctx:
            replay.replay(self.p, "narrator", 1, engine=eng, lang="en", should_cancel=should_cancel)
        self.assertEqual(ctx.exception.code, "take.replay_cancelled")
        self.assertEqual(ctx.exception.params, {"take": 1, "order": "narrator"})
        self.assertEqual(list(self.folder.glob(".replay-*")), [])
        self.assertTrue((self.folder / "audio.wav").is_file())
        self.assertNotIn("replay", self.attempt("narrator", 1))

    def after(self, calls):
        """A ``should_cancel`` that turns true after `calls` questions."""
        asked = []
        return lambda: asked.append(1) or len(asked) > calls

    def test_cancel_while_waiting_for_the_lock(self):
        self.foreign_holder()
        self.assert_cancelled(engine.FakeEngine(), self.after(2))

    def test_cancel_while_waiting_for_memory(self):
        eng = engine.FakeEngine()
        eng.watches_memory = True
        meminfo = self.folder.parent / "meminfo"
        meminfo.write_text("MemAvailable: 1024 kB\n")
        with mock.patch.dict(os.environ, {"GRUN_MEMINFO": str(meminfo)}), \
                mock.patch.object(worker, "MEMORY_POLL_S", 0.01), mock.patch("sys.stderr", io.StringIO()):
            self.assert_cancelled(eng, self.after(2))

    def test_cancel_while_the_engine_runs(self):
        self.assert_cancelled(engine.FakeEngine(delay_s=20), self.after(2))


class CleanWorkdirsTests(WorkerBase):
    def attempts_dir(self):
        orders.submit(self.p, self.voice())
        return orders.pending_audio_path(self.p, "narrator", 1).parent.parent

    def test_the_q_folder_a_workdir_leaves_empty_goes(self):
        attempts = self.attempts_dir()
        for name in (".qwentts-a", ".replay-b"):
            (attempts / "q1" / name).mkdir(parents=True)
        self.assertEqual(worker.clean_workdirs(), 2)
        self.assertFalse((attempts / "q1").exists())
        self.assertTrue(attempts.is_dir())

    def test_other_folders_stay(self):
        attempts = self.attempts_dir()
        kept = [attempts / "q2", attempts / "a1", attempts / "qx", attempts.parent / "q3"]
        for folder in kept:
            (folder / ".qwentts-a").mkdir(parents=True)
        (attempts / "q2" / "audio.wav").write_bytes(b"done")
        (attempts / "q4").mkdir()  # empty, but no workdir was removed from it
        self.assertEqual(worker.clean_workdirs(), 4)
        for folder in kept + [attempts / "q4"]:
            self.assertTrue(folder.is_dir(), folder)
        self.assertEqual((attempts / "q2" / "audio.wav").read_bytes(), b"done")

    def test_recovery_cleans_while_holding_the_machine_lock(self):
        seen = []
        with mock.patch.object(worker, "clean_workdirs", lambda: seen.append(machine_lock.busy())):
            queue._queue(worker._WorkerQueue).recover_orphans()
        self.assertEqual(seen, [True])
        self.assertFalse(machine_lock.busy())

    def test_recovery_does_not_clean_or_wait_while_the_machine_is_busy(self):
        self.foreign_holder()
        with mock.patch.object(worker, "clean_workdirs") as clean:
            queue._queue(worker._WorkerQueue).recover_orphans()
        clean.assert_not_called()

    def test_recovery_survives_a_lock_that_cannot_be_opened(self):
        paths.machine_lock_path().mkdir(parents=True)
        with mock.patch.object(worker, "clean_workdirs") as clean:
            queue._queue(worker._WorkerQueue).recover_orphans()
        clean.assert_not_called()


class SampleVoiceTests(WorkerBase):
    def sample_order(self, wav, key="narrator"):
        return {"type": "voice", "key": key, "locale": "es-ES", "sample": {
            "audio": wav, "text": "Amanece en la Hondonada.", "source": "own recording", "license": "CC0-1.0"}}

    def test_submit_order_queues_nothing_and_new_takes_is_refused(self):
        record, entries = queue.submit_order(self.p, self.sample_order(make_wav(self.tmp / "a.wav")))
        self.assertEqual((entries, len(record["attempts"])), ([], 1))
        for call in (lambda: queue.new_takes(self.p, "narrator"),
                     lambda: queue.enqueue(self.p, "narrator", [{"seed": 1, "text": "x", "instruction": "i"}])):
            with self.assertRaises(GvoiceError) as cm:
                call()
            self.assertEqual(cm.exception.code, "order.sample_no_takes")
        self.assertEqual(queue.list_entries(), [])

    def test_choose_makes_prints_from_the_sample_then_line_then_stale(self):
        queue.submit_order(self.p, self.sample_order(make_wav(self.tmp / "a.wav")))
        result = queue.choose(self.p, "narrator", 1)
        self.assertEqual([e["kind"] for e in result["entries"]], ["prints"])
        self.run_worker()
        self.assertEqual(queue.get(1)["state"], "done")
        self.assertEqual(orders.missing_prints(self.p, "narrator", 1), [])
        lines = [l for l in log_lines() if l["gen_ai.operation.name"] == log.OP_PRINT]
        self.assertEqual(len(lines), 2)
        queue.submit_order(self.p, self.line())
        queue.new_takes(self.p, "narrator/intro-01")
        self.run_worker()
        take = self.attempt("narrator/intro-01", 1)
        self.assertEqual((take["locale"], take["reference"], take["voice"]), ("es-ES", 1, "narrator"))
        queue.choose(self.p, "narrator/intro-01", 1)
        self.assertFalse(orders.is_stale(self.p, "narrator/intro-01"))
        queue.submit_order(self.p, self.sample_order(make_wav(self.tmp / "b.wav", ms=300, value=7)))
        queue.choose(self.p, "narrator", 2)
        self.assertTrue(orders.is_stale(self.p, "narrator/intro-01"))
        self.run_worker()
        self.assertEqual(orders.missing_prints(self.p, "narrator", 2), [])


class FakeOllama:
    """A local Ollama: ``/api/ps`` lists the loaded models, a request with ``keep_alive: 0`` drops one. `lock_held`
    says whether the machine lock was held when each drop came (the eviction happens inside the holder)."""

    def __init__(self, loaded=("llama3",)):
        import http.server

        self.loaded = list(loaded)
        self.drops = []
        self.lock_held = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, body):
                data = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self._send({"models": [{"name": name, "size": 1000} for name in outer.loaded]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if body.get("keep_alive") == 0:
                    outer.drops.append(body["model"])
                    outer.lock_held.append(machine_lock.busy())
                    outer.loaded = [m for m in outer.loaded if m != body["model"]]
                self._send({})

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


class OllamaTests(WorkerBase):
    """D-7 (grun): the worker frees the memory Ollama holds once it has the machine lock, by ``engine.ollama``."""

    def profile(self, **engine_fields):
        data = json.loads((Path(limits.__file__).parent / "machine_profiles" / "steam-deck.json").read_text())
        data.pop("$schema", None)
        data["engine"].update(engine_fields)
        path = self.tmp / "profile.json"
        path.write_text(json.dumps(data))
        os.environ["GVOICE_MACHINE_PROFILE"] = str(path)

    def test_models_loaded_in_ollama_are_unloaded_inside_the_lock(self):
        self.push()
        with FakeOllama() as ollama:
            os.environ["GRUN_OLLAMA_URL"] = ollama.url
            self.run_worker()
        self.assertEqual(queue.get(1)["state"], "done")
        self.assertEqual((ollama.drops, ollama.lock_held), (["llama3", "llama3"], [True, True]))  # generate and embed

    def test_abort_fails_the_entry_with_the_models_and_makes_nothing(self):
        self.profile(ollama="abort")
        self.push()
        with FakeOllama(loaded=("llama3", "qwen")) as ollama:
            os.environ["GRUN_OLLAMA_URL"] = ollama.url
            self.run_worker()
        entry = queue.get(1)
        self.assertEqual((entry["state"], entry["error"]["code"]), ("failed", "engine.ollama_loaded"))
        self.assertEqual(entry["error"]["params"], {"models": "llama3, qwen"})
        self.assertIn("Ollama still has models loaded (llama3, qwen)", queue.error_text(entry["error"], "en"))
        self.assertEqual((ollama.drops, orders.get(self.p, "narrator")["attempts"]), ([], []))

    def test_ignore_leaves_ollama_alone(self):
        self.profile(ollama="ignore")
        self.push()
        with FakeOllama() as ollama:
            os.environ["GRUN_OLLAMA_URL"] = ollama.url
            self.run_worker()
        self.assertEqual((queue.get(1)["state"], ollama.drops), ("done", []))

    def test_the_address_of_the_profile_is_used_without_the_variable(self):
        with FakeOllama() as ollama:
            self.profile(ollamaUrl=ollama.url)
            del os.environ["GRUN_OLLAMA_URL"]
            self.push()
            self.run_worker()
        self.assertEqual((queue.get(1)["state"], ollama.drops), ("done", ["llama3", "llama3"]))

    def test_an_address_that_is_not_local_fails_the_entry(self):
        os.environ["GRUN_OLLAMA_URL"] = "http://ollama.example.com:11434"
        self.push()
        self.run_worker()
        entry = queue.get(1)
        self.assertEqual((entry["state"], entry["error"]["code"]), ("failed", "net.non_local_host"))
        self.assertIn("ollama.example.com", queue.error_text(entry["error"], "en"))
        self.assertIn("ollama.example.com", queue.error_text(entry["error"], "es"))

    def test_an_invalid_profile_fails_the_entry_with_its_schema_errors(self):
        self.profile(ollama="sometimes")
        self.push()
        self.run_worker()
        entry = queue.get(1)
        self.assertEqual((entry["state"], entry["error"]["code"]), ("failed", "machine.invalid"))
        self.assertEqual([(e["path"], e["code"]) for e in entry["error"]["errors"]], [("/engine/ollama", "enum")])
        self.assertIn("/engine/ollama", queue.error_text(entry, "en"))


class TakeRecordTests(WorkerBase):
    """0.4.x over grun (R3): `VoiceRunner.add_attempt` stores ``sha256`` and ``checks`` with the take, and the moved
    audio goes when the take cannot be stored."""

    def test_take_has_sha256_and_checks_of_its_final_audio(self):
        self.push()
        self.run_worker()
        take = self.attempt("narrator", 1)
        from gvoice import checks
        self.assertEqual(take["sha256"], checks.sha256_of(orders.attempt_audio(self.p, "narrator", take)))
        self.assertIn("checks", take)
        self.assertNotIn("error", take["checks"])

    def test_a_take_that_cannot_be_stored_leaves_no_audio(self):
        self.push()
        with mock.patch.object(orders, "add_attempt", side_effect=GvoiceError("order.unknown", order="narrator")):
            self.run_worker()
        entry = queue.get(1)
        self.assertEqual((entry["state"], entry["error"]["code"]), ("failed", "order.unknown"))
        folder = orders.pending_audio_path(self.p, "narrator", 1).parent
        self.assertFalse((folder / "audio.wav").exists())
        self.assertEqual(orders.get(self.p, "narrator")["attempts"], [])

    def test_error_for_is_the_error_the_worker_stores(self):
        exc = GvoiceError("order.unknown", order="x")
        self.assertEqual(worker._error_for(exc), {"code": "order.unknown", "params": {"order": "x"}})


class CloseTests(WorkerBase):
    def test_a_cancel_that_comes_after_the_run_leaves_no_pending_audio_and_no_log(self):
        self.push()
        real = engine.FakeEngine.design

        def then_cancel(self_, job, should_cancel):
            result = real(self_, job, should_cancel)
            queue.cancel(1)  # the take is written; the cancel arrives before it is stored
            return result

        with mock.patch.object(engine.FakeEngine, "design", then_cancel):
            self.run_worker()
        self.assertEqual(queue.get(1)["state"], "cancelled")
        self.assertEqual(orders.get(self.p, "narrator")["attempts"], [])
        self.assertFalse(orders.pending_audio_path(self.p, "narrator", 1).parent.exists())
        self.assertEqual(log_lines(), [])


if __name__ == "__main__":
    unittest.main()
