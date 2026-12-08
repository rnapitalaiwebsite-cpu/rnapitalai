#!/usr/bin/env python3
"""Build the R. Napitalai Limited website.

Reads the editable content in content/ (written by staff through /admin),
renders every page, and writes a static site to _site/.

No third-party packages are needed: Python 3.8+ only.

Usage:
  python3 build.py                     # production build (indexable)
  python3 build.py --staging           # adds a staging banner and blocks search engines
  python3 build.py --relative          # links work when opened from a folder or a preview host
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
STATIC = ROOT / "static"

ap = argparse.ArgumentParser()
ap.add_argument("--out", default="_site")
ap.add_argument("--staging", action="store_true")
ap.add_argument("--relative", action="store_true")
ARGS = ap.parse_args()
OUT = ROOT / ARGS.out

esc = lambda s: html.escape(str(s or ""), quote=True)


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_folder(name, key="order"):
    items = []
    for p in sorted((CONTENT / name).glob("*.json")):
        item = load(p)
        # Staff editors may leave the web address blank: use the file name instead.
        if not str(item.get("slug") or "").strip():
            item["slug"] = re.sub(r"[^a-z0-9]+", "-", p.stem.lower()).strip("-")
        items.append(item)
    return sorted(items, key=lambda x: (x.get(key) is None, x.get(key, 0)))


SET = load(CONTENT / "settings.json")
HOME = load(CONTENT / "home.json")
ABOUT = load(CONTENT / "about.json")
CAREERS = load(CONTENT / "careers.json") if (CONTENT / "careers.json").exists() else None
SERVICES = load_folder("services")
PROJECTS = load_folder("projects")
TEAM = load_folder("team")
NEWS = sorted(load_folder("news", key="date"), key=lambda n: str(n.get("date", "")), reverse=True)
SITE_URL = SET["site_url"].rstrip("/")


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")


# ---------- URL helpers -------------------------------------------------
class Page:
    """Tracks where the page being rendered lives, for relative links."""
    path = "/"


def depth_prefix():
    parts = [p for p in Page.path.strip("/").split("/") if p and not p.endswith(".html")]
    return "../" * len(parts) if parts else "./"


def link(target):
    """Site link. target is an absolute site path like /about/ or /about/#x."""
    if not target or re.match(r"^(https?:|mailto:|tel:|#)", target):
        return target
    if not ARGS.relative:
        return target
    path, _, frag = target.partition("#")
    rel = depth_prefix() + path.lstrip("/")
    if rel.endswith("/") or path == "/":
        rel += "index.html"
    return rel + ("#" + frag if frag else "")


def asset(src):
    if not src or re.match(r"^(https?:|data:)", src):
        return src
    return depth_prefix() + src.lstrip("/") if ARGS.relative else src


def absolute(src):
    return src if re.match(r"^https?:", src or "") else SITE_URL + "/" + (src or "").lstrip("/")


def img_tag(src, alt="", cls="", sizes="100vw", lazy=True, extra=""):
    """Responsive <img>. Uses the -800 twin of a -1600 image when one exists."""
    if not src:
        return ""
    srcset = ""
    m = re.match(r"^(.*)-1600(\.\w+)$", src)
    if m and (STATIC / (m.group(1) + "-800" + m.group(2)).lstrip("/")).exists():
        small = m.group(1) + "-800" + m.group(2)
        srcset = f' srcset="{asset(small)} 800w, {asset(src)} 1600w" sizes="{sizes}"'
        src_attr = asset(small) if lazy else asset(src)
    else:
        src_attr = asset(src)
    return (f'<img{" class=" + chr(34) + cls + chr(34) if cls else ""} src="{src_attr}"{srcset}'
            f' alt="{esc(alt)}"{" loading=" + chr(34) + "lazy" + chr(34) if lazy else ""}{extra}>')


# ---------- Minimal Markdown -------------------------------------------
def inline(s):
    s = esc(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"<em>\1</em>", s)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)",
               lambda m: f'<a href="{esc(link(html.unescape(m.group(2))))}">{m.group(1)}</a>', s)
    return s


def md(text):
    """Headings (##, ###), paragraphs, bullet and numbered lists, bold, italic, links, images."""
    out, para, items, kind = [], [], [], None

    def flush():
        nonlocal para, items, kind
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
            para = []
        if items:
            out.append(f"<{kind}>" + "".join(f"<li>{inline(i)}</li>" for i in items) + f"</{kind}>")
            items, kind = [], None

    for raw in (text or "").replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        img = re.match(r"^!\[([^\]]*)\]\(([^)\s]+)\)$", line)
        if not line:
            flush()
        elif img:
            flush()
            out.append(img_tag(img.group(2), img.group(1), "post-img", "(max-width: 760px) 100vw, 720px"))
        elif re.match(r"^#{2,4}\s", line):
            flush()
            lvl = min(len(line) - len(line.lstrip("#")), 4)
            out.append(f"<h{lvl}>{inline(line[lvl:].strip())}</h{lvl}>")
        elif re.match(r"^[-*]\s+", line):
            if para or kind == "ol":
                flush()
            kind = "ul"
            items.append(re.sub(r"^[-*]\s+", "", line))
        elif re.match(r"^\d+[.)]\s+", line):
            if para or kind == "ul":
                flush()
            kind = "ol"
            items.append(re.sub(r"^\d+[.)]\s+", "", line))
        else:
            if items:
                flush()
            para.append(line)
    flush()
    return "\n".join(out)


def paras(text):
    return "".join(f"<p>{inline(p.strip())}</p>" for p in (text or "").split("\n\n") if p.strip())


def fmt_date(d):
    try:
        x = dt.date.fromisoformat(str(d)[:10])
        return f"{x.day} {x.strftime('%B %Y')}"
    except ValueError:
        return str(d)


