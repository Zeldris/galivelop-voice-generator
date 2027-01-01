"""The vendored data of the gmod catalog is intact and is the pinned one (P-x4ncn6)."""
import hashlib
import json
import unittest
from pathlib import Path

COPY = Path(__file__).resolve().parent.parent / "gvoice" / "vendor" / "gmod"

# Digest of the vendored copy (source galivelop-models@db6afc4, gmod 0.7.2).
# Re-vendor with `scripts/revendor-gmod.sh <ref>`, which rewrites this comment and PINNED together with the copy.
PINNED = "sha256:d2dd5bb6925dd13e32d962c4ff3a5402298d3311064148ea29b1103e2cf7f435"


def sha(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def read(name):
    return json.loads((COPY / name).read_text(encoding="utf-8"))


class VendoredGmodTest(unittest.TestCase):
    def test_digest_is_the_pinned_one(self):
        manifest = read("catalog/manifest.json")
        # gmod's digest: the canonical JSON of the manifest's files (ASCII strings, so json.dumps is enough)
        computed = sha(json.dumps(manifest["files"], sort_keys=True, separators=(",", ":")).encode("ascii"))
        self.assertEqual([read("VENDOR.json")["digest"], manifest["digest"], computed], [PINNED] * 3)

    def test_every_file_matches_its_hash_with_none_missing_or_extra(self):
        listed = read("VENDOR.json")["files"]
        found = {p.relative_to(COPY).as_posix(): sha(p.read_bytes())
                 for p in COPY.rglob("*") if p.is_file() and p != COPY / "VENDOR.json"}
        self.assertEqual(found, listed)
        covered = {"catalog/" + name: digest for name, digest in read("catalog/manifest.json")["files"].items()}
        covered["catalog/manifest.json"] = listed.get("catalog/manifest.json")
        self.assertEqual(listed, covered)  # data only, and VENDOR.json cannot drift from the pinned manifest

    def test_source_commit_is_known(self):
        commit = read("VENDOR.json")["source"]["commit"]
        self.assertRegex(commit, r"^[0-9a-f]{7,40}$")


if __name__ == "__main__":
    unittest.main()
