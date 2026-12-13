"""Measure answer hit areas from the private sources. Ship only numeric geometry."""
import extra,drill,outline,gzip,json,re,sys
from pathlib import Path
from hashlib import sha256
root=Path('books/drill')
sizes={};cuts={}
def dimensions(k):
    if k not in sizes:
        with gzip.open(root/(k+'.svg.gz')) as stream:
            w,h=re.search(rb'viewBox="0 0 ([\d.]+) ([\d.]+)"',stream.read(400)).groups()
            sizes[k]=[float(w),float(h)]
    return sizes[k]
def measure(row,d,b):
    opts=row['options']
    if ''.join(x[0] for x in b)!=opts or len(opts)!=len(b):return
    h=d[0]+6
    if abs(dimensions(row['id']+'-q')[1]/.75-h)>1:return
    points=[b[0][1]-2]+[(a[1]+a[2]+c[1])/2 for a,c in zip(b,b[1:])]+[h]
    if points[0]>0 and b[-1][1]+b[-1][2]>h-35:cuts[row['id']]=[round(x/h,6) for x in points]
for file in sorted(root.glob('*.json')):
    name=file.stem
    records=json.loads(file.read_text())
    if name.startswith('english'):src=extra.english(name[-1])
    elif name in ('management199','economics396'):src=extra.combined(name)
    else:src=drill.pg(next(Path(sys.argv[1]).glob(name+('-perfect' if name.startswith('math') else '-exams*')+'.json')))
    rows=[]
    for r,(title,q,a,*_) in zip(records,src,strict=True):
        assert r['title']==title
        uid=r['id']
        for side in ('q','a','m'):
            k=(r.get('material') if side=='m' else uid)
            if k and (root/(k+'-'+side+'.svg.gz')).exists():dimensions(k+'-'+side)
        if not r['options']:continue
        if sha256((name+title+q+a).encode()).hexdigest()[:24]!=uid:continue
        if name in ('management199','economics396'):
            starts=[]
            height=outline.pack(q,{},False,starts)
            if len(starts)==len(r['options']):cuts[uid]=[round(v/height,6) for v in starts]+[1]
        else:rows.append((r,q))
    if rows:drill.render(rows,measure)
    print(name,len(cuts),flush=True)
Path('books/layout.json').write_text(json.dumps(dict(sizes=sizes,cuts=cuts)))
