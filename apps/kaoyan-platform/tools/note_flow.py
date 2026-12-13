"""Compile the Callout source into responsive blocks of anonymous SVG outlines."""
import sys,re,subprocess,json,gzip,hashlib,collections
from pathlib import Path
from functools import lru_cache
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen

from lxml import etree as ET
src=Path(sys.argv[1]).resolve()
tex=(src/'notes.tex').read_text()
book=json.loads(Path('books/notes.json').read_text())['politics']
toc=book['toc']
dest=Path('books')/('flow-'+hashlib.sha256((tex+'-svg').encode()).hexdigest()[:18])
dest.mkdir(exist_ok=True)
def group(s):
    depth=0
    assert s.startswith('{'),s[:70]
    for i,c in enumerate(s):
        depth+=(c=='{')-(c=='}')
        if not depth:return s[1:i],s[i+1:]
    raise ValueError(s[:70])
def args(s):
    a=[]
    while s.startswith('{') and s!='{%':
        v,s=group(s);a.append(v)
    return a
formulas=[group('{'+s)[0] for s in tex.split(r'\Calc{')[1:]]
calc=tex.split(r'\begin{document}')[0]+r'\begin{document}\pagestyle{empty}\setlength{\textwidth}{60cm}'+ '\n'.join(r'\noindent $\displaystyle '+x+r'$\clearpage' for x in formulas)+r'\end{document}'
(src/'calc').mkdir(exist_ok=True)
if not (src/'calc.tex').exists() or (src/'calc.tex').read_text()!=calc or len(list((src/'calc').glob('*.svg')))!=len(formulas):
    (src/'calc.tex').write_text(calc)
    subprocess.run('xelatex -no-pdf -no-shell-escape -halt-on-error -interaction=nonstopmode calc.tex'.split(),cwd=src,check=True)
    subprocess.run('dvisvgm --no-fonts --bbox=min --page=1- -o calc/%p.svg calc.xdv'.split(),cwd=src,check=True)
fonts=[]
for f in [src/'fonts/_SourceHanSansCN-Regular.ttf',src/'fonts/_kt-proportional.ttf','/System/Library/Fonts/Apple Symbols.ttf','/System/Library/Fonts/ZapfDingbats.ttf','/System/Library/Fonts/PingFang.ttc','/System/Library/Fonts/Supplemental/Songti.ttc']:
    if Path(f).exists():
        font=TTFont(f,fontNumber=0)
        fonts.append((font.getBestCmap(),font.getGlyphSet(),font['head'].unitsPerEm))
missing=set()
@lru_cache(None)
def glyph(c):
    for cmap,glyphs,em in fonts:
        if ord(c) not in cmap:continue
        g=glyphs[cmap[ord(c)]]
        pen=SVGPathPen(glyphs);g.draw(pen)
        return g.width/em,em,pen.getCommands()
    missing.add(c)
    return 1,1000,''
colors=dict(Accent='823e46',KeyRed='bd461f',AnswerInk='0b5a9d',NoteInk='6c6d70',LabelFill='ebebec',TopicFill='e5f1fe',YellowFill='ffecac',MnemonicFill='bbe8cf',SrcFFB7E3='e6d5f0')
blocks=[];index=2;count=0;table=False
def push(k,*items):blocks.append((index,k,items))
def asset(name):
    target=dest/(name.replace('/','-').removesuffix('.pdf').removesuffix('.svg')+'.svg.gz')
    if not target.exists() or (src/name).with_suffix('.svg').stat().st_mtime > target.stat().st_mtime:
        if name.startswith('calc/'):
            svg=(src/name).read_text()
        else:
            drawing=ET.parse((src/name).with_suffix('.svg'))
            for t in drawing.findall('.//{*}text'):
                size=float(t.get('font-size'))
                letters=[glyph(c) for c in t.text]
                anchor={'start':0,'middle':.5,'end':1}[t.get('text-anchor')]
                x=float(t.get('x'))-size*anchor*sum(w for w,_,_ in letters)
                row=ET.Element('{http://www.w3.org/2000/svg}g',fill=t.get('fill'))
                for w,em,path in letters:
                    scale=size/em
                    if path:
                        ET.SubElement(row,'{http://www.w3.org/2000/svg}path',d=path,
                            transform=f"translate({x} {t.get('y')}) scale({scale} {-scale})",
                            stroke=t.get('fill'),**{'stroke-width':str(max(0,float(t.get('font-weight'))-400)*em/12000)})
                    x+=w*size
                t.getparent().replace(t,row)
            svg=ET.tostring(drawing,encoding='unicode')
        svg=re.sub(r'\s+data-text="[^"]*"','',svg)
        assert not re.search(r"""<(?:text|script|foreignObject)\b|href=['"](?!#|data:image/)""",svg)
        node=ET.fromstring(svg.encode())
        target.write_bytes(gzip.compress(svg.encode(),3))
    else:node=ET.fromstring(gzip.decompress(target.read_bytes()))
    return target.name[:-3],float(node.get('viewBox').split()[2])
