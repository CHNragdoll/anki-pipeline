"""Re-measure using the exact markup of each active SVG without changing assets."""
import sys,json,gzip
from pathlib import Path
import drill,flow,stacked,code408
name=sys.argv[2]
base=Path('books')
index=base/'stacked'/(name+'.json')
extras=json.load(open(index))
if name=='cs408':extras.update({k:v for k,v in json.load(open(base/'code408/index.json')).items() if k not in extras})
rows=[]
src=Path(sys.argv[1])/(name+('-perfect.json' if name.startswith('math') else '-exams.json'))
for r,(title,q,a,*_) in zip(json.load(open(base/'drill'/(name+'.json'))),drill.pg(src),strict=True):
    assert title==r['title']
    for side,body in [('q',q),('a',a)]:
        key=r['id']+'-'+side
        if key in extras:
            body=stacked.fix(body,set())
            if '<pre' in body:body=code408.mark(body)
        rows.append((key,body))
result={}
def receive(k,d,tokens):
    w,h=extras[k]['size'] if k in extras else flow.layout['sizes'][k]
    assert abs((d[0]+6)*.75-h)<1,(k,d,h)
    result[k]=flow.lines(tokens,.75,w,h)
    assert result[k],k
drill.render(rows,geometry=receive)
print(len(result),sum(sum(row[2]==4 for row in ls) for ls in result.values()))
(Path(sys.argv[3])/('ky-formula-'+name+'.gz')).write_bytes(gzip.compress(json.dumps(result).encode()))
