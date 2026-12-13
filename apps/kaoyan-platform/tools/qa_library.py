from playwright.sync_api import sync_playwright
import sys
port=sys.argv[1] if len(sys.argv)>1 else '18780'
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path='/Applications/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')
 for w in [1440,390]:
  t=b.new_page(service_workers='block',viewport={'width':w,'height':920})
  t.set_default_timeout(45000)
  if port!='18780':t.context.route('**/api/**',lambda r:r.continue_() if r.request.method=='GET' else r.fulfill(json={'ok':True}))
  errors=[]
  t.on('pageerror',lambda e:errors.append(str(e)))
  t.goto('http://127.0.0.1:'+port+'/')
  def shot(n):
   t.wait_for_timeout(350)
   t.screenshot(path=f'preview/library-{n}{w}.png')
   assert t.evaluate('document.documentElement.scrollWidth<=innerWidth')
  t.wait_for_selector('.sky')
  shot('home')
  t.locator('.heading a[href="#home/resources"]').click()
  t.wait_for_function("document.querySelectorAll('.booklink img').length===2 && Array.from(document.querySelectorAll('.booklink img')).every(x=>x.naturalWidth>0)")
  shot('shelf')
  assert t.locator('.booklink img').last.get_attribute('src').endswith('notes-politics/2027/1')
  t.locator('.booklink').last.click()
  t.wait_for_function("document.querySelector('.political-flow .letter') && [...document.querySelectorAll('.political-flow img')].every(i=>i.naturalWidth>0)")
  t.get_by_role('link',name='研习室',exact=True).click()
  t.locator('.topiclink').last.click()
  t.locator('.chapter').filter(has_text="马克思主义基本原理").click()
  t.wait_for_function("document.querySelector('.political-flow .letter') && [...document.querySelectorAll('.political-flow img')].every(i=>i.naturalWidth>0)")
  shot('reader')
  if w==390:assert t.locator(".pagesurface").bounding_box()["width"]>=385
  if w==390:t.get_by_role('button',name='目录',exact=True).click()
  t.get_by_label('搜索目录').fill('剩余价值')
  t.locator('.toc button').first.click()
  print(w,t.url)
  previous=t.url
  t.locator('.pagesurface').evaluate("""el=>{
   const n=location.hash.split('/').pop()
   el.scrollTop=el.querySelector('[data-leaf="'+(+n+1)+'"]').offsetTop
  }""")
  t.wait_for_function("old=>location.href!==old",arg=previous)
  t.wait_for_timeout(900)
  t.wait_for_function("document.querySelector('.political-flow .letter') && [...document.querySelectorAll('.political-flow img')].every(i=>i.naturalWidth>0)")
  page=t.url.split('/')[-1]
  t.get_by_role('link',name='研习室',exact=True).click()
  t.wait_for_selector('.booklink')
  if port=='18780':assert t.locator('.booklink').last.get_attribute('href').endswith('/'+page)
  t.locator('.topiclink').first.click()
  t.wait_for_selector('.examlinks a')
  assert t.locator('.examlinks a').count()==3
  t.locator('.chapter').first.click()
  t.wait_for_function("document.querySelector('.pagesurface img')?.naturalWidth>0")
  print('ok',w,t.url,errors)
  assert not errors
  t.close()
