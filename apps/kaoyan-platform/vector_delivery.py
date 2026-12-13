"""Transform trusted, prebuilt MuPDF/dvisvgm assets without changing the viewBox."""
import re
from functools import lru_cache
from xml.etree import ElementTree as ET

SVG = '{http://www.w3.org/2000/svg}'
REF = '{http://www.w3.org/1999/xlink}href'
ET.register_namespace('', SVG[1:-1])
ET.register_namespace('xlink', REF[1:].split('}')[0])
NUMBER = r'[-+]?(?:\d*\.\d+|\d+\.?\d*)(?:[Ee][-+]?\d+)?'
TOK = re.compile(NUMBER + '|[a-zA-Z]')
GLYPH = re.compile(r'(?:g[\da-f]+(?:-\d+)?|(?:fig\d+-)?font_\d+_\d+)')
IDENTITY = (1., 1., 0., 0.)

def transform(node):
    # Only axis-aligned glyphs are merged. Preserve rotated drawings verbatim.
    sx, sy, x, y = IDENTITY
    spec = node.get('transform','')
    for kind, values in re.findall(r'(\w+)\(([^)]*)\)',spec):
        args = list(map(float,re.findall(NUMBER,values)))
        if kind=='matrix':
            a,b,c,d,e,f=args
            if b or c: return None
        elif kind=='scale':
            a,d,e,f=args[0],args[-1],0,0
        elif kind=='translate':
            a,d,e,f=1,1,args[0],args[1] if len(args)>1 else 0
        else: return None
        x+=sx*e
        y+=sy*f
        sx*=a
        sy*=d
    return sx,sy,x+sx*float(node.get('x',0)),y+sy*float(node.get('y',0))

@lru_cache(2048)
def coordinates(d):
    # Axis index per operand, including implicit line segments following M.
    out=[]
    axis=0
    for token in TOK.findall(d):
        if token.isalpha():
            if token not in 'MLHVCQSZT': return None
            cmd=token
            axis=int(cmd=='V')
            out.append(token)
        else:
            out.append((axis,float(token)))
            if cmd not in 'HV': axis^=1
    return out

def project(d,matrix):
    coords=coordinates(d)
    if not coords: return None
    a,b,x,y=matrix
    scales=(a*1000,b*1000)
    bases=(x*1000,y*1000)
    return ' '.join(v if isinstance(v,str) else str(round(v[1]*scales[v[0]]+bases[v[0]])) for v in coords)

def flatten_ink(root):
    """Unpack the placed outline fragments in 199/396 without changing their scale."""
    blocks={'#'+n.get('id'):n for n in root.iter(SVG+'g') if n.get('id','').startswith('_ap_outline_')}
    if not blocks: return
    children=[]
    for box in root:
        if (box.tag!=SVG+'svg' or len(box)!=1 or box[0].tag!=SVG+'use'
            or box[0].get('href') not in blocks or 'viewBox' not in box.attrib):
            children.append(box)
            continue
        block=blocks[box[0].get('href')]
        if not all(n.tag==SVG+'g' and 'transform' in n.attrib and len(n)==1 and n[0].tag==SVG+'use' for n in block):
            children.append(box)
            continue
        x,y,w,h=map(float,box.get('viewBox').split())
        width,height=float(box.get('width')),float(box.get('height'))
        scale=min(width/w,height/h)
        dx=float(box.get('x'))+(width-w*scale)/2-x*scale
        dy=float(box.get('y'))+(height-h*scale)/2-y*scale
        for n in block:
            placed=ET.Element(n.tag, dict(n.attrib))
            placed.set('transform',f'translate({dx} {dy}) scale({scale}) '+n.get('transform'))
            placed.append(n[0])
            children.append(placed)
    root[:]=children
    kept={n.get('href') or n.get(REF) for n in root.iter(SVG+'use')}
    for group in root.iter(SVG+'defs'):
        group[:]=[n for n in group if '#'+n.get('id','') not in blocks or '#'+n.get('id','') in kept]

def compound(raw):
    root=ET.fromstring(raw)
    if b'_ap_outline_' in raw: flatten_ink(root)
    defs={}
    for node in root.iter():
        for k in list(node.attrib):
            if k.startswith(('data-','aria-')): del node.attrib[k]
        key=node.get('id','')
        if GLYPH.fullmatch(key) and node.tag==SVG+'path' and set(node.attrib)=={'id','d'}:
            defs['#'+key]=node.get('d')
        elif GLYPH.fullmatch(key) and node.tag==SVG+'g' and len(node)==0:
            defs['#'+key]=''
    def piece(node):
        if node.get('id') or node.tag not in (SVG+'use',SVG+'path',SVG+'g'): return
        if node.tag==SVG+'g':
            if len(node)!=1 or node[0].tag!=SVG+'use' or set(node[0].attrib)-{'href',REF}: return
            d=defs.get(node[0].get('href') or node[0].get(REF))
        elif node.tag==SVG+'use':
            d=defs.get(node.get('href') or node.get(REF))
        else:
            if 'transform' not in node.attrib: return
            d=node.get('d')
        if d is None: return
        if not d: return ('','')
        if set(node.attrib)-{'transform','x','y','fill','href',REF,'d'}: return
        m=transform(node)
        if m:
            result=project(d,m)
            if result: return node.get('fill'),result

    def rebuild(group):
        children=[]
        pieces=[]
        color=None
        def flush():
            if not pieces: return
            # Interleave disconnected contours, preserving winding and paint groups.
            contours=[c for d in pieces for c in d.split('M') if c.strip()]
            path=ET.Element(SVG+'path',{'transform':'scale(.001)','d':''.join('M'+c for c in contours[::2]+contours[1::2])})
            if color: path.set('fill',color)
            children.append(path)
            pieces.clear()
        for node in group:
            if node.tag in (SVG+'title',SVG+'desc',SVG+'metadata'): continue
            p=piece(node)
            if p is None:
                flush()
                if len(node): rebuild(node)
                children.append(node)
            elif p[1]:
                if color!=p[0] or len(pieces)>=48: flush()
                color=p[0]
                pieces.append(p[1])
        flush()
        group[:]=children
    rebuild(root)
    # Keep ruled lines and other stroked geometry independent of filled
    # contours. Inline their source path so no font lookup is needed.
    for n in root.iter(SVG+'use'):
        key=n.get('href') or n.get(REF)
        if key in defs and not n.get('id') and 'x' not in n.attrib and 'y' not in n.attrib:
            n.tag=SVG+'path'
            n.attrib.pop(REF,None)
            n.attrib.pop('href',None)
            n.set('d',defs[key])
    used={n.get(REF) or n.get('href') for n in root.iter()}
    obsolete=defs.keys()-used
    for group in root.iter(SVG+'defs'):
        group[:]=[n for n in group if '#'+n.get('id','') not in obsolete]
    return ET.tostring(root,encoding='utf-8')
