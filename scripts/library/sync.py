"""Fetch public metadata and refresh only changed, recognized library files."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from scripts.project_download_slots import asset_slot, readme_slots

ROOT = Path(__file__).resolve().parents[2]
REPO = 'CHNragdoll/anki-pipeline'


def api(path):
    result = subprocess.check_output(['gh', 'api', '--paginate', '--slurp', f'repos/{REPO}/{path}'])
    return [row for page in json.loads(result) for row in page]


def metadata():
    assets = {}
    for release in api('releases?per_page=100'):
        if release['draft'] or release['prerelease']:
            continue
        tag = release['tag_name']
        for asset in release['assets']:
            if asset['state'] == 'uploaded':
                assets[tag, asset['name']] = asset
    records = {}
    for (tag, name), slot in readme_slots((ROOT/'README.md').read_text()).items():
        asset = assets.get((tag, name))
        if not asset:
            candidates = [a for (t, n), a in assets.items() if t == tag and asset_slot(t, n) == slot]
            if len(candidates) != 1:
                raise ValueError(f'No unique replacement for {slot}')
            asset = candidates[0]
        digest = (asset.get('digest') or '').removeprefix('sha256:')
        if not re.fullmatch('[0-9a-f]{64}', digest):
            raise ValueError(f'Missing digest for {slot}')
        records[slot] = dict(name=asset['name'], size=asset['size'], date=asset['updated_at'][:10],
                             digest=digest, assetId=asset['id'])
    data = dict(files=records)
    for key, path in [('issues', 'issues?state=all&per_page=100'), ('discussions', 'discussions?per_page=100')]:
        try:
            if key == 'issues':
                data[key] = sorted([
                    dict(number=x['number'], title=x['title'], date=x['updated_at'][:10], state=x.get('state'))
                    for x in api(path) if 'pull_request' not in x
                ], key=lambda x: (x['date'], x['number']), reverse=True)
            else:
                # Announcements use publication, never the most recent edit/comment.
                from scripts.library.announcements import public_discussions
                rows = api(path)
                if any(not isinstance(x, dict) or not isinstance(x.get('category'), dict)
                       or not isinstance(x['category'].get('slug'), str) for x in rows):
                    raise ValueError('Discussion metadata was incomplete; retain the previous public deployment')
                selected = [dict(number=x['number'], title=x['title'], created_at=x['created_at'])
                            for x in rows if x['category']['slug'] == 'announcements']
                data[key] = public_discussions(selected)
                if len(data[key]) != len(selected):
                    raise ValueError('Invalid or duplicate Announcements; retain the previous public deployment')
        except subprocess.CalledProcessError:
            if key == 'discussions':
                raise RuntimeError('Discussion synchronization failed; do not replace the public site') from None
            print(f'{key} unavailable, using GitHub links', file=sys.stderr)
    return data


def refresh(data, store):
    source = ROOT / 'assets/library-samples'
    indexes = {k: json.loads((source / k).read_text()) for k in ('index.json', 'archives.json')}
    for slot, record in data['files'].items():
        name, digest = record['name'], record['digest']
        if name.endswith('.pdf'):
            index = indexes['index.json']
        elif slot in ('annual2027.core', 'annual2027.management199', 'annual2027.cs408', 'annual2027.economics396'):
            index = indexes['archives.json']
        else:
            continue
        if index.get(name, {}).get('digest') == digest:
            continue
        folder = store / digest
        marker = folder / 'sample.json'
        if not marker.exists():
            from scripts.library import build_samples
            folder.mkdir(parents=True, exist_ok=True)
            build_samples.OUTPUT = folder
            endpoint = f"repos/{REPO}/releases/assets/{int(record['assetId'])}"
            raw = subprocess.check_output(['gh', 'api', '-H', 'Accept: application/octet-stream', endpoint])
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError(name)
            if name.endswith('.pdf'):
                result = build_samples.generate(name, raw, digest)
            else:
                with tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / Path(name).name
                    path.write_bytes(raw)
                    build_samples.build_archives([path], {name: digest})
                    result = json.loads((folder/'archives.json').read_text())[name]
            marker.write_text(json.dumps(result))
        record['sample'] = json.loads(marker.read_text())
        if record['sample']['digest'] != digest:
            raise ValueError(name)


if __name__ == '__main__':
    dest = Path(sys.argv[2])
    if sys.argv[1] == 'collect':
        data = metadata()
        print(hashlib.sha256(json.dumps(sorted(r['digest'] for r in data['files'].values())).encode()).hexdigest())
    else:
        data = json.loads(dest.read_text())
        refresh(data, dest.parent/'preview-cache')
    dest.write_text(json.dumps(data, ensure_ascii=False))
