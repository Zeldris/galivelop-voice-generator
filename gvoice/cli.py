"""Command line front end (`python3 -m gvoice`): a thin layer over the core modules.

Copiado de gimg@fa1076e (D7); adaptado a gvoice (D9, D10): sin perfiles, composición, medición ni servicio (F4-F5);
los pedidos son ``voice`` o ``line`` y se identifican por proyecto + clave.

Exit codes: 0 ok, 1 a `GvoiceError` or an unexpected error (the message goes to stderr), 2 usage error, 130
interrupted; ``take replay`` is 0 for the same audio, 1 for different audio and 2 for an error; ``status`` is 0 when the
interface runs and 1 when it does not. ``--json`` prints the data instead of text; ``--lang`` picks the language of the messages."""
from __future__ import annotations

import argparse
import contextlib
import dataclasses
import json
import os
import signal
import sys
import traceback
from pathlib import Path

from . import (__version__, audit_report, audit_run, bench, checks, ear_notes, effects, engine, fsutil, i18n,
               limits, listening, machine_lock, models, orders, pack, phonetics, projects, queue, replay, schema,
               script_store, server, sheet, status, timings, worker)
from .errors import GvoiceError

LANGS = ("es", "en")


def _prescan_lang(argv) -> str:
    probe = argparse.ArgumentParser(add_help=False)
    probe.add_argument("--lang", choices=LANGS)
    found, _rest = probe.parse_known_args(argv)
    return found.lang or i18n.default_lang()