# ---------- Layout -------------------------------------------------------
NAV = [("About", "/about/"), ("Services", "/services/"), ("Projects", "/projects/"),
       ("Team", "/team/"), ("News", "/news/"), ("Contact", "/contact/")]


def tel(n):
    return "tel:" + re.sub(r"[^\d+]", "", n or "")


def org_jsonld():
    data = {
        "@context": "https://schema.org",
        "@type": "ProfessionalService",
        "name": SET["site_name"],
        "alternateName": SET["brand_name"],
        "description": SET["description"],
        "url": SITE_URL,
        "logo": absolute("/assets/img/apple-touch-icon.png"),
        "image": absolute(SET.get("social_image")),
        "telephone": SET["phone"],
        "email": SET["email"],
        "address": {"@type": "PostalAddress", "streetAddress": SET["street_address"],
                    "addressLocality": SET["city"], "addressRegion": SET["region"], "addressCountry": "PG"},
        "areaServed": "Papua New Guinea",
        "knowsAbout": [s["title"] for s in SERVICES],
        "sameAs": [u for u in (SET.get("facebook"), SET.get("linkedin")) if u],
    }
    return json.dumps(data, indent=2, ensure_ascii=False).replace("</", "<\\/")


def head(title, description, path, image=None, noindex=False, og_type="website"):
    full_title = f"{title} | {SET['site_name']}" if title else f"{SET['site_name']} | {SET['brand_name']}"
    canonical = SITE_URL + path
    a = SET.get("analytics", {})
    robots = "noindex, nofollow" if (ARGS.staging or noindex) else "index, follow"
    ga = a.get("ga4_measurement_id", "").strip()
    gsc = a.get("search_console_verification", "").strip()
    ga_tag = (f'\n  <script async src="https://www.googletagmanager.com/gtag/js?id={esc(ga)}"></script>'
              f"\n  <script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}"
              f"gtag('js',new Date());gtag('config','{esc(ga)}');</script>") if ga and not ARGS.staging else ""
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(full_title)}</title>
  <meta name="description" content="{esc(description)}">
  <link rel="canonical" href="{esc(canonical)}">
  <link rel="alternate" type="application/rss+xml" title="{esc(SET['brand_name'])} news" href="{esc(SITE_URL)}/news/feed.xml">
  <meta name="robots" content="{robots}">
  <meta name="theme-color" content="#014C73">{chr(10) + '  <meta name="google-site-verification" content="' + esc(gsc) + '">' if gsc else ''}
  <meta property="og:type" content="{og_type}">
  <meta property="og:site_name" content="{esc(SET['site_name'])}">
  <meta property="og:title" content="{esc(title or SET['site_name'])}">
  <meta property="og:description" content="{esc(description)}">
  <meta property="og:url" content="{esc(canonical)}">
  <meta property="og:image" content="{esc(absolute(image or SET.get('social_image')))}">
  <meta property="og:locale" content="en_PG">
  <meta name="twitter:card" content="summary_large_image">
  <link rel="icon" href="{asset('/favicon.svg')}" type="image/svg+xml">
  <link rel="icon" href="{asset('/assets/img/favicon.png')}" type="image/png" sizes="64x64">
  <link rel="apple-touch-icon" href="{asset('/assets/img/apple-touch-icon.png')}">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Montserrat:wght@600;700;800&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="{asset('/assets/css/site.css')}">
  <script type="application/ld+json">{org_jsonld()}</script>{ga_tag}
</head>"""


def brand(light=False):
    mark = "/assets/img/mark-light.svg" if light else "/assets/img/mark.svg"
    return (f'<a class="brand{" brand-light" if light else ""}" href="{link("/")}" aria-label="{esc(SET["site_name"])} home">'
            f'<img class="brand-mark" src="{asset(mark)}" alt="" width="62" height="30">'
            f'<span class="brand-text"><strong>{esc(SET["brand_name"])}</strong><span>{esc(SET["slogan"])}</span></span></a>')


def header(active):
    items = "".join(
        f'<li><a href="{link(u)}"{" aria-current=" + chr(34) + "page" + chr(34) if active == u else ""}>{t}</a></li>'
        for t, u in NAV)
    bar = ""  # no banner: the demo looks exactly like the live site (it is still hidden from Google)
    return f"""<a class="skip" href="#main">Skip to content</a>
  {bar}
  <header class="site-header">
  <div class="wrap header-inner">
    {brand()}
    <button class="nav-toggle" aria-expanded="false" aria-controls="site-nav"><span class="nav-toggle-bar"></span><span class="sr">Menu</span></button>
    <nav id="site-nav" class="site-nav" aria-label="Main">
      <ul>{items}</ul>
      <a class="btn btn-accent nav-cta" href="{link('/contact/')}">Enquiries</a>
    </nav>
  </div>
</header>"""


def footer():
    company = "".join(f'<li><a href="{link(u)}">{t}</a></li>' for t, u in
                      [("About", "/about/"), ("Our team", "/team/"), ("Projects", "/projects/"), ("News", "/news/")]
                      + ([("Careers", "/careers/")] if CAREERS else []))
    if SET.get("company_profile"):
        company += f'<li><a href="{asset(SET["company_profile"])}" download>Company profile (PDF)</a></li>'
    services = "".join(f'<li><a href="{link("/services/#" + s["slug"])}">{esc(s["title"])}</a></li>' for s in SERVICES)
    social = " · ".join(f'<a href="{esc(u)}" rel="noopener">{n}</a>' for n, u in
                        [("Facebook", SET.get("facebook")), ("LinkedIn", SET.get("linkedin"))] if u)
    offices = ", ".join(b["name"] for b in SET["branches"])
    offices = re.sub(r", ([^,]+)$", r" and \1", offices)
    return f"""<footer class="site-footer">
  <div class="wrap footer-grid">
    <div class="footer-about">
      {brand(light=True)}
      <p>{esc(SET['footer_blurb'])}</p>
    </div>
    <div><h2 class="footer-h">Company</h2><ul>{company}</ul></div>
    <div><h2 class="footer-h">Services</h2><ul>{services}</ul></div>
    <div>
      <h2 class="footer-h">Head office</h2>
      <address>{esc(SET['street_address'])}<br>{esc(SET['city'])}<br>{esc(SET['postal_address'])}</address>
      <p><a href="{tel(SET['phone'])}">{esc(SET['phone'])}</a><br><a href="mailto:{esc(SET['email'])}">{esc(SET['email'])}</a></p>
      {f'<p class="footer-social">{social}</p>' if social else ''}
    </div>
  </div>
  <div class="wrap footer-base"><span>© {dt.date.today().year} {esc(SET['site_name'])}. All rights reserved.</span><span>Offices in {esc(offices)}</span></div>
