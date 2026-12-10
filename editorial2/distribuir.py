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

from control import ROOT, inspeccionar
from registro import abrir, avanzar, registrar

sys.path.insert(0, str(ROOT.parent / "scripts/editorial"))
from programar_facebook import API, http_json, post_form, upload_photo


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
    if phase == "enviar":
        if row[0] != "Publicación en curso":
            raise ValueError("Reserva consumida")
        photo = upload_photo(page, token, "imagen.png", (folder / "imagen.png").read_bytes())
        photo_id = str(photo["id"])
        result = post_form(f"https://graph.facebook.com/{API}/{page}/feed", {
            "message":message, "published":"true", "attached_media[0]":json.dumps({"media_fbid":photo_id}), "access_token":token}, token)
        external = str(result["id"])
        if not re.fullmatch(re.escape(page) + r"_\d+", external):
            raise ValueError("Identificador de publicación ambiguo. Reconciliar.")
        step("Publicada", json.dumps({"foto":photo_id,"post":external}), externo=external)
        return
    if row[0] != "Publicada":
        raise ValueError("Falta identificador de publicación")
    url = f"https://graph.facebook.com/{API}/{row[2]}?fields=id,message,permalink_url,is_published,from"
    observed = http_json(urllib.request.Request(url, headers={"Authorization":"Bearer "+token}), token)
    if (observed.get("id") != row[2] or observed.get("from",{}).get("id") != page or
        observed.get("message") != message or observed.get("is_published") is not True):
        raise ValueError("Lectura de Meta pendiente de confirmación")
    link = observed["permalink_url"]
    if urllib.parse.urlsplit(link).hostname not in {"facebook.com","www.facebook.com","m.facebook.com"}:
        raise ValueError("Enlace inesperado")
    step("Verificada", row[2], enlace=link)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("fase", choices=["reservar","enviar","verificar"])
    args = p.parse_args()
    db = abrir(ROOT / "distribucion.sqlite")
    try:
        operar(ROOT / "expedientes" / "ifigenia-1989", db, args.fase, os.environ["CLEP_FB_PAGE_ID"],
               os.environ["CLEP_FB_TOKEN"], os.environ["GITHUB_ACTOR"])
    finally:
        db.close()
