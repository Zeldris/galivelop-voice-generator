"""The voice pack of a project (D13): export it to the project's ``delivery.dir`` and check an exported one.

Layout: ``pack.json``, ``voices/<key>/`` (``voice.json``, ``reference.wav``, ``reference.txt``,
``prints/<model>.spk|.rvq``), ``effects/<name>.json`` with their impulse responses, and ``lines/<key>.wav`` (dry: no
effects applied). ``files`` of ``pack.json`` lists what the exporter wrote: it never deletes or overwrites anything
else. The same input gives the same bytes (no timestamps, sorted keys).

An effect chain named by the project is ``<project>/effects/<name>.json``, else the generator's preset of that name.

Public API: `export`, `check`."""
from __future__ import annotations

import os
import secrets
import shutil
import wave
from pathlib import Path, PurePosixPath

from grun import fsutil

from . import effects, fsutil as gvoice_fsutil, i18n, models, orders, paths, projects, schema, sheet
from .errors import GvoiceError, PathError

FORMAT_VERSION = 1
ENGINE = "qwentts"
PACK_FILE = "pack.json"
CHAIN_DIR = "effects"  # in the project and in the pack


def warning(code: str, **params) -> dict:
    return {"code": "pack." + code, "params": params}


def message(item: dict, lang: str | None = None) -> str:
    """Text of a warning of `export` or a problem of `check`."""
    return i18n.t(item["code"], lang, **item["params"])


# --- what goes in ---------------------------------------------------------------------------------------------------

def _chosen(order: dict) -> dict:
    return next(a for a in order["attempts"] if a["id"] == order["chosen"])


def _left_out(order: dict, take: dict):
    """The warning that keeps a chosen voice out of the pack, or ``None``."""
    key = order["key"]
    if take.get("origin") == "print":  # no audio: there is no reference to deliver
        return warning("voice_print_only", voice=key)
    if not orders.take_gate(take)["playable"]:
        return warning("voice_blocked", voice=key)
    if take.get("origin") == "clip":  # a clip declares no licence, and voice.json needs one
        return warning("voice_clip", voice=key)
    if orders.is_sample(order) and take.get("sha256") != order["sample"]["sha256"]:
        # the order keeps the source and licence of the last sample only
        return warning("voice_sample_source", voice=key)
    return None


