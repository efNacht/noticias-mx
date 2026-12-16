"""Картинки для новостей Мексики. Нужен только Pillow (идёт вместе с Codex).

Размеры и стиль сняты с действующих новостей: карточка 960×672, малиновая рамка,
товар слева без фона, текст справа шрифтом Montserrat.

Свой фон вместо нарисованного: положите PNG нужного размера в assets/fondos/
с именем confeti.png, rosa.png, flores.png или lista.png — он подставится сам.
"""
from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "assets" / "fonts"
FONDOS = ROOT / "assets" / "fondos"

W, H = 960, 672
CRIMSON = (225, 0, 84)
BLACK = (17, 17, 17)
WHITE = (255, 255, 255)
GOLD = [(214, 170, 72), (236, 200, 110), (190, 140, 50), (245, 222, 160)]


def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / f"Montserrat-{weight}.ttf"), size)


# ---------- вырезание товара с белого фона ----------

def cutout(path: Path | str, tol: int = 14) -> Image.Image:
    """Фото товара на белом фоне → RGBA без фона, обрезано по товару.

    Белое убирается только снаружи (заливкой от краёв), белые детали внутри товара остаются.
    PNG с готовой прозрачностью возвращается как есть.
    """
    im = Image.open(path)
    if im.mode in ("RGBA", "LA") and im.getchannel("A").getextrema()[0] < 250:
        im = im.convert("RGBA")
        return im.crop(im.getbbox())
    rgb = im.convert("RGB")
    if max(rgb.size) > 1400:                      # так быстрее и хватает для карточки
        rgb.thumbnail((1400, 1400), Image.LANCZOS)
    w, h = rgb.size
    work = Image.new("RGB", (w + 2, h + 2), WHITE)  # белая кайма: заливка обойдёт товар со всех сторон
    work.paste(rgb, (1, 1))
    marker = (255, 0, 255)
    ImageDraw.floodfill(work, (0, 0), marker, thresh=tol)
    r, g, b = work.split()
    bg = ImageChops.multiply(
        ImageChops.multiply(r.point(lambda v: 255 if v == 255 else 0), g.point(lambda v: 255 if v == 0 else 0)),
        b.point(lambda v: 255 if v == 255 else 0),
    ).crop((1, 1, w + 1, h + 1))
    alpha = ImageChops.invert(bg)
    alpha = alpha.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.8))  # убрать белую кайму
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    box = alpha.point(lambda v: 255 if v > 24 else 0).getbbox()
    return out.crop(box) if box else out


def fit(im: Image.Image, box_w: int, box_h: int) -> Image.Image:
    k = min(box_w / im.width, box_h / im.height)
    return im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)


def place(canvas: Image.Image, im: Image.Image, box: tuple[int, int, int, int], shadow: bool = True) -> None:
    """Вписать вырезанный товар в прямоугольник box по центру, с мягкой тенью."""
    x0, y0, x1, y1 = box
    im = fit(im, x1 - x0, y1 - y0)
    px, py = x0 + (x1 - x0 - im.width) // 2, y0 + (y1 - y0 - im.height) // 2
    if shadow:
        sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        a = im.getchannel("A").point(lambda v: int(v * 0.22))
        sh.paste((60, 30, 40, 255), (px + 6, py + 10), a)
        canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(9)))
    canvas.alpha_composite(im, (px, py))


