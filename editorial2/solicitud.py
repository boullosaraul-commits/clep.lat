"""Valida los campos que pasan del panel autenticado al runner."""
import hashlib
import json
import re
import sys
from datetime import datetime
from control import ROOT

if __name__ == "__main__":
    request = json.loads((ROOT / "solicitud-mesa.json").read_text())
    ident = request["id"]
    if not re.fullmatch("[a-z0-9-]{1,100}",ident):
        raise SystemExit("ID inválido")
    manifest = ROOT / "expedientes" / ident / "expediente.json"
    if hashlib.sha256(manifest.read_bytes()).hexdigest()!=request["revision"]:
        raise SystemExit("La solicitud corresponde a una revisión anterior")
    date = request["fecha"]
    if date and (not re.fullmatch(r"[0-9T:+.Z-]{16,40}",date) or not datetime.fromisoformat(date).tzinfo):
        raise SystemExit("Fecha inválida")
    print({"id":ident,"fecha":date}[sys.argv[1]])
