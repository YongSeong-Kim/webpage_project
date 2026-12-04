#!/usr/bin/env python3
"""홈페이지 칼럼(한·영·일) 만들기. 검색으로 손님이 들어오게 글을 홈페이지에 쌓는다.

    python3 docs/gen_column_pages.py                      # 공개 글만 만들기 (올릴 때)
    python3 docs/gen_column_pages.py --preview <폴더>      # 초안(draft)까지 넣어 사이트 사본을 <폴더>에 만들기 (확인용)

글 쓰는 곳: docs/columns/<글이름>/ko.md, en.md, ja.md (세 언어 모두 있어야 함)
    ---
    title: 검색 결과에 나오는 제목
    desc: 검색 결과 설명 (한두 문장)
    date: 2026-12-04
    photo: product/Gundrill/1.jpg        (assets/img 아래, 맨 위 사진·목록 사진)
    related: gun-drilling, mct-machining (아래에 붙는 가공 분야 페이지)
    draft: true                          (확인 전이면 true. 공개하려면 지우거나 false)
    ---
    본문: 빈 줄로 문단 구분. "## 소제목", "### 작은 제목", "- 목록", "![설명](product/MCT/4.jpg)", **굵게**, [글자](주소)
          영상: "!video[설명](video/파일.mp4 column/표지.jpg)" (영상은 assets/video, 표지는 assets/img 아래)
          유튜브: "!youtube[설명](영상ID 올린날짜)" 가로 영상, "!youtube[설명](영상ID 올린날짜 short)" 쇼츠
                  (예: !youtube[공장 둘러보기](RomgY8cbD_I 2026-10-25)) → 구글용 VideoObject도 같이 붙음

만드는 것
- 글: column-<글이름>.html / -en.html / -ja.html (hreflang으로 세 언어 짝)
- 목록: column.html / column-en.html / column-ja.html
- 모든 페이지 위쪽 메뉴에 '칼럼' (번역 키 nav.column)
- sitemap.xml, llms.txt의 칼럼 주소
새 글을 올린 뒤에는 배포(deploy.yml)가 IndexNow로 빙·네이버·얀덱스에 새 주소를 알린다.
구글은 서치콘솔에서 '색인 생성 요청'을 따로 한다.
"""
import html
import json
import re
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "docs" / "columns"
SITE = "https://astm-eng.com"
LANGS = ("ko", "en", "ja")

T = {
    "ko": dict(nav="칼럼", hub_title="칼럼 - 가공·판금 이야기 | ASTM엔지니어링 · BSTM",
               hub_desc="인천 남동공단 ASTM엔지니어링·BSTM이 쓰는 CNC 가공, 건드릴, 판금 이야기. 가공을 맡기기 전에 알아두면 좋은 것들.",
               hub_lead="가공을 맡기기 전에 알아두면 좋은 것들을 현장에서 정리합니다.", home="홈", related="관련 가공 분야",
               more="읽기", quote_h="견적 문의",
               quote="도면(PDF, DWG, STEP 등), 수량, 납기를 메일로 보내 주시면 검토 후 견적드립니다.",
               quote_btn="견적 문의하기", mail="메일", phone="전화", tel="010-9077-2445", all="칼럼 전체 보기",
               org="ASTM엔지니어링"),
    "en": dict(nav="Column", hub_title="Column - Notes on Machining and Sheet Metal | ASTM Engineering · BSTM",
               hub_desc="Notes from ASTM Engineering and BSTM in Incheon, Korea on CNC machining, gun drilling and sheet metal. Things that help before you order parts.",
               hub_lead="Short notes from our shop. Things that help before you order machined or sheet metal parts.", home="Home",
               related="Related services", more="Read", quote_h="Request a quote",
               quote="Email us your drawing (PDF, DWG, STEP etc.), quantity and delivery date. We will check it and send a quote.",
               quote_btn="Request a quote", mail="Email", phone="Phone", tel="+82 10 9077 2445", all="All columns",
               org="ASTM Engineering"),
    "ja": dict(nav="コラム", hub_title="コラム - 切削加工・板金の話 | ASTMエンジニアリング・BSTM",
               hub_desc="韓国・仁川のASTMエンジニアリング・BSTMによる、CNC加工、ガンドリル、板金のコラム。加工をご依頼いただく前に知っておくと役立つこと。",
               hub_lead="加工をご依頼いただく前に知っておくと役立つことを、現場からまとめています。", home="ホーム",
               related="関連する加工分野", more="読む", quote_h="お見積り",
               quote="図面（PDF、DWG、STEPなど）、数量、納期をメールでお送りください。確認のうえお見積りします。",
               quote_btn="お見積り依頼", mail="メール", phone="電話", tel="+82 10 9077 2445", all="コラム一覧",
               org="ASTMエンジニアリング"),
}
HOME = {"ko": "index.html", "en": "en.html", "ja": "ja.html"}
CSS_VER = "20261205"


