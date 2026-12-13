"""Render full-paper writing prompts and translation keys from 8765 captures."""
from full_english import asset, assets, out, drill, flow, BeautifulSoup
import json, gzip, html, re, sys
from pathlib import Path


def passage(parts, italic=False):
    body = ''.join('<p>'+html.escape(t.strip())+'</p>' for t in parts if t.strip())
    assert body
    return asset('<div class="english" style="font-style:'+('italic' if italic else 'normal')+'">'+body+'</div>')


def sentence(text, year, number):
    # 2022 has no inline numbers. Anchor by the start of each underlined clause.
    if year == 2022:
        start = ['这也是一场密码','附录列出了','他无法仔细分析','拿破仑战争期间或许','正如密码破译'][number-46]
        assert text.count(start)==1
        text=text[text.index(start):]
    else:
        assert re.search(fr"[（(]{number}[）)]",text),(year,number)
        text=re.split(fr'[（(]{number}[）)]', text)[1]
    count=2 if (year,number)==(2017,47) else 1
    match=re.match(r'(?:[^。！]*[。！]”?)'+'{'+str(count)+'}', text)
    assert match and not re.search(r'[（(]\d{2}[）)]',match[0]), (year,number,text[:70])
    return match[0]


def build(en,zh,opts):
    writing,keys,meta={},{},{}
    for subject in ('english1','english2'):
        rows=json.loads(Path('books/drill',subject+'.json').read_text())
        for year in sorted({r['year'] for r in rows}):
            code=f'{year}-0{subject[-1]}'
            dom=BeautifulSoup((en/(code+'.html')).read_text(),'html.parser')
            text=''.join(json.loads((zh/(code+'.html')).read_text())[-1])
            options=json.loads((opts/('opts'+code+'.json')).read_text())
            for r,q,parts in zip([r for r in rows if r['year']==year],dom.select('article.question-card'),options,strict=True):
                if r['options']:continue
                uid=r['id']
                n=int(q.select_one('.question-number')['data-short-number'])
                assert r['title'].endswith(f'第 {n} 题')
                if year>=2005 and n<46:continue
                if subject=='english2' and n==46:
                    keys[uid]=passage([x[1] for x in parts[1:]])
                elif not q.select_one('.question-stem.paper-directions'):
                    keys[uid]=passage([sentence(text,year,n)])
                else:
                    for tag in q.select('.paper-directions-label,.content-figure,img,button,script,[hidden]'):tag.decompose()
                    blocks=[]
                    for node in q.select('.question-stem,.question-content > *'):
                        if not node.get_text(strip=True):continue
                        email=node.select_one('.practice-email-box')
                        lines=[p.get_text(' ',strip=True) for p in email.select('p')] if email else [node.get_text(' ',strip=True)]
                        blocks.append(dict(id=passage(lines,not email),email=bool(email)))
                    assert blocks
                    writing[uid]=blocks
    print(len(writing),len(keys),flush=True)
    def collect(f,d,tokens,_):
        size=[(d[1]+6)*.75,(d[0]+6)*.75]
        meta[f.name.split('.')[0]]=dict(size=size,lines=flow.lines(tokens,.75,*size))
    drill.render([(out/(k+'.svg.gz'),v) for k,v in assets.items()],collect=collect)
    assert all(m['lines'] for m in meta.values())
    tmp=out/'subjective.tmp'
    tmp.write_bytes(gzip.compress(json.dumps(dict(writing=writing,keys=keys,assets=meta)).encode()))
    tmp.replace(out/'subjective.json.gz')


if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
