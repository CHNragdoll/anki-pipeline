import gzip, json, re, xml.etree.ElementTree as ET
from pathlib import Path
d=Path('books/drill')
seen=set()
import sys
for file in sorted(d.glob("*.json")):
    if sys.argv[1:] and file.stem not in sys.argv[1:]:continue
    rows=json.loads(file.read_text())
    print(file.stem,len(rows),len(set(r['year'] for r in rows)),sum(bool(r['key']) for r in rows),flush=True)
    for r in rows:
        uid=r['id']
        assert uid not in seen
        seen.add(uid)
        for side in ['q','a','m']:
            k=r.get('material') if side=='m' else uid
            if not k:continue
            p=d/(k+'-'+side+'.svg.gz')
            if side=='a' and not p.exists() and not r['key']:continue
            data=gzip.decompress(p.read_bytes())
            assert b'<path' in data and not re.search(rb'<(?:text|script|title|metadata|desc|foreignObject)\b|data-text|aria-label|href="(?!#|data:image/)',data,re.I),p
            try:ET.fromstring(data)
            except ET.ParseError as e:print('invalid',p,e,flush=True)
print(len(seen))