def place_group(canvas: Image.Image, ims: list[Image.Image], box: tuple[int, int, int, int]) -> None:
    """Несколько товаров в одном прямоугольнике: в ряд, а если их больше трёх — в два ряда."""
    ims = [i for i in ims if i]
    if not ims:
        return
    x0, y0, x1, y1 = box
    rows = [ims] if len(ims) <= 3 else [ims[: (len(ims) + 1) // 2], ims[(len(ims) + 1) // 2:]]
    rh = (y1 - y0) // len(rows)
    for r, row in enumerate(rows):
        cw = (x1 - x0) // len(row)
        for c, im in enumerate(row):
            place(canvas, im, (x0 + c * cw + 6, y0 + r * rh + 6, x0 + (c + 1) * cw - 6, y0 + (r + 1) * rh - 6))


# ---------- фоны ----------

def _custom(name: str, size: tuple[int, int]) -> Image.Image | None:
    for ext in (".png", ".jpg", ".jpeg"):
        p = FONDOS / f"{name}{ext}"
        if p.exists():
            im = Image.open(p).convert("RGBA")
            return im if im.size == size else im.resize(size, Image.LANCZOS)
    return None


def _confetti(size: tuple[int, int], n: int, seed: int, keep_clear: tuple[int, int, int, int] | None = None) -> Image.Image:
    rnd = random.Random(seed)
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    for i in range(n):
        x, y = rnd.randint(0, size[0]), rnd.randint(0, size[1])
        if keep_clear and keep_clear[0] < x < keep_clear[2] and keep_clear[1] < y < keep_clear[3] and rnd.random() < 0.8:
            continue
        s = rnd.choice([5, 6, 8, 10, 14, 22])
        piece = Image.new("RGBA", (s * 3, s * 3), (0, 0, 0, 0))
        d = ImageDraw.Draw(piece)
        d.rectangle((s, s, s * 2, int(s * 1.6)), fill=rnd.choice(GOLD) + (rnd.randint(150, 235),))
        piece = piece.rotate(rnd.randint(0, 179), resample=Image.BICUBIC)
        if s >= 14:
            piece = piece.filter(ImageFilter.GaussianBlur(rnd.choice([2, 3, 4])))   # крупные — не в фокусе
        layer.alpha_composite(piece, (min(max(x - s, 0), size[0] - s * 3), min(max(y - s, 0), size[1] - s * 3)))
    return layer


def bg_confeti(size=(W, H), seed: int = 7) -> Image.Image:
    """Белая карточка с малиновой рамкой и золотым конфетти (уровни подарков, шаги программы)."""
    c = _custom("confeti", size)
    if c:
        return c
    im = Image.new("RGBA", size, WHITE + (255,))
    im.alpha_composite(_confetti(size, 70, seed, (220, 110, size[0] - 60, size[1] - 70)))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, size[0] - 1, size[1] - 1), outline=CRIMSON, width=12)
    return im


def bg_flores(size=(W, H)) -> Image.Image:
    """Нежно-розовая карточка с малиновой рамкой (программа приветствия)."""
    c = _custom("flores", size)
    if c:
        return c
    im = Image.new("RGBA", size, (255, 246, 243, 255))
    glow = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(glow)
    rnd = random.Random(3)
    for cx, cy in [(0, 0), (size[0], 0), (0, size[1]), (size[0], size[1]), (size[0], size[1] // 2)]:
        for _ in range(7):                         # лепестки по углам
            r = rnd.randint(40, 95)
            x, y = cx + rnd.randint(-110, 110), cy + rnd.randint(-110, 110)
            d.ellipse((x - r, y - r, x + r, y + r), fill=(250, 196, 205, 120))
    im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(22)))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, size[0] - 1, size[1] - 1), outline=(200, 0, 70), width=26)
    d.text((58, 34), "FL", font=font("Medium", 30), fill=(200, 0, 70))
    d.text((36, 74), "COSMETICS", font=font("Medium", 15), fill=(200, 0, 70))
    return im