def _build(lang: str) -> argparse.ArgumentParser:
    def t(key, **params):
        return i18n.t(key, lang, **params)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--lang", choices=LANGS, default=argparse.SUPPRESS, help=t("cli.help.lang"))
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help=t("cli.help.json"))

    parser = argparse.ArgumentParser(prog="gvoice", description=t("cli.description"), parents=[common])
    top = parser.add_subparsers(dest="cmd", metavar="<command>", required=True)

    def leaf(group, name, help_key, *args):
        p = group.add_parser(name, help=t(help_key), description=t(help_key), parents=[common])
        for flags, kwargs in args:
            kwargs = dict(kwargs)
            if "help" in kwargs:
                kwargs["help"] = t(kwargs["help"])
            p.add_argument(*flags, **kwargs)
        return p

    def group(parent, name, help_key):
        p = parent.add_parser(name, help=t(help_key), description=t(help_key), parents=[common])
        return p.add_subparsers(dest="sub", metavar="<command>", required=True)

    def arg(name, help_key, **kw):
        return ((name,), dict(help=help_key, **kw))

    def opt(name, help_key, **kw):
        return ((name,), dict(help=help_key, **kw))

    project = arg("project", "cli.arg.project")
    okey = arg("key", "cli.arg.key")
    attempt = arg("attempt", "cli.arg.attempt", type=int)

    g = group(top, "project", "cli.cmd.project")
    leaf(g, "add", "cli.cmd.project_add", arg("path", "cli.arg.path"))
    leaf(g, "remove", "cli.cmd.project_remove", project)
    leaf(g, "list", "cli.cmd.project_list")

    g = group(top, "order", "cli.cmd.order")
    leaf(g, "submit", "cli.cmd.order_submit", project, arg("file", "cli.arg.file"),
         opt("--count", "cli.arg.count", type=int, default=1))
    lst = leaf(g, "list", "cli.cmd.order_list", project, opt("--type", "cli.arg.type", choices=orders.TYPES))
    mutex = lst.add_mutually_exclusive_group()
    mutex.add_argument("--chosen", action="store_true", help=t("cli.arg.chosen"))
    mutex.add_argument("--unchosen", action="store_true", help=t("cli.arg.unchosen"))
    leaf(g, "show", "cli.cmd.order_show", project, okey)

    g = group(top, "voice", "cli.cmd.voice")
    leaf(g, "clone", "cli.cmd.voice_clone", project, okey, arg("clip", "cli.arg.clip"),
         opt("--text", "cli.arg.clip_text", required=True), opt("--locale", "cli.arg.clip_locale"),
         opt("--source", "cli.arg.clip_source"))
    leaf(g, "import-print", "cli.cmd.voice_import_print", project, okey, arg("spk", "cli.arg.spk"),
         opt("--model", "cli.arg.print_model", required=True, choices=schema.load_schema("common")["$defs"]["baseModel"]["enum"]),
         opt("--locale", "cli.arg.clip_locale"), opt("--source", "cli.arg.print_source"))

    g = group(top, "attempt", "cli.cmd.attempt")
    leaf(g, "new", "cli.cmd.attempt_new", project, okey,
         opt("--seed", "cli.arg.seed", type=int), opt("--count", "cli.arg.count", type=int, default=1))
    leaf(g, "mark", "cli.cmd.attempt_mark", project, okey, attempt,
         arg("state", "cli.arg.state", choices=orders.STATES))
    leaf(g, "note", "cli.cmd.attempt_note", project, okey, attempt, arg("text", "cli.arg.text"))

    g = group(top, "take", "cli.cmd.take")
    leaf(g, "replay", "cli.cmd.take_replay", project, okey, arg("take", "cli.arg.attempt", type=int))
    rate = leaf(g, "rate", "cli.cmd.take_rate", project, okey, arg("take", "cli.arg.attempt", type=int),
                opt("--yes", "cli.arg.rate_yes", action="append", default=[], metavar="ID"),
                opt("--no", "cli.arg.rate_no", action="append", default=[], metavar="ID"),
                opt("--clear", "cli.arg.rate_clear", action="append", default=[], metavar="ID"))
    note = rate.add_mutually_exclusive_group()
    note.add_argument("--note", metavar="TEXT", help=t("cli.arg.rate_note"))
    note.add_argument("--clear-note", action="store_true", help=t("cli.arg.rate_clear_note"))

    leaf(top, "choose", "cli.cmd.choose", project, okey, attempt,
         opt("--force", "cli.arg.force", action="store_true"))
    leaf(top, "check", "cli.cmd.check", project, arg("keys", "cli.arg.keys", nargs="*"))
    leaf(top, "undo", "cli.cmd.undo", project, okey,
         opt("--force", "cli.arg.undo_force", action="store_true"))

    tm = leaf(top, "timings", "cli.cmd.timings", arg("audio", "cli.arg.timings_audio"),
              opt("--language", "cli.arg.timings_language", required=True, metavar="es|en"),
              opt("--out", "cli.arg.timings_out"))
    said = tm.add_mutually_exclusive_group(required=True)
    said.add_argument("--text", help=t("cli.arg.timings_text"))
    said.add_argument("--text-file", help=t("cli.arg.timings_text_file"))
    leaf(top, "audit", "cli.cmd.audit", project, arg("language", "cli.arg.audit_language"),
         arg("audios", "cli.arg.audios", nargs="*"), opt("--final", "cli.arg.audit_final"))
    g = group(top, "ear", "cli.cmd.ear")
    leaf(g, "add", "cli.cmd.ear_add", project, okey, arg("verdict", "cli.arg.verdict", choices=ear_notes.VERDICTS),
         opt("--language", "cli.arg.ear_language", required=True, choices=ear_notes.LANGUAGES),
         opt("--at", "cli.arg.ear_at", type=float), opt("--rule", "cli.arg.ear_rule"),
         opt("--note", "cli.arg.ear_note", default=""))

    g = group(top, "queue", "cli.cmd.queue")
    leaf(g, "list", "cli.cmd.queue_list", opt("--state", "cli.arg.queue_state", choices=queue.STATES))
    leaf(g, "cancel", "cli.cmd.queue_cancel", arg("entry", "cli.arg.entry", type=int))

    g = group(top, "models", "cli.cmd.models")
    for name, help_key in (("list", "cli.cmd.models_list"), ("verify", "cli.cmd.models_verify"),
                           ("fetch", "cli.cmd.models_fetch")):
        leaf(g, name, help_key, opt("--engine", "cli.arg.engine", default="qwentts"),
             arg("ids", "cli.arg.model_ids", nargs="*"))

    leaf(top, "bench", "cli.cmd.bench", opt("--models", "cli.arg.bench_models"),
         opt("--devices", "cli.arg.bench_devices"), opt("--steps", "cli.arg.bench_steps"),
         opt("--seed", "cli.arg.bench_seed", type=int, default=bench.DEFAULT_SEED),
         opt("--out", "cli.arg.bench_out"))
    leaf(top, "ui", "cli.cmd.ui", opt("--port", "cli.arg.port", type=int, default=server.DEFAULT_PORT),
         opt("--host", "cli.arg.host", default="127.0.0.1"))
    leaf(top, "status", "cli.cmd.status")
    leaf(top, "work", "cli.cmd.work", opt("--once", "cli.arg.once", action="store_true"))
    g = group(top, "fx", "cli.cmd.fx")
    leaf(g, "apply", "cli.cmd.fx_apply", arg("chain", "cli.arg.fx_chain"), arg("src", "cli.arg.fx_src"),
         arg("dst", "cli.arg.fx_dst"))
    g = group(top, "pack", "cli.cmd.pack")
    leaf(g, "export", "cli.cmd.pack_export", project)
    leaf(g, "check", "cli.cmd.pack_check", arg("folder", "cli.arg.pack_folder"))
    leaf(top, "version", "cli.cmd.version")
    return parser


