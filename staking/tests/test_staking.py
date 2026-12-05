import re
import sqlite3
from datetime import date, timedelta

import pytest

from staking import servicios as s
from staking.app import create_app
from staking.db import conectar

MANANA = (date.today() + timedelta(days=1)).isoformat()


@pytest.fixture
def con():
    return conectar(":memory:")


@pytest.fixture
def gente(con):
    admin = s.crear_usuario(con, "admin@x.co", "Admin", "123456", "admin")
    jug = s.crear_usuario(con, "jug@x.co", "Jugador", "123456", "jugador")
    a = s.crear_usuario(con, "a@x.co", "Inversor A", "123456", "inversor")
    b = s.crear_usuario(con, "b@x.co", "Inversor B", "123456", "inversor")
    s.verificar_jugador(con, jug, True)
    s.cargar_creditos(con, admin, a, 1_000_000)
    s.cargar_creditos(con, admin, b, 1_000_000)
    return admin, jug, a, b


def saldo(con, uid):
    return s.saldo(con, s.cuenta_usuario(uid))


def total_libro(con):
    return con.execute("SELECT COALESCE(SUM(monto), 0) FROM asientos").fetchone()[0]


def test_precio_con_markup():
    assert s.precio(1_000_000, 100, 1) == 10_000
    assert s.precio(1_000_000, 120, 10) == 120_000
    assert s.precio(333, 100, 1) == 3  # 3,33 → 3


def test_flujo_completo_con_premio(con, gente):
    admin, jug, a, b = gente
    oid = s.crear_oferta(con, jug, "Main Event", "Casino", MANANA, 500_000, 50, "1,2")
    s.comprar(con, a, oid, 30)   # 30 % × 6.000 = 180.000
    s.comprar(con, b, oid, 20)   # 120.000
    assert saldo(con, a) == 820_000 and saldo(con, b) == 880_000
    assert s.saldo(con, s.cuenta_custodia(oid)) == 300_000

    assert s.iniciar_torneo(con, admin, oid) == 300_000
    assert saldo(con, jug) == 300_000 and s.saldo(con, s.cuenta_custodia(oid)) == 0

    s.reportar_resultado(con, jug, oid, 2_000_000, "https://foto.co/premio")
    with pytest.raises(s.ErrorNegocio, match="solo tiene"):
        s.aprobar_resultado(con, admin, oid)  # debe repartir 1.000.000 y solo tiene 300.000
    s.cargar_creditos(con, admin, jug, 700_000, "Entrega del premio")
    assert s.aprobar_resultado(con, admin, oid) == 1_000_000
    assert saldo(con, a) == 820_000 + 600_000
    assert saldo(con, b) == 880_000 + 400_000
    assert saldo(con, jug) == 0
    assert s.oferta(con, oid)["estado"] == "liquidada"
    assert total_libro(con) == 0

    h = s.historial_jugador(con, jug)
    assert h["jugados"] == 1 and h["premios"] == 2_000_000 and h["roi"] == 300


def test_sin_premio_no_reparte(con, gente):
    admin, jug, a, _ = gente
    oid = s.crear_oferta(con, jug, "Torneo", "", MANANA, 100_000, 100, "1")
    s.comprar(con, a, oid, 50)
    s.iniciar_torneo(con, admin, oid)
    s.reportar_resultado(con, jug, oid, 0, "")
    assert s.aprobar_resultado(con, admin, oid) == 0
    assert saldo(con, a) == 950_000


def test_cancelar_devuelve_creditos(con, gente):
    admin, jug, a, b = gente
    oid = s.crear_oferta(con, jug, "Torneo", "", MANANA, 100_000, 80, "1,5")
    s.comprar(con, a, oid, 10)
    s.comprar(con, b, oid, 5)
    s.comprar(con, a, oid, 5)
    s.cancelar_oferta(con, jug, oid)
    assert saldo(con, a) == 1_000_000 and saldo(con, b) == 1_000_000
    assert s.saldo(con, s.cuenta_custodia(oid)) == 0
    with pytest.raises(s.ErrorNegocio):
        s.comprar(con, a, oid, 1)


def test_no_se_vende_mas_de_lo_ofrecido_ni_sin_saldo(con, gente):
    admin, jug, a, b = gente
    oid = s.crear_oferta(con, jug, "Torneo", "", MANANA, 1_000_000, 50, "1")
    s.comprar(con, a, oid, 40)
    with pytest.raises(s.ErrorNegocio, match="Solo queda 10"):
        s.comprar(con, b, oid, 11)
    s.comprar(con, b, oid, 10)
    with pytest.raises(s.ErrorNegocio, match="Solo queda 0"):
        s.comprar(con, b, oid, 1)


def test_saldo_insuficiente(con, gente):
    admin, jug, a, _ = gente
    oid = s.crear_oferta(con, jug, "Grande", "", MANANA, 10_000_000, 50, "1")
    with pytest.raises(s.ErrorNegocio, match="tienes 1.000.000"):
        s.comprar(con, a, oid, 20)  # 2.000.000
    assert saldo(con, a) == 1_000_000


