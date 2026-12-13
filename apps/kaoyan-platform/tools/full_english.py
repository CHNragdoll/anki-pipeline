"""Build protected passages from the local full-paper.htm DOM in source order."""
import gzip, hashlib, html, json, re, sys
from pathlib import Path
from bs4 import BeautifulSoup
import drill, flow

out = Path('books/full-english')
out.mkdir(exist_ok=True)
assets, index = {}, {}


def asset(body):
    key = hashlib.sha256(body.encode()).hexdigest()[:24]
    assets[key] = body
    return key

def build(path, records, translations):
    dom = BeautifulSoup(path.read_text(), 'html.parser')
    pending = []
    parallel = iter(translations)
    rows = iter(records)
    for node in dom.select('.paper-section > *:not(section)'):
        classes = node.get('class', [])
        if node.name == 'article':
            r = next(rows)
            number = int(re.search(r'第\s*(\d+)',r['title'])[1])
            assert node.select_one('.question-number')['data-short-number'] == str(number), (path,number)
            kind = 'cloze' if 'is-cloze-choice' in classes else 'order' if 'is-ordering-choice' in classes else 'normal'
            if kind=='cloze': assert r['options']=='ABCD'
            index[r['id']] = dict(before=pending, kind=kind, number=number)
            pending = []
            continue
        if 'paper-section-title' in classes:
            pending.append(dict(title=node.get_text(strip=True)))
            continue
        direction = 'paper-directions' in classes
        zh = next(parallel) if direction or 'paper-passage' in classes else []
        # Diagrams are served once from the existing release illustration store.
        for el in node.select('img,script,style,button,[hidden],.paper-directions-label'):
            el.decompose()
        for el in node.select('.blank'):
            el['style']='display:inline-block;min-width:2.5em;text-align:center;border-bottom:1.4px solid;line-height:1.15;margin:0 .18em'
        for el in node.select('[style]:not(.blank)'):
            del el['style']
        if not node.get_text(strip=True):continue
        body = '<div class="english" style="font-style:'+('italic' if direction else 'normal')+'">'+str(node)+'</div>'
        part=dict(direction=direction,src=asset(body))
        if zh:part['zh']=asset('<div class="english" style="color:#425f78">'+''.join('<p>'+html.escape(t)+'</p>' for t in zh)+'</div>')
        pending.append(part)
    assert not pending and next(rows,None) is None and next(parallel,None) is None, path

def main(en, zh):
    for subject in ['english1','english2']:
        questions=json.loads(Path('books/drill',subject+'.json').read_text())
        for year in sorted({r['year'] for r in questions}):
            name=f'{year}-0{subject[-1]}.html'
            trans=zh/name
            build(en/name,[r for r in questions if r['year']==year],json.loads(trans.read_text()))
    meta={}
    def collect(f,d,tokens,_):
        size=[(d[1]+6)*.75,(d[0]+6)*.75]
        lines=flow.lines(tokens,.75,*size)
        assert lines,f
        meta[f.name.split('.')[0]]=dict(size=size,lines=lines)
    drill.render([(out/(key+'.svg.gz'),body) for key,body in assets.items()],collect=collect)
    tmp=out/'index.tmp'
    tmp.write_bytes(gzip.compress(json.dumps(dict(items=index,assets=meta),separators=(',',':')).encode()))
    tmp.replace(out/'index.json.gz')
    print(len(index),len(meta))

def capture(en, zh):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/Applications/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')
        page=browser.new_page(service_workers='block')
        page.route('**/*',lambda r:r.continue_() if r.request.method=='GET' and r.request.url.startswith('http://localhost:8765/') else r.abort())
        for subject in ('english1','english2'):
            rows=json.loads(Path('books/drill',subject+'.json').read_text())
            for year in sorted({r['year'] for r in rows}):
                code=f'{year}-0{subject[-1]}'
                page.goto('http://localhost:8765/exam-library/practice/full-paper.htm?paper=kaoyan%3A'+code,wait_until='domcontentloaded')
                page.wait_for_selector('article.question-card')
                (en/(code+'.html')).write_text(page.locator('.full-paper-list').inner_html())
                page.click('#paragraph-translation-toggle')
                page.wait_for_selector('.codex-translation-zh')
                blocks=page.evaluate("""()=>[...document.querySelectorAll('.paper-section > .paper-directions,.paper-section > .paper-passage')].map(e=>[...e.querySelectorAll('.codex-translation-zh')].map(x=>x.textContent))""")
                (zh/(code+'.html')).write_text(json.dumps(blocks))
        browser.close()

if __name__=='__main__':
    if len(sys.argv)>1:
        main(*map(Path,sys.argv[1:]))
    else:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as en, TemporaryDirectory() as zh:
            capture(Path(en),Path(zh))
            main(Path(en),Path(zh))
