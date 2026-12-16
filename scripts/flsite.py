"""Открытые данные сайта faberlic.com для Мексики: товары, фото, действующие новости.

Только чтение, без входа и ключей. Нужен обычный интернет.
Используется из noticias.py; можно вызывать и отдельно:

    python3 scripts/flsite.py productos 41530 12009
    python3 scripts/flsite.py noticias
"""
from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://faberlic.com/flecom/api/v1"
STORE = "MX_7700"          # магазин Мексики
PRICE_GROUP = "ZERO"       # цены гостя, как на открытом сайте
LANG = "es"
IMG = "https://images.faberlic.com/imo/transform/profile=w3168/product/"
PRODUCT_URL = "https://faberlic.com/mx/es/product/{code}"
NEWS_URL = "https://faberlic.com/mx/es/content/{code}"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "trabajo" / ".cache"


def _curl(url: str) -> bytes:
    """Запасной путь: системный curl берёт сертификаты из системы (нужен, когда Python им не доверяет)."""
    exe = shutil.which("curl") or shutil.which("curl.exe")
    if not exe:
        raise RuntimeError("Нет curl и Python не доверяет сертификату сайта")
    r = subprocess.run([exe, "-sS", "-L", "--fail", "-m", "60", "-A", UA, url], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode("utf-8", "replace").strip() or f"curl: код {r.returncode}")
    return r.stdout


_USE_CURL = False


def _get(url: str, tries: int = 3, binary: bool = False):
    global _USE_CURL
    last = None
    for i in range(tries):
        try:
            if _USE_CURL:
                data = _curl(url)
            else:
                req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
                with urllib.request.urlopen(req, timeout=40) as r:
                    data = r.read()
            return data if binary else json.loads(data.decode("utf-8"))
        except urllib.error.HTTPError as e:      # 4xx — повтор не поможет
            if e.code in (400, 403, 404):
                raise
            last = e
        except urllib.error.URLError as e:
            if "CERTIFICATE" in str(e).upper() or "SSL" in str(e).upper():
                _USE_CURL = True                  # проверку сертификата не отключаем, берём curl
                last = e
                continue
            last = e
        except Exception as e:                    # сеть — подождать и повторить
            last = e
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"Сайт не ответил: {url} ({last})")


def _q(**params) -> str:
    base = {"baseStore": STORE, "priceGroup": PRICE_GROUP, "language": LANG}
    base.update(params)
    parts = []
    for k, v in base.items():
        if isinstance(v, (list, tuple)):
            parts += [(f"{k}[]", x) for x in v]
        else:
            parts.append((k, v))
    return urllib.parse.urlencode(parts)


def strip_html(s: str | None) -> str:
    """HTML описания → простой текст; пункты списка начинаются с «• »."""
    if not s:
        return ""
    s = re.sub(r"<li[^>]*>", "\n• ", s)
    s = re.sub(r"</p>|<br\s*/?>|</li>|</ul>|</ol>|</h\d>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", x).strip() for x in s.split("\n")]
    return "\n".join(x for x in lines if x and x != "•")


def find_by_articles(articles: list[str]) -> dict[str, dict]:
    """Краткие карточки по артикулам. Возвращает {артикул: карточка}; ненайденных нет в словаре."""
    out: dict[str, dict] = {}
    arts = [str(a).strip() for a in articles if str(a).strip()]
    for i in range(0, len(arts), 20):
        chunk = arts[i:i + 20]
        data = _get(f"{API}/products/find_by_articles?{_q(articles=chunk)}")
        if isinstance(data, dict):
            data = data.get("data") or []
        for p in data:
            out[str(p.get("article"))] = p
            out.setdefault(str(p.get("displayedArticle")), p)
    return out


GATE = "https://faberlic-mcp.vercel.app/mexico/mcp"   # гейт каталога Мексики, открытый


