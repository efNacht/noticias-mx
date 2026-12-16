"""Обновление помощника из облака.

    python3 scripts/actualizar.py            проверить, есть ли новая версия
    python3 scripts/actualizar.py instalar   скачать и поставить

Обновляются инструкции, скрипты и встроенные материалы. Не трогаются: trabajo/ (ваши периоды),
docs/notas.md (заметки), assets/fondos/ (ваши фоны), assets/actualizacion.json (адрес обновлений).
Перед заменой старая версия сохраняется в trabajo/.respaldo/<версия>/.
"""
from __future__ import annotations

import io
import json
import shutil
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flsite  # noqa: E402  (берём оттуда загрузку с запасным путём через curl)

ROOT = Path(__file__).resolve().parent.parent
NO_TOCAR = ("trabajo/", "docs/notas.md", "assets/fondos/", "assets/actualizacion.json")


def ver(s: str) -> tuple:
    return tuple(int(x) for x in s.strip().split(".") if x.isdigit())


def main() -> int:
    cfg = json.loads((ROOT / "assets" / "actualizacion.json").read_text("utf-8"))
    actual = (ROOT / "VERSION").read_text("utf-8").strip()
    if not cfg.get("version_url") or not cfg.get("zip_url"):
        print(f"Версия {actual}. Обновления из облака не настроены — новую версию пришлёт Владимир архивом.")
        return 0
    nueva = flsite._get(cfg["version_url"], binary=True).decode("utf-8").strip()
    if ver(nueva) <= ver(actual):
        print(f"Версия {actual} — самая свежая.")
        return 0
    if len(sys.argv) < 2 or sys.argv[1] != "instalar":
        print(f"Есть новая версия {nueva} (сейчас {actual}). Поставить: python3 scripts/actualizar.py instalar")
        return 0
    z = zipfile.ZipFile(io.BytesIO(flsite._get(cfg["zip_url"], binary=True)))
    nombres = [n for n in z.namelist() if not n.endswith("/")]
    raiz = next((n.split("/")[0] + "/" for n in nombres if n.endswith("/AGENTS.md") and n.count("/") == 1), "")
    if not any(n == raiz + "AGENTS.md" for n in nombres):
        print("В архиве обновления нет AGENTS.md — это не помощник. Ничего не меняю.")
        return 2
    respaldo = ROOT / "trabajo" / ".respaldo" / actual
    cambiados = 0
    for n in nombres:
        rel = n[len(raiz):]
        if not rel or ".." in Path(rel).parts or any(rel.startswith(x) for x in NO_TOCAR):
            continue
        dest = ROOT / rel
        data = z.read(n)
        if dest.exists() and dest.read_bytes() == data:
            continue
        if dest.exists():
            (respaldo / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dest, respaldo / rel)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        cambiados += 1
    print(f"Обновлено до {nueva}: файлов заменено {cambiados}. Прежние лежат в {respaldo}.")
    print("Что нового — в CAMBIOS.md. Перечитай AGENTS.md и docs/, прежде чем продолжать работу.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