def parse(s,fg='',bg='',bold=False):
    global count
    result=[]
    while s:
        if s[0]=='{':
            a,s=group(s);result.extend(parse(a,fg,bg,bold));continue
        if s[0]!='\\':
            m=re.match(r'[^\\{}]+',s);assert m,s[:50]
            result.append((m[0],fg,bg,bold));s=s[m.end():];continue
        m=re.match(r'\\([a-zA-Z]+|.)',s);k=m[1];s=s[m.end():]
        if k in ('par','newline','headinggap','%','&','textasciitilde','_','small','bfseries'):
            result.append((dict(par='\n',newline='\n',headinggap=' ',textasciitilde='~',small='',bfseries='').get(k,k),fg,bg,bold));continue
        if k=='hyperref':s=s.split(']',1)[1]
        a,s=group(s)
        if k=='Calc':
            assert formulas[count]==a
            count+=1
            result.append(('',*asset(f'calc/{count:02}.svg'),None));continue
        ink,fill=fg,bg
        if k in ('highlight','textcolor','color'):
            color=colors.get(a,a.removeprefix('Src'))
            assert re.fullmatch('[a-fA-F0-9]{6}',color),color
            if k=='color':fg=color;continue
            if k=='highlight':fill=color
            else:ink=color
            a,s=group(s)
        elif k=='answer':ink='0b5a9d'
        elif k=='PoliticsDistractorText':ink='8e2b84'
        elif k not in ('sym','textbf','rare','hyperref','text'):raise ValueError(k)
        result.extend(parse(a,ink,fill,bold or k in ('textbf','answer')))
    return result
for line in tex[tex.index(r'\PoliticsMapOpening{马克思主义'):].splitlines():
    s=line.strip()
    if s.startswith(r'\ClearShipoutPictureFG'):break
    if not s:continue
    if r'\begin{longtblr}' in s:table=True;push('table');continue
    if r'\end{longtblr}' in s:table=False;push('endtable');continue
    if table:
        cells=[]
        for cell in re.split(r'(?<!\\)&',re.sub(r'\\\\\*?$','',s)):
            cell=cell.strip()
            if not cell:continue
            span=re.match(r'\\SetCell\[r=(\d+),c=(\d+)\]\{[^}]*\}',cell)
            cells.append((span.groups() if span else (1,1),parse(cell[span.end():].strip() if span else cell)))
        push('row',cells);continue
    if s.startswith(r'{\small'):push('section',parse(s.replace(r'\color{Muted}','')));continue
    if s=='}':push('close');continue
    if s.startswith('{A-') or r'\appendixcell{' in s:
        a=args(s.split(r'\appendixcell')[-1]);index+=1;push('title',parse(a[0]));push('img',asset(a[2])[0]);continue
    if r'\GaoshuBookmark' in s:s=s[s.index(r'\GaoshuBookmark'):]
    m=re.match(r'\\(\w+)',s);assert m,s[:80]
    k=m[1]
    if k in ('clearpage','fancyhead','fancyfoot','thispagestyle','medskip','gdef','let','renewcommand','PoliticsEndBodyLayout','appendixpair','appendixtriple','noindent'):continue
    a=args(s[m.end():])
    if k in ('treeheading','topic','PoliticsMapOpening','GaoshuBookmark'):
        index+=1
        if k!='PoliticsMapOpening':push(['','title','chapter','section','topic'][toc[index][0]],parse(a[0 if k=='PoliticsMapOpening' else 1]))
    if k in ('PoliticsMapOpening','notesfigure','PoliticsInlineMap'):
        num=a[2 if k=='PoliticsMapOpening' else 0]
        for img in sorted((src/'figures').glob('figure-'+num+'-*.svg')):push('img',asset('figures/'+img.name)[0])
        if k in ('notesfigure','PoliticsInlineMap'):push('caption',parse(a[1]))
    elif k in ('sourcepara','PoliticsPoint','PoliticsSummaryHeading'):
        push(dict(sourcepara='para',PoliticsPoint='point',PoliticsSummaryHeading='summary')[k],parse(a[0]))
    elif k in ('PoliticsAside','PoliticsExercise','PoliticsTaggedCallout','PoliticsSolution','PoliticsCalloutNote'):
        push('open',parse(a[2] if k=='PoliticsTaggedCallout' else '　'.join(a)),a[0] if k=='PoliticsTaggedCallout' else k)
    elif k not in ('treeheading','topic','GaoshuBookmark'):raise ValueError(s[:70])
print(index,len(toc),count,len(blocks),flush=True)
assert index==len(toc)-2 and count==len(formulas)
# Retain bookmark page numbers as reading anchors. Never break a table or callout.
pages=collections.defaultdict(list)
depth=0
for i,k,items in blocks:
    if not depth:
        anchor=toc[i][2]
        pages[anchor].append([])
    pages[anchor][-1].append((i,k,items))
    depth+=(k in ('open','table'))-(k in ('close','endtable'))
    assert depth>=0
