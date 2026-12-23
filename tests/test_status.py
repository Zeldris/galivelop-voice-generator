"""`gvoice status` (P-k4f7q6): the ``gvoice.status/1`` report, its exit code and that it is a pure read."""
import fcntl
import json
import os
import unittest

from grun import machine_lock, registry

from gvoice import __version__, paths, queue, server, status
from tests.test_cli import PROJECT, CliBase

KEYS = {"schema", "running", "pid", "url", "port", "startedAt", "version", "worker", "model", "job"}


class StatusTests(CliBase):
    def report(self, code):
        got, out, err = self.run_cli("--json", "status")
        self.assertEqual((got, err), (code, ""))
        data = json.loads(out)
        self.assertEqual(set(data), KEYS)
        self.assertEqual(data["schema"], "gvoice.status/1")
        return data

    def data_dir(self):
        return str(self.tmp / "data")

    def hold_worker_lock(self):
        path = queue.worker_lock_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(path), os.O_RDWR | os.O_CREAT, 0o600)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)

    def running_entry(self, file="voice.json", **fields):
        """The project with an order whose first entry the queue file says is running."""
        if not (self.tmp / "cfg" / "projects.json").exists():
            self.run_cli("project", "add", str(self.root))
        code, _out, err = self.run_cli("order", "submit", PROJECT, str(self.tmp / file))
        self.assertEqual(code, 0, err)
        path = queue.queue_path()
        stored = json.loads(path.read_text())
        entry = stored["entries"][-1]
        entry.update(dict({"state": "running", "startedAt": "2026-12-23T10:00:00Z"}, **fields))
        path.write_text(json.dumps(stored))
        return entry

    def test_nothing_running_says_so_with_exit_1_and_creates_nothing(self):
        data = self.report(1)
        self.assertEqual((data["running"], data["worker"]), (False, False))
        for key in ("pid", "url", "port", "startedAt", "version", "model", "job"):
            self.assertIsNone(data[key], key)
        self.assertFalse((self.tmp / "data").exists())
        self.assertFalse((self.tmp / "state").exists())

    def test_a_running_server_is_reported_with_exit_0(self):
        srv = server.make_server(0)
        self.addCleanup(srv.server_close)
        with registry.registered("gvoice", "server", port=srv.port, data=self.data_dir()):
            data = self.report(0)
        self.assertEqual((data["running"], data["pid"], data["port"]), (True, os.getpid(), srv.port))
        self.assertEqual(data["url"], "http://127.0.0.1:%d" % srv.port)
        self.assertEqual(data["version"], __version__)
        self.assertRegex(data["startedAt"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual((data["worker"], data["model"], data["job"]), (False, None, None))

    def test_the_url_of_an_ipv6_server_has_its_address(self):
        try:
            srv = server.make_server(0, "::1")
        except OSError:
            self.skipTest("no IPv6 here")
        self.addCleanup(srv.server_close)
        with registry.registered("gvoice", "server", port=srv.port, data=self.data_dir()):
            self.assertEqual(self.report(0)["url"], "http://[::1]:%d" % srv.port)

    def test_a_dead_record_another_role_and_another_data_folder_are_not_the_service(self):
        with registry.registered("gvoice", "worker", data=self.data_dir()):
            self.assertFalse(self.report(1)["running"])
        with registry.registered("gvoice", "server", port=9, data=str(self.tmp / "other")):
            self.assertFalse(self.report(1)["running"])
        with registry.registered("gvoice", "server", port=9, data=self.data_dir()):
            path = next(registry.apps_dir().glob("gvoice-*.json"))
            record = json.loads(path.read_text())
            path.write_text(json.dumps(dict(record, pidStart=1)))  # the pid was reused
            self.assertFalse(self.report(1)["running"])

    def test_the_job_and_its_model_while_it_holds_the_machine(self):
        entry = self.running_entry()
        self.hold_worker_lock()
        with machine_lock.hold(app="gvoice", entry=entry["id"]):
            data = self.report(1)
        self.assertTrue(data["worker"])
        self.assertEqual(data["job"], {"id": entry["id"], "kind": "voice", "project": PROJECT, "order": entry["key"],
                                       "since": "2026-12-23T10:00:00Z", "progress": None})
        self.assertEqual(data["model"], {"name": "1.7b-voicedesign", "memoryBytes": None})

    def test_no_model_while_the_job_waits_for_the_machine(self):
        entry = self.running_entry()
        self.hold_worker_lock()
        data = self.report(1)
        self.assertEqual((data["job"]["id"], data["model"]), (entry["id"], None))
        with machine_lock.hold(app="gvig", entry=entry["id"]):
            self.assertIsNone(self.report(1)["model"])

    def test_no_model_for_the_take_filter(self):
        entry = self.running_entry(kind="check", take=1)
        self.hold_worker_lock()
        with machine_lock.hold(app="gvoice", entry=entry["id"]):
            data = self.report(1)
        self.assertEqual((data["job"]["kind"], data["model"]), ("check", None))

    def test_a_running_entry_of_a_dead_worker_is_no_job_and_stays_as_it_was(self):
        self.running_entry()
        before = queue.queue_path().read_bytes()
        data = self.report(1)
        self.assertEqual((data["worker"], data["job"]), (False, None))
        self.assertEqual(queue.queue_path().read_bytes(), before)

    def test_a_broken_queue_file_does_not_break_the_report(self):
        self.hold_worker_lock()
        for text in ("{", "[]", '{"entries": 3}', '{"entries": [1, {"state": "running"}]}'):
            queue.queue_path().write_text(text)
            data = self.report(1)
            self.assertEqual((data["worker"], data["job"], data["model"]), (True, None, None), text)

    def test_a_model_that_cannot_be_known_is_null(self):
        entry = self.running_entry(kind="line", project="gone")
        self.hold_worker_lock()
        with machine_lock.hold(app="gvoice", entry=entry["id"]):
            self.assertIsNone(self.report(1)["model"])

    def test_text_in_both_languages(self):
        code, out, _err = self.run_cli("status")
        self.assertEqual((code, out.splitlines()[0]), (1, "gvoice is not running."))
        code, out, _err = self.run_cli("--lang", "es", "status")
        self.assertEqual((code, out.splitlines()[0]), (1, "gvoice no está en marcha."))
        entry = self.running_entry()
        self.hold_worker_lock()
        with registry.registered("gvoice", "server", port=9, data=self.data_dir()), \
                machine_lock.hold(app="gvoice", entry=entry["id"]):
            code, out, err = self.run_cli("status")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("http://127.0.0.1:9 ", out)
        self.assertIn("1.7b-voicedesign", out)
        self.assertIn(entry["key"], out)

    def test_collect_survives_a_data_folder_that_cannot_be_resolved(self):
        from unittest import mock
        with mock.patch.object(paths, "data_dir", side_effect=RuntimeError("no home")):
            self.assertFalse(status.collect()["running"])


if __name__ == "__main__":
    unittest.main()
