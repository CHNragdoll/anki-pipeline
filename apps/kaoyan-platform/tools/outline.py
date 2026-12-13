"""Reflow the private deck's existing outline fragments with embedded glyphs."""
import re,gzip,json,zipfile,sys,hashlib
from pathlib import Path
import extra
def pack(s,glyphs,back,starts=None):
    defs,body=s.split('</svg>',1)
    defs=defs[defs.index('<defs>'):]
    if back and 'exam-answer' in body:body=body.split('exam-answer',1)[1]
    content=[];line=[];x=8;y=8
    def flush():
        nonlocal x,y,line
        if not line:return
        baseline=max(h+dy for _,w,h,dy,frag in line)
        for pos,w,h,dy,frag in line:
            content.append(f'<svg x="{pos:.2f}" y="{y+baseline-h-dy:.2f}" width="{w:.2f}" height="{h:.2f}" '+frag)
        y+=baseline+max(0,max(-dy for _,_,_,dy,_ in line))+11
        x=8;line=[]
    for m in re.finditer(r'<svg class="ap-unit" (.*?</svg>)|<span style="display:inline-block;width:([.\d]+)em|</p>|</b>|<br[^>]*>|<div class="choice"|</div>',body,re.S):
        if m[2]:x+=float(m[2])*20
        elif m[1]:
            frag=m[1]
            style=re.search(r' style="width:([.\d]+)em;height:([.\d]+)em;vertical-align:([- .\d]+)em"',frag)
            w,h,dy=[float(z)*20 for z in style.groups()]
            frag=frag.replace(style[0],'').replace(' aria-hidden="true"','')
            if x+w>692:flush()
            if w>684:h*=684/w;w=684
            line.append((x,w,h,dy,frag));x+=w
        elif m[0]=='</b>':x+=9
        else:
            flush()
            if starts is not None and m[0].startswith('<div class="choice"'):starts.append(y-5)
    flush()
    assert content
    if starts is not None:return y+3
    refs=set(re.findall(r'href="([^"]+\.svg)#([^"]+)"',defs))
    paths=''.join(glyphs[k] for k in sorted(set(k for name,k in refs)))
    defs=re.sub(r'href="[^"]+\.svg#','href="#',defs)
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 700 {y+3:.1f}" width="700" height="{y+3:.1f}"><defs>'+paths+'</defs>'+defs+''.join(content)+'</svg>'
    assert '<path' in svg and 'href="_' not in svg and '<text' not in svg
    return svg
def main(subject):
    glyphs={}
    with zipfile.ZipFile(next(Path('../anki_rebuild/output',subject+'-svg-path-current').glob('*.apkg'))) as z:
        for i,name in json.loads(z.read('media')).items():
            if 'glyphs' in name:
                for m in re.finditer('<path id="([^"]+)"[^>]*/>',z.read(i).decode()):glyphs[m[1]]=m[0]
    def render(rows):
        for i,(f,s) in enumerate(rows):
            data=pack(s,glyphs,'-a.svg' in f.name)
            t=f.with_suffix('.pack')
            t.write_bytes(gzip.compress(data.encode(),compresslevel=2,mtime=0));t.replace(f)
            if i%200==0:print(i,flush=True)
    import drill
    drill.render=render
    drill.build(subject,extra.combined(subject))
if __name__=='__main__':
    for name in sys.argv[1:]:main(name)
