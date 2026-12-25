#!/bin/bash
set -euo pipefail
source_dir="$(cd "$(dirname "$0")" && pwd)"
build_dir="$(mktemp -d)"
trap 'rm -rf "$build_dir"' EXIT
app="$build_dir/Star 记录.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Helpers" "$app/Contents/Resources" "$build_dir/AppIcon.iconset"
cp "$source_dir/Info.plist" "$app/Contents/Info.plist"
cp "$source_dir/google_reports.py" "$app/Contents/Resources/google_reports.py"
cp "$source_dir/MetricsCharts.js" "$app/Contents/Resources/MetricsCharts.js"
cp "$source_dir/MetricsForecast.js" "$app/Contents/Resources/MetricsForecast.js"
cp "$source_dir/MetricsAtlasCharts.js" "$app/Contents/Resources/MetricsAtlasCharts.js"
cp "$source_dir/TrafficMap.json" "$app/Contents/Resources/TrafficMap.json"
cp "$source_dir/../../scripts/cloudflare_metrics.py" "$app/Contents/Resources/cloudflare_metrics.py"
cp "$source_dir/../../scripts/cloudflare_public_paths.json" "$app/Contents/Resources/cloudflare_public_paths.json"
if [[ -n "${STAR_METRICS_PREVIEW_HTML:-}" ]]; then
    cp "$STAR_METRICS_PREVIEW_HTML" "$app/Contents/Resources/ProjectMetricsPreview.html"
fi
# The Swift 6.4 optimized build crashed in async task completion during full exports.
swiftc -swift-version 5 -target "$(uname -m)-apple-macos14.0" -Onone \
    "$source_dir/Roster.swift" "$source_dir/AvatarView.swift" "$source_dir/StarApp.swift" "$source_dir/ActivityLog.swift" \
    "$source_dir/WebsiteView.swift" "$source_dir/AcquisitionView.swift" "$source_dir/DownloadSourcesView.swift" "$source_dir/OwnerMetrics.swift" "$source_dir/ProjectMetrics.swift" "$source_dir/MetricsWorkflow.swift" "$source_dir/ProjectDashboard.swift" "$source_dir/AtlasEngineering.swift" "$source_dir/ForksView.swift" "$source_dir/main.swift" \
    "$source_dir/MetricsExport.swift" "$source_dir/MetricsExportView.swift" \
    "$source_dir/MetricsScheduler.swift" "$source_dir/MetricsSchedulerLaunchAgent.swift" "$source_dir/MetricsCollectionControls.swift" \
    "$source_dir/GitHistory.swift" "$source_dir/GitWorktreeProbe.swift" "$source_dir/GitWorktreeDiagnostics.swift" "$source_dir/GitAuthorAvatar.swift" "$source_dir/GitHistoryView.swift" \
    -o "$app/Contents/MacOS/StarRoster"
swiftc -swift-version 5 -target "$(uname -m)-apple-macos14.0" -Onone \
    "$source_dir/MetricsScheduler.swift" "$source_dir/MetricsSchedulerLaunchAgent.swift" "$source_dir/MetricsSchedulerAgent.swift" \
    -o "$app/Contents/Helpers/StarMetricsScheduler"
codesign --force --sign - "$app/Contents/Helpers/StarMetricsScheduler"
swift "$source_dir/make-icon.swift" "$build_dir/AppIcon.iconset"
iconutil --convert icns "$build_dir/AppIcon.iconset" --output "$app/Contents/Resources/AppIcon.icns"
codesign --force --sign - "$app"
destination="${1:-$source_dir/Star 记录.app}"
if [[ -e "$destination" ]]; then
    bundle_id=$(/usr/libexec/PlistBuddy -c 'Print CFBundleIdentifier' "$destination/Contents/Info.plist")
    [[ "$bundle_id" == "local.anki-pipeline.star-roster" ]] || exit 1
fi
ditto "$app" "$destination"
codesign --verify --strict "$destination"
