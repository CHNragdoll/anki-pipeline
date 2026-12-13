from playwright.sync_api import sync_playwright
import sys
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path='/Applications/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')
 t=b.new_page()
 t.route('**/api/**',lambda r:r.continue_() if r.request.method=='GET' else r.fulfill(json={'ok':True}))
 t.on('pageerror',lambda e:print(e))
 root='http://localhost:'+sys.argv[1]+'/'
 t.goto(root+'#book/politics/21')
 flow=t.locator('.political-flow')
 flow.wait_for()
 for w in (1440,390):
  t.set_viewport_size({'width':w,'height':920})
  t.wait_for_timeout(500)
  print(w,flow.evaluate("""e=>[e.scrollWidth,e.clientWidth,e.querySelectorAll('.letter').length,e.querySelector('.letter').getBBox().width,e.offsetHeight]"""))
  assert flow.evaluate("e=>e.scrollWidth<=e.clientWidth")
  t.screenshot(path=f'preview/flow-{w}.png')
 old=flow.evaluate('e=>e.offsetHeight')
 t.get_by_label('放大笔记').click()
 assert flow.evaluate('e=>e.offsetHeight')>old
 t.goto(root+'#work/math1/2026/all')
 item=t.locator('#item-21 .plate').first
 for w in (1440,390):
  t.set_viewport_size({'width':w,'height':1020})
  item.scroll_into_view_if_needed()
  t.wait_for_timeout(800)
  item.screenshot(path=f'preview/limits-{w}.png')
  print('math',w,item.bounding_box())