</footer>
  <script src="{asset('/assets/js/site.js')}" defer></script>"""


def cta():
    return f"""<section class="cta"><div class="wrap cta-inner">
  <div><h2>{esc(SET['cta_title'])}</h2><p>{esc(SET['cta_text'])}</p></div>
  <div class="cta-actions"><a class="btn btn-accent" href="{link('/contact/')}">Send an enquiry</a><a class="btn btn-ghost" href="{tel(SET['phone'])}">Call {esc(SET['phone'])}</a></div>
</div></section>"""


def page_head(eyebrow, title, lead="", narrow=False):
    return (f'<section class="page-head"><div class="wrap{" narrow" if narrow else ""}">'
            f'{f"<p class=" + chr(34) + "eyebrow eyebrow-light" + chr(34) + ">" + eyebrow + "</p>" if eyebrow else ""}'
            f"<h1>{esc(title)}</h1>{f'<p class=' + chr(34) + 'lead' + chr(34) + '>' + esc(lead) + '</p>' if lead else ''}</div></section>")


PAGES = []  # (path, lastmod) for the sitemap


def write(path, title, description, body, active=None, image=None, noindex=False, og_type="website", lastmod=None):
    Page.path = path
    doc = (head(title, description, path, image, noindex, og_type) + "\n<body>\n  " + header(active)
           + '\n  <main id="main">\n' + body() + "\n  </main>\n  " + footer() + "\n</body>\n</html>\n")
    target = OUT / (path.strip("/") + "/index.html" if path.strip("/") else "index.html")
    if path.endswith(".html"):
        target = OUT / path.strip("/")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(doc, encoding="utf-8")
    if not noindex:
        PAGES.append((path, lastmod))


# ---------- Components ---------------------------------------------------
def project_card(p):
    sector_slug = slugify(p.get("sector"))
    top = (img_tag(p["cover_image"], p.get("cover_alt", ""), "card-img", "(max-width: 760px) 100vw, 33vw")
           if p.get("cover_image") else
           f'<div class="card-band" aria-hidden="true"><span>{esc(p.get("sector"))}</span></div>')
    eyebrow = f'<p class="eyebrow">{esc(p.get("sector"))}</p>' if p.get("cover_image") else ""
    return f"""<article class="card project-card" data-sector="{sector_slug}">
  <a class="card-link" href="{link('/projects/' + p['slug'] + '/')}">
    {top}
    <div class="card-body">
      {eyebrow}
      <h3>{esc(p['title'])}</h3>
      <p>{esc(p['summary'])}</p>
      <p class="card-meta">{esc(p.get('client'))}</p>
    </div>
  </a>
</article>"""


def gallery(items, title=None, eyebrow=None):
    if not items:
        return ""
    figs = "".join(
        f'<figure class="gallery-item">{img_tag(g["image"], g.get("caption", ""), "", "(max-width: 760px) 100vw, 33vw")}'
        f'{f"<figcaption>" + esc(g.get("caption")) + "</figcaption>" if g.get("caption") else ""}</figure>'
        for g in items if g.get("image"))
    heading = (f'<p class="eyebrow">{esc(eyebrow)}</p>' if eyebrow else "") + (
        f'<h2 class="section-title">{esc(title)}</h2>' if title else "")
    return f'{heading}<div class="gallery">{figs}</div>'


# ---------- Pages --------------------------------------------------------
def build_home():
    h = HOME
    stats = "".join(f'<div class="stat"><span class="stat-value">{esc(s["value"])}</span><span class="stat-label">{esc(s["label"])}</span></div>' for s in h["stats"])
    services = "".join(f'<a class="service" href="{link("/services/#" + s["slug"])}"><span class="service-num">{i:02d}</span><h3>{esc(s["title"])}</h3><p>{esc(s["summary"])}</p></a>' for i, s in enumerate(SERVICES, 1))
    featured = [p for p in PROJECTS if p.get("featured")][:3] or PROJECTS[:3]
    why = "".join(f'<div><h3>{esc(w["title"])}</h3><p>{esc(w["text"])}</p></div>' for w in h["why"])
    clients = "".join(f"<li>{esc(c)}</li>" for c in h["clients"])
    Page.path = "/"
    slides = [x for x in (h.get("hero_slides") or []) if x.get("image")] or [{"image": h["hero_image"], "alt": h.get("hero_image_alt")}]
    g = h.get("greeting") or {}
    g_src = (g.get("image") or "").strip()
    g_ok = bool(g.get("show")) and g_src and (re.match(r"^https?:", g_src) or (ROOT / "static" / g_src.lstrip("/")).is_file())
    if g.get("show") and g_src and not g_ok:
        print(f"  note: seasonal greeting is on but {g_src} is missing, so it is left off")
    g_alt = esc(g.get("alt") or "Season's greetings from " + SET["brand_name"])
    greeting = popup = ""
    in_hero = g_ok and g.get("in_hero", True)
    if g_ok and not in_hero:
        greeting = f'<section class="season-banner" aria-label="Season\'s greeting"><img src="{asset(g_src)}" alt="{g_alt}" loading="eager"></section>'
    if g_ok:
        if g.get("popup", False):
            popup = (f'<div class="season-overlay" id="seasonOverlay" role="dialog" aria-modal="true" aria-label="Season\'s greeting" data-key="rnlGreeting:{esc(g_src)}">'
                     f'<div class="season-modal"><button class="season-close" type="button" id="seasonClose" aria-label="Close greeting">&times;</button>'
                     f'<img src="{asset(g_src)}" alt="{g_alt}"></div></div>')

    greet_slide = (f'<img class="hero-img hero-slide hero-greeting is-active" src="{asset(g_src)}" alt="{g_alt}" data-greeting fetchpriority="high">'
                   if in_hero else "")
    greet_bg = f'<div class="hero-greeting-bg" style="background-image:url({asset(g_src)})" aria-hidden="true"></div>' if in_hero else ""
    hero = '<div class="hero-slides" data-interval="6000">' + greet_bg + greet_slide + "".join(
        img_tag(x["image"], x.get("alt"), "hero-img hero-slide" + (" is-active" if i == 0 and not in_hero else ""), "100vw",
                lazy=i > 0, extra=' fetchpriority="high"' if i == 0 and not in_hero else ' aria-hidden="true"')
        for i, x in enumerate(slides)) + "</div>"

    def body():
        return f"""<section class="hero{' has-greeting is-greeting' if in_hero else ''}">
  {hero}{'<noscript><style>.hero.is-greeting .hero-inner,.hero.is-greeting .hero-shade{opacity:1}.hero-greeting{display:none}</style></noscript>' if in_hero else ''}
  <div class="hero-shade"></div>
  <div class="wrap hero-inner">
    <div class="lockup">
      <img class="lockup-mark" src="{asset('/assets/img/mark-light.svg')}" alt="{esc(SET['brand_name'])} logo" width="150" height="73">
      <div class="lockup-text"><span class="lockup-name">{esc(SET['brand_name'])}</span><span class="lockup-slogan">{esc(SET['slogan'])}</span></div>
    </div>
    <h1>{esc(h['hero_title'])}</h1>
    <p class="hero-text">{esc(h['hero_text'])}</p>
    <div class="hero-actions"><a class="btn btn-accent" href="{link('/projects/')}">See our projects</a><a class="btn btn-ghost" href="{link('/contact/')}">Enquiries</a></div>
  </div>
