# Changelog

[Español](CHANGELOG.es.md)

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- The engine's model files and the machine of the `steam-deck` profile come from a vendored copy of the `gmod` catalog (`gvoice/vendor/gmod/`, `scripts/revendor-gmod.sh`); downloads are now pinned to a revision.
- Effect chains: `saturation`, `reverb` (impulse response of the chain's folder), `chorus` and `pitch` are now applied by `gvoice fx apply`; the pack guide gives their ffmpeg filters. `gvoice pack export` and `pack check` refuse the impulse responses that `fx apply` would: linked out of the chain's folder, not a WAV with audio, or longer than 30 s.
- `pack.json` of a voice pack carries the SHA-256 of the codec (`codec`, optional).
- Integration guide for the voice pack, in Spanish (`docs/guia-paquete.md`).
- `gvoice pack export`: writes the voice pack of a project (voices, prints, effect chains and dry lines with a chosen take) to its delivery folder; `gvoice pack check` validates an exported pack on its own (`docs/api.md`).
- `gvoice timings`: writes next to a finished audio when each word and sound of its text is said (es, en), in `<audio>.timings.json` (`take.wav.timings.json`); `gvoice.timings/1` (`docs/api.md`).
- `gvoice status`: whether the interface runs (exit 0) or not (exit 1), with the worker, the job and the model in progress; `--json` gives `gvoice.status/1` (`docs/api.md`).
- `instalar.sh` writes the `gvoice` launcher in `~/.local/bin`; `--only-cli` writes only that. A `gvoice` it did not write is left alone.

### Fixed

- Take filter: NISQA now always hears the take at −23 LUFS. It scored the same take up to 0.8 lower just for being louder.
- A locale that is not known now fails as an error with code `order.locale_unknown` (texts in Spanish and English) instead of a bare `ValueError`.
- `gvoice ui` no longer dies after «listening» when the data folder cannot be resolved (no `HOME`, or a relative `GVOICE_DATA_HOME` with the current folder deleted).
- The load time of a `split` line is 0 ms when every part reports 0, not «unknown».
- `gvoice order submit -` (order from stdin) now expands `~` in `sample.audio`, as it does from a file.
- `gvoice take replay` prints the trace of an unforeseen error when `GVOICE_DEBUG=1` (exit code still 2).
- `gvoice bench --models …` warns on stderr when no chosen step uses models, instead of ignoring it silently.
- `gvoice take replay` cancelled by a signal that arrives after the engine finished but before the result is stored now ends as a cancel (`take.replay_cancelled`, exit 2, nothing stored) instead of ignoring the signal.
- A stored filter verdict this version does not know is shown as stored instead of failing with `KeyError`.
- `espeak-ng` runs in its own process group and, on timeout, the whole group is killed; `[[[` in a text no longer leaves `[[` for the engine.
- The phoneme audit strips syllabic marks (r̩, n̩, l̩) from what was heard too; `phonetics.schema.json` again requires at least one rule.

## [0.3.0] - 2026-12-12

### Added

- `LICENSE` (MIT) and `galivelop-product.json` (marketplace manifest, type `script`, icon in `docs/brand/`).
- `gvoice audit <project> gl [audios…]`: phoneme audit of the finished audio (`final/gl/`) against the stored
  scripts; a report per chunk with the rule and the second, printed and saved in the project. It only warns.
  `gvoice ear add` records what the person heard, to calibrate it. Skill `gvg-audit-voice`.
- Line orders accept `readAsSpanish`: Qwen, which does not speak Galician, reads a line of a `gl-ES` voice in its
  Spanish mode; the take stays `gl-ES`.
- Lines accept `say` (what the engine is given when it must differ from `text`; the attempt keeps both) and
  `split` (speak sentence by sentence and join the pieces with 450 ms of silence).
- `gvoice voice clone <project> <key> <clip.wav> --text <file> [--locale] [--source]`: a voice from a clip of a
  human voice (a WAV of 3 to 30 s inside the project); the clip is its take 1 and nothing is generated. A clip outside
  the project is refused (`order.clip_outside`).
- `gvoice voice import-print <project> <key> <print.spk> --model <base model> [--locale] [--source]`: print-only
  mode. A voice from a bare speaker print (no audio, no `.rvq`, no reference text), such as the blended `lectora-es`;
  the print is its take 1, chosen on import, and its lines are made with `--ref-spk` alone. It only works with the
  model that made the print.
- UI: cloned voices show a "cloned" badge (and their source) and the clip text; they have no sheet and no "more
  takes", and their takes show "no seed". The simulator (`?mock=1`) has a cloned voice.
- Take filter: every generated take is judged by an external engine (`verif/`, installed with
  `bash instalar.sh --verif`) in a `check` job queued after it. The machine profile says `check: required` or `off`.
- Phoneme recogniser (`verif/phonemes.py`, `gvoice.recognizer`): what a take sounds like, phoneme by phoneme with its
  second, for the phonetic audit. `bash instalar.sh --verif` also fetches its model (wav2vec2 xlsr-espeak,
  Apache-2.0, 1.3 GB, pinned revision).
- A take that does not pass is not elected: `choose` and `undo` refuse it unless `--force`, which records `forced` and
  `forcedReason` on the take. `gvoice check <project> [<key>…]` queues the takes still to be judged and `order show`
  prints the verdict, reasons and warnings.
- UI: a take that has not passed the filter cannot be heard (no player, no A/B comparison, no choosing); it shows the
  verdict and the reasons. A take accepted with `--force` can be heard. The order detail carries `gate` per take.

- `gvoice ui` registers in grun as the `server` of `gvoice` with its port, so `grun doctor` and `grun status` see it.

### Changed

- Creating a voice (design sheet, clip or print) needs a `locale` (`order.locale_required`; the UI form asks for it,
  `voice clone` and `voice import-print` take `--locale`), so that no new one reaches the take filter without a
  language. Stored orders without it still load.
- grun vendored from galivelop-runtime 0.6 (grun 0.1.0): holds, slots, the app registry and `grun status`.

### Removed

- `GVOICE_STATE_HOME`: the state folder is always grun's (`GALIVELOP_STATE_HOME`, absolute), as in galivelop-runtime.

### Fixed

- Print-only voices: the UI and the simulator offer no sheet and no "more takes" and no longer promise to queue
  prints; their take without audio can be chosen, and a cloned voice missing prints with nothing queued offers to make
  them. A lost print makes the line fail with `worker.print_lost`, and importing the same file again restores it.
- Submitting the same clip or print again with an explicit locale changes the locale of its take; `take replay` of a
  line uses the locale stored in its take. Clip and print messages, the CLI help, the READMEs and `docs/api.md` match.
- `take replay` can be cancelled (SIGINT, SIGTERM, SIGHUP) while it waits for the machine lock or for memory and while
  the engine runs: it removes its folder, stores nothing and fails with `take.replay_cancelled`.
- The worker holds the machine lock while it deletes leftover folders, so it cannot delete the one of a `take replay`
  that has just started, and it removes the queue entry folders this leaves empty.
- Recovery also deletes the parts of a `split` line and their temporary files; a take whose analysis cannot read the
  audio still gets its `sha256` when it can be computed.
- UI: error messages without text from the API show `ui.error.code` (also in the queue bar) instead of a fixed
  English string.
- `gvoice fx apply` reports a clear error when the output is a directory, has no name or is not a `.wav` file, writes
  through a symlink instead of replacing it, and uses an unguessable, exclusively created temporary file.
- `gvoice fx apply` refuses the same file as input and output, writes to a temporary file and replaces the output
  only when ffmpeg succeeds; a local chain file wins over a preset of the same name, and preset names are
  restricted to `[a-z0-9_-]`.
- UI: the shortcut help lists only the shortcuts of the open view (the A/B view no longer lists U/C/D/G).
- Queue bar: an unknown state or kind is shown as is, a failed entry without text shows its code, and each entry
  is an accessible group.

## [0.2.0] - 2026-11-17

### Added

- `locale` in `voice` orders (`es-ES`, `es-419`, `en-US`, `en-GB`); a `line` inherits the locale of its voice
  (example: `examples/order-voice-lectora-es.json`).
- Effect steps `denoise`, `dereverb` (approximated with `agate`), `trimSilence` and `loudnorm` (two passes), compiled
  to ffmpeg, and the `lectura` preset.
- `gvoice fx apply`: applies an effect chain to an audio file (`--json`).
- Versioning as in `gimg`: `releases.py` (`suggest`, `bump`, `notes`, `verify-tag`, `check`) and these CHANGELOG files.

### Fixed

- Review fixes: the locale of takes, `loudnorm` on silence and the WAV sample rate.
- Lines are compared against the locale of their reference take; if the voice's chosen take does not exist, the
  line shows as stale instead of breaking the listings.
- `releases.py check` checks the tag even without `gh`, and the release through GitHub's REST API.

## [0.1.0] - 2026-11-16

### Added

- F0 skeleton: JSON Schemas, user-facing texts in Spanish and English, README.
- F1 core: `voice` and `line` orders, fingerprints, stale detection, queue, machine lock, JSONL log, sheet warnings,
  the `gvoice` CLI and a test engine.
- F2.1-F2.5: model catalog and `gvoice models`, `QwenTtsEngine` on qwentts.cpp, memory watchdog, `instalar.sh` and
  `gvoice bench`.
- F5.1-F5.7: web interface with projects, orders, sheet with warnings, take gallery, A/B comparison and queue bar.