def _source(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise GvoiceError("pack.source_missing", path=str(path), reason=exc.strerror or str(exc))


def _voice_files(project: str, order: dict, effect, warnings: list) -> tuple:
    """``({path in the voice folder: bytes}, voice.json document, devices)`` of one voice."""
    key, take = order["key"], _chosen(order)
    wanted = projects.get(project)["config"]["printModels"]
    files = {"reference.wav": _source(orders.attempt_audio(project, key, take)),
             "reference.txt": take["text"].encode("utf-8")}
    prints, missing, devices = {}, [], set()
    for model in wanted:
        spk, rvq = orders.print_paths(project, key, take, model)
        if not (spk.is_file() and rvq.is_file()):
            missing.append(model)
            continue
        device = take.get("prints", {}).get(model, {}).get("device") or take.get("device")
        entry = {"spk": "prints/%s.spk" % model, "rvq": "prints/%s.rvq" % model}
        if device:
            entry["device"] = device
            devices.add(device)
        prints[model] = entry
        files[entry["spk"]], files[entry["rvq"]] = _source(spk), _source(rvq)
    if not prints:
        raise GvoiceError("pack.no_prints", voice=key, models=", ".join(wanted))
    if missing:
        warnings.append(warning("voice_missing_prints", voice=key, models=", ".join(missing)))
    doc = {"key": key, "reference": {"audio": "reference.wav", "text": "reference.txt"}, "prints": prints}
    locale = take.get("locale") or order.get("locale")
    if locale:
        doc["locale"] = locale
    if effect:
        doc["effects"] = effect
    if orders.is_sample(order):
        doc["source"], doc["license"] = order["sample"]["source"], order["sample"]["license"]
    else:
        # the sheet may have changed since the take: its instruction says which one it was made with
        made_with = take.get("instruction")
        if made_with is None or made_with == sheet.instruction(order["designSheet"], take.get("locale")):
            doc["designSheet"] = order["designSheet"]
        else:
            warnings.append(warning("voice_sheet_changed", voice=key))
        doc["testText"] = take["text"]
        for name in ("seed", "device", "sampling"):
            if take.get(name) is not None:
                doc[name] = take[name]
        if take.get("device"):
            devices.add(take["device"])
    errors = schema.validate(doc, schema.load_schema("voice"))
    if errors:
        raise GvoiceError("pack.voice_invalid", voice=key, errors=errors)
    return files, doc, devices


def _chain_files(root: Path, name: str) -> dict:
    """``{path in the pack: bytes or JSON document}`` of effect chain `name` and its impulse responses."""
    rel = "%s/%s.json" % (CHAIN_DIR, name)
    own = paths.inside(root, rel)
    preset = effects.PRESETS / (name + ".json")
    if own.is_file():
        source, folder = own, paths.inside(root, CHAIN_DIR)
    elif preset.is_file():
        source, folder = preset, effects.PRESETS
    else:
        raise GvoiceError("pack.effects_missing", name=name, path=rel)
    chain = effects.load_chain(str(source))
    effects.validate(chain)
    found = {rel: chain}
    for step in chain["steps"]:
        impulse = step.get("impulse")
        if impulse:
            if impulse.endswith(".json"):
                raise GvoiceError("pack.impulse_conflict", path=impulse)
            # "./a.wav" is the file "a.wav": the manifest has to name it as the folder does
            packed = PurePosixPath(CHAIN_DIR, impulse).as_posix()
            found[packed] = _source(effects.impulse(folder, impulse)[0])
    return found


def _collect(project: str) -> tuple:
    """``({path in the pack: bytes or JSON document}, result)`` of what the project's pack holds now."""
    entry = projects.get(project)
    root, config = Path(entry["root"]).resolve(), entry["config"]
    files, warnings, devices = {}, [], set()
    voices, chains, left_out = [], [], set()
    for order in orders.list_orders(project, type="voice", chosen=True):
        key = order["key"]
        reason = _left_out(order, _chosen(order))
        if reason:
            warnings.append(reason)
            left_out.add(key)
            continue
        effect = config["voices"].get(key, {}).get("effects")
        own, doc, found = _voice_files(project, order, effect, warnings)
        devices |= found
        voices.append(key)
        folder = "voices/%s/" % key
        files.update({folder + name: data for name, data in own.items()})
        files[folder + "voice.json"] = doc
        if effect and effect not in chains:
            chains.append(effect)
    for name in sorted(chains):
        for rel, data in _chain_files(root, name).items():
            if files.get(rel, data) != data:
                raise GvoiceError("pack.impulse_conflict", path=rel)
            files[rel] = data
    lines = {}
    for order in orders.list_orders(project, type="line", chosen=True):
        key, voice, take = order["key"], order["voice"], _chosen(order)
        if orders.is_stale(project, key):
            warnings.append(warning("line_stale", line=key, voice=voice))
        elif voice in left_out:
            warnings.append(warning("line_voice_left_out", line=key, voice=voice))
        elif not orders.take_gate(take)["playable"]:
            warnings.append(warning("line_blocked", line=key))
        else:
            rel = "lines/%s.wav" % key
            files[rel] = _source(orders.attempt_audio(project, key, take))
            lines[key] = {"audio": rel, "voice": voice, "text": take["text"]}
            if take.get("locale"):
                lines[key]["locale"] = take["locale"]
            if take.get("device"):
                devices.add(take["device"])
    if not voices:
        raise GvoiceError("pack.empty", project=project,
                          warnings="".join("\n" + message(w) for w in warnings))
    catalog = models.load(ENGINE)
    hashes = {m["id"]: m["sha256"] for m in catalog["models"]}
    codec = next(m for m in catalog["models"] if m["use"] == "codec")
    manifest = {"formatVersion": FORMAT_VERSION, "engine": {"commit": catalog["commit"]},
                "codec": {"id": codec["id"], "sha256": codec["sha256"]},
                "models": [{"id": m, "sha256": hashes[m]} for m in sorted(set(config["printModels"]))],
                "voices": sorted(voices), "lines": lines, "files": sorted(files)}
    if len(devices) == 1:
        manifest["device"] = devices.pop()
    errors = schema.validate(manifest, schema.load_schema("pack"))
    if errors:
        raise GvoiceError("pack.manifest_invalid", errors=errors)
    files[PACK_FILE] = manifest
    result = {"voices": sorted(voices), "lines": sorted(lines), "effects": sorted(chains), "warnings": warnings}
    return files, result


# --- the delivery folder ----------------------------------------------------------------------------------------------

def _tree(folder: Path) -> tuple:
    """``(files and symlinks, directories)`` under `folder` as relative POSIX paths; no link is followed."""
    found, dirs = [], []
    for base, subdirs, names in os.walk(folder):
        for name in subdirs + names:
            path = Path(base) / name
            rel = path.relative_to(folder).as_posix()
            (dirs if path.is_dir() and not path.is_symlink() else found).append(rel)
    return sorted(found), sorted(dirs)


def _manifest(folder: Path):
    """The ``pack.json`` of `folder` if it is a valid one (a real file, not a link), else ``None``."""
    path = folder / PACK_FILE
    if path.is_symlink() or not path.is_file():
        return None
    try:
        data = fsutil.read_json(path)
    except (OSError, ValueError):
        return None
    return None if schema.validate(data, schema.load_schema("pack")) else data


def _own_files(target: Path) -> set:
    """The files of the pack now in `target` (empty if there is none); raises if anything there is not the
    exporter's: swapping the folder would delete it."""
    if not os.path.lexists(target):
        return set()
    if not target.is_dir():
        raise GvoiceError("pack.not_a_pack", path=str(target))
    found, dirs = _tree(target)
    if not found and not dirs:
        return set()
    manifest = _manifest(target)
    if manifest is None:
        raise GvoiceError("pack.not_a_pack", path=str(target))
    own = set(manifest.get("files", ())) | {PACK_FILE}
    parents = {p.as_posix() for rel in own for p in Path(rel).parents}
    extra = [f for f in found if f not in own or (target / f).is_symlink()]
    extra += [d + "/" for d in dirs if d not in parents]
    if extra:
        raise GvoiceError("pack.foreign_files", path=str(target), files=", ".join(sorted(extra)))
    return own


def _sibling(target: Path, suffix: str) -> Path:
    return target.parent / (".%s.%s%s" % (target.name, secrets.token_hex(8), suffix))


def _remove_old(folder: Path, own: set) -> bool:
    """Delete the previous pack: only its own files, then the folders left empty. Whether all of it went."""
    for rel in own:
        try:
            (folder / rel).unlink()
        except OSError:
            pass
    for base, _dirs, _names in os.walk(folder, topdown=False):
        try:
            os.rmdir(base)
        except OSError:
            pass
    return not os.path.lexists(folder)


def _swap(build: Path, target: Path, own: set) -> list:
    """Put `build` at `target`; a failure leaves `target` as it was. Returns warnings."""
    if not os.path.lexists(target):
        os.rename(build, target)
        return []
    old = _sibling(target, ".old")
    os.rename(target, old)
    try:
        os.rename(build, target)
    except BaseException:
        os.rename(old, target)
        raise
    return [] if _remove_old(old, own) else [warning("old_left", path=str(old))]


def export(project: str) -> dict:
    """Write the voice pack of `project` to its ``delivery.dir``; returns ``{"dir", "voices", "lines", "effects",
    "warnings"}``. Only voices and lines with a chosen take go in; what is left out is in ``warnings``
    (``[{code, params}]``, see `message`)."""
    entry = projects.get(project)
    root = Path(entry["root"]).resolve()
    rel = entry["config"]["delivery"]["dir"]
    target = paths.inside(root, rel)  # a delivery folder that is a link is swapped where it leads, inside the project
    if target == root:
        raise GvoiceError("pack.delivery_is_root", path=rel)
    lock = paths.project_data_dir(project) / "pack"
    lock.parent.mkdir(parents=True, exist_ok=True)
    with fsutil.lock(lock):
        _own_files(target)  # fail before reading every audio
        files, result = _collect(project)
        target.parent.mkdir(parents=True, exist_ok=True)
        build = _sibling(target, ".tmp")
        build.mkdir()  # not mkdtemp: the pack keeps the mode a plain mkdir gives
        try:
            for name, data in files.items():
                out = paths.inside(build, name)
                if isinstance(data, bytes):
                    gvoice_fsutil.write_bytes(out, data)
                else:
                    fsutil.write_json(out, data)
            result["warnings"] += _swap(build, target, _own_files(target))
        finally:
            shutil.rmtree(build, ignore_errors=True)  # gone already after a good swap
    return dict(result, dir=rel)


# --- check ------------------------------------------------------------------------------------------------------------

def _wav_ok(path: Path) -> bool:
    try:
        with wave.open(str(path), "rb") as w:
            frames = w.getnframes()
            return frames > 0 and len(w.readframes(frames)) == frames * w.getnchannels() * w.getsampwidth()
    except (wave.Error, EOFError, OSError, ValueError):
        return False


class _Checker:
    def __init__(self, folder: Path):
        self.folder, self.problems = folder, []

    def add(self, code: str, **params) -> None:
        item = warning(code, **params)
        if item not in self.problems:
            self.problems.append(item)

    def file(self, rel: str):
        """The path of referenced file `rel` of the pack, or ``None`` (and the problem)."""
        try:
            path = paths.inside(self.folder, rel)
        except GvoiceError:
            self.add("check_outside", path=rel)
            return None
        if not path.is_file():
            self.add("check_missing", path=rel)
            return None
        return path

    def document(self, rel: str, name: str):
        path = self.file(rel)
        if path is None:
            return None
        try:
            data = fsutil.read_json(path)
        except (OSError, ValueError):
            self.add("check_unreadable", path=rel)
            return None
        errors = schema.validate(data, schema.load_schema(name))
        for error in errors:
            self.add("check_schema", path=rel, error=schema.format_error(error, "en"))
        return None if errors else data

    def wav(self, rel: str) -> None:
        path = self.file(rel)
        if path is not None and not _wav_ok(path):
            self.add("check_wav", path=rel)

    def chain(self, name: str) -> None:
        rel = "%s/%s.json" % (CHAIN_DIR, name)
        chain = self.document(rel, "effect-chain")
        for step in (chain or {}).get("steps", ()):
            if step.get("impulse"):
                impulse = "%s/%s" % (CHAIN_DIR, step["impulse"])
                if self.file(impulse) is not None:
                    self.impulse(impulse, step["impulse"])

    def impulse(self, rel: str, name: str) -> None:
        """What `fx apply` would refuse of impulse `name` (ffmpeg also reads float WAV, `wave` does not)."""
        try:
            effects.impulse(paths.inside(self.folder, CHAIN_DIR), name)
        except PathError:
            self.add("check_impulse_outside", path=rel)
        except GvoiceError as exc:
            self.add("check_impulse_long" if exc.code == "effects.impulse_too_long" else "check_wav", path=rel)

    def voice(self, key: str) -> None:
        folder = "voices/%s/" % key
        doc = self.document(folder + "voice.json", "voice")
        if doc is None:
            return
        if doc["key"] != key:
            self.add("check_voice_key", path=folder + "voice.json", found=doc["key"])
        self.wav(folder + doc["reference"]["audio"])
        self.file(folder + doc["reference"]["text"])
        for entry in doc.get("prints", {}).values():
            self.file(folder + entry["spk"])
            self.file(folder + entry["rvq"])
        if "effects" in doc:
            self.chain(doc["effects"])


def check(folder) -> dict:
    """Validate an exported pack on its own (no project, no data folder): ``{"valid", "problems"}``, each problem
    ``{code, params}`` (see `message`). ``pack.check_not_folder`` if `folder` is not a directory."""
    folder = Path(folder).expanduser()
    if not folder.is_dir():
        raise GvoiceError("pack.check_not_folder", path=str(folder))
    checker = _Checker(folder.resolve())
    found, dirs = _tree(checker.folder)
    for rel in found:
        if (checker.folder / rel).is_symlink():
            try:
                paths.inside(checker.folder, rel)
            except GvoiceError:
                checker.add("check_outside", path=rel)
    manifest = checker.document(PACK_FILE, "pack")
    if manifest is not None:
        if manifest["formatVersion"] != FORMAT_VERSION:
            checker.add("check_format", version=manifest["formatVersion"])
        for rel in manifest.get("files", ()):
            checker.file(rel)
        for key in manifest.get("voices", ()):
            checker.voice(key)
        for key, line in manifest.get("lines", {}).items():
            checker.wav(line["audio"])
            if line["voice"] not in manifest.get("voices", ()):
                checker.add("check_line_voice", line=key, voice=line["voice"])
    return {"valid": not checker.problems, "problems": checker.problems}