</section>
{greeting}
<section class="stats" aria-label="RNL at a glance"><div class="wrap stats-grid">{stats}</div></section>
<section class="section"><div class="wrap split">
  <div>
    <p class="eyebrow">{esc(h['intro_eyebrow'])}</p>
    <h2 class="section-title">{esc(h['intro_title'])}</h2>
    <p>{esc(h['intro_text'])}</p>
    <a class="text-link" href="{link('/about/')}">More about RNL →</a>
  </div>
  {img_tag(h['intro_image'], h.get('intro_image_alt'), 'split-img', '(max-width: 760px) 100vw, 50vw')}
</div></section>
<section class="section section-alt"><div class="wrap">
  <div class="section-head"><div><p class="eyebrow">What we do</p><h2 class="section-title">Engineering services</h2></div><a class="text-link" href="{link('/services/')}">All services →</a></div>
  <div class="grid grid-3">{services}</div>
</div></section>
<section class="section"><div class="wrap">
  <div class="section-head"><div><p class="eyebrow">Selected work</p><h2 class="section-title">Featured projects</h2></div><a class="text-link" href="{link('/projects/')}">All projects →</a></div>
  <div class="grid grid-3">{''.join(project_card(p) for p in featured)}</div>
</div></section>
<section class="section section-dark"><div class="wrap">
  <p class="eyebrow eyebrow-accent">Why RNL</p>
  <h2 class="section-title">Engineering with local knowledge</h2>
  <div class="grid grid-3 why">{why}</div>
</div></section>
<section class="section section-alt"><div class="wrap">{gallery(h.get('gallery'), h.get('gallery_title'), 'On site')}</div></section>
<section class="section"><div class="wrap">
  <p class="eyebrow">Clients</p>
  <h2 class="section-title">Trusted by clients across PNG</h2>
  <ul class="clients">{clients}</ul>
</div></section>
{cta()}
{popup}"""
    write("/", "", SET["description"], body, active="/", image=h["hero_image"])


def branch_cards():
    out = []
    for b in SET["branches"]:
        lines = []
        if b.get("address"):
            lines.append(f"<p>{esc(b['address'])}</p>")
        if b.get("phone"):
            lines.append(f'<p><a href="{tel(b["phone"])}">{esc(b["phone"])}</a></p>')
        if b.get("email"):
            lines.append(f'<p><a href="mailto:{esc(b["email"])}">{esc(b["email"])}</a></p>')
        if not lines:
            lines.append('<p class="muted">Contact via head office</p>')
        out.append(f'<div class="branch"><h3>{esc(b["name"])}</h3><p class="branch-label">{esc(b.get("label"))}</p>{"".join(lines)}</div>')
    return "".join(out)


def build_about():
    a = ABOUT
    Page.path = "/about/"
    scope = "".join(f"<li>{esc(s)}</li>" for s in a.get("scope", []))
    team_photo = (f'<section class="section section-alt"><div class="wrap"><figure class="wide-figure">'
                  f'{img_tag(a["team_photo"], a.get("team_photo_caption"), "", "(max-width: 760px) 100vw, 1100px")}'
                  f'<figcaption>{esc(a.get("team_photo_caption"))}</figcaption></figure></div></section>') if a.get("team_photo") else ""

    def body():
        return f"""{page_head('About RNL', a['title'], a['lead'])}
<section class="section"><div class="wrap split">
  <div class="prose">{md(a['body'])}{f'<p><a class="btn btn-primary" href="{asset(SET["company_profile"])}" download>Download our company profile (PDF)</a></p>' if SET.get("company_profile") else ""}</div>
  {img_tag(a['image'], a.get('image_alt'), 'split-img', '(max-width: 760px) 100vw, 50vw')}
