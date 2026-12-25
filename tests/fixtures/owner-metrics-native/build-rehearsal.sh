#!/bin/bash
# Build a separate QA-only app. It never runs StarApp or touches production mode.
set -euo pipefail
root="$(cd "$(dirname "$0")/../../.." && pwd)"
[[ $# == 1 ]] || { echo "Provide a distinct output app path" >&2; exit 64; }
dest="$1"
[[ ! -e "$dest" && ! -L "$dest" ]] || { echo "Require a fresh dedicated fixture app path" >&2; exit 64; }
python3 - "$dest" <<'PY2'
from pathlib import Path
import sys
dest = Path(sys.argv[1]).resolve()
assert dest not in ((Path.home()/"Applications/Star 记录.app").resolve(), Path("/Applications/Star 记录.app").resolve())
PY2
tmp="$(mktemp -d /tmp/owner-rehearsal-build.XXXXXX)"
trap 'rm -rf "$tmp"' EXIT
cp "$root/tests/fixtures/owner-metrics-native/OwnerMetricsDashboardFixture.swift" "$tmp/main.swift"
python3 - "$root" "$tmp" <<'PY'
from pathlib import Path
import sys, shlex
root,tmp=map(Path,sys.argv[1:])
source=root/"apps/star-roster"
script=(source/"build.sh").read_text()
script=script.replace('source_dir="$(cd "$(dirname "$0")" && pwd)"',"source_dir="+shlex.quote(str(source)))
script=script.replace('swiftc -swift-version 5','swiftc -D OWNER_METRICS_REHEARSAL -swift-version 5',1)
script=script.replace('"$source_dir/main.swift"',shlex.quote(str(tmp/"main.swift")))
script=script.replace('cp "$source_dir/Info.plist" "$app/Contents/Info.plist"',
'cp "$source_dir/Info.plist" "$app/Contents/Info.plist"\n'
'/usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier local.anki-pipeline.star-owner-rehearsal" "$app/Contents/Info.plist"\n'
'/usr/libexec/PlistBuddy -c "Set :CFBundleName Star Owner QA" "$app/Contents/Info.plist"')
(tmp/"build.sh").write_text(script)
PY
bash "$tmp/build.sh" "$dest"
