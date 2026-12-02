#!/usr/bin/env python3
"""메인 화면을 언어별 주소로 만든다: / (한국어), /en (영어), /ja (일본어).

    python3 docs/gen_main_pages.py

- 틀은 index.html 하나. 내용을 고칠 때는 index.html(또는 assets/js/i18n.js 번역)만 고치고 이 프로그램을 다시 돌린다.
- data-i18n 글은 assets/js/i18n.js 번역을 그대로 HTML에 써 넣는다. 그래야 검색 로봇이 언어마다 다른 페이지로 읽는다.
  (예전에는 주소 하나에서 브라우저가 글자만 바꿨기 때문에 구글은 한국어판만 알았다.)
- 세 페이지는 hreflang으로 서로 짝을 알려 준다. 처음 온 사람은 i18n.js가 브라우저 언어 쪽으로 한 번 보내 준다(검색 로봇 제외).
- 여러 번 돌려도 결과가 같다. 가공 분야 페이지를 다시 만들면(gen_service_pages.py) 이것도 다시 돌린다.
"""
import html
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://astm-eng.com"

LANGS = {
    "ko": dict(
        file="index.html", url=f"{SITE}/",
        title="인천 CNC·MCT 정밀가공 · 판금 | ASTM엔지니어링 · BSTM (ASTM Engineering)",
        desc="인천 남동구 20년 CNC 선반·MCT 정밀가공(ASTM엔지니어링)과 레이저·절곡·용접 판금(BSTM). CNC machining, CNC turning and sheet metal fabrication in Incheon, Korea.",
        site_name="ASTM엔지니어링 · BSTM"),
    "en": dict(
        file="en.html", url=f"{SITE}/en",
        title="CNC Machining & Sheet Metal in Incheon, Korea | ASTM Engineering · BSTM",
        desc="ASTM Engineering in Incheon, Korea: CNC turning, CNC milling and gun drilling for 20 years, plus laser cutting, bending and welding at BSTM Sheet Metal. Send us your drawing for a quote.",
        site_name="ASTM Engineering · BSTM"),
    "ja": dict(
        file="ja.html", url=f"{SITE}/ja",
        title="韓国・仁川の切削加工・板金加工 | ASTMエンジニアリング・BSTM",
        desc="韓国・仁川で20年。CNC旋盤・マシニング・ガンドリル加工（ASTMエンジニアリング）と、レーザー切断・曲げ・溶接の板金加工（BSTM）を一か所で。図面をお送りいただければお見積りします。",
        site_name="ASTMエンジニアリング・BSTM"),
}

# 일본어 메인에만 들어가는 "일본 손님께" 칸 (아빠 확인: RK 이름 써도 됨, 12/2)
JA_EXTRA = """    <!-- ja-customers:start -->
    <section id="for-japan" class="for-japan">
      <div class="container">
        <div class="section-header">
          <h2>日本のお客様へ</h2>
        </div>
        <div class="row justify-content-center">
          <div class="col-lg-9">
            <p>韓国・仁川の自社工場で、切削加工（CNC旋盤・マシニング・ガンドリル）と板金加工（レーザー切断・曲げ・溶接）をまとめてお受けしています。</p>
            <ul class="for-japan-list">
              <li><i class="bi bi-check2"></i> RK様をはじめ、日本のお客様の部品を製作しています。</li>
              <li><i class="bi bi-check2"></i> 図面（DXF・DWG・STEP・PDF）をメールでお送りいただければ、お見積りいたします。</li>
              <li><i class="bi bi-check2"></i> 切削部品と板金部品を一か所で製作できるので、別々に手配する手間が減ります。</li>
              <li><i class="bi bi-check2"></i> 日本語・英語でのお問い合わせも承ります。</li>
            </ul>
            <p class="for-japan-cta">
              <a class="btn-get-started" href="mailto:sskim@astm-eng.com">sskim@astm-eng.com</a>
              <a class="btn-get-started btn-secondary-ja" href="services-ja.html">加工分野を見る</a>
            </p>
          </div>
        </div>
      </div>
    </section>
    <!-- ja-customers:end -->

"""


