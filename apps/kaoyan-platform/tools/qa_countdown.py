from playwright.sync_api import sync_playwright
from datetime import datetime
import os,sys
with sync_playwright() as pw:
 for engine in ['chromium','webkit']:
  b=getattr(pw,engine).launch(executable_path=os.getenv(engine.upper()+'_PATH'))
  p=b.new_page(viewport={'width':1440,'height':960})
  p.set_default_timeout(30000)
  p.on('pageerror',lambda e:print('ERROR',e))
  p.goto('http://127.0.0.1:'+sys.argv[1]+'/#home')
  t=p.locator('[role=timer]')
  a=t.get_attribute('aria-label')
  p.wait_for_timeout(1450)
  print(engine,a,t.get_attribute('aria-label'))
  assert a!=t.get_attribute('aria-label')
  for w in [1440,1081,900,801,390,320]:
   p.set_viewport_size({'width':w,'height':940})
   p.wait_for_timeout(120)
   overflow=p.evaluate("['.bar','.scroll','.today','.exam-clock'].map(s=>{const e=document.querySelector(s); return e.scrollWidth-e.clientWidth})")
   assert not any(overflow),(w,overflow)
   if w in [1440,320,390]:p.screenshot(path=f'preview/{engine}-clock{w}.png')
  expected=iter(["1 天 00 小时 00 分 00 秒","0 天 23 小时 59 分 59 秒","0 天 00 小时 00 分 01 秒","初试进行中","初试已结束"])
  for stamp in ['2026-12-18T08:30:00+08:00','2026-12-18T08:30:01+08:00','2026-12-19T08:29:59+08:00','2026-12-19T08:30:00+08:00','2026-12-21T00:00:00+08:00']:
   p.clock.set_fixed_time(datetime.fromisoformat(stamp))
   p.evaluate('document.dispatchEvent(new Event("visibilitychange"))')
   p.wait_for_timeout(40)
   assert t.get_attribute('aria-label').endswith(next(expected))
  b.close()
