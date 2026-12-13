import sys
from playwright.sync_api import sync_playwright
port=sys.argv[1] if len(sys.argv)>1 else "18780"
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/Applications/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')
 for w in [1440,390,320]:
  t=b.new_page(viewport={'width':w,'height':900})
  errors=[]
  t.on("pageerror",lambda e:errors.append(str(e)))
  t.route('**/api/**',lambda r:r.continue_() if r.request.method=='GET' else r.abort())
  t.goto('http://127.0.0.1:'+port+'/')
  t.wait_for_selector('.atlas .sky',timeout=5000)
  t.wait_for_timeout(450)
  t.screenshot(path=f'preview/graph-home{w}.png')
  t.set_default_timeout(4000)
  node=t.locator('.hub').first
  before=node.get_attribute('transform')
  t.wait_for_timeout(200)
  assert before!=node.get_attribute('transform')
  t.get_by_label("暂停图谱动画").click()
  t.wait_for_timeout(650)
  if w==1440:
   r=node.bounding_box()
   xx,yy=r['x']+r['width']/2,r['y']+r['height']/2
   t.mouse.move(xx,yy)
   t.mouse.down()
   t.mouse.move(xx+50,yy+30,steps=6)
   assert node.get_attribute('transform')!=before
   t.mouse.up()
   t.wait_for_timeout(700)
   assert not t.locator("dialog[open]").count()
  node.click()
  t.wait_for_timeout(850)
  t.screenshot(path=f"preview/graph-chapter{w}.png")
  t.wait_for_selector('dialog[open]')
  t.get_by_label('搜索知识点').fill('泰勒')
  t.locator('.entries button').first.click()
  t.wait_for_timeout(850)
  t.screenshot(path=f'preview/graph-open{w}.png')
  print(w,t.locator('.topic').inner_text(),t.locator('.read').get_attribute('href'),errors)
  if w==1440:
   with t.expect_popup() as popup:t.locator('.read').click()
   a=popup.value
   a.wait_for_function("document.querySelector('#page-detail').innerText.includes('26')",timeout=12000)
   print(a.url,a.locator('#page-title').inner_text(),a.locator('#page-detail').inner_text())
   a.close()
  t.locator(".orbit button.across").first.click()
  assert '61' in t.locator('.read').inner_text()
  t.locator('.swap').click()
  t.get_by_label('复位图谱').click()
  t.get_by_label('放大图谱').click()
  t.keyboard.press('Escape')
  t.wait_for_selector('dialog[open]',state='hidden')
  if w==1440:
   t.get_by_label('切换主题').first.click()
   t.wait_for_timeout(300)
   t.locator('.atlas').screenshot(path="preview/graph-dark.png")
   print('drag, reset, cross chapter ok')
  assert not errors,errors
  t.close()