def esc(s):
    return html.escape(s, quote=True)


def url(slug, lang):
    return f"{slug}.html" if lang == "ko" else f"{slug}-{lang}.html"


def clean(name):
    """파일 이름 → 검색엔진용 주소 (.html 없는 주소)"""
    return SITE + "/" if name == "index.html" else f"{SITE}/{name[:-5]}"


# ---------------- 글 읽기 ----------------
def parse_md(path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise SystemExit(f"{path}: 맨 위 --- 머리말이 없음")
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    for k in ("title", "desc", "date", "photo"):
        if not meta.get(k):
            raise SystemExit(f"{path}: {k} 없음")
    meta["related"] = [x.strip() for x in meta.get("related", "").split(",") if x.strip()]
    meta["draft"] = meta.get("draft", "").lower() == "true"
    meta["body"] = text[m.end():]
    return meta


def inline(s):
    s = esc(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)
    return s


YT_RE = re.compile(r"!youtube\[([^\]]*)\]\(([A-Za-z0-9_-]{11}) (\d{4}-\d{2}-\d{2})( short)?\)")


def youtube_list(body):
    """본문 속 유튜브 영상들 → [(설명, ID, 날짜, 쇼츠여부)]"""
    return [(m.group(1), m.group(2), m.group(3), bool(m.group(4))) for m in YT_RE.finditer(body)]


def md_to_html(body, alt_default, lang):
    out = []
    for block in re.split(r"\n\s*\n", body.strip()):
        lines = block.strip().splitlines()
        if not lines:
            continue
        first = lines[0]
        if first.startswith("### "):
            out.append(f"<h3>{inline(first[4:])}</h3>")
        elif first.startswith("## "):
            out.append(f"<h2>{inline(first[3:])}</h2>")
        elif all(l.startswith("- ") for l in lines):
            out.append("<ul>\n" + "\n".join(f"  <li>{inline(l[2:])}</li>" for l in lines) + "\n</ul>")
        elif YT_RE.fullmatch(first) and len(lines) == 1:
            cap, vid, _, short = YT_RE.fullmatch(first).groups()
            out.append(f'<figure class="col-fig col-yt{" col-yt-short" if short else ""}"><div class="col-yt-box">'
                       f'<iframe src="https://www.youtube-nocookie.com/embed/{vid}" title="{esc(cap or alt_default)}" '
                       f'loading="lazy" allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; web-share" '
                       f'referrerpolicy="strict-origin-when-cross-origin" allowfullscreen></iframe></div>'
                       + (f"<figcaption>{esc(cap)}</figcaption>" if cap else "") + "</figure>")
        elif re.fullmatch(r"!video\[([^\]]*)\]\((\S+) (\S+)\)", first) and len(lines) == 1:
            # !video[설명](video/파일.mp4 column/표지.jpg) — 영상은 assets/video, 표지는 assets/img 아래
            cap, src, poster = re.fullmatch(r"!video\[([^\]]*)\]\((\S+) (\S+)\)", first).groups()
            out.append(f'<figure class="col-fig col-video"><video controls playsinline preload="none" '
                       f'poster="assets/img/{esc(poster)}" aria-label="{esc(cap or alt_default)}">'
                       f'<source src="assets/{esc(src)}" type="video/mp4"></video>'
                       + (f"<figcaption>{esc(cap)}</figcaption>" if cap else "") + "</figure>")
        elif re.fullmatch(r"!\[([^\]]*)\]\(([^)]+)\)", first) and len(lines) == 1:
            alt, src = re.fullmatch(r"!\[([^\]]*)\]\(([^)]+)\)", first).groups()
            out.append(f'<figure class="col-fig"><img src="assets/img/{esc(src)}" alt="{esc(alt or alt_default)}" loading="lazy">'
                       + (f"<figcaption>{esc(alt)}</figcaption>" if alt else "") + "</figure>")
        else:
            out.append("<p>" + inline(("" if lang == "ja" else " ").join(l.strip() for l in lines)) + "</p>")
    return "\n".join(out)


def load_articles(include_drafts):
    arts = []
    for d in sorted(p for p in SRC.iterdir() if p.is_dir()) if SRC.exists() else []:
        langs = {l: parse_md(d / f"{l}.md") for l in LANGS if (d / f"{l}.md").exists()}
        if set(langs) != set(LANGS):
            raise SystemExit(f"{d.name}: ko.md, en.md, ja.md가 다 있어야 함 (지금 {sorted(langs)})")
        if any(a["draft"] for a in langs.values()) and not include_drafts:
            continue
        arts.append(dict(slug="column-" + d.name, src=d.name, langs=langs, date=langs["ko"]["date"]))
    arts.sort(key=lambda a: (a["date"], a["slug"]), reverse=True)
    return arts


# ---------------- 페이지 틀 (product.html의 머리·꼬리) ----------------
def shell(root):
    src = (root / "product.html").read_text(encoding="utf-8")
    head_assets = src[src.index("  <!-- Favicons -->"):src.index("  <!-- =======================================================")]
    body_top = src[src.index("<body>"):src.index('  <main id="main">')]
    footer = src[src.index('  <footer id="footer"'):src.index("</body>")]
    return head_assets, body_top, footer


def page_head(root, lang, title, desc, slug, og_img, ld, og_type="website"):
    head_assets = shell(root)[0]
    me = url(slug, lang)
    alts = "\n".join(f'  <link rel="alternate" hreflang="{l}" href="{clean(url(slug, l))}">' for l in LANGS)
    return f"""<!DOCTYPE html>
<html lang="{lang}">

<head>
  <meta charset="utf-8">
  <meta content="width=device-width, initial-scale=1.0" name="viewport">

  <title>{esc(title)}</title>
  <meta content="{esc(desc)}" name="description">
  <link rel="canonical" href="{clean(me)}">
{alts}
  <link rel="alternate" hreflang="x-default" href="{clean(url(slug, 'en'))}">
  <meta name="astm-page-lang" content="{lang}">
  <meta property="og:type" content="{og_type}">
  <meta property="og:site_name" content="{esc(T[lang]['org'])} · BSTM">
  <meta property="og:title" content="{esc(title)}">
  <meta property="og:description" content="{esc(desc)}">
  <meta property="og:url" content="{clean(me)}">
  <meta property="og:image" content="{og_img}">

{head_assets}  <link href="assets/css/service.css?v={CSS_VER}" rel="stylesheet">

  <script type="application/ld+json">
{json.dumps(ld, ensure_ascii=False, indent=2)}
  </script>
</head>

"""


def crumbs(h1, items, h1_tag="h1"):
    lis = "\n".join(f'            <li><a href="{u}">{esc(n)}</a></li>' if u else f"            <li>{esc(n)}</li>" for n, u in items)
    return f"""    <div class="breadcrumbs">
      <div class="container">
        <div class="d-flex justify-content-between align-items-center">
          <{h1_tag} class="svc-h1">{esc(h1)}</{h1_tag}>
          <ol>
{lis}
          </ol>
        </div>
      </div>
    </div><!-- End Breadcrumbs -->
"""


def quote_box(lang):
    t = T[lang]
    return f"""        <div class="svc-quote">
          <h2>{esc(t['quote_h'])}</h2>
          <p>{esc(t['quote'])}</p>
          <p class="svc-contact">{esc(t['mail'])}: <a href="mailto:sskim@astm-eng.com">sskim@astm-eng.com</a> · {esc(t['phone'])}: <a href="tel:+821090772445">{t['tel']}</a></p>
          <a class="svc-btn" href="contact.html#contact-form">{esc(t['quote_btn'])}</a>
        </div>"""


def service_name(root, slug, lang):
    """가공 분야 페이지의 제목(h1)을 그대로 가져온다"""
    f = root / url(slug, lang)
    if not f.exists():
        raise SystemExit(f"related에 적은 가공 분야 페이지가 없음: {f.name}")
    return html.unescape(re.search(r'<h1 class="svc-h1">(.*?)</h1>', f.read_text(encoding="utf-8")).group(1))


def publisher(lang):
    return {"@type": "Organization", "name": T[lang]["org"], "url": SITE + "/",
            "logo": {"@type": "ImageObject", "url": SITE + "/assets/img/company_logo/ASTM_LOGO_copy_trim.png"}}


def build_article(root, a, lang):
    c, t = a["langs"][lang], T[lang]
    me = url(a["slug"], lang)
    img = f"{SITE}/assets/img/{c['photo']}"
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Article", "headline": c["title"], "description": c["desc"], "image": img,
         "datePublished": c["date"], "dateModified": c.get("updated", c["date"]), "inLanguage": lang,
         "mainEntityOfPage": clean(me), "author": publisher(lang), "publisher": publisher(lang)},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": t["home"], "item": clean(HOME[lang])},
            {"@type": "ListItem", "position": 2, "name": t["nav"], "item": clean(url("column", lang))},
            {"@type": "ListItem", "position": 3, "name": c["title"], "item": clean(me)}]}]}
    for cap, vid, day, _ in youtube_list(c["body"]):
        ld["@graph"].append({"@type": "VideoObject", "name": cap or c["title"], "description": cap or c["desc"],
                             "thumbnailUrl": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", "uploadDate": day,
                             "embedUrl": f"https://www.youtube.com/embed/{vid}",
                             "url": f"https://www.youtube.com/watch?v={vid}"})
    head = page_head(root, lang, f"{c['title']} | {t['org']}", c["desc"], a["slug"], img, ld, og_type="article")
    rel = "\n".join(f'            <li><a href="{url(s, lang)}">{esc(service_name(root, s, lang))}</a></li>' for s in c["related"])
    rel_box = f"""        <div class="svc-others">
          <h2>{esc(t['related'])}</h2>
          <ul>
{rel}
          </ul>
        </div>
""" if c["related"] else ""
    main = f"""  <main id="main">

{crumbs(t['nav'], [(t['home'], HOME[lang]), (t['nav'], url('column', lang)), (c['title'], None)], h1_tag="p")}
    <section class="svc col-article">
      <div class="container">
        <article class="col-body">
          <h1>{esc(c['title'])}</h1>
          <p class="col-date"><time datetime="{c['date']}">{c['date']}</time> · {esc(t['org'])}</p>
          <figure class="col-fig col-hero"><img src="assets/img/{esc(c['photo'])}" alt="{esc(c['title'])}"></figure>
{md_to_html(c['body'], c['title'], lang)}
        </article>

{quote_box(lang)}

{rel_box}        <p class="col-all"><a href="{url('column', lang)}">&lsaquo; {esc(t['all'])}</a></p>
      </div>
    </section>

  </main><!-- End #main -->

"""
    _, body_top, footer = shell(root)
    return head + body_top + main + footer + "</body>\n\n</html>\n"