</div></section>
<section class="section section-alt"><div class="wrap">
  <h2 class="section-title">Our scope of work</h2>
  <ul class="scope">{scope}</ul>
</div></section>
{team_photo}
<section class="section"><div class="wrap">
  <h2 class="section-title">Our offices</h2>
  <div class="grid grid-4">{branch_cards()}</div>
</div></section>
{cta()}"""
    write("/about/", "About", a["lead"], body, active="/about/", image=a.get("image"))


def build_services():
    Page.path = "/services/"
    rows = []
    for i, s in enumerate(SERVICES, 1):
        pts = "".join(f"<li>{esc(p)}</li>" for p in s.get("points", []))
        pic = img_tag(s["image"], s.get("image_alt"), "service-img", "(max-width: 760px) 100vw, 40vw") if s.get("image") else ""
        rows.append(f"""<article class="service-row" id="{esc(s['slug'])}">
    <div class="service-row-head"><span class="service-num">{i:02d}</span><h2>{esc(s['title'])}</h2>{pic}</div>
    <div><p>{esc(s['summary'])}</p><ul class="ticks">{pts}</ul></div>
  </article>""")

    def body():
        return f"""{page_head('What we do', 'Engineering services')}
<section class="section"><div class="wrap">
  <p class="lead-dark">From first site visit to final certificate, we provide the engineering a project needs, designed for Papua New Guinea's climate, terrain and communities.</p>
  <div class="service-list">{''.join(rows)}</div>
</div></section>
{cta()}"""
    write("/services/", "Services", "Civil, structural, drafting, investigation, construction supervision and project management services from R. Napitalai Limited.", body, active="/services/")


def build_projects():
    sectors = []
    for p in PROJECTS:
        if p.get("sector") and p["sector"] not in sectors:
            sectors.append(p["sector"])
    chips = "".join(f'<button class="chip" data-filter="{slugify(s)}" aria-pressed="false">{esc(s)}</button>' for s in sectors)
    site_photos = [g for g in HOME.get("gallery", [])]

    def body():
        return f"""{page_head('Selected work', 'Projects across Papua New Guinea', 'Wharves, telecommunications, undersea cable landings, remedial works and national education infrastructure.')}
<section class="section"><div class="wrap">
  <div class="filters" role="group" aria-label="Filter projects by sector">
    <button class="chip is-active" data-filter="all" aria-pressed="true">All</button>{chips}
  </div>
  <div class="grid grid-3" id="project-grid">{''.join(project_card(p) for p in PROJECTS)}</div>
</div></section>
<section class="section section-alt"><div class="wrap">{gallery(site_photos, 'From our sites', 'Photos')}</div></section>
{cta()}"""
    write("/projects/", "Projects", "Selected engineering projects by R. Napitalai Limited across Papua New Guinea.", body, active="/projects/")

    for p in PROJECTS:
        facts = [("Client", p.get("client")), ("Location", p.get("location")), ("RNL's role", p.get("role")),
                 ("Project value", p.get("value")), ("Sector", p.get("sector"))]
        dl = "".join(f"<dt>{k}</dt><dd>{esc(v)}</dd>" for k, v in facts if v)
        Page.path = f"/projects/{p['slug']}/"
        others = [o for o in PROJECTS if o["slug"] != p["slug"]][:3]
        hero = img_tag(p["cover_image"], p.get("cover_alt"), "project-hero", "(max-width: 760px) 100vw, 760px", lazy=False) if p.get("cover_image") else ""
        pics = gallery(p.get("gallery"), "Photos")

        def body(p=p, dl=dl, others=others, hero=hero, pics=pics):
            return f"""{page_head('<a href="' + link('/projects/') + '">Projects</a> · ' + esc(p.get('sector')), p['title'], p['summary'])}
<section class="section"><div class="wrap project-layout">
  <div class="prose">{hero}{md(p.get('body'))}</div>
  <aside class="facts"><dl>{dl}</dl><a class="btn btn-primary" href="{link('/contact/')}">Discuss a similar project</a>{share_block(p['title'], '/projects/' + p['slug'] + '/')}</aside>
</div></section>
{f'<section class="section"><div class="wrap">{pics}</div></section>' if pics else ''}
<section class="section section-alt"><div class="wrap">
  <h2 class="section-title">More projects</h2>
  <div class="grid grid-3">{''.join(project_card(o) for o in others)}</div>
</div></section>"""
        write(f"/projects/{p['slug']}/", p["title"], p["summary"], body, active="/projects/", image=p.get("cover_image"))


GROUP_ORDER = ["Project management", "Operations", "Engineering", "Drafting", "Office"]


def build_team():
    Page.path = "/team/"

    def initials(name):
        w = re.sub(r"^(Mr|Mrs|Ms|Dr)\s+", "", name).split()
        return (w[0][0] + (w[-1][0] if len(w) > 1 else "")).upper()

    def card(t):
        photo = (img_tag(t["photo"], t["name"], "staff-photo") if t.get("photo")
                 else f'<div class="staff-photo staff-initials" aria-hidden="true">{esc(initials(t["name"]))}</div>')
        cred = f'<p class="person-cred">{esc(t["credentials"])}</p>' if t.get("credentials") else ""
        return f'<li class="staff-card">{photo}<div><h3>{esc(t["name"])}</h3><p class="person-role">{esc(t.get("role"))}</p>{cred}</div></li>'

    leads = [t for t in TEAM if t.get("lead")]
    groups = {}
    for t in TEAM:
        if not t.get("lead"):
            groups.setdefault(t.get("group") or "Office", []).append(t)
    order = GROUP_ORDER + [g for g in groups if g not in GROUP_ORDER]
    lead_html = "".join(f"""<article class="person person-lead">
    {img_tag(t["photo"], t["name"], "person-photo") if t.get("photo") else f'<div class="person-photo person-initials" aria-hidden="true">{esc(initials(t["name"]))}</div>'}
    <div class="person-body"><h2>{esc(t['name'])}</h2><p class="person-role">{esc(t.get('role'))}</p>
      {f'<p class="person-cred">{esc(t["credentials"])}</p>' if t.get('credentials') else ''}
      {f'<div class="prose">{md(t["bio"])}</div>' if t.get('bio') else ''}</div>
  </article>""" for t in leads)
    group_html = "".join(
        f'<section class="staff-group"><h2 class="staff-group-title">{esc(g)}</h2><ul class="staff-grid">{"".join(card(t) for t in groups[g])}</ul></section>'
        for g in order if groups.get(g))

    def body():
        return f"""{page_head('Our team', 'The people behind our projects', 'Engineers, draftspeople and operations staff delivering RNL projects across Papua New Guinea.')}
