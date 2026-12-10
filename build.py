#!/usr/bin/env python3
"""Собирает отдельные страницы /ru/ /en/ /de/ /uk/ (и /xx/projects/) из src/index.html и src/projects.html
и пишет vercel.i18n.json.

Запуск:  python3 build.py
         Страницы попадают в public/, а правила редиректа вшиваются в vercel.json
         (остальные его настройки, например headers, сохраняются).

Что делает для каждого языка:
  * подставляет перевод из data-lang-* прямо в HTML (поисковики видят готовый текст, без подмены скриптом);
  * ставит <html lang>, title, description, canonical, hreflang и Open Graph;
  * заменяет кнопки RU/EN/DE/UK на обычные ссылки /ru/ /en/ /de/ /uk/;
  * убирает JS-переключатель языка.
"""
import json
import pathlib
import re
import sys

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
        "js_end": "        // Активная навигация при скролле",
        "root": "/",                   # адрес, который сам выбирает язык
        "links": {"projects.html": "/{lang}/projects/"},
    },
    "projects": {
        "src": "src/projects.html",
        "path": "/{lang}/projects/",
        "dir": "{lang}/projects",
        "attr": "data-{lang}",
        "html": False,
        "js_end": "        // Фильтрация проектов",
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

LANG_JS_START = "        // Переключение языков"

REMEMBER_JS = """        // Язык задаётся адресом страницы (/ru/ /en/ /de/ /uk/).
        // Запоминаем выбор, чтобы при следующем заходе на корень сайта открылся тот же язык.
        (function () {
            const pageLang = document.documentElement.lang;
            try { localStorage.setItem('lang', pageLang); } catch (e) {}
            document.querySelectorAll('.lang-btn').forEach((link) => {
                link.addEventListener('click', () => {
                    document.cookie = 'lang=' + link.dataset.lang + '; path=/; max-age=31536000; SameSite=Lax';
                });
            });
        })();

"""

ANALYTICS_HTML = """
    <script>window.va = window.va || function () { (window.vaq = window.vaq || []).push(arguments); };</script>
    <script defer src="/_vercel/insights/script.js"></script>
"""

LANG_LINK_CSS = """
        a.lang-btn {
            display: inline-block;
            text-decoration: none;
        }
"""


def build_page(src_html: str, lang: str, page: str) -> str:
    cfg = PAGES[page]
    # 1) вырезаем JS-переключатель до разбора (чтобы bs4 не трогал скрипты)
    a = src_html.index(LANG_JS_START)
    b = src_html.index(cfg["js_end"])
    html = src_html[:a] + REMEMBER_JS + src_html[b:]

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

    # 4) переключатель языков -> ссылки
    switcher = soup.select_one(".lang-switcher")
    switcher.clear()
    for code in LANGS:
        link = soup.new_tag("a", href=PAGES[page]["path"].format(lang=code))
        link["class"] = ["lang-btn"] + (["active"] if code == lang else [])
        link["hreflang"] = code
        link["lang"] = code
        link["data-lang"] = code
        if code == lang:
            link["aria-current"] = "page"
        link.string = LABEL[code]
        switcher.append(link)
        switcher.append("\n        ")

    # 5) head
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

    # статистика посещений Vercel Web Analytics (без cookie). Показывает данные, когда включена во вкладке Analytics проекта
    analytics = BeautifulSoup(ANALYTICS_HTML, "html.parser")
    soup.body.append(analytics)

    # стили для кнопок-ссылок
    style = head.find("style")
    style.append(LANG_LINK_CSS)

    return soup.decode(formatter=FORMATTER)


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
    (out_root / "sitemap.xml").write_text(sitemap_xml(), encoding="utf-8")
    (out_root / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {BASE}/sitemap.xml\n", encoding="utf-8")
    write_redirects()
    print("built root fallbacks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
