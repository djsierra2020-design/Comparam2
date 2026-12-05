"""Interfaz web.   Uso local:  python -m staking   →   http://localhost:5050"""
from __future__ import annotations

import os
import secrets
from functools import wraps
from pathlib import Path

import click
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for

from . import servicios as s
from .db import conectar

AQUI = Path(__file__).parent
ESTADOS = {"abierta": "Abierta", "en_juego": "En juego", "reportada": "Por validar",
           "liquidada": "Liquidada", "cancelada": "Cancelada"}
TIPOS = {"carga": "Carga", "retiro": "Retiro", "compra": "Compra", "entrega": "Entrega al jugador",
         "devolucion": "Devolución", "premio": "Premio"}


def creditos(n) -> str:
    return f"{n or 0:,.0f}".replace(",", ".")


def markup(m) -> str:
    return f"{m / 100:.2f}".replace(".", ",")


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__, template_folder=str(AQUI / "templates"), static_folder=str(AQUI / "static"),
                static_url_path="/staking-static")
    app.config.update(
        SECRET_KEY=os.environ.get("STAKING_SECRET_KEY") or secrets.token_hex(32),
        BASE_DATOS=os.environ.get("STAKING_DB", str(AQUI / "instancia" / "staking.db")),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    app.config.update(config or {})
    app.jinja_env.filters.update(creditos=creditos, markup=markup, estado=lambda e: ESTADOS.get(e, e),
                                 tipo=lambda t: TIPOS.get(t, t))
    app.jinja_env.globals.update(precio=s.precio)

    inicial = conectar(app.config["BASE_DATOS"])   # crea las tablas una vez al arrancar
    if os.environ.get("STAKING_DEMO") and not inicial.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]:
        from .demo import cargar_demo   # versión de prueba: arranca con datos de ejemplo
        cargar_demo(inicial)
    inicial.close()

    def con():
        """Una conexión por petición (el servidor atiende varias a la vez)."""
        if "con" not in g:
            g.con = conectar(app.config["BASE_DATOS"], crear=False)
        return g.con

    @app.teardown_appcontext
    def cerrar(_error):
        c = g.pop("con", None)
        if c is not None:
            c.close()

    # ------------------------------------------------------------ sesión y seguridad

    @app.before_request
    def cargar_usuario():
        con()
        g.usuario = s.usuario(g.con, session["uid"]) if "uid" in session else None
        if g.usuario is not None and not g.usuario["activo"]:
            session.clear()
            g.usuario = None
        if request.method == "POST":
            token = session.get("csrf")
            if not token or not secrets.compare_digest(token, request.form.get("csrf", "")):
                abort(400, "El formulario venció. Recarga la página e inténtalo de nuevo.")

    @app.context_processor
    def globales():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        saldo = s.saldo(g.con, s.cuenta_usuario(g.usuario["id"])) if g.usuario else 0
        return {"yo": g.usuario, "csrf": session["csrf"], "mi_saldo": saldo}

    def requiere(*roles):
        def decorador(vista):
            @wraps(vista)
            def envuelta(*a, **kw):
                if g.usuario is None:
                    return redirect(url_for("entrar", siguiente=request.path))
                if roles and g.usuario["rol"] not in roles:
                    abort(403)
                return vista(*a, **kw)
            return envuelta
        return decorador

    def accion(funcion, exito: str, destino: str):
        """Ejecuta una acción del negocio y vuelve a `destino` con un mensaje."""
        try:
            funcion()
            flash(exito, "ok")
        except s.ErrorNegocio as e:
            flash(str(e), "error")
        return redirect(destino)

    # ------------------------------------------------------------ cuentas

    @app.route("/registro", methods=["GET", "POST"])
    def registro():
        if request.method == "POST":
            f = request.form
            rol = f.get("rol") if f.get("rol") in ("jugador", "inversor") else "inversor"
            try:
                uid = s.crear_usuario(g.con, f.get("email"), f.get("nombre"), f.get("clave"), rol)
            except s.ErrorNegocio as e:
                flash(str(e), "error")
                return render_template("registro.html", f=f), 400
            session.clear()
            session["uid"] = uid
            flash("¡Bienvenido! Tu cuenta quedó creada.", "ok")
            return redirect(url_for("perfil") if rol == "jugador" else url_for("inicio"))
        return render_template("registro.html", f={})

    @app.route("/entrar", methods=["GET", "POST"])
    def entrar():
        if request.method == "POST":
            u = s.autenticar(g.con, request.form.get("email"), request.form.get("clave"))
            if u is None:
                flash("Correo o contraseña incorrectos.", "error")
                return render_template("entrar.html"), 401
            session.clear()
            session["uid"] = u["id"]
            siguiente = request.args.get("siguiente", "")
            return redirect(siguiente if siguiente.startswith("/") and not siguiente.startswith("//")
                            else url_for("inicio"))
        return render_template("entrar.html")

    @app.post("/salir")
    def salir():
        session.clear()
        return redirect(url_for("entrar"))

    # ------------------------------------------------------------ inicio, ofertas y jugadores

    @app.route("/")
    @requiere()
    def inicio():
        if g.usuario["rol"] == "admin":
            return redirect(url_for("admin"))
        uid = g.usuario["id"]
        return render_template(
            "inicio.html",
            abiertas=s.ofertas(g.con, "abierta"),
            mis_ofertas=s.ofertas(g.con, jugador_id=uid) if g.usuario["rol"] == "jugador" else [],
            perfil=s.jugador(g.con, uid),
            inversiones=s.inversiones_de(g.con, uid)[:5])

    @app.route("/ofertas/<int:oid>")
    @requiere()
    def ver_oferta(oid):
        o = s.oferta(g.con, oid)
        if o is None:
            abort(404)
        es_dueno = o["jugador_id"] == g.usuario["id"]
        ve_todo = es_dueno or g.usuario["rol"] == "admin"
        return render_template(
            "oferta.html", o=o, es_dueno=es_dueno, ve_todo=ve_todo,
            compras=s.compras_de_oferta(g.con, oid) if ve_todo else [],
            mias=[c for c in s.compras_de_oferta(g.con, oid) if c["inversor_id"] == g.usuario["id"]],
            reparto=s.reparto(g.con, oid) if o["premio"] is not None else [],
            saldo_jugador=s.saldo(g.con, s.cuenta_usuario(o["jugador_id"])) if g.usuario["rol"] == "admin" else 0,
            historial=s.historial_jugador(g.con, o["jugador_id"]))

    @app.post("/ofertas/<int:oid>/comprar")
    @requiere("inversor", "jugador")
    def comprar(oid):
        return accion(lambda: s.comprar(g.con, g.usuario["id"], oid, request.form.get("porcentaje")),
                      "Compra realizada. Tus créditos quedan en custodia hasta que empiece el torneo.",
                      url_for("ver_oferta", oid=oid))

    @app.post("/ofertas/<int:oid>/cancelar")
    @requiere("jugador", "admin")
    def cancelar(oid):
        return accion(lambda: s.cancelar_oferta(g.con, g.usuario["id"], oid),
                      "Oferta cancelada. Se devolvieron los créditos a los compradores.",
                      url_for("ver_oferta", oid=oid))

    @app.post("/ofertas/<int:oid>/reportar")
    @requiere("jugador")
    def reportar(oid):
        f = request.form
        return accion(lambda: s.reportar_resultado(g.con, g.usuario["id"], oid, f.get("premio"), f.get("prueba")),
                      "Resultado enviado. El administrador lo validará.", url_for("ver_oferta", oid=oid))

    @app.route("/ofertas/nueva", methods=["GET", "POST"])
    @requiere("jugador")
    def nueva_oferta():
        if request.method == "POST":
            f = request.form
            try:
                oid = s.crear_oferta(g.con, g.usuario["id"], f.get("torneo"), f.get("lugar"), f.get("fecha"),
                                     f.get("buyin"), f.get("porcentaje"), f.get("markup"))
            except s.ErrorNegocio as e:
                flash(str(e), "error")
                return render_template("nueva_oferta.html", f=f, perfil=s.jugador(g.con, g.usuario["id"])), 400
            flash("Oferta publicada.", "ok")
            return redirect(url_for("ver_oferta", oid=oid))
        return render_template("nueva_oferta.html", f={"markup": "1", "porcentaje": "50"},
                               perfil=s.jugador(g.con, g.usuario["id"]))

    @app.route("/jugadores/<int:uid>")
    @requiere()
    def ver_jugador(uid):
        j = s.jugador(g.con, uid)
        if j is None:
            abort(404)
        return render_template("jugador.html", j=j, historial=s.historial_jugador(g.con, uid),
                               abiertas=s.ofertas(g.con, "abierta", jugador_id=uid))

    @app.route("/perfil", methods=["GET", "POST"])
    @requiere("jugador")
    def perfil():
        if request.method == "POST":
            f = request.form
            return accion(lambda: s.actualizar_perfil(g.con, g.usuario["id"], f.get("apodo"), f.get("pais"),
                                                      f.get("bio"), f.get("enlace")),
                          "Perfil guardado.", url_for("perfil"))
        return render_template("perfil.html", j=s.jugador(g.con, g.usuario["id"]))

    @app.route("/cuenta")
    @requiere("inversor", "jugador")
    def cuenta():
        uid = g.usuario["id"]
        return render_template("cuenta.html", movimientos=s.movimientos(g.con, s.cuenta_usuario(uid)),
                               inversiones=s.inversiones_de(g.con, uid))

    # ------------------------------------------------------------ administración

    @app.route("/admin")
    @requiere("admin")
    def admin():
        return render_template("admin.html", r=s.resumen_admin(g.con),
                               reportadas=s.ofertas(g.con, "reportada"), abiertas=s.ofertas(g.con, "abierta"),
                               en_juego=s.ofertas(g.con, "en_juego"))

    @app.route("/admin/usuarios")
    @requiere("admin")
    def admin_usuarios():
        return render_template("admin_usuarios.html", usuarios=s.usuarios_con_saldo(g.con))

    @app.route("/admin/usuarios/<int:uid>", methods=["GET", "POST"])
    @requiere("admin")
    def admin_usuario(uid):
        u = s.usuario(g.con, uid)
        if u is None:
            abort(404)
        if request.method == "POST":
            f, aid, destino = request.form, g.usuario["id"], url_for("admin_usuario", uid=uid)
            que = f.get("accion")
            if que == "cargar":
                return accion(lambda: s.cargar_creditos(g.con, aid, uid, f.get("monto"), f.get("nota")),
                              "Créditos cargados.", destino)
            if que == "retirar":
                return accion(lambda: s.retirar_creditos(g.con, aid, uid, f.get("monto"), f.get("nota")),
                              "Créditos retirados.", destino)
            if que in ("verificar", "desverificar"):
                return accion(lambda: s.verificar_jugador(g.con, uid, que == "verificar"),
                              "Jugador actualizado.", destino)
            if que in ("activar", "desactivar"):
                return accion(lambda: s.activar_usuario(g.con, uid, que == "activar"),
                              "Usuario actualizado.", destino)
            abort(400)
        return render_template("admin_usuario.html", u=u, j=s.jugador(g.con, uid),
                               saldo=s.saldo(g.con, s.cuenta_usuario(uid)),
                               movimientos=s.movimientos(g.con, s.cuenta_usuario(uid)))

    @app.post("/admin/ofertas/<int:oid>/<que>")
    @requiere("admin")
    def admin_oferta(oid, que):
        aid, destino = g.usuario["id"], url_for("ver_oferta", oid=oid)
        if que == "iniciar":
            return accion(lambda: s.iniciar_torneo(g.con, aid, oid),
                          "Venta cerrada: los créditos se entregaron al jugador.", destino)
        if que == "aprobar":
            return accion(lambda: s.aprobar_resultado(g.con, aid, oid),
                          "Resultado aprobado y premio repartido.", destino)
        if que == "rechazar":
            return accion(lambda: s.rechazar_resultado(g.con, aid, oid, request.form.get("motivo")),
                          "Resultado rechazado; el jugador debe reportarlo de nuevo.", destino)
        abort(404)

    @app.route("/admin/libro")
    @requiere("admin")
    def admin_libro():
        return render_template("admin_libro.html", movimientos=s.movimientos(g.con, limite=500))

    # ------------------------------------------------------------ comandos

    @app.cli.command("crear-admin")
    @click.option("--email", prompt=True)
    @click.option("--nombre", prompt=True, default="Administrador")
    @click.password_option("--clave")
    def crear_admin(email, nombre, clave):
        """Crea la cuenta del administrador."""
        s.crear_usuario(con(), email, nombre, clave, "admin")
        click.echo("Administrador creado.")

    @app.cli.command("demo")
    def demo():
        """Llena la base con datos de ejemplo (claves: 123456)."""
        from .demo import cargar_demo
        cargar_demo(con())
        click.echo("Datos de ejemplo cargados. Entra con admin@demo.co / 123456")

    return app
