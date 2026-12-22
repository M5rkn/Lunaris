#!/usr/bin/env python3
"""Собирает отдельные страницы /ru/ /en/ /de/ /uk/ (и /xx/projects/) из src/index.html и src/projects.html
и пишет vercel.i18n.json.

Запуск:  python3 build.py
         Страницы попадают в public/, а правила редиректа вшиваются в vercel.json
         (остальные его настройки, например headers, сохраняются).

Что делает для каждого языка:
  * подставляет перевод из data-lang-* прямо в HTML (поисковики видят готовый текст, без подмены скриптом);
  * ставит <html lang>, title, description, canonical, hreflang и Open Graph;
  * вставляет общие блоки вместо меток <!--@header-->, <!--@featured-->, <!--@cards-->, <!--@contact-->, <!--@footer-->;
  * подставляет число проектов вместо {{count}}.

Добавить проект: запись в src/projects.json + два превью public/img/<id>-1200.webp и <id>-640.webp (16:10).
Счётчики и обе страницы обновятся сами. Тексты шапки, контактов и футера — в src/ui.json.
"""
import html as htmllib
import json
import pathlib
import re
import sys
from datetime import date
from urllib.parse import quote

from bs4 import BeautifulSoup
from bs4.dammit import EntitySubstitution
from bs4.formatter import HTMLFormatter

# экранируем только & < > — кириллица остаётся буквами, а не &Pcy;&rcy;…
FORMATTER = HTMLFormatter(entity_substitution=EntitySubstitution.substitute_xml, void_element_close_prefix=None)

ROOT = pathlib.Path(__file__).parent
SRC = ROOT / "src" / "index.html"
DIST = ROOT / "public"   # Vercel отдаёт папку public/ через CDN (express.static на Vercel не работает)
BASE = "https://lunaris-xi.vercel.app"
LANGS = ["ru", "en", "de", "uk"]
LABEL = {"ru": "RU", "en": "EN", "de": "DE", "uk": "UK"}
OG_LOCALE = {"ru": "ru_RU", "en": "en_US", "de": "de_DE", "uk": "uk_UA"}

PAGES = {
    "home": {
        "src": "src/index.html",
        "path": "/{lang}/",            # адрес страницы
        "dir": "{lang}",               # папка в dist/
        "attr": "data-lang-{lang}",    # откуда брать перевод
        "html": True,                  # перевод вставляется как HTML
        "root": "/",                   # адрес, который сам выбирает язык
        "links": {"projects.html": "/{lang}/projects/"},
    },
    "projects": {
        "src": "src/projects.html",
        "path": "/{lang}/projects/",
        "dir": "{lang}/projects",
        "attr": "data-{lang}",
        "html": False,
        "root": "/projects.html",
        "links": {"index.html": "/{lang}/"},
    },
}

META_PROJECTS = {
    "ru": ("Проекты | Lunaris", "Проекты Lunaris — избранные работы: сайты для ресторана, салона красоты, фитнес-клуба, автодетейлинга и интернет-магазин."),
    "en": ("Projects | Lunaris", "Lunaris projects — selected work: websites for a restaurant, beauty salon, fitness club, auto detailing studio and an online store."),
    "de": ("Projekte | Lunaris", "Lunaris Projekte — ausgewählte Arbeiten: Websites für Restaurant, Schönheitssalon, Fitnessclub, Autoaufbereitung und einen Onlineshop."),
    "uk": ("Проєкти | Lunaris", "Проєкти Lunaris — обрані роботи: сайти для ресторану, салону краси, фітнес-клубу, автодетейлінгу та інтернет-магазин."),
}

META = {
    "ru": ("Lunaris — Веб-разработчик",
           "Lunaris — веб-разработчик. Делаю сайты для бизнеса: от лендингов до веб-приложений. Быстро, адаптивно, с вниманием к деталям."),
    "en": ("Lunaris — Web Developer",
           "Lunaris — web developer. Custom websites for businesses, from landing pages to full web applications. Fast, responsive and built with care."),
    "de": ("Lunaris — Webentwickler",
           "Lunaris — Webentwickler. Individuelle Websites für Unternehmen, von der Landingpage bis zur Webanwendung. Schnell, responsiv und detailverliebt."),
    "uk": ("Lunaris — Веб-розробник",
           "Lunaris — веб-розробник. Створюю сайти для бізнесу: від лендингів до вебзастосунків. Швидко, адаптивно, з увагою до деталей."),
}

