"""Reglas del negocio. Todas las funciones reciben una conexión y lanzan ErrorNegocio con un
mensaje para el usuario cuando algo no se puede hacer."""
from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from datetime import date

from werkzeug.security import check_password_hash, generate_password_hash

ROLES = ("admin", "jugador", "inversor")
CAJA = "caja"
MARKUP_MAX = 2.0


class ErrorNegocio(Exception):
    pass


def cuenta_usuario(usuario_id: int) -> str:
    return f"u:{usuario_id}"


def cuenta_custodia(oferta_id: int) -> str:
    return f"custodia:{oferta_id}"


@contextmanager
def transaccion(con: sqlite3.Connection):
    """Bloquea la base para escribir: evita, por ejemplo, vender más del 100 % a la vez."""
    if con.in_transaction:
        yield
        return
    con.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        con.execute("ROLLBACK")
        raise
    con.execute("COMMIT")


def entero(valor, campo: str, minimo: int = 1, maximo: int | None = None) -> int:
    texto = str(valor).strip().replace(".", "").replace(",", "") if valor is not None else ""
    if not texto.lstrip("-").isdigit():
        raise ErrorNegocio(f"{campo}: escribe un número entero.")
    n = int(texto)
    if n < minimo or (maximo is not None and n > maximo):
        rango = f"entre {minimo} y {maximo}" if maximo is not None else f"de al menos {minimo}"
        raise ErrorNegocio(f"{campo}: debe ser {rango}.")
    return n


def markup_a_centesimas(valor) -> int:
    texto = str(valor or "").strip().replace(",", ".")
    try:
        m = float(texto)
    except ValueError:
        raise ErrorNegocio("Markup: escribe un número como 1 o 1,2.") from None
    if not 1.0 <= m <= MARKUP_MAX:
        raise ErrorNegocio(f"Markup: debe estar entre 1 y {MARKUP_MAX:g}.".replace(".", ","))
    return round(m * 100)


def precio(buyin: int, markup: int, porcentaje: int) -> int:
    """Créditos que cuesta comprar `porcentaje` % (redondeado al entero más cercano)."""
    return (buyin * markup * porcentaje + 5000) // 10000


# ---------------------------------------------------------------- libro de créditos

def saldo(con, cuenta: str) -> int:
    return con.execute("SELECT COALESCE(SUM(monto), 0) FROM asientos WHERE cuenta = ?", (cuenta,)).fetchone()[0]


def _asentar(con, tipo: str, descripcion: str, movimientos, creado_por, oferta_id=None) -> int:
    movimientos = [(c, m) for c, m in movimientos if m]
    if sum(m for _, m in movimientos) != 0:
        raise ValueError("Una transacción debe sumar cero")
    cur = con.execute(
        "INSERT INTO transacciones (tipo, descripcion, oferta_id, creado_por) VALUES (?, ?, ?, ?)",
        (tipo, descripcion, oferta_id, creado_por))
    con.executemany("INSERT INTO asientos (transaccion_id, cuenta, monto) VALUES (?, ?, ?)",
                    [(cur.lastrowid, c, m) for c, m in movimientos])
    return cur.lastrowid


def movimientos(con, cuenta: str | None = None, limite: int = 200):
    """Últimos movimientos de una cuenta (o de todo el libro)."""
    filtro, args = ("WHERE a.cuenta = ?", [cuenta]) if cuenta else ("", [])
    return con.execute(f"""
        SELECT t.id, t.creado, t.tipo, t.descripcion, t.oferta_id, a.cuenta, a.monto,
               u.nombre AS autor
        FROM asientos a JOIN transacciones t ON t.id = a.transaccion_id
        LEFT JOIN usuarios u ON u.id = t.creado_por
        {filtro} ORDER BY t.id DESC, a.id LIMIT ?""", [*args, limite]).fetchall()


# ---------------------------------------------------------------- usuarios

