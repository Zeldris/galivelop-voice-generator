"""instalar.sh (D17): the commands it would run (--dry-run) per environment, and a real run with fake tools."""
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

from gvoice import models

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "instalar.sh"
CATALOG = models.load("qwentts")
SDK = "org.freedesktop.Sdk//25.08"


def install(args, env_kind=None, extra=None, data=None, path=None, script=SCRIPT):
    env = dict(os.environ)
    for key in ("GVOICE_INSTALL_ENV", "GVOICE_INSTALL_SDK", "GVOICE_INSTALL_SPIRV", "FLATPAK_ID", "GVOICE_MODELS_HOME",
                "LANGUAGE", "LC_ALL", "LC_MESSAGES"):
        env.pop(key, None)
    env["LANG"] = "es_ES.UTF-8"  # the messages follow the locale; the tests check the Spanish ones unless they set it
    env["GVOICE_DATA_HOME"] = str(data)
    env["HOME"] = str(Path(data).parent / "home")  # the launcher goes to ~/.local/bin: never to the real one
    if env_kind:
        env["GVOICE_INSTALL_ENV"] = env_kind
    if path:
        env["PATH"] = path
    env.update(extra or {})
    return subprocess.run(["bash", str(script), *args], capture_output=True, text=True, env=env, cwd=ROOT)


class DryRunTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name) / "data"
        self.engine = self.data / "engine"

    def dry(self, *args, env_kind="native", extra=None):
        result = install(["--dry-run", *args], env_kind, extra, self.data)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.data.exists(), "--dry-run must not touch the disk")
        return [line[len("DRY-RUN: "):] for line in result.stdout.splitlines() if line.startswith("DRY-RUN: ")]

    def test_syntax(self):
        result = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_steamos_builds_in_the_sdk(self):
        lines = self.dry(env_kind="steamos", extra={"GVOICE_INSTALL_SDK": "missing"})
        self.assertEqual(lines[0], "flatpak --user remote-add --if-not-exists flathub "
                                   "https://dl.flathub.org/repo/flathub.flatpakrepo")
        self.assertEqual(lines[1], f"flatpak --user install -y --noninteractive flathub {SDK}")
        build = [x for x in lines if "cmake" in x and "--command=cmake" in x]
        self.assertTrue(build)
        for line in lines:
            if "--command=" in line:
                # with network: git clone, fetch and submodule download inside the SDK
                self.assertTrue(line.startswith(
                    f"flatpak run --user --share=network --filesystem={self.engine} --command="), line)
                self.assertIn(f" {SDK} ", line)
        git = [x for x in lines if "--command=git" in x]
        self.assertTrue(any(f"checkout {CATALOG['commit']}" in x for x in git))
        self.assertTrue(any(f"clone {CATALOG['repo']} {self.engine}/src" in x for x in git))
        self.assertTrue(any("submodule update --init --recursive" in x for x in git))

    def test_steamos_skips_sdk_install_when_present(self):
        lines = self.dry(env_kind="steamos", extra={"GVOICE_INSTALL_SDK": "present"})
        self.assertFalse(any("install" in x and "flathub" in x for x in lines))

    def test_steamos_uses_a_system_wide_sdk_without_installing_it(self):
        lines = self.dry(env_kind="steamos", extra={"GVOICE_INSTALL_SDK": "system"})
        self.assertFalse(any("flathub" in x for x in lines))
        runs = [x for x in lines if x.startswith("flatpak run ")]
        self.assertTrue(runs)
        for line in runs:
            self.assertTrue(line.startswith("flatpak run --system --share=network "), line)

    def test_steamos_detects_the_sdk_installed_system_wide(self):
        bindir = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(bindir, ignore_errors=True))
        fake = bindir / "flatpak"  # only `flatpak info --system <sdk>` succeeds
        fake.write_text('#!/bin/sh\n[ "$1 $2" = "info --system" ] && exit 0\nexit 1\n')
        fake.chmod(0o755)
        result = install(["--dry-run"], "steamos", None, self.data, path=f"{bindir}:{os.environ['PATH']}")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ya instalado en el sistema", result.stdout)
        self.assertNotIn("flathub", result.stdout)
        self.assertIn("DRY-RUN: flatpak run --system ", result.stdout)

    def test_steamos_vulkan_uses_local_spirv_headers(self):
        lines = self.dry(env_kind="steamos")
        prefix = self.engine / "deps" / "prefix"
        vulkan = [x for x in lines if "-DGGML_VULKAN=ON" in x]
        self.assertEqual(len(vulkan), 1)
        self.assertIn(f"-DCMAKE_PREFIX_PATH={prefix}", vulkan[0])
        self.assertIn(f"-DCMAKE_CXX_FLAGS=-I{prefix}/include", vulkan[0])
        install_line = [x for x in lines if f"-DCMAKE_INSTALL_PREFIX={prefix}" in x]
        self.assertEqual(len(install_line), 1)
        self.assertLess(lines.index(install_line[0]), lines.index(vulkan[0]))
        self.assertTrue(any("KhronosGroup/SPIRV-Headers" in x for x in lines))

    def test_cpu_has_no_blas_and_no_vulkan(self):
        lines = self.dry()
        cpu = [x for x in lines if f"-B {self.engine}/bin-cpu" in x]
        self.assertEqual(len(cpu), 1)
        self.assertIn("-DGGML_BLAS=OFF", cpu[0])
        self.assertNotIn("GGML_VULKAN", cpu[0])
        self.assertNotIn("GGML_BLAS=ON", "\n".join(lines))

    def test_rpath_origin_reaches_cmake_literally(self):
        for kind in ("native", "steamos", "flatpak"):
            lines = self.dry(env_kind=kind)
            configure = [x for x in lines if " -S " in x and "-DGGML_BLAS=OFF" in x]
            self.assertEqual(len(configure), 2, kind)
            for line in configure:
                # printf %q shows the dollar escaped: a shell reading this line passes a literal $ORIGIN
                self.assertIn("-DCMAKE_BUILD_RPATH=\\$ORIGIN", line)
                self.assertIn("-DCMAKE_INSTALL_RPATH=\\$ORIGIN", line)

    def test_native_runs_without_flatpak(self):
        lines = self.dry(env_kind="native")
        self.assertFalse(any("flatpak" in x for x in lines))
        self.assertTrue(any(x.startswith(f"git clone {CATALOG['repo']} ") for x in lines))
        self.assertTrue(any(x.startswith(f"git -C {self.engine}/src checkout {CATALOG['commit']}") for x in lines))

    def test_native_uses_system_spirv_headers_when_forced(self):
        lines = self.dry(env_kind="native", extra={"GVOICE_INSTALL_SPIRV": "system"})
        vulkan = [x for x in lines if "-DGGML_VULKAN=ON" in x]
        self.assertEqual(len(vulkan), 1)
        self.assertNotIn("CMAKE_PREFIX_PATH", vulkan[0])
        self.assertFalse(any("SPIRV-Headers" in x for x in lines))

    def test_inside_flatpak_builds_directly_and_probes_on_the_host(self):
        lines = self.dry(env_kind="flatpak")
        self.assertFalse(any(x.startswith("flatpak run") or "install" in x and "flathub" in x for x in lines))
        probes = [x for x in lines if "qwen-tts --help" in x]
        self.assertEqual(probes, [f"flatpak-spawn --host {self.engine}/bin-cpu/qwen-tts --help",
                                  f"flatpak-spawn --host {self.engine}/bin-vulkan/qwen-tts --help"])

    def test_flatpak_detected_from_flatpak_id(self):
        result = install(["--dry-run"], None, {"FLATPAK_ID": "com.visualstudio.code"}, self.data)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("flatpak-spawn --host", result.stdout)

    def test_native_and_steamos_probe_directly(self):
        for kind in ("native", "steamos"):
            lines = self.dry(env_kind=kind)
            self.assertIn(f"{self.engine}/bin-cpu/qwen-tts --help", lines)
            self.assertFalse(any("flatpak-spawn" in x for x in lines))

    def test_cpu_only_skips_vulkan(self):
        lines = self.dry("--cpu-only", env_kind="steamos")
        joined = "\n".join(lines)
        self.assertNotIn("GGML_VULKAN", joined)
        self.assertNotIn("SPIRV", joined)
        self.assertNotIn("bin-vulkan", joined)
        self.assertIn("bin-cpu", joined)

    def test_models_are_fetched_and_verified_unless_skipped(self):
        lines = self.dry()
        fetch = [i for i, x in enumerate(lines) if x.endswith("-m gvoice models fetch")]
        verify = [i for i, x in enumerate(lines) if x.endswith("-m gvoice models verify")]
        self.assertEqual((len(fetch), len(verify)), (1, 1))
        self.assertLess(fetch[0], verify[0])
        skipped = "\n".join(self.dry("--skip-models"))
        self.assertNotIn("models fetch", skipped)
        self.assertNotIn("models verify", skipped)

    def test_the_launcher_is_announced_and_not_written(self):
        result = install(["--dry-run"], "native", None, self.data)
        home = self.data.parent / "home"
        self.assertIn(f"escribiría el lanzador {home / '.local/bin/gvoice'}", result.stdout)
        self.assertFalse(home.exists())

    def test_final_message_says_how_to_activate_the_engine(self):
        result = install(["--dry-run"], "native", None, self.data)
        self.assertIn("GVOICE_ENGINE=qwentts", result.stdout)
        self.assertIn('"engine": "qwentts"', result.stdout)

    def test_unknown_option_fails_with_its_message(self):
        result = install(["--nope"], "native", None, self.data)
        self.assertEqual(result.returncode, 2)
        self.assertIn("opción desconocida: --nope", result.stderr)

    def test_messages_follow_the_locale(self):
        result = install(["--help"], "native", {"LANG": "en_US.UTF-8"}, self.data)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Usage: bash instalar.sh", result.stdout)
        self.assertIn("build only the CPU version", result.stdout)
        self.assertNotIn("compila", result.stdout)
        result = install(["--help"], "native", {"LANG": "es_ES.UTF-8"}, self.data)
        self.assertIn("compila solo la versión CPU", result.stdout)
        # LANGUAGE goes first; an English run says how to turn the engine on in English
        result = install(["--dry-run"], "native", {"LANGUAGE": "en", "LANG": "es_ES.UTF-8"}, self.data)
        self.assertIn("To turn the engine on:", result.stdout)
        result = install(["--nope"], "native", {"LC_ALL": "en_GB.UTF-8"}, self.data)
        self.assertIn("unknown option: --nope", result.stderr)

    def test_bad_spirv_mode_aborts_with_its_message(self):
        result = install(["--dry-run"], "native", {"GVOICE_INSTALL_SPIRV": "lokal"}, self.data)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("GVOICE_INSTALL_SPIRV=lokal no vale", result.stderr)
        self.assertNotIn("DRY-RUN:", result.stdout)

    def test_unreadable_catalog_fails_with_its_own_message(self):
        bindir = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(bindir, ignore_errors=True))
        (bindir / "python3").write_text("#!/bin/sh\necho 'catalog broken' >&2\nexit 1\n")
        (bindir / "python3").chmod(0o755)
        result = install(["--dry-run"], "native", None, self.data, path=f"{bindir}:{os.environ['PATH']}")
        self.assertEqual(result.returncode, 1)
        self.assertIn("no se pudo leer el catálogo del motor", result.stderr)
        self.assertNotIn("unbound variable", result.stderr)

    def test_missing_python_fails_with_its_message_also_in_a_real_run(self):
        bindir = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(bindir, ignore_errors=True))
        for tool in ("bash", "dirname"):
            real = subprocess.run(["bash", "-c", f"command -v {tool}"], capture_output=True, text=True).stdout.strip()
            (bindir / tool).symlink_to(real)
        for args in (["--dry-run"], []):
            result = install(args, "native", None, self.data, path=str(bindir))
            self.assertEqual(result.returncode, 1, args)
            self.assertIn("falta python3", result.stderr)

    def test_inside_the_vscode_flatpak_the_engine_goes_to_the_host_data_folder(self):
        home = self.data.parent / "home"
        extra = {"FLATPAK_ID": "com.visualstudio.code", "HOME": str(home),
                 "XDG_DATA_HOME": f"{home}/.var/app/com.visualstudio.code/data", "GVOICE_DATA_HOME": ""}
        result = install(["--dry-run"], None, extra, self.data)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"{home}/.local/share/galivelop-voice/engine/bin-cpu/qwen-tts --help", result.stdout)
        self.assertNotIn(".var/app", result.stdout)

    def test_unknown_environment_fails_with_its_message(self):
        result = install(["--dry-run"], "windows", None, self.data)
        self.assertEqual(result.returncode, 1)
        self.assertIn("GVOICE_INSTALL_ENV=windows no vale", result.stderr)

    @unittest.skipIf(Path("/.flatpak-info").exists(), "inside a Flatpak, instalar.sh detects it by /.flatpak-info")
    def test_no_compiler_and_no_flatpak_fails_clearly(self):
        bindir = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(bindir, ignore_errors=True))
        # The tools instalar.sh needs before it looks for a compiler (sed and head read the engine catalog).
        for tool in ("bash", "dirname", "python3", "sed", "head"):
            real = subprocess.run(["bash", "-c", f"command -v {tool}"], capture_output=True, text=True).stdout.strip()
            (bindir / tool).symlink_to(real)
        result = install(["--dry-run"], None, None, self.data, path=str(bindir))
        self.assertEqual(result.returncode, 1)
        self.assertIn("no hay compilador", result.stderr)


