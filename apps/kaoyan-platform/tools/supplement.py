"""Supplement the older catalog snapshot with structured source records."""
from pathlib import Path
import json,sys,re,hashlib,gzip,base64,sqlite3,subprocess,html
from bs4 import BeautifulSoup
import drill,flow,code408
library=Path('../exam-library')
papers=library/'data/sources/exam-library/structured/papers'
folder=Path('books/display')
folder.mkdir(exist_ok=True)
def english():
    db=sqlite3.connect('file:../exam-library/data/question-bank.sqlite3?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    out=Path('books/illustrations');out.mkdir(exist_ok=True)
    figures={};count=0
    for s in ['english1','english2']:
        records=json.load(open('books/drill/'+s+'.json'))
        for year in sorted({r['year'] for r in records}):
            pid=f'kaoyan:{year}-0{s[-1]}'
            ids={x['id']:r['id'] for x,r in zip(db.execute('select id from questions where paper_id=? and in_bank=1 order by ordinal',(pid,)),[r for r in records if r['year']==year],strict=True)}
            for b in db.execute("select * from source_blocks where paper_id=? and role='figure' order by ordinal",(pid,)):
                targets=[b['question_id']] if b['question_id'] else [x[0] for x in db.execute('select question_id from context_source_blocks where block_id=?',(b['id'],))]
                assert targets
                for t in targets:
                    assert ids[t] not in figures
                    figures[ids[t]]=b['id']
                count+=1
    print('English',count,len(figures))
    import english_pdf
    english_pdf.generate(figures,sys.argv[2])
def cs():
    d=papers/'cs408'
    q,a=[json.load(open(d/('2026-'+kind+'.json'))) for kind in ['questions','answers']]
    records=[];rows=[];meta={};images=0
    for i,(x,y,u,v) in enumerate(zip(q['questions'],a['questions'],q['blocks'],a['blocks'],strict=True),1):
        assert str(i)==x['number']==y['number'] and [u['id']]==x['sourceBlocks'] and [v['id']]==y['sourceBlocks']
        key=x['answer']['value'] or ''
        assert key==(y['answer']['value'] or '') and (key in list('ABCD') if i<=40 else not key)
        kind='单选题' if key else '综合应用题'
        title=f'2026 · {kind} · 第 {i} 题'
        uid=hashlib.sha256(('cs408:'+x['id']+title).encode()).hexdigest()[:24]
        records.append(dict(id=uid,material='',subject='cs408',year=2026,title=title,options='ABCD' if key else '',key=key,multi=False))
        for side,body in [('q',u['contentHtml']),('a',('<p>【答案】'+key+'</p>' if key else '')+v['contentHtml'])]:
            doc=BeautifulSoup(body,'html.parser')
            for img in doc.select('img'):
                images+=1
                img['src']='data:image/svg+xml;base64,'+base64.b64encode((d/img['src']).read_bytes()).decode()
            for tag in doc.select('sub,sup'):tag['style']='display:inline-block'
            rows.append((folder/(uid+'-'+side+'.svg.gz'),code408.mark(str(doc))))
    def collect(path,d,tokens,opts):
        k=path.name.split('.')[0]
        w,h=(d[1]+6)*.75,(d[0]+6)*.75
        lines=flow.lines(tokens,.75,w,h)
        assert lines and not d[2],(k,d)
        cuts=None
        if k.endswith('-q') and len(opts)==4:
            cuts=[(opts[0][0]-2)*.75/h]+[(a[0]+a[1]+b[0])*.375/h for a,b in zip(opts,opts[1:])]+[1]
        meta[k]=dict(size=[w,h],lines=lines,cuts=cuts)
    drill.render(rows,collect=collect,spaced=True)
    assert len(records)==47 and len(meta)==94 and images==10
    print('408',len(records),images,sum(bool(v['cuts']) for v in meta.values()))
    (folder/'extra408.json').write_text(json.dumps(meta))
    Path('books/supplement.json').write_text(json.dumps(records,ensure_ascii=False))
if __name__=='__main__':(cs if sys.argv[1]=='cs408' else english)()
