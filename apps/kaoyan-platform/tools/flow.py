"""Store only line geometry, permitted break positions and spacing; never text."""
from pathlib import Path
import json,sys,re,gzip,extra,drill,hashlib
root=Path('books/drill')
layout=json.loads(Path('books/layout.json').read_text())
def lines(tokens,scale,width,height):
    groups=[]
    for l,t,r,b,block,attach,space,*join in tokens:
        if space:
            if groups:groups[-1]['space']=True
            continue
        if not groups or l<groups[-1]['r']-2 or scale!=1 and min(groups[-1]['b'],b)-max(groups[-1]['t'],t)<min(b-t,groups[-1]['b']-groups[-1]['t'])*.32:
            groups.append(dict(t=t,b=b,l=l,r=r,block=block,join=bool(join),space=False,br=[]))
        else:
            g=groups[-1]
            g['l']=min(g['l'],l);g['t']=min(g['t'],t);g['b']=max(g['b'],b)
            if not attach and l>=g['r']-.1:g['br'].append((l+g['r'])/2)
            g['r']=max(g['r'],r)
    if not groups:return []
    result=[]
    def px(v):return round(v*scale,2)
    for i,g in enumerate(groups):
        prev=groups[i-1] if i else None
        following=groups[i+1] if i+1<len(groups) else None
        t=max(0,g['t']-4,(prev['b']+g['t'])/2 if prev else 0)
        b=min(height/scale,g['b']+4,(following['t']+g['b'])/2 if following else height/scale)
        if b<=t or g['r']<=g['l']:return []
        before=4 if g['join'] else 3 if g['block']==-1 else 2 if not prev or prev['block']!=g['block'] else int(prev['space'])
        result.append([px(t),px(b),before,px(max(0,g['l']-1)),*[px(x) for x in g['br']],px(min(width/scale,g['r']+1))])
    return result
def run(name):
    rows=[];result={}
    def receive(k,d,tokens):
        w,h=layout['sizes'][k]
        if abs((d[0]+6)*.75-h)<1:result[k]=lines(tokens,.75,w,h)
    if name in ('management199','economics396'):
        for r in json.loads((root/(name+'.json')).read_text()):
            for side in 'qa':
                k=r['id']+'-'+side
                w,h=layout['sizes'][k]
                svg=gzip.open(root/(k+'.svg.gz')).read().decode().split('</defs>')[-1]
                tokens=[];block=0;last=0
                for m in re.finditer('<svg x="([.\\d]+)" y="([.\\d]+)" width="([.\\d]+)" height="([.\\d]+)"',svg):
                    x,y,a,b=map(float,m.groups())
                    if x<last and last<610:block+=1
                    tokens.append((x,y,x+a,y+b,block,False,False));last=x+a
                result[k]=lines(tokens,1,w,h)
    else:
        source=extra.english(name[-1]) if name.startswith('english') else drill.pg(next(Path(sys.argv[1]).glob(name+('-perfect' if name.startswith('math') else '-exams*')+'.json')))
        seen=set()
        for r,(title,q,a,*rest) in zip(json.loads((root/(name+'.json')).read_text()),source,strict=True):
            assert title==r['title']
            for side,body in (('q',q),('a',a),('m',rest[2] if len(rest)>2 else '')):
                k=(r['material'] if side=='m' and body else r['id'])+'-'+side
                if body and k not in seen:rows.append((k,body));seen.add(k)
        drill.render(rows,geometry=receive)
    print(name,len(result),sum(bool(a) for a in result.values()),flush=True)
    tmp=Path('books',name+'.flow.tmp')
    tmp.write_bytes(gzip.compress(json.dumps(result,separators=(',',':')).encode(),3))
    tmp.replace(Path('books',name+'.flow.gz'))
if __name__=='__main__':
    for name in sys.argv[2:]:run(name)
