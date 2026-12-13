from playwright.sync_api import sync_playwright
import sys,os
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=os.getenv('CHROME','/Applications/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing'))
 for subject in sys.argv[2:]:
  t=b.new_page()
  t.route('**/api/**',lambda r:r.continue_() if r.request.method=='GET' else r.abort())
  t.set_default_timeout(20000)
  t.on('pageerror',lambda e:print('error',e))
  year=2026
  t.goto('http://127.0.0.1:'+sys.argv[1]+'/#papers/'+subject)
  t.locator('.row').filter(has_text=str(year)+' 年').locator('button.primary').click()
  t.wait_for_function("s=>document.querySelector('#item-0 .box > .plate img')?.src.includes(s)",arg=t.request.get('http://127.0.0.1:'+sys.argv[1]+'/api/drill/'+subject+'/'+str(year)).json()[0]['id'])
  for width in [1200,390,320,768,1200]:
   t.set_viewport_size({'width':width,'height':900})
   t.wait_for_timeout(300)
   t.wait_for_function("document.querySelector('#item-0 .box > .plate img').naturalWidth>0")
   stats=t.evaluate("""()=>{let el=document.querySelector('#item-0 .box > .plate');return [el.offsetWidth,el.offsetHeight,el.querySelectorAll('span').length,document.body.scrollWidth,el.querySelector('img').offsetWidth]}""")
   print(subject,width,stats,flush=True)
   assert stats[3]<=width
   if width in (390,1200):t.screenshot(path='/tmp/ky-flow-'+subject+str(width)+'.png')
  t.close()
 b.close()