def _gate(tool: str, args: dict) -> dict:
    """Вызов инструмента гейта. Возвращает result целиком; при любой ошибке — пустой словарь."""
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}})
    exe = shutil.which("curl") or shutil.which("curl.exe")
    try:
        if exe:
            r = subprocess.run([exe, "-sS", "-m", "45", "-X", "POST", GATE, "-H", "content-type: application/json",
                                "-H", "accept: application/json, text/event-stream", "-d", body], capture_output=True)
            raw = r.stdout.decode("utf-8", "replace")
        else:
            req = urllib.request.Request(GATE, data=body.encode("utf-8"), headers={
                "content-type": "application/json", "accept": "application/json, text/event-stream", "User-Agent": UA})
            with urllib.request.urlopen(req, timeout=45) as resp:
                raw = resp.read().decode("utf-8", "replace")
        m = re.search(r"^data: (.*)$", raw, flags=re.M)
        return (json.loads(m.group(1) if m else raw).get("result")) or {}
    except Exception:
        return {}


def gate_product(article: str) -> dict | None:
    """Товар через гейт — когда поиск сайта его не нашёл. Имя и описание на испанском, фото — те же, что на сайте."""
    article = str(article).strip()
    txt = "".join(c.get("text", "") for c in _gate("faberlic_find_by_articles", {"articles": [article]}).get("content", []))
    m = re.search(r"Артикул: " + re.escape(article) + r"\).*?get_product_details: `([^`]+)`", txt, flags=re.S)
    if not m:
        return None
    code = m.group(1)
    try:                                              # карточка сайта по коду часто есть, даже если поиск промолчал
        return product(article, {"code": code, "article": article})
    except Exception:
        pass
    det = "".join(c.get("text", "") for c in _gate("faberlic_get_product_details", {"product_code": code}).get("content", []))
    if not det:
        return None
    def num(label: str):
        mm = re.search(label + r":\*\* ([\d.,]+)", det)
        return float(mm.group(1).replace(",", "")) if mm else None
    desc = re.search(r"## Описание\n(.*?)(?:\n## |\Z)", det, flags=re.S)
    fotos = re.findall(r"https://images\.faberlic\.com/[^\"\s)\\]+/product/[^\"\s)\\]+",
                       json.dumps(_gate("faberlic_show_products", {"codes": [code]}), ensure_ascii=False))
    fotos = list(dict.fromkeys(u.replace("profile=w1296", "profile=w3168") for u in fotos))
    return {
        "articulo": article, "codigo": code, "nombre": (re.search(r"^# (.+)$", det, flags=re.M) or [None, ""])[1].strip(),
        "url": PRODUCT_URL.format(code=code), "precio": num("Текущая цена"), "precio_catalogo": num("Каталожная цена"),
        "precio_base": num("Оригинальная цена"), "en_stock": "В наличии" in det, "en_venta": True,
        "foto": fotos[0] if fotos else None, "fotos": fotos,
        "descripcion": re.sub(r"^- ", "• ", desc.group(1).strip(), flags=re.M) if desc else "", "modo_de_uso": "", "fuente": "gate",
    }


def product_details(code: str) -> dict:
    d = _get(f"{API}/products/{code}?{_q(nextPeriodPriceEnabled='false')}")
    return d.get("data", d)


def _image_file(p: dict) -> str | None:
    imgs = p.get("img") or []
    for im in imgs:
        if im.get("isDefault") and im.get("kind") == "IMG":
            return im.get("file")
    return imgs[0].get("file") if imgs else None


def product(article: str, short: dict | None = None, with_desc: bool = True) -> dict | None:
    """Нормализованный товар: имя на испанском, цены, ссылка, фото, описание."""
    article = str(article).strip()
    short = short or find_by_articles([article]).get(article)
    if not short:
        return None
    code = short["code"]
    full = product_details(code) if with_desc else short
    base = full
    for v in full.get("products") or []:             # товар с оттенками: берём именно нужный оттенок
        if str(v.get("article")) == article:
            full = dict(v)
            for k in ("fullDesc", "applicationModeDesc"):   # описание общее для всех оттенков
                full.setdefault(k, base.get(k))
                full[k] = full.get(k) or base.get(k)
            code = v.get("code") or code
            break
    files = [im.get("file") for im in (full.get("img") or short.get("img") or []) if im.get("kind") == "IMG"]
    main = _image_file(full) or _image_file(short)
    return {
        "articulo": article,
        "codigo": code,
        "nombre": (full.get("name") or short.get("name") or "").strip(),
        "url": PRODUCT_URL.format(code=code),
        "precio": full.get("price"),                 # цена сейчас («красная»)
        "precio_catalogo": full.get("catalogPrice"),
        "precio_base": full.get("basePrice"),        # чёрная цена, её зачёркиваем
        "en_stock": bool(full.get("inStock")),
        "en_venta": bool(full.get("availableSale")),
        "foto": IMG + main if main else None,
        "fotos": [IMG + f for f in files if f],
        "descripcion": strip_html(full.get("fullDesc")) if with_desc else "",
        "modo_de_uso": strip_html(full.get("applicationModeDesc")) if with_desc else "",
    }


