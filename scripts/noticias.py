"""Сборка регулярных новостей Мексики из плана периода.

    python3 scripts/noticias.py estado                    где мы: настройка, текущий и следующий период, что собрано
    python3 scripts/noticias.py fechas 1 2027             даты периода и понедельников (из календаря)
    python3 scripts/noticias.py fechas 1 2026-12-28       то же от даты начала, если периода нет в календаре
    python3 scripts/noticias.py plantilla 1 2027          пустой trabajo/periodo-01/plan.json
    python3 scripts/noticias.py construir trabajo/periodo-01/plan.json

«construir» по плану делает для каждой новости папку: тексты блоками (HTML для вставки в редактор
бэкофиса), картинки, даты, а также общий просмотр vista.html и informe.md с предупреждениями.
Данные о товарах (испанские названия, чёрные цены, ссылки, описания, фото) берутся с открытого сайта.
Формулировки сняты с действующих новостей 18-го периода 2026 (см. ejemplos/periodo-18).
"""
from __future__ import annotations

import datetime as dt
import html
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flsite  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
ROJO = "rgb(225, 0, 84)"
ROJO_PRECIO = "rgb(230, 0, 0)"


# ---------- даты ----------

def d(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def calendario() -> list[dict]:
    f = ROOT / "assets" / "calendario.json"
    return json.loads(f.read_text("utf-8"))["periodos"] if f.exists() else []


def del_calendario(periodo: int, anio: int | None = None) -> dict | None:
    """Период из встроенного календаря. Без года — ближайший такой номер, который ещё не закончился."""
    hoy = dt.date.today().isoformat()
    cand = [p for p in calendario() if p["periodo"] == periodo and (anio is None or p["anio"] == anio)]
    if anio is None:
        cand = [p for p in cand if p["fin"] >= hoy] or cand[-1:]
    return cand[0] if cand else None


def fechas(inicio: str, fin: str | None = None) -> dict:
    """Период — 21 или 14 дней: с понедельника 15:01 до воскресенья 14:59 по Мехико.

    Длину и следующий период берём из assets/calendario.json; если периода там нет — считаем 21 день.
    """
    a = d(inicio)
    cal = calendario()
    aqui = next((p for p in cal if p["inicio"] == inicio), None)
    b = d(fin) if fin else d(aqui["fin"]) if aqui else a + dt.timedelta(days=20)
    sig_a = b + dt.timedelta(days=1)
    sig = next((p for p in cal if p["inicio"] == sig_a.isoformat()), None)
    sig_b = d(sig["fin"]) if sig else sig_a + dt.timedelta(days=20)
    avisos = []
    if a.weekday() != 0:
        avisos.append("Начало периода не понедельник — проверьте дату.")
    if not aqui:
        avisos.append("Периода нет во встроенном календаре — длина принята за 21 день, уточните у Анастасии.")
    if not sig:
        avisos.append("Следующего периода нет в календаре — его конец принят через 21 день, уточните.")
    return {
        "inicio": a.isoformat(), "fin": b.isoformat(), "dias": (b - a).days + 1,
        "lunes": [(a + dt.timedelta(days=7 * i)).isoformat() for i in range(((b - a).days + 1) // 7)],
        "siguiente_inicio": sig_a.isoformat(), "siguiente_fin": sig_b.isoformat(),
        "aviso": " ".join(avisos) or None,
    }


def dia_mes(x: dt.date, mayus: bool = False, anio: bool = False) -> str:
    m = MESES[x.month - 1]
    return f"{x.day} de {m.capitalize() if mayus else m}" + (f" de {x.year}" if anio else "")


def rango(a: dt.date, b: dt.date) -> str:
    """«7 al 27 de diciembre de 2026» или «28 de diciembre de 2026 al 17 de enero de 2027»."""
    if (a.year, a.month) == (b.year, b.month):
        return f"{a.day} al {b.day} de {MESES[b.month - 1]} de {b.year}"
    if a.year == b.year:
        return f"{a.day} de {MESES[a.month - 1]} al {b.day} de {MESES[b.month - 1]} de {b.year}"
    return f"{dia_mes(a, anio=True)} al {dia_mes(b, anio=True)}"


def corto(x: dt.date) -> str:
    return x.strftime("%d.%m.%Y")


def pesos(n) -> str:
    return f"${int(round(float(n))):,}"


# ---------- кусочки HTML в том же виде, что делает редактор бэкофиса (Quill) ----------

def e(s) -> str:
    return html.escape(str(s), quote=False)


def b(s: str) -> str:
    return f'<strong style="color: rgb(0, 0, 0);">{s}</strong>'


def link(p: dict, texto: str | None = None) -> str:
    return f'<a href="{p["url"]}" rel="noopener noreferrer" target="_blank">{e(texto or nombre(p))}</a>'


def nombre(p: dict) -> str:
    return f'{p["nombre"]} ({p["articulo"]})'


def con_articulo(item: dict, p: dict, enlace: bool = True) -> str:
    """«un Plumper … (41100)» / «una Crema … (12009)». Род задаётся в плане: genero m|f."""
    art = "una" if str(item.get("genero", "m")).lower().startswith("f") else "un"
    txt = f"<strong>{link(p)}</strong>" if enlace and p.get("url") else f"<strong>{e(nombre(p))}</strong>"
    return f"{art} {txt}"


def lista_regalos(items: list[dict], P: dict, enlace: bool = True) -> str:
    partes = [con_articulo(i, P[str(i["articulo"])], enlace) for i in items]
    return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1]


# ---------- новости ----------

class Obra:
    """Одна новость: блоки по порядку, как в редакторе."""

    def __init__(self, carpeta: Path, clave: str, titulo: str, categoria: str):
        self.dir = carpeta
        self.clave, self.titulo, self.categoria = clave, titulo, categoria
        self.bloques: list[dict] = []
        self.pub: dict = {}
        (self.dir / "bloques").mkdir(parents=True, exist_ok=True)

    def texto(self, htmltxt: str, nota: str = "") -> None:
        n = len(self.bloques) + 1
        f = self.dir / "bloques" / f"{n:02d}-texto.html"
        f.write_text(htmltxt, "utf-8")
        self.bloques.append({"n": n, "tipo": "texto", "archivo": str(f.relative_to(self.dir)), "html": htmltxt, "nota": nota})

    def imagen(self, path: Path, nota: str = "", enlace: str = "", ancho: str = "100%") -> None:
        n = len(self.bloques) + 1
        self.bloques.append({"n": n, "tipo": "imagen", "archivo": str(path.relative_to(self.dir)), "nota": nota, "enlace": enlace, "ancho": ancho})

    def columnas(self, celdas: list[dict], nota: str = "") -> None:
        n = len(self.bloques) + 1
        self.bloques.append({"n": n, "tipo": "columnas", "celdas": celdas, "nota": nota})

    def guardar(self) -> dict:
        info = {"clave": self.clave, "titulo": self.titulo, "categoria": self.categoria, "publicacion": self.pub,
                "bloques": [{k: v for k, v in bl.items() if k != "html"} for bl in self.bloques]}
        (self.dir / "noticia.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), "utf-8")
        md = [f"# {self.titulo}", "", f"Категория в бэкофисе: {self.categoria}", ""]
        for k, v in self.pub.items():
            md.append(f"- {k}: {v}")
        md += ["", "## Блоки по порядку", ""]
        for bl in self.bloques:
            if bl["tipo"] == "texto":
                md.append(f"{bl['n']}. Текст — `{bl['archivo']}`. {bl['nota']}")
            elif bl["tipo"] == "imagen":
                md.append(f"{bl['n']}. Картинка — `{bl['archivo']}`, ширина {bl['ancho']}. {bl['nota']}" + (f" Ссылка с картинки: {bl['enlace']}" if bl["enlace"] else ""))
            else:
                md.append(f"{bl['n']}. Колонки, {len(bl['celdas'])} товаров (в ряду: картинка | текст | картинка | текст). {bl['nota']}")
                for c in bl["celdas"]:
                    md.append(f"   - `{c['imagen']}` (ширина 66%) + `{c['texto']}`")
        (self.dir / "noticia.md").write_text("\n".join(md) + "\n", "utf-8")
        return info


def construir(plan_path: Path) -> int:
    import render  # Pillow нужен только здесь

    plan = json.loads(plan_path.read_text("utf-8"))
    base = plan_path.parent
    N = int(plan["periodo"])
    f = fechas(plan["inicio"], plan.get("fin") or None)
    ini, fin = d(plan["inicio"]), d(f["fin"])
    sig_a = d(plan.get("siguiente_inicio") or f["siguiente_inicio"])
    sig_b = d(plan.get("siguiente_fin") or f["siguiente_fin"])
    avisos: list[str] = [f["aviso"]] if f["aviso"] else []

    # --- все артикулы плана → данные сайта
    arts: list[str] = []
    for it in plan.get("superprecios") or []:
        arts.append(str(it["articulo"]))
    for sem in plan.get("esenciales") or []:
        arts += [str(it["articulo"]) for it in sem.get("productos") or []]
    bien = plan.get("bienvenida") or {}
    arts += [str(it["articulo"]) for it in bien.get("regalos") or []]
    for nv in plan.get("niveles") or []:
        arts += [str(it["articulo"]) for it in nv.get("regalos") or []]
    for ps in plan.get("pasos") or []:
        arts += [str(it["articulo"]) for it in ps.get("productos") or []]
    P, faltan = flsite.products(arts)
    for grupo in ([plan.get("superprecios") or []] + [s_.get("productos") or [] for s_ in plan.get("esenciales") or []]
                  + [bien.get("regalos") or []] + [n_.get("regalos") or [] for n_ in plan.get("niveles") or []]
                  + [p_.get("productos") or [] for p_ in plan.get("pasos") or []]):
        for it in grupo:                              # название из документа важнее названия с сайта
            if it.get("nombre") and str(it["articulo"]) in P:
                P[str(it["articulo"])] = dict(P[str(it["articulo"])], nombre=it["nombre"].strip())
    manual = {str(k): v for k, v in (plan.get("productos_manual") or {}).items()}
    for a in list(faltan):
        if a in manual:                              # товара нет на сайте, данные дали руками
            m = manual[a]
            P[a] = {"articulo": a, "nombre": m["nombre"], "url": m.get("url", ""), "precio_base": m.get("precio_base"),
                    "descripcion": m.get("descripcion", ""), "foto": None, "fotos": [], "en_stock": True, "en_venta": True,
                    "foto_local": m.get("foto")}
            faltan.remove(a)
    if faltan:
        print("НЕ НАЙДЕНЫ на сайте артикулы:", ", ".join(faltan))
        print("Проверьте артикул или впишите товар в plan.json → productos_manual (nombre, foto, descripcion).")
        return 2

    fotos: dict[str, Path | None] = {}

    def foto(a: str) -> Path | None:
        """Лучшее фото товара: то, где он на чистом белом фоне."""
        if a in fotos:
            return fotos[a]
        p = P[a]
        if p.get("foto_local"):
            fotos[a] = (base / p["foto_local"]) if not Path(p["foto_local"]).is_absolute() else Path(p["foto_local"])
            return fotos[a]
        mejor, nota = None, -1.0
        for i, url in enumerate((p.get("fotos") or [])[:5]):
            ext = ".png" if url.lower().endswith(".png") else ".jpg"
            try:
                path = flsite.download(url, flsite.CACHE / "fotos" / f"{a}-{i}{ext}")
            except Exception:
                continue
            s = blancura(path)
            if s > nota:
                mejor, nota = path, s
            if s > 0.97:
                break
        if mejor is None:
            avisos.append(f"{a} {p['nombre']}: нет фото на сайте — нужна картинка от вас.")
        elif nota < 0.9:
            avisos.append(f"{a} {p['nombre']}: на сайте нет фото на чистом белом фоне — товар на картинке может быть с подложкой. Дайте PNG без фона или уберите фон в Canva.")
        fotos[a] = mejor
        return mejor

    def revisar(a: str, donde: str) -> None:
        p = P[a]
        if not p.get("en_stock") or not p.get("en_venta"):
            avisos.append(f"{donde}: {a} {p['nombre']} — на сайте нет в наличии или не продаётся.")

    hechas: list[dict] = []
    nn = f"{N:02d}"

    # ===== 1. Súperprecios =====
    sp = plan.get("superprecios") or []
    if sp:
        o = Obra(base / "1-superprecios", "superprecios", f"SÚPERPRECIOS PERÍODO {nn}", "как у прошлой новости (сейчас «Все новости»)")
        render.banner(o.dir / "superprecios.png", ["Superprecios", f"Período {nn}"], fondo="superprecios")
        o.imagen(o.dir / "superprecios.png", "Главная картинка (левая колонка шапки). Меняется только номер периода.")
        o.texto(
            f"<p>{b('¡No te lo pierdas!')}</p><p>Obtén la oportunidad de ordenar tus productos favoritos con {b('descuentos especiales')}"
            f" del {b(dia_mes(ini, True) + ' a las 3:00 p.m.')} al {b(dia_mes(fin, True) + ' a las 2:59 p.m.')}, hora de la Ciudad de México. ✨🛍️</p>",
            "Правая колонка шапки, под заголовком.")
        filas = []
        for it in sp:
            a = str(it["articulo"]); p = P[a]; revisar(a, "Súperprecios")
            if p.get("precio_base") and float(it["precio"]) >= float(p["precio_base"]):
                avisos.append(f"Súperprecios: {a} — суперцена {pesos(it['precio'])} не ниже чёрной цены на сайте {pesos(p['precio_base'])}.")
            filas.append(f'<li><strong style="color: rgb(0, 0, 0);">{e(p["nombre"])} </strong>({a}) - '
                         f'<strong class="ql-size-large" style="color: {ROJO};">{pesos(it["precio"])}</strong></li>')
        o.texto(f'<p class="ql-align-center">{b("Lista de productos:")}</p><ol>{"".join(filas)}</ol>',
                f"Нумерованный список, {len(sp)} товаров в том порядке, что в документе.")
        o.pub = {"начало акции (Мехико)": f"{ini.isoformat()} 15:00", "конец акции (Мехико)": f"{fin.isoformat()} 14:59",
                 "даты в бэкофисе": "как у новости прошлого периода + 21 день (начало, «актуальна до», окончание)"}
        hechas.append(o.guardar())

    # ===== 2. Esenciales de Lunes (по одной новости на понедельник) =====
    for k, sem in enumerate(plan.get("esenciales") or [], 1):
        lunes = d(sem.get("fecha") or f["lunes"][k - 1])
        o = Obra(base / f"2-esenciales-{k}-{lunes.strftime('%d-%m')}", f"esenciales-{k}", sem.get("titulo") or "Esenciales de Lunes",
                 "как у прошлой новости (сейчас «Все новости»)")
        gancho = sem.get("gancho_es") or "¡Tus imprescindibles de la semana!"
        tema = sem.get("texto_es") or "Descubre una selección de productos Faberlic con precios especiales solo este lunes."
        if not sem.get("texto_es"):
            avisos.append(f"Esenciales {k}: нет texto_es — стоит нейтральная фраза. Напишите 2–3 предложения под состав товаров.")
        o.texto(
            "<p>¡Haz que tu día brille con nuestros fabulosos Esenciales de Lunes - seleccionados especialmente para ti! ✨</p>"
            f"<p>{e(sem.get('emoji', '💖'))} {b(e(gancho))}</p><p>{e(tema)}</p>",
            "Правая колонка шапки. Главную картинку «Esenciales de Lunes» взять из прошлой новости (загрузка картинки по номеру новости).")
        o.texto(f'<p class="ql-align-center">{b("Los Esenciales de Lunes son:")}</p>', "По центру, перед сводной картинкой.")
        prods = sem.get("productos") or []
        filas_img, celdas = [], []
        for it in prods:
            a = str(it["articulo"]); p = P[a]; revisar(a, f"Esenciales {k}")
            antes = it.get("precio_antes") or p.get("precio_base")
            if not antes:
                avisos.append(f"Esenciales {k}: {a} — нет чёрной цены, нечего зачёркивать.")
            elif float(it["precio"]) >= float(antes):
                avisos.append(f"Esenciales {k}: {a} — новая цена {pesos(it['precio'])} не ниже старой {pesos(antes)}.")
            filas_img.append((nombre(p), pesos(it["precio"])))
            col = None
            if foto(a):
                col = render.columna(o.dir / "columnas" / f"{a}.jpg", foto(a))
            t = (f'<p class="ql-align-center"><strong style="color: rgb(0, 0, 0);">{link(p, p["nombre"])}</strong></p><p class="ql-align-center"><br></p>'
                 f'<p class="ql-align-center"><strong style="color: rgb(0, 0, 0);"><s>{pesos(antes) if antes else ""}</s></strong>'
                 f'<span style="color: rgb(0, 0, 0);">~ </span><strong class="ql-size-large" style="color: {ROJO_PRECIO};">{pesos(it["precio"])}</strong></p>')
            tf = o.dir / "columnas" / f"{a}.html"
            tf.parent.mkdir(parents=True, exist_ok=True)
            tf.write_text(t, "utf-8")
            celdas.append({"articulo": a, "imagen": str(col.relative_to(o.dir)) if col else "", "texto": str(tf.relative_to(o.dir)), "html": t, "url": p["url"]})
        render.lista(o.dir / "lista.png", "Esenciales de Lunes", filas_img, [foto(str(it["articulo"])) for it in prods])
        o.imagen(o.dir / "lista.png", "Сводная картинка: все товары, артикул и цена.")
        o.columnas(celdas, "Название — ссылка на товар; старая цена зачёркнута, новая — крупно и красным.")
        o.pub = {"понедельник": lunes.isoformat(),
                 "даты в бэкофисе": "как у новости того же по счёту понедельника прошлого периода + 21 день"}
        hechas.append(o.guardar())

    # ===== 3. Programa de Bienvenida (шаг 1) =====
    if bien.get("regalos"):
        o = Obra(base / "3-bienvenida", "bienvenida", "¡Programa de Bienvenida para Nuevos Miembros!", "«Новости каталога»")
        regs = bien["regalos"]
        for it in regs:
            revisar(str(it["articulo"]), "Bienvenida")
        fs = [foto(str(it["articulo"])) for it in regs]
        render.card_bienvenida(o.dir / "bienvenida-1.png", fs, f"Del {dia_mes(ini, True)} al {dia_mes(fin, True)}")
        o.imagen(o.dir / "bienvenida-1.png", "Главная картинка (левая колонка шапки).")
        o.texto(
            f"<p>Del {b(rango(ini, fin))}, regístrate en el sitio web <a href=\"http://www.faberlic.com\" rel=\"noopener noreferrer\" target=\"_blank\">www.faberlic.com</a>."
            f" Realiza y paga un pedido por un monto mínimo de 1,500 pesos (según precios de catálogo). Recibe como regalo (por 0 pesos) {lista_regalos(regs, P)}"
            f" al realizar un pedido mínimo de 1,000 pesos en el siguiente catálogo (del {corto(sig_a)} al {corto(sig_b)}).</p>",
            "Правая колонка шапки, под заголовком.")
        for i, it in enumerate(regs, 2):
            a = str(it["articulo"]); p = P[a]
            render.card_producto(o.dir / f"bienvenida-{i}.png", [foto(a)], nombre(p), render.brief(p.get("descripcion", "")),
                                 fondo="flores", texto_color=(200, 0, 70))
            o.imagen(o.dir / f"bienvenida-{i}.png", "Карточка подарка с описанием с сайта.", enlace=p.get("url", ""))
        cierre = ("Un regalo por el registro y la primera compra estará disponible al realizar un pedido en la sección «Promociones personales - Programa de Bienvenida». "
                  "Llena la cesta hasta alcanzar el importe requerido, que se especifica en las reglas de la promoción, y elige tu regalo."
                  if bien.get("elegir_color") else
                  "El regalo por la inscripción y la primera compra se añade automáticamente al pedido. Solo tienes que completar la cesta hasta alcanzar el importe requerido, que se especifica en las reglas de la promoción.")
        o.texto(
            f"<p>{b('Para conseguir un regalo:')}</p><ol>"
            f"<li>Regístrate en el sitio web <a href=\"http://www.faberlic.com\" rel=\"noopener noreferrer\" target=\"_blank\">www.faberlic.com</a> del {b(dia_mes(ini, anio=True) + ' a las 15:01 h al ' + dia_mes(fin, anio=True) + ' a las 14:59 h')}.</li>"
            f"<li>Realiza y paga un pedido de más de {b('$1,500')} antes del {b(dia_mes(fin) + ' a las 14:59 h')} (a precios de catálogo).</li>"
            f"<li>Del {b(rango(sig_a, sig_b))}, realiza un pedido de más de {b('$1,000')} y recibe {lista_regalos(regs, P, enlace=False)}.</li></ol>"
            f"<p>{cierre}</p><p>*Sin gastos de envío ni impuestos aplicables.</p>",
            "Условия. Последний абзац зависит от того, выбирает ли покупатель оттенок (elegir_color в плане).")
        if bien.get("elegir_color"):
            avisos.append("Bienvenida: текст для подарка с выбором оттенка восстановлен по записи 2024 года — сверьте с архивной новостью, где был выбор цвета.")
        o.pub = {"регистрация (Мехико)": f"{ini.isoformat()} 15:01 — {fin.isoformat()} 14:59", "подарок выдаётся": f"{sig_a.isoformat()} — {sig_b.isoformat()}",
                 "даты в бэкофисе": "как у новости прошлого периода + 21 день"}
        hechas.append(o.guardar())

    # ===== 4. Niveles de regalo =====
    nivs = plan.get("niveles") or []
    if nivs:
        o = Obra(base / "4-niveles", "niveles", f"¡El {N}º periodo llega con muchos regalos para ti! 🎁", "как у прошлой новости (сейчас «Все новости»)")
        todos = [str(it["articulo"]) for nv in nivs for it in nv.get("regalos") or []]
        render.banner(o.dir / "niveles.png", ["¡Niveles de regalo!"], [foto(a) for a in todos][:5], size=(960, 672), fondo="niveles")
        o.imagen(o.dir / "niveles.png", "Главная картинка (левая колонка шапки): все подарки периода.")
        aviso_es = plan.get("niveles_aviso_es")
        o.texto(
            "<p>Cuanto mayor sea el monto de tu pedido, mayor será tu nivel de regalo.</p>"
            f"<p>Promoción válida del {b(dia_mes(ini, anio=True) + ' a las 15:01 h al ' + dia_mes(fin, anio=True) + ' a las 14:59 h, hora de la Ciudad de México')}.</p>"
            + (f"<p>{b(e(aviso_es))}</p>" if aviso_es else ""),
            "Правая колонка шапки, под заголовком.")
        defs = [(2500, 3999), (4000, 4999), (5000, None)]
        for i, nv in enumerate(nivs):
            n = nv.get("nivel", i + 1)
            desde = nv.get("desde", defs[min(i, 2)][0]); hasta = nv.get("hasta", defs[min(i, 2)][1])
            tramo = f"de {pesos(desde)} a {pesos(hasta)}" if hasta else f"de {pesos(desde)} o más"
            regs = nv["regalos"]
            for it in regs:
                revisar(str(it["articulo"]), f"Nivel {n}")
            extra = f" {e(nv['nota_es'])}" if nv.get("nota_es") else ""
            o.texto(f"<p>{b(f'Nivel {n}:')} En compras {tramo} a precios de catálogo, recibe {lista_regalos(regs, P)} por $0.{extra}</p>",
                    f"Строка уровня {n}; название — ссылка на товар.")
            p0 = P[str(regs[0]["articulo"])]
            tit = "\n".join(nombre(P[str(it["articulo"])]) for it in regs)
            txt = render.brief(p0.get("descripcion", "")) if len(regs) == 1 else ""
            render.card_producto(o.dir / f"nivel-{n}.png", [foto(str(it["articulo"])) for it in regs], tit, txt, etiqueta=f"Nivel {n}")
            o.imagen(o.dir / f"nivel-{n}.png", f"Карточка уровня {n}.", enlace=p0.get("url", ""))
        o.pub = {"акция (Мехико)": f"{ini.isoformat()} 15:01 — {fin.isoformat()} 14:59", "даты в бэкофисе": "как у новости прошлого периода + 21 день"}
        hechas.append(o.guardar())

    # ===== 5. Pasos del Programa de Bienvenida (постоянная новость, меняются наборы) =====
    pasos = plan.get("pasos") or []
    if pasos:
        o = Obra(base / "5-pasos", "pasos", "Pasos del Programa de Bienvenida", "постоянная новость content-9241 — править её, новую не создавать")
        for ps in pasos:
            n = ps["paso"]
            its = ps["productos"]
            tit = "\n".join(nombre(P[str(it["articulo"])]) for it in its)
            render.card_producto(o.dir / f"paso-{n}.png", [foto(str(it["articulo"])) for it in its], tit, etiqueta=f"{n} Paso",
                                 cabecera="¡Programa de Bienvenida\npara nuevos miembros!")
            o.imagen(o.dir / f"paso-{n}.png", f"Заменить картинку шага {n}.")
            intro = f"<p>{e(ps['intro_es'])}</p>" if ps.get("intro_es") else ""
            o.texto(f"<p>{b(f'Set actual del Paso {n}:')}</p>{intro}<ul>" + "".join(f"<li>{e(nombre(P[str(it['articulo'])]))}</li>" for it in its) + "</ul>",
                    f"Заменить список набора шага {n} внизу новости.")
        o.pub = {"даты": "не менять — новость постоянная"}
        hechas.append(o.guardar())

    vista(base, plan, hechas, avisos)
    inf = [f"# Период {nn}: что собрано", "", f"Даты периода: {ini.isoformat()} — {fin.isoformat()} (следующий: {sig_a.isoformat()} — {sig_b.isoformat()})", ""]
    inf += [f"- {h['titulo']} — папка `{Path(h_dir(base, h)).name}`" for h in hechas]
    inf += ["", "## Предупреждения" if avisos else "## Предупреждений нет", ""] + [f"- {a}" for a in avisos]
    (base / "informe.md").write_text("\n".join(inf) + "\n", "utf-8")
    print("\n".join(inf))
    print(f"\nПросмотр: {base / 'vista.html'}")
    return 0


def h_dir(base: Path, h: dict) -> Path:
    for p in sorted(base.iterdir()):
        if p.is_dir() and (p / "noticia.json").exists() and json.loads((p / "noticia.json").read_text("utf-8"))["clave"] == h["clave"]:
            return p
    return base


def blancura(path: Path) -> float:
    """Доля почти белых пикселей по краю фото: 1.0 — товар на чистом белом фоне."""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    im.thumbnail((200, 200))
    w, h = im.size
    px = im.load()
    borde = [(x, y) for x in range(w) for y in (0, 1, h - 2, h - 1)] + [(x, y) for y in range(h) for x in (0, 1, w - 2, w - 1)]
    return sum(1 for x, y in borde if min(px[x, y]) >= 240) / len(borde)


def vista(base: Path, plan: dict, hechas: list[dict], avisos: list[str]) -> None:
    """Одна страница-просмотр всех новостей: примерно так, как они встанут на сайте."""
    out = ["<!doctype html><meta charset='utf-8'><title>Vista previa</title><style>"
           "body{font-family:system-ui,Arial,sans-serif;background:#f3f3f3;margin:0;padding:24px;color:#111}"
           ".n{background:#fff;max-width:980px;margin:0 auto 40px;padding:28px;border-radius:10px;box-shadow:0 1px 6px #0002}"
           ".cab{display:grid;grid-template-columns:1fr 1fr;gap:24px;align-items:center}h1{text-align:center;font-size:26px}"
           "img{max-width:100%}.c{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;align-items:center}.c img{width:66%;display:block;margin:auto}"
           ".ql-align-center{text-align:center}.ql-size-large{font-size:1.5em}.m{color:#777;font-size:12px;margin:0 0 6px}"
           ".av{background:#fff7d6;border:1px solid #e5c95a;max-width:980px;margin:0 auto 30px;padding:14px 28px;border-radius:10px}"
           "</style>"]
    if avisos:
        out.append("<div class='av'><b>Проверить:</b><ul>" + "".join(f"<li>{e(a)}</li>" for a in avisos) + "</ul></div>")
    for h in hechas:
        carpeta = h_dir(base, h)
        rel = carpeta.name
        bl = h["bloques"]
        out.append(f"<div class='n'><p class='m'>{e(rel)} · {e(h['categoria'])}</p>")
        resto = bl
        if bl and bl[0]["tipo"] == "imagen" and len(bl) > 1 and bl[1]["tipo"] == "texto":
            out.append(f"<div class='cab'><img src='{rel}/{bl[0]['archivo']}'><div><h1>{e(h['titulo'])}</h1>{(carpeta / bl[1]['archivo']).read_text('utf-8')}</div></div>")
            resto = bl[2:]
        elif bl and bl[0]["tipo"] == "texto":
            out.append(f"<div class='cab'><div class='m'>[главная картинка — из прошлой новости]</div><div><h1>{e(h['titulo'])}</h1>{(carpeta / bl[0]['archivo']).read_text('utf-8')}</div></div>")
            resto = bl[1:]
        for x in resto:
            if x["tipo"] == "texto":
                out.append((carpeta / x["archivo"]).read_text("utf-8"))
            elif x["tipo"] == "imagen":
                img = f"<img src='{rel}/{x['archivo']}'>"
                out.append(f"<a href='{x['enlace']}'>{img}</a>" if x.get("enlace") else img)
            else:
                out.append("<div class='c'>" + "".join(
                    f"<img src='{rel}/{c['imagen']}'><div>{(carpeta / c['texto']).read_text('utf-8')}</div>" for c in x["celdas"]) + "</div>")
        out.append("</div>")
    (base / "vista.html").write_text("\n".join(out), "utf-8")


PLANTILLA = {
    "_como_заполнять": "См. docs/plan.md. Артикулы и цены — только из документов планирования, ничего не придумывать.",
    "periodo": 0, "inicio": "", "fin": "", "siguiente_inicio": "", "siguiente_fin": "",
    "superprecios": [{"articulo": "", "precio": 0}],
    "esenciales": [{"fecha": "", "emoji": "💆‍♀️", "gancho_es": "", "texto_es": "", "productos": [{"articulo": "", "precio": 0}]}],
    "bienvenida": {"elegir_color": False, "regalos": [{"articulo": "", "genero": "m"}]},
    "niveles_aviso_es": "",
    "niveles": [{"nivel": 1, "desde": 2500, "hasta": 3999, "regalos": [{"articulo": "", "genero": "m"}]},
                {"nivel": 2, "desde": 4000, "hasta": 4999, "regalos": [{"articulo": "", "genero": "f"}]},
                {"nivel": 3, "desde": 5000, "hasta": None, "regalos": [{"articulo": "", "genero": "f"}]}],
    "pasos": [],
    "productos_manual": {},
}


def estado() -> dict:
    """Где мы сейчас: настроен ли помощник, какой период идёт и какой следующий, что уже собрано."""
    hoy = dt.date.today()
    cal = calendario()
    actual = next((p for p in cal if p["inicio"] <= hoy.isoformat() <= p["fin"]), None)
    prox = next((p for p in cal if p["inicio"] > hoy.isoformat()), None)
    listo = ROOT / "trabajo" / ".configurado"
    trabajos = []
    for c in sorted((ROOT / "trabajo").glob("periodo-*")):
        entrada = [x.name for x in (c / "entrada").glob("*")] if (c / "entrada").exists() else []
        trabajos.append({"carpeta": c.name, "документов во входе": len(entrada), "план заполнен": (c / "plan.json").exists(),
                         "новости собраны": (c / "vista.html").exists(),
                         "заведено в бэкофис": (c / "publicado.md").exists()})
    paso = ("первый запуск: docs/primer-arranque.md" if not listo.exists() else
            "попросить документы планирования на следующий период" if prox and not any(
                t["carpeta"] == f"periodo-{prox['periodo']:02d}" for t in trabajos) else "продолжить начатый период")
    return {"сегодня": hoy.isoformat(), "версия": (ROOT / "VERSION").read_text("utf-8").strip(),
            "первый запуск пройден": listo.exists(), "идёт период": actual, "следующий период": prox,
            "дней до следующего": (d(prox["inicio"]) - hoy).days if prox else None,
            "периоды в работе": trabajos, "что предложить": paso}


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[1] == "estado":
        print(json.dumps(estado(), ensure_ascii=False, indent=1))
        return 0
    if len(argv) >= 2 and argv[1] == "configurado":
        (ROOT / "trabajo").mkdir(exist_ok=True)
        (ROOT / "trabajo" / ".configurado").write_text(dt.date.today().isoformat(), "utf-8")
        print("Первый запуск отмечен как пройденный.")
        return 0
    def resolver(args: list[str]) -> tuple[int, dict] | None:
        """N [ГОД] — из календаря; N ГГГГ-ММ-ДД — от даты начала."""
        n = int(args[0])
        if len(args) > 1 and "-" in args[1]:
            return n, fechas(args[1])
        p = del_calendario(n, int(args[1]) if len(args) > 1 else None)
        if not p:
            print(f"Периода {n} нет в assets/calendario.json — укажите дату начала: fechas {n} ГГГГ-ММ-ДД")
            return None
        return n, dict(fechas(p["inicio"], p["fin"]), anio=p["anio"])

    if len(argv) >= 3 and argv[1] == "fechas":
        r = resolver(argv[2:])
        if not r:
            return 1
        print(json.dumps({"periodo": r[0], **r[1]}, ensure_ascii=False, indent=1))
        return 0
    if len(argv) >= 3 and argv[1] == "plantilla":
        r = resolver(argv[2:])
        if not r:
            return 1
        n, f = r
        carpeta = ROOT / "trabajo" / f"periodo-{n:02d}"
        (carpeta / "entrada").mkdir(parents=True, exist_ok=True)
        plan = json.loads(json.dumps(PLANTILLA))
        plan.update(periodo=n, inicio=f["inicio"], fin=f["fin"], siguiente_inicio=f["siguiente_inicio"], siguiente_fin=f["siguiente_fin"])
        plan["esenciales"] = [dict(plan["esenciales"][0], fecha=x) for x in f["lunes"]]
        dest = carpeta / "plan.json"
        if dest.exists():
            print(f"Уже есть: {dest} — не перезаписываю.")
            return 1
        dest.write_text(json.dumps(plan, ensure_ascii=False, indent=1), "utf-8")
        print(dest)
        return 0
    if len(argv) >= 3 and argv[1] == "construir":
        return construir(Path(argv[2]).resolve())
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
