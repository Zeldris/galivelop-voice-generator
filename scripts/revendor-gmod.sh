#!/usr/bin/env bash
# Re-vendor the data of the gmod catalog from galivelop-models at <ref> (a tag, branch or commit) into
# gvoice/vendor/gmod and update the pin in tests/test_gmod_vendor.py. The source repo ($GMOD_MODELS_REPO, default
# ../galivelop-models) is only cloned, never touched. Only the data: the exporter of gmod runs without --with-code.
set -euo pipefail

if [ "$#" -ne 1 ] || [ -z "$1" ] || [ "${1#-}" != "$1" ]; then
  echo "usage: bash scripts/revendor-gmod.sh <ref>  (a tag, branch or commit of galivelop-models)" >&2
  exit 2
fi
ref="$1"
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
src="${GMOD_MODELS_REPO:-$repo/../galivelop-models}"
dest="$repo/gvoice/vendor/gmod"
test_file="$repo/tests/test_gmod_vendor.py"

if [ -e "$dest.old" ]; then
  echo "revendor-gmod: $dest.old is left from a run that was killed; check it against $dest and remove it" >&2
  exit 1
fi

tmp="$(mktemp -d)"
# The new copy and pin are prepared next to their destinations and the pin is moved last: while "$test_file.new" exists
# the pin is the old one, so the old copy goes back.
cleanup() {
  trap '' HUP INT TERM
  if [ -d "$dest.old" ]; then
    if [ -e "$test_file.new" ]; then
      rm -rf "$dest"
      mv "$dest.old" "$dest"
    else
      rm -rf "$dest.old"
    fi
  fi
  rm -rf "$tmp" "$dest.new" "$test_file.new"
}
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

git clone -q "$src" "$tmp/models"
if ! git -C "$tmp/models" -c advice.detachedHead=false checkout -q "$ref" --; then
  echo "revendor-gmod: unknown ref '$ref' in $src" >&2
  exit 1
fi
# no bytecode: the clone must stay clean, or the export records the commit as dirty
(cd "$tmp/models" && PYTHONDONTWRITEBYTECODE=1 python3 -m gmod.export "$tmp/out")

# check the export and prepare the new pin before touching the copy
cp -p "$test_file" "$test_file.new"
python3 -I - "$tmp/out/VENDOR.json" "$test_file.new" <<'PY'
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
    sys.exit("revendor-gmod: could not find PINNED or its comment in %s" % path[:-len(".new")])
open(path, "w", encoding="utf-8").write(text)
print("gmod %s vendored from galivelop-models@%s" % (version, commit))
print("digest %s" % digest)
PY

mkdir -p "$(dirname "$dest")"
rm -rf "$dest.new"
mv "$tmp/out" "$dest.new"
if [ -e "$dest" ]; then
  mv "$dest" "$dest.old"
fi
mv "$dest.new" "$dest"
mv "$test_file.new" "$test_file"
echo "Now run the suite: python3 -m unittest discover -s tests -t ."
