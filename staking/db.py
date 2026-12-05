"""Base de datos SQLite: esquema y conexión."""
from __future__ import annotations

import sqlite3
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id          INTEGER PRIMARY KEY,
    email       TEXT NOT NULL UNIQUE COLLATE NOCASE,
    nombre      TEXT NOT NULL,
    clave_hash  TEXT NOT NULL,
    rol         TEXT NOT NULL CHECK (rol IN ('admin', 'jugador', 'inversor')),
    activo      INTEGER NOT NULL DEFAULT 1,
    creado      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Perfil público de cada jugador. Solo los verificados por el administrador pueden publicar ofertas.
CREATE TABLE IF NOT EXISTS jugadores (
    usuario_id  INTEGER PRIMARY KEY REFERENCES usuarios(id),
    apodo       TEXT NOT NULL,
    pais        TEXT NOT NULL DEFAULT '',
    bio         TEXT NOT NULL DEFAULT '',
    enlace      TEXT NOT NULL DEFAULT '',   -- p. ej. su perfil en The Hendon Mob
    verificado  INTEGER NOT NULL DEFAULT 0
);

-- Una oferta = un torneo en el que el jugador vende un porcentaje de su acción.
-- Estados: abierta → en_juego → reportada → liquidada   (o abierta → cancelada)
CREATE TABLE IF NOT EXISTS ofertas (
    id          INTEGER PRIMARY KEY,
    jugador_id  INTEGER NOT NULL REFERENCES usuarios(id),
    torneo      TEXT NOT NULL,
    lugar       TEXT NOT NULL DEFAULT '',
    fecha       TEXT NOT NULL,
    buyin       INTEGER NOT NULL CHECK (buyin > 0),
    porcentaje  INTEGER NOT NULL CHECK (porcentaje BETWEEN 1 AND 100),
    markup      INTEGER NOT NULL CHECK (markup BETWEEN 100 AND 200),  -- en centésimas: 120 = 1,20
    estado      TEXT NOT NULL DEFAULT 'abierta'
                CHECK (estado IN ('abierta', 'en_juego', 'reportada', 'liquidada', 'cancelada')),
    premio      INTEGER,
    prueba      TEXT NOT NULL DEFAULT '',
    nota_admin  TEXT NOT NULL DEFAULT '',
    creado      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS compras (
    id          INTEGER PRIMARY KEY,
    oferta_id   INTEGER NOT NULL REFERENCES ofertas(id),
    inversor_id INTEGER NOT NULL REFERENCES usuarios(id),
    porcentaje  INTEGER NOT NULL CHECK (porcentaje > 0),
    costo       INTEGER NOT NULL CHECK (costo >= 0),
    creado      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Libro contable de créditos (doble entrada). Cada transacción tiene asientos que suman cero.
-- Cuentas: 'u:<id>' (saldo de un usuario), 'custodia:<oferta>' (dinero retenido de una oferta)
-- y 'caja' (créditos emitidos contra dinero real recibido por el administrador).
CREATE TABLE IF NOT EXISTS transacciones (
    id          INTEGER PRIMARY KEY,
    tipo        TEXT NOT NULL,
    descripcion TEXT NOT NULL,
    oferta_id   INTEGER REFERENCES ofertas(id),
    creado_por  INTEGER REFERENCES usuarios(id),
    creado      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS asientos (
    id             INTEGER PRIMARY KEY,
    transaccion_id INTEGER NOT NULL REFERENCES transacciones(id),
    cuenta         TEXT NOT NULL,
    monto          INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS asientos_cuenta ON asientos(cuenta);

-- El libro es inalterable: nada se edita ni se borra; los errores se corrigen con otra transacción.
CREATE TRIGGER IF NOT EXISTS asientos_sin_editar BEFORE UPDATE ON asientos
BEGIN SELECT RAISE(ABORT, 'El libro de créditos no se puede modificar'); END;
CREATE TRIGGER IF NOT EXISTS asientos_sin_borrar BEFORE DELETE ON asientos
BEGIN SELECT RAISE(ABORT, 'El libro de créditos no se puede modificar'); END;
CREATE TRIGGER IF NOT EXISTS transacciones_sin_editar BEFORE UPDATE ON transacciones
BEGIN SELECT RAISE(ABORT, 'El libro de créditos no se puede modificar'); END;
CREATE TRIGGER IF NOT EXISTS transacciones_sin_borrar BEFORE DELETE ON transacciones
BEGIN SELECT RAISE(ABORT, 'El libro de créditos no se puede modificar'); END;
"""


def conectar(ruta: str | Path, crear: bool = True) -> sqlite3.Connection:
    """Abre la base (la crea si no existe). Modo autocommit: las transacciones se abren a mano."""
    if str(ruta) != ":memory:":
        Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ruta, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA busy_timeout = 5000")
    if crear:
        if str(ruta) != ":memory:":
            con.execute("PRAGMA journal_mode = WAL")  # lectores y escritor sin bloquearse
        con.executescript(ESQUEMA)
    return con
