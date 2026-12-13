import json,gzip,sys,os
from pathlib import Path
from playwright.sync_api import sync_playwright
folder=Path('books').resolve()
code=json.load(open(folder/'code408/index.json'))
sizes=json.load(open(folder/'layout.json'))['sizes']
batch=[['code408' if k in code else 'drill',k,code[k]['size'] if k in code else sz] for k,sz in sizes.items()]
if '--stacked' in sys.argv:
 batch=[['stacked',k,v['size']] for f in sorted((folder/'stacked').glob('*.json')) for k,v in json.load(open(f)).items()]
if '--spaced' in sys.argv:
 batch=[['spaced',k,v['size']] for f in sorted((folder/'spaced').glob('*.json')) for k,v in json.load(open(f)).items()]
if '--display' in sys.argv:
 batch=[['display',k,v['size']] for f in sorted((folder/'display').glob('*.json')) if not sys.argv[3:] or f.stem in sys.argv[3:] for k,v in json.load(open(f)).items()]
if '--limits' in sys.argv:
 batch=[['limits',k,v['size']] for f in sorted((folder/'limits').glob('*.json')) for k,v in json.load(open(f)).items()]
dest=Path(sys.argv[1])
dest.mkdir(exist_ok=True)
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/Applications/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing',args=['--allow-file-access-from-files'])
 t=b.new_page();t.goto((folder/'layout.json').as_uri().replace('books/layout.json','README.md'))
 for i in range(0,len(batch),60):
  out=t.evaluate("""async items=>{
  let c=document.createElement('canvas'),ctx=c.getContext('2d',{willReadFrequently:true}),out={}
  for(let [folder,k,[w,h]] of items){
    const response=await fetch('books/'+folder+'/'+k+'.svg.gz')
    const blob=await new Response(response.body.pipeThrough(new DecompressionStream('gzip'))).blob()
    let img=new Image(),url=URL.createObjectURL(blob.slice(0,blob.size,'image/svg+xml'))
    img.src=url;await img.decode()
    c.width=Math.ceil(w);c.height=Math.ceil(h);ctx.drawImage(img,0,0,w,h);URL.revokeObjectURL(url)
    const a=ctx.getImageData(0,0,c.width,c.height).data,rows=[]
    for(let y=0;y<c.height;y++){
      let l=c.width,r=-1,count=0
      for(let x=0;x<c.width;x++)if(a[(y*c.width+x)*4+3]>60){l=Math.min(x,l);r=x;count++}
      if(count)rows.push([y,l,r,count])
    }
    out[k]=rows
  }
  return JSON.stringify(out)
  }""",batch[i:i+60])
  with gzip.open(dest/(str(i)+'.gz'),'wt',compresslevel=1) as f:f.write(out)
  if i%600==0:print(i,len(batch),len(out),flush=True)
 b.close()
