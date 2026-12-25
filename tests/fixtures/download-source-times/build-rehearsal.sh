#!/bin/bash
set -euo pipefail
root="$(cd "$(dirname "$0")/../../.." && pwd)"
[[ $# = 1 && ! -e "$1" ]] || { echo "Choose a fresh QA-only app bundle" >&2; exit 64; }
dest="$1"
mkdir -p "$dest/Contents/MacOS"
python3 - "$dest" <<'PY'
import pathlib,plistlib,sys
p=pathlib.Path(sys.argv[1])
assert p.resolve() != (pathlib.Path.home()/"Applications/Star 记录.app").resolve()
data={"CFBundleExecutable":"DownloadSourceTimesQA","CFBundleIdentifier":"local.anki-pipeline.source-times-qa","CFBundleName":"Download Source Times QA","CFBundlePackageType":"APPL","CFBundleShortVersionString":"1.0","LSMinimumSystemVersion":"14.0"}
(p/"Contents/Info.plist").write_bytes(plistlib.dumps(data))
PY
swiftc -swift-version 5 "$root/apps/star-roster/DownloadSourcesView.swift" "$root/tests/fixtures/download-source-times/DownloadSourceTimesDashboardFixture.swift" -o "$dest/Contents/MacOS/DownloadSourceTimesQA"
codesign --force --sign - "$dest"
codesign --verify --strict "$dest"
