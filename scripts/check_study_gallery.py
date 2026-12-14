"""Restrict the former Study Room source directory to public demo assets."""
from pathlib import PurePosixPath
from subprocess import check_output

gallery = PurePosixPath("apps/kaoyan-platform/demo")
required = {"README.md", "study.mp4", "study.srt"}
files = set()
entries = check_output(["git", "ls-files", "-sz", "--", "apps/kaoyan-platform", "kaoyan-platform"])
for entry in entries.split(b"\0"):
    if not entry:
        continue
    meta, name = entry.split(b"\t", 1)
    path = PurePosixPath(name.decode())
    if (meta.split()[0] != b"100644" or path.parent != gallery
            or (path.name not in required and path.suffix != ".png")):
        raise SystemExit(f"Unexpected file in public Study Room directory: {path}")
    files.add(path.name)
if missing := required - files:
    raise SystemExit(f"Missing gallery files: {sorted(missing)}")
print(f"Study Room gallery: {len(files)} files")
