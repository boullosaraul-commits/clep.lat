"""Distribuir una revisión aprobada. El workflow conserva cada fase en Git."""
import argparse
import hashlib
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from control import ROOT, inspeccionar
from registro import abrir, avanzar, registrar

sys.path.insert(0, str(ROOT.parent / "scripts/editorial"))
from programar_facebook import API, http_json, post_form, upload_photo, schedule_feed


def payload(folder):
    manifest, errors = inspeccionar(folder)
    if errors or manifest["bloqueos"] or manifest["estado"] != "Aprobada":
        raise ValueError("Expediente bloqueado o no aprobado")
    revision = hashlib.sha256((folder / "expediente.json").read_bytes()).hexdigest()
    approval = manifest["aprobacion"]
    for filename in ("editorial_text.txt", "imagen.png"):
        if approval["archivos"][filename] != manifest["archivos"][filename]:
            raise ValueError("La aprobación corresponde a otros bytes")
    if not approval["actor"] or not approval["derechos"]:
        raise ValueError("Aprobación incompleta")
    return revision, approval


def fecha_disponible(db):
    now = datetime.now(timezone.utc)
    policy = json.loads((ROOT.parent / "data/editorial/programacion.json").read_text())
    zone = ZoneInfo(policy["timezone"])
    gap = timedelta(minutes=policy["minimum_gap_minutes"] + 1)
    timestamps = {datetime.fromisoformat(r[0]) for r in db.execute(
        "SELECT fecha FROM eventos WHERE estado='Verificada' AND canal='facebook'")}
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='citas'").fetchone():
        timestamps.update(datetime.fromisoformat(r[0]) for r in db.execute("SELECT fecha FROM citas"))
    window = policy["ventana_diaria"]
    requested = os.getenv("CLEP_FECHA_SOLICITADA")
    when = datetime.fromisoformat(requested) if requested else now + timedelta(minutes=15)
    if when.tzinfo is None or when < now + timedelta(minutes=10):
        raise ValueError("Antelación insuficiente")
    for _ in range(100):
        local = when.astimezone(zone)
        opening = datetime.combine(local.date(),datetime.strptime(window["inicio"],"%H:%M").time(),zone)
        closing = datetime.combine(local.date(),datetime.strptime(window["fin"],"%H:%M").time(),zone)
        collision = next((t for t in sorted(timestamps) if abs(when-t)<gap),None)
        if opening <= local <= closing and collision is None:
            return when
        if requested:
            raise ValueError("Fecha incompatible con programación o ventana")
        if local < opening:
            when = opening
        elif local > closing:
            when = opening + timedelta(days=1)
        else:
            when = collision + gap
    raise ValueError("Sin franja disponible")


