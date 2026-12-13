from drill import *
import sqlite3,zipfile
def combined(subject):
    z=zipfile.ZipFile(next(Path('../anki_rebuild/output',subject+'-svg-path-current').glob('*.apkg')))
    db=sqlite3.connect(':memory:')
    db.deserialize(z.read('collection.anki2'))
    keys={}
    for year in range(2010,2027):
        if subject=='management199':
            text=(src/subject/'details'/f'{year}.tex').read_text()
            for n,k in re.findall(r'\\mgsolution\{(\d+)\}\{([A-E])\}',text):keys[year,int(n)]=k
        elif year>=2011:
            for x in json.loads((src/subject/f'{year}.json').read_text())['items']:
                if re.fullmatch('[A-E]',str(x['answer'])):keys[year,int(x['number'])]=x['answer']
    for (fields,) in db.execute('select flds from notes order by id'):
        if fields.count("\x1f")!=2:continue
        title,q,a=fields.split('\x1f')
        match=re.search(r'第\s*(\d+)\s*题',title)
        if not match: continue
        k=keys.get((int(title[:4]),int(match[1])),'')
        def fix(s):
            s=re.sub(r'<button.*?</button>|<metadata[^>]+/>','',s,flags=re.S)
            s=s.replace('<article','<div').replace('</article>','</div>')
            return '<div style="line-height:2">'+s+'</div>'
        yield title,fix(q),fix(a),'ABCDE',k
def english(which):
    db=sqlite3.connect('file:../exam-library/data/question-bank.sqlite3?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    passage={}
    for row in db.execute("select id from papers where category='kaoyan' and id like ? order by year",('%-0'+which,)):
        pid=row[0]; yr=pid.split(':')[1][:4]
        context=[]; last=False
        for b in db.execute('select * from source_blocks where paper_id=? order by ordinal',(pid,)):
            if b['question_id']:
                passage.setdefault(b['question_id'],'\n'.join(context))
                last=True
            elif b['role'] in ('section','content','heading') and b['text']:
                if last or b['role']=='section':context=[]
                last=False
                context.append(b['text'])
        for x in db.execute('select q.*,a.value from questions q left join answers a on a.question_id=q.id where q.paper_id=? and q.in_bank=1 order by q.ordinal',(pid,)):
            ctx=(json.loads(x['context_json'] or '{}') or {}).get('text') or passage.get(x['id'],'')
            choices=list(db.execute('select label,text from options where question_id=? order by default_position',(x['id'],)))
            letters=''.join(re.sub('[^A-H]','',c[0]) for c in choices)
            key=x['value'] or ''
            if len(key)!=1 or len(set(letters))!=len(choices):key=''
            q='<p>'+html.escape(x['stem'] or ('第 '+str(x['number'])+' 空'))+'</p>'+''.join('<p>'+html.escape(l+' '+v)+'</p>' for l,v in choices)
            if not choices:
                raw='\n'.join(r[0] for r in db.execute('select text from source_blocks where question_id=? order by ordinal',(x['id'],)) if r[0])
                if len(raw)>len(x['stem'] or ''):q='<p>'+html.escape(raw)+'</p>'
            a='<p>参考答案　'+html.escape(x['value'])+'</p>' if x['value'] else ''
            if q.count('$')>1:q='<div class="english">'+q+'</div>'
            yield f"{yr} · 英语{which} · 第 {x['number']} 题",q,a,letters,key,(('<div class="english" style="white-space:pre-wrap">' if ctx.count('$')>1 else '<div style="white-space:pre-wrap">')+html.escape(ctx)+'</div>' if ctx else '')
if __name__=='__main__':
    for s in sys.argv[1:]:
        if not s.startswith('english'):raise ValueError('Use outline.py for combined papers')
        build(s,english(s[-1]))