PROJECTS = json.loads((ROOT / "src" / "projects.json").read_text(encoding="utf-8"))
UI = json.loads((ROOT / "src" / "ui.json").read_text(encoding="utf-8"))
EMAIL = "fun.lunaris@gmail.com"
TELEGRAM = "https://t.me/Marklill"
GITHUB = "https://github.com/M5rkn"

MOON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20.5 14.6A9 9 0 1 1 11.2 2.9a7.2 7.2 0 0 0 9.3 11.7z"/></svg>'
ARROW = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
         'stroke-linejoin="round" aria-hidden="true"><path d="M7 17 17 7M8 7h9v9"/></svg>')

SHELL_JS = """<script>
        // Шапка: фон при прокрутке, мобильное меню, запоминание языка (адрес страницы /ru/ /en/ /de/ /uk/)
        (function () {
            const header = document.querySelector('.site-header');
            const button = header.querySelector('.menu-btn');
            const setOpen = (open) => {
                header.classList.toggle('is-open', open);
                document.body.style.overflow = open ? 'hidden' : '';
                button.setAttribute('aria-expanded', String(open));
                button.setAttribute('aria-label', open ? button.dataset.close : button.dataset.open);
            };
            button.addEventListener('click', () => setOpen(!header.classList.contains('is-open')));
            header.querySelectorAll('.site-nav a').forEach((a) => a.addEventListener('click', () => setOpen(false)));
            document.addEventListener('keydown', (e) => {
                if (e.key === 'Escape' && header.classList.contains('is-open')) { setOpen(false); button.focus(); }
            });
            window.matchMedia('(min-width: 861px)').addEventListener('change', () => setOpen(false));

            const onScroll = () => header.classList.toggle('is-scrolled', window.scrollY > 12);
            window.addEventListener('scroll', onScroll, { passive: true });
            onScroll();

            try { localStorage.setItem('lang', document.documentElement.lang); } catch (e) {}
            header.querySelectorAll('.lang-btn').forEach((link) => link.addEventListener('click', () => {
                document.cookie = 'lang=' + link.dataset.lang + '; path=/; max-age=31536000; SameSite=Lax';
            }));
        })();
    </script>"""

COPY_JS = """<script>
        // Кнопка «скопировать адрес»
        document.querySelectorAll('.copy-btn').forEach((btn) => {
            const label = btn.textContent;
            btn.addEventListener('click', async () => {
                try {
                    await navigator.clipboard.writeText(btn.dataset.copy);
                    btn.textContent = btn.dataset.done;
                    setTimeout(() => { btn.textContent = label; }, 2000);
                } catch (e) {
                    window.getSelection().selectAllChildren(document.querySelector('.contact-mail'));
                }
            });
        });
    </script>"""


def esc(text: str) -> str:
    return htmllib.escape(text, quote=True)


def header_html(lang: str, page: str) -> str:
    t = UI[lang]
    items = [("work", f"/{lang}/projects/" if page == "projects" else f"/{lang}/#work"),
             ("services", f"/{lang}/#services"), ("about", f"/{lang}/#about"),
             ("contact", "#contact" if page == "projects" else f"/{lang}/#contact")]
    nav = "".join(
        f'<li><a class="nav-link{" active" if page == "projects" and key == "work" else ""}" href="{href}">{esc(t[key])}</a></li>'
        for key, href in items)
    langs = "".join(
        f'<a class="lang-btn{" active" if c == lang else ""}" href="{PAGES[page]["path"].format(lang=c)}" hreflang="{c}" lang="{c}" '
        f'data-lang="{c}"{" aria-current=" + chr(34) + "page" + chr(34) if c == lang else ""}>{LABEL[c]}</a>'
        for c in LANGS)
    return f"""<a class="skip-link" href="#main">{esc(t["skip"])}</a>
    <div class="site-header">
        <div class="header-inner">
            <a class="logo" href="/{lang}/">{MOON}Lunaris</a>
            <nav class="site-nav" id="siteNav" aria-label="{esc(t["menu"])}">
                <ul>{nav}</ul>
                <div class="lang-list" role="group" aria-label="{esc(t["lang"])}">{langs}</div>
            </nav>
            <button type="button" class="menu-btn" aria-expanded="false" aria-controls="siteNav" aria-label="{esc(t["menu"])}" data-open="{esc(t["menu"])}" data-close="{esc(t["close"])}"><span></span><span></span></button>
        </div>
    </div>
    {SHELL_JS}"""