def build_hub(root, arts, lang):
    t = T[lang]
    me = url("column", lang)
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Blog", "name": t["nav"], "url": clean(me), "inLanguage": lang, "publisher": publisher(lang),
         "blogPost": [{"@type": "BlogPosting", "headline": a["langs"][lang]["title"], "url": clean(url(a["slug"], lang)),
                       "datePublished": a["date"]} for a in arts]},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": t["home"], "item": clean(HOME[lang])},
            {"@type": "ListItem", "position": 2, "name": t["nav"], "item": clean(me)}]}]}
    head = page_head(root, lang, t["hub_title"], t["hub_desc"], "column", SITE + "/assets/img/factory/floor.jpg", ld)
    items = "\n".join(f"""          <div class="col-md-6 col-lg-4">
            <a class="svc-tile col-tile" href="{url(a['slug'], lang)}">
              <span class="svc-tile-img"><img src="assets/img/{esc(a['langs'][lang]['photo'])}" alt="{esc(a['langs'][lang]['title'])}" loading="lazy"></span>
              <span class="svc-tile-body"><strong>{esc(a['langs'][lang]['title'])}</strong><small>{esc(a['langs'][lang]['desc'])}</small><em>{a['date']} · {esc(t['more'])} &rsaquo;</em></span>
            </a>
          </div>""" for a in arts)
    main = f"""  <main id="main">

{crumbs(t['nav'], [(t['home'], HOME[lang]), (t['nav'], None)])}
    <section class="svc">
      <div class="container">
        <p class="svc-lead">{esc(t['hub_lead'])}</p>
        <div class="row g-3 svc-tiles col-list">
{items}
        </div>

{quote_box(lang)}
      </div>
    </section>

  </main><!-- End #main -->

"""
    _, body_top, footer = shell(root)
    return head + body_top + main + footer + "</body>\n\n</html>\n"