class _Out:
    def __init__(self, lang: str, as_json: bool):
        self.lang, self.as_json = lang, as_json

    def t(self, key, **params):
        return i18n.t(key, self.lang, **params)

    def data(self, value) -> None:
        print(json.dumps(value, ensure_ascii=False, indent=2))

    def line(self, key, **params) -> None:
        print(self.t(key, **params))

    def none(self, value):
        return self.t("cli.out.none") if value is None else value


def _read_order(source: str) -> dict:
    try:
        if source == "-":
            text = sys.stdin.read()
        else:
            with open(source, encoding="utf-8") as fh:
                text = fh.read()
        order = json.loads(text)
    except (OSError, ValueError) as exc:  # includes UnicodeDecodeError
        raise GvoiceError("cli.order_unreadable", path=source, reason=str(exc))
    sample = order.get("sample") if isinstance(order, dict) else None
    if isinstance(sample, dict) and isinstance(sample.get("audio"), str) and sample["audio"]:
        audio = os.path.expanduser(sample["audio"])
        if source != "-":
            # a relative audio path is relative to the order file, not to where gvoice was run
            audio = os.path.join(os.path.dirname(os.path.abspath(source)), audio)
        sample["audio"] = audio  # from stdin there is no file: a relative path stays as written
    return order


def _read_text(source: str) -> str:
    try:
        with open(source, encoding="utf-8") as fh:
            return fh.read().strip()
    except (OSError, ValueError) as exc:  # includes UnicodeDecodeError
        raise GvoiceError("cli.text_unreadable", path=source, reason=str(exc))


def _voice(args, out: _Out) -> None:
    """``voice clone``: a ``voice`` order from a clip (take 1); ``voice import-print``: from a speaker print alone
    (take 1, already chosen). The same path as ``order submit`` (schema included)."""
    if args.sub == "import-print":
        print_ = {"spk": orders.clip_relative(args.project, args.spk), "model": args.model}
        if args.source:
            print_["source"] = args.source
        order = {"key": args.key, "type": "voice", "print": print_}
        if args.locale:
            order["locale"] = args.locale
        record, entries = queue.submit_order(args.project, order)
        if out.as_json:
            _queued(out, entries, order=record, warnings=[])
        else:
            out.line("cli.out.voice_printed", order=record["key"], takes=len(record["attempts"]), spk=print_["spk"],
                     model=args.model)
        return
    clip = {"audio": orders.clip_relative(args.project, args.clip), "text": _read_text(args.text)}
    if args.source:
        clip["source"] = args.source
    order = {"key": args.key, "type": "voice", "clip": clip}
    if args.locale:
        order["locale"] = args.locale
    record, entries = queue.submit_order(args.project, order)
    if out.as_json:
        _queued(out, entries, order=record, warnings=[])
    else:
        out.line("cli.out.voice_cloned", order=record["key"], takes=len(record["attempts"]), audio=clip["audio"])


def _queued(out: _Out, entries: list, **extra) -> None:
    if out.as_json:
        out.data(dict(extra, entries=[queue.entry_view(e, out.lang) for e in entries]))
    else:
        out.line("cli.out.queued", count=len(entries), ids=", ".join(str(e["id"]) for e in entries) or "-")


def _sampling_text(s: dict) -> str:
    """One line with the effective sampling of a take (`greedy` only when true)."""
    sub = s["subTalker"]
    text = "temp %s, top-k %s, top-p %s, rep-pen %s; sub: temp %s, top-k %s, top-p %s" % (
        s["temperature"], s["topK"], s["topP"], s["repetitionPenalty"], sub["temperature"], sub["topK"], sub["topP"])
    return text + ", greedy" if s["greedy"] else text


def _show_checks(out: _Out, a: dict) -> None:
    """The metrics and the translated warnings of a take, and its last replay."""
    c = a.get("checks")
    if c and "error" in c:
        out.line("cli.out.attempt_checks_error", code=c["error"])
    elif c:
        out.line("cli.out.attempt_checks", metrics=", ".join("%s %s" % (k, c[k]) for k in checks.METRICS if k in c))
        for w in c.get("warnings", []):
            out.line("cli.out.attempt_warning", text=sheet.Warning(w["code"], w["params"]).message(out.lang))
    r = a.get("replay")
    if r:
        out.line("cli.out.attempt_replay", at=r["at"], device=out.none(r["device"]),
                 result=out.t("cli.out.replay_same_short" if r["same"] else "cli.out.replay_different_short"))


