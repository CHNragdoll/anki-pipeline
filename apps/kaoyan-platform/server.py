"""Single-user loopback service. Never mounts or serves the source library."""
import json, re, gzip, hashlib
from datetime import datetime, timezone, timedelta
from delivery_guard import ReaderGuard
from vector_delivery import compound
from political_paths import protect_flow
from fsrs import Card, Rating, Scheduler

scheduler = Scheduler(desired_retention=.9, enable_fuzzing=False,
    learning_steps=(timedelta(minutes=1),timedelta(minutes=10)),
    relearning_steps=(timedelta(minutes=10),))
from functools import lru_cache
from fastapi.middleware.gzip import GZipMiddleware
from pathlib import Path
from uuid import UUID, uuid5
from contextlib import asynccontextmanager
import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

root = Path('books')
books = json.loads((root/'catalog.json').read_text())

@asynccontextmanager
async def startup(app):
    with psycopg.connect() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS annotations(
          book text, yr int, page int, saved boolean not null, review boolean not null,
          note text not null, edited timestamptz default now(), primary key(book,yr,page))''')
        db.execute('''CREATE TABLE IF NOT EXISTS reading(
          book text, yr int, page int, visited timestamptz default now(), primary key(book,yr))''')
        db.execute("""CREATE TABLE IF NOT EXISTS drill_results(
          uid text primary key,correct boolean not null,edited timestamptz default now())""")
        db.execute("""CREATE SEQUENCE IF NOT EXISTS study_version;
            CREATE TABLE IF NOT EXISTS study_timing(
            subject text,yr int,report bigint,elapsed jsonb NOT NULL,primary key(subject,yr,report));
            CREATE TABLE IF NOT EXISTS study_drafts(
            subject text,yr int,choices jsonb,flags jsonb,seconds int,position int,
            edited timestamptz default now(),version bigint default nextval('study_version'),primary key(subject,yr));
            CREATE TABLE IF NOT EXISTS study_papers(
            id bigserial primary key,subject text,yr int,choices jsonb,flags jsonb,seconds int,position int,
            edited timestamptz default now(),results jsonb);
            CREATE TABLE IF NOT EXISTS study_memos(uid text primary key,star boolean,note text,edited timestamptz default now())""")
        db.execute("""CREATE TABLE IF NOT EXISTS review_cards(
            uid text primary key, card jsonb, due timestamptz NOT NULL DEFAULT now(),
            revision bigint NOT NULL DEFAULT 0);
            CREATE INDEX IF NOT EXISTS review_due ON review_cards(due);
            CREATE TABLE IF NOT EXISTS review_events(
            uid text REFERENCES review_cards(uid), revision bigint, rating int NOT NULL CHECK(rating BETWEEN 1 AND 4),
            reviewed timestamptz NOT NULL, previous jsonb, scheduled jsonb NOT NULL,
            PRIMARY KEY(uid, revision))""")
        db.execute("""INSERT INTO review_cards(uid)
            SELECT DISTINCT coalesce(%s::jsonb->>uid,uid) FROM drill_results WHERE NOT correct AND uid=ANY(%s)
            ON CONFLICT DO NOTHING""",(json.dumps({u:review_id(u) for u in groups}),list(questions)))
        db.execute("""CREATE TABLE IF NOT EXISTS journal(
            id bigserial PRIMARY KEY, uid text NOT NULL, kind text NOT NULL, body text,
            answer text, created timestamptz NOT NULL DEFAULT now(), token uuid UNIQUE,
            photo bytea, reply bigint REFERENCES journal(id));
            ALTER TABLE journal ADD COLUMN IF NOT EXISTS attempt_info jsonb;
            CREATE TABLE IF NOT EXISTS paper_ranges(uid text PRIMARY KEY, parts jsonb NOT NULL);
            CREATE TABLE IF NOT EXISTS excerpt_cards(
                uid text PRIMARY KEY REFERENCES review_cards(uid), owner text NOT NULL,
                prompt text NOT NULL, response text NOT NULL, on_back boolean NOT NULL,
                created timestamptz NOT NULL DEFAULT now());
            CREATE INDEX IF NOT EXISTS journal_thread ON journal(uid,created);
            CREATE UNIQUE INDEX IF NOT EXISTS journal_legacy ON journal(uid,kind) WHERE kind IN ('原笔记','历史核对');
            INSERT INTO journal(uid,kind,body,created)
            SELECT uid,'原笔记',note,edited FROM study_memos m WHERE note<>'' AND NOT EXISTS
             (SELECT FROM journal j WHERE j.uid=m.uid AND j.kind='笔记') ON CONFLICT DO NOTHING;
            INSERT INTO journal(uid,kind,body,created)
            SELECT uid,'历史核对',CASE WHEN correct THEN '正确' ELSE '错误' END,edited FROM drill_results d
             WHERE NOT EXISTS (SELECT FROM journal j WHERE j.uid=d.uid AND j.kind='核对答案')
             AND NOT EXISTS (SELECT FROM study_papers p WHERE p.edited=d.edited AND p.choices ? d.uid)
             ON CONFLICT DO NOTHING""")
    yield

app = FastAPI(lifespan=startup,docs_url=None,redoc_url=None,openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=2048, compresslevel=2)
app.add_middleware(ReaderGuard)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=['localhost','127.0.0.1'])

notes = json.loads((root/'notes.json').read_text()) if (root/'notes.json').is_file() else {}

flow_index=root/'politics-flow.json'
political=json.loads(flow_index.read_text()) if flow_index.exists() else None
if political and political['original'] != notes['politics']['key']:
    raise RuntimeError('Rebuild political notes for this edition')

@lru_cache(maxsize=48)
def render_asset(path: Path):
    raw = gzip.decompress(path.read_bytes())
    protected = protect_flow(raw) if path.name.endswith('.html.gz') else compound(raw)
    return gzip.compress(protected, compresslevel=2)

@app.get('/api/outline/{asset}')
def outline(asset:str):
    if not political or not re.fullmatch(r'[a-zA-Z0-9.-]+\.svg',asset):
        raise HTTPException(404)
    path=root/political['key']/(asset+'.gz')
    if not path.is_file(): raise HTTPException(404)
    return Response(render_asset(path),media_type='image/svg+xml',headers={
        'Content-Encoding':'gzip','Content-Security-Policy':"default-src 'none'; img-src data:; sandbox"})

@app.get('/api/political/math/{page}')
def math_flow(page:int):
    if not (2<=page<=193 or page==205 or 216<=page<=239):raise HTTPException(404)
    file=root/('math-flow-'+notes['math']['key'][:16]+'-v3')/f'{page}.flow.gz'
    if not file.is_file():raise HTTPException(404)
    return Response(file.read_bytes(),media_type='text/html',headers={
        'Content-Encoding':'gzip','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; sandbox",
        'X-Content-Type-Options':'nosniff','Cache-Control':'private, no-cache'})

@app.get('/api/political/{page}')
def note_blocks(page:int):
    if not political or page not in political['anchors']:raise HTTPException(404)
    file=root/political['key']/f'{page}.html.gz'
    return Response(render_asset(file),media_type='text/plain',headers={
        'Content-Encoding':'gzip','Cache-Control':'no-cache','X-Content-Type-Options':'nosniff'})

@app.get('/api/notes')
def note_index():
    return {key: {'total':item['total'], 'toc':item['toc']} for key,item in notes.items()}

def locate(book, year, page):
    if book.startswith('notes-'):
        note = notes.get('math' if book=='notes-math-review' else book[6:])
        if not note or year != 2027 or not 1 <= page <= note['total']:
            raise HTTPException(404)
        return root/note['key']/f'{page}.svg.gz'

    item = books.get(book)
    bounds = item and item['pages'].get(str(year))
    if not bounds or not 1 <= page <= bounds[1]-bounds[0]+1:
        raise HTTPException(404)
    return root/item['key']/f'{bounds[0]+page-1}.svg.gz'

@app.get('/api/cover/{subject}/{year}')
def cover(subject:str, year:int):
    book = subject+'-q'
    if book not in books or year not in papers.get(subject, {}):
        raise HTTPException(404)
    first = locate(book, year, 1)
    thumb = root/'shelf'/f'{book}-{year}.webp'
    if thumb.is_file() and thumb.stat().st_mtime >= max(first.stat().st_mtime, (root/'catalog.json').stat().st_mtime):
        return Response(thumb.read_bytes(), media_type='image/webp', headers={'X-Content-Type-Options':'nosniff'})
    return svg(book,year,1)

@app.get('/api/catalog')
def catalog():
    return {k:{y:b-a+1 for y,(a,b) in v['pages'].items()} for k,v in books.items()}

@app.get('/api/svg/{book}/{year}/{page}')
def svg(book: str, year: int, page: int):
    if book in ('notes-math','notes-math-review') and (2<=page<=193 or page==205 or 216<=page<=239):raise HTTPException(404)
    if book=='notes-politics' and 2<=page<=698:
        raise HTTPException(404)
    return Response(render_asset(locate(book,year,page)),media_type='image/svg+xml',
        headers={'Content-Encoding':'gzip','Content-Security-Policy':"default-src 'none'; img-src data:; style-src 'unsafe-inline'; sandbox",
                 'X-Content-Type-Options':'nosniff','Cache-Control':'private, no-cache'})

class Mark(BaseModel):
    saved: bool
    review: bool
    note: str = Field(max_length=4000)

@app.get('/api/state')
def state():
    with psycopg.connect(row_factory=dict_row) as db:
        return {'marks':db.execute('SELECT * FROM annotations ORDER BY edited DESC').fetchall(),
                'reading':db.execute('SELECT * FROM reading ORDER BY visited DESC').fetchall()}

@app.put('/api/state/{book}/{year}/{page}')
def save(book: str, year: int, page: int, x_study: str=Header(), mark: Mark|None=None):
    if x_study!='local':
        raise HTTPException(403)
    locate(book,year,page)
    key=(book,year,page)
    with psycopg.connect() as db:
        if mark is None:
            db.execute('''INSERT INTO reading(book,yr,page) VALUES (%s,%s,%s)
              ON CONFLICT(book,yr) DO UPDATE SET page=excluded.page, visited=now()''',key)
        elif mark.saved or mark.review or mark.note:
            db.execute('''INSERT INTO annotations(book,yr,page,saved,review,note) VALUES (%s,%s,%s,%s,%s,%s)
              ON CONFLICT(book,yr,page) DO UPDATE SET saved=excluded.saved,review=excluded.review,
              note=excluded.note,edited=now()''',(*key,mark.saved,mark.review,mark.note))
        else:
            db.execute('DELETE FROM annotations WHERE book=%s AND yr=%s AND page=%s',key)
    return {'ok':True}

drill=root/'drill'
questions={}
papers={}
for file in [*sorted(drill.glob('*.json')), *root.glob('supplement.json')]:
    for row in json.loads(file.read_text()):
        uid=row['id']
        if uid in questions: raise ValueError('duplicate question '+uid)
        questions[uid]=row
        papers.setdefault(row['subject'],{}).setdefault(row['year'],[]).append(uid)

for years in papers.values():
    for ids in years.values():
        def number(uid):
            m=re.search(r'第\s*(\d+)\s*题',questions[uid]['title'])
            return int(m[1]) if m else 0
        if all(number(uid) for uid in ids):ids.sort(key=number)

@app.get('/api/drill')
def index():
    return {s:{y:len(ids) for y,ids in years.items()} for s,years in papers.items()}

english_dir = root/'full-english'
english_index = english_dir/'index.json.gz'
english = json.loads(gzip.decompress(english_index.read_bytes())) if english_index.exists() else {'items':{}, 'assets':{}}

translation_file=english_dir/'choices.json.gz'
translations={}
if translation_file.exists():
    data=json.loads(gzip.decompress(translation_file.read_bytes()))
    english['assets'].update(data['assets'])
    translations={u:dict(id=t['id'],**data['assets'][t['id']]) for u,t in data['items'].items()}

subjective_file=english_dir/'subjective.json.gz'
subjective=json.loads(gzip.decompress(subjective_file.read_bytes())) if subjective_file.exists() else dict(assets={},writing={},keys={})
english['assets'].update(subjective['assets'])
writing=subjective['writing']
translation_keys=subjective['keys']

@app.get('/api/drill/{subject}/{year}')
def paper(subject:str,year:int):
    ids=papers.get(subject,{}).get(year)
    if not ids:raise HTTPException(404)
    with psycopg.connect() as db:
        history=dict(db.execute('SELECT uid,correct FROM drill_results WHERE uid=ANY(%s)',(ids,)))
    rows = [question_item(u,history.get(u)) for u in ids]
    if subject in ('english1','english2') and all(u in english['items'] for u in ids):
        for row in rows:
            row['full'] = full_section(row['id'])
    return JSONResponse(rows)

def full_section(uid):
    section = english['items'][uid]
    blocks = []
    for part in section['before']:
        block = dict(part)
        for key in ('src','zh'):
            if key in part:
                asset = part[key]
                block[key] = dict(id=asset, **english['assets'][asset])
        blocks.append(block)
    return {**section, 'before':blocks, 'translation':translations.get(uid),
            'writing':[dict(block,**english['assets'][block['id']]) for block in writing.get(uid,[])] or None}

def question_item(u,correct=None):
    return dict(id=u,title=questions[u]['title'],options=questions[u]['options'],
        multi=questions[u]['multi'],material=bool(questions[u].get('material')) and not (u in figures and not questions[u]['options']),
        answer=u in translation_keys or u+'-a' in display or u+'-a' in layout['sizes'],correct=correct,**geometry(questions[u]))

@app.get('/api/item/{uid}/{side}')
def image(uid:str,side:str):
    row=questions.get(uid)
    if side=='a' and uid in translation_keys:
        uid,side=translation_keys[uid],'p'
    if side=='p' and uid in english['assets']:
        return Response(render_asset(english_dir/(uid+'.svg.gz')),media_type='image/svg+xml',headers={
            'Content-Encoding':'gzip','Content-Security-Policy':"default-src 'none'; sandbox",
            'X-Content-Type-Options':'nosniff','Cache-Control':'private, max-age=86400, immutable'})
    if row and side=='f' and uid in figures:
        file=root/'illustrations'/(figures[uid]+'.svg.gz')
        return Response(render_asset(file),media_type='image/svg+xml',headers={
            'Content-Encoding':'gzip','Content-Security-Policy':"default-src 'none'; img-src data:; sandbox",
            'X-Content-Type-Options':'nosniff','Cache-Control':'private, no-cache'})
    if not row or side not in ('q','a','m'):raise HTTPException(404)
    if side=='m':uid=row.get('material','')
    key=uid+'-'+side
    file=(root/'limits' if key in limits else root/'display' if key in display else root/'spaced' if key in spaced else root/'stacked' if key in stacked else root/'code408' if key in code408 else drill)/(uid+'-'+side+'.svg.gz')
    if not file.is_file():raise HTTPException(404)
    return Response(render_asset(file),media_type='image/svg+xml',headers={
        'Content-Encoding':'gzip','Content-Security-Policy':"default-src 'none'; img-src data:; sandbox",
        'X-Content-Type-Options':'nosniff','Cache-Control':'private, max-age=86400, immutable'})

@app.get('/api/item/{uid}/answer/key')
def preview_key(uid:str):
    row=questions.get(uid)
    if not row or not row['options'] or not row['key']:raise HTTPException(404)
    return JSONResponse({'key':row['key']}, headers={'Cache-Control':'private, no-store'})

class Attempt(BaseModel):
    choice:str=Field(max_length=10)
    answer:str=Field(default="",max_length=6000)

@app.post('/api/check/{uid}')
def check(uid:str,attempt:Attempt,x_study:str=Header()):
    if x_study!='local':raise HTTPException(403)
    row=questions.get(uid)
    if not row:raise HTTPException(404)
    choice=attempt.choice
    if row['key']:
        if (not choice or len(set(choice))!=len(choice) or not set(choice)<=set(row['options'])
            or (not row['multi'] and len(choice)!=1)):raise HTTPException(422)
        correct=''.join(sorted(choice))==row['key']
    else:
        if choice not in ('yes','no'):raise HTTPException(422)
        correct=choice=='yes'
    with psycopg.connect() as db:
        db.execute('''INSERT INTO drill_results(uid,correct) VALUES(%s,%s)
        ON CONFLICT(uid) DO UPDATE SET correct=excluded.correct,edited=now()''',(uid,correct))
        db.execute("INSERT INTO journal(uid,kind,body,answer) VALUES(%s,'核对答案',%s,%s)",
                   (uid,'正确' if correct else '错误',choice if row['key'] else attempt.answer))
        if not correct:enqueue(db,uid)
    return dict(correct=correct,key=row['key'])

layout=json.loads((root/'layout.json').read_text())

@lru_cache(maxsize=3)
def flow(subject):
    file=root/(subject+'.flow.gz')
    return json.loads(gzip.decompress(file.read_bytes())) if file.exists() else {}

code408=json.loads((root/'code408/index.json').read_text())

stacked={k:v for f in (root/'stacked').glob('*.json') for k,v in json.loads(f.read_text()).items()}
spaced={k:v for f in (root/'spaced').glob('*.json') for k,v in json.loads(f.read_text()).items()}
safe=json.loads(gzip.decompress((root/'safe.gz').read_bytes())) if (root/'safe.gz').exists() else {}
display={k:v for f in (root/'display').glob('*.json') for k,v in json.loads(f.read_text()).items()}
bounds=json.loads(gzip.decompress((root/'display-bounds.gz').read_bytes())) if (root/'display-bounds.gz').exists() else {}
limits={k:v for f in (root/'limits').glob('*.json') for k,v in json.loads(f.read_text()).items()}
if limits:
    display.update(limits)
    for k in limits:bounds.pop(k,None)
    bounds.update(json.loads(gzip.decompress((root/'limits-bounds.gz').read_bytes())))
figfile=root/'illustrations/edition.json'
figures=json.loads(figfile.read_text()) if figfile.exists() else {}
# Scope a shared diagram to one paper, even when identical art is reused.
def diagram_groups():
    groups={}
    for subject in ('english1','english2'):
        for ids in papers.get(subject,{}).values():
            by_figure={}
            for uid in ids:
                if uid in figures and questions[uid]['options'] and uid in english['items']:
                    by_figure.setdefault(figures[uid],[]).append(uid)
            for members in by_figure.values():
                if len(members)>1:
                    for uid in members:groups[uid]=members
    return groups

groups=diagram_groups()
def review_id(uid):
    return groups[uid][0] if uid in groups else uid

def geometry(row):
    uid=row['id']
    sizes,lines={},{}
    cuts=layout['cuts'].get(uid)
    for side in 'qam':
        k=(row.get('material','') if side=='m' else uid)+'-'+side
        entry=display.get(k) or spaced.get(k) or stacked.get(k) or code408.get(k)
        if entry:
            sizes[side]=entry['size']
            lines[side]=entry['lines']
            if side=='q':cuts=entry['cuts']
        else:
            sizes[side]=layout['sizes'].get(k)
            lines[side]=flow(row['subject']).get(k)
        if k in display:lines[side]=bounds.get(k,lines[side])
        elif k in safe:lines[side]=safe[k]
    if uid in translation_keys:
        translated=english['assets'][translation_keys[uid]]
        sizes['a'],lines['a']=translated['size'],translated['lines']
    return dict(figure=uid in figures,sizes=sizes,lines=lines,cuts=cuts)

class Sheet(BaseModel):
    elapsed:dict[str,int]|None=None
    choices:dict[str,str]
    flags:list[str]
    seconds:int=Field(ge=0,le=31536000)
    position:int=Field(ge=0)
    version:int=Field(ge=0)
    submit:bool=False

def grade(ids,choices):
    results={}
    for uid in ids:
        key=questions[uid]['key']
        value=choices.get(uid,'')
        results[uid]={'key':key,'correct':(value==key if key else value=='yes') if value in ('yes','no') or (key and value) else None}
    return results

@app.get('/api/sheet/{subject}/{year}')
def current_sheet(subject:str,year:int):
    with psycopg.connect(row_factory=dict_row) as db:
        return db.execute('SELECT d.*,t.elapsed FROM study_drafts d LEFT JOIN study_timing t ON t.subject=d.subject AND t.yr=d.yr AND t.report=0 WHERE d.subject=%s AND d.yr=%s',(subject,year)).fetchone()

@app.put('/api/sheet/{subject}/{year}')
def save_sheet(subject:str,year:int,data:Sheet,x_study:str=Header()):
    if x_study!='local':raise HTTPException(403)
    ids=papers.get(subject,{}).get(year)
    if not ids:raise HTTPException(404)
    if data.position>=len(ids) or not set(data.flags+list(data.choices))<=set(ids):raise HTTPException(422)
    if data.elapsed is not None:
        allowed=set(ids)|{'part-'+u for u in ids if english['items'].get(u,{}).get('before')}
        if not data.elapsed.keys()<=allowed or any(t<0 or t>31536000 for t in data.elapsed.values()):
            raise HTTPException(422)
    for uid,v in data.choices.items():
        r=questions[uid]
        if r['key']:
            if not v or not set(v)<=set(r['options']) or len(set(v))!=len(v) or (not r['multi'] and len(v)>1):raise HTTPException(422)
            data.choices[uid]=''.join(sorted(v))
        elif v not in ('yes','no') and (not v.strip() or len(v)>6000):raise HTTPException(422)
    with psycopg.connect() as db:
        db.execute('SELECT pg_advisory_xact_lock(hashtext(%s))',(subject+str(year),))
        old=db.execute('SELECT version FROM study_drafts WHERE subject=%s AND yr=%s',(subject,year)).fetchone()
        if data.version!=(old[0] if old else 0):raise HTTPException(409)
        params=(subject,year,json.dumps(data.choices),json.dumps(data.flags),data.seconds,data.position)
        if data.elapsed is not None:
            db.execute('''INSERT INTO study_timing VALUES (%s,%s,0,%s)
                ON CONFLICT(subject,yr,report) DO UPDATE SET elapsed=excluded.elapsed''',
                (subject,year,json.dumps(data.elapsed)))
        if not data.submit:
            version=db.execute('''INSERT INTO study_drafts(subject,yr,choices,flags,seconds,position)
                VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(subject,yr) DO UPDATE SET
                choices=excluded.choices,flags=excluded.flags,seconds=excluded.seconds,position=excluded.position,
                edited=now(),version=nextval('study_version') RETURNING version''',params).fetchone()[0]
            return {'version':version}
        results=grade(ids,data.choices)
        n=db.execute('''INSERT INTO study_papers(subject,yr,choices,flags,seconds,position,results)
             VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING id''',(*params,json.dumps(results))).fetchone()[0]
        for uid,result in results.items():
            if result['correct'] is not None:
                db.execute('''INSERT INTO drill_results(uid,correct) VALUES(%s,%s)
                    ON CONFLICT(uid) DO UPDATE SET correct=excluded.correct,edited=now()''',(uid,result['correct']))
                if not result['correct']:enqueue(db,uid)
        db.execute('UPDATE study_timing SET report=%s WHERE subject=%s AND yr=%s AND report=0',(n,subject,year))
        db.execute('DELETE FROM study_drafts WHERE subject=%s AND yr=%s',(subject,year))
        return {'id':n}

@app.get('/api/report/{n}')
def report(n:int):
    with psycopg.connect(row_factory=dict_row) as db:
        r=db.execute('SELECT p.*,t.elapsed FROM study_papers p LEFT JOIN study_timing t ON t.subject=p.subject AND t.yr=p.yr AND t.report=p.id WHERE p.id=%s',(n,)).fetchone()
        if not r:raise HTTPException(404)
        return r

class Memo(BaseModel):
    star:bool
    note:str|None=Field(default=None,max_length=4000)

@app.put('/api/memo/{uid}')
def memo(uid:str,data:Memo,x_study:str=Header()):
    if x_study!='local':raise HTTPException(403)
    if uid not in questions:raise HTTPException(404)
    with psycopg.connect() as db:
        db.execute('''INSERT INTO study_memos(uid,star,note) VALUES(%s,%s,%s)
            ON CONFLICT(uid) DO UPDATE SET star=excluded.star''',(uid,data.star,''))
        if data.note and data.note.strip():
            original=db.execute("SELECT note FROM study_memos WHERE uid=%s FOR UPDATE",(uid,)).fetchone()[0]
            if original!=data.note:
                db.execute("INSERT INTO journal(uid,kind,body) VALUES(%s,'笔记',%s)",(uid,data.note))
                db.execute("UPDATE study_memos SET note=%s,edited=now() WHERE uid=%s",(data.note,uid))
    return {'ok':True}

@app.get('/api/desk')
def desk():
    with psycopg.connect(row_factory=dict_row) as db:
        progress=db.execute('''SELECT uid,correct,star,note,greatest(r.edited,m.edited) edited
           FROM drill_results r FULL JOIN study_memos m USING(uid)
           WHERE correct IS NOT NULL OR star OR note<>'' ORDER BY edited DESC''').fetchall()
        for r in progress:
            q=questions.get(r['uid'])
            if q:r.update(subject=q['subject'],year=q['year'],title=q['title'])
        return dict(reviews=review_counts(db),progress=[r for r in progress if 'subject' in r],
            drafts=db.execute('SELECT subject,yr,seconds,edited,(SELECT count(*) FROM jsonb_object_keys(choices)) AS answered FROM study_drafts ORDER BY edited DESC').fetchall(),
            reports=db.execute("SELECT id,subject,yr,seconds,edited,(SELECT count(*) FROM jsonb_each(results) WHERE value->>'correct'='true') AS score FROM study_papers ORDER BY id DESC").fetchall())

def enqueue(db,uid):
    # A second mistake makes a scheduled card due again, without discarding its memory state.
    db.execute("""INSERT INTO review_cards(uid) VALUES(%s) ON CONFLICT(uid)
        DO UPDATE SET due=now(),revision=review_cards.revision+1
        WHERE review_cards.due>now()""",(review_id(uid),))

def review_counts(db):
    return db.execute("""SELECT count(*) AS total,count(*) FILTER (WHERE due<=now()) AS due,
        min(due) AS first_due,min(due) FILTER (WHERE due>now()) AS upcoming,
        (SELECT count(*) FROM review_events WHERE reviewed>=date_trunc('day',now(),'Asia/Shanghai')) AS done
        FROM review_cards WHERE uid=ANY(%s) OR uid IN (SELECT uid FROM excerpt_cards)""",(list(questions),)).fetchone()

def restore(row,now):
    return Card.from_dict(row['card']) if row['card'] else Card(card_id=int(hashlib.sha256(row['uid'].encode()).hexdigest()[:14],16),due=now)

def review_source(owner):
    if owner.startswith(('math:', 'politics:')):
        volume,page,*_=owner.split(':')
        return dict(subject=volume,year=0,title=f'第 {page} 页')
    return questions[owner]

@app.get('/api/review-library')
def review_library():
    with psycopg.connect(row_factory=dict_row) as db:
        rows=db.execute("""SELECT c.uid,x.owner,x.prompt,c.due,c.due<=now() AS ready,r.correct,r.edited AS answered_at,
            coalesce(m.star,false) AS star,coalesce(m.note,'') AS note,
            coalesce(h.times,0) AS times,h.last_seen,h.last_rating
            FROM review_cards c LEFT JOIN excerpt_cards x USING(uid) LEFT JOIN drill_results r USING(uid)
            LEFT JOIN study_memos m USING(uid)
            LEFT JOIN (SELECT uid,count(*) AS times,max(reviewed) AS last_seen,
                (array_agg(rating ORDER BY reviewed DESC))[1] AS last_rating
                FROM review_events GROUP BY uid) h USING(uid)
            WHERE c.uid=ANY(%s) OR x.owner IS NOT NULL ORDER BY c.due,c.uid""",(list(questions),)).fetchall()
        members=[u for r in rows for u in groups.get(r['uid'],[])]
        stats={z['uid']:z for z in db.execute('''SELECT uid,correct,r.edited,star,note FROM drill_results r
            FULL JOIN study_memos USING(uid) WHERE uid=ANY(%s)''',(members,))} if members else {}
        for r in rows:
            q=review_source(r['owner'] or r['uid'])
            r.update(subject=q['subject'],year=q['year'],title=q['title'])
            if r['owner']:
                r['note']=r['prompt'] or '摘录卡片'
            if r['uid'] in groups:
                ids=groups[r['uid']]
                nums=[english['items'][u]['number'] for u in ids]
                wrong=[n for n,u in zip(nums,ids) if stats.get(u,{}).get('correct') is False]
                r.update(members=ids,title=f'第 {nums[0]}–{nums[-1]} 题 · 共用图',wrong=wrong,
                    correct=not wrong,answered_at=max((stats[u]['edited'] for u in ids if stats.get(u,{}).get('edited')),default=None),
                    star=any(stats.get(u,{}).get('star') for u in ids),
                    note=' · '.join(stats[u]['note'] for u in ids if stats.get(u,{}).get('note')))
        return rows

@app.get('/api/reviews')
def review_queue(uid:str='',subject:str='',free:bool=False):
    with psycopg.connect(row_factory=dict_row) as db:
        uid=review_id(uid)
        counts=review_counts(db)
        if subject and subject not in papers:raise HTTPException(404)
        ids=[k for k,q in questions.items() if not subject or q['subject']==subject]
        if not subject or subject in ('math','politics'):
            ids.extend(x['uid'] for x in db.execute("SELECT uid FROM excerpt_cards WHERE split_part(owner,':',1) IN ('math','politics') AND (%s='' OR split_part(owner,':',1)=%s)",(subject,subject)))
        ids.extend(x['uid'] for x in db.execute('SELECT uid FROM excerpt_cards WHERE owner=ANY(%s)',(ids,)))
        if subject:
            counts.update(db.execute("""SELECT count(*) AS total,count(*) FILTER(WHERE due<=now()) AS due,
                min(due) FILTER(WHERE due>now()) AS upcoming FROM review_cards WHERE uid=ANY(%s)""",(ids,)).fetchone())
        row=db.execute("""SELECT * FROM review_cards WHERE (due<=now() OR %s)
            AND uid=ANY(%s) AND (%s='' OR uid=%s) ORDER BY due,uid LIMIT 1""",(free,ids,uid,uid)).fetchone()
        if not row:return dict(counts=counts)
        uid=row['uid']
        excerpt=None
        owner=uid
        if uid not in questions:
            excerpt=db.execute('SELECT x.*,p.parts FROM excerpt_cards x JOIN paper_ranges p USING(uid) WHERE uid=%s',(uid,)).fetchone()
            owner=excerpt['owner']
            for part in excerpt['parts'] if owner in questions else []:
                _,asset,side,*_=part['anchor'].split(':')
                if side=='p':part['geometry']=english['assets'][asset]
                elif side!='f':
                    g=geometry(questions[asset])
                    if g['sizes'][side]:part['geometry']=dict(size=g['sizes'][side],lines=g['lines'][side])
        q=review_source(owner)
        now=datetime.now(timezone.utc)
        card=restore(row,now)
        intervals=[round((scheduler.review_card(card,r,review_datetime=now)[0].due-now).total_seconds()) for r in Rating]
        item=dict(id=uid,options='',title=q['title']) if excerpt else question_item(uid)
        group=[dict(question_item(u),full=full_section(u),key=questions[u]['key']) for u in groups.get(uid,[])]
        if uid in writing or uid in translation_keys:item['full']=full_section(uid)
        history=db.execute("""SELECT reviewed,rating,scheduled->>'due' AS due,scheduled->>'response' AS answer,
            scheduled->'answers' AS answers,scheduled->'seconds' AS seconds,'间隔复习' AS kind,
            scheduled->>'attempt' AS attempt FROM review_events WHERE uid=%s""",(uid,)).fetchall()
        rated=set()
        for event in history:
            token=event.pop('attempt')
            if token:rated.add(uuid5(UUID(token),uid) if uid in groups else UUID(token))
        attempts=db.execute("""SELECT created AS reviewed,answer,attempt_info->'answers' AS answers,
            attempt_info->'seconds' AS seconds,kind,token FROM journal
            WHERE uid=%s AND kind IN ('复习作答','自由练习')""",(uid,)).fetchall()
        history.extend(e for e in attempts if e.pop('token') not in rated)
        history.sort(key=lambda e:e['reviewed'],reverse=True)
        return dict(due=row["due"],counts=counts,history=history,group=group,q=item,excerpt=excerpt,subject=q['subject'],year=q['year'],key='' if excerpt else q['key'],
            n=papers[q['subject']][q['year']].index(owner) if q['year'] else int(owner.split(':')[1])-1,revision=row['revision'],intervals=intervals)

def validate_group(uid,answers):
    if not answers:return
    if uid not in groups or any(u not in groups[uid] or len(v)!=1 or v not in questions[u]['options'] for u,v in answers.items()):
        raise HTTPException(422)

class Review(BaseModel):
    token:UUID|None=None
    seconds:int|None=Field(default=None,ge=0,strict=True)
    answers:dict[str,str]=Field(default_factory=dict)
    answer:str=Field(default="",max_length=6000)
    rating:int=Field(ge=1,le=4,strict=True)
    revision:int=Field(ge=0,strict=True)

@app.post('/api/reviews/{uid}')
def rate(uid:str,data:Review,x_study:str=Header()):
    if x_study!='local':raise HTTPException(403)
    with psycopg.connect(row_factory=dict_row) as db:
        if uid not in questions and not db.execute('SELECT 1 FROM excerpt_cards WHERE uid=%s',(uid,)).fetchone():raise HTTPException(404)
        row=db.execute('SELECT * FROM review_cards WHERE uid=%s FOR UPDATE',(uid,)).fetchone()
        now=datetime.now(timezone.utc)
        if not row or row['revision']!=data.revision or row['due']>now:raise HTTPException(409)
        validate_group(uid,data.answers)
        updated,_=scheduler.review_card(restore(row,now),Rating(data.rating),review_datetime=now)
        state=json.dumps(updated.to_dict())
        db.execute("""INSERT INTO review_events(uid,revision,rating,reviewed,previous,scheduled)
            SELECT uid,revision,%s,%s,card,%s FROM review_cards WHERE uid=%s""",(data.rating,now,json.dumps(dict(updated.to_dict(),response=data.answer,seconds=data.seconds,answers=data.answers,attempt=str(data.token) if data.token else None)),uid))
        db.execute('UPDATE review_cards SET card=%s,due=%s,revision=revision+1 WHERE uid=%s',(state,updated.due,uid))
        return dict(due=updated.due)

from base64 import b64decode

from typing import Literal
class PaperPart(BaseModel):
    mode:Literal["text","block","rect"]="text"
    box:list[float]|None=Field(default=None,min_length=4,max_length=4)
    option:str=Field(default="",max_length=1)
    owner:str=Field(max_length=80)
    anchor:str=Field(max_length=140)

class Entry(BaseModel):
    parts:list[PaperPart]|None=Field(default=None,min_length=1,max_length=4096)
    seconds:int|None=Field(default=None,ge=0,strict=True)
    answers:dict[str,str]=Field(default_factory=dict)
    token:UUID
    body:str=Field(default='',max_length=4000)
    photo:str=Field(default='',max_length=4200000)
    answer:str=Field(default='',max_length=6000)
    reply:int|None=None

@app.get('/api/paper-marks')
def paper_marks():
    with psycopg.connect(row_factory=dict_row) as db:
        return db.execute("""WITH notes AS (
            SELECT uid,count(*) AS n,max(created) AS latest,(array_agg(left(body,80) ORDER BY created DESC))[1] AS preview
            FROM journal WHERE uid LIKE 'mark:%' AND kind='笔记' GROUP BY uid)
            SELECT uid,parts,coalesce(n,0) AS n,coalesce(latest,x.created) AS latest,
                coalesce(preview,x.prompt) AS preview,x.prompt,x.response,x.on_back
            FROM notes FULL JOIN excerpt_cards x USING(uid) LEFT JOIN paper_ranges USING(uid) WHERE uid LIKE 'mark:%' ORDER BY 4 DESC""").fetchall()

def target(uid):
    if re.fullmatch(r'mark:range:[a-f0-9]{32}',uid):return
    mark=re.fullmatch(r'mark:([a-zA-Z0-9_-]+):([qampf]):(\d{1,6}):(\d{1,6}):(\d{1,6}):(\d{1,6})',uid)
    if mark:
        asset,side=mark[1],mark[2]
        x,y,r,b=map(int,mark.groups()[2:])
        known=asset in english['assets'] if side=='p' else asset in questions
        if not known or max(x,y,r,b)>100000 or y>b:raise HTTPException(422)
        return
    if uid in questions:return
    group=re.fullmatch(r'(math|politics):(\d{1,3}):group:[a-f0-9]{32}',uid)
    if group and 1<=int(group[2])<=notes[group[1]]['total']:return
    m=re.fullmatch(r'(math|politics):(\d{1,3}):(\d{1,5})(?::(\d{1,5}):(\d{1,4}):(\d{1,5}):(\d{1,4}))?',uid)
    if not m or not 1<=int(m[2])<=notes[m[1]]['total']:raise HTTPException(404)
    if m[4]:
        a,x,b,y=map(int,m.groups()[3:])
        if x>=1000 or not 0<y<=1000 or (a,x)>=(b,y):raise HTTPException(422)

@app.get('/api/threads/{volume}/index')
def thread_index(volume:str):
    if volume not in ('math','politics'):raise HTTPException(404)
    with psycopg.connect(row_factory=dict_row) as db:
        return db.execute("""WITH notes AS (SELECT uid,count(*) AS n,max(created) AS latest,
            (array_agg(left(body,160) ORDER BY created DESC))[1] AS preview,
            bool_or(photo IS NOT NULL) AS has_photo
            FROM journal WHERE uid LIKE %s AND kind='笔记' GROUP BY uid)
            SELECT uid,coalesce(n,0) AS n,coalesce(latest,x.created) AS latest,
                coalesce(preview,x.prompt) AS preview,has_photo,parts,x.prompt,x.response,x.on_back
            FROM notes FULL JOIN excerpt_cards x USING(uid) LEFT JOIN paper_ranges USING(uid)
            WHERE uid LIKE %s ORDER BY 3 DESC""",(volume+':%',volume+':%')).fetchall()

@app.get('/api/photos/{key}')
def photo(key:int):
    with psycopg.connect() as db:
        row=db.execute('SELECT photo FROM journal WHERE id=%s AND photo IS NOT NULL',(key,)).fetchone()
        if not row:raise HTTPException(404)
        return Response(bytes(row[0]),media_type='image/jpeg',headers={'X-Content-Type-Options':'nosniff','Cache-Control':'private,no-store'})

def validate_parts(uid,data):
    if data.parts:
        if uid.startswith(('math:', 'politics:')):
            page=':'.join(uid.split(':')[:2])
            for part in data.parts:
                if part.owner!=page or not part.anchor.startswith(page+':') or ':group:' in part.anchor:
                    raise HTTPException(422)
                target(part.anchor)
                if part.box and not all(0<=x<=1 for x in part.box):raise HTTPException(422)
            if ':group:' not in uid and (len(data.parts)!=1 or data.parts[0].anchor!=uid):raise HTTPException(422)
            return
        if not uid.startswith('mark:'):raise HTTPException(422)
        first=questions.get(data.parts[0].owner)
        if not first:raise HTTPException(422)
        paper=(first['subject'],first['year'])
        for part in data.parts:
            if part.owner not in questions or not part.anchor.startswith('mark:') or part.anchor.startswith('mark:range:'):
                raise HTTPException(422)
            target(part.anchor)
            owner=questions[part.owner]
            if part.option and part.option not in owner['options']:raise HTTPException(422)
            if part.anchor.split(':')[2]!='p' and part.anchor.split(':')[1]!=part.owner:raise HTTPException(422)
            if (owner['subject'],owner['year'])!=paper:raise HTTPException(422)

class Excerpt(BaseModel):
    parts:list[PaperPart]=Field(min_length=1,max_length=4096)
    prompt:str=Field(max_length=4000)
    response:str=Field(max_length=6000)
    on_back:bool

@app.put('/api/excerpts/{uid}')
def make_excerpt(uid:str,data:Excerpt,x_study:str=Header()):
    if x_study!='local':raise HTTPException(403)
    target(uid)
    validate_parts(uid,data)
    if not (data.prompt if data.on_back else data.response).strip():raise HTTPException(422)
    with psycopg.connect() as db:
        db.execute("INSERT INTO paper_ranges VALUES(%s,%s) ON CONFLICT DO NOTHING",
            (uid,json.dumps([p.model_dump() for p in data.parts])))
        db.execute("INSERT INTO review_cards(uid) VALUES(%s) ON CONFLICT DO NOTHING",(uid,))
        db.execute("""INSERT INTO excerpt_cards(uid,owner,prompt,response,on_back)
            VALUES(%s,%s,%s,%s,%s) ON CONFLICT(uid) DO UPDATE SET
            prompt=excluded.prompt,response=excluded.response,on_back=excluded.on_back""",
            (uid,data.parts[0].owner,data.prompt.strip(),data.response.strip(),data.on_back))
    return {'ok':True}

@app.post('/api/threads/{uid}')
def comment(uid:str,data:Entry,x_study:str=Header()):
    if x_study!='local':raise HTTPException(403)
    target(uid)
    validate_parts(uid,data)
    body=data.body.strip()
    if not body and not data.photo:raise HTTPException(422)
    image=None
    if data.photo:
        try:image=b64decode(data.photo,validate=True)
        except ValueError:raise HTTPException(422)
        if not image.startswith(b'\xff\xd8\xff') or not image.endswith(b'\xff\xd9'):raise HTTPException(422)
    with psycopg.connect() as db:
        if uid.startswith('mark:range:') or ':group:' in uid:
            if data.parts:
                db.execute("INSERT INTO paper_ranges VALUES(%s,%s) ON CONFLICT DO NOTHING",
                    (uid,json.dumps([p.model_dump() for p in data.parts])))
            if not db.execute('SELECT 1 FROM paper_ranges WHERE uid=%s',(uid,)).fetchone():raise HTTPException(422)
        if data.reply is not None and not db.execute('SELECT 1 FROM journal WHERE uid=%s AND id=%s',(uid,data.reply)).fetchone():raise HTTPException(422)
        inserted=db.execute("""INSERT INTO journal(uid,kind,body,answer,photo,reply,token)
            VALUES(%s,'笔记',%s,%s,%s,%s,%s) ON CONFLICT(token) DO NOTHING RETURNING id""",
            (uid,body,data.answer,image,data.reply,data.token)).fetchone()
        if inserted and uid in questions:
            db.execute("""INSERT INTO study_memos(uid,star,note) VALUES(%s,false,%s)
                ON CONFLICT(uid) DO UPDATE SET note=excluded.note,edited=now()""",(uid,body or '手写照片'))
    return {'ok':True}

@app.post('/api/free/{uid}')
def practice(uid:str,data:Entry,x_study:str=Header()):
    return log_attempt(uid,data,x_study,'自由练习')

@app.post('/api/review-attempt/{uid}')
def review_attempt(uid:str,data:Entry,x_study:str=Header()):
    return log_attempt(uid,data,x_study,'复习作答')

def log_attempt(uid,data,x_study,kind):
    if x_study!='local':raise HTTPException(403)
    validate_group(uid,data.answers)
    with psycopg.connect() as db:
        if uid not in questions and not db.execute('SELECT 1 FROM excerpt_cards WHERE uid=%s',(uid,)).fetchone():raise HTTPException(404)
        for member in groups.get(uid,[uid]):
            answer=data.answers.get(member,'') if uid in groups else data.answer
            token=uuid5(data.token,member) if uid in groups else data.token
            db.execute("""INSERT INTO journal(uid,kind,answer,token,attempt_info) VALUES(%s,%s,%s,%s,%s)
                ON CONFLICT(token) DO NOTHING""",(member,kind,answer,token,
                    json.dumps(dict(seconds=data.seconds,answers=data.answers))))
    return {'ok':True}

@app.get('/api/threads/{uid}')
def timeline(uid:str):
    target(uid)
    with psycopg.connect(row_factory=dict_row) as db:
        events=db.execute("""SELECT id,created,kind,body,answer,attempt_info->'seconds' AS seconds,photo IS NOT NULL AS photo,reply,token
            FROM journal WHERE uid=%s""",(uid,)).fetchall()
        if uid in questions or db.execute('SELECT 1 FROM excerpt_cards WHERE uid=%s',(uid,)).fetchone():
            events+=db.execute("""SELECT edited AS created,'整卷交卷' AS kind,choices->>%s AS answer,
                CASE results->%s->>'correct' WHEN 'true' THEN '正确' WHEN 'false' THEN '错误' ELSE '待自评' END AS body
                FROM study_papers WHERE choices ? %s""",(uid,uid,uid)).fetchall()
            ratings=db.execute("""SELECT reviewed AS created,'间隔复习' AS kind,rating,scheduled->'seconds' AS seconds,scheduled->>'due' AS due,scheduled->>'attempt' AS attempt,
                case when scheduled ? 'answers' and scheduled->'answers' <> '{}'::jsonb then scheduled->'answers'->>%s else scheduled->>'response' end AS answer FROM review_events WHERE uid=%s""",(uid,review_id(uid))).fetchall()
            # A rated attempt appears once, even if the answer was revealed before rating.
            tokens=set()
            for event in ratings:
                attempt=event.pop('attempt')
                if attempt:tokens.add(uuid5(UUID(attempt),uid) if uid in groups else UUID(attempt))
            events=[e for e in events if e.get('kind')!='复习作答' or e.get('token') not in tokens]
            events.extend(ratings)
        for e in events:e.pop('token',None)
        return sorted(events,key=lambda e:e['created'],reverse=True)

app.mount('/', StaticFiles(directory='web/dist',html=True))
