"""Mesa de edición local para un clon autenticado del repositorio."""
import argparse
import base64
import hashlib
import hmac
import html
import io
import json
import os
import re
import secrets
import sqlite3
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from PIL import Image
from control import ROOT, SERIES, inspeccionar

BRANCH = "editorial/reingenieria-2"
FOLDERS = ROOT / "expedientes"
CSRF = secrets.token_urlsafe(32)
PASSWORD = secrets.token_urlsafe(32)
ESC = html.escape


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True, text=True).stdout.strip()


def save(path, value):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


def campo(name, value="", multi=False):
    if multi:
        return f'<label>{name}<textarea name="{name}" rows="5">{ESC(value)}</textarea></label>'
    return f'<label>{name}<input name="{name}" value="{ESC(value,quote=True)}"></label>'


def operar(form):
    action = form["accion"]
    ident = form.get("id") or "manual-" + uuid.uuid4().hex
    if not re.fullmatch("[a-z0-9-]{1,100}", ident):
        raise ValueError("Identificador inválido")
    if git("branch", "--show-current") != BRANCH:
        raise ValueError("Abra la rama editorial del piloto")
    if git("status","--porcelain","--untracked-files=no"):
        raise ValueError("Hay cambios locales pendientes de conservar")
    git("pull", "--ff-only", "origin", BRANCH)
    folder = FOLDERS / ident
    path = folder / "expediente.json"
    record = json.loads(path.read_text()) if path.exists() else {}
    if record and form.get("revision") != hashlib.sha256(path.read_bytes()).hexdigest():
        raise ValueError("La revisión cambió. Recargue antes de editar.")
    state_db = ROOT / "distribucion.sqlite"
    if state_db.exists():
        with sqlite3.connect(f"file:{state_db}?mode=ro", uri=True) as db:
            if db.execute("SELECT 1 FROM distribucion WHERE expediente=?", (ident,)).fetchone():
                raise ValueError("El expediente ya tiene una reserva. Consulte el registro.")
    actor = git("config","user.name")
    if not actor:
        raise ValueError("Configure la identidad de Git del editor")
    if action == "guardar":
        fields = ["título","autoría","año","fuente","localizador","síntesis","texto","derechos"]
        values = {k:form[k].strip() for k in fields}
        if not all(values.values()) or urlsplit(values["fuente"]).scheme != "https":
            raise ValueError("Complete la documentación y proporcione una fuente HTTPS")
        if form["serie"] not in SERIES:
            raise ValueError("Serie desconocida")
        image = form.get("png","")
        if image:
            data = base64.b64decode(image, validate=True)
            with Image.open(io.BytesIO(data)) as im:
                if im.format != "PNG" or im.width != im.height or not 320 <= im.width <= 3000:
                    raise ValueError("La imagen debe ser un PNG cuadrado")
                im.verify()
        elif not (folder/"imagen.png").is_file():
            raise ValueError("Adjunte la imagen final")
        folder.mkdir(exist_ok=True)
        if image:
            (folder/"imagen.png").write_bytes(data)
        save(folder/"origen.json", values)
        (folder/"editorial_text.txt").write_text(values["texto"])
        (folder/"summary_es.txt").write_text(values["síntesis"])
        hashes = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir() if p.name != path.name}
        record = dict(id=ident, version=record.get("version",0)+1, obra=values["título"],edicion=values["fuente"],
                      serie=form["serie"],via="manual",canales=["facebook"],estado="Elaborada",archivos=hashes,
                      evidencia=[dict(url=values["fuente"],localizador=values["localizador"])],bloqueos=[],intentos=[],publicaciones=[])
    elif action == "aprobar":
        if not record or inspeccionar(folder)[1] or record["estado"]!="Elaborada":
            raise ValueError("Se requiere una revisión elaborada e íntegra")
        source=json.loads((folder/"origen.json").read_text())
        record.update(estado="Aprobada",aprobacion=dict(actor=actor,fecha=datetime.now(timezone.utc).isoformat(),
                      derechos=source["derechos"],archivos=record["archivos"]))
    elif action in {"publicar","programar"}:
        if not record or record["estado"]!="Aprobada" or inspeccionar(folder)[1]:
            raise ValueError("Se requiere la aprobación de la revisión exacta")
        when = form.get("fecha","").strip() if action=="programar" else ""
        if when:
            date=datetime.fromisoformat(when)
            if date.tzinfo is None or date<=datetime.now(timezone.utc):
                raise ValueError("Indique una fecha futura con zona horaria")
        if action=="programar" and not when:
            raise ValueError("Indique la fecha de programación")
        save(ROOT/"solicitud-mesa.json",dict(id=ident,revision=form["revision"],fecha=when,actor=actor,solicitud=uuid.uuid4().hex))
    else:
        raise ValueError("Acción desconocida")
    target=ROOT/"solicitud-mesa.json" if action in {"publicar","programar"} else folder
    if target==folder:
        save(path,record)
    git("add","--",str(target))
    git("commit","-m",f"editorial: {action} {ident}","--",str(target))
    git("push","origin",BRANCH)
    return ident