MARK_TEXTS = {"yes": "cli.out.listening_yes", "no": "cli.out.listening_no", None: "cli.out.listening_unheard"}


VERDICT_TEXTS = {"pass": "cli.out.verdict_pass", "fail": "cli.out.verdict_fail", "error": "cli.out.verdict_error",
                 "off": "cli.out.verdict_off", None: "cli.out.verdict_unchecked"}


def _verdict_text(out: _Out, verdict) -> str:
    """The text of a stored verdict; one this version does not know is shown as it is stored."""
    key = VERDICT_TEXTS.get(verdict) if verdict is None or isinstance(verdict, str) else None
    return out.t(key) if key else str(verdict)


def _show_filter(out: _Out, a: dict) -> None:
    """What the take filter said of a take (nothing for a take it never judges) and whether it was forced."""
    check = a.get("check")
    if check is None and "queueEntry" not in a:
        return
    check = check or {}
    out.line("cli.out.attempt_filter", verdict=_verdict_text(out, check.get("verdict")))
    for key, items in (("cli.out.attempt_filter_reason", check.get("reasons", ())),
                       ("cli.out.attempt_filter_warning", check.get("warnings", ()))):
        for item in items:
            out.line(key, code=item["code"], detail=item.get("detail", ""))
    if a.get("forced"):
        was = (a.get("forcedReason") or {}).get("params", {}).get("verdict")
        out.line("cli.out.attempt_forced", verdict=_verdict_text(out, was))


def _show_listening_summary(out: _Out, project: str, a: dict) -> None:
    found = listening.summary(project, a)
    if found:
        ids = out.t("cli.out.attempt_listening_ids", ids=", ".join(found["noIds"])) if found["noIds"] else ""
        out.line("cli.out.attempt_listening", yes=found["yes"], total=found["total"], no=found["no"], ids=ids)


def _rate(args, out: _Out) -> None:
    """`take rate`: change the listening sheet when options are given, then show it (or the saved confirmation)."""
    changes = bool(args.yes or args.no or args.clear or args.note is not None or args.clear_note)
    if changes:
        take = orders.rate(args.project, args.key, args.take, yes=args.yes, no=args.no, clear=args.clear,
                           note=args.note, clear_note=args.clear_note)
    else:
        order = orders.get(args.project, args.key)
        take = next((a for a in order["attempts"] if a["id"] == args.take), None)
        if take is None:
            raise GvoiceError("order.attempt_unknown", attempt=args.take, order=args.key)
    rows = listening.view(args.project, take, out.lang)
    card = take.get("listening") or {"marks": {}, "note": ""}
    if out.as_json:
        out.data({"take": take["id"], "criteria": rows, "note": card.get("note", ""), "at": card.get("at"),
                  "warnings": listening.warnings(args.project, take)})
        return
    if changes:
        out.line("cli.out.rated", id=take["id"])
    out.line("cli.out.listening_head", id=take["id"])
    for r in rows:
        out.line("cli.out.listening_criterion", id=r["id"], label=r["label"],
                 mark=out.t(MARK_TEXTS[r["mark"]]),
                 eliminatory=out.t("cli.out.listening_eliminatory") if r["eliminatory"] else "")
    if card.get("note"):
        out.line("cli.out.listening_note", note=card["note"])
    if card.get("at"):
        out.line("cli.out.listening_at", at=card["at"])


def _stale_view(project: str, record: dict) -> dict:
    """The record plus what is stale (D10): ``stale`` for a line, ``staleLines`` for a voice."""
    item = dict(record)
    if record["type"] == "line":
        item["stale"] = orders.is_stale(project, record["key"])
    else:
        item["staleLines"] = orders.stale_lines(project, record["key"])
    return item


def _stale_mark(out: _Out, stale: bool) -> str:
    return out.t("cli.out.stale_mark") if stale else ""


