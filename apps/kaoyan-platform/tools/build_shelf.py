"""Create local thumbnails from each indexed question volume's annual title page."""
import gzip
import io
import json
import subprocess
from pathlib import Path
from PIL import Image

root = Path(__file__).resolve().parents[1] / 'books'
folder = root / 'shelf'
folder.mkdir(exist_ok=True)
count = 0
for key, volume in json.loads((root/'catalog.json').read_text()).items():
    if not key.endswith('-q'):
        continue
    for year, (first, _) in volume['pages'].items():
        source = root / volume['key'] / f'{first}.svg.gz'
        dest = folder / f'{key}-{year}.webp'
        if dest.exists() and dest.stat().st_mtime >= max(source.stat().st_mtime,(root/'catalog.json').stat().st_mtime):
            continue
        data = subprocess.check_output(['rsvg-convert','-b','white','-w','480'],input=gzip.decompress(source.read_bytes()))
        image = Image.open(io.BytesIO(data)).convert('RGB')
        assert 670 <= image.height <= 690 and image.convert('L').getextrema()[0]<130, source
        tmp=dest.with_suffix('.tmp')
        image.save(tmp,format='WEBP',quality=91,method=4)
        tmp.replace(dest)
        count += 1
    print(key,len(volume['pages']),flush=True)
print('updated',count)