def test_reglas_de_permisos(con, gente):
    admin, jug, a, _ = gente
    otro = s.crear_usuario(con, "otro@x.co", "Otro", "123456", "jugador")
    with pytest.raises(s.ErrorNegocio, match="verificado"):
        s.crear_oferta(con, otro, "Torneo", "", MANANA, 1000, 10, "1")
    with pytest.raises(s.ErrorNegocio, match="pasó"):
        s.crear_oferta(con, jug, "Torneo", "", "2020-01-01", 1000, 10, "1")
    oid = s.crear_oferta(con, jug, "Torneo", "", MANANA, 1000, 10, "1")
    with pytest.raises(s.ErrorNegocio, match="propia"):
        s.comprar(con, jug, oid, 1)
    with pytest.raises(s.ErrorNegocio, match="administrador"):
        s.comprar(con, admin, oid, 1)
    with pytest.raises(s.ErrorNegocio, match="No puedes cancelar"):
        s.cancelar_oferta(con, a, oid)
    with pytest.raises(s.ErrorNegocio, match="no es tuya|no se puede"):
        s.reportar_resultado(con, otro, oid, 0, "")
    with pytest.raises(s.ErrorNegocio, match="Markup"):
        s.crear_oferta(con, jug, "Torneo", "", MANANA, 1000, 10, "3")


def test_rechazo_y_nuevo_reporte(con, gente):
    admin, jug, a, _ = gente
    oid = s.crear_oferta(con, jug, "Torneo", "", MANANA, 100_000, 50, "1")
    s.comprar(con, a, oid, 10)
    s.iniciar_torneo(con, admin, oid)
    with pytest.raises(s.ErrorNegocio, match="prueba"):
        s.reportar_resultado(con, jug, oid, 50_000, "")
    s.reportar_resultado(con, jug, oid, 50_000, "foto borrosa")
    s.rechazar_resultado(con, admin, oid, "La foto no se lee")
    o = s.oferta(con, oid)
    assert o["estado"] == "en_juego" and o["nota_admin"] == "La foto no se lee"
    s.reportar_resultado(con, jug, oid, 50_000, "https://foto.co/clara")
    s.aprobar_resultado(con, admin, oid)  # el jugador tiene 10.000 recibidos; reparte 5.000
    assert saldo(con, a) == 990_000 + 5_000


def test_retiro_y_libro_inalterable(con, gente):
    admin, _, a, _ = gente
    with pytest.raises(s.ErrorNegocio, match="solo tiene"):
        s.retirar_creditos(con, admin, a, 2_000_000)
    s.retirar_creditos(con, admin, a, 400_000)
    assert saldo(con, a) == 600_000
    assert s.resumen_admin(con)["circulacion"] == 1_600_000
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("UPDATE asientos SET monto = 999")
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("DELETE FROM transacciones")


def test_correo_repetido(con, gente):
    with pytest.raises(s.ErrorNegocio, match="Ya existe"):
        s.crear_usuario(con, "A@X.co", "Repetido", "123456", "inversor")


# ---------------------------------------------------------------- interfaz web

@pytest.fixture
def web(tmp_path):
    app = create_app({"BASE_DATOS": str(tmp_path / "t.db"), "SECRET_KEY": "prueba", "TESTING": True})
    return app


def _csrf(cliente, ruta="/entrar"):
    html = cliente.get(ruta).get_data(as_text=True)
    return re.search(r'name="csrf" value="([0-9a-f]+)"', html).group(1)


def _entrar(cliente, email):
    r = cliente.post("/entrar", data={"email": email, "clave": "123456", "csrf": _csrf(cliente)})
    assert r.status_code == 302


def test_web_flujo(web):
    from staking.demo import cargar_demo
    cargar_demo(conectar(web.config["BASE_DATOS"]))

    inv = web.test_client()
    assert inv.get("/").status_code == 302  # sin sesión → entrar
    _entrar(inv, "maria@demo.co")
    html = inv.get("/").get_data(as_text=True)
    assert "Gran Torneo Medellín" in html and "Serie Latina" in html
    r = inv.post("/ofertas/2/comprar", data={"porcentaje": "5", "csrf": _csrf(inv, "/ofertas/2")},
                 follow_redirects=True)
    assert "Compra realizada" in r.get_data(as_text=True)
    assert inv.get("/admin").status_code == 403
    assert inv.post("/ofertas/2/comprar", data={"porcentaje": "5", "csrf": "malo"}).status_code == 400

    adm = web.test_client()
    _entrar(adm, "admin@demo.co")
    assert "Panel del administrador" in adm.get("/admin").get_data(as_text=True)
    r = adm.post("/admin/ofertas/2/iniciar", data={"csrf": _csrf(adm, "/admin")}, follow_redirects=True)
    assert "Venta cerrada" in r.get_data(as_text=True)
    for ruta in ("/admin/usuarios", "/admin/usuarios/2", "/admin/libro", "/jugadores/2", "/ofertas/1"):
        assert adm.get(ruta).status_code == 200, ruta

    jug = web.test_client()
    _entrar(jug, "ana@demo.co")
    for ruta in ("/", "/perfil", "/cuenta", "/ofertas/nueva", "/ofertas/2"):
        assert jug.get(ruta).status_code == 200, ruta
    r = jug.post("/ofertas/nueva", data={"torneo": "Nuevo torneo", "lugar": "", "fecha": MANANA, "buyin": "100000",
                                         "porcentaje": "30", "markup": "1,1", "csrf": _csrf(jug, "/ofertas/nueva")},
                 follow_redirects=True)
    assert "Oferta publicada" in r.get_data(as_text=True)


def test_web_registro(web):
    c = web.test_client()
    r = c.post("/registro", data={"rol": "jugador", "nombre": "Pepe", "email": "pepe@x.co", "clave": "123456",
                                  "csrf": _csrf(c, "/registro")}, follow_redirects=True)
    assert "Mi perfil de jugador" in r.get_data(as_text=True)
    assert "Pendiente de verificación" in r.get_data(as_text=True)
