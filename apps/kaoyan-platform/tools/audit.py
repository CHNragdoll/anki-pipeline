from pathlib import Path
import json,gzip,xml.parsers.expat as xml
folder=Path('books')
cat=json.loads((folder/'catalog.json').read_text())
seen=set()
def start(tag,attrs):
    assert tag not in ('text','metadata','script','title','desc','foreignObject'),(p,tag)
    for k,v in attrs.items():
        assert k not in ('data-text','aria-label') and not k.startswith('on'),(p,k)
        if k.endswith('href'):assert v.startswith(('#','data:image/')),p
def text(value):
    assert not value.strip(),p
for item in cat.values():
    for a,b in item['pages'].values():
        for n in range(a,b+1):
            p=folder/item['key']/f'{n}.svg.gz'
            s=gzip.decompress(p.read_bytes())
            assert s.startswith(b'<svg') and (b'<path' in s or b'<image' in s),p
            parser=xml.ParserCreate()
            parser.StartElementHandler=start
            parser.CharacterDataHandler=text
            parser.Parse(s,True)
            seen.add(p)
assert set(folder.glob('[0-9a-f]'+'?'*63+'/*.gz'))==seen
print(len(seen),'unique SVG pages;',sum(len(v['pages']) for k,v in cat.items() if k.endswith('-q')),'papers')
