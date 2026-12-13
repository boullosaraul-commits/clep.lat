import sqlite3
import unittest
from unittest.mock import patch
from distribuir import operar
from control import ROOT
from registro import abrir


class Entrega(unittest.TestCase):
    def setUp(self):
        self.folder=ROOT/"expedientes"/"ifigenia-1989"
        self.db=abrir(":memory:")
        self.addCleanup(self.db.close)
        self.phase("reservar")

    def phase(self,value):
        operar(self.folder,self.db,value,"12","simulado","test")

    def test_ambigua_sin_segundo_post(self):
        with patch("distribuir.upload_photo",return_value={"id":"34"}) as photo, patch("distribuir.post_form",side_effect=TimeoutError) as post:
            with self.assertRaises(TimeoutError):self.phase("enviar")
            with self.assertRaises(sqlite3.IntegrityError):self.phase("enviar")
            self.assertEqual(photo.call_count,1)
            self.assertEqual(post.call_count,1)
        self.assertEqual(self.db.execute("select estado,externo from distribucion").fetchone(),("Publicación en curso",None))

    def test_cita_no_confirma_publicacion(self):
        with patch("distribuir.upload_photo",return_value={"id":"34"}), patch("distribuir.schedule_feed",return_value={"id":"12_56"}):
            self.phase("calendarizar")
        self.assertEqual(self.db.execute("select externo from distribucion").fetchone()[0],None)
        with patch("distribuir.http_json",return_value={"id":"12_56","is_published":False}):
            with self.assertRaises(ValueError):self.phase("confirmar-cita")
        self.assertEqual(self.db.execute("select estado from distribucion").fetchone()[0],"Publicación en curso")
