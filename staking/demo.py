"""Datos de ejemplo para probar la app (todas las contraseñas: 123456)."""
from __future__ import annotations

from datetime import date, timedelta

from . import servicios as s


def cargar_demo(con) -> None:
    if con.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]:
        raise SystemExit("La base ya tiene datos; la demo solo se carga en una base vacía.")
    admin = s.crear_usuario(con, "admin@demo.co", "Administrador", "123456", "admin")
    ana = s.crear_usuario(con, "ana@demo.co", "Ana Rivera", "123456", "jugador")
    leo = s.crear_usuario(con, "leo@demo.co", "Leo Gómez", "123456", "jugador")
    inv1 = s.crear_usuario(con, "carlos@demo.co", "Carlos Pérez", "123456", "inversor")
    inv2 = s.crear_usuario(con, "maria@demo.co", "María López", "123456", "inversor")

    s.actualizar_perfil(con, ana, "AnaRiver", "Colombia", "Profesional de torneos MTT desde 2019.",
                        "https://pokerdb.thehendonmob.com/")
    s.actualizar_perfil(con, leo, "LeoG", "México", "Especialista en torneos en vivo.", "")
    s.verificar_jugador(con, ana, True)
    s.verificar_jugador(con, leo, True)
    for uid in (inv1, inv2):
        s.cargar_creditos(con, admin, uid, 5_000_000, "Carga inicial (demo)")

    hoy = date.today()
    # Un torneo ya jugado y liquidado, para que Ana tenga historial.
    o1 = s.crear_oferta(con, ana, "Main Event Bogotá", "Casino Allstar", hoy.isoformat(), 1_000_000, 40, "1,1")
    s.comprar(con, inv1, o1, 25)
    s.comprar(con, inv2, o1, 15)
    s.iniciar_torneo(con, admin, o1)
    s.reportar_resultado(con, ana, o1, 3_200_000, "https://ejemplo.com/foto-del-premio")
    s.cargar_creditos(con, admin, ana, 1_280_000, "Ana entregó la parte del premio de los inversionistas")
    s.aprobar_resultado(con, admin, o1)

    # Ofertas abiertas.
    o2 = s.crear_oferta(con, ana, "Gran Torneo Medellín", "Hotel Dann", (hoy + timedelta(days=10)).isoformat(),
                        2_000_000, 50, "1,2")
    s.comprar(con, inv1, o2, 10)
    s.crear_oferta(con, leo, "Serie Latina — Evento 3", "Ciudad de México", (hoy + timedelta(days=20)).isoformat(),
                   1_500_000, 60, "1")