def operar(folder, db, phase, page, token, actor):
    revision, approval = payload(folder)
    key = (folder.name, "facebook")
    def step(state, evidence, **fields):
        avanzar(db, key[0], revision, key[1], state, actor, evidence, **fields)
    row = db.execute("SELECT estado,revision,externo FROM distribucion WHERE expediente=? AND canal=?", key).fetchone()
    if phase == "reservar":
        if row:
            raise ValueError("Reserva existente. Consultar registro antes de continuar.")
        registrar(db, key[0], revision, key[1], actor)
        for state in ("Documentada","En elaboración","Elaborada","Validada","Aprobada","Programada","Publicación en curso"):
            step(state, json.dumps(approval, ensure_ascii=False) if state == "Aprobada" else revision)
        return
    if not row or row[1] != revision:
        raise ValueError("Sin reserva de esta revisión")
    message = (folder / "editorial_text.txt").read_text()
    if phase in {"enviar","calendarizar"}:
        if row[0] != "Publicación en curso":
            raise ValueError("Reserva consumida")
        when = None
        if phase == "calendarizar":
            when = fecha_disponible(db)
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS envios (expediente TEXT, canal TEXT, revision TEXT NOT NULL, foto TEXT, fecha_prevista TEXT, PRIMARY KEY(expediente,canal))")
            db.execute("INSERT INTO envios VALUES(?,?,?,NULL,?)",(*key, revision, when.isoformat() if when else None))
        photo = upload_photo(page, token, "imagen.png", (folder / "imagen.png").read_bytes())
        photo_id = str(photo["id"])
        with db:
            db.execute("UPDATE envios SET foto=? WHERE expediente=? AND canal=?",(photo_id,*key))
        if when:
            result = schedule_feed(page,token,message,when,photo_id)
            external = str(result["id"])
            if not re.fullmatch(re.escape(page) + r"_\d+", external):
                raise ValueError("Respuesta de programación ambigua")
            with db:
                db.execute("CREATE TABLE IF NOT EXISTS citas (expediente TEXT PRIMARY KEY,externo TEXT UNIQUE,fecha TEXT,foto TEXT)")
                db.execute("INSERT INTO citas VALUES(?,?,?,?)",(folder.name,external,when.isoformat(),photo_id))
            return
        result = post_form(f"https://graph.facebook.com/{API}/{page}/feed", {
            "message":message, "published":"true", "attached_media[0]":json.dumps({"media_fbid":photo_id}), "access_token":token}, token)
        external = str(result["id"])
        if not re.fullmatch(re.escape(page) + r"_\d+", external):
            raise ValueError("Identificador de publicación ambiguo. Reconciliar.")
        step("Publicada", json.dumps({"foto":photo_id,"post":external}), externo=external)
        return
    if phase == "reconciliar":
        if row[0] != "Publicación en curso":
            raise ValueError("La reconciliación requiere una reserva abierta")
        matches = {}
        for edge in ("posts", "scheduled_posts"):
            fields = "id,message,from,attachments{target},is_published"
            url = f"https://graph.facebook.com/{API}/{page}/{edge}?" + urllib.parse.urlencode({"fields":fields,"limit":100})
            while url:
                if urllib.parse.urlsplit(url).hostname != "graph.facebook.com":
                    raise ValueError("Paginación fuera del origen de Meta")
                results = http_json(urllib.request.Request(url,headers={"Authorization":"Bearer "+token}),token)
                for item in results["data"]:
                    if item.get("message")==message and item.get("from",{}).get("id")==page:
                        matches[item["id"]]=item
                url = results.get("paging",{}).get("next")
        if len(matches)!=1:
            raise ValueError(f"Coincidencias exactas: {len(matches)}. Se conserva la reserva.")
        external,item=next(iter(matches.items()))
        if not re.fullmatch(re.escape(page)+r"_\d+",external) or item.get("is_published") is not True:
            raise ValueError("Confirmación externa pendiente. No reenviar.")
        attempt=db.execute("SELECT foto FROM envios WHERE expediente=? AND canal=?",key).fetchone() if db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='envios'").fetchone() else None
        targets={v.get("target",{}).get("id") for v in item.get("attachments",{}).get("data",[])}
        if not attempt or not attempt[0] or attempt[0] not in targets:
            raise ValueError("Falta concordancia con la imagen enviada. Se conserva la reserva.")
        step("Publicada",json.dumps({"reconciliado":external,"foto":attempt[0]}),externo=external)
        row=("Publicada",revision,external)
    scheduled = phase == "confirmar-cita"
    if scheduled:
        cita = db.execute("SELECT externo FROM citas WHERE expediente=?", (folder.name,)).fetchone()
        if not cita or row[0] != "Publicación en curso":
            raise ValueError("Cita desconocida o ya confirmada")
        row = (row[0],row[1],cita[0])
    if not scheduled and row[0] != "Publicada":
        raise ValueError("Falta identificador de publicación")
    url = f"https://graph.facebook.com/{API}/{row[2]}?fields=id,message,permalink_url,is_published,from"
    observed = http_json(urllib.request.Request(url, headers={"Authorization":"Bearer "+token}), token)
    if (observed.get("id") != row[2] or observed.get("from",{}).get("id") != page or
        observed.get("message") != message or observed.get("is_published") is not True):
        raise ValueError("Lectura de Meta pendiente de confirmación")
    link = observed["permalink_url"]
    if urllib.parse.urlsplit(link).hostname not in {"facebook.com","www.facebook.com","m.facebook.com"}:
        raise ValueError("Enlace inesperado")
    if scheduled:
        step("Publicada",row[2],externo=row[2])
    step("Verificada", row[2], enlace=link)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("fase", choices=["reservar","enviar","verificar","calendarizar","confirmar-cita","reconciliar"])
    p.add_argument("--expediente", default="ifigenia-1989")
    args = p.parse_args()
    if not re.fullmatch(r"[a-z0-9-]+", args.expediente):
        p.error("Identificador inválido")
    db = abrir(ROOT / "distribucion.sqlite")
    try:
        operar(ROOT / "expedientes" / args.expediente, db, args.fase, os.environ["CLEP_FB_PAGE_ID"],
               os.environ["CLEP_FB_TOKEN"], os.environ["GITHUB_ACTOR"])
    finally:
        db.close()
