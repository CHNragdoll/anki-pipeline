"""Read-only study navigation and responsive smoke test."""
import os,sys
from playwright.sync_api import sync_playwright
base='http://127.0.0.1:'+sys.argv[1]+'/'
engine=sys.argv[2]
with sync_playwright() as p:
 b=getattr(p,engine).launch(executable_path='/Applications/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing' if engine=='chromium' else os.environ['WEBKIT'])
 t=b.new_page(viewport=dict(width=1440,height=935))
 t.set_default_timeout(9500)
 t.route('**/api/**',lambda r:r.continue_() if r.request.method=='GET' else r.abort())
 t.on('pageerror',lambda e:print('error',e,flush=True))
 def snap(n,w,h=915):
  t.set_viewport_size(dict(width=w,height=h));t.wait_for_timeout(420)
  t.evaluate("document.fonts.ready")
  print(n,w,t.evaluate("""()=>[...document.querySelectorAll('.scroll,.paper-scroll,.bar,.tools,.wrap,.directory,.row,.frontispiece')].filter(e=>e.scrollWidth>e.clientWidth+2).map(e=>[e.className,e.scrollWidth,e.clientWidth]).slice(0,3)"""),flush=True)
  t.screenshot(path='preview/'+engine+n+str(w)+'.png')
 t.goto(base)
 t.wait_for_selector('.directory a')
 snap('home',1440);snap('home',390,845);snap('home',320,690);snap('home',810)
 t.locator('.bar button[aria-label="切换主题"]').click()
 snap('night',1280)
 t.locator('.bar button[aria-label="切换主题"]').click()
 t.locator('.directory select').select_option('1987')
 assert t.locator('.directory a').count()==3
 t.locator('.directory select').select_option('')
 t.locator('.directory a').first.click()
 t.wait_for_selector('.year-row')
 t.locator('.range button').last.click();assert '1987' in t.locator('.year-row').first.inner_text()
 t.locator('.range button').first.click();assert t.locator('.year-row').count()==t.locator('.year-row .accent').count()
 t.locator('.range button').first.click();t.locator('.range button').last.click()
 snap('years',1280);snap('years',390);snap('years',320)
 t.locator('.look').click();t.locator('.finder input').fill('2026 数学一')
 snap('finder',390)
 t.keyboard.press('Enter');t.wait_for_selector('.question .plate img')
 snap('exam',390);snap('exam',320);snap('exam',1440)
 t.locator('.focus-toggle').click();t.wait_for_selector('.focused');t.keyboard.press('Escape')
 t.locator('.switch button').last.click()
 assert t.locator('.question').count()==1
 t.locator('.pager button').last.click();t.wait_for_selector('#item-1')
 for name in ['wrong','notes','history','guide','star']:
  t.locator('.links a[href="#'+name+'"]').click();t.wait_for_selector('.study.'+name)
  snap(name,1150)
 t.locator('.brand').click();t.wait_for_selector('.actions button')
 t.locator('.actions button').click();t.wait_for_selector('.pager')
 print('random',t.url,flush=True)
 b.close()
