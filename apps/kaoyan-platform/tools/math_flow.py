"""Build the reflowing math edition. Run from platform root after tools/math_xdv.sh."""
from pathlib import Path
import gzip,json,sys,re
from playwright.sync_api import sync_playwright
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from vector_delivery import project

src=Path(sys.argv[1])
book=json.load(open('books/notes.json'))['math']
dest=Path('books')/('math-flow-'+book['key'][:16]+'-v3')
dest.mkdir(exist_ok=True)
# Resolve the source glyph transforms before splitting. Use ink bounds to keep
# stacked limits, fraction bars, and vertically ruled tables in one band.
measure="""s=>{
 document.body.innerHTML=s
 const root=document.querySelector('svg'), inv=root.getScreenCTM().inverse(), paths={}, items=[]
 let depth=0,seq=0
 for(const el of root.querySelectorAll('g[id^=page] desc,g[id^=page] use,g[id^=page] rect,g[id^=page] path')){
  if(el.tagName==='desc'){
   if(el.textContent==='math'){if(!depth)seq++;depth++}
   if(el.textContent==='endmath')depth=Math.max(0,depth-1)
   continue
  }
  if(el.closest('clipPath,defs')||el.getAttribute('fill-opacity')==='0'||el.getAttribute('fill')==='none'&&el.tagName==='rect')continue
  const b=el.getBBox(), m=inv.multiply(el.getScreenCTM())
  const corners=[[b.x,b.y],[b.x+b.width,b.y+b.height],[b.x,b.y+b.height],[b.x+b.width,b.y]].map(([x,y])=>new DOMPoint(x,y).matrixTransform(m))
  const xs=corners.map(p=>p.x),ys=corners.map(p=>p.y),x=Math.min(...xs),y=Math.min(...ys),r=Math.max(...xs),bottom=Math.max(...ys)
  if(bottom< -9||y>722)continue
  const style=getComputedStyle(el)
  let ref='',pos=[],geom='',ch=false,base=null
  if(el.tagName==='use'){
   ref=el.href.baseVal.slice(1)
   ch=Number(ref.split('-')[1])>300
   let glyph=document.getElementById(ref),t=m.translate(el.x.baseVal.value,el.y.baseVal.value)
   base=t.f
   while(glyph.tagName==='use'){
    t=t.multiply(glyph.transform.baseVal.consolidate().matrix)
    glyph=document.getElementById(glyph.href.baseVal.slice(1))
   }
   ref=glyph.id
   paths[ref]=glyph.getAttribute('d')
   pos=[t.a,t.d,t.e,t.f]
   if(Math.abs(t.b)+Math.abs(t.c)>.001)geom='<path fill="'+style.fill+'" d="'+paths[ref]+'" transform="matrix('+[t.a,t.b,t.c,t.d,t.e,t.f].join(' ')+')"/>'
  }else if(el.tagName==='rect'){
   geom='<rect x="'+x+'" y="'+y+'" width="'+(r-x)+'" height="'+(bottom-y)+'" fill="'+style.fill+'"/>'
  }else{
   if(/^M0 (4|0)V/.test(el.getAttribute('d'))&&r-x>400&&el.getAttribute('stroke')==='none')continue
   geom='<path d="'+el.getAttribute('d')+'" transform="matrix('+[m.a,m.b,m.c,m.d,m.e,m.f].join(' ')+')" fill="'+style.fill+'" stroke="'+style.stroke+'" stroke-width="'+style.strokeWidth+'"/>'
  }
  items.push({atom:depth?seq:0,x,y,r,b:bottom,ch,ref,pos,geom,base,fill:style.fill})
 }
 return {paths,items}
}"""
def groups(items,lo,hi):
    end=-1e6
    for item in sorted(items,key=lambda a:a[lo]):
        # Adjacent table rules share a boundary with each row.
        if item[lo]>=end+(.12 if lo=='y' else -.08):
            if end>-1e6:yield row
            row=[]
        row.append(item)
        end=max(end,item[hi])
    if items:yield row

def objects(items):
    # TeX markers survive to XDV, so an inline fraction stays atomic even
    # when its numerator, bar and denominator have disjoint ink bounds.
    import itertools
    for atom,group in itertools.groupby(items,key=lambda i:i['atom']):
        run=list(group)
        if atom:
            yield dict(x=min(a['x'] for a in run),r=max(a['r'] for a in run),
                       y=min(a['y'] for a in run),b=max(a['b'] for a in run),
                       ch=False,geom='',base=None,children=run)
        else:
            top=min(a['y'] for a in run)
            bottom=max(a['b'] for a in run)
            for a in (child for obj in run for child in obj.get('children',[obj])):
                if a['geom'].startswith('<rect') and a['b']-a['y']<.8 and a['r']-a['x']<390:
                    a['y']-=5
                    a['b']+=5
                yield a