def cards_html(lang: str, projects: list, eager: int = 0, fade: bool = False) -> str:
    t = UI[lang]
    out = []
    for i, pr in enumerate(projects):
        code = (f'<a class="work-link" href="{pr["github"]}" target="_blank" rel="noopener">{esc(t["code"])}</a>'
                if pr.get("github") else "")
        img = f'/img/{pr["id"]}'
        out.append(f"""
            <article class="work-card{" fade-in-section" if fade else ""}">
                <a class="work-shot" href="{pr["url"]}" target="_blank" rel="noopener" tabindex="-1" aria-hidden="true">
                    <img src="{img}-1200.webp" srcset="{img}-640.webp 640w, {img}-1200.webp 1200w" sizes="(max-width: 768px) 92vw, 560px" width="1200" height="750" alt="" {'fetchpriority="high"' if i < eager else 'loading="lazy"'} decoding="async">
                </a>
                <p class="work-type">{esc(pr["type"][lang])}</p>
                <h3>{esc(pr["name"])}</h3>
                <p class="work-text">{esc(pr["text"][lang])}</p>
                <div class="work-foot">
                    <a class="work-link" href="{pr["url"]}" target="_blank" rel="noopener" aria-label="{esc(t["open"])}: {esc(pr["name"])}">{esc(t["open"])}{ARROW}</a>
                    {code}
                    <span class="work-tags">{esc(", ".join(pr["tags"]))}</span>
                </div>
            </article>""")
    return f'<div class="work-grid">{"".join(out)}\n        </div>'


def contact_html(lang: str) -> str:
    t = UI[lang]
    mailto = f"mailto:{EMAIL}?subject={quote(t['subject'])}"
    return f"""<section class="contact" id="contact">
        <div>
            <h2>{esc(t["c_title"])}</h2>
            <p class="contact-text">{esc(t["c_text"])}</p>
        </div>
        <div>
            <a class="contact-mail" href="{mailto}">{EMAIL}</a>
            <button type="button" class="copy-btn" data-copy="{EMAIL}" data-done="{esc(t["c_copied"])}" aria-live="polite">{esc(t["c_copy"])}</button>
            <div class="contact-actions">
                <a class="btn btn-primary" href="{mailto}">{esc(t["c_mail"])}</a>
                <a class="btn btn-secondary" href="{TELEGRAM}" target="_blank" rel="noopener">{esc(t["c_tg"])}</a>
            </div>
        </div>
    </section>
    {COPY_JS}"""


def footer_html(lang: str) -> str:
    t = UI[lang]
    return f"""<footer class="site-footer">
        <div class="footer-inner">
            <p>© {date.today().year} Lunaris. {esc(t["rights"])}</p>
            <a href="/{lang}/projects/">{esc(t["work"])}</a>
            <a href="{TELEGRAM}" target="_blank" rel="noopener">Telegram</a>
            <a href="{GITHUB}" target="_blank" rel="noopener">GitHub</a>
            <a href="mailto:{EMAIL}">Email</a>
        </div>
    </footer>"""


