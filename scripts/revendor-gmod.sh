#!/usr/bin/env bash
# Re-vendor the data of the gmod catalog from galivelop-models at <ref> (default v0.7.2) into gvoice/vendor/gmod and
# update the pin in tests/test_gmod_vendor.py. The source repo ($GMOD_MODELS_REPO, default ../galivelop-models) is only
# cloned, never touched. Only the data: the exporter of gmod runs without --with-code.
set -euo pipefail

ref="${1:-v0.7.2}"
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
src="${GMOD_MODELS_REPO:-$repo/../galivelop-models}"
dest="$repo/gvoice/vendor/gmod"
test_file="$repo/tests/test_gmod_vendor.py"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

git -c advice.detachedHead=false clone -q --branch "$ref" "$src" "$tmp/models"
# no bytecode: the clone must stay clean, or the export records the commit as dirty
(cd "$tmp/models" && PYTHONDONTWRITEBYTECODE=1 python3 -m gmod.export "$tmp/out")

# check the export and rewrite the pin before replacing the copy
python3 -I - "$tmp/out/VENDOR.json" "$test_file" <<'PY'
import json, re, sys
vendor = json.load(open(sys.argv[1], encoding="utf-8"))
path = sys.argv[2]
commit, version, digest = vendor["source"]["commit"], vendor["version"], vendor["digest"]
if commit == "unknown" or commit.endswith("-dirty"):
    sys.exit("revendor-gmod: the export does not know its commit (%s)" % commit)
text = open(path, encoding="utf-8").read()
text, n1 = re.subn(r'^PINNED = "[0-9a-z:]*"$', 'PINNED = "%s"' % digest, text, flags=re.M)
text, n2 = re.subn(r"^# Digest of the vendored copy \(source galivelop-models@\S+, gmod \S+\)\.$",
                   "# Digest of the vendored copy (source galivelop-models@%s, gmod %s)." % (commit, version),
                   text, flags=re.M)
if (n1, n2) != (1, 1):
    sys.exit("revendor-gmod: could not find PINNED or its comment in %s" % path)
open(path, "w", encoding="utf-8").write(text)
print("gmod %s vendored from galivelop-models@%s" % (version, commit))
print("digest %s" % digest)
PY

rm -rf "$dest"
mkdir -p "$(dirname "$dest")"
mv "$tmp/out" "$dest"
echo "Now run the suite: python3 -m unittest discover -s tests -t ."
