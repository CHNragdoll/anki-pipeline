"""Render translations from full-paper with the same protected flow as the passages."""
import gzip, json, html, sys
from pathlib import Path
from full_english import asset, assets, out, drill, flow


def build(folder):
    translations, meta = {}, {}
    for subject in ('english1','english2'):
        rows=json.loads(Path('books/drill',subject+'.json').read_text())
        for year in sorted({r['year'] for r in rows}):
            source=folder/f'opts{year}-0{subject[-1]}.json'
            entries=json.loads(source.read_text())
            for r,parts in zip([r for r in rows if r['year']==year],entries,strict=True):
                if not parts:continue
                options=r['options']
                assert not options or len(parts) in (len(options),len(options)+1),r['title']
                if any(x[4] for x in parts):
                    assert ''.join(x[4].split(':')[-1] for x in parts)==options
                body=''.join('<p>'+html.escape(x[1].strip())+'</p>' for x in parts)
                key=asset('<div class="english" style="color:#425f78">'+body+'</div>')
                translations[r['id']]=dict(id=key,count=len(parts))
    def collect(f,d,tokens,_):
        size=[(d[1]+6)*.75,(d[0]+6)*.75]
        lines=flow.lines(tokens,.75,*size)
        meta[f.name.split('.')[0]]=dict(size=size,lines=lines)
    drill.render([(out/(k+'.svg.gz'),v) for k,v in assets.items()],collect=collect)
    for uid,t in translations.items():
        assert sum(l[2]==2 for l in meta[t['id']]['lines'])==t['count'],uid
    tmp=out/'choices.tmp'
    tmp.write_bytes(gzip.compress(json.dumps(dict(items=translations,assets=meta),separators=(',',':')).encode()))
    tmp.replace(out/'choices.json.gz')
    print('translated',len(translations),'assets',len(meta))

if __name__=='__main__':
    build(Path(sys.argv[1]))
