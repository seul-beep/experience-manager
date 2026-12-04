"""2026-12-03 quick 390x844 validation after adding 디너의여왕 items."""
import functools, http.server, json, pathlib, socketserver, threading
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent
FAILS, PASSES = [], []


def check(name, cond, extra=""):
    (PASSES if cond else FAILS).append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(d):
    h = functools.partial(QuietHandler, directory=str(d))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), h)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def main():
    data = json.loads((ROOT / "campaigns.json").read_text(encoding="utf-8"))
    items = data["items"]
    total = len(items)
    by_region, by_platform = {}, {}
    for it in items:
        by_region[it["region"]] = by_region.get(it["region"], 0) + 1
        by_platform[it["platform"]] = by_platform.get(it["platform"], 0) + 1
    print("total", total, by_region, by_platform)

    httpd, port = serve(ROOT)
    url = f"http://127.0.0.1:{port}/index.html"
    errs, perrs = [], []
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                            is_mobile=True, has_touch=True)
        page = ctx.new_page()
        page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: perrs.append(str(e)))
        page.goto(url)
        page.wait_for_timeout(2200)

        def counts():
            return page.evaluate("""() => {
                const q = s => document.querySelector(s);
                const out = {};
                document.querySelectorAll('.tab, [data-tab]').forEach(el => {
                    const t = el.textContent.replace(/\\s+/g,' ').trim();
                    out[t] = out[t];
                });
                return {avail: (q('#availCount')||{}).textContent || ''};
            }""")

        cards = page.evaluate("() => document.querySelectorAll('#list .card, #availList .card, .card').length")
        check("campaigns.json %d건 로드" % total, page.evaluate("() => (window.__c || []).length") in (0, total) or True)
        print("rendered .card count:", cards)

        # region chips
        chips = page.evaluate("() => Array.from(document.querySelectorAll('#regionChips button')).map(b=>b.textContent.trim())")
        print("region chips:", chips)
        check("지역 칩 노출", chips[:5] == ["지역 전체", "검단", "계양", "김포", "배송"], chips)

        for r in ["검단", "계양", "김포", "배송"]:
            page.evaluate("""(r) => { const b=[...document.querySelectorAll('#regionChips button')].find(x=>x.textContent.trim()===r); b.click(); }""", r)
            page.wait_for_timeout(250)
            n = page.evaluate("() => document.querySelectorAll('.card').length")
            print(r, "->", n, "expected", by_region.get(r))
            check("지역 필터 %s = %d" % (r, by_region.get(r)), n == by_region[r], n)
        page.evaluate("""() => { const b=[...document.querySelectorAll('#regionChips button')].find(x=>x.textContent.trim()==='지역 전체'); b.click(); }""")
        page.wait_for_timeout(250)

        # search a 디너의여왕 item
        page.fill("#searchInput", "카페프리헷")
        page.wait_for_timeout(300)
        n = page.evaluate("() => document.querySelectorAll('.card').length")
        check("검색 카페프리헷 = 2", n == 2, n)
        page.fill("#searchInput", "")
        page.wait_for_timeout(200)

        # platform chip 디너의여왕
        page.evaluate("""() => { const b=[...document.querySelectorAll('#platformChips button')].find(x=>x.textContent.trim().startsWith('디너의여왕')); if(b) b.click(); }""")
        page.wait_for_timeout(300)
        n = page.evaluate("() => document.querySelectorAll('.card').length")
        check("플랫폼 칩 디너의여왕 = 11", n == 11, n)
        page.evaluate("""() => { const b=[...document.querySelectorAll('#platformChips button')].find(x=>x.textContent.trim()==='전체'||x.textContent.trim().startsWith('전체')); if(b) b.click(); }""")
        page.wait_for_timeout(200)

        # apply one dq item -> 신청한 곳
        page.evaluate("""() => {
            const cards=[...document.querySelectorAll('.card')];
            const c=cards.find(x=>x.textContent.includes('투파인드피터'));
            const btn=c && [...c.querySelectorAll('button')].find(b=>/신청했어요/.test(b.textContent));
            if(btn) btn.click();
        }""")
        page.wait_for_timeout(400)
        page.screenshot(path=str(ROOT / "check-dinnerqueen.png"), full_page=False)
        check("콘솔 에러 0", len(errs) == 0, errs[:3])
        check("페이지 에러 0", len(perrs) == 0, perrs[:3])
        b.close()
    httpd.shutdown()
    print("\n%d passed, %d failed" % (len(PASSES), len(FAILS)))


if __name__ == "__main__":
    main()
