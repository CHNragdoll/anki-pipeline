"""Read-only visual regression samples with answers expanded."""
from playwright.sync_api import sync_playwright
import sys,os
from pathlib import Path
with sync_playwright() as p:
 engine=sys.argv[2]
 browser=getattr(p,engine)
 print(browser.executable_path,flush=True)
 b=browser.launch(**({'executable_path':'/Applications/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing'} if engine=='chromium' else {'executable_path':os.environ.get('WEBKIT')}))
 for subject,index,part in [('math1',21,'.answer'),('english1',51,'.box'),('cs408',1,'.box'),('english1',40,'.box'),('english2',47,'.box')]:
  t=b.new_page(viewport={'width':1440,'height':980},device_scale_factor=1)
  t.route('**/api/**',lambda r:r.continue_() if r.request.method=='GET' else r.abort())
  t.goto('http://127.0.0.1:'+sys.argv[1]+'/#work/'+subject+'/2026/all')
  item=t.locator('#item-'+str(index))
  if part=='.answer':item.locator('.qbottom button').last.click()
  plate=item.locator(part)
  for w in [1440,390]:
   t.set_viewport_size({'width':w,'height':1450 if subject.startswith('english') else 980})
   target=item.locator('.paperFigure') if index==40 else plate
   target.wait_for()
   t.wait_for_timeout(500)
   target.evaluate("e=>e.scrollIntoView({block:'center'})")
   t.wait_for_timeout(600)
   print(plate.evaluate("""e=>[e.getBoundingClientRect().top,...new Set([...e.querySelectorAll('img')].filter(i=>!i.naturalWidth).map(i=>i.src.slice(-6)+' '+!!i.closest('details:not([open])')))]"""),flush=True)
   t.wait_for_function("s=>[...document.querySelectorAll(s+' img')].every(x=>x.closest('details:not([open])')||!x.getClientRects().length||x.naturalWidth>0)",arg='#item-'+str(index)+' '+part,timeout=18000)
   path='preview/'+engine+'-'+subject+'-'+str(index+1)+'-'+str(w)+'.png'
   if part=='.answer':
    plate.evaluate("e=>e.scrollIntoView({block:'end'})")
    t.wait_for_timeout(500)
    box=plate.bounding_box()
    t.screenshot(path=path,clip=dict(x=box['x'],y=560,width=box['width'],height=420))
   elif index==40:target.screenshot(path=path)
   elif subject=='cs408':
    plate.evaluate("e=>e.scrollIntoView({block:'start'})")
    t.wait_for_timeout(400)
    box=plate.bounding_box()
    t.screenshot(path=path,clip=dict(x=box['x'],y=max(0,box['y']),width=box['width'],height=420))
   else:plate.screenshot(path=path)
   print(subject,index,w,flush=True)
  if subject.startswith('english'):
   item.locator('.paperFigure').click(timeout=4000)
   t.wait_for_function("()=>document.querySelector('.pan img')?.naturalWidth>0",timeout=4000)
  t.close()
 b.close()
