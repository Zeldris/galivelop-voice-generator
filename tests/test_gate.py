"""The gate of the take filter (0.3.0, C6b): ``choose``/``undo``, ``--force``, ``gvoice check`` and ``order show``."""
import contextlib
import io
import json
import os
import unittest

from gvoice import cli, i18n, orders, queue
from gvoice.errors import GvoiceError
from tests.test_check_job import CheckBase
from tests.test_orders import make_wav


class GateBase(CheckBase):
    def cli(self, *argv, code=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = cli.main(list(argv) + ["--lang", "en"])
        self.assertEqual(got, code, err.getvalue())
        return out.getvalue() + err.getvalue()

    def made(self, verdict="pass", count=1):
        """`count` voice takes, judged `verdict` (``None``: their ``check`` jobs cancelled)."""
        self.push(count=count)
        if verdict is None:
            for _ in range(count):
                self.run_worker(once=True)
            queue.clear()
        else:
            os.environ["FAKE_VERIF_VERDICT"] = verdict
            self.run_worker()

    def choose(self, take=1, **kw):
        return queue.choose(self.p, "narrator", take, **kw)

    def refused(self, code, call, *args, **kw):
        before = orders.get(self.p, "narrator")
        with self.assertRaises(GvoiceError) as caught:
            call(*args, **kw)
        self.assertEqual(caught.exception.code, code, caught.exception.params)
        after = orders.get(self.p, "narrator")
        self.assertEqual((after["chosen"], after["chosenHistory"]), (before["chosen"], before["chosenHistory"]))
        return caught.exception

    def chosen(self):
        return orders.get(self.p, "narrator")["chosen"]


class TakeGateTests(GateBase):
    """What the interface is told (C7): ``orders.take_gate``, in the order detail."""

    def gate(self, take=0):
        return orders.detail(self.p, "narrator")["attempts"][take]["gate"]

    def test_a_take_without_a_verdict_cannot_be_heard(self):
        self.made(None)
        self.assertEqual(self.gate(), {"playable": False, "eligible": False, "verdict": "unchecked"})
        self.assertNotIn("gate", orders.get(self.p, "narrator")["attempts"][0])  # a view, never stored

    def test_the_verdict_says_whether_it_can_be_heard(self):
        for verdict, playable in (("pass", True), ("fail", False), ("error", False)):
            with self.subTest(verdict):
                self.made(verdict)
                self.assertEqual(self.gate(-1), {"playable": playable, "eligible": playable, "verdict": verdict})

    def test_a_forced_take_can_be_heard(self):
        self.made("fail")
        self.choose(force=True)
        self.assertEqual(self.gate(), {"playable": True, "eligible": False, "verdict": "fail"})

    def test_the_filter_off_lets_it_be_heard_and_on_again_does_not(self):
        self.profile(check="off")
        self.made()
        self.assertEqual(self.gate(), {"playable": True, "eligible": True, "verdict": "off"})
        self.profile(check="required")
        self.assertEqual(self.gate(), {"playable": False, "eligible": False, "verdict": "unchecked"})

    def test_a_take_the_filter_never_judges_has_no_verdict(self):
        self.assertEqual(orders.take_gate({"id": 1, "origin": "clip"}), {"playable": True, "eligible": True, "verdict": None})


class ChooseTests(GateBase):
    def test_an_unchecked_take_is_refused_and_nothing_is_queued(self):
        self.made(None)
        before = len(queue.list_entries())
        self.refused("order.choose_unchecked", self.choose)
        self.assertEqual(len(queue.list_entries()), before)

    def test_a_take_that_fails_or_could_not_be_judged_is_refused(self):
        for verdict in ("fail", "error"):
            with self.subTest(verdict):
                self.made(verdict)
                take = orders.get(self.p, "narrator")["attempts"][-1]["id"]
                error = self.refused("order.choose_failed", self.choose, take)
                self.assertEqual((error.params["verdict"], error.params["reasons"]),
                                 (verdict, {"fail": "wer", "error": "level"}[verdict]))

    def test_a_take_that_passes_is_chosen(self):
        self.made("pass")
        self.assertEqual(self.choose()["new"], 1)
        self.assertNotIn("forced", self.narrator())

    def test_a_take_made_with_the_filter_off_is_unchecked_once_it_is_on(self):
        self.made(None)
        orders.set_check(self.p, "narrator", 1, orders.check_record("off"))
        self.refused("order.choose_unchecked", self.choose)
        self.profile(check="off")
        self.assertEqual(self.choose()["new"], 1)
        self.assertNotIn("forced", self.narrator())

    def test_a_profile_with_the_filter_off_does_not_block(self):
        self.made("fail")
        self.profile(check="off")
        self.assertEqual(self.choose()["new"], 1)
        self.assertNotIn("forced", self.narrator())

    def test_force_records_that_it_was_forced_and_why(self):
        self.made("fail")
        result = self.choose(force=True)
        reason = {"code": "order.choose_failed", "params": {"attempt": 1, "verdict": "fail", "reasons": "wer"}}
        self.assertEqual((result["new"], result["forced"]), (1, reason))
        self.assertEqual((self.narrator()["forced"], self.narrator()["forcedReason"]), (True, reason))
        self.assertEqual([e["kind"] for e in result["entries"]], ["prints"])

    def test_force_on_a_take_that_passes_records_nothing(self):
        self.made("pass")
        self.assertNotIn("forced", self.choose(force=True))
        self.assertNotIn("forced", self.narrator())

    def test_force_does_not_skip_the_other_rules(self):
        self.made("fail")
        orders.mark(self.p, "narrator", 1, "discarded")
        self.refused("order.choose_discarded", self.choose, force=True)

    def test_force_on_the_chosen_take_again_changes_nothing(self):
        self.made("fail")
        self.choose(force=True)
        first = orders.get(self.p, "narrator")
        self.choose(force=True)  # the same reason: nothing new to record
        again = orders.get(self.p, "narrator")
        self.assertEqual((again["chosen"], again["chosenHistory"]), (first["chosen"], first["chosenHistory"]))
        self.assertEqual(again["attempts"][0], first["attempts"][0])

    def test_force_on_the_chosen_take_again_records_a_new_reason(self):
        self.made(None, count=2)
        self.choose(1, force=True)
        self.choose(2, force=True)
        orders.set_check(self.p, "narrator", 1, orders.check_record("fail", [{"code": "wer", "detail": ""}]))
        self.refused("order.undo_failed", queue.undo, self.p, "narrator")  # judged again: the old force is stale
        self.choose(1, force=True)
        self.choose(2, force=True)
        self.assertEqual(queue.undo(self.p, "narrator")["new"], 1)  # forced again with the reason it has now

    def test_the_refusal_words_the_verdict_as_order_show_does(self):
        self.made("fail")
        error = self.refused("order.choose_failed", self.choose)
        self.assertIn("verdict does not pass", error.message("en"))
        self.assertIn("veredicto no pasa", error.message("es"))

    def test_a_take_with_a_null_check_does_not_stop_the_queueing(self):
        self.made(None)
        orders.set_check(self.p, "narrator", 1, None)
        self.assertIsNotNone(queue.enqueue_check(self.p, "narrator", 1))

    def test_a_take_that_passes_later_drops_the_old_force(self):
        self.made("fail", count=2)
        self.choose(1, force=True)
        self.choose(2, force=True)
        orders.set_check(self.p, "narrator", 1, orders.check_record("pass"))
        self.choose(1)
        self.assertNotIn("forced", self.narrator())
        self.assertNotIn("forcedReason", self.narrator())

    def test_choosing_the_chosen_take_again_elects_nothing_and_is_not_refused(self):
        self.made("pass")
        self.choose()
        orders.set_check(self.p, "narrator", 1, orders.check_record("fail", [{"code": "wer", "detail": ""}]))
        self.assertEqual(self.choose()["old"], 1)

    def test_a_take_the_queue_did_not_make_is_not_gated(self):
        (self.root / "clips").mkdir()
        make_wav(self.root / "clips" / "a.wav", ms=4000)
        queue.submit_order(self.p, {"key": "human", "type": "voice", "locale": "es-ES",
                                    "clip": {"audio": "clips/a.wav", "text": "Hola."}})
        self.assertEqual(queue.choose(self.p, "human", 1)["new"], 1)

    def test_a_line_take_is_gated_too(self):
        self.made("pass")
        self.choose()
        orders.submit(self.p, self.line())
        queue.new_takes(self.p, "narrator/intro-01")
        os.environ["FAKE_VERIF_VERDICT"] = "fail"
        self.run_worker()
        with self.assertRaises(GvoiceError) as caught:
            queue.choose(self.p, "narrator/intro-01", 1)
        self.assertEqual(caught.exception.code, "order.choose_failed")


class UndoTests(GateBase):
    def two(self):
        self.made("pass", count=2)
        self.choose(1)
        self.choose(2)

    def test_undo_does_not_bring_back_a_take_that_no_longer_passes(self):
        self.two()
        orders.set_check(self.p, "narrator", 1, orders.check_record("fail", [{"code": "wer", "detail": ""}]))
        self.refused("order.undo_failed", queue.undo, self.p, "narrator")
        orders.set_check(self.p, "narrator", 1, orders.check_record("off"))
        self.refused("order.undo_unchecked", queue.undo, self.p, "narrator")
        orders.set_check(self.p, "narrator", 1, orders.check_record("pass"))
        self.assertEqual(queue.undo(self.p, "narrator")["new"], 1)

    def test_undo_to_a_take_chosen_with_the_filter_off(self):
        self.made(None, count=2)
        self.profile(check="off")
        self.choose(1)
        self.choose(2)
        self.profile(check="required")
        self.refused("order.undo_unchecked", queue.undo, self.p, "narrator")

    def test_undo_brings_back_a_forced_take_unless_its_verdict_changed(self):
        self.made(None, count=2)
        self.choose(1, force=True)
        self.choose(2, force=True)
        self.assertEqual(queue.undo(self.p, "narrator")["new"], 1)
        self.choose(2, force=True)
        orders.set_check(self.p, "narrator", 1, orders.check_record("fail", [{"code": "wer", "detail": ""}]))
        self.refused("order.undo_failed", queue.undo, self.p, "narrator")

    def test_undo_force_goes_back_and_records_why(self):
        self.two()
        orders.set_check(self.p, "narrator", 1, orders.check_record("fail", [{"code": "wer", "detail": ""}]))
        out = self.cli("undo", self.p, "narrator", code=1)
        self.assertIn("gvoice undo --force", out)
        self.assertEqual(self.chosen(), 2)
        self.assertIn("Chosen with --force", self.cli("undo", self.p, "narrator", "--force"))
        take = self.narrator()
        reason = {"code": "order.choose_failed", "params": {"attempt": 1, "verdict": "fail", "reasons": "wer"}}
        self.assertEqual((self.chosen(), take["forced"], take["forcedReason"]), (1, True, reason))

    def test_undo_to_nothing_is_not_gated(self):
        self.made(None)
        self.choose(force=True)
        self.assertIsNone(queue.undo(self.p, "narrator")["new"])


class CheckCommandTests(GateBase):
    def queued(self, *keys):
        return [(e["kind"], e["key"], e["take"]) for e in queue.check_takes(self.p, keys)]

    def test_takes_without_a_verdict_or_with_error_or_off_are_queued_once(self):
        self.made(None, count=5)
        for take, verdict in ((2, "pass"), (3, "fail"), (4, "error"), (5, "off")):
            orders.set_check(self.p, "narrator", take, orders.check_record(verdict))
        self.assertEqual(self.queued(), [("check", "narrator", n) for n in (1, 4, 5)])
        self.assertEqual(self.queued(), [])
        os.environ["FAKE_VERIF_VERDICT"] = "pass"
        self.run_worker()
        self.assertEqual([a["check"]["verdict"] for a in orders.get(self.p, "narrator")["attempts"]],
                         ["pass", "pass", "fail", "pass", "pass"])
        self.assertEqual(len(self.requests()), 3)

    def test_a_discarded_take_is_left_out_until_it_is_restored(self):
        self.made(None)
        orders.mark(self.p, "narrator", 1, "discarded")
        self.assertEqual(self.queued(), [])
        orders.mark(self.p, "narrator", 1, "new")
        self.assertEqual(self.queued("narrator"), [("check", "narrator", 1)])

    def test_with_the_filter_off_nothing_is_queued(self):
        self.made(None)
        orders.set_check(self.p, "narrator", 1, orders.check_record("error"))
        self.profile(check="off")
        self.assertEqual(self.queued(), [])
        self.assertIsNone(queue.enqueue_check(self.p, "narrator", 1))
        self.assertIn("check: off", self.cli("check", self.p))
        self.assertEqual(json.loads(self.cli("check", self.p, "--json")), {"check": "off", "entries": []})

    def test_keys_choose_the_orders_and_an_unknown_one_queues_nothing(self):
        self.made(None)
        orders.submit(self.p, self.voice(key="orc"))
        before = len(queue.list_entries())
        self.assertEqual(self.queued("orc"), [])
        self.cli("check", self.p, "narrator", "nobody", code=1)
        self.assertEqual(len(queue.list_entries()), before)
        self.assertIn("Queued 1", self.cli("check", self.p, "narrator"))

    def test_a_clip_take_is_not_queued(self):
        (self.root / "clips").mkdir()
        make_wav(self.root / "clips" / "a.wav", ms=4000)
        queue.submit_order(self.p, {"key": "human", "type": "voice", "locale": "es-ES",
                                    "clip": {"audio": "clips/a.wav", "text": "Hola."}})
        self.assertEqual(self.queued(), [])


class OrphanTests(GateBase):
    def test_a_verdict_stored_by_a_worker_that_died_is_not_judged_again(self):
        self.one_take()
        entry = queue.claim()  # running, and its worker is not there any more
        verdict = orders.check_record("fail", [{"code": "wer", "detail": ""}])
        orders.set_check(self.p, "narrator", 1, dict(verdict, queueEntry=entry["id"], enqueuedAt=entry["enqueuedAt"]))
        self.assertEqual(self.run_worker(), 1)
        self.assertEqual(self.requests(), [])
        self.assertEqual(self.narrator()["check"]["verdict"], "fail")
        self.assertEqual(self.entries(), [("voice", "done"), ("check", "done")])

    def test_the_worker_stamps_its_verdict_with_its_entry(self):
        self.made("error")
        entry = queue.list_entries()[1]
        check = self.narrator()["check"]
        self.assertEqual((check["queueEntry"], check["enqueuedAt"]), (entry["id"], entry["enqueuedAt"]))

    def test_an_orphan_requeued_check_still_judges_over_an_older_verdict(self):
        self.made("error")
        self.assertEqual(len(queue.check_takes(self.p)), 1)
        queue.claim()
        os.environ["FAKE_VERIF_VERDICT"] = "pass"
        self.run_worker()
        self.assertEqual(self.narrator()["check"]["verdict"], "pass")


class ShowTests(GateBase):
    def test_order_show_says_the_verdict_and_that_it_was_forced(self):
        self.made("fail", count=2)
        queue.enqueue_check(self.p, "narrator", 1)
        orders.set_check(self.p, "narrator", 2, orders.check_record(
            "pass", warnings=[{"code": "nisqa", "detail": "low"}]))
        self.choose(force=True)
        out = self.cli("order", "show", self.p, "narrator")
        for text in ("filter: does not pass", "filter reason: wer forced by fake_verif", "filter: passes",
                     "filter warning: nisqa low", "chosen with --force (filter then: does not pass)"):
            self.assertIn(text, out)

    def test_order_show_says_a_take_is_not_checked(self):
        self.made(None)
        self.assertIn("filter: not checked", self.cli("order", "show", self.p, "narrator"))

    def test_the_command_line_refuses_and_forces(self):
        self.made("fail")
        out = self.cli("choose", self.p, "narrator", "1", code=1)
        self.assertIn("does not pass the take filter", out)
        self.assertIsNone(self.chosen())
        out = self.cli("choose", self.p, "narrator", "1", "--force")
        self.assertIn("Chosen with --force", out)
        self.assertEqual(self.chosen(), 1)

    def test_texts_in_both_languages(self):
        for command in ("choose", "undo"):
            for code in ("unchecked", "failed"):
                for lang in ("es", "en"):
                    text = i18n.t(f"error.order.{command}_{code}", lang, attempt=1, verdict="fail", reasons="wer")
                    self.assertIn(f"gvoice {command} --force", text)


if __name__ == "__main__":
    unittest.main()
