"""Private offline renderer, run from the project root."""
import sys,re,json,gzip,hashlib,html,os
from pathlib import Path
import fitz
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
out=Path('books/drill')
out.mkdir(exist_ok=True)
src=Path('../exam-library/scripts')
def pg(path):
    data,assets=json.loads(path.read_text())
    for x in data:
        title=x['Title']
        if '大纲' in title: continue
        def clean(s):
            doc=BeautifulSoup(s,'html.parser')
            for e in doc.select('pre.exam-selection-source,script,style,[hidden]'): e.decompose()
            for img in doc.select('img'):
                name=img['src']
                if 'loading' in img:img['loading']='eager'
                img['src']='data:image/'+('svg+xml' if name.endswith('.svg') else 'png')+';base64,'+assets[name]
            return str(doc)
        q,a=map(clean,[x['Question'],x['Answer']])
        options,key=grading(x)
        yield title,q,a,options,key

def grading(x):
    if '选' not in x['Title']:return '',''
    options='ABCDE' if re.search(r'<b>\s*E[.．、]',x['Question']) else 'ABCD'
    if 'SourceRecord' in x:
        record=json.loads(html.unescape(x['SourceRecord']))
        key=(record.get('answer') or {}).get('value') or ''
        if key:return options,key
    doc=BeautifulSoup(x['Answer'],'html.parser')
    node=doc.select_one('.answer-value')
    text=(node or doc).get_text(' ',strip=True)
    m=re.match(r'^(?:步骤详解\s*)?(?:[（(]\d+[）)]\s*)?(?:【(?:参考)?答案】|答案)?\s*[（(]?([A-D])(?=[）).。、\s【\\]|$)',text)
    return options,m[1] if m else ''

