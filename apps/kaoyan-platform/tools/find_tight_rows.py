import sys,glob
sys.path.insert(0,'tools')
from ink_bounds import *
measured={k:v for f in glob.glob(sys.argv[1]+'/ky-formula-*.gz') for k,v in json.load(gzip.open(f)).items()}
risks=[]
for folder,is_stack in [(sys.argv[1]+'/base',False),(sys.argv[1]+'/stack',True)]:
 for f in Path(folder).glob('*.gz'):
  for k,ink in json.load(gzip.open(f)).items():
   if (k in stack)!=is_stack or k not in measured:continue
   ys=set(y for y,*_ in ink)
   ls=measured[k]
   for a,b in zip(ls,ls[1:]):
    if b[0]-a[1]>4:continue
    mid=round((a[1]+b[0])/2)
    if not any(all(y not in ys for y in range(z-1,z+1)) for z in range(mid-3,mid+4)):
     risks.append(k);break
print(len(risks),'af8b3a223f0efe645d27cf49-q' in risks)
json.dump(risks,open(sys.argv[1]+'/risk.json','w'))