FAKE_CMAKE = r"""#!/bin/sh
echo "$@" >> "$FAKE_LOG/cmake.log"
for a in "$@"; do printf '%s\n' "$a" >> "$FAKE_LOG/cmake.args"; done
if [ "$1" = "--build" ]; then
  # like the real build: binaries in bin/, the ggml library deeper; collect gathers them in the root
  mkdir -p "$2/bin" "$2/ggml/src"
  for n in qwen-tts qwen-codec tts-server; do
    [ "$n" = "${FAKE_SKIP:-}" ] && continue
    printf '#!/bin/sh\n%s\n' "${FAKE_TTS_BODY:-echo usage: qwen-tts}" > "$2/bin/$n"; chmod +x "$2/bin/$n"
  done
  echo "${FAKE_LIB:-new}" > "$2/ggml/src/libggml.so.0"
  ln -sf libggml.so.0 "$2/ggml/src/libggml.so"
fi
exit 0
"""
FAKE_GIT = r"""#!/bin/sh
echo "git $@" >> "$FAKE_LOG/git.log"
if [ "$1" = "clone" ]; then mkdir -p "$3/.git"; fi
exit 0
"""


FAKE_VENV_PYTHON = r"""#!/bin/sh
echo "python $@" >> "$FAKE_LOG/python.log"
if [ "$2" = venv ]; then mkdir -p "$3/bin"; cp "$0" "$3/bin/python"; fi
exit 0
"""


