import json
import random

from comparam import nba


def evento(id_, fecha, cl, cv, estado="post", periodo=4, nombre="STATUS_FINAL", reloj="0.0", linea=None):
    def eq(abr, cuartos):
        return {"team": {"abbreviation": abr, "displayName": abr}, "score": str(sum(cuartos)),
                "linescores": [{"value": float(x)} for x in cuartos]}
    comp = {"competitors": [dict(eq("BOS", cl), homeAway="home"), dict(eq("NY", cv), homeAway="away")]}
    if linea:
        comp["odds"] = [{"overUnder": linea, "details": "BOS -4.5"}]
    return {"id": id_, "date": f"{fecha[:4]}-{fecha[4:6]}-{fecha[6:]}T00:00Z", "season": {"type": 2},
            "status": {"period": periodo, "displayClock": reloj, "type": {"state": estado, "name": nombre}},
            "competitions": [comp]}


def test_parsear_y_cuartos_cerrados():
    p = nba.parsear_evento(evento("1", "20251120", [30, 25, 28, 20], [20, 22, 30, 25]))
    assert nba.es_valido_historial(p) and p["cerrados"] == 4
    medio = nba.parsear_evento(evento("2", "20251120", [30, 25], [20, 22], "in", 2, "STATUS_HALFTIME", "0.0"))
    assert medio["cerrados"] == 2
    q3 = nba.parsear_evento(evento("3", "20251120", [30, 25, 10], [20, 22, 8], "in", 3, "STATUS_IN_PROGRESS", "5:12"))
    assert q3["cerrados"] == 2
    assert nba.compactar(p)["temporada"] == 2026


def test_senales_y_resultado():
    cl, cv = [30, 25, 20, 25], [20, 25, 28, 20]  # local gana 55-45 al medio tiempo
    s = {x.patron: x for x in nba.senales(cl, cv, 2)}
    assert s["lider_gana"].lado == "local" and s["lider_gana"].clave[2] == "10-12"
    assert nba.resultado(s["lider_gana"], cl, cv) is True
    assert s["colista_pierde_cuarto"].lado == "visita"
    assert nba.resultado(s["colista_pierde_cuarto"], cl, cv) is True  # la visita perdió el 4.º
    t = {x.patron: x for x in nba.senales(cl, cv, 2, linea=210.5)}
    assert nba.resultado(t["total_menos"], cl, cv, 210.5) is True


def test_histograma_lineas():
    h = nba.Histograma({100: 10, 110: 80, 120: 10})
    assert h.linea_mas(0.8) == 109.5 and h.prob_mas(109.5) == 0.9
    assert h.linea_menos(0.8) == 110.5


def _historial(n=1200, semilla=1):
    rnd = random.Random(semilla)
    partidos = []
    for i in range(n):
        fuerza = rnd.gauss(0, 3)
        cl = [max(10, round(rnd.gauss(28 + fuerza, 5))) for _ in range(4)]
        cv = [max(10, round(rnd.gauss(28 - fuerza, 5))) for _ in range(4)]
        if sum(cl) == sum(cv):
            cl[3] += 1
        temporada = 2025 if i < n // 2 else 2026
        partidos.append(dict(id=str(i), fecha=f"{temporada - 1}1201", temporada=temporada, local="BOS",
                             visita="NY", cl=cl, cv=cv, linea=224.5))
    return partidos


def test_estadisticas_y_alertas(tmp_path, monkeypatch):
    ruta = tmp_path / "partidos.json"
    ruta.write_text(json.dumps({"partidos": _historial(), "fechas": []}))
    est = nba.estadisticas(ruta)
    assert est.temporada_validacion == 2026
    pats = est.patrones(0.8, 30)
    assert any(p["patron"] == "lider_gana" and p["k"] == 3 for p in pats)
    assert all(p["prob"] >= 0.8 and p["n"] >= 30 for p in pats)
    # Partido en vivo al final del 3.er cuarto con ventaja amplia: debe avisar.
    vivo = nba.parsear_evento(evento("9", "20251201", [35, 33, 34], [22, 21, 24], "in", 3, "STATUS_END_PERIOD"))
    r = nba.evaluar(vivo, est, 0.8, 30)
    assert r["corte"] == "fin del 3.er cuarto"
    assert any(a["patron"] == "lider_gana" and a["prob"] >= 0.8 for a in r["alertas"])
    lp = r["lineas"]["partido"]
    assert lp["mas"] < lp["menos"] and lp["prob_mas"] >= 0.8
    assert "validacion" in lp


def test_rutas(tmp_path, monkeypatch):
    import app as aplicacion
    monkeypatch.setattr(nba, "marcador", lambda fecha=None: [
        nba.parsear_evento(evento("9", "20251201", [35, 33], [22, 21], "in", 2, "STATUS_HALFTIME"))])
    nba._vivo.clear()
    c = aplicacion.app.test_client()
    assert c.get("/nba").status_code == 200
    d = c.get("/api/nba/en-vivo?umbral=80").get_json()
    assert d["partidos"][0]["corte"] == "medio tiempo"
    assert c.get("/api/nba/patrones").status_code == 200