def bg_rosa(size=(W, 640), seed: int = 11, nombre: str = "rosa") -> Image.Image:
    """Розовый праздничный фон с белой рамкой (шапки «Súperprecios» и «Niveles de regalo»).

    Свой фон ищется сначала по имени шапки (superprecios.png, niveles.png), затем общий rosa.png.
    """
    c = _custom(nombre, size) or _custom("rosa", size)
    if c:
        return c
    w, h = size
    top, bottom = (238, 90, 128), (224, 52, 104)
    im = Image.new("RGBA", size)
    d = ImageDraw.Draw(im)
    for y in range(h):
        k = y / h
        d.line((0, y, w, y), fill=tuple(round(top[i] + (bottom[i] - top[i]) * k) for i in range(3)) + (255,))
    light = Image.new("RGBA", size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(light)
    for cx in (w * 0.18, w * 0.5, w * 0.82):       # лучи софитов сверху
        ld.polygon([(cx - 30, -10), (cx + 30, -10), (cx + 190, h * 0.8), (cx - 190, h * 0.8)], fill=(255, 255, 255, 46))
    im.alpha_composite(light.filter(ImageFilter.GaussianBlur(26)))
    im.alpha_composite(_confetti(size, 55, seed))
    ImageDraw.Draw(im).rectangle((30, 26, w - 31, h - 27), outline=WHITE, width=7)
    return im


# ---------- текст ----------

def wrap(d: ImageDraw.ImageDraw, text: str, f: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    lines: list[str] = []
    for para in text.split("\n"):
        words, cur = para.split(), ""
        if not words:
            lines.append("")
            continue
        for wd in words:
            t = f"{cur} {wd}".strip()
            if d.textlength(t, font=f) <= max_w or not cur:
                cur = t
            else:
                lines.append(cur)
                cur = wd
        lines.append(cur)
    return lines


def text_block(d, text, box, weight, color, size_max, size_min=13, gap=1.3, align="center", valign="top") -> int:
    """Вписать текст в прямоугольник, уменьшая кегль, пока не влезет. Возвращает нижний край текста."""
    x0, y0, x1, y1 = box
    size = size_max
    while True:
        f = font(weight, size)
        lines = wrap(d, text, f, x1 - x0)
        lh = round(size * gap)
        if lh * len(lines) <= (y1 - y0) or size <= size_min:
            break
        size -= 1
    max_lines = max(1, (y1 - y0) // lh)
    if len(lines) > max_lines:                      # не влезло даже мелким — обрезать по строке с многоточием
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(" .,;:") + "…"
    y = y0 if valign == "top" else y0 + max(0, (y1 - y0 - lh * len(lines)) // 2)
    for ln in lines:
        tw = d.textlength(ln, font=f)
        x = x0 + (x1 - x0 - tw) / 2 if align == "center" else x0
        d.text((x, y), ln, font=f, fill=color)
        y += lh
    return y


def brief(desc: str, max_bullets: int = 4, max_chars: int = 520) -> str:
    """Короткая выжимка описания с сайта: первый абзац и до четырёх пунктов. Текст не переписывается."""
    lines = [x.strip() for x in desc.split("\n") if x.strip()]
    paras = [x for x in lines if not x.startswith("•")]
    bullets = [x for x in lines if x.startswith("•")][:max_bullets]
    out = ([paras[0]] if paras else []) + bullets
    while len("\n".join(out)) > max_chars and len(out) > 1:
        out.pop()
    return "\n".join(out)


# ---------- карточки ----------

def card_producto(dest: Path, fotos: list[Path], titulo: str, texto: str = "", etiqueta: str = "",
                  cabecera: str = "", fondo: str = "confeti", texto_color=BLACK) -> Path:
    """Товар(ы) слева, справа: etiqueta («NIVEL 1», «2 PASO»), название с артикулом, описание.

    cabecera — строка над карточкой («¡PROGRAMA DE BIENVENIDA PARA NUEVOS MIEMBROS!»).
    """
    im = bg_flores() if fondo == "flores" else bg_confeti(seed=7 + len(etiqueta) + len(titulo) % 5)
    d = ImageDraw.Draw(im)
    top = 40
    if cabecera:
        top = text_block(d, cabecera.upper(), (230, 30, W - 40, 110), "Black", CRIMSON, 27, 20, gap=1.15) + 14
    place_group(im, [cutout(p) for p in fotos if p], (40, max(top - 20, 110) if cabecera else 70, 410, H - 50))
    d = ImageDraw.Draw(im)
    x0, x1 = 430, W - 46
    y = top + (20 if not cabecera else 10)
    if etiqueta:
        y = text_block(d, etiqueta.upper(), (x0, y, x1, y + 70), "Black", CRIMSON, 46, 34) + 18
    # заголовок + описание центруются по высоте в оставшемся месте
    probe = Image.new("RGB", (10, 10))
    pd = ImageDraw.Draw(probe)
    t_h = text_block(pd, titulo, (0, 0, x1 - x0, 170), "Bold", BLACK, 26, 19)
    b_h = text_block(pd, texto, (0, 0, x1 - x0, H - 60 - y - t_h - 16), "SemiBold", BLACK, 19, 13) if texto else 0
    free = (H - 56) - y - t_h - b_h - (16 if texto else 0)
    y += max(0, free // 2) if not etiqueta else min(max(0, free // 2), 40)
    y = text_block(d, titulo, (x0, y, x1, y + 170), "Bold", CRIMSON if fondo == "flores" else BLACK, 26, 19) + 16
    if texto:
        text_block(d, texto, (x0, y, x1, H - 56), "SemiBold", texto_color, 19, 13)
    return _save(im, dest)


def card_bienvenida(dest: Path, fotos: list[Path], fechas: str,
                    titulo: str = "¡Programa de Bienvenida para Nuevos Miembros!") -> Path:
    """Первая карточка стартовой программы: подарок слева, название акции справа, даты внизу."""
    im = bg_flores()
    place_group(im, [cutout(p) for p in fotos if p], (110, 110, 400, H - 110))
    d = ImageDraw.Draw(im)
    text_block(d, titulo, (430, 150, W - 60, H - 150), "ExtraBold", (200, 0, 70), 40, 28, gap=1.4, valign="middle")
    text_block(d, fechas, (60, H - 92, W - 60, H - 40), "Bold", (200, 0, 70), 22, 16)
    return _save(im, dest)


def banner(dest: Path, lineas: list[str], fotos: list[Path] | None = None, size=(W, 640), fondo: str = "rosa") -> Path:
    """Шапка новости: крупная надпись на розовом фоне; с fotos — товары в ряд под надписью."""
    im = bg_rosa(size, nombre=fondo)
    propio = bool(_custom(fondo, size))               # на своём фоне подиумы уже нарисованы
    w, h = size
    d = ImageDraw.Draw(im)
    txt = "\n".join(lineas).upper()
    box = (70, 70, w - 70, 190) if fotos else (70, 60, w - 70, h - 60)
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    size_pt = 76 if not fotos else 52
    while size_pt > 30 and any(probe.textlength(l, font=font("Black", size_pt)) > box[2] - box[0] for l in txt.split("\n")):
        size_pt -= 2
    f = font("Black", size_pt)
    lh = round(size_pt * 1.12)
    lines = txt.split("\n")
    y = box[1] + (box[3] - box[1] - lh * len(lines)) // 2
    for ln in lines:
        x = box[0] + (box[2] - box[0] - d.textlength(ln, font=f)) / 2
        d.text((x + 4, y + 5), ln, font=f, fill=(190, 30, 80))     # тень, как на действующих баннерах
        d.text((x, y), ln, font=f, fill=WHITE)
        y += lh
    if fotos:
        cuts = [cutout(p) for p in fotos if p]
        cw = (w - 140) // max(1, len(cuts))
        for i, c in enumerate(cuts):
            x0 = 70 + i * cw
            pd = ImageDraw.Draw(im)
            if not propio:
                pd.ellipse((x0 + cw * 0.12, h - 150, x0 + cw * 0.88, h - 70), fill=(246, 214, 140, 255))   # подиум
                pd.ellipse((x0 + cw * 0.12, h - 165, x0 + cw * 0.88, h - 95), fill=(255, 236, 180, 255))
            place(im, c, (x0 + 14, 210, x0 + cw - 14, h - 118))
    return _save(im, dest)


def lista(dest: Path, titulo: str, filas: list[tuple[str, str]], fotos: list[Path]) -> Path:
    """Сводная картинка «Esenciales de Lunes» 960×960: список «название (артикул) - $цена» и товары.

    filas — пары (текст, цена), например ("Champú antiedad con oxígeno Oxy Hair (10310)", "$295").
    """
    S = 960
    im = _custom("lista", (S, S)) or Image.new("RGBA", (S, S), WHITE + (255,))
    d = ImageDraw.Draw(im)
    if not _custom("lista", (S, S)):
        d.rectangle((0, 0, S - 1, S - 1), outline=CRIMSON, width=26)
    f = font("ExtraBold", 54)
    tw = d.textlength(titulo, font=f)
    while tw > S - 260:
        f = font("ExtraBold", f.size - 2)
        tw = d.textlength(titulo, font=f)
    tx, ty = (S - tw) / 2, 82
    d.text((tx, ty), titulo, font=f, fill=CRIMSON)
    d.line((tx - 42, ty + 34, tx - 42, ty + 78, tx - 2, ty + 78), fill=CRIMSON, width=7)                 # уголки
    d.line((tx + tw + 2, ty - 4, tx + tw + 42, ty - 4, tx + tw + 42, ty + 40), fill=CRIMSON, width=7)
    n = len(filas)
    size = 22 if n <= 9 else 20 if n <= 11 else 17
    lh = round(size * 1.65)
    while True:                                      # самая длинная строка должна влезть
        fr, fb = font("SemiBold", size), font("Bold", size)
        widest = max(d.textlength(f"{t} - ", font=fr) + d.textlength(p, font=fb) for t, p in filas)
        if widest <= S - 90 or size <= 13:
            break
        size -= 1
    y = 186
    for t, p in filas:
        a, b = f"{t} ", f"- {p}"
        wa, wb = d.textlength(a, font=fr), d.textlength(b, font=fb)
        x = (S - wa - wb) / 2
        d.text((x, y), a, font=fr, fill=BLACK)
        d.text((x + wa, y), b, font=fb, fill=CRIMSON)
        y += lh
    top = y + 24
    cuts = [cutout(p) for p in fotos if p]
    if cuts:
        rows = 1 if len(cuts) <= 5 else 2
        per = (len(cuts) + rows - 1) // rows
        rh = (S - 60 - top) // rows
        for r in range(rows):
            row = cuts[r * per:(r + 1) * per]
            cw = (S - 120) // max(1, len(row))
            for c, cu in enumerate(row):
                place(im, cu, (60 + c * cw + 10, top + r * rh + 8, 60 + (c + 1) * cw - 10, top + (r + 1) * rh - 8))
    return _save(im, dest)


def columna(dest: Path, foto: Path, size=(960, 1388)) -> Path:
    """Фото товара для колонки новости: тот же формат, что ставят с сайта (белый фон)."""
    src = Image.open(foto).convert("RGB")
    im = Image.new("RGB", size, WHITE)
    src = fit(src, size[0], size[1])
    im.paste(src, ((size[0] - src.width) // 2, (size[1] - src.height) // 2))
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest.with_suffix(".jpg"), quality=90)
    return dest.with_suffix(".jpg")


def _save(im: Image.Image, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(dest, optimize=True)
    return dest