def render(rows, measure=None, geometry=None, collect=None, spaced=False):
    geometry_js=Path(__file__).with_name('measure.js').read_text() if geometry else None
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/Applications/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')
        p=browser.new_page()
        p.route('http**/*',lambda r:r.abort())
        p.goto(Path('web/node_modules/katex/dist/README.md').resolve().as_uri())
        p.set_content('''<!doctype html><meta charset=utf-8><link rel=stylesheet href=katex.min.css><script src=katex.min.js></script><script src=contrib/auto-render.min.js></script><style>
        @page{margin:0}body{margin:0;color:#182b32;font:20px/1.75 "PingFang SC",sans-serif}
        article{break-after:page;padding:5px;width:680px;overflow-wrap:anywhere}p,figure,h3{margin:4px 0 10px}img{max-width:100%;height:auto}table{border-collapse:collapse}td,th{border:1px solid;padding:5px}pre{white-space:pre-wrap}.katex{font-size:1.05em}.choice{padding:5px 0}.choice b{margin-right:10px}
        </style>''')
        if spaced:
            p.add_style_tag(content='.katex-html > .base{margin-top:6px;margin-bottom:6px} article{line-height:2.15}')
        p.emulate_media(media='print')
        for i in range(0,len(rows),8):
            batch=[(f,s) for f,s in rows[i:i+8] if geometry or measure or collect or not f.exists()]
            if not batch:continue

            dims=p.evaluate(r"""async items=>{
            document.body.replaceChildren();
            for(const s of items){
              const el=document.createElement('article');el.innerHTML=s;document.body.append(el);
              if(!el.querySelector('.english'))renderMathInElement(el,{strict:false,throwOnError:false,
              macros:{'\\fullfrac':'\\dfrac{\\displaystyle #1}{\\displaystyle #2}'},
              // Preserve TeX script sizing, including fractions nested inside exponents.
              preProcess:tex=>{
                let out='\\displaystyle ',script=false,pending=false,stack=[]
                for(const t of tex.replace(/(\\(?:sum|prod|coprod|bigcup|bigcap|lim|max|min))\b\s*\\(?:limits|nolimits|displaylimits)\b/g,'$1').match(/\\(?:[a-zA-Z]+|.)|[\s\S]/g)||[]){
                  if(t==='{'){stack.push(script);script=script||pending;pending=false}
                  if(t==='}')script=stack.pop()||false
                  const small=script||pending
                  if(!/\s/.test(t))pending=t==='^'||t==='_'
                  if(/^\\[dt]?frac$/.test(t))out+=small?'\\frac ':'\\fullfrac '
                  else if(/^\\(?:textstyle|scriptscriptstyle|scriptstyle|displaystyle)$/.test(t))out+=small?'':'\\displaystyle '
                  else if(/^\\(?:sum|prod|coprod|bigcup|bigcap|lim|max|min)$/.test(t))out+=small?'\\mathop{\\scriptsize\\displaystyle '+t+'}\\limits ':'\\displaystyle '+t+'\\limits '
                  else if(/^\\(?:limits|nolimits|displaylimits)$/.test(t)&&out.endsWith('\\limits '))continue
                  else out+=t
                }
                return out
              },
              delimiters:[{left:'\\(',right:'\\)',display:false},{left:'\\[',right:'\\]',display:true},{left:'$$',right:'$$',display:true},{left:'$',right:'$',display:false}]});
            }
            await Promise.all([...document.images].map(im=>{im.loading="eager";return im.decode()}));await document.fonts.ready;
            return [...document.querySelectorAll('article')].map(e=>[e.offsetHeight,e.scrollWidth,e.querySelectorAll('.katex-error').length])
            }""",[s for _,s in batch])
            if geometry:
                if i%400==0:print(i,len(rows),flush=True)
                for (r,_),d,tokens in zip(batch,dims,json.loads(p.evaluate("()=>JSON.stringify(("+geometry_js+")())"))):geometry(r,d,tokens)
                continue
            if measure:
                bounds=p.evaluate('''() => [...document.querySelectorAll('article')].map(el=>{
                  const nodes=el.querySelectorAll('.choice').length?el.querySelectorAll('.choice'):el.querySelectorAll(':scope > p:not(:first-child)')
                  return [...nodes].map(n=>[n.innerText.trim().slice(0,1),n.getBoundingClientRect().top-el.getBoundingClientRect().top,n.offsetHeight])
                })''')
                for (r,_),d,b in zip(batch,dims,bounds):measure(r,d,b)
                continue
            if collect:
                info=p.evaluate("()=>JSON.stringify(("+Path(__file__).with_name('measure.js').read_text()+")())")
                positions=p.evaluate('''()=>[...document.querySelectorAll("article")].map(e=>[...e.querySelectorAll(".choice")].map(c=>[c.getBoundingClientRect().top-e.getBoundingClientRect().top,c.offsetHeight]))''')
                for (r,_),d,t,positions_row in zip(batch,dims,json.loads(info),positions):collect(r,d,t,positions_row)
            h=max(d[0] for d in dims)+40
            w=max(700,max(d[1] for d in dims)+12)
            doc=fitz.open(stream=p.pdf(width=f'{w}px',height=f'{h}px',print_background=True,tagged=False),filetype='pdf')
            assert len(doc)==len(batch),(len(doc),len(batch))
            for page,(f,s),(height,width,errors) in zip(doc,batch,dims):
                if errors: print('math warning',f,errors,flush=True)
                page.set_cropbox(fitz.Rect(0,0,(width+6)*.75,(height+6)*.75))
                svg=re.sub(r'\s+data-text="[^"]*"','',page.get_svg_image(text_as_path=True))
                ids={}
                svg=re.sub(r'font_\d+_\d+',lambda m:ids.setdefault(m[0],'g'+str(len(ids))),svg)
                svg=svg.replace('</g>\n"/>\n</mask>', '</g>\n</mask>')
                assert '<path' in svg and not re.search(r'<(?:text|script|title|metadata|desc|foreignObject)\b|data-text|aria-label|href="(?!#|data:image/)',svg,re.I),f
                tmp=f.with_suffix('.tmp')
                tmp.write_bytes(gzip.compress(svg.encode(),compresslevel=2,mtime=0));tmp.replace(f)
            if i%40==0:print(i,len(rows),flush=True)
        browser.close()
def build(subject,inputs):
    records=[]; rows=[]
    seen=set()
    for title,q,a,options,key,*extra in inputs:
        yr=int(title[:4])
        uid=hashlib.sha256((subject+title+q+a).encode()).hexdigest()[:24]
        if not key or not set(key)<=set(options): key=options=''
        ctx=extra[0] if extra else ''
        ref=hashlib.sha256(ctx.encode()).hexdigest()[:24] if ctx else ''
        if ref and ref not in seen:
            seen.add(ref)
            rows.append((out/(ref+'-m.svg.gz'),ctx))
        records.append(dict(id=uid,material=ref,subject=subject,year=yr,title=title,options=options,key=''.join(sorted(key)),multi='多选' in title or len(key)>1))
        rows.extend([(out/(uid+'-'+side+'.svg.gz'),s) for side,s in [('q',q),('a',a)] if s])
    print(subject,len(records),sum(bool(x['key']) for x in records),flush=True)
    render(rows)
    (out/(subject+'.json')).write_text(json.dumps(records,ensure_ascii=False))
if __name__=='__main__':
    for arg in sys.argv[1:]:
        build(Path(arg).name.split('-')[0],pg(Path(arg)))
