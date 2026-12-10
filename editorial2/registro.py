"""Registro transaccional local. El llamador autenticado proporciona el actor."""
import sqlite3
from datetime import datetime, timezone

TRANSICIONES = {
    "Documentación pendiente": {"Documentada"}, "Documentada": {"En elaboración"},
    "En elaboración": {"Elaborada"}, "Elaborada": {"Validada"},
    "Validada": {"Aprobada"}, "Aprobada": {"Programada"},
    "Programada": {"Publicación en curso"}, "Publicación en curso": {"Publicada"},
    "Publicada": {"Verificada"}, "Verificada": {"Archivada"},
    "Rechazada": {"Archivada"}, "Bloqueada": {"Documentación pendiente"},
    "Archivada": set(),
}


def abrir(path):
    db = sqlite3.connect(path, timeout=30)
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS distribucion (
      expediente TEXT, revision TEXT NOT NULL, canal TEXT, estado TEXT NOT NULL,
      externo TEXT, enlace TEXT, PRIMARY KEY(expediente,canal), UNIQUE(canal,externo));
    CREATE TABLE IF NOT EXISTS eventos (
      id INTEGER PRIMARY KEY, expediente TEXT, canal TEXT, fecha TEXT NOT NULL,
      actor TEXT NOT NULL, estado TEXT NOT NULL, evidencia TEXT NOT NULL,
      FOREIGN KEY(expediente,canal) REFERENCES distribucion(expediente,canal));
    """)
    return db


def registrar(db, expediente, revision, canal, actor):
    if not all((expediente, revision, canal, actor)):
        raise ValueError("Falta identidad")
    with db:
        db.execute("INSERT INTO distribucion VALUES (?,?,?,?,NULL,NULL)",
                   (expediente, revision, canal, "Documentación pendiente"))
        evento(db, expediente, canal, actor, "Documentación pendiente", revision)


def evento(db, expediente, canal, actor, estado, evidencia):
    db.execute("INSERT INTO eventos VALUES(NULL,?,?,?,?,?,?)",
               (expediente, canal, datetime.now(timezone.utc).isoformat(), actor, estado, evidencia))


def avanzar(db, expediente, revision, canal, destino, actor, evidencia, externo=None, enlace=None):
    if not actor.strip() or not evidencia.strip():
        raise ValueError("Se requieren actor y evidencia")
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT estado,revision FROM distribucion WHERE expediente=? AND canal=?",
                         (expediente, canal)).fetchone()
        if not row or row[1] != revision:
            raise ValueError("Revisión desconocida")
        permitidos = TRANSICIONES[row[0]]
        if row[0] in {"Documentación pendiente","Documentada","En elaboración","Elaborada","Validada","Aprobada","Programada"}:
            permitidos = permitidos | {"Bloqueada", "Rechazada"}
        if destino not in permitidos:
            raise ValueError("Transición inválida")
        if destino == "Publicada" and not externo:
            raise ValueError("Falta identificador externo")
        if destino == "Verificada" and not (enlace or "").startswith("https://"):
            raise ValueError("Falta enlace público")
        if externo and destino != "Publicada" or enlace and destino != "Verificada":
            raise ValueError("Confirmación fuera de secuencia")
        db.execute("UPDATE distribucion SET estado=?,externo=coalesce(?,externo),enlace=coalesce(?,enlace) WHERE expediente=? AND canal=?",
                   (destino, externo, enlace, expediente, canal))
        evento(db, expediente, canal, actor, destino, evidencia)
