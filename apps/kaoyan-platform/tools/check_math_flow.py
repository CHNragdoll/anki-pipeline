"""Offline integrity checks for the 239-page reflow edition, run from project root."""
import gzip
import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET

book=json.loads(Path('books/notes.json').read_text())['math']
folder=Path('books')/('math-flow-'+book['key'][:16]+'-v3')
figures={134:1,173:4,175:2}
assert book['total']==239
for n in range(1,240):
    if n==1 or 194<=n<=204 or 206<=n<=215:
        ET.fromstring(gzip.decompress((Path('books')/book['key']/f'{n}.svg.gz').read_bytes()))
        continue
    body=gzip.decompress((folder/f'{n}.flow.gz').read_bytes())
    assert not re.search(rb'<(?:text|script|use|foreignObject)|href=(?!"data:image/png;base64,)',body),n
    tree=ET.fromstring(b'<main>'+body.replace(b'<wbr>',b'<wbr/>')+b'</main>')
    assert tree.find('.//path') is not None,n
    assert len(tree.findall('.//image'))==figures.get(n,0),n
    # A detached limit or fraction rule was previously emitted as its own paragraph.
    for row in tree.findall('div'):
        sizes=[float(svg.attrib['viewBox'].split()[3]) for svg in row.findall('svg')]
        assert sizes and (n in (2,3) or max(sizes)>=4),n
print('239 pages checked, including 7 external illustrations')
