"""Use the private PDF palette, keep the original record IDs and SVG-only client."""
import re,json,html,sys
from pathlib import Path
from bs4 import BeautifulSoup
from pygments import lex
from pygments.lexers import CppLexer
from pygments.token import Comment, Keyword, Name, Number, Operator, String
import drill,flow
css=Path('../exam-library/data/sources/exam-library/ui/code-highlight.css').read_text()
roles={Comment.Preproc:'directive',Comment:'comment',Keyword.Type:'type',Keyword:'keyword',Name.Function:'function',Name.Constant:'constant',Number:'number',Operator:'operator',String:'string'}
colors={t:re.search(r'\.code-token-'+role+r'\b[^{]*\{[^}]*color:\s*(#\w{6})',css)[1] for t,role in roles.items()}
def color(token,value):
    value=html.escape(value)
    for t,hexcode in colors.items():
        if token in t:
            italic=';font-style:italic' if t==Comment else ''
            return f'<span style="color:{hexcode}{italic}">{value}</span>'
    return value
def mark(s):
    doc=BeautifulSoup(s,'html.parser')
    for pre in doc.select('pre'):
        code=pre.get_text().replace('\r\n','\n').expandtabs(4)
        tokens=lex(code,CppLexer(stripnl=False,ensurenl=False))
        data=''.join(color(t,v) for t,v in tokens)
        pre.replace_with(BeautifulSoup('<pre class="pdfcode" style="font:17px/1.55 Menlo,monospace;color:#24292f;white-space:pre-wrap">'+data+'</pre>','html.parser'))
    return str(doc)
if __name__=='__main__':
    folder=Path('books/code408')
    folder.mkdir(exist_ok=True)
    metadata={}
    rows=[]
    records=json.loads(Path('books/drill/cs408.json').read_text())
    for r,(title,q,a,_,_) in zip(records,drill.pg(Path(sys.argv[1])/'cs408-exams.json'),strict=True):
        assert title==r['title']
        for side,body in [('q',q),('a',a)]:
            if '<pre' in body:rows.append((folder/(r['id']+'-'+side+'.svg.gz'),mark(body)))
    def collect(path,d,tokens,opts):
        k=path.name.split('.')[0]
        w,h=(d[1]+6)*.75,(d[0]+6)*.75
        lines=flow.lines(tokens,.75,w,h)
        cuts=None
        if k.endswith('-q') and k[:-2] in flow.layout['cuts'] and len(opts)==4:
            cuts=[(opts[0][0]-2)*.75/h]+[(a[0]+a[1]+b[0])*.375/h for a,b in zip(opts,opts[1:])]+[1]
        metadata[k]=dict(size=[w,h],cuts=cuts,lines=lines)
    print(len(rows),flush=True)
    if (folder/'index.json').exists():
        metadata=json.loads((folder/'index.json').read_text())
        def update(path,d,tokens):
            entry=metadata[path.name.split('.')[0]]
            assert entry['size']==[(d[1]+6)*.75,(d[0]+6)*.75]
            entry['lines']=flow.lines(tokens,.75,*entry['size'])
        drill.render(rows,geometry=update)
        (folder/'index.tmp').write_text(json.dumps(metadata))
        (folder/'index.tmp').replace(folder/'index.json')
    else:
        drill.render(rows,collect=collect)
        assert len(metadata)==len(rows)
        (folder/'index.json').write_text(json.dumps(metadata))
