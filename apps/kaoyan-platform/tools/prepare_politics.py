"""Package XeLaTeX output. Reuse only the original cover and standalone attachment."""
import gzip, hashlib, json, re, sys
from pathlib import Path
import fitz
from lxml import etree as ET

src = Path(sys.argv[1])
books = Path('books')
original = json.loads((books/'notes.json').read_text())['politics']
xdv = (src/'web.xdv').read_bytes()
toc = original['toc']
marks = []
for token in re.findall(rb'pdf:dest \(([^)]+)\)',xdv):
    if token.startswith(b'page.'):
        page = int(token[5:])
    elif not token.startswith(b'section') and re.search(rb'\.[0-4]$',token):
        marks.append((page,1+int(token[-1:])))
assert len(marks)==len(toc)-1
for row,(n,level) in zip(toc,marks):
    assert row[0]==level,(row,level)
    row[2]=n
attachment = toc[-1][2]
toc[-1][2]=page+1
key = 'tex-'+hashlib.sha256(xdv).hexdigest()
dest = books/key
dest.mkdir(exist_ok=True)
count = 0
for n in range(2,page+1):
    svg = ET.parse(src/'rendered'/f'{n:03}.svg').getroot()
    for j,marker in enumerate(svg.xpath('//*[@data-src]')):
        name = marker.get('data-src')
        parent = marker.getparent()
        if name=='politics-corner-links.pdf':
            parent.remove(marker)
            continue
        with fitz.open(src/name) as doc:
            assert len(doc)==1
            data = doc[0].get_svg_image(text_as_path=True)
        data = re.sub(r'\s+data-text="[^"]*"','',data).replace('</g>\n"/>\n</mask>', '</g>\n</mask>')
        data = re.sub(r'(id="|href="#|url\(#)',rf'\g<1>fig{j}-',data)
        img = ET.fromstring(data.encode())
        w,h = [float(marker.get('data-'+axis))/65781.76 for axis in 'wh']
        img.attrib.update(dict(x=marker.get('x'),y=str(float(marker.get('y'))-h),width=str(w),height=str(h)))
        parent.replace(marker,img)
        count+=1
    for a in svg.findall('.//{*}a'):
        a.attrib.pop('{http://www.w3.org/1999/xlink}href',None)
    ids = {e.get('id') for e in svg.iter() if e.get('id')}
    data = ET.tostring(svg)
    assert b'<path' in data and not re.search(rb'<(?:text|title|desc|script|foreignObject|metadata)\b|data-text|aria-label|onload=|href="(?!#|data:image/)',data,re.I),n
    for ref in re.findall(rb'href="#([^"]+)"',data):
        assert ref.decode() in ids,(n,ref)
    temp=dest/f'{n}.tmp'
    temp.write_bytes(gzip.compress(data,compresslevel=3,mtime=0))
    temp.replace(dest/f'{n}.svg.gz')
    if n%100==0:print(n,count,flush=True)
index=dict(key=key,original=original['key'],total=page+original['total']-attachment+1,toc=toc,end=page,attachment=attachment)
temp=books/'politics-tex.tmp'
temp.write_text(json.dumps(index,ensure_ascii=False))
temp.replace(books/'politics-tex.json')
print('pages',page,'figures',count)