def json_ld(lang: str, page: str) -> str:
    """Данные для поисковиков: кто делает сайты и какие работы есть."""
    if page == "home":
        data = {"@context": "https://schema.org", "@type": "ProfessionalService", "name": "Lunaris",
                "url": f"{BASE}/{lang}/", "description": META[lang][1], "image": f"{BASE}/og-image.jpg",
                "email": EMAIL, "sameAs": [GITHUB, TELEGRAM], "knowsLanguage": LANGS}
    else:
        data = {"@context": "https://schema.org", "@type": "ItemList", "itemListElement": [
            {"@type": "ListItem", "position": i, "item": {"@type": "WebSite", "name": pr["name"], "url": pr["url"],
                                                          "description": pr["text"][lang]}}
            for i, pr in enumerate(PROJECTS, 1)]}
    return ('<script type="application/ld+json">'
            + json.dumps(data, ensure_ascii=False).replace("<", "\\u003c") + "</script>")


def build_page(src_html: str, lang: str, page: str) -> str:
    cfg = PAGES[page]
    # 1) число проектов
    html = src_html.replace("{{count}}", str(len(PROJECTS)))
    # подписи для программ чтения с экрана
    html = (html.replace('aria-label="Наверх"', f'aria-label="{UI[lang]["top"]}"')
                .replace('aria-label="Этапы работы"', f'aria-label="{UI[lang]["steps"]}"')
                .replace('aria-label="Этап ', f'aria-label="{UI[lang]["step"]} '))

    soup = BeautifulSoup(html, "html.parser")
    soup.html["lang"] = lang

    # 2) тексты
    ru_attr = cfg["attr"].format(lang="ru")
    own_attrs = {cfg["attr"].format(lang=code) for code in LANGS}
    for el in soup.find_all(attrs={ru_attr: True}):
        text = el.get(cfg["attr"].format(lang=lang)) or el.get(ru_attr)
        el.clear()
        el.append(BeautifulSoup(text, "html.parser") if cfg["html"] else text)
        for key in own_attrs:
            el.attrs.pop(key, None)

    # 3) ссылки на страницу проектов: из подпапки нужен абсолютный путь
    for old_href, new_href in cfg["links"].items():
        for a_tag in soup.find_all("a", href=old_href):
            a_tag["href"] = new_href.format(lang=lang)

    # 4) head
    head = soup.head
    title, description = (META if page == "home" else META_PROJECTS)[lang]
    head.title.string = title

    def set_meta(attr, key, value):
        tag = head.find("meta", attrs={attr: key})
        if tag is None:
            tag = soup.new_tag("meta")
            tag[attr] = key
            head.append(tag)
        tag["content"] = value

    def drop_meta(attr, key):
        for tag in head.find_all("meta", attrs={attr: key}):
            tag.decompose()

    url = BASE + cfg["path"].format(lang=lang)
    set_meta("name", "description", description)
    drop_meta("name", "keywords")
    set_meta("property", "og:url", url)
    set_meta("property", "og:title", title)
    set_meta("property", "og:description", description)
    set_meta("property", "og:locale", OG_LOCALE[lang])
    set_meta("name", "twitter:url", url)
    set_meta("name", "twitter:title", title)
    set_meta("name", "twitter:description", description)
    set_meta("name", "twitter:card", "summary_large_image")
    image = f"{BASE}/og-image.jpg"
    set_meta("property", "og:image", image)
    set_meta("property", "og:image:width", "1200")
    set_meta("property", "og:image:height", "630")
    set_meta("property", "og:image:alt", "Lunaris — websites that bring clients to your business")
    set_meta("name", "twitter:image", image)
    drop_meta("name", "twitter:creator")  # был заглушкой @yourusername

    for code in LANGS:
        if code != lang:
            tag = soup.new_tag("meta", property="og:locale:alternate", content=OG_LOCALE[code])
            head.append(tag)

    head.append(soup.new_tag("link", rel="canonical", href=url))
    for code in LANGS:
        head.append(soup.new_tag("link", rel="alternate", hreflang=code, href=BASE + cfg["path"].format(lang=code)))
    head.append(soup.new_tag("link", rel="alternate", hreflang="x-default", href=BASE + cfg["root"]))

    # 5) общие блоки
    page_html = soup.decode(formatter=FORMATTER)
    blocks = {
        "<!--@header-->": header_html(lang, page),
        "<!--@featured-->": cards_html(lang, [pr for pr in PROJECTS if pr["featured"]], fade=True),
        "<!--@cards-->": cards_html(lang, PROJECTS, eager=2),
        "<!--@contact-->": contact_html(lang),
        "<!--@footer-->": footer_html(lang),
        "</head>": json_ld(lang, page) + "\n</head>",
    }
    for marker, block in blocks.items():
        page_html = page_html.replace(marker, block, 1)
    return page_html


