"""Trusted local Chrome smoke checks. Never run candidate HTML in publication CI."""
import argparse
from html import escape
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "ai-flow"

# Only this test harness supplies ticket examples. No backend or network access.
FIXTURE = r"""
const fixture = window.fixture = {
  calls: [], failure: '', cancel: false, count: 0, rows: [], delayed: false
}
function ticket(id, label, stage, status, hour, task, count, fixes) {
  return {id, ticket:label, stage, status, revision:1, task_index:task,
          task_count:count, fixes, max_fixes:3, updated_at:'2026-03-16T'+hour+':00+08:00'}
}
fixture.rows = [
  ticket('1','WEB-218','design','approval','15:42',0,3,0),
  ticket('2','API-104','implement','running','15:31',1,4,0),
  ticket('3','SYNC-72','fix','paused','14:06',2,3,1),
  ticket('4','DOCS-35','done','completed','11:20',1,2,0)
]
function guard(method) {
  if (fixture.failure === method) throw Object.assign(new Error('PRIVATE_FAILURE'), {code:'denied'})
}
window.ark = {locale:LANGUAGE, theme:THEME, code:{
  async list() {
    fixture.count++
    guard('list')
    const rows = structuredClone(fixture.rows)
    if (fixture.delayed) {
      fixture.delayed = false
      await new Promise(resolve => {fixture.resolve = resolve})
    }
    return rows
  },
  async open(id) {
    fixture.calls.push(['open',id])
    guard('open')
    return null
  },
  async create(request) {
    fixture.calls.push(['create',request])
    guard('create')
    if (fixture.cancel) return null
    const result = ticket('5', request.ticket, 'spec', 'running', '16:10', 0, 0, 0)
    fixture.rows.unshift(result)
    return result
  },
  async pause(id) {
    fixture.calls.push(['pause',id])
    guard('pause')
    const row = fixture.rows.find(item => item.id === id)
    row.status = 'paused'
    return row
  }
}}
"""


def view(browser, locale, theme, width, height, unsupported=False):
    page = browser.new_page(viewport={"width": width, "height": height}, timezone_id="Asia/Shanghai")
    page.set_default_timeout(6000)
    page.route("**/*", lambda route: route.abort())
    html = (PLUGIN / "source/ui/index.html").read_text(encoding="utf-8")
    script = FIXTURE.replace("LANGUAGE", repr(locale)).replace("THEME", repr(theme))
    if unsupported:
        script += "\ndelete window.ark.code"
    html = html.replace("<head>", "<head><script>" + script + "</script>")
    wrapper = ('<!doctype html><style>body{margin:0}iframe{display:block;border:none;width:100vw;height:100vh}</style>'
               + '<iframe sandbox="allow-scripts" srcdoc="' + escape(html, quote=True) + '"></iframe>')
    page.route("https://fixture.invalid/", lambda route: route.fulfill(body=wrapper, content_type="text/html; charset=utf-8"))
    page.goto("https://fixture.invalid/")
    frame = page.frames[1]
    expect(frame.locator("#list article")).to_have_count(0 if unsupported else 4)
    assert frame.evaluate("document.documentElement.scrollWidth <= innerWidth")
    return page, frame


def verify_actions(frame):
    ui = frame.locator
    ui("#search").fill("sync")
    expect(ui(".item")).to_have_count(1)
    ui("#filter").select_option("approval")
    expect(ui(".item")).to_have_count(0)
    ui("#clear").click()
    ui(".approval .open").click()
    assert frame.evaluate("fixture.calls[0]") == ["open", "1"]
    frame.evaluate("fixture.failure='pause'")
    ui(".pause").click()
    expect(ui("#message")).to_contain_text("未获授权")
    expect(ui("body")).not_to_contain_text("PRIVATE_FAILURE")
    frame.evaluate("fixture.failure='';fixture.delayed=true")
    ui("#refresh").click()
    ui(".pause").click()
    expect(ui(".item.paused")).to_have_count(2)
    frame.evaluate("fixture.resolve()")
    expect(ui(".item.paused")).to_have_count(2)
    ui("#ticket").fill("invalid ticket")
    ui("#create").click()
    expect(ui("#formError")).to_contain_text("工单号")
    ui("#ticket").fill("")
    ui("#intake").fill("x"*4001)
    ui("#create").click()
    expect(ui("#formError")).to_contain_text("4000")
    ui("#intake").fill("test demo")
    frame.evaluate("fixture.cancel=true")
    ui("#create").click()
    expect(ui("#intake")).to_have_value("test demo")
    assert frame.evaluate("fixture.calls.at(-1)[0]") == "create"
    frame.evaluate("fixture.cancel=false;fixture.failure='create'")
    ui("#create").click()
    expect(ui("#message")).to_contain_text("未获授权")
    expect(ui("#intake")).to_have_value("test demo")
    frame.evaluate("fixture.failure=''")
    ui("#create").click()
    expect(ui("#intake")).to_have_value("")
    assert frame.evaluate("fixture.calls.at(-1)[1].ticket").startswith("FLOW-")
    expect(ui(".item")).to_have_count(5)
    frame.evaluate("fixture.failure='list'")
    ui("#refresh").click()
    expect(ui("#sync")).to_contain_text("同步中断")
    expect(ui(".item")).to_have_count(5)
    frame.evaluate("fixture.failure='';fixture.rows=[]")
    expect(ui("#emptyHint")).to_be_visible(timeout=4500)
    assert frame.evaluate("fixture.count") >= 4


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--screenshots", action="store_true")
    args.add_argument("--channel", default="chrome")
    args.add_argument("--executable", type=Path)
    options = args.parse_args()
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(channel=None if options.executable else options.channel,
                                          executable_path=options.executable, headless=True)
        print("Chrome", browser.version)
        page, frame = view(browser, "zh-CN", "light", 1152, 800)
        if options.screenshots:
            folder = PLUGIN / "screenshots"
            folder.mkdir(exist_ok=True)
            page.screenshot(path=folder / "home.png")
        verify_actions(frame)
        page.close()
        page, frame = view(browser, "en", "dark", 1152, 800)
        expect(frame.locator("h1")).to_have_text("Development workflow")
        if options.screenshots:
            page.screenshot(path=folder / "dark.png")
        for width in (930, 762, 600, 385, 320):
            page.set_viewport_size({"width": width, "height": 800})
            assert frame.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        page.close()
        page, frame = view(browser, "zh-CN", "light", 390, 800, unsupported=True)
        expect(frame.locator("#create")).to_be_disabled()
        expect(frame.locator("#message")).to_contain_text("更新 ark")
        browser.close()
    print("Verified workflow list, actions, polling, error handling and responsive views.")


if __name__ == "__main__":
    main()
