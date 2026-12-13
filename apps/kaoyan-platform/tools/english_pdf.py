"""Build writing prompts and figures from the exact local PDF release."""
import fitz,hashlib,sys,json,re,gzip
from pathlib import Path
from collections import defaultdict
root=Path('books')
out=root/'illustrations'
def crop(doc,n,rect,scale=1):
    tmp=fitz.open()
    tmp.insert_pdf(doc,from_page=n,to_page=n,links=False,annots=False)
    p=tmp[0]
    for a,b in [(0,rect.y0),(rect.y1,p.rect.height)]:
        p.add_redact_annot((0,a,p.rect.width,b),fill=False)
    p.apply_redactions(images=1,graphics=1,text=0)
    p.set_cropbox(rect)
    svg=p.get_svg_image(matrix=fitz.Matrix(scale,scale),text_as_path=True)
    svg=re.sub(r'\s+data-text="[^"]*"','',svg).replace('</g>\n"/>\n</mask>', '</g>\n</mask>')
    ids={}
    svg=re.sub(r'font_\d+_\d+',lambda m:ids.setdefault(m[0],'g'+str(len(ids))),svg)
    assert not re.search(r'<(?:text|script|title|metadata|desc|foreignObject)\b|data-text|aria-label|href="(?!#|data:image/)',svg,re.I)
    return svg.encode()
def generate_email(source):
    catalog = json.loads((root / 'catalog.json').read_text())['english1-q']
    pdf = Path(source) / 'english1-q.pdf'
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == catalog['key']
    records = json.loads((root / 'drill/english1.json').read_text())
    question, = [r for r in records if r['year'] == 2026 and r['title'].endswith('第 51 题')]
    key = question['id'] + '-q'
    a, b = catalog['pages']['2026']
    doc = fitz.open(pdf)
    page, = [doc[i] for i in range(a-1, b) if 'Hi Li Ming,' in doc[i].get_text()]
    blocks = page.get_text('blocks')
    start, = [z[1] for z in blocks if z[4].strip() == 'Part A']
    end, = [z[1] for z in blocks if z[4].strip() == 'Part B']
    last = max(z[3] for z in blocks if start <= z[1] < end)
    rect = fitz.Rect(76, start-3, 520, last+3)
    scale = 1.25
    svg = crop(doc, page.number, rect, scale)
    rows = []
    for word in page.get_text('words', clip=rect):
        if not rows or word[5:7] != rows[-1][-1][5:7]:
            rows.append([])
        rows[-1].append(word)
    # The printed edition joins the greeting and signature to adjacent text.
    # Keep the original glyphs but restore the email paragraph breaks from full-paper.
    parts = []
    for row in rows:
        if row[0][4] == 'Hi':
            assert [w[4] for w in row[:4]] == ['Hi', 'Li', 'Ming,', 'I']
            parts.extend([(row[:3], True), (row[3:], True)])
        elif row[0][4] == 'Yours,':
            assert len(row) == 2 and row[1][4] == 'Paul'
            parts.extend([(row[:1], True), (row[1:], True)])
        else:
            parts.append((row, False))
    assert sum(split for _, split in parts) == 4
    lines = []
    prev = None
    for row, split in parts:
        br = 2 if split or row[0][5] != prev else 1
        prev = row[0][5]
        left = rect.x0 if br == 2 and not split else row[0][0] - .6
        breaks = [(u[2]+v[0])/2 for u,v in zip(row,row[1:]) if u[2] < v[0]]
        lines.append([(min(w[1] for w in row)-rect.y0-1)*scale,
                      (max(w[3] for w in row)-rect.y0+1)*scale, br,
                      *[(x-rect.x0)*scale for x in [left,*breaks,row[-1][2]+.6]]])
    data = {key:dict(size=[rect.width*scale,rect.height*scale],lines=lines,cuts=None)}
    (root/'display'/(key+'.svg.gz')).write_bytes(gzip.compress(svg,mtime=0))
    (root/'display/writing-email.json').write_text(json.dumps(data))