def _order(args, sub, out: _Out) -> None:
    if sub == "submit":
        record, entries = queue.submit_order(args.project, _read_order(args.file), args.count)
        warnings = record.pop("warnings", [])
        texts = [sheet.Warning(w["code"], w["params"]).message(out.lang) for w in warnings]
        if out.as_json:
            _queued(out, entries, order=record, warnings=[dict(w, message=m) for w, m in zip(warnings, texts)])
            return
        for text in texts:
            out.line("cli.out.warning", text=text)
        if orders.is_sample(record):  # nothing queued: the sample is take 1
            out.line("cli.out.sample_ready", order=record["key"])
        else:
            _queued(out, entries)
    elif sub == "list":
        chosen = True if args.chosen else False if args.unchosen else None
        found = [_stale_view(args.project, r) for r in orders.list_orders(args.project, args.type, chosen)]
        if out.as_json:
            out.data(found)
        elif not found:
            out.line("cli.out.order_none")
        for o in found if not out.as_json else ():
            out.line("cli.out.order_line", order=o["key"], type=o["type"], chosen=out.none(o["chosen"]),
                     attempts=len(o["attempts"]), stale=_stale_mark(out, o.get("stale", False)))
            if o["type"] == "voice" and o["staleLines"]:
                out.line("cli.out.stale_lines", lines=", ".join(o["staleLines"]))
    else:
        o = _stale_view(args.project, orders.get(args.project, args.key))
        if out.as_json:
            out.data(o)
            return
        out.line("cli.out.order_head", order=o["key"], type=o["type"])
        out.line("cli.out.order_seed", seed=out.none(o["seed"]))
        if orders.is_sample(o):
            out.line("cli.out.order_locale", locale=o["locale"])
            out.line("cli.out.order_sample", source=o["sample"]["source"], license=o["sample"]["license"])
            out.line("cli.out.order_sample_text", text=o["sample"]["text"])
        elif o["type"] == "voice":
            if "clip" in o:
                out.line("cli.out.order_test_text", text=o["clip"]["text"])
            elif "print" in o:  # print only: no test text and no instruction
                out.line("cli.out.order_print", spk=o["print"]["spk"], model=o["print"]["model"],
                         source=out.none(o["print"].get("source")))
            else:
                out.line("cli.out.order_test_text", text=o["testText"])
                out.line("cli.out.order_instruction", text=sheet.instruction(o["designSheet"], o.get("locale")))
        else:
            out.line("cli.out.order_voice", voice=o["voice"], reference=out.none(orders.reference(args.project,
                                                                                                  o["voice"])))
            out.line("cli.out.order_text", text=o["text"])
            if o.get("readAsSpanish"):
                out.line("cli.out.order_read_as_spanish")
        out.line("cli.out.order_chosen", chosen=out.none(o["chosen"]), stale=_stale_mark(out, o.get("stale", False)))
        if o["type"] == "voice" and o["staleLines"]:
            out.line("cli.out.stale_lines", lines=", ".join(o["staleLines"]))
        if not o["attempts"]:
            out.line("cli.out.attempts_none")
        for a in o["attempts"]:
            out.line("cli.out.attempt_line", id=a["id"], state=a["state"], seed=out.none(a["seed"]), audio=out.none(a.get("audio")))
            if o["type"] == "line":
                out.line("cli.out.attempt_reference", reference=a["reference"])
                if a.get("readAsSpanish"):
                    out.line("cli.out.attempt_read_as_spanish")
            else:
                out.line("cli.out.attempt_prints", models=", ".join(a.get("prints") or {}) or out.t("cli.out.none"))
            if a.get("sampling"):
                out.line("cli.out.attempt_sampling", sampling=_sampling_text(a["sampling"]))
            _show_checks(out, a)
            _show_filter(out, a)
            _show_listening_summary(out, args.project, a)
            if a.get("note"):
                out.line("cli.out.attempt_note", note=a["note"])


def _attempt(args, sub, out: _Out) -> None:
    if sub == "new":
        _queued(out, queue.new_takes(args.project, args.key, args.count, seed=args.seed))
    elif sub == "mark":
        item = orders.mark(args.project, args.key, args.attempt, args.state)
        out.data(item) if out.as_json else out.line("cli.out.marked", id=item["id"], state=item["state"])
    else:
        item = orders.note(args.project, args.key, args.attempt, args.text)
        out.data(item) if out.as_json else out.line("cli.out.noted", id=item["id"])


def _choose_undo(args, out: _Out) -> None:
    if args.cmd == "choose":
        result = queue.choose(args.project, args.key, args.attempt, force=args.force)
    else:
        result = queue.undo(args.project, args.key, force=args.force)
    if out.as_json:
        out.data(dict(result, entries=[queue.entry_view(e, out.lang) for e in result["entries"]]))
        return
    out.line("cli.out.chosen" if args.cmd == "choose" else "cli.out.undone",
             new=out.none(result["new"]), old=out.none(result["old"]))
    if result.get("forced"):
        out.line("cli.out.forced", reason=queue.error_text(result["forced"], out.lang))
    for w in result.get("warnings", []):
        out.line("cli.out.warning_chosen", text=sheet.Warning(w["code"], w["params"]).message(out.lang))
    if result["entries"]:
        _queued(out, result["entries"])