<section class="section"><div class="wrap">{f'<div class="team">{lead_html}</div>' if lead_html else ''}{group_html}</div></section>
{cta()}"""
    write("/team/", "Our team", "Meet the engineers, draftspeople and operations staff of R. Napitalai Limited.", body, active="/team/")


def share_block(title, path):
    """Share buttons. site.js swaps in the page's own address, so they also work on the demo."""
    url = SITE_URL + path
    from urllib.parse import quote
    u, t = quote(url, safe=""), quote(title, safe="")
    return (f'<div class="share" data-share-title="{esc(title)}"><p class="share-label">Share this</p>'
            f'<a class="share-btn" data-share="facebook" href="https://www.facebook.com/sharer/sharer.php?u={u}" rel="noopener" target="_blank">Facebook</a>'
            f'<a class="share-btn" data-share="linkedin" href="https://www.linkedin.com/sharing/share-offsite/?url={u}" rel="noopener" target="_blank">LinkedIn</a>'
            f'<button class="share-btn" type="button" data-share="copy" data-url="{esc(url)}">Copy link</button></div>')


def facebook_feed():
    fb = SET.get("facebook")
    if not fb:
        return ""
    from urllib.parse import quote
    src = ("https://www.facebook.com/plugins/page.php?href=" + quote(fb, safe="")
           + "&tabs=timeline&width=500&height=640&small_header=true&adapt_container_width=true&hide_cover=false&show_facepile=false")
    return (f'<aside class="fb-feed"><h2 class="fb-title">Latest from our Facebook page</h2>'
            f'<iframe title="R. Napitalai Limited on Facebook" src="{esc(src)}" width="500" height="640" loading="lazy" '
            f'style="border:none;overflow:hidden" scrolling="no" allowfullscreen="true" '
            f'allow="clipboard-write; encrypted-media; picture-in-picture; web-share"></iframe>'
            f'<p><a class="text-link" href="{esc(fb)}" rel="noopener">Follow us on Facebook →</a></p></aside>')


def build_news():
    items = "".join(
        f'<article class="news-item"><time datetime="{esc(n["date"])}">{fmt_date(n["date"])}</time>'
        f'<h2><a href="{link("/news/" + n["slug"] + "/")}">{esc(n["title"])}</a></h2><p>{esc(n.get("summary"))}</p></article>'
        for n in NEWS) or '<p class="muted">News will appear here soon.</p>'

    def body():
        return f"""{page_head('News', 'News and project updates', 'Milestones, company news and updates from our projects.')}
<section class="section"><div class="wrap news-layout"><div>{items}</div>{facebook_feed()}</div></section>"""
    write("/news/", "News", "News and project updates from R. Napitalai Limited.", body, active="/news/")

    for n in NEWS:
        def body(n=n):
            pic = img_tag(n["image"], n.get("image_alt", ""), "post-img", "(max-width: 760px) 100vw, 720px", lazy=False) if n.get("image") else ""
            return (f'<section class="page-head"><div class="wrap narrow"><p class="eyebrow eyebrow-light"><a href="{link("/news/")}">News</a> · '
                    f'<time datetime="{esc(n["date"])}">{fmt_date(n["date"])}</time></p><h1>{esc(n["title"])}</h1>'
                    f'<p class="lead">{esc(n.get("summary"))}</p></div></section>'
                    f'<section class="section"><div class="wrap narrow prose">{pic}{md(n.get("body"))}{share_block(n["title"], "/news/" + n["slug"] + "/")}</div></section>{cta()}')
        write(f"/news/{n['slug']}/", n["title"], n.get("summary", ""), body, active="/news/", image=n.get("image"),
              og_type="article", lastmod=str(n.get("date"))[:10])


