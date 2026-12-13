"""Panel reproducible de revisión. Ejecutar desde cualquier directorio."""
import argparse
import hashlib
import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SERIES = {"Recomendaciones CLEP", "Publicaciones CLEP", "Datos CLEP", "Actividades CLEP"}


def inspeccionar(folder):
    record = json.loads((folder / "expediente.json").read_text())
    fallos = []
    if record["id"] != folder.name or record["serie"] not in SERIES:
        fallos.append("Identidad o serie inválida")
    required = {"origen.json", "summary_es.txt", "editorial_text.txt", "imagen.png"}
    for name in sorted(required | set(record["archivos"])):
        path = folder / name
        if path.resolve().parent != folder.resolve() or not path.is_file():
            fallos.append(f"Archivo ausente o externo: {name}")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != record["archivos"].get(name):
            fallos.append(f"Huella distinta: {name}")
    return record, fallos


def panel(folders):
    esc = html.escape
    cards = []
    for folder in folders:
        record, errors = inspeccionar(folder)
        notes = errors + [b["requisito"] + " · " + b["accion"] for b in record["bloqueos"]]
        body = (folder / "editorial_text.txt").read_text() if not errors else ""
        img = "" if errors else f'<img width="320" alt="Composición editorial" src="expedientes/{esc(folder.name)}/imagen.png">'
        cards.append(f'<article><h2>{esc(record["id"])}</h2><p>{esc(record["estado"])}</p>{img}<p>{esc(body)}</p><ul>' +
                     "".join(f"<li>{esc(n)}</li>" for n in notes) + "</ul></article>")
    return """<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mesa editorial CLEP</title><style>body{font:18px/1.5 system-ui;max-width:48rem;margin:auto;padding:1rem;background:#f8f6ef;color:#173d35}p{white-space:pre-wrap}img{max-width:100%;height:auto}</style><main><h1>Mesa editorial CLEP</h1>""" + "".join(cards) + "</main></html>"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("accion", choices=["validar", "panel"])
    args = parser.parse_args()
    folders = sorted(p.parent for p in (ROOT / "expedientes").glob("*/expediente.json"))
    if args.accion == "panel":
        (ROOT / "index.html").write_text(panel(folders))
    else:
        flaws = {p.name: inspeccionar(p)[1] for p in folders}
        print(json.dumps(flaws, ensure_ascii=False))
        sys.exit(int(any(flaws.values()) or not folders))