# ---------------- 메뉴·사이트맵·llms.txt ----------------
NAV_AFTER = re.compile(r'( *)<li><a href="([^"]*)" data-i18n="nav\.services">([^<]*)</a></li>\n')
NAV_COLUMN = re.compile(r' *<li><a href="[^"]*" data-i18n="nav\.column">[^<]*</a></li>\n')
SERVICES_TEXT = {"가공 분야": "ko", "Services": "en", "加工分野": "ja"}


def add_nav(root):
    """모든 페이지 위쪽 메뉴의 '가공 분야' 다음에 '칼럼'을 넣는다.
    주소·글자는 그 페이지의 '가공 분야' 링크를 따른다 (services-en.html → column-en.html, 글자 언어도 같게).
    다른 생성기(gen_service_pages.py, gen_main_pages.py)를 돌린 뒤에 이것을 다시 돌려도 결과가 같다."""
    for f in sorted(root.glob("*.html")):
        s = f.read_text(encoding="utf-8")
        nav = re.search(r'<nav id="navbar".*?</nav>', s, re.S)
        if not nav:
            continue
        block = NAV_COLUMN.sub("", nav.group(0))
        m = NAV_AFTER.search(block)
        if not m:   # sample-inner-page처럼 검색에 안 내보내는 옛 페이지
            print(f"건너뜀 (메뉴에 '가공 분야' 없음): {f.name}")
            continue
        indent, svc_href, svc_text = m.groups()
        lang = SERVICES_TEXT.get(svc_text.strip(), "ko")
        href = svc_href.replace("services", "column", 1)
        item = f'{indent}<li><a href="{href}" data-i18n="nav.column">{T[lang]["nav"]}</a></li>\n'
        block = block[:m.end()] + item + block[m.end():]
        f.write_text(s[:nav.start()] + block + s[nav.end():], encoding="utf-8")


