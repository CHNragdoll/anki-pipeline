"""Use Chromium alpha masks to keep SVG slice edges outside painted rows."""
from pathlib import Path
import gzip,json,sys,collections,math
root=Path('books')
layout=json.load(open(root/'layout.json'))
stack={k:v for f in (root/'stacked').glob('*.json') for k,v in json.load(open(f)).items()}
code=json.load(open(root/'code408/index.json'))
data={k:v for f in root.glob('*.flow.gz') for k,v in json.load(gzip.open(f)).items()}
assert data.keys()==layout['sizes'].keys()
def adjust(lines,w,h,ink):
    assert lines and ink
    painted={r[0]:r for r in ink}
    # Preserve separator strokes in the whitespace between paragraphs.
    out=[]
    for a in lines:
        if out:
            prev=out[-1]
            gap=[y for y in range(math.ceil(prev[1]),int(a[0])) if y in painted]
            if gap and gap[0]>prev[1]+2 and gap[-1]<a[0]-3:
                out.append([gap[0]-1,gap[-1]+2,2,0,w])
        # Touching tables and diagrams have no blank cut. Keep them atomic.
        if out and min(a[1]-a[0],out[-1][1]-out[-1][0])>65 and a[2]==out[-1][2]==2:
            mid=round((out[-1][1]+a[0])/2)
            if a[0]-out[-1][1]<3 and not any(y not in painted and y-1 not in painted for y in range(mid-5,mid+6)):
                prev=out.pop()
                out.append([prev[0],a[1],2,min(prev[3],a[3]),max(prev[-1],a[-1])])
                continue
        out.append(a.copy())
    out[0][0]=max(0,min(out[0][0],ink[0][0]-1))
    out[-1][1]=min(h,max(out[-1][1],ink[-1][0]+2))
    for a,b in zip(out,out[1:]):
        mid=(a[1]+b[0])/2
        candidates=[n for n in range(round(mid)-6,round(mid)+7) if a[0]+1<n<b[1]-1]
        if not candidates:continue
        def cost(n):
            touch=sum(painted.get(y,[0]*4)[3] for y in (n-1,n))
            return (touch,abs(n-mid))
        n=min(candidates,key=cost)
        a[1]=max(min(a[1],n),max((y+1 for y in range(int(a[1])-1,n) if y in painted),default=0))
        b[0]=min(max(b[0],n),min((y for y in range(n,math.ceil(b[0])+1) if y in painted),default=h))
        if b[0]-a[1]<2:a[1]=b[0]=n
    for line in out:
        marks=[painted[y] for y in range(math.ceil(line[0]-.5),math.ceil(line[1]-.5)) if y in painted]
        if marks:
            line[3]=max(0,min(line[3],min(r[1] for r in marks)-1))
            line[-1]=min(w,max(line[-1],max(r[2] for r in marks)+2))
    return out
def run():
    seen=set();changes={};stats=collections.Counter()
    spaced={k:v for f in (root/'spaced').glob('*.json') for k,v in json.load(open(f)).items()}
    measured={k:v for f in sys.argv[4:] for k,v in json.load(gzip.open(f)).items()}
    for index,folder in enumerate(sys.argv[1:4]):
        for f in Path(folder).glob('*.gz'):
            for k,ink in json.load(gzip.open(f)).items():
                if index!=(2 if k in spaced else 1 if k in stack else 0):continue
                assert k not in seen,k
                seen.add(k)
                meta=spaced.get(k) or stack.get(k) or code.get(k)
                w,h=meta['size'] if meta else layout['sizes'][k]
                ls=meta['lines'] if meta else data[k]
                revised=adjust(ls if k in spaced else measured.get(k,ls),w,h,ink)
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
    assert seen==set(data),(len(seen),len(data))
    print(stats,'adjusted',len(changes))
    tmp=root/'safe.tmp'
    tmp.write_bytes(gzip.compress(json.dumps(changes,separators=(',',':')).encode(),3))
    tmp.replace(root/'safe.gz')
if __name__=='__main__':run()
