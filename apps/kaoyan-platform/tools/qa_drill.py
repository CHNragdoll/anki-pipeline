from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/Applications/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')
    page=b.new_page(viewport={'width':1200,'height':830})
    page.set_default_timeout(15000)
    page.on('pageerror',lambda e:print('error',e))
    page.goto('http://127.0.0.1:18780')
    def press(name):
        page.get_by_role('button',name=name,exact=True).first.click()
    def load():
        page.wait_for_function("document.querySelector('.ink') && [...document.querySelectorAll('.ink')].every(i=>i.naturalWidth>0)")
    load()
    press('B');press('提交答案');page.wait_for_selector('.feedback');load()
    assert '正确答案 A' in page.locator('.feedback').inner_text()
    page.reload();load();assert page.locator('.grid .bad').count()>=1
    press('重练错题');press('A');press('提交答案');page.wait_for_selector('.feedback')
    assert '回答正确' in page.locator('.feedback').inner_text()
    for s in page.locator('.subjects button:enabled').all_text_contents():
        press(s);load()
        page.screenshot(path='/tmp/ky-'+s+'.png')
        print(s,page.locator('.meta').inner_text(),flush=True)
    page.set_viewport_size({'width':390,'height':830})
    press('选科');press('政治');load();press('下一题');load()
    assert page.evaluate("document.body.scrollWidth<=innerWidth")
    press('原卷阅读');page.wait_for_function("document.querySelector('.sheet')?.naturalWidth>0")
    print('ok',flush=True)
    b.close()