def _check(args, out: _Out) -> None:
    """``check``: queue the take filter for the takes that still need it."""
    entries = queue.check_takes(args.project, args.keys)
    off = limits.load_machine().get("check") == "off"
    if off and not out.as_json:
        out.line("cli.out.check_off")
        return
    _queued(out, entries, check="off" if off else "required")


def _audit(args, out: _Out) -> int:
    """``audit``: hear the finished audio and report where it differs from its script. Warnings do not fail it."""
    def waiting():
        print(out.t("cli.out.audit_waiting"), file=sys.stderr)

    try:
        with _cancel_on_signals() as cancelled:
            chunks = audit_run.run(args.project, args.language, args.audios, args.final, cancelled, waiting)
    except (engine.Cancelled, machine_lock.WaitCancelled):
        return 130
    except engine.EngineError as exc:
        print(queue.error_text(worker._error_for(exc), out.lang), file=sys.stderr)
        return 1
    text = audit_report.render(chunks, out.lang)
    path = audit_run.save(args.project, args.language, text)
    if out.as_json:
        out.data({"report": str(path), "chunks": [dataclasses.asdict(c) for c in chunks]})
    else:
        print(text)
        out.line("cli.out.audit_saved", path=path)
    return 0


def _timings(args, out: _Out) -> int:
    """``timings``: write when each word and sound of an audio is said, next to it."""
    def waiting():
        print(out.t("cli.out.timings_waiting"), file=sys.stderr)

    text = args.text if args.text is not None else _read_text(args.text_file)
    target = Path(args.out).expanduser() if args.out else timings.default_out(args.audio)
    if target.resolve() == Path(args.audio).expanduser().resolve():
        raise GvoiceError("timings.out_is_audio", path=str(target))
    try:
        with _cancel_on_signals() as cancelled:
            document = timings.run(args.audio, args.language, text, cancelled, waiting)
    except (engine.Cancelled, machine_lock.WaitCancelled):
        return 130
    except engine.EngineError as exc:
        print(queue.error_text(worker._error_for(exc), out.lang), file=sys.stderr)
        return 1
    try:
        fsutil.write_bytes(target, timings.dumps(document))
    except OSError as exc:
        raise GvoiceError("timings.out_unwritable", path=str(target), reason=str(exc))
    if out.as_json:
        out.data(document)
    else:
        out.line("cli.out.timings_saved", path=target, words=len(document["words"]))
    return 0


def _ear_add(args, out: _Out) -> None:
    """``ear add``: note what the person heard in one audio of the audit."""
    stored = script_store.load(args.project).get(args.language, {})
    key = audit_run.script_key(stored, args.key)
    if key is None:
        raise GvoiceError("ear_notes.unknown_chunk", chunk=args.key, language=args.language)
    if args.rule is not None:
        known = [r["id"] for r in phonetics.load_rules(args.language, strict=True).rules]
        if args.rule not in known:
            raise GvoiceError("ear_notes.unknown_rule", rule=args.rule, known=", ".join(known))
    item = ear_notes.add(args.project, key, args.verdict, language=args.language, at_s=args.at, rule=args.rule,
                         note=args.note)
    if out.as_json:
        out.data(dict(item, key=key))
    else:
        out.line("cli.out.ear_added", chunk=key, verdict=args.verdict, path=ear_notes.notes_path(args.project))


def _queue(args, sub, out: _Out) -> None:
    if sub == "list":
        entries = queue.list_entries(None if args.state is None else [args.state])
        if out.as_json:
            out.data([queue.entry_view(e, out.lang) for e in entries])
        elif not entries:
            out.line("cli.out.queue_none")
        for e in entries if not out.as_json else ():
            out.line("cli.out.queue_line", id=e["id"], state=e["state"], kind=e["kind"], project=e["project"],
                     order=e["key"], detail=out.t("cli.out.queue_take", take=e["take"]) if e["kind"] in ("prints", "check")
                     else out.t("cli.out.queue_seed", seed=e["seed"]))
            text = queue.error_text(e, out.lang)
            if text:
                out.line("cli.out.queue_error", error=text)
    else:
        entry = queue.cancel(args.entry)
        if out.as_json:
            out.data(queue.entry_view(entry, out.lang))
        elif entry["state"] == "running":
            out.line("cli.out.cancel_requested", id=entry["id"])
        else:
            out.line("cli.out.cancelled", id=entry["id"])


