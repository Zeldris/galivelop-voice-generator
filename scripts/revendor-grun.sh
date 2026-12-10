#!/usr/bin/env bash
# Re-vendor grun from galivelop-runtime at <ref> (default main) and update the pin in tests/test_grun_vendor.py.
# The source repo ($GRUN_RUNTIME_REPO, default ../galivelop-runtime) is only cloned, never touched.
set -euo pipefail

ref="${1:-main}"
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
src="${GRUN_RUNTIME_REPO:-$repo/../galivelop-runtime}"
test_file="$repo/tests/test_grun_vendor.py"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

git clone -q --branch "$ref" "$src" "$tmp/runtime"
(cd "$tmp/runtime" && python3 -m grun vendor --dest "$repo" --json) > "$tmp/vendor.json"

read -r version source fingerprint < <(python3 -I - "$tmp/vendor.json" <<'PY'
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
print(data["version"], data["source"], data["fingerprint"])
PY
)

python3 -I - "$test_file" "$version" "$source" "$fingerprint" <<'PY'
import re, sys
path, version, source, fingerprint = sys.argv[1:]
text = open(path, encoding="utf-8").read()
text, n1 = re.subn(r'^PINNED = "[0-9a-f]*"$', 'PINNED = "%s"' % fingerprint, text, flags=re.M)
text, n2 = re.subn(r"^# Fingerprint of the vendored copy \(source galivelop-runtime@\S+, grun \S+\)\.$",
                   "# Fingerprint of the vendored copy (source galivelop-runtime@%s, grun %s)." % (source, version),
                   text, flags=re.M)
if (n1, n2) != (1, 1):
    sys.exit("revendor-grun: could not find PINNED or its comment in %s" % path)
open(path, "w", encoding="utf-8").write(text)
PY

echo "grun $version vendored from galivelop-runtime@$source ($ref)"
echo "fingerprint $fingerprint"
echo "Now run the suite: python3 -m unittest discover -s tests -t ."
