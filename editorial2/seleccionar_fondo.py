"""Selecciona una recomendación de fondo entre síntesis revisadas con fuente estable."""
import csv
import hashlib
import json
import re
import subprocess
import tempfile
import textwrap
from html import escape
from pathlib import Path
import sys

from control import ROOT
sys.path.insert(0, str(ROOT.parent / "scripts/editorial"))
from sinopsis_papers import source_hash

DATA = ROOT.parent / "data/editorial"


def registros(name):
    with (DATA / name).open() as stream:
        return list(csv.DictReader(stream))


def seleccionar():
    revisiones = {r["candidate_id"]: r for r in json.loads((DATA / "sinopsis_revisadas.json").read_text())}
    publicados = {r["editorial_id"] for r in registros("cola.csv")}
    for row in registros("candidatos.csv"):
        cid = row["candidate_id"]
        revision = revisiones.get(cid)
        if not revision or cid.replace("CAND-", "ED-", 1) in publicados:
            continue
        if (row["access_status"] != "PUBLIC_ACCESS_VERIFIED" or not row["access_url"].startswith("https://")
            or source_hash(row) != revision["source_hash"] or not revision["evidence"]
            or "decision=PROMOCION_AUTOMATICA" not in row["relevance_reasons"]):
            continue
        ident = "fondo-" + cid.lower()
        if not (ROOT / "expedientes" / ident).exists():
            return ident, row, revision
    raise SystemExit("Sin obras elegibles de fondo")


def componer():
    ident, row, revision = seleccionar()
    title = revision["title_es"]
    summary = revision["sinopsis_es"]
    message = f"Recomendaciones CLEP · {title}\n\nSíntesis de CLEP\n\n{summary}\n\n{row['authors']} ({row['publication_year']}).\nAcceso a la obra: {row['access_url']}"
    lines = textwrap.wrap(title, 31)
    if len(lines) > 6:
        raise ValueError("Título largo para esta plantilla")
    body = ''.join(f'<text x="72" y="{305+72*i}">{escape(t)}</text>' for i,t in enumerate(lines))
    authors = ''.join(f'<text x="72" y="{790+50*i}" font-size="34">{escape(t)}</text>' for i,t in enumerate(textwrap.wrap(row["authors"],45)))
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1080"><rect width="1080" height="1080" fill="#f8f5eb"/><g fill="#173e36" font-family="DejaVu Sans"><text x="72" y="117" font-size="38">RECOMENDACIONES CLEP</text><path d="M72 155H1008" stroke="#173e36"/><g font-family="DejaVu Serif" font-size="51">{body}</g>{authors}<text x="72" y="1000" font-size="36">clep.lat</text></g></svg>'
    parent = ROOT / "expedientes"
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        folder = Path(tmp) / ident
        folder.mkdir()
        (folder/"origen.json").write_text(json.dumps(dict(candidato=row,revision=revision),ensure_ascii=False,indent=2))
        (folder/"imagen.svg").write_text(svg)
        subprocess.run(["rsvg-convert","-o",str(folder/"imagen.png"),str(folder/"imagen.svg")],check=True)
        (folder/"editorial_text.txt").write_text(message)
        (folder/"summary_es.txt").write_text(summary)
        hashes = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}
        manifest = dict(id=ident,version=1,obra=row["dedupe_key"],edicion=row["access_url"],serie="Recomendaciones CLEP",via="automatica-fondo",estado="Aprobada",canales=["facebook"],archivos=hashes,bloqueos=[],evidencia=[dict(url=row["access_url"],localizador="Resumen",citas=revision["evidence"])],aprobacion=dict(actor="Política de fondo CLEP: selección temática, síntesis revisada y huella de fuente",derechos="Composición tipográfica CLEP y síntesis editorial revisada",archivos=hashes),intentos=[],publicaciones=[])
        (folder/"expediente.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
        folder.rename(parent / ident)
    print(ident)


if __name__ == "__main__":
    componer()
