"""Read-only visual regression samples with answers expanded."""
from playwright.sync_api import sync_playwright
import sys,os
from pathlib import Path
with sync_playwright() as p:
 engine=sys.argv[2]
 browser=getattr(p,engine)
 print(browser.executable_path,flush=True)
 b=browser.launch(**({'executable_path':'/Applications/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing'} if engine=='chromium' else {'executable_path':os.environ.get('WEBKIT')}))
 for subject,year,index,part in [('math2',2024,6,'.box > .plate'),('english1',2026,1,'.answer'),('math1',2026,0,'.answer')]:
  t=b.new_page(viewport={'width':1512,'height':950},device_scale_factor=2)
  t.route('**/api/**',lambda r:r.continue_() if r.request.method=='GET' else r.abort())
  t.goto('http://127.0.0.1:'+sys.argv[1]+'/#work/'+subject+'/'+str(year)+'/all')
  item=t.locator('#item-'+str(index))
  if part=='.answer':item.locator('.qbottom button').last.click()
  plate=item.locator(part)
  for w in [1512,390]:
   t.set_viewport_size({'width':w,'height':950})
   plate.scroll_into_view_if_needed()
   t.wait_for_timeout(450)
   t.wait_for_function("s=>[...document.querySelectorAll(s+' img')].every(x=>x.naturalWidth>0)",arg='#item-'+str(index)+' '+part)
   plate.screenshot(path='preview/'+engine+'-'+subject+'-'+str(w)+'.png')
   print(subject,w,flush=True)
  t.close()
 b.close()