def load_dict():
    """assets/js/i18n.js 안의 번역(DICT)을 node로 꺼낸다."""
    js = r"""
const fs = require("fs");
const s = fs.readFileSync(process.argv[1], "utf8");
const code = s.slice(s.indexOf("const DICT = "), s.indexOf("function normalizeLang")).replace(/^const DICT = /, "DICT = ");
let DICT; eval(code); process.stdout.write(JSON.stringify(DICT));
"""
    out = subprocess.run(["node", "-e", js, str(ROOT / "assets/js/i18n.js")], check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


def attr_escape(s):
    return html.escape(s, quote=True)


def translate_body(doc, d):
    """data-i18n 붙은 태그의 내용을 번역으로 바꾼다. 태그 안에 같은 태그가 다시 들어가는 경우는 없음(검사함)."""
    def repl(m):
        tag, attrs, inner = m.group(1), m.group(2), m.group(3)
        key = re.search(r'data-i18n="([^"]+)"', attrs).group(1)
        if key not in d:
            return m.group(0)
        if f"<{tag}" in inner:
            raise SystemExit(f"{tag} 안에 {tag}가 또 있어서 바꿀 수 없음: {key}")
        value = d[key] if "data-i18n-html" in attrs else html.escape(d[key], quote=False)
        return f"<{tag}{attrs}>{value}</{tag}>"
    doc = re.sub(r'<([a-z0-9]+)(\s[^>]*data-i18n="[^"]+"[^>]*)>(.*?)</\1>', repl, doc, flags=re.S)

    def repl_attr(m):
        tag_open = m.group(0)
        key = re.search(r'data-i18n="([^"]+)"', tag_open).group(1)
        attrs = re.search(r'data-i18n-attr="([^"]+)"', tag_open).group(1)
        for a in [x.strip() for x in attrs.split(",") if x.strip()]:
            if key in d:
                tag_open = re.sub(rf'\s{a}="[^"]*"', f' {a}="{attr_escape(d[key])}"', tag_open)
        return tag_open
    doc = re.sub(r'<[a-z0-9]+\s[^>]*data-i18n-attr="[^"]+"[^>]*>', repl_attr, doc)

    def repl_title(m):
        tag_open, key = m.group(0), m.group(1)
        if key in d:
            for a in ("title", "data-title"):
                tag_open = re.sub(rf'\s{a}="[^"]*"', f' {a}="{attr_escape(d[key])}"', tag_open)
        return tag_open
    doc = re.sub(r'<[a-z0-9]+\s[^>]*data-i18n-title="([^"]+)"[^>]*>', repl_title, doc)
    return doc


def set_head(doc, lang):
    c = LANGS[lang]
    doc = re.sub(r'<html lang="[^"]*">', f'<html lang="{lang}">', doc, count=1)
    doc = re.sub(r"<title>.*?</title>", f"<title>{html.escape(c['title'], quote=False)}</title>", doc, count=1, flags=re.S)
    doc = re.sub(r'<meta content="[^"]*" name="description">', f'<meta content="{attr_escape(c["desc"])}" name="description">', doc, count=1)
    doc = re.sub(r'<meta property="og:title" content="[^"]*">', f'<meta property="og:title" content="{attr_escape(c["title"])}">', doc, count=1)
    doc = re.sub(r'<meta property="og:description" content="[^"]*">', f'<meta property="og:description" content="{attr_escape(c["desc"])}">', doc, count=1)
    doc = re.sub(r'<meta property="og:url" content="[^"]*">', f'<meta property="og:url" content="{c["url"]}">', doc, count=1)
    doc = re.sub(r'<meta property="og:site_name" content="[^"]*">', f'<meta property="og:site_name" content="{attr_escape(c["site_name"])}">', doc, count=1)
    doc = re.sub(r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{c["url"]}">', doc, count=1)

    block = ["  <!-- lang-alternates:start (docs/gen_main_pages.py) -->"]
    for l in ("ko", "en", "ja"):
        block.append(f'  <link rel="alternate" hreflang="{l}" href="{LANGS[l]["url"]}">')
    # 한·일이 아닌 나라 사람에게는 영어 메인 (가공 분야 페이지와 같음)
    block.append(f'  <link rel="alternate" hreflang="x-default" href="{LANGS["en"]["url"]}">')
    block.append(f'  <meta name="astm-page-lang" content="{lang}">')
    if lang == "ko":
        # 처음 온 사람을 브라우저 언어 쪽 메인으로 한 번 보내 준다 (assets/js/i18n.js)
        block.append('  <meta name="astm-lang-auto" content="main">')
    block.append("  <!-- lang-alternates:end -->")
    block = "\n".join(block) + "\n"
    doc = re.sub(r"  <!-- lang-alternates:start.*?<!-- lang-alternates:end -->\n", "", doc, flags=re.S)
    canon = re.search(r'<link rel="canonical" href="[^"]*">\n', doc)
    return doc[:canon.end()] + block + doc[canon.end():]


def set_extra(doc, lang):
    doc = re.sub(r"    <!-- ja-customers:start -->.*?<!-- ja-customers:end -->\n\n", "", doc, flags=re.S)
    if lang == "ja":
        marker = "    <!-- ======= About Section ======= -->"
        i = doc.index(marker)
        doc = doc[:i] + JA_EXTRA + doc[i:]
    return doc


def keep_own_cards(doc, lang):
    """홈의 가공 분야 카드는 한·영·일 세 벌이 들어 있다(gen_service_pages.py). 그 언어 것만 남긴다."""
    for other in ("ko", "en", "ja"):
        if other != lang:
            doc = re.sub(rf'\n *<div class="row g-3 svc-tiles only-{other}">.*?\n        </div>(?=\n)', "", doc, count=1, flags=re.S)
    return doc


def main():
    dicts = load_dict()
    template = (ROOT / "index.html").read_text(encoding="utf-8")
    if 'svc-tiles only-en' not in template:
        raise SystemExit("index.html에 세 언어 카드가 없음: 먼저 python3 docs/gen_service_pages.py . 를 돌린다")
    for lang, c in LANGS.items():
        doc = set_head(template, lang)
        doc = translate_body(doc, dicts[lang])
        doc = set_extra(doc, lang)
        if lang != "ko":   # index.html은 틀이라 세 벌 그대로 둔다
            doc = keep_own_cards(doc, lang)
        (ROOT / c["file"]).write_text(doc, encoding="utf-8")
        print("만듦:", c["file"])


if __name__ == "__main__":
    main()
