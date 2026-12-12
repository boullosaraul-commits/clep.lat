import sqlite3
import unittest
from registro import abrir, registrar, avanzar


class Distribucion(unittest.TestCase):
    def setUp(self):
        self.db = abrir(":memory:")
        self.addCleanup(self.db.close)
        registrar(self.db, "pieza", "r1", "facebook", "editor")

    def paso(self, estado, **datos):
        avanzar(self.db, "pieza", "r1", "facebook", estado, "editor", "evidencia simulada", **datos)

    def test_confirmacion(self):
        for estado in ("Documentada","En elaboración","Elaborada","Validada","Aprobada","Programada","Publicación en curso"):
            self.paso(estado)
        for estado in ("Publicada", "Programada", "Publicación en curso"):
            with self.assertRaises(ValueError):
                self.paso(estado)
        self.paso("Publicada", externo="simulado")
        self.paso("Verificada", enlace="https://example.org/simulado")
        self.assertEqual(self.db.execute("SELECT count(*) FROM eventos").fetchone()[0], 10)

    def test_reingreso(self):
        with self.assertRaises(sqlite3.IntegrityError):
            registrar(self.db, "pieza", "r1", "facebook", "editor")
        registrar(self.db, "pieza", "r1", "otro", "editor")