def update_sitemap(root, arts):
    f = root / "sitemap.xml"
    s = f.read_text(encoding="utf-8")
    s = re.sub(r"  <url><loc>https://astm-eng\.com/column[^<]*</loc>.*?</url>\n", "", s)
    newest = max((a["date"] for a in arts), default="2026-12-04")
    rows = []
    for l in LANGS:
        rows.append(f"  <url><loc>{clean(url('column', l))}</loc><lastmod>{newest}</lastmod></url>")
    for a in arts:
        for l in LANGS:
            c = a["langs"][l]
            rows.append(f"  <url><loc>{clean(url(a['slug'], l))}</loc><lastmod>{c.get('updated', c['date'])}</lastmod></url>")
    s = s.replace("</urlset>", "\n".join(rows) + "\n</urlset>")
    f.write_text(s, encoding="utf-8")


def update_llms(root, arts):
    f = root / "llms.txt"
    s = f.read_text(encoding="utf-8")
    s = re.sub(r"\n## Columns\n.*?(?=\n## |\Z)", "\n", s, flags=re.S)
    lines = ["", "## Columns", f"- [Column list](https://astm-eng.com/column-en) (Korean: https://astm-eng.com/column, Japanese: https://astm-eng.com/column-ja)"]
    for a in arts:
        lines.append(f"- [{a['langs']['en']['title']}]({clean(url(a['slug'], 'en'))}) "
                     f"(Korean: {clean(url(a['slug'], 'ko'))}, Japanese: {clean(url(a['slug'], 'ja'))})")
    block = "\n".join(lines) + "\n"
    if "\n## Contact" in s:
        s = s.replace("\n## Contact", block + "\n## Contact", 1)
    else:
        s = s.rstrip("\n") + "\n" + block
    s = re.sub(r"\n{3,}", "\n\n", s)
    f.write_text(s, encoding="utf-8")


def generate(root, include_drafts):
    arts = load_articles(include_drafts)
    for old in root.glob("column-*.html"):
        old.unlink()
    add_nav(root)
    for a in arts:
        for l in LANGS:
            (root / url(a["slug"], l)).write_text(build_article(root, a, l), encoding="utf-8")
    for l in LANGS:
        (root / url("column", l)).write_text(build_hub(root, arts, l), encoding="utf-8")
    update_sitemap(root, arts)
    update_llms(root, arts)
    return arts


if __name__ == "__main__":
    if "--preview" in sys.argv:
        out = Path(sys.argv[sys.argv.index("--preview") + 1]).resolve()
        if out == REPO or REPO in out.parents:
            raise SystemExit("미리보기 폴더는 레포 바깥에 둔다")
        if out.exists():
            shutil.rmtree(out)
        shutil.copytree(REPO, out, ignore=shutil.ignore_patterns(".git", "tests", "docs"))
        arts = generate(out, include_drafts=True)
        print(f"미리보기: {out}/column.html (글 {len(arts)}개, 초안 포함)")
    else:
        arts = generate(REPO, include_drafts=False)
        print(f"만듦: 칼럼 글 {len(arts)}개 (초안 제외)")
