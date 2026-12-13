import psycopg, json, zlib, html, re, collections, sys
from pathlib import Path
from base64 import b64encode
schemas=['study_catalog','math_pdf_1_b61bc0efa91b','math_pdf_2_6cfaab212ebd','math_pdf_3_19c8e3f08a08']
def decode(codec,v):return zlib.decompress(v) if codec=='zlib' else v
with psycopg.connect('dbname=anki_study_catalog') as db:
 db.execute("begin isolation level repeatable read read only")
 for schema in schemas:
  db.execute('set local search_path='+schema)
  d={};assets={}
  query="select f.book_id,n.ordinal,f.name,o.codec,o.data from note_fields f join notes n on (n.book_id,n.note_id)=(f.book_id,f.note_id) join components c on c.id=f.component_id join objects o on o.id=c.current_id where f.book_id like '%exams%' or f.book_id like '%perfect%' order by n.ordinal"
  for b,n,f,co,v in db.execute(query):
   d.setdefault((b,n),{})[f]=decode(co,v).decode()
  for b in sorted(set(x[0] for x in d)):
   a=[y for x,y in d.items() if x[0]==b]
   assets={k:b64encode(decode(co,v)).decode() for k,co,v in db.execute('select a.name,o.codec,o.data from resource_aliases a join objects o on o.id=a.object_id where a.book_id=%s',(b,))}
   print(schema,b,len(a),len(assets),a[0]['Title'],a[-1]['Title'],flush=True)
   Path(sys.argv[1],b+'.json').write_text(json.dumps([a,assets],ensure_ascii=False))