def crear_usuario(con, email: str, nombre: str, clave: str, rol: str) -> int:
    email, nombre = (email or "").strip().lower(), (nombre or "").strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ErrorNegocio("Escribe un correo válido.")
    if len(nombre) < 2:
        raise ErrorNegocio("Escribe tu nombre.")
    if len(clave or "") < 6:
        raise ErrorNegocio("La contraseña debe tener al menos 6 caracteres.")
    if rol not in ROLES:
        raise ErrorNegocio("Rol no válido.")
    with transaccion(con):
        try:
            cur = con.execute("INSERT INTO usuarios (email, nombre, clave_hash, rol) VALUES (?, ?, ?, ?)",
                              (email, nombre, generate_password_hash(clave), rol))
        except sqlite3.IntegrityError:
            raise ErrorNegocio("Ya existe una cuenta con ese correo.") from None
        if rol == "jugador":
            con.execute("INSERT INTO jugadores (usuario_id, apodo) VALUES (?, ?)", (cur.lastrowid, nombre))
    return cur.lastrowid


def autenticar(con, email: str, clave: str):
    u = con.execute("SELECT * FROM usuarios WHERE email = ?", ((email or "").strip().lower(),)).fetchone()
    if u and u["activo"] and check_password_hash(u["clave_hash"], clave or ""):
        return u
    return None