def build_contact():
    f = SET["form"]
    provider = (f.get("provider") or "").lower()
    endpoint, hidden, attrs = "", "", ""
    if provider == "web3forms" and f.get("web3forms_access_key"):
        endpoint = "https://api.web3forms.com/submit"
        hidden = (f'<input type="hidden" name="access_key" value="{esc(f["web3forms_access_key"])}">'
                  f'<input type="hidden" name="from_name" value="{esc(SET["brand_name"])} website">')
    elif provider == "netlify":
        endpoint = "netlify"
        attrs = ' name="enquiry" data-netlify="true" netlify-honeypot="botcheck"'
        hidden = '<input type="hidden" name="form-name" value="enquiry">'
    elif provider == "endpoint" and f.get("endpoint"):
        endpoint = f["endpoint"]
    options = "".join(f"<option>{esc(o)}</option>" for o in f.get("enquiry_types", []))
    others = "".join(f'<li><strong>{esc(b["name"])}</strong> — {esc(b.get("label"))}</li>' for b in SET["branches"][1:])

    def body():
        return f"""{page_head('Get in touch', "Let's talk about your project", 'Whether you are planning a new facility, need structural certification or want to discuss a project, we will reply within two working days.')}
<section class="section"><div class="wrap contact-grid">
  <form class="form" id="enquiry-form" method="post"{attrs} data-endpoint="{esc(endpoint)}" data-mailto="{esc(f.get('notify_email') or SET['email'])}" novalidate>
    {hidden}
    <input type="hidden" name="subject" value="New website enquiry — {esc(SET['brand_name'])}">
    <div class="hp" aria-hidden="true"><label>Leave this empty <input type="text" name="botcheck" tabindex="-1" autocomplete="off"></label></div>
    <div class="field-row">
      <div class="field"><label for="f-name">Name</label><input id="f-name" name="name" autocomplete="name" required></div>
      <div class="field"><label for="f-org">Organisation <span class="opt">(optional)</span></label><input id="f-org" name="organisation" autocomplete="organization"></div>
    </div>
    <div class="field-row">
      <div class="field"><label for="f-email">Email</label><input id="f-email" name="email" type="email" autocomplete="email" required></div>
      <div class="field"><label for="f-phone">Phone <span class="opt">(optional)</span></label><input id="f-phone" name="phone" type="tel" autocomplete="tel"></div>
    </div>
    <div class="field"><label for="f-type">Type of enquiry</label><select id="f-type" name="enquiry_type">{options}</select></div>
    <div class="field"><label for="f-msg">Tell us about your project</label><textarea id="f-msg" name="message" rows="6" required></textarea></div>
    <button class="btn btn-primary" type="submit">Send enquiry</button>
    <p class="form-status" role="status" aria-live="polite"></p>
  </form>
  <aside class="contact-side">
    <div class="contact-block"><h2>Head office</h2><p>{esc(SET['street_address'])}<br>{esc(SET['city'])}<br>{esc(SET['postal_address'])}</p><p><a class="text-link" href="{esc(SET['map_link'])}" rel="noopener">Open in Google Maps →</a></p></div>
    <div class="contact-block"><h2>Phone and email</h2><p><a href="{tel(SET['phone'])}">{esc(SET['phone'])}</a><br><a href="mailto:{esc(SET['email'])}">{esc(SET['email'])}</a></p></div>
    <div class="contact-block"><h2>Other offices</h2><ul class="plain">{others}</ul></div>
    <div class="contact-block"><h2>Careers</h2><p>We hire graduate civil and structural engineers. <a class="text-link" href="{link('/careers/')}">See careers at RNL →</a></p></div>
  </aside>
</div></section>
{map_block()}"""
    write("/contact/", "Contact", "Contact R. Napitalai Limited in Port Moresby, Lae, Kokopo or Goroka.", body, active="/contact/")


def map_block():
    q = SET.get("map_embed_query") or f"{SET['street_address']}, {SET['city']}"
    from urllib.parse import quote
    src = f"https://maps.google.com/maps?q={quote(q)}&z=15&output=embed"
    return (f'<section class="section section-alt"><div class="wrap"><h2 class="section-title">Find our head office</h2>'
            f'<div class="map-frame"><iframe title="Map showing RNL head office at Gabutu Hill, Port Moresby" src="{esc(src)}" loading="lazy" '
            f'referrerpolicy="no-referrer-when-downgrade" allowfullscreen></iframe></div>'
            f'<p class="map-note">{esc(SET["street_address"])}, {esc(SET["city"])} · <a class="text-link" href="{esc(SET["map_link"])}" rel="noopener">Get directions →</a></p></div></section>')


def build_careers():
    if not CAREERS:
        return
    c = CAREERS
    jobs = [v for v in c.get("vacancies", []) if v.get("title")]
    if jobs:
        cards = []
        for v in jobs:
            meta = [v.get("location"), v.get("type")]
            if v.get("closing_date"):
                meta.append("Closes " + fmt_date(v["closing_date"]))
            meta_html = " · ".join(esc(x) for x in meta if x)
            summary = f"<p>{esc(v['summary'])}</p>" if v.get("summary") else ""
            details = f'<div class="prose">{md(v["details"])}</div>' if v.get("details") else ""
            cards.append(f'<article class="job"><h3>{esc(v["title"])}</h3><p class="job-meta">{meta_html}</p>{summary}{details}</article>')
        cards = "".join(cards)
        openings = f'<h2 class="section-title">Current vacancies</h2><div class="jobs">{cards}</div>'
    else:
        fb = SET.get("facebook")
        openings = ('<h2 class="section-title">Current vacancies</h2><div class="job job-empty"><p>There are no open vacancies listed right now.'
                    + (f' New roles are also announced on our <a href="{esc(fb)}" rel="noopener">Facebook page</a>.' if fb else "") + '</p></div>')
    apply_text = inline(c.get("how_to_apply", ""))
    apply_text = re.sub(r"([\w.+-]+@[\w-]+\.[\w.]+)", r'<a href="mailto:\1">\1</a>', apply_text)

    def body():
        return f"""{page_head('Careers', c['title'], c.get('lead', ''))}
<section class="section"><div class="wrap careers-layout">
  <div class="prose">{md(c.get('body'))}</div>
  <aside class="apply-box"><h2>How to apply</h2><p>{apply_text}</p><p><a href="mailto:{esc(SET['email'])}">{esc(SET['email'])}</a></p>
    <a class="btn btn-primary" href="mailto:{esc(SET['email'])}?subject={esc('Job application')}">Email your application</a></aside>
</div></section>
<section class="section section-alt"><div class="wrap">{openings}</div></section>"""
    write("/careers/", "Careers", c.get("lead", "Careers at R. Napitalai Limited."), body, active="/careers/")