def render(data):
    parts=[]
    bands=[]
    for row in groups(list(objects(data['items'])),'y','b'):
        def math_band(items):
            return min(a['x'] for a in items)>42 or not any(a['ch'] for a in items)
        if bands and math_band(bands[-1]) and math_band(row) and min(a['y'] for a in row)-max(a['b'] for a in bands[-1])<4.8:
            bands[-1].extend(row)
        else:
            bands.append(row)
    for line in bands:
        if max(i['r'] for i in line)-min(i['x'] for i in line)<.01:
            continue
        top=min(i['y'] for i in line)
        bottom=max(i['b'] for i in line)
        xs=sorted(line,key=lambda i:i['x'])
        wide=bottom-top>54 or any(a.get('children') and a['r']-a['x']>370 for a in line) or any(i['geom'].startswith('<rect') and i['b']-i['y']>12 for i in line) or any(i['geom'].startswith(('<path','<image')) for i in line)
        display=xs[0]['x']>42 or any(a.get('children') and a['r']-a['x']>250 for a in line) and len(line)==1
        wide=wide or display
        paragraph=wide or xs[0]['x']>50 or top>last+9 if parts else True
        if wide:parts.append('<div class="math-run math-figure">')
        elif paragraph or lastwide:parts.append('<div class="math-run">')
        else:parts.append('<wbr>')
        lastwide=wide or xs[-1]['r']<414
        last=bottom
        from statistics import multimode
        bases=multimode(round(a['base'],2) for a in line if a['ch'])
        baseline=bases[0] if bases else bottom-1
        chunks=[line] if wide else list(groups(line,'x','r'))
        runs=[]
        for chunk in chunks:
            han=any(i['ch'] for i in chunk)
            if not runs or han or prevhan:runs.append([])
            runs[-1]+=chunk
            prevhan=han
        # Merge neighbouring glyphs into short runs, without separating math.
        packed=[]
        for unit in runs:
            if packed and max(a['r'] for a in unit)-packed[-1][0]['x']<45 and unit[0]['x']-max(a['r'] for a in packed[-1])<6:
                packed[-1].extend(unit)
            else:packed.append(unit)
        for j,run in enumerate(packed):
            left=min(a['x'] for a in run)
            right=max(a['r'] for a in run)
            gap=min(12,max(0,left-prev)) if j else 0
            prev=right
            if right-left<.01:continue
            inks={}
            geometry=[]
            top=min(a['y'] for a in run)
            bottom=max(a['b'] for a in run)
            for a in (child for obj in run for child in obj.get('children',[obj])):
                if a['geom']:geometry.append(a['geom'])
                elif data['paths'][a['ref']]:
                    ink=project(data['paths'][a['ref']],a['pos'])
                    assert ink
                    inks.setdefault(a['fill'],[]).append(ink)
            for color,paths in inks.items():
                geometry.append('<path transform="scale(.001)" fill="'+color+'" d="'+''.join(paths)+'"/>')
            w=right-left
            h=max(bottom-top,.1)
            parts.append(f'<svg style="width:{w/10.91:.3f}em;margin-left:{gap/10.91:.3f}em;vertical-align:{(baseline-bottom)/10.91:.3f}em" viewBox="{left:.3f} {top:.3f} {w:.3f} {h:.3f}">'+''.join(geometry)+'</svg>')
        parts.append('</div>')
    return ''.join(parts).replace('</div><wbr>','<wbr>')
# The XDV driver omits external graphics. Positions are in the 239-page
# edition's TeX coordinate system, measured at each includegraphics baseline.
placements={
    134:[('advanced/figure-6-3',145.417,123.308,.96631)],
    173:[('triple-projection',291.115,193.153,.25485),
         ('triple-section',326.039,334.354,.17166),
         ('cylindrical-coordinates',326.039,502.848,.53348),
         ('spherical-coordinates',326.039,644.59,.53348)],
    175:[('advanced/triple-projection',7.37,155.777,.34222),
         ('advanced/triple-section',238.733,158.098,.29883)]
}

def figures(n,data):
    if n not in placements:return
    import fitz,base64
    directory=(Path(sys.argv[2]) if len(sys.argv)>2 else src.parent/'tex')/'figures'
    for name,x,b,scale in placements[n]:
        with fitz.open(directory/(name+'.pdf')) as doc:
            page=doc[0]
            w,h=page.rect.width*scale,page.rect.height*scale
            image=page.get_pixmap(matrix=fitz.Matrix(7*scale,7*scale),alpha=True)
            encoded=base64.b64encode(image.tobytes('png')).decode()
        markup=f'<image x="{x}" y="{b-h}" width="{w}" height="{h}" href="data:image/png;base64,{encoded}"/>'
        data['items'].append(dict(x=x,y=b-h,b=b,r=x+w,geom=markup,ch=False,atom=0,base=None))

with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path='/Applications/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')
    page=b.new_page()
    page.route('**/*',lambda r:r.abort())
    for n in list(range(2,194))+[205]+list(range(216,240)):
        if len(sys.argv)>3 and n not in map(int,sys.argv[3:]):continue
        target=dest/f'{n}.flow.gz'
        s=(src/f'{n:03}.svg').read_text()
        data=page.evaluate(measure,s)
        figures(n,data)
        body=render(data)
        assert '<path' in body and not re.search('<(?:text|script|use)|href=(?!"data:image/png;base64,)',body),n
        target.with_suffix('.tmp').write_bytes(gzip.compress(body.encode(),3))
        target.with_suffix('.tmp').replace(target)
        if n%10==0:print(n,flush=True)
    b.close()