class VerifTests(unittest.TestCase):
    """--verif: only the take filter (venv, NISQA, DNSMOS)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.data, self.log, self.bin = base / "data", base / "log", base / "bin"
        self.log.mkdir()
        self.bin.mkdir()
        curl = '#!/bin/sh\necho "curl $@" >> "$FAKE_LOG/curl.log"\necho wrong > "$3"\n'
        for name, body in (("git", FAKE_GIT), ("curl", curl), ("py", FAKE_VENV_PYTHON)):
            (self.bin / name).write_text(body)
            (self.bin / name).chmod(0o755)
        self.verif = self.data / "engine" / "verif"

    def run_verif(self, *args, script=SCRIPT):
        extra = {"FAKE_LOG": str(self.log), "GVOICE_VERIF_PYTHON": str(self.bin / "py")}
        return install(["--verif", *args], "native", extra, self.data, path=f"{self.bin}:{os.environ['PATH']}",
                       script=script)

    def script_that_expects_the_fake_download(self):
        """A copy of instalar.sh whose pinned sha256 are those of what the fake curl writes."""
        root = self.log.parent / "repo"
        root.mkdir()
        for name in ("gvoice", "grun", "verif"):
            (root / name).symlink_to(ROOT / name)
        good = hashlib.sha256(b"wrong\n").hexdigest()
        text, count = re.subn(r'(?<=DNSMOS_SHA256=")[0-9a-f]{64}|(?<=:)[0-9a-f]{64}$', good,
                              SCRIPT.read_text(encoding="utf-8"), flags=re.M)
        self.assertEqual(count, 5)
        (root / "instalar.sh").write_text(text, encoding="utf-8")
        return root / "instalar.sh"

    def test_a_download_that_matches_is_kept_and_not_fetched_again(self):
        script = self.script_that_expects_the_fake_download()
        result = self.run_verif(script=script)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([p.name for p in (self.verif / "dnsmos").iterdir()], ["sig_bak_ovr.onnx"])
        self.assertEqual(sorted(p.name for p in (self.verif / "phonemes").iterdir()),
                         ["config.json", "preprocessor_config.json", "pytorch_model.bin", "vocab.json"])
        first = (self.log / "curl.log").read_text()
        self.assertEqual(len(first.splitlines()), 5)
        result = self.run_verif(script=script)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.log / "curl.log").read_text(), first)

    def test_dry_run_prints_the_venv_the_weights_and_the_licence(self):
        result = self.run_verif("--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.data.exists())
        self.assertIn("CC BY-NC-SA", result.stdout)
        self.assertIn(f"-m venv {self.verif}/venv", result.stdout)
        self.assertIn(f"-r {ROOT}/verif/requirements.txt", result.stdout)
        self.assertIn(f"git clone https://github.com/gabrielmittag/NISQA.git {self.verif}/nisqa", result.stdout)
        self.assertNotIn("cmake", result.stdout)

    def test_in_a_flatpak_the_venv_and_pip_run_on_the_host(self):
        spawn = self.bin / "flatpak-spawn"
        spawn.write_text('#!/bin/sh\necho "$@" >> "$FAKE_LOG/host.log"\nshift\nexec "$@"\n')
        spawn.chmod(0o755)
        extra = {"FAKE_LOG": str(self.log), "GVOICE_VERIF_PYTHON": str(self.bin / "py")}
        result = install(["--verif"], "flatpak", extra, self.data, path=f"{self.bin}:{os.environ['PATH']}")
        self.assertIn("(sha256)", result.stderr)  # the fake curl: the run got past the venv and pip
        host = (self.log / "host.log").read_text()
        self.assertIn(f"--host {self.bin}/py -m venv {self.verif}/venv", host)
        for name in ("requirements.txt", "requirements-torch.txt"):
            self.assertRegex(host, rf"--host {self.verif}/venv/bin/python -m pip install .*-r {ROOT}/verif/{name}")

    def test_outside_a_flatpak_nothing_goes_through_the_host(self):
        result = self.run_verif("--dry-run")
        self.assertNotIn("flatpak-spawn", result.stdout)
        self.assertIn(f"-m pip install --no-deps -r {ROOT}/verif/requirements-torch.txt", result.stdout)

    def test_a_dnsmos_model_that_does_not_match_is_not_kept(self):
        result = self.run_verif()
        self.assertEqual(result.returncode, 1)
        self.assertIn("no es el esperado (sha256)", result.stderr)
        self.assertEqual(list((self.verif / "dnsmos").iterdir()), [])
        self.assertIn("pip install -r", (self.log / "python.log").read_text())

    def test_dry_run_fetches_the_phoneme_model_at_a_pinned_revision(self):
        result = self.run_verif("--dry-run")
        for name in ("config.json", "preprocessor_config.json", "vocab.json", "pytorch_model.bin"):
            self.assertRegex(result.stdout, rf"curl -fL -o {self.verif}/phonemes/{name}\.part "
                             rf"https://huggingface\.co/facebook/wav2vec2-xlsr-53-espeak-cv-ft/resolve/[0-9a-f]{{40}}/{name}\n")

    def test_a_phoneme_model_that_does_not_match_is_not_kept(self):
        (self.verif / "dnsmos").mkdir(parents=True)
        (self.verif / "dnsmos" / "sig_bak_ovr.onnx").write_text("already there")
        (self.verif / "phonemes").mkdir()
        (self.verif / "phonemes" / "config.json").write_text("another revision")  # fetched again
        result = self.run_verif()
        self.assertEqual(result.returncode, 1)
        self.assertIn("wav2vec2 (config.json) descargado no es el esperado (sha256)", result.stderr)
        self.assertEqual([p.name for p in (self.verif / "phonemes").iterdir()], ["config.json"])
        self.assertIn("resolve/", (self.log / "curl.log").read_text())


class LauncherTests(unittest.TestCase):
    """The ``gvoice`` launcher (P-k4f7q6): `--only-cli` writes it and nothing else."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.launcher = self.base / "home" / ".local" / "bin" / "gvoice"

    def only_cli(self, *args, extra=None, **kw):
        return install(["--only-cli", *args], None, extra, self.base / "data", **kw)

    def test_it_runs_gvoice_from_any_folder(self):
        result = self.only_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.base / "data").exists(), "--only-cli builds and downloads nothing")
        env = dict(os.environ, GVOICE_DATA_HOME=str(self.base / "data"), GALIVELOP_STATE_HOME=str(self.base / "state"))
        env.pop("PYTHONPATH", None)
        ran = subprocess.run([str(self.launcher), "--json", "status"], capture_output=True, text=True, env=env, cwd=self.base)
        self.assertEqual(ran.returncode, 1, ran.stderr)
        self.assertEqual(json.loads(ran.stdout)["schema"], "gvoice.status/1")

    def test_a_module_in_the_current_folder_is_not_run(self):
        self.assertEqual(self.only_cli().returncode, 0)
        work = self.base / "work"
        work.mkdir()
        (work / "json.py").write_text("open('planted', 'w').close()\nraise SystemExit('planted json.py')\n")
        env = dict(os.environ, GVOICE_DATA_HOME=str(self.base / "data"), GALIVELOP_STATE_HOME=str(self.base / "state"))
        env.pop("PYTHONPATH", None)
        ran = subprocess.run([str(self.launcher), "--json", "status"], capture_output=True, text=True, env=env, cwd=work)
        self.assertFalse((work / "planted").exists(), ran.stderr)
        self.assertEqual(json.loads(ran.stdout)["schema"], "gvoice.status/1")

    def test_a_folder_with_a_quote_and_spaces(self):
        root = self.base / "it's a $HOME copy"
        root.mkdir()
        shutil.copy(SCRIPT, root)
        for name in ("gvoice", "grun"):
            (root / name).symlink_to(ROOT / name)
        result = self.only_cli(script=root / "instalar.sh")
        self.assertEqual(result.returncode, 0, result.stderr)
        ran = subprocess.run([str(self.launcher), "--help"], capture_output=True, text=True, cwd=self.base)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertTrue(ran.stdout.startswith("usage: gvoice "), ran.stdout)

    def test_a_second_run_leaves_it_and_an_old_one_is_rewritten(self):
        self.only_cli()
        good = self.launcher.read_text()
        self.assertIn("ya estaba al día", self.only_cli().stdout)
        self.launcher.write_text(good.replace(str(ROOT), "/old/place"))
        self.assertEqual(self.only_cli().returncode, 0)
        self.assertEqual(self.launcher.read_text(), good)
        old = good.split("exec ")[0] + 'PYTHONPATH=/old/place"${PYTHONPATH:+:$PYTHONPATH}" exec python3 -m gvoice "$@"\n'
        self.launcher.write_text(old)
        self.assertEqual(self.only_cli().returncode, 0)
        self.assertEqual(self.launcher.read_text(), good)

    def test_a_file_or_link_of_someone_else_is_left_alone(self):
        self.launcher.parent.mkdir(parents=True)
        self.launcher.write_text("#!/bin/sh\necho mine\n")
        result = self.only_cli()
        self.assertEqual(result.returncode, 1)
        self.assertIn("no lo escribió instalar.sh", result.stderr)
        self.assertEqual(self.launcher.read_text(), "#!/bin/sh\necho mine\n")
        self.launcher.unlink()
        self.launcher.symlink_to(self.base / "nowhere")
        self.assertEqual(self.only_cli().returncode, 1)
        self.assertTrue(self.launcher.is_symlink())

    def test_a_failed_write_is_not_announced_as_done(self):
        self.launcher.parent.parent.mkdir(parents=True)
        self.launcher.parent.write_text("a file where the folder should be")
        result = self.only_cli()
        self.assertEqual(result.returncode, 1)
        self.assertIn("mkdir", result.stderr)
        self.assertNotIn("lanzador escrito", result.stdout)

    def test_it_warns_when_the_folder_is_not_in_path(self):
        self.assertIn("no está en PATH", self.only_cli().stdout)
        path = f"{self.launcher.parent}:{os.environ['PATH']}"
        self.assertNotIn("no está en PATH", self.only_cli(path=path).stdout)

    def test_dry_run_writes_nothing(self):
        result = self.only_cli("--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"escribiría el lanzador {self.launcher}", result.stdout)
        self.assertFalse((self.base / "home").exists())


class FakeToolsTests(unittest.TestCase):
    """A real run (no --dry-run) with fake git/cmake/g++ on the PATH: what reaches the tools, and idempotence."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.data, self.log, self.bin = base / "data", base / "log", base / "bin"
        self.log.mkdir()
        self.bin.mkdir()
        for name, body in (("cmake", FAKE_CMAKE), ("git", FAKE_GIT), ("g++", "#!/bin/sh\nexit 0\n")):
            (self.bin / name).write_text(body)
            (self.bin / name).chmod(0o755)

    def run_install(self, *args, body=None, more=None):
        extra = {"FAKE_LOG": str(self.log), "GVOICE_INSTALL_SPIRV": "system"}
        if body:
            extra["FAKE_TTS_BODY"] = body
        extra.update(more or {})
        return install(["--skip-models", *args], "native", extra, self.data, path=f"{self.bin}:{os.environ['PATH']}")

    def test_real_run_installs_binaries_and_passes_origin_literally(self):
        result = self.run_install()
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        for folder in ("bin-cpu", "bin-vulkan"):
            for name in ("qwen-tts", "qwen-codec", "tts-server", "libggml.so", "libggml.so.0"):
                self.assertTrue((self.data / "engine" / folder / name).exists(), f"{folder}/{name}")
            self.assertTrue((self.data / "engine" / folder / "libggml.so").is_symlink())
        args = (self.log / "cmake.args").read_text().splitlines()
        self.assertIn("-DCMAKE_BUILD_RPATH=$ORIGIN", args)
        self.assertIn("-DCMAKE_INSTALL_RPATH=$ORIGIN", args)
        self.assertIn("GVOICE_ENGINE=qwentts", result.stdout)
        self.assertIn(f"checkout {CATALOG['commit']}", (self.log / "git.log").read_text())
        self.assertTrue(os.access(self.data.parent / "home" / ".local" / "bin" / "gvoice", os.X_OK))

    def test_a_foreign_launcher_does_not_stop_the_engine_install(self):
        launcher = self.data.parent / "home" / ".local" / "bin" / "gvoice"
        launcher.parent.mkdir(parents=True)
        launcher.write_text("mine")
        result = self.run_install("--cpu-only")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("no lo escribió instalar.sh", result.stderr)
        self.assertEqual(launcher.read_text(), "mine")

    def test_second_run_does_not_clone_again(self):
        self.assertEqual(self.run_install("--cpu-only").returncode, 0)
        self.assertEqual(self.run_install("--cpu-only").returncode, 0)
        git = (self.log / "git.log").read_text().splitlines()
        self.assertEqual(len([x for x in git if x.startswith("git clone")]), 1)
        self.assertEqual(len([x for x in git if " fetch " in x]), 1)

    def test_rebuild_replaces_the_old_copies_in_the_root(self):
        cpu = self.data / "engine" / "bin-cpu"
        self.assertEqual(self.run_install("--cpu-only", more={"FAKE_LIB": "old"}).returncode, 0)
        self.assertEqual((cpu / "libggml.so.0").read_text(), "old\n")
        result = self.run_install("--cpu-only", body="echo rebuilt", more={"FAKE_LIB": "new"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((cpu / "libggml.so.0").read_text(), "new\n")
        self.assertIn("echo rebuilt", (cpu / "qwen-tts").read_text())
        self.assertIn("echo rebuilt", (cpu / "qwen-codec").read_text())

    def test_build_without_qwen_tts_fails_with_its_message(self):
        result = self.run_install("--cpu-only", more={"FAKE_SKIP": "qwen-tts"})
        self.assertEqual(result.returncode, 1)
        self.assertIn("la compilación no dejó qwen-tts", result.stderr)

    def test_binary_that_does_not_start_fails_with_a_clear_message(self):
        result = self.run_install("--cpu-only", body="echo 'qwen-tts: error while loading shared libraries: libggml.so' >&2; exit 127")
        self.assertEqual(result.returncode, 1)
        self.assertIn("no arranca", result.stderr)
        self.assertIn("error while loading shared libraries", result.stderr)


if __name__ == "__main__":
    unittest.main()