class Mesa(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def reply(self, code, body, mime="text/html; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type",mime)
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.end_headers()
        self.wfile.write(body if isinstance(body,bytes) else body.encode())

    def auth(self):
        host=f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host")!=host:
            self.reply(403,"Origen inválido")
            return False
        expected="Basic "+base64.b64encode(("editor:"+PASSWORD).encode()).decode()
        if hmac.compare_digest(self.headers.get("Authorization",""),expected):
            return True
        self.send_response(401)
        self.send_header("WWW-Authenticate",'Basic realm="CLEP"')
        self.end_headers()
        return False

    def do_GET(self):
        if not self.auth():return
        parsed=urlsplit(self.path)
        ident=parse_qs(parsed.query).get("id",[""])[0]
        if ident and not re.fullmatch("[a-z0-9-]{1,100}",ident):
            return self.reply(400,"ID inválido")
        folder=FOLDERS/ident
        if parsed.path=="/imagen":
            if not ident or not (folder/"imagen.png").exists():return self.reply(404,"Sin imagen")
            return self.reply(200,(folder/"imagen.png").read_bytes(),"image/png")
        if parsed.path!="/":return self.reply(404,"")
        record={}; source={}; text=""; summary=""; rev=""
        if ident and (folder/"expediente.json").exists():
            record,problems=inspeccionar(folder)
            rev=hashlib.sha256((folder/"expediente.json").read_bytes()).hexdigest()
            source=json.loads((folder/"origen.json").read_text())
            text=(folder/"editorial_text.txt").read_text()
            summary=(folder/"summary_es.txt").read_text()
        nav=" · ".join(f'<a href="/?id={p.parent.name}">{ESC(p.parent.name)}</a>' for p in sorted(FOLDERS.glob("*/expediente.json")))
        controls=campo("título",source.get("título",source.get("title","")))+campo("autoría",source.get("autoría",source.get("authors","")))+campo("año",source.get("año",source.get("publication_year","")))+campo("fuente",source.get("fuente",record.get("edicion","")))+campo("localizador",source.get("localizador",""))+campo("derechos",source.get("derechos",""))+campo("síntesis",summary,True)+campo("texto",text,True)
        receipt=""
        if (ROOT/"resultado-facebook.json").exists():
            receipt=ESC((ROOT/"resultado-facebook.json").read_text())
        options="".join(f'<option {"selected" if s==record.get("serie") else ""}>{s}</option>' for s in sorted(SERIES))
        self.reply(200,f'''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Mesa editorial CLEP</title>
<style>body{{max-width:54rem;margin:auto;padding:1rem;background:#f8f5eb;color:#173e36;font:17px/1.45 system-ui}}input,textarea,select{{box-sizing:border-box;width:100%;padding:.5rem}}label{{display:block;margin:.7rem 0}}button{{padding:.7rem;margin:.2rem}}pre{{white-space:pre-wrap;overflow-wrap:anywhere}}</style>
<h1>Mesa editorial CLEP</h1><nav><a href="/">Incorporar obra</a> · {nav}</nav><h2>{ESC(ident or 'Nueva obra')}</h2><p>{ESC(record.get('estado',''))} {ESC(str(record.get('bloqueos','')))}</p>
{('<img width="280" alt="Composición" src="/imagen?id='+ident+'">') if ident else ''}
<form id="f" method="post"><input type="hidden" name="csrf" value="{CSRF}"><input type="hidden" name="id" value="{ident}"><input type="hidden" name="revision" value="{rev}">{controls}
<label>Serie<select name="serie">{options}</select></label><label>Imagen PNG<input id="file" type="file" accept="image/png"></label><input type="hidden" name="png" id="png">
<label>Fecha de programación con zona horaria<input name="fecha" placeholder="2026-12-11T13:00:00-06:00"></label>
<button name="accion" value="guardar">Guardar corrección</button><button name="accion" value="aprobar">Aprobar revisión</button><button name="accion" value="programar">Programar</button><button name="accion" value="publicar">Publicar</button></form>
<h2>Registro de Facebook</h2><pre>{receipt}</pre><script>file.onchange=()=>{{let r=new FileReader();r.onload=()=>png.value=r.result.split(',')[1];r.readAsDataURL(file.files[0])}}</script></html>''')

    def do_POST(self):
        if not self.auth():return
        if self.headers.get("Origin")!=f"http://127.0.0.1:{self.server.server_port}":
            return self.reply(403,"Origen inválido")
        count=int(self.headers.get("Content-Length",0))
        if not 0<count<12_000_000:return self.reply(413,"Tamaño inválido")
        fields={k:v[0] for k,v in parse_qs(self.rfile.read(count).decode(),keep_blank_values=True).items()}
        if not hmac.compare_digest(fields.get("csrf",""),CSRF):return self.reply(403,"Sesión inválida")
        try:ident=operar(fields)
        except (ValueError,KeyError,OSError,subprocess.SubprocessError) as exc:
            return self.reply(409,ESC(str(exc)))
        self.send_response(303);self.send_header("Location","/?id="+ident);self.end_headers()


if __name__=="__main__":
    server=HTTPServer(("127.0.0.1",0),Mesa)
    print(f"http://127.0.0.1:{server.server_port} · usuario editor · contraseña de sesión {PASSWORD}",flush=True)
    server.serve_forever()