def generate(figures,source):
    result={};questions={};seen={}
    for subject in ['english1','english2']:
        name=subject+'-q'
        catalog=json.load(open(root/'catalog.json'))[name]
        f=Path(source)/(name+'.pdf')
        assert hashlib.sha256(f.read_bytes()).hexdigest()==catalog['key']
        d=fitz.open(f)
        for r in json.load(open(root/'drill'/(subject+'.json'))):
            uid=r['id']
            if uid not in figures:continue
            a,b=catalog['pages'][str(r['year'])]
            shared=bool(r['options'])
            group=(subject,r['year'],shared)
            if group not in seen:
                if shared:
                    p=d[b-6]
                    blocks=p.get_text('blocks')
                    bottom=min(z[1] for z in blocks if z[4].startswith('\uf35a'))
                    top=max(z[3] for z in blocks if z[3]<bottom)
                    # This page ends option G with an outlined line outside the text layer.
                    if subject=='english1' and r['year']==2011:
                        top=min(o['rect'].y0 for o in p.get_drawings() if top<o['rect'].y0<bottom and 22<o['rect'].width<24)-8
                    assert bottom-top>25
                    raw=crop(d,p.number,fitz.Rect(74,top+3,521,bottom-5))
                    assert raw.count(b'<path')>10
                else:
                    p=next(d[i] for i in range(a-1,b) if d[i].get_images())
                    image,=p.get_image_info()
                    x,y,right,end=image['bbox']
                    blocks=p.get_text('blocks')
                    end=max([end]+[z[3] for z in blocks if end-2<z[1]<780])
                    raw=crop(d,p.number,fitz.Rect(min(x-3,75),y-3,max(right+3,520),end+5))
                    assert b'<image' in raw
                    number=r['title'].split()[-2]
                    start=next(z[1] for z in blocks if z[4].startswith(number+'.'))
                    head=[z for z in blocks if start-1<=z[1]<y-1]
                    if any(z[4].strip()=='Part B' and 0<start-z[1]<35 for z in blocks):
                        head.insert(0,next(z for z in blocks if z[4].strip()=='Part B'))
                    rect=fitz.Rect(76,head[0][1]-3,520,head[-1][3]+3)
                    scale=1.25
                    prompt=crop(d,p.number,rect,scale)
                    assert b'<image' not in prompt
                    words=defaultdict(list)
                    for l,t,rr,bb,word,block,line,_ in p.get_text('words'):
                        if rect.y0<t<rect.y1:
                            words[round(bb)].append((l,t,rr,bb,word,block))
                    lines=[];prev=None
                    for _,row in sorted(words.items()):
                        row.sort()
                        breaks=[(a[2]+b[0])/2 for a,b in zip(row,row[1:]) if a[2]<b[0]]
                        before=2 if row[0][-1]!=prev else 1
                        prev=row[0][-1]
                        left=rect.x0 if before==2 else row[0][0]-.6
                        lines.append([(min(w[1] for w in row)-rect.y0-1)*scale,(max(w[3] for w in row)-rect.y0+1)*scale,before,*[(v-rect.x0)*scale for v in [left,*breaks,row[-1][2]+.6]]])
                    key=uid+'-q'
                    questions[key]=dict(size=[rect.width*scale,rect.height*scale],lines=lines,cuts=None)
                    (root/'display'/(key+'.svg.gz')).write_bytes(gzip.compress(prompt,mtime=0))
                digest=hashlib.sha256(raw).hexdigest()[:24]
                (out/(digest+'.svg.gz')).write_bytes(gzip.compress(raw,mtime=0))
                seen[group]=digest
            result[uid]=seen[group]
    assert len(questions)==44 and len(seen)==61 and result.keys()==figures.keys()
    (root/'display/writing.json').write_text(json.dumps(questions))
    (out/'edition.json').write_text(json.dumps(result))
    generate_email(source)
    print(len(questions),len(seen),len(result))
if __name__=='__main__':generate(json.load(open(out/'index.json')),sys.argv[1])
