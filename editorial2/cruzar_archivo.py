"""Reconcilia IDs mediante una lectura paginada. No descarga medios ni modifica Meta."""
import csv
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "recovery"))
from historical_worker import facebook_posts


def informe(posts, historico, cola):
    live = {}
    for p in posts:
        live[p["id"]] = {"fecha":p.get("created_time"), "adjunto":bool(p.get("attachments",{}).get("data")), "mensaje":bool(p.get("message"))}
    for key in set(live) | set(historico) | set(cola):
        live.setdefault(key, {})["recuperacion"] = historico.get(key,{}).get("status")
        live[key]["cola"] = cola.get(key)
    return {"fecha_consulta": datetime.now(timezone.utc).isoformat(),
            "alcance":"Publicaciones actualmente devueltas por /posts. El volcado fechado en octubre es un corte distinto.",
            "registros":live}


if __name__ == "__main__":
    with (ROOT / "data/editorial/cola.csv").open() as f:
        cola = {r["post_nuevo_id"]:r["editorial_id"] for r in csv.DictReader(f) if r["post_nuevo_id"]}
    hist = json.loads((ROOT / "recovery/state/historical_recovery.json").read_text())["posts"]
    try:
        report = informe(facebook_posts(os.environ["CLEP_FB_PAGE_ID"],os.environ["CLEP_FB_TOKEN"]),hist,cola)
    except Exception as exc:
        raise SystemExit("Lectura Meta incompleta: " + type(exc).__name__) from None
    (ROOT / "editorial2/inventario-meta.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