def products(articles: list[str], with_desc: bool = True, use_cache: bool = True) -> tuple[dict[str, dict], list[str]]:
    """Много товаров сразу. Возвращает (найденные, ненайденные артикулы)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    cache_file = CACHE / "productos.json"
    cache = json.loads(cache_file.read_text("utf-8")) if (use_cache and cache_file.exists()) else {}
    today = time.strftime("%Y-%m-%d")
    arts = list(dict.fromkeys(str(a).strip() for a in articles if str(a).strip()))
    need = [a for a in arts if not (a in cache and cache[a].get("_dia") == today and (cache[a].get("descripcion") or not with_desc))]
    if need:
        short = find_by_articles(need)
        for a in need:
            p = product(a, short[a], with_desc) if a in short else gate_product(a)   # сайт не нашёл — спрашиваем гейт
            if p:
                p["_dia"] = today
                cache[a] = p
        cache_file.write_text(json.dumps(cache, ensure_ascii=False, indent=1), "utf-8")
    found = {a: cache[a] for a in arts if a in cache and cache[a].get("_dia") == today}
    missing = [a for a in arts if a not in found]
    return found, missing


def download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists() or dest.stat().st_size == 0:
        dest.write_bytes(_get(url, binary=True))
    return dest


def photo(p: dict) -> Path | None:
    """Скачать главное фото товара в кэш и вернуть путь."""
    if not p.get("foto"):
        return None
    ext = ".png" if p["foto"].lower().endswith(".png") else ".jpg"
    return download(p["foto"], CACHE / "fotos" / f"{p['articulo']}{ext}")


# ---------- действующие новости на сайте (чтобы сверяться с прошлым периодом) ----------

def news_list(size: int = 40) -> list[dict]:
    d = _get(f"{API}/content/materials?{_q(locale='es', categories=['news'], originalLocale='true', kind='NEWS', size=size, page=0)}")
    out = []
    for it in d.get("content", []):
        ctx = it.get("context") or {}
        out.append({
            "codigo": it.get("code"),
            "titulo": ctx.get("title"),
            "inicio_utc": it.get("publicationStart"),
            "categoria": (it.get("category") or {}).get("code"),
            "url": NEWS_URL.format(code=it.get("code")),
        })
    return out


def news(code: str) -> dict:
    """Одна новость: заголовок, даты, HTML и упрощённый текст."""
    m = _get(f"{API}/content/material?{_q(locale='es', code=code)}")
    t = m.get("template") or ""
    imgs = re.findall(r'<img[^>]*src="([^"]+)"', t)
    txt = re.sub(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', r"\2 <\1>", t, flags=re.S)
    return {
        "codigo": code,
        "titulo": (m.get("context") or {}).get("title"),
        "inicio_utc": m.get("publicationStart"),
        "fin_utc": m.get("publicationEnd"),
        "actual_hasta_utc": m.get("relevanceDate"),
        "categoria": (m.get("category") or {}).get("code"),
        "imagenes": imgs,
        "texto": strip_html(txt),
        "html": t,
    }


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "productos":
        found, missing = products(sys.argv[2:])
        print(json.dumps({"encontrados": found, "no_encontrados": missing}, ensure_ascii=False, indent=1))
    elif cmd == "noticias":
        print(json.dumps(news_list(), ensure_ascii=False, indent=1))
    elif cmd == "noticia":
        n = news(sys.argv[2]); n.pop("html")
        print(json.dumps(n, ensure_ascii=False, indent=1))
    else:
        print(__doc__)
