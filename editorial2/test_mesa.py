import base64
import json
import os
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

import mesa


class MesaOperativa(unittest.TestCase):
    def test_autenticacion_y_origen(self):
        server=mesa.HTTPServer(("127.0.0.1",0),mesa.Mesa)
        th=threading.Thread(target=server.serve_forever,daemon=True)
        th.start()
        try:
            url=f"http://127.0.0.1:{server.server_port}/"
            with self.assertRaises(urllib.error.HTTPError) as failure:
                urllib.request.urlopen(url)
            self.assertEqual(failure.exception.code,401)
            auth="Basic "+base64.b64encode(("editor:"+mesa.PASSWORD).encode()).decode()
            headers={"Authorization":auth}
            with urllib.request.urlopen(urllib.request.Request(url,headers=headers)) as page:
                self.assertIn(b"Incorporar obra",page.read())
            with self.assertRaises(urllib.error.HTTPError) as failure:
                urllib.request.urlopen(urllib.request.Request(url,data=b"accion=aprobar",headers=headers))
            self.assertEqual(failure.exception.code,403)
        finally:
            server.shutdown();th.join();server.server_close()

    def test_guardar_aprobar_y_programar_en_clon(self):
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            remote=Path(tmp)/"bare"; clone=Path(tmp)/"clone"
            def git(*args,cwd=None):
                subprocess.run(["git",*args],cwd=cwd,check=True,capture_output=True)
            git("init","--bare",str(remote));git("clone",str(remote),str(clone))
            git("switch","-c",mesa.BRANCH,cwd=clone);git("config","user.name","Editor de prueba",cwd=clone)
            git("config","user.email","test@example.org",cwd=clone)
            root=clone/"editorial2";folders=root/"expedientes";folders.mkdir(parents=True)
            (root/"README").write_text("Prueba");git("add",".",cwd=clone)
            git("commit","-m","base",cwd=clone);git("push","origin",mesa.BRANCH,cwd=clone)
            png=(mesa.ROOT/"expedientes/ifigenia-1989/imagen.png").read_bytes()
            form=dict(accion="guardar",id="",serie="Recomendaciones CLEP",png=base64.b64encode(png).decode(),
                      título="Obra de prueba",autoría="Autora",año="2026",fuente="https://example.org",
                      localizador="p. 1",síntesis="Síntesis de prueba",texto="Texto de prueba",derechos="Propia")
            with patch.object(mesa,"ROOT",root),patch.object(mesa,"FOLDERS",folders):
                ident=mesa.operar(form);manifest=folders/ident/"expediente.json"
                rev=lambda:hashlib.sha256(manifest.read_bytes()).hexdigest()
                mesa.operar(dict(accion="aprobar",id=ident,revision=rev()))
                self.assertEqual(json.loads(manifest.read_text())["estado"],"Aprobada")
                mesa.operar(dict(accion="programar",id=ident,revision=rev(),fecha="2099-01-01T13:00:00-06:00"))
                self.assertEqual(json.loads((root/"solicitud-mesa.json").read_text())["id"],ident)
