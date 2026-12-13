"""Build SVG replacements by stable question ID, keeping grading and progress intact."""
import re,sys,json,html,runpy
from pathlib import Path
from bs4 import BeautifulSoup
import drill,flow
normalize=runpy.run_path(str(drill.src/'math_fraction_normalize.py'))['normalize_math_quotients']
formula=re.compile(r'\\\((.*?)\\\)|\\\[(.*?)\\\]|\$\$(.*?)\$\$|\$([^$]+?)\$',re.S)
number=r'\d+(?:\.\d+)?'
unit=r'(?:\\(?:mathrm|text)\s*(?:\{[^{}]*\}|[A-Za-z]))'
atom=rf'(?:{number}(?:\\mu)?(?:{unit})?|{unit}|\\sqrt\s*(?:\{{[^{{}}]+\}}|\d)|[A-Za-z](?:_\w)?|\([^()]+\))'
ratio=re.compile(rf'(?<![\w.\\])({atom})/({atom})(?![\w.])')
def stack(v):
    if '/' not in v:return v
    v=normalize(v)
    v=re.sub(r'\\(?:mathrm|text)\{[^{}]*/[^{}]*\}',lambda m:m[0].replace('/','∕'),v)
    for a,b in [(r'\mathrm d',r'\mathrm dt'),(r'dy',r'd\theta'),(r'dx',r'd\theta'),
                (r'\partial U',r'\partial\boldsymbol n'),(r'\partial^2z',r'(\partial x\partial y)'),
                (r'\partial^2z',r'\partial x\partial y'),(r'\int_0^xf(u)\,du','x^2'),
                ('f(x)','(x^Tx)'),('0.2',r'\sqrt n'),(r'\frac{64\mathrm{B}}{100\mathrm{Mbps}}','2'),
                *((r'\partial',r'\partial '+x) for x in 'xyz')]:
        v=v.replace(a+'/'+b,r'\frac{'+a+'}{'+b+'}')
    v=v.replace(r'\le1/2',r'\le\frac{1}{2}').replace(r'\times1/10\text{MHz}',r'\times\frac{1}{10}\text{MHz}')
    v=re.sub(r'\\times(?=\d)',lambda m:m[0]+' ',v)

    if '/' in v:
        parts=re.split(r'(\\\\|&|\\[lr](?:ceil|floor))',v)
        for i in range(0,len(parts),2):
            a=parts[i]
            if '/' in a:
                a=normalize(a)
                a=ratio.sub(lambda m:r'\frac{'+m[1]+'}{'+m[2]+'}',a)
                parts[i]=a
        v=''.join(parts)
    v=v.replace(r'\frac{64\mathrm{B}}{100\mathrm{Mbps}}/2',r'\frac{\frac{64\mathrm{B}}{100\mathrm{Mbps}}}{2}')
    return v.replace('∕','/')
def fix(body,remain):
    doc=BeautifulSoup(body,'html.parser')
    def sub(m):
        v=next(x for x in m.groups() if x is not None)
        if '/' not in v:return m[0]
        z=stack(v)
        if '/' in z:remain.add(z)
        return m[0].replace(v,z)
    for text in list(doc.find_all(string=True)):
        if '/' not in text or text.find_parent(['pre','code','template','style','script']):continue
        new=formula.sub(sub,str(text))
        if new!=text:text.replace_with(new)
    return str(doc)
def run(name):
    display="--display" in sys.argv
    risk=set(json.load(open(sys.argv[3]))) if not display and len(sys.argv)>3 and sys.argv[3]!='--check' else None
    folder=Path('books/display' if display else 'books/spaced' if risk else 'books/stacked');folder.mkdir(exist_ok=True)
    limits='--limits' in sys.argv
    if limits:
        folder=Path('books/limits')
        folder.mkdir(exist_ok=True)
    records=json.load(open('books/drill/'+name+'.json'))
    rows=[];remain=set();meta={}
    incremental=display and '--scripts' in sys.argv
    if incremental:meta=json.load(open(folder/(name+'.json')))
    src=next(Path(sys.argv[1]).glob(name+'-*.json'))
    if name.startswith('math'):src=Path(sys.argv[1])/(name+'-perfect.json')
    for r,(title,q,a,*_) in zip(records,drill.pg(src),strict=True):
        assert title==r['title']
        for side,body in [('q',q),('a',a)]:
            if risk and r['id']+'-'+side not in risk:continue
            if not display and not risk and not re.search(r'(?<!<)/',body):continue
            if display and not re.search(r'\\[\[(]|\$',body.split('<template')[0]):continue
            if limits and not re.search(r'\\(?:sum|prod|coprod|bigcup|bigcap|lim|max|min)\b',body.split('<template')[0]):continue
            new=fix(body,remain)
            new=re.sub(r'无偏估</p>\s*<p>计','无偏估计',new)
            if incremental and not re.search(r'[\^_]\s*\{[^\n]*?\\(?:[dt]?frac|sum|prod|coprod|bigcup|bigcap|lim|max|min|\w*style)\b|\\nolimits',new):continue
            if display or risk or new!=body:
                if '<pre' in new:
                    from code408 import mark
                    new=mark(new)
                rows.append((folder/(r['id']+'-'+side+'.svg.gz'),new))
    print(name,len(rows),len(remain),flush=True)
    Path('/tmp/unstacked-'+name).write_text('\n'.join(sorted(remain)))
    if '--check' in sys.argv:return
    def collect(path,d,tokens,opts):
        k=path.name.split('.')[0]
        w,h=(d[1]+6)*.75,(d[0]+6)*.75
        lines=flow.lines(tokens,.75,w,h)
        assert lines and not d[2],(k,d)
        cuts=None
        if k.endswith('-q') and k[:-2] in flow.layout['cuts'] and len(opts)==len(flow.layout['cuts'][k[:-2]])-1:
            cuts=[(opts[0][0]-2)*.75/h]+[(a[0]+a[1]+b[0])*.375/h for a,b in zip(opts,opts[1:])]+[1]
        meta[k]=dict(size=[w,h],lines=lines,cuts=cuts)
    drill.render(rows,collect=collect,spaced=display or bool(risk))
    assert incremental or len(meta)==len(rows)
    (folder/(name+'.json')).write_text(json.dumps(meta,separators=(',',':')))
if __name__=='__main__':run(sys.argv[2])
