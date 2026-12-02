"""실제 브라우저(Chromium)로 확대·축소·휴대폰 화면에서 홈페이지가 깨지지 않는지 보는 시험.
GitHub Actions에서 배포 전에 돈다.

맥에서 직접 돌리려면 (선택, 브라우저를 받아서 무거움):
    pip install playwright && python -m playwright install chromium
    python3 tests/test_layout.py

브라우저 확대는 "화면 폭이 줄고 글자가 커지는 것"과 같아서,
노트북 화면(1440×800)을 확대 비율로 나눈 크기로 열어 본다. (125% → 1152×640)

예전에 고장 났던 것을 그대로 시험한다 (PR #45).
- 첫 화면 슬라이드 점(●○)이 글자·버튼 사이에 끼었음 (위치가 아래에서 180px로 고정)
- BSTM 로고 뒤에 연한 회색 상자가 보였음 (로고 배경이 투명이 아니었음)
- 125% 확대에서 메뉴가 ≡ 버튼으로 바뀌었음 (기준 1280px)
- 크게 확대하면 첫 화면 제목이 위 메뉴에 붙었음
"""
import os
import re
import sys
import threading
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pages_server import serve  # noqa: E402

PORT = 8798
BASE = f"http://127.0.0.1:{PORT}"
ROOT = Path(__file__).resolve().parent.parent

LAPTOP = (1440, 800)
ZOOMS = [0.67, 1.0, 1.25, 1.5, 2.0]
# 이 폭 이상이면 메뉴가 펼쳐져 있어야 한다 (노트북 125% 확대까지)
DESKTOP_MENU_MIN = 1100
PHONES = [(390, 844)]   # 아이폰


def sizes():
    """(이름, 폭, 높이, 배율) 목록: 노트북 확대·축소 + 휴대폰·태블릿."""
    out = [(f"laptop {int(z * 100)}%", round(LAPTOP[0] / z), round(LAPTOP[1] / z), z) for z in ZOOMS]
    out += [(f"{w}x{h}", w, h, 2) for w, h in PHONES]
    return out


def sitemap_paths():
    locs = re.findall(r"<loc>https://astm-eng\.com([^<]*)</loc>", (ROOT / "sitemap.xml").read_text(encoding="utf-8"))
    return [p or "/" for p in locs]


HERO_JS = """() => {
  const r = el => el && el.getBoundingClientRect();
  const header = r(document.querySelector('#header'));
  const hero = r(document.querySelector('#hero'));
  const item = document.querySelector('#hero .carousel-item.active');
  const title = r(item.querySelector('h2'));
  const parts = [...item.querySelectorAll('h2, p, a')].filter(e => e.offsetParent).map(r);
  const dots = r(document.querySelector('#hero .carousel-indicators'));
  return {
    headerBottom: header.bottom, heroTop: hero.top, heroBottom: hero.bottom,
    titleTop: title.top,
    contentBottom: Math.max(...parts.map(p => p.bottom)),
    dotsTop: dots.top, dotsBottom: dots.bottom,
  };
}"""

HEADER_JS = """() => {
  const vw = document.documentElement.clientWidth;
  const r = el => el.getBoundingClientRect();
  const logos = [...document.querySelectorAll('#header .logo img')].filter(e => e.offsetParent).map(r);
  const burger = document.querySelector('#header .mobile-nav-show');
  const burgerShown = burger && getComputedStyle(burger).display !== 'none';
  const items = [...document.querySelectorAll('#navbar > ul > li')].map(r).filter(b => b.width > 0);
  const lang = document.querySelector('#navbar-language');
  return {
    vw, burgerShown,
    header: r(document.querySelector('#header')),
    logoRight: Math.max(...logos.map(b => b.right)),
    logoLeft: Math.min(...logos.map(b => b.left)),
    navLeft: items.length ? Math.min(...items.map(b => b.left)) : null,
    navRight: items.length ? Math.max(...items.map(b => b.right)) : null,
    navRows: new Set(items.map(b => Math.round(b.top))).size,
    langLeft: lang ? r(lang).left : null,
    langRight: lang ? r(lang).right : null,
  };
}"""

# 머리글 로고 그림의 네 귀퉁이가 투명한지 (불투명하면 흰 머리글 위에 상자가 보임)
LOGO_ALPHA_JS = """async () => {
  const out = [];
  for (const img of document.querySelectorAll('#header .logo img')) {
    await img.decode().catch(() => {});
    const c = document.createElement('canvas');
    c.width = img.naturalWidth; c.height = img.naturalHeight;
    const g = c.getContext('2d'); g.drawImage(img, 0, 0);
    const w = c.width - 1, h = c.height - 1;
    const a = [[0, 0], [w, 0], [0, h], [w, h]].map(([x, y]) => g.getImageData(x, y, 1, 1).data[3]);
    out.push({src: img.getAttribute('src'), corners: a});
  }
  return out;
}"""


class LayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = serve(PORT)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.pw = sync_playwright().start()
        # PW_CHANNEL=chrome 이면 컴퓨터에 깔린 Chrome을 씀 (GitHub Actions)
        cls.browser = cls.pw.chromium.launch(channel=os.environ.get("PW_CHANNEL") or None)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.httpd.shutdown()

    def open(self, path, w, h, scale):
        ctx = self.browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=scale, locale="ko-KR")
        # 바깥 주소(글꼴·유튜브 등)는 막아서 시험이 인터넷에 흔들리지 않게
        ctx.route(re.compile(r"^https?://(?!127\.0\.0\.1)"), lambda r: r.abort())
        page = ctx.new_page()
        page.goto(BASE + path, wait_until="load")
        page.wait_for_timeout(500)
        return ctx, page

    def test_first_screen_and_header_at_every_zoom(self):
        """확대·축소·휴대폰마다 한 번씩 열어서 첫 화면과 머리글을 함께 본다.
        - 첫 화면: 제목이 메뉴 밑에 숨지 않고, 점(●○)이 글자·버튼과 겹치지 않고 첫 화면 안에 있다
        - 머리글: 125% 확대까지 메뉴가 펼쳐져 한 줄, 로고·메뉴·Language가 겹치지 않고 화면 안"""
        for name, w, h, s in sizes():
            with self.subTest(size=name):
                ctx, page = self.open("/", w, h, s)
                try:
                    m = page.evaluate(HERO_JS)
                    self.assertGreaterEqual(m["titleTop"], m["headerBottom"] + 8,
                                            f"{name}: 제목이 위 메뉴에 붙거나 가려짐 {m}")
                    self.assertGreaterEqual(m["dotsTop"], m["contentBottom"] + 4,
                                            f"{name}: 슬라이드 점이 글자·버튼과 겹침 {m}")
                    self.assertLessEqual(m["dotsBottom"], m["heroBottom"],
                                         f"{name}: 슬라이드 점이 첫 화면 밖으로 나감 {m}")

                    m = page.evaluate(HEADER_JS)
                    self.assertGreaterEqual(m["logoLeft"], 0, f"{name}: 로고가 화면 왼쪽 밖 {m}")
                    self.assertLessEqual(m["header"]["height"], 110, f"{name}: 머리글이 너무 커짐(줄바꿈?) {m}")
                    if w >= DESKTOP_MENU_MIN:
                        self.assertFalse(m["burgerShown"], f"{name}: 폭 {w}px인데 메뉴가 ≡ 버튼으로 바뀜")
                        self.assertEqual(m["navRows"], 1, f"{name}: 메뉴가 두 줄로 넘어감 {m}")
                        self.assertLessEqual(m["logoRight"], m["navLeft"], f"{name}: 로고와 메뉴가 겹침 {m}")
                        self.assertLessEqual(m["navRight"], m["langLeft"] + 1, f"{name}: 메뉴와 Language가 겹침 {m}")
                    else:
                        self.assertTrue(m["burgerShown"], f"{name}: 좁은 화면인데 ≡ 버튼이 없음")
                    if m["langRight"] is not None:
                        self.assertLessEqual(m["langRight"], m["vw"] + 1, f"{name}: Language가 화면 오른쪽 밖 {m}")
                finally:
                    ctx.close()

    def test_header_logos_are_transparent(self):
        """머리글 로고 그림은 배경이 투명해야 한다 (불투명하면 회색·흰 상자가 비침)."""
        ctx, page = self.open("/", *LAPTOP, 1)
        try:
            for logo in page.evaluate(LOGO_ALPHA_JS):
                with self.subTest(logo=logo["src"]):
                    self.assertEqual(logo["corners"], [0, 0, 0, 0],
                                     f"{logo['src']}: 귀퉁이가 투명하지 않음 (머리글에 상자가 보임)")
        finally:
            ctx.close()

    def test_no_sideways_scroll_on_any_page(self):
        """모든 페이지가 노트북 100%·휴대폰에서 옆으로 밀리지(가로 스크롤) 않는다."""
        checks = [("laptop 100%", *LAPTOP, 1), ("390x844", 390, 844, 2)]
        for path in sitemap_paths():
            for name, w, h, s in checks:
                with self.subTest(page=path, size=name):
                    ctx, page = self.open(path, w, h, s)
                    try:
                        sw, cw = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
                        self.assertLessEqual(sw, cw + 1, f"{path} {name}: 가로로 {sw - cw}px 넘침")
                    finally:
                        ctx.close()


if __name__ == "__main__":
    unittest.main(verbosity=1)
