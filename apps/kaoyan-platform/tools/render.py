"""Private build step. Only the resulting books/ directory goes into the viewer."""
import concurrent.futures, hashlib, gzip, json, re, sys
from pathlib import Path
import fitz

def make(args):
    name, meta, source, dest = args
    path = source/(name+'.pdf')
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert 'sha256:'+digest == meta['digest']
    directory = dest/digest
    directory.mkdir(parents=True,exist_ok=True)
    doc = fitz.open(path)
    starts = [(int(title[:4]),page) for level,title,page in doc.get_toc()
              if level==1 and re.match(r'(19|20)\d\d\s*年',title) and '大纲' not in title]
    assert starts and all(a[1]<b[1] for a,b in zip(starts,starts[1:]))
    ranges = {y:[n,b-1] for (y,n),(_,b) in zip(starts,starts[1:]+[(0,len(doc)+1)])}
    for n in range(starts[0][1],len(doc)+1):
        target=directory/f'{n}.svg.gz'
        if target.exists():continue
        svg=doc[n-1].get_svg_image(text_as_path=True)
        svg=re.sub(r'\s+data-text="[^"]*"','',svg)
        # MuPDF occasionally leaves an extra closing delimiter in an image mask.
        svg=svg.replace('</g>\n"/>\n</mask>', '</g>\n</mask>')
        ids={}
        def local(m):
            glyph=m.group()
            return ids.setdefault(glyph,'g'+str(len(ids)))
        svg=re.sub(r'font_\d+_\d+',local,svg)
        if re.search(r'<(?:text|title|desc|script|foreignObject|metadata)\b|data-text|aria-label|onload=|href="(?!#|data:image/)',svg,re.I):
            raise ValueError((name,n))
        tmp=target.with_suffix('.tmp')
        tmp.write_bytes(gzip.compress(svg.encode(),compresslevel=3,mtime=0))
        tmp.replace(target)
    print(name,len(ranges),starts[0],starts[-1],flush=True)
    return name,{'key':digest,'pages':ranges}

if __name__=='__main__':
    source,dest=map(Path,sys.argv[1:])
    assets=json.loads((source/'assets.json').read_text())
    with concurrent.futures.ProcessPoolExecutor(5) as pool:
        result=dict(pool.map(make,[(k,v,source,dest) for k,v in assets.items()]))
    tmp=dest/'catalog.tmp'
    tmp.write_text(json.dumps(result))
    tmp.replace(dest/'catalog.json')