_MODEL_STATES = {"missing": "cli.out.state_missing", "bad_size": "cli.out.state_bad_size",
                 "bad_sha256": "cli.out.state_bad_sha256", "ok": "cli.out.state_ok",
                 "unchecked": "cli.out.state_unchecked"}


def _models(args, sub, out: _Out) -> int:
    catalog = models.load(args.engine)
    if sub == "fetch":
        def progress(model_id, done, total):
            if not out.as_json and done in (0, total):
                print(out.t("cli.out.models_progress", id=model_id, done=done, total=total), file=sys.stderr)
        result = models.fetch(catalog, args.ids, progress)
        if out.as_json:
            out.data(result)
        for item in result if not out.as_json else ():
            out.line("cli.out.models_downloaded" if item["action"] == "downloaded" else "cli.out.models_present",
                     id=item["id"], path=item["path"])
        return 0
    found = models.status(catalog, args.ids, check_hash=sub == "verify")
    if out.as_json:
        out.data(found)
    elif not found:
        out.line("cli.out.models_none")
    for item in found if not out.as_json else ():
        out.line("cli.out.models_line", id=item["id"], use=item["use"], state=out.t(_MODEL_STATES[item["state"]]),
                 path=item["path"])
    return 1 if sub == "verify" and any(i["state"] != models.OK for i in found) else 0


def _bench(args, out: _Out) -> int:
    machine = limits.load_machine()
    chosen = machine.get("models") or {}
    produce = chosen.get("produce") or []
    produce = [produce] if isinstance(produce, str) else produce
    steps = bench.split_list(args.steps, bench.STEPS)
    unknown = [s for s in steps if s not in bench.STEPS]
    if unknown:
        raise GvoiceError("bench.bad_steps", steps=", ".join(unknown), allowed=", ".join(bench.STEPS))
    model_ids = bench.split_list(args.models, produce)
    devices = bench.split_list(args.devices, [(machine.get("engine") or {}).get("device") or "cpu"])
    uses_models = bool(set(steps) & {"print", "produce"})
    required = [("--steps", steps), ("--devices", devices)] + ([("--models", model_ids)] if uses_models else [])
    for option, value in required:
        if not value:
            raise GvoiceError("bench.empty_list", option=option)
    if args.models is not None and not uses_models:
        print(out.t("bench.models_ignored", steps=", ".join(steps)), file=sys.stderr)
    target = Path(args.out).expanduser().resolve() if args.out else bench.default_out().resolve()
    doc = bench.run(engine.get_engine(), machine, model_ids, devices, steps, args.seed, target, out.lang)
    if out.as_json:
        out.data(doc)
    else:
        print(bench.render(doc, out.lang))
        out.line("bench.done", out=doc["out"])
    return 130 if doc["cancelled"] else 0 if doc["ok"] else 1


def _pack(args, sub, out: _Out) -> int:
    if sub == "export":
        result = pack.export(args.project)
        result["warnings"] = [dict(w, message=pack.message(w, out.lang)) for w in result["warnings"]]
        if out.as_json:
            out.data(result)
            return 0
        out.line("cli.out.pack_exported", dir=result["dir"], voices=len(result["voices"]),
                 lines=len(result["lines"]), effects=len(result["effects"]))
        for item in result["warnings"]:
            out.line("cli.out.pack_warning", text=item["message"])
        return 0
    result = pack.check(args.folder)
    result["problems"] = [dict(p, message=pack.message(p, out.lang)) for p in result["problems"]]
    if out.as_json:
        out.data(result)
    elif result["valid"]:
        out.line("cli.out.pack_valid")
    for item in result["problems"] if not out.as_json else ():
        print(item["message"], file=sys.stderr)
    return 0 if result["valid"] else 1