def usuario(con, usuario_id: int):
    return con.execute("SELECT * FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()


def _usuario_activo(con, usuario_id: int):
    u = usuario(con, usuario_id)
    if not u or not u["activo"]:
        raise ErrorNegocio("El usuario no existe o está inactivo.")
    return u


def jugador(con, usuario_id: int):
    return con.execute("""SELECT j.*, u.nombre, u.email, u.activo FROM jugadores j
                          JOIN usuarios u ON u.id = j.usuario_id WHERE j.usuario_id = ?""",
                       (usuario_id,)).fetchone()


def actualizar_perfil(con, usuario_id: int, apodo: str, pais: str, bio: str, enlace: str) -> None:
    apodo = (apodo or "").strip()
    if len(apodo) < 2:
        raise ErrorNegocio("Escribe tu apodo de jugador.")
    enlace = (enlace or "").strip()
    if enlace and not enlace.startswith(("http://", "https://")):
        raise ErrorNegocio("El enlace debe empezar por https://")
    con.execute("UPDATE jugadores SET apodo = ?, pais = ?, bio = ?, enlace = ? WHERE usuario_id = ?",
                (apodo[:60], (pais or "").strip()[:60], (bio or "").strip()[:1000], enlace[:300], usuario_id))


def verificar_jugador(con, usuario_id: int, verificado: bool) -> None:
    if not jugador(con, usuario_id):
        raise ErrorNegocio("Ese usuario no es jugador.")
    con.execute("UPDATE jugadores SET verificado = ? WHERE usuario_id = ?", (int(verificado), usuario_id))


def activar_usuario(con, usuario_id: int, activo: bool) -> None:
    con.execute("UPDATE usuarios SET activo = ? WHERE id = ? AND rol != 'admin'", (int(activo), usuario_id))


# ---------------------------------------------------------------- créditos (solo administrador)

def cargar_creditos(con, admin_id: int, usuario_id: int, monto, nota: str = "") -> None:
    """El usuario le pagó al administrador por fuera de la app; se le cargan créditos."""
    monto = entero(monto, "Monto")
    with transaccion(con):
        _usuario_activo(con, usuario_id)
        _asentar(con, "carga", (nota or "").strip() or "Carga de créditos",
                 [(CAJA, -monto), (cuenta_usuario(usuario_id), monto)], admin_id)


def retirar_creditos(con, admin_id: int, usuario_id: int, monto, nota: str = "") -> None:
    """El administrador le paga al usuario por fuera de la app; se le descuentan créditos."""
    monto = entero(monto, "Monto")
    with transaccion(con):
        usuario_id = _usuario_activo(con, usuario_id)["id"]
        disponible = saldo(con, cuenta_usuario(usuario_id))
        if monto > disponible:
            raise ErrorNegocio(f"El usuario solo tiene {disponible:,} créditos.".replace(",", "."))
        _asentar(con, "retiro", (nota or "").strip() or "Retiro de créditos",
                 [(cuenta_usuario(usuario_id), -monto), (CAJA, monto)], admin_id)


# ---------------------------------------------------------------- ofertas

def oferta(con, oferta_id: int):
    return con.execute("""
        SELECT o.*, j.apodo, j.verificado,
               COALESCE((SELECT SUM(porcentaje) FROM compras c WHERE c.oferta_id = o.id), 0) AS vendido
        FROM ofertas o JOIN jugadores j ON j.usuario_id = o.jugador_id WHERE o.id = ?""",
                       (oferta_id,)).fetchone()


def ofertas(con, estado: str | None = None, jugador_id: int | None = None):
    condiciones, args = [], []
    if estado:
        condiciones.append("o.estado = ?")
        args.append(estado)
    if jugador_id:
        condiciones.append("o.jugador_id = ?")
        args.append(jugador_id)
    where = "WHERE " + " AND ".join(condiciones) if condiciones else ""
    return con.execute(f"""
        SELECT o.*, j.apodo, j.verificado,
               COALESCE((SELECT SUM(porcentaje) FROM compras c WHERE c.oferta_id = o.id), 0) AS vendido
        FROM ofertas o JOIN jugadores j ON j.usuario_id = o.jugador_id
        {where} ORDER BY o.fecha, o.id""", args).fetchall()


def crear_oferta(con, jugador_id: int, torneo: str, lugar: str, fecha: str, buyin, porcentaje, markup) -> int:
    j = jugador(con, jugador_id)
    if not j or not j["activo"]:
        raise ErrorNegocio("Solo los jugadores pueden publicar ofertas.")
    if not j["verificado"]:
        raise ErrorNegocio("Tu perfil aún no está verificado por el administrador.")
    torneo = (torneo or "").strip()
    if len(torneo) < 3:
        raise ErrorNegocio("Escribe el nombre del torneo.")
    try:
        dia = date.fromisoformat((fecha or "").strip())
    except ValueError:
        raise ErrorNegocio("Escribe la fecha del torneo.") from None
    if dia < date.today():
        raise ErrorNegocio("La fecha del torneo ya pasó.")
    buyin = entero(buyin, "Buy-in")
    porcentaje = entero(porcentaje, "Porcentaje a la venta", 1, 100)
    markup = markup_a_centesimas(markup)
    cur = con.execute("""INSERT INTO ofertas (jugador_id, torneo, lugar, fecha, buyin, porcentaje, markup)
                         VALUES (?, ?, ?, ?, ?, ?, ?)""",
                      (jugador_id, torneo[:120], (lugar or "").strip()[:120], dia.isoformat(),
                       buyin, porcentaje, markup))
    return cur.lastrowid


def _oferta_en(con, oferta_id: int, *estados: str):
    o = oferta(con, oferta_id)
    if not o:
        raise ErrorNegocio("La oferta no existe.")
    if o["estado"] not in estados:
        raise ErrorNegocio(f"La oferta está «{o['estado'].replace('_', ' ')}»; no se puede hacer eso ahora.")
    return o


def comprar(con, comprador_id: int, oferta_id: int, porcentaje) -> int:
    """Compra un porcentaje: los créditos quedan en custodia hasta que empiece el torneo."""
    porcentaje = entero(porcentaje, "Porcentaje")
    with transaccion(con):
        o = _oferta_en(con, oferta_id, "abierta")
        u = _usuario_activo(con, comprador_id)
        if u["rol"] == "admin":
            raise ErrorNegocio("El administrador no puede comprar acciones.")
        if o["jugador_id"] == comprador_id:
            raise ErrorNegocio("No puedes comprar tu propia acción.")
        disponible = o["porcentaje"] - o["vendido"]
        if porcentaje > disponible:
            raise ErrorNegocio(f"Solo queda {disponible} % disponible.")
        costo = precio(o["buyin"], o["markup"], porcentaje)
        tiene = saldo(con, cuenta_usuario(comprador_id))
        if costo > tiene:
            raise ErrorNegocio(f"Cuesta {costo:,} créditos y tienes {tiene:,}.".replace(",", "."))
        cur = con.execute("INSERT INTO compras (oferta_id, inversor_id, porcentaje, costo) VALUES (?, ?, ?, ?)",
                          (oferta_id, comprador_id, porcentaje, costo))
        _asentar(con, "compra", f"Compra de {porcentaje} % de {o['apodo']} en {o['torneo']}",
                 [(cuenta_usuario(comprador_id), -costo), (cuenta_custodia(oferta_id), costo)],
                 comprador_id, oferta_id)
    return cur.lastrowid


def compras_de_oferta(con, oferta_id: int):
    return con.execute("""SELECT c.*, u.nombre FROM compras c JOIN usuarios u ON u.id = c.inversor_id
                          WHERE c.oferta_id = ? ORDER BY c.id""", (oferta_id,)).fetchall()


def inversiones_de(con, usuario_id: int):
    """Resumen por oferta de lo que ha comprado un usuario, con lo que cobró."""
    return con.execute("""
        SELECT o.id, o.torneo, o.fecha, o.estado, o.premio, j.apodo,
               SUM(c.porcentaje) AS porcentaje, SUM(c.costo) AS costo
        FROM compras c JOIN ofertas o ON o.id = c.oferta_id JOIN jugadores j ON j.usuario_id = o.jugador_id
        WHERE c.inversor_id = ? GROUP BY o.id ORDER BY o.fecha DESC, o.id DESC""", (usuario_id,)).fetchall()


def iniciar_torneo(con, admin_id: int, oferta_id: int) -> int:
    """Cierra la venta y entrega al jugador los créditos en custodia (para pagar su buy-in)."""
    with transaccion(con):
        o = _oferta_en(con, oferta_id, "abierta")
        monto = saldo(con, cuenta_custodia(oferta_id))
        if monto:
                _asentar(con, "entrega", f"Venta de {o['vendido']} % en {o['torneo']}",
                     [(cuenta_custodia(oferta_id), -monto), (cuenta_usuario(o["jugador_id"]), monto)],
                     admin_id, oferta_id)
        con.execute("UPDATE ofertas SET estado = 'en_juego' WHERE id = ?", (oferta_id,))
    return monto


def cancelar_oferta(con, actor_id: int, oferta_id: int) -> None:
    """Cancela una oferta abierta y devuelve los créditos a cada comprador."""
    with transaccion(con):
        o = _oferta_en(con, oferta_id, "abierta")
        actor = _usuario_activo(con, actor_id)
        if actor["rol"] != "admin" and actor_id != o["jugador_id"]:
            raise ErrorNegocio("No puedes cancelar esta oferta.")
        devoluciones = [(cuenta_usuario(c["inversor_id"]), c["costo"]) for c in compras_de_oferta(con, oferta_id)]
        total = sum(m for _, m in devoluciones)
        if total:
            _asentar(con, "devolucion", f"Oferta cancelada: {o['torneo']}",
                     [(cuenta_custodia(oferta_id), -total), *devoluciones], actor_id, oferta_id)
        con.execute("UPDATE ofertas SET estado = 'cancelada' WHERE id = ?", (oferta_id,))


def reportar_resultado(con, jugador_id: int, oferta_id: int, premio, prueba: str) -> None:
    premio = entero(premio, "Premio", minimo=0)
    prueba = (prueba or "").strip()
    with transaccion(con):
        o = _oferta_en(con, oferta_id, "en_juego")
        if o["jugador_id"] != jugador_id:
            raise ErrorNegocio("Esta oferta no es tuya.")
        if premio > 0 and len(prueba) < 5:
            raise ErrorNegocio("Agrega una prueba del premio (enlace a la foto o a los resultados oficiales).")
        con.execute("UPDATE ofertas SET estado = 'reportada', premio = ?, prueba = ?, nota_admin = '' WHERE id = ?",
                    (premio, prueba[:1000], oferta_id))


def reparto(con, oferta_id: int) -> list[tuple[int, str, int, int]]:
    """(inversor_id, nombre, porcentaje, créditos que le tocan) según el premio reportado."""
    o = oferta(con, oferta_id)
    premio = o["premio"] or 0
    filas = con.execute("""SELECT c.inversor_id, u.nombre, SUM(c.porcentaje) AS pct FROM compras c
                           JOIN usuarios u ON u.id = c.inversor_id WHERE c.oferta_id = ?
                           GROUP BY c.inversor_id ORDER BY c.inversor_id""", (oferta_id,)).fetchall()
    return [(f["inversor_id"], f["nombre"], f["pct"], premio * f["pct"] // 100) for f in filas]


def aprobar_resultado(con, admin_id: int, oferta_id: int) -> int:
    """Valida el premio y reparte a cada inversionista su parte desde el saldo del jugador.
    Antes, el administrador debe cargarle al jugador el premio que este le entregó."""
    with transaccion(con):
        o = _oferta_en(con, oferta_id, "reportada")
        pagos = reparto(con, oferta_id)
        total = sum(p for *_, p in pagos)
        tiene = saldo(con, cuenta_usuario(o["jugador_id"]))
        if total > tiene:
            raise ErrorNegocio(
                f"Hay que repartir {total:,} créditos y el jugador solo tiene {tiene:,}. "
                f"Cuando te entregue el premio, cárgale los créditos y vuelve a aprobar.".replace(",", "."))
        if total:
            _asentar(con, "premio", f"Premio de {o['apodo']} en {o['torneo']}",
                     [(cuenta_usuario(o["jugador_id"]), -total),
                      *[(cuenta_usuario(inv), pago) for inv, _, _, pago in pagos]], admin_id, oferta_id)
        con.execute("UPDATE ofertas SET estado = 'liquidada' WHERE id = ?", (oferta_id,))
    return total


def rechazar_resultado(con, admin_id: int, oferta_id: int, motivo: str) -> None:
    motivo = (motivo or "").strip()
    if len(motivo) < 3:
        raise ErrorNegocio("Explica al jugador por qué se rechaza.")
    with transaccion(con):
        _oferta_en(con, oferta_id, "reportada")
        con.execute("UPDATE ofertas SET estado = 'en_juego', premio = NULL, nota_admin = ? WHERE id = ?",
                    (motivo[:500], oferta_id))


# ---------------------------------------------------------------- estadísticas

def historial_jugador(con, jugador_id: int):
    filas = con.execute("""SELECT * FROM ofertas WHERE jugador_id = ? AND estado = 'liquidada'
                           ORDER BY fecha DESC, id DESC""", (jugador_id,)).fetchall()
    buyins = sum(f["buyin"] for f in filas)
    premios = sum(f["premio"] or 0 for f in filas)
    return {
        "torneos": filas,
        "jugados": len(filas),
        "cobrados": sum(1 for f in filas if (f["premio"] or 0) > 0),
        "buyins": buyins,
        "premios": premios,
        "roi": round((premios - buyins) * 100 / buyins) if buyins else None,
    }


def resumen_admin(con) -> dict:
    c = con.execute
    return {
        "circulacion": -saldo(con, CAJA),
        "custodia": c("SELECT COALESCE(SUM(monto), 0) FROM asientos WHERE cuenta LIKE 'custodia:%'").fetchone()[0],
        "usuarios": c("SELECT COUNT(*) FROM usuarios WHERE rol != 'admin'").fetchone()[0],
        "sin_verificar": c("SELECT COUNT(*) FROM jugadores WHERE verificado = 0").fetchone()[0],
        "por_estado": dict(c("SELECT estado, COUNT(*) FROM ofertas GROUP BY estado").fetchall()),
    }


def usuarios_con_saldo(con):
    return con.execute("""
        SELECT u.*, j.verificado, j.apodo,
               COALESCE((SELECT SUM(monto) FROM asientos a WHERE a.cuenta = 'u:' || u.id), 0) AS saldo
        FROM usuarios u LEFT JOIN jugadores j ON j.usuario_id = u.id ORDER BY u.rol, u.nombre""").fetchall()
