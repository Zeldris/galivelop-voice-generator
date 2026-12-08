"""The vendored `grun` is intact and is the pinned one (R3; `grun.vendor.verify`)."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from grun import vendor  # noqa: E402

# Fingerprint of the vendored copy (source galivelop-runtime@bb11404d365b, grun 0.1.0).
# Re-vendor with `scripts/revendor-grun.sh <ref>`, which rewrites this comment and PINNED together with the copy.
PINNED = "9063b9fd184c10895967e7191dcbc483f81bc763c83602cef993fa49542f3fb7"


class VendoredGrunTest(unittest.TestCase):
    def test_copy_matches_pinned_fingerprint(self):
        self.assertEqual(vendor.verify(ROOT / "grun", pinned=PINNED), [])

    def test_wrong_pin_is_reported(self):
        problems = vendor.verify(ROOT / "grun", pinned="0" * 64)
        self.assertEqual([p["code"] for p in problems], ["vendor.pinned"])


# A literal error code passed to GrunError or one of its subclasses (PathError, LimitError...).
_CODE = re.compile(r'\b[A-Z]\w*Error\(\s*"([a-z_]+(?:\.[a-z_]+)+)"')
_GVOICE_IMPORT = re.compile(r"^\s*from grun(?:\.(\w+))? import ([\w, ]+?)(?:\s+as\s+\w+)?\s*$", re.M)
_GRUN_IMPORT = re.compile(r"^from \.(\w*) import ([\w, ]+)", re.M)


def _grun_modules_used_by_gvoice():
    """Modules of grun/ that gvoice imports, plus those they import within grun (transitively)."""
    grun = ROOT / "grun"

    def resolve(mod, names):
        if mod:
            return {mod}
        return {n.split(" as ")[0].strip() for n in names.split(",")} & {p.stem for p in grun.glob("*.py")}

    todo = set()
    for path in (ROOT / "gvoice").glob("*.py"):
        for mod, names in _GVOICE_IMPORT.findall(path.read_text(encoding="utf-8")):
            todo |= resolve(mod, names)
    seen = set()
    while todo:
        mod = todo.pop()
        if mod in seen or not (grun / (mod + ".py")).is_file():
            continue
        seen.add(mod)
        for sub, names in _GRUN_IMPORT.findall((grun / (mod + ".py")).read_text(encoding="utf-8")):
            todo |= resolve(sub, names)
    return seen


class GrunCodesTranslatedTest(unittest.TestCase):
    """Every error code grun can raise through gvoice has its text in gvoice's own locales."""

    def test_every_grun_error_code_is_in_gvoice_locales(self):
        modules = _grun_modules_used_by_gvoice()
        self.assertIn("errors", modules)
        codes = set()
        for mod in modules:
            codes |= set(_CODE.findall((ROOT / "grun" / (mod + ".py")).read_text(encoding="utf-8")))
        self.assertTrue(codes)
        missing = []
        for lang in ("es", "en"):
            table = json.loads((ROOT / "gvoice" / "locales" / (lang + ".json")).read_text(encoding="utf-8"))
            missing += ["%s: error.%s" % (lang, c) for c in sorted(codes) if "error." + c not in table]
        self.assertEqual(missing, [], "missing in gvoice/locales: " + ", ".join(missing))


if __name__ == "__main__":
    unittest.main()