def not_found_html() -> str:
    """404: язык берём из адреса или из прошлого выбора, без скриптов видны все четыре варианта."""
    parts = "".join(
        f'<section lang="{c}" data-l="{c}"><h1>{esc(UI[c]["nf"])}</h1><p>{esc(UI[c]["nf_t"])}</p>'
        f'<a href="/{c}/">{esc(UI[c]["home"])}</a></section>' for c in ("en", "ru", "de", "uk"))
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>404 | Lunaris</title>
    <meta name="robots" content="noindex">
    <meta name="theme-color" content="#0c0b0a">
    <link rel="stylesheet" href="/fonts/fonts.css">
    <style>
        body {{ margin: 0; min-height: 100vh; display: grid; place-content: center; gap: 48px; padding: 40px 24px; box-sizing: border-box; background: #0c0b0a; color: #f1ebe0; font: 1.1rem/1.6 Inter, sans-serif; }}
        svg {{ width: 72px; fill: #e2c48a; }}
        h1 {{ margin: 0 0 8px; font: 700 clamp(2rem, 6vw, 3.4rem)/1.1 Outfit, sans-serif; }}
        p {{ margin: 0 0 24px; color: rgba(241, 235, 224, .7); }}
        a {{ display: inline-block; padding: 14px 26px; border-radius: 12px; background: #e2c48a; color: #1a140a; font-weight: 600; text-decoration: none; }}
    </style>
</head>
<body>
    {MOON}
    {parts}
    <script>
        (function () {{
            var m = location.pathname.match(/^\\/(ru|en|de|uk)(\\/|$)/), lang = m && m[1];
            try {{ lang = lang || localStorage.getItem('lang'); }} catch (e) {{}}
            if (!/^(ru|en|de|uk)$/.test(lang || '')) lang = 'en';
            document.documentElement.lang = lang;
            document.querySelectorAll('[data-l]').forEach(function (s) {{ s.hidden = s.dataset.l !== lang; }});
        }})();
    </script>
</body>
</html>
"""


ROOT_FALLBACK = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    <meta name="description" content="Lunaris — web developer. Choose your language: English, Русский, Deutsch, Українська.">
    <meta name="robots" content="index, follow">
    <meta name="theme-color" content="#0c0b0a">
    <link rel="canonical" href="{base}{root}">
{alternates}
    <link rel="alternate" hreflang="x-default" href="{base}{root}">
    <noscript><meta http-equiv="refresh" content="0; url=/en{suffix}"></noscript>
    <script>
        // Запасной вариант, если сервер не выполнил редирект по языку (например, другой хостинг).
        (function () {{
            var supported = ['ru', 'en', 'de', 'uk'];
            var lang = '';
            try {{ lang = localStorage.getItem('lang') || ''; }} catch (e) {{}}
            if (supported.indexOf(lang) === -1) {{
                var prefs = navigator.languages && navigator.languages.length ? navigator.languages : [navigator.language || 'en'];
                lang = 'en';
                for (var i = 0; i < prefs.length; i++) {{
                    var code = String(prefs[i]).toLowerCase().split('-')[0];
                    if (code === 'be' || code === 'kk') code = 'ru';
                    if (supported.indexOf(code) !== -1) {{ lang = code; break; }}
                }}
            }}
            location.replace('/' + lang + '{suffix}');
        }})();
    </script>
    <style>
        body {{ background: #0c0b0a; color: #f4eee5; font-family: Inter, system-ui, sans-serif; display: flex; min-height: 100vh; align-items: center; justify-content: center; margin: 0; }}
        nav {{ display: flex; gap: 16px; flex-wrap: wrap; justify-content: center; }}
        a {{ color: #e2c48a; text-decoration: none; padding: 10px 18px; border: 1px solid #3a3226; border-radius: 10px; }}
    </style>
</head>
<body>
    <nav>
        <a href="/en{suffix}" hreflang="en" lang="en">English</a>
        <a href="/ru{suffix}" hreflang="ru" lang="ru">Русский</a>
        <a href="/de{suffix}" hreflang="de" lang="de">Deutsch</a>
        <a href="/uk{suffix}" hreflang="uk" lang="uk">Українська</a>
    </nav>
</body>
</html>
"""


def vercel_config() -> dict:
    """Редиректы корня сайта и старой /projects.html: 1) cookie lang (выбор посетителя),
    2) язык браузера, 3) английский. Правила применяются сверху вниз, срабатывает первое подходящее."""
    browser = {"ru": "^(ru|be|kk)", "uk": "^uk", "de": "^de"}
    rules = []
    for source, suffix in (("/", "/"), ("/projects.html", "/projects/")):
        for code in LANGS:
            rules.append({
                "source": source,
                "has": [{"type": "cookie", "key": "lang", "value": code}],
                "destination": f"/{code}{suffix}",
                "permanent": False,
            })
        for code in ("ru", "uk", "de"):
            rules.append({
                "source": source,
                "has": [{"type": "header", "key": "accept-language", "value": browser[code]}],
                "destination": f"/{code}{suffix}",
                "permanent": False,
            })
        rules.append({"source": source, "destination": f"/en{suffix}", "permanent": False})
    # старый адрес главной
    rules.append({"source": "/index.html", "destination": "/", "permanent": True})
    return {"$schema": "https://openapi.vercel.sh/vercel.json", "redirects": rules}


def write_redirects() -> None:
    config = vercel_config()
    target = ROOT / "vercel.json"
    current = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    current.setdefault("$schema", config["$schema"])
    current["redirects"] = config["redirects"]
    target.write_text(json.dumps(current, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("updated redirects in", target)


def sitemap_xml() -> str:
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for page, cfg in PAGES.items():
        for lang in LANGS:
            lines.append("  <url>")
            lines.append(f"    <loc>{BASE}{cfg['path'].format(lang=lang)}</loc>")
            for code in LANGS:
                lines.append(f'    <xhtml:link rel="alternate" hreflang="{code}" href="{BASE}{cfg["path"].format(lang=code)}"/>')
            lines.append(f'    <xhtml:link rel="alternate" hreflang="x-default" href="{BASE}{cfg["root"]}"/>')
            lines.append("  </url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def main() -> int:
    out_root = DIST
    out_root.mkdir(exist_ok=True)
    for page, cfg in PAGES.items():
        src_html = (ROOT / cfg["src"]).read_text(encoding="utf-8")
        for lang in LANGS:
            out = out_root / cfg["dir"].format(lang=lang)
            out.mkdir(parents=True, exist_ok=True)
            (out / "index.html").write_text(build_page(src_html, lang, page), encoding="utf-8")
            print("built", out / "index.html")

    # запасные страницы в корне: / и /projects.html
    for name, suffix, title, root in (("index.html", "/", "Lunaris — Web Developer", "/"),
                                      ("projects.html", "/projects/", "Projects | Lunaris", "/projects.html")):
        alternates = "\n".join(
            f'    <link rel="alternate" hreflang="{c}" href="{BASE}/{c}{suffix}">' for c in LANGS)
        (out_root / name).write_text(
            ROOT_FALLBACK.format(base=BASE, alternates=alternates, suffix=suffix, title=title, root=root),
            encoding="utf-8")
    (out_root / "404.html").write_text(not_found_html(), encoding="utf-8")
    (out_root / "sitemap.xml").write_text(sitemap_xml(), encoding="utf-8")
    (out_root / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {BASE}/sitemap.xml\n", encoding="utf-8")
    write_redirects()
    print("built root fallbacks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
