"""Read-only smoke checks of the locally served study interface."""
import sys, gzip, json, re, http.client
from xml.etree import ElementTree as ET

port=int(sys.argv[1])
assert port in (18780,8780)
conn=http.client.HTTPConnection('127.0.0.1',port,timeout=45)
def get(url,headers=None,status=200):
    conn.request('GET',url,headers=headers or {})
    r=conn.getresponse()
    data=r.read()
    assert r.status==status,(url,r.status)
    if r.getheader('content-encoding')=='gzip': data=gzip.decompress(data)
    return r,data
r,_=get('/')
auth={'Cookie':r.getheader('set-cookie').split(';')[0]}
for url in ['/api/item/absent/q','/api/political/37','/api/outline/absent.svg','/api/svg/notes-math/2027/1','/api/drill/math1/2026']:
    get(url,status=401)
    get(url,{'Cookie':auth['Cookie']+'bad'},401)
    get(url,{**auth,'Sec-Fetch-Site':'cross-site'},403)
get('/reader-session',status=403)
get('/reader-session',{'X-Study':'local'},204)
def read(path):
    r,data=get('/api/'+path,auth)
    assert 'no-store' in r.getheader('cache-control')
    assert b'data-text=' not in data
    return data
def check(path):
    data=read(path)
    ET.fromstring(data)
    assert b'<text ' not in data
    assert not re.search(rb'href="#(?:g[0-9a-f]+|font_\d+_\d+)"',data),path
index=json.loads(read('drill'))
for subject,years in index.items():
    rows=json.loads(read('drill/'+subject+'/'+max(years)))
    for side,field in [('q','id'),('a','answer'),('m','material'),('f','figure')]:
        row=next((r for r in rows if r.get(field)),None)
        if row:check('item/'+row['id']+'/'+side)
    print(subject,len(rows))
books=json.loads(read('catalog'))
for key,item in books.items():
    check('svg/'+key+'/'+max(item)+'/1')
for book in ['math','politics']:check('svg/notes-'+book+'/2027/1')
for page in (37,38):
    data=read('political/'+str(page))
    assert b'<use' not in data and b'<path' in data and not re.search('[一-鿿]',data.decode())
print(len(books),'original volumes, 2 notes OK')