assert depth==0
layout={}
keys=sorted(pages)
for start,end in zip(keys,keys[1:]+[699]):
    groups=pages[start]
    for j,chunk in enumerate(groups):
        layout.setdefault(start+j*(end-start)//max(len(groups),end-start),[]).extend(chunk)

guide=(src/'politics-notes.sty').read_text().split(r'\label{politics-guide}',1)[1].split('% The main book',1)[0]
pg=2
layout[2]=[];layout[3]=[]
for row in guide.splitlines():
    line=row.strip()
    if 'label{politics-resources}' in line:pg=3
    if line.startswith(r'\PoliticsGuideRow'):
        a,b=args(line[len(r'\PoliticsGuideRow'):])
        if 'enspace' in a:a='小标题'
        a={r'\PolitExplanationMark':'〔释〕',r'\PoliticsPastPaperMark':'真题',r'\PoliticsEightMark':'肖八',r'\PoliticsFourMark':'肖四'}.get(a,a)
        b=re.sub(r'\\PoliticsGitHubLink\{[^}]*\}',r'\\answer',b)
        layout[pg].append((pg-2,'para',(parse(a+'　'+b),)))
    elif line.startswith(r'{\color') and line.endswith(r'\par}'):
        layout[pg].append((pg-2,'chapter',(parse(line.split(' ',1)[1][:-5]),)))
    elif line and '\u4e00'<=line[0]<='\u9fff':
        layout[pg].append((pg-2,'para',(parse(line),)))
for j,(level,title,target) in enumerate(toc):
    n=4+j*16//len(toc)
    layout.setdefault(n,[]).append((j,'entry',(parse(title),target,level)))
def render(runs):
    out=[];word=[];previous=""
    def finish():
        if word:out.append('<span class="token">'+''.join(word)+'</span>');word.clear()
    for text,fg,bg,bold in runs:
        if bold is None:
            finish();previous=''
            out.append(f'<img class="eq" src="/api/outline/{fg}" style="width:{bg/10.9:.3f}em">')
            continue
        style=('color:#'+fg+';' if fg else '')+('background:#'+bg+';' if bg else '')+('stroke:currentColor;stroke-width:.015;' if bold else '')
        if fg=='8e2b84':style+='border-bottom:1px solid currentColor;'
        for c in text:
            if c.isspace():
                finish();previous='';out.append('<br>' if c=='\n' else ' ');continue
            w,em,d=glyph(c)
            sym=ids.setdefault(c,len(ids))
            if previous and c not in '，。、：；？！）》】」”’％〕．' and previous not in '“‘（《【「〔' and not (c.isascii() and previous.isascii()):
                finish()
            word.append(f'<svg class="letter" style="{style}width:{w:.4f}em;height:1em" viewBox="0 0 {w:.4f} 1"><use href="#p{sym}"/></svg>')
            previous=c
    finish()
    return ''.join(out)
for n,chunk in layout.items():
    ids={};html=[];last=None
    for i,k,a in chunk:
        if i!=last:html.append(f'<div id="mark{i}"></div>');last=i
        if k=='open':
            assert a[1].isalpha()
            html.append(f'<div class="callout {a[1]}"><div class="tag">{render(a[0])}</div>')
        elif k=='close':html.append('</div>')
        elif k=='entry':html.append(f'<a class="entry level{a[2]}" href="#book/politics/{a[1]}">{render(a[0])}</a>')
        elif k=='img':html.append(f'<img class="diagram" src="/api/outline/{a[0]}">')
        elif k=='table':html.append('<div class="tablewrap"><table><tbody>')
        elif k=='endtable':html.append('</tbody></table></div>')
        elif k=='row':
            html.append('<tr>'+''.join(f'<td rowspan="{r}" colspan="{c}">{render(t)}</td>' for (r,c),t in a[0])+'</tr>')
        else:html.append(f'<div class="{k}">{render(a[0])}</div>')
    defs=[]
    for c,sym in ids.items():
        _,em,d=glyph(c)
        defs.append(f'<path id="p{sym}" transform="translate(0 .87) scale({1/em} {-1/em})" d="{d}"/>')
    body='<svg width="0" height="0" style="position:absolute"><defs>'+''.join(defs)+'</defs></svg>'+''.join(html)
    (dest/f'{n}.html.gz').write_bytes(gzip.compress(body.encode(),3))
print('blocks',len(layout),'missing',missing,'gaps',len(set(range(2,699))-set(layout)))
if missing:raise ValueError(missing)
assert set(layout)==set(range(2,699))
Path('books/politics-flow.tmp').write_text(json.dumps(dict(key=dest.name,anchors=sorted(layout),original=book['key'])))

Path('books/politics-flow.tmp').replace('books/politics-flow.json')
