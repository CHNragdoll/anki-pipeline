import gzip,json,re
from pathlib import Path
from collections import Counter
root=Path('books')
meta=json.loads((root/'politics-flow.json').read_text())
folder=root/meta['key']
assert meta['anchors']==list(range(2,699))
stats=Counter()
used=set()
for n in meta['anchors']:
    html=gzip.decompress((folder/f'{n}.html.gz').read_bytes())
    assert not re.search(rb'<(?:script|text|foreignObject|iframe|object|embed)\b|\son\w+=|javascript:',html,re.I)
    ids=set(re.findall(rb'id="(p\d+)"',html))
    assert set(re.findall(rb'href="#(p\d+)"',html))==ids and (ids or b'class="diagram"' in html),n
    stats.update(re.findall(rb'class="(\w+)"',html))
    for name in re.findall(rb'src="/api/outline/([^"]+)"',html):
        if name in used:continue
        used.add(name)
        data=gzip.decompress((folder/(name.decode()+'.gz')).read_bytes())
        assert b'<path' in data and not re.search(rb'<(?:text|image|script|foreignObject)\b',data),name
print(stats,len(used))
assert stats[b'para']>=12604 and stats[b'eq']==84 and stats[b'point']==960
