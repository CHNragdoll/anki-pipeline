from ink_bounds import adjust,root
from pathlib import Path
import sys,json,gzip,collections
folder='limits' if '--limits' in sys.argv else 'display'
display={k:v for f in (root/folder).glob('*.json') for k,v in json.load(open(f)).items()}
seen=set();changes={};stats=collections.Counter()
for directory in sys.argv[1:]:
    for f in Path(directory).glob('*.gz'):
        for k,ink in json.load(gzip.open(f)).items():
                assert k not in seen,k
                seen.add(k)
                meta=display[k]
                w,h=meta['size']
                ls=meta['lines']
                revised=adjust(ls,w,h,ink)
                for row in revised:
                    row[-1]=min(w,row[-1]+2)
                    row[3]=max(0,row[3]-1)
                if revised!=ls:changes[k]=revised
                i=0
                for y,l,r,c in ink:
                    while i<len(revised) and revised[i][1]<=y+.5:i+=1
                    assert i<len(revised) and revised[i][0]<=y+.5 and revised[i][3]<=l+.5 and revised[i][-1]>=r+.5,(k,y)
                for j,a in enumerate(revised):
                    assert 0<=a[0]<a[1]<=h+.01 and 0<=a[3]<a[-1]<=w+.01 and all(x<y for x,y in zip(a[3:],a[4:])),(k,a)
                    if j:assert revised[j-1][1]<=a[0],(k,a)
                stats[k[-1]]+=1
assert seen==set(display),(len(seen),len(display))
print(stats,'adjusted',len(changes))
tmp=root/f'{folder}-bounds.tmp'
tmp.write_bytes(gzip.compress(json.dumps(changes,separators=(',',':')).encode(),3))
tmp.replace(root/f'{folder}-bounds.gz')