def _run(args, out: _Out) -> int:
    cmd, sub = args.cmd, getattr(args, "sub", None)
    if cmd == "version":
        print(__version__)
    elif cmd == "project":
        if sub == "add":
            name = projects.add(args.path)
            out.data({"name": name}) if out.as_json else out.line("cli.out.project_added", name=name)
        elif sub == "remove":
            projects.remove(args.project)
            out.data({"removed": args.project}) if out.as_json else out.line(
                "cli.out.project_removed", name=args.project)
        else:
            found = projects.list_projects()
            if out.as_json:
                out.data([{"name": n, "root": v["root"]} for n, v in found.items()])
            elif not found:
                out.line("cli.out.project_none")
            for n, v in found.items() if not out.as_json else ():
                out.line("cli.out.project_line", name=n, root=v["root"])
    elif cmd == "order":
        _order(args, sub, out)
    elif cmd == "voice":
        _voice(args, out)
    elif cmd == "attempt":
        _attempt(args, sub, out)
    elif cmd in ("choose", "undo"):
        _choose_undo(args, out)
    elif cmd == "check":
        _check(args, out)
    elif cmd == "take" and sub == "rate":
        _rate(args, out)
    elif cmd == "take":
        try:
            with _cancel_on_signals() as cancelled:
                found = replay.replay(args.project, args.key, args.take, lang=out.lang, should_cancel=cancelled,
                                      on_wait=lambda: print(i18n.t("replay.waiting_lock", out.lang), file=sys.stderr))
        except Exception as exc:  # 1 means "different audio" here, so an error is 2 (engine failures included)
            if not isinstance(exc, GvoiceError) and os.environ.get("GVOICE_DEBUG") == "1":
                traceback.print_exc()  # a foreseen error carries no trace, as in `main`
            print(queue.error_text(worker._error_for(exc), out.lang), file=sys.stderr)
            return 2
        if out.as_json:
            out.data(found)
        else:
            out.line("cli.out.replay_same" if found["same"] else "cli.out.replay_different", id=args.take, **found)
        return 0 if found["same"] else 1
    elif cmd == "audit":
        return _audit(args, out)
    elif cmd == "timings":
        return _timings(args, out)
    elif cmd == "ear":
        _ear_add(args, out)
    elif cmd == "queue":
        _queue(args, sub, out)
    elif cmd == "models":
        return _models(args, sub, out)
    elif cmd == "bench":
        return _bench(args, out)
    elif cmd == "fx":
        chain = effects.load_chain(args.chain)
        filters = effects.apply(chain, args.src, args.dst, folder=effects.chain_path(args.chain).parent)
        if out.as_json:
            out.data({"chain": chain["name"], "filter": filters, "output": args.dst})
        else:
            out.line("cli.out.fx_applied", dst=args.dst, name=chain["name"])
    elif cmd == "ui":
        return server.serve(args.port, args.host, out.lang)
    elif cmd == "status":
        return _status(out)
    elif cmd == "pack":
        return _pack(args, sub, out)
    elif cmd == "work":
        handled = worker.run(once=args.once, lang=out.lang)
        out.data({"processed": handled}) if out.as_json else out.line("cli.out.processed", count=handled)
    return 0


def _status(out: _Out) -> int:
    report = status.collect()
    job, model = report["job"], report["model"]
    if out.as_json:
        out.data(report)
    else:
        if report["running"]:
            out.line("cli.out.status_running", url=out.none(report["url"]), pid=report["pid"],
                     since=out.none(report["startedAt"]))
        else:
            out.line("cli.out.status_stopped")
        out.line("cli.out.status_worker_on" if report["worker"] else "cli.out.status_worker_off")
        if job:
            out.line("cli.out.status_job", id=job["id"], kind=job["kind"], project=job["project"], order=job["order"],
                     since=out.none(job["since"]), model=out.none(model and model["name"]))
    return 0 if report["running"] else 1


@contextlib.contextmanager
def _cancel_on_signals():
    """While the block runs, SIGINT, SIGTERM and SIGHUP only set a flag, so what is running ends through its own
    cleanup; yields the ``should_cancel`` that reads it. A signal the caller ignores (``nohup``) stays ignored."""
    flag, old = [], {}
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        if signal.getsignal(sig) == signal.SIG_IGN:
            continue
        try:
            old[sig] = signal.signal(sig, lambda *_: flag.append(True))
        except ValueError:  # not the main thread: the caller owns the signals
            break
    try:
        yield lambda: bool(flag)
    finally:
        for sig, previous in old.items():
            signal.signal(sig, signal.SIG_DFL if previous is None else previous)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    lang = _prescan_lang(argv)
    parser = _build(lang)
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # argparse: usage errors exit 2, --help exits 0
        return exc.code if isinstance(exc.code, int) else 2
    lang = getattr(args, "lang", None) or lang
    out = _Out(lang, getattr(args, "json", False))
    try:
        return _run(args, out)
    except GvoiceError as exc:
        print(exc.message(lang), file=sys.stderr)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        if os.environ.get("GVOICE_DEBUG") == "1":
            traceback.print_exc()
        print(i18n.t("cli.unexpected", lang, message="%s: %s" % (type(exc).__name__, exc)), file=sys.stderr)
    return 1