def build_verify():
    """Employment verification pages for the personal QR code on RNL ID cards.

    One record per card in content/verify/*.json (token, code, name, position, photo,
    status, issued, expires). The page lives at /verify/<token>/ and shows whether the card
    is current. Set status to anything other than "current" to switch a card off.
    """
    folder = CONTENT / "verify"
    records = [load(p) for p in sorted(folder.glob("*.json"))] if folder.exists() else []

    def index_body():
        return (page_head("Employment verification", "Verify an RNL ID card",
                          "Scan the personal QR code on the front of an R. Napitalai Limited ID card to check that it is current.")
                + f'<section class="section"><div class="wrap narrow"><p>If you cannot scan the code, call RNL on '
                  f'<a href="{tel(SET["phone"])}">{esc(SET["phone"])}</a> with the ID number on the card.</p></div></section>')
    write("/verify/", "Verify an ID card", "Check that an R. Napitalai Limited ID card is current.", index_body, noindex=True)

    for r in records:
        if not re.fullmatch(r"[a-z0-9]{8,32}", str(r.get("token", ""))):
            continue
        Page.path = f"/verify/{r['token']}/"
        ok = str(r.get("status", "")).lower() == "current"
        words = re.sub(r"^(Mr|Mrs|Ms|Dr)\s+", "", r.get("name", "")).split()
        initials = (words[0][0] + (words[-1][0] if len(words) > 1 else "")).upper() if words else "?"
        photo = (img_tag(r["photo"], r.get("name", ""), "verify-photo", lazy=False) if r.get("photo")
                 else f'<div class="verify-photo verify-initials" aria-hidden="true">{esc(initials)}</div>')
        status = ('<p class="verify-status is-ok"><span aria-hidden="true">✓</span> Current employee</p>' if ok else
                  '<p class="verify-status is-bad"><span aria-hidden="true">✕</span> Not valid. This card is no longer in use.</p>')
        rows = "".join(f"<dt>{k}</dt><dd>{esc(v)}</dd>" for k, v in
                       [("ID number", r.get("code")), ("Position", r.get("position")),
                        ("Issued", r.get("issued")), ("Valid to", r.get("expires"))] if v)

        def body(photo=photo, status=status, rows=rows, r=r, ok=ok):
            check = ("Check that the photo and name match the person and the card." if ok else
                     "Do not accept this card. Please call RNL to report it.")
            return f"""<section class="section"><div class="wrap narrow">
  <p class="eyebrow">Employment verification · R. Napitalai Limited</p>
  <div class="verify-card">
    {photo}
    <div class="verify-body">
      {status}
      <h1 class="verify-name">{esc(r.get('name'))}</h1>
      <dl class="verify-facts">{rows}</dl>
    </div>
  </div>
  <p class="verify-note">{check} Questions: call <a href="{tel(SET['phone'])}">{esc(SET['phone'])}</a> or email <a href="mailto:{esc(SET['email'])}">{esc(SET['email'])}</a>.</p>
</div></section>"""
        write(f"/verify/{r['token']}/", "ID card check", "Employment verification for an R. Napitalai Limited ID card.",
              body, noindex=True)


def build_404():
    def body():
        return (page_head("", "Page not found", "The page you were looking for has moved or no longer exists.")
                + f'<section class="section"><div class="wrap"><a class="btn btn-primary" href="{link("/")}">Back to the home page</a></div></section>')
    write("/404.html", "Page not found", SET["description"], body, noindex=True)


def build_seo_files():
    today = dt.date.today().isoformat()
    urls = "".join(f"<url><loc>{esc(SITE_URL + p)}</loc><lastmod>{m or today}</lastmod></url>" for p, m in PAGES)
    (OUT / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n', encoding="utf-8")
    robots = ("User-agent: *\nDisallow: /\n" if ARGS.staging
              else f"User-agent: *\nAllow: /\nDisallow: /admin/\n\nSitemap: {SITE_URL}/sitemap.xml\n")
    (OUT / "robots.txt").write_text(robots, encoding="utf-8")
    build_news_feed()


def build_news_feed():
    """RSS feed of news posts. A free automation (Make.com) watches it and posts each new
    story to RNL's Facebook and LinkedIn pages."""
    from email.utils import format_datetime
    def rfc822(d):
        try:
            day = dt.datetime.strptime(str(d)[:10], "%Y-%m-%d").replace(hour=9, tzinfo=dt.timezone(dt.timedelta(hours=10)))
        except ValueError:
            day = dt.datetime.now(dt.timezone.utc)
        return format_datetime(day)
    items = []
    for n in NEWS[:20]:
        url = f"{SITE_URL}/news/{n['slug']}/"
        img = n.get("image") or ""
        img_url = img if img.startswith("http") else (SITE_URL + img if img else "")
        media = f'<media:content url="{esc(img_url)}" medium="image"/>' if img_url else ""
        items.append(f"<item><title>{esc(n['title'])}</title><link>{esc(url)}</link><guid isPermaLink=\"true\">{esc(url)}</guid>"
                     f"<pubDate>{rfc822(n.get('date'))}</pubDate><description>{esc(n.get('summary'))}</description>{media}</item>")
    feed = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
            f"<title>{esc(SET['brand_name'])} — News</title><link>{esc(SITE_URL)}/news/</link>"
            f"<description>News and project updates from {esc(SET['site_name'])}.</description><language>en</language>"
            f'<atom:link href="{esc(SITE_URL)}/news/feed.xml" rel="self" type="application/rss+xml"/>'
            + "".join(items) + "</channel></rss>\n")
    (OUT / "news").mkdir(parents=True, exist_ok=True)
    (OUT / "news" / "feed.xml").write_text(feed, encoding="utf-8")


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(STATIC, OUT)
    build_home(); build_about(); build_services(); build_projects()
    build_team(); build_news(); build_contact(); build_careers(); build_verify(); build_404(); build_seo_files()
    if ARGS.staging:
        # Board preview of phases 2 and 3 (sample screens): staging builds only, never the live site.
        shutil.copytree(ROOT / "preview", OUT / "preview")
    (OUT / ".nojekyll").write_text("")
    print(f"Built {len(PAGES) + 1} pages into {OUT.relative_to(ROOT)}"
          f"{' (staging)' if ARGS.staging else ''}{' (relative links)' if ARGS.relative else ''}")


if __name__ == "__main__":
    main()
