"""Generate private SVG notes and a bookmark-only directory from local PDFs."""
from pathlib import Path
import fitz,sys,json,re,hashlib,gzip,xml.etree.ElementTree as ET

def build(path,key):
    doc=fitz.open(path)
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    dest=Path('books')/digest
    dest.mkdir(exist_ok=True)
    toc=doc.get_toc()
    assert toc and all(1<=row[2]<=len(doc) for row in toc)
    for page in doc:
        if key=='politics' and 1 < page.number+1 < toc[-1][2]: continue
        target=dest/f'{page.number+1}.svg.gz'
        if not target.exists():
            svg=page.get_svg_image(text_as_path=True)
            svg=re.sub(r'\s+data-text="[^"]*"','',svg).replace('</g>\n"/>\n</mask>', '</g>\n</mask>')
            ids={}
            svg=re.sub(r'font_\d+_\d+',lambda m:ids.setdefault(m[0],'g'+str(len(ids))),svg)
            if re.search(r'<(?:text|title|desc|script|foreignObject|metadata)\b|data-text|aria-label|onload=|href="(?!#|data:image/)',svg,re.I):
                raise ValueError(page.number+1)
            temp=target.with_suffix('.tmp')
            temp.write_bytes(gzip.compress(svg.encode(),compresslevel=3,mtime=0))
            temp.replace(target)
        ET.fromstring(gzip.decompress(target.read_bytes()))
        if page.number%50==0:print(key,page.number+1,len(doc),flush=True)
    return dict(key=digest,total=len(doc),toc=toc)
if __name__=='__main__':
    result={key:build(Path(path),key) for key,path in zip(['politics','math'],sys.argv[1:],strict=True)}
    target=Path('books/notes.json')
    temp=target.with_suffix('.tmp')
    temp.write_text(json.dumps(result,ensure_ascii=False))
    temp.replace(target)
