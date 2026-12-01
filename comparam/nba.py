"""Alertas NBA: patrones en vivo con su probabilidad histórica.

La idea: en ciertos momentos del partido (fin del 1.er cuarto, medio tiempo, fin del 3.er cuarto)
se mira la situación (quién va ganando y por cuánto, cuántos puntos van) y se busca en el
historial cuántas veces, en esa misma situación, se cumplió cada apuesta. Si se cumplió en
80 % o más de los casos (con suficientes partidos), la app avisa.

Datos: marcador público de ESPN (puntos por cuarto). El historial se guarda en
data/nba/partidos.json (lo actualiza la tarea «NBA historial» de GitHub Actions).

    python -m comparam.nba actualizar --temporadas 3   # descarga/actualiza el historial
    python -m comparam.nba patrones                    # lista los patrones de 80 % o más
"""
from __future__ import annotations

import argparse
import json
import os
import threading
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

ESPN = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
DATOS = Path(os.environ.get("COMPARAM_NBA_DATOS", Path(__file__).resolve().parent.parent / "data" / "nba" / "partidos.json"))
UMBRAL = 0.80          # probabilidad mínima para avisar
MIN_MUESTRA = 30       # partidos mínimos en el historial para confiar en un patrón
NOMBRE_CORTE = {1: "fin del 1.er cuarto", 2: "medio tiempo", 3: "fin del 3.er cuarto"}

# Las 30 franquicias (abreviaturas de ESPN). Deja fuera el Juego de Estrellas y partidos de exhibición.
EQUIPOS = {"ATL", "BOS", "BKN", "CHA", "CHI", "CLE", "DAL", "DEN", "DET", "GS", "HOU", "IND", "LAC", "LAL",
           "MEM", "MIA", "MIL", "MIN", "NO", "NY", "OKC", "ORL", "PHI", "PHX", "POR", "SAC", "SA", "TOR",
           "UTAH", "WSH"}

TRAMOS = [(1, 3), (4, 6), (7, 9), (10, 12), (13, 15), (16, 19), (20, 99)]


def tramo(diferencia: int) -> str:
    for a, b in TRAMOS:
        if a <= diferencia <= b:
            return f"{a}+" if b == 99 else f"{a}-{b}"
    return "0"


def tramo_ritmo(diferencia: float) -> str:
    """Diferencia entre los puntos que llevan y los que «tocaban» según la línea, en tramos de 5."""
    if diferencia <= -15:
        return "≤-15"
    if diferencia >= 15:
        return "≥+15"
    a = int((diferencia + 15) // 5) * 5 - 15
    return f"{a:+d} a {a + 5:+d}"


def temporada_de(fecha: str) -> int:
    """La temporada 2025-26 se llama 2026 (como en ESPN)."""
    a, m = int(fecha[:4]), int(fecha[4:6])
    return a + 1 if m >= 8 else a


def _int(v) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


# ---------------------------------------------------------------- lectura de ESPN

def parsear_evento(ev: dict) -> dict | None:
    """Convierte un evento del marcador de ESPN en un partido compacto."""
    try:
        comp = ev["competitions"][0]
        lados = {c["homeAway"]: c for c in comp["competitors"]}
        local, visita = lados["home"], lados["away"]
    except (KeyError, IndexError, TypeError):
        return None
    st = ev.get("status") or comp.get("status") or {}
    tipo = st.get("type") or {}
    estado = tipo.get("state", "pre")
    periodo = _int(st.get("period"))
    reloj = st.get("displayClock") or ""
    if estado == "post":
        cerrados = max(4, periodo)
    elif estado == "in":
        en_pausa = tipo.get("name") in ("STATUS_HALFTIME", "STATUS_END_PERIOD") or reloj in ("0.0", "0:00")
        cerrados = periodo if en_pausa else periodo - 1
    else:
        cerrados = 0
    odds = (comp.get("odds") or [{}])[0] or {}
    linea = odds.get("overUnder")
    fecha = (ev.get("date") or "")[:10].replace("-", "")

    def equipo(c):
        t = c.get("team") or {}
        return dict(abr=t.get("abbreviation", "?"), nombre=t.get("displayName") or t.get("name", "?"),
                    logo=t.get("logo", ""), puntos=_int(c.get("score")),
                    cuartos=[_int(x.get("value")) for x in (c.get("linescores") or [])])

    l, v = equipo(local), equipo(visita)
    detalle = tipo.get("shortDetail") or tipo.get("detail") or ""
    if not detalle:
        detalle = {"pre": "Por empezar", "post": "Final"}.get(estado) or (
            "Medio tiempo" if tipo.get("name") == "STATUS_HALFTIME" else f"{periodo}.º cuarto {reloj}".strip())
    return dict(id=str(ev.get("id", "")), fecha=fecha, estado=estado, periodo=periodo, reloj=reloj,
                detalle=detalle, cerrados=max(0, cerrados),
                tipo_temporada=_int((ev.get("season") or {}).get("type")),
                linea=float(linea) if isinstance(linea, (int, float)) else None,
                favorito=odds.get("details") or "", local=l, visita=v)


def es_valido_historial(p: dict) -> bool:
    return (p["estado"] == "post" and p["local"]["abr"] in EQUIPOS and p["visita"]["abr"] in EQUIPOS
            and p["tipo_temporada"] in (2, 3, 5) and len(p["local"]["cuartos"]) >= 4
            and len(p["visita"]["cuartos"]) >= 4 and p["local"]["puntos"] != p["visita"]["puntos"])


def compactar(p: dict) -> dict:
    """Lo mínimo para el historial."""
    return dict(id=p["id"], fecha=p["fecha"], temporada=temporada_de(p["fecha"]), local=p["local"]["abr"],
                visita=p["visita"]["abr"], cl=p["local"]["cuartos"], cv=p["visita"]["cuartos"],
                linea=p["linea"])


_sesion = requests.Session()
_sesion.headers["User-Agent"] = "Mozilla/5.0 (compatible; comparam-nba)"


def marcador(fecha: str | None = None) -> list[dict]:
    """Partidos de un día (AAAAMMDD) o los de hoy según ESPN."""
    params = {"limit": 100}
    if fecha:
        params["dates"] = fecha
    r = _sesion.get(ESPN, params=params, timeout=20)
    r.raise_for_status()
    return [p for p in (parsear_evento(e) for e in r.json().get("events", [])) if p]


# ---------------------------------------------------------------- patrones

@dataclass
class Senal:
    patron: str
    clave: tuple          # situación exacta (incluye si el equipo es local)
    clave_general: tuple  # la misma situación sin importar local/visitante
    lado: str             # "local" o "visita": el equipo de la apuesta
    apuesta: str          # texto con {equipo} / {rival}
    situacion: str


def senales(cl: list[int], cv: list[int], k: int, linea: float | None = None) -> list[Senal]:
    """Situaciones apostables con los primeros k cuartos jugados."""
    out: list[Senal] = []
    pl, pv = sum(cl[:k]), sum(cv[:k])
    dif = pl - pv
    corte = NOMBRE_CORTE[k]
    if dif:
        lider = "local" if dif > 0 else "visita"
        colista = "visita" if dif > 0 else "local"
        t = tramo(abs(dif))
        out.append(Senal("lider_gana", ("lider_gana", k, t, lider), ("lider_gana", k, t, ""), lider,
                         "{equipo} gana el partido", f"{{equipo}} gana por {t} pts al {corte}"))
        if k == 2:
            out.append(Senal("colista_pierde_cuarto", ("colista_pierde_cuarto", k, t, colista),
                             ("colista_pierde_cuarto", k, t, ""), colista,
                             "{equipo} pierde el 3.er o el 4.º cuarto",
                             f"{{equipo}} pierde por {t} pts al {corte}"))
    if linea:
        r = tramo_ritmo(pl + pv - linea * k / 4)
        sit = f"van {pl + pv} pts al {corte}; línea {linea:g} (ritmo {r})"
        out.append(Senal("total_mas", ("total_mas", k, r, ""), ("total_mas", k, r, ""), "local",
                         f"Más de {linea:g} puntos en el partido", sit))
        out.append(Senal("total_menos", ("total_menos", k, r, ""), ("total_menos", k, r, ""), "local",
                         f"Menos de {linea:g} puntos en el partido", sit))
    return out


def resultado(s: Senal, cl: list[int], cv: list[int], linea: float | None = None) -> bool | None:
    """¿Se cumplió la apuesta en el partido terminado? None si no aplica (p. ej. empate con la línea)."""
    yo, otro = (cl, cv) if s.lado == "local" else (cv, cl)
    if s.patron == "lider_gana":
        return sum(yo) > sum(otro)
    if s.patron == "colista_pierde_cuarto":
        return yo[2] < otro[2] or yo[3] < otro[3]
    total = sum(cl) + sum(cv)
    if not linea or total == linea:
        return None
    return total > linea if s.patron == "total_mas" else total < linea


TITULOS = {
    "lider_gana": "El que va ganando gana el partido",
    "colista_pierde_cuarto": "El que pierde al medio tiempo pierde el 3.er o 4.º cuarto",
    "total_mas": "Más puntos que la línea (según el ritmo)",
    "total_menos": "Menos puntos que la línea (según el ritmo)",
}


# ---------------------------------------------------------------- estadísticas del historial

class Histograma:
    """Distribución de puntos que faltan desde un corte hasta el final."""

    def __init__(self, conteo: Counter | dict | None = None):
        self.c = Counter({int(k): v for k, v in (conteo or {}).items()})
        self.n = sum(self.c.values())

    def prob_mas(self, x: float) -> float:
        return sum(v for k, v in self.c.items() if k > x) / self.n if self.n else 0.0

    def prob_menos(self, x: float) -> float:
        return sum(v for k, v in self.c.items() if k < x) / self.n if self.n else 0.0

    def linea_mas(self, p: float) -> float | None:
        """La línea x.5 más alta que se superó al menos en p de los casos."""
        if not self.n:
            return None
        mejor = None
        for x in range(min(self.c) - 1, max(self.c) + 1):
            if self.prob_mas(x + 0.5) >= p:
                mejor = x + 0.5
        return mejor

    def linea_menos(self, p: float) -> float | None:
        """La línea x.5 más baja que no se alcanzó al menos en p de los casos."""
        if not self.n:
            return None
        for x in range(min(self.c) - 1, max(self.c) + 1):
            if self.prob_menos(x + 0.5) >= p:
                return x + 0.5
        return None


def _tercil(valor: int, cortes: list[float]) -> str:
    if valor <= cortes[0]:
        return "bajo"
    return "medio" if valor <= cortes[1] else "alto"


def _cuantil(xs: list[int], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else 0


class Estadisticas:
    def __init__(self, partidos: list[dict]):
        self.partidos = [p for p in partidos if len(p["cl"]) >= 4 and len(p["cv"]) >= 4]
        por_temp = Counter(p["temporada"] for p in self.partidos)
        completas = [t for t, n in sorted(por_temp.items()) if n >= 300]
        # La temporada más reciente con suficientes partidos se usa para validar (fuera de muestra).
        self.temporada_validacion = completas[-1] if len(por_temp) >= 2 and completas else None
        self.temporadas = dict(sorted(por_temp.items()))
        self.conteo = {g: defaultdict(lambda: [0, 0]) for g in ("todo", "entreno", "valid")}
        self.cortes_total: dict[int, list[float]] = {}
        self.cortes_equipo: dict[int, list[float]] = {}
        self.hist_total: dict[str, dict[tuple, Counter]] = {g: defaultdict(Counter) for g in ("todo", "entreno", "valid")}
        self.hist_equipo: dict[str, dict[tuple, Counter]] = {g: defaultdict(Counter) for g in ("todo", "entreno", "valid")}
        self._calcular()

    def _grupos(self, p):
        g = ["todo"]
        if self.temporada_validacion:
            g.append("valid" if p["temporada"] == self.temporada_validacion else "entreno")
        return g

    def _calcular(self):
        for k in (1, 2, 3):
            tot = [sum(p["cl"][:k]) + sum(p["cv"][:k]) for p in self.partidos]
            eq = [sum(p["cl"][:k]) for p in self.partidos] + [sum(p["cv"][:k]) for p in self.partidos]
            self.cortes_total[k] = [_cuantil(tot, 1 / 3), _cuantil(tot, 2 / 3)]
            self.cortes_equipo[k] = [_cuantil(eq, 1 / 3), _cuantil(eq, 2 / 3)]
        for p in self.partidos:
            cl, cv, grupos = p["cl"], p["cv"], self._grupos(p)
            final = sum(cl) + sum(cv)
            for k in (1, 2, 3):
                for s in senales(cl, cv, k, p.get("linea")):
                    r = resultado(s, cl, cv, p.get("linea"))
                    if r is None:
                        continue
                    for g in grupos:
                        for clave in {s.clave, s.clave_general}:
                            c = self.conteo[g][clave]
                            c[0] += int(r)
                            c[1] += 1
                tk = sum(cl[:k]) + sum(cv[:k])
                for g in grupos:
                    self.hist_total[g][(k, _tercil(tk, self.cortes_total[k]))][final - tk] += 1
                    for yo in (cl, cv):
                        ek = sum(yo[:k])
                        self.hist_equipo[g][(k, _tercil(ek, self.cortes_equipo[k]))][sum(yo) - ek] += 1

    # --- consultas

    def tasa(self, s: Senal, minimo: int = MIN_MUESTRA, grupo: str = "todo") -> tuple[float, int, tuple]:
        """Probabilidad histórica de la señal; usa la situación sin local/visitante si hay pocos casos."""
        for clave in (s.clave, s.clave_general):
            a, n = self.conteo[grupo].get(clave, (0, 0))
            if n >= minimo:
                return a / n, n, clave
        a, n = self.conteo[grupo].get(s.clave_general, (0, 0))
        return (a / n if n else 0.0), n, s.clave_general

    def validacion(self, clave: tuple) -> dict | None:
        if not self.temporada_validacion:
            return None
        ae, ne = self.conteo["entreno"].get(clave, (0, 0))
        av, nv = self.conteo["valid"].get(clave, (0, 0))
        return dict(temporada=self.temporada_validacion, prob_entreno=round(ae / ne, 3) if ne else None,
                    n_entreno=ne, prob_valid=round(av / nv, 3) if nv else None, n_valid=nv)

    def lineas(self, k: int, total_k: int, puntos_equipo: dict[str, int], p: float) -> dict:
        """Líneas de puntos (partido y por equipo) que se cumplieron al menos en p de los casos."""
        h = Histograma(self.hist_total["todo"][(k, _tercil(total_k, self.cortes_total[k]))])
        out = dict(partido=self._lineas_de(h, total_k, p, ("total", k, _tercil(total_k, self.cortes_total[k]))),
                   equipos={})
        for lado, pts in puntos_equipo.items():
            t = _tercil(pts, self.cortes_equipo[k])
            he = Histograma(self.hist_equipo["todo"][(k, t)])
            out["equipos"][lado] = self._lineas_de(he, pts, p, ("equipo", k, t))
        return out

    def _lineas_de(self, h: Histograma, actual: int, p: float, clave: tuple) -> dict:
        lm, lmen = h.linea_mas(p), h.linea_menos(p)
        d = dict(actual=actual, n=h.n, mas=actual + lm if lm is not None else None,
                 menos=actual + lmen if lmen is not None else None,
                 prob_mas=round(h.prob_mas(lm), 3) if lm is not None else None,
                 prob_menos=round(h.prob_menos(lmen), 3) if lmen is not None else None,
                 restantes={str(k): v for k, v in sorted(h.c.items())})
        if self.temporada_validacion and lm is not None:
            # Línea calculada sin la última temporada y comprobada en ella.
            tipo, k, t = clave
            fuente = self.hist_total if tipo == "total" else self.hist_equipo
            he, hv = Histograma(fuente["entreno"][(k, t)]), Histograma(fuente["valid"][(k, t)])
            lme, lmene = he.linea_mas(p), he.linea_menos(p)
            d["validacion"] = dict(temporada=self.temporada_validacion, n_valid=hv.n,
                                   prob_mas=round(hv.prob_mas(lme), 3) if lme is not None and hv.n else None,
                                   prob_menos=round(hv.prob_menos(lmene), 3) if lmene is not None and hv.n else None)
        return d

    def patrones(self, umbral: float = UMBRAL, minimo: int = MIN_MUESTRA) -> list[dict]:
        """Todas las situaciones generales que cumplen el umbral, ordenadas por probabilidad."""
        out = []
        for clave, (a, n) in self.conteo["todo"].items():
            if clave[3] or n < minimo or a / n < umbral:
                continue
            patron, k, tr, _ = clave
            out.append(dict(patron=patron, titulo=TITULOS[patron], corte=NOMBRE_CORTE[k], k=k, tramo=tr,
                            prob=round(a / n, 3), n=n, cuota_minima=round(n / a, 2),
                            validacion=self.validacion(clave)))
        return sorted(out, key=lambda d: (d["patron"], d["k"], -d["prob"]))


def cargar_historial(ruta: Path = DATOS) -> dict:
    if ruta.exists():
        return json.loads(ruta.read_text(encoding="utf-8"))
    return {"partidos": [], "fechas": []}


_cache: dict = {}
_lock = threading.Lock()


def estadisticas(ruta: Path = DATOS) -> Estadisticas | None:
    """Estadísticas del historial guardado (se recalculan solo si el archivo cambia)."""
    if not ruta.exists():
        return None
    marca = (str(ruta), ruta.stat().st_mtime)
    with _lock:
        if _cache.get("marca") != marca:
            datos = cargar_historial(ruta)
            _cache.update(marca=marca, est=Estadisticas(datos["partidos"]), actualizado=datos.get("actualizado"))
        return _cache["est"]


# ---------------------------------------------------------------- partidos en vivo

def evaluar(p: dict, est: Estadisticas | None, umbral: float = UMBRAL, minimo: int = MIN_MUESTRA) -> dict:
    """Agrega al partido las señales del último corte jugado con su probabilidad histórica."""
    p = dict(p)
    k = min(p["cerrados"], 3)
    p["corte"] = NOMBRE_CORTE.get(k, "")
    p["senales"], p["alertas"], p["lineas"] = [], [], None
    if p["estado"] != "in" or k < 1 or est is None:
        return p
    cl, cv = p["local"]["cuartos"][:k], p["visita"]["cuartos"][:k]
    if len(cl) < k or len(cv) < k:
        return p
    nombres = {"local": p["local"]["nombre"], "visita": p["visita"]["nombre"]}
    for s in senales(cl, cv, k, p.get("linea")):
        prob, n, clave = est.tasa(s, minimo)
        rival = "visita" if s.lado == "local" else "local"
        d = dict(id=f'{p["id"]}-{k}-{s.patron}-{s.lado}', patron=s.patron, titulo=TITULOS[s.patron],
                 apuesta=s.apuesta.format(equipo=nombres[s.lado], rival=nombres[rival]),
                 situacion=s.situacion.format(equipo=nombres[s.lado]), corte=p["corte"],
                 prob=round(prob, 3), n=n, cuota_minima=round(1 / prob, 2) if prob else None,
                 validacion=est.validacion(clave))
        p["senales"].append(d)
        if n >= minimo and prob >= umbral:
            p["alertas"].append(d)
    pts = {"local": sum(cl), "visita": sum(cv)}
    p["lineas"] = est.lineas(k, pts["local"] + pts["visita"], pts, umbral)
    p["lineas"]["corte"] = p["corte"]
    return p


_vivo: dict = {}


def en_vivo(fecha: str | None = None, umbral: float = UMBRAL, minimo: int = MIN_MUESTRA) -> dict:
    clave = fecha or "hoy"
    ahora = time.time()
    if clave not in _vivo or ahora - _vivo[clave][0] > 20:  # no consultar ESPN más de cada 20 s
        _vivo[clave] = (ahora, marcador(fecha))
    est = estadisticas()
    partidos = [evaluar(p, est, umbral, minimo) for p in _vivo[clave][1]]
    return dict(partidos=partidos, historial=resumen_historial(est), umbral=umbral, minimo=minimo,
                consultado=datetime.now().isoformat(timespec="seconds"))


def resumen_historial(est: Estadisticas | None) -> dict:
    if est is None:
        return dict(partidos=0, temporadas={}, actualizado=None, temporada_validacion=None)
    return dict(partidos=len(est.partidos), temporadas=est.temporadas, actualizado=_cache.get("actualizado"),
                temporada_validacion=est.temporada_validacion)


# ---------------------------------------------------------------- descarga del historial

def fechas_temporada(temporada: int, hasta: date) -> list[str]:
    """Del 1 de octubre al 30 de junio (temporada regular, play-in y playoffs)."""
    d, fin = date(temporada - 1, 10, 1), min(date(temporada, 6, 30), hasta)
    out = []
    while d <= fin:
        out.append(d.strftime("%Y%m%d"))
        d += timedelta(days=1)
    return out


def actualizar(temporadas: int = 3, ruta: Path = DATOS, pausa: float = 0.25) -> dict:
    """Descarga los días que faltan de las últimas `temporadas` temporadas y guarda el historial."""
    datos = cargar_historial(ruta)
    por_id = {p["id"]: p for p in datos["partidos"]}
    hechas = set(datos.get("fechas", []))
    hoy = datetime.utcnow().date()
    actual = temporada_de(hoy.strftime("%Y%m%d"))
    pendientes = [f for t in range(actual - temporadas + 1, actual + 1)
                  for f in fechas_temporada(t, hoy - timedelta(days=1)) if f not in hechas]
    # Los últimos 3 días se vuelven a revisar por si un partido terminó tarde.
    pendientes += [f for f in sorted(hechas)[-3:] if f not in pendientes]
    errores = 0
    for i, f in enumerate(pendientes, 1):
        try:
            for p in marcador(f):
                if es_valido_historial(p):
                    por_id[p["id"]] = compactar(p)
            hechas.add(f)
        except Exception as e:  # noqa: BLE001 — un día con error no detiene la descarga
            errores += 1
            print(f"  {f}: {e}")
        if i % 30 == 0:
            print(f"  {i}/{len(pendientes)} días revisados, {len(por_id)} partidos")
        time.sleep(pausa)
    minimo = temporada_de(hoy.strftime("%Y%m%d")) - temporadas + 1
    partidos = sorted((p for p in por_id.values() if p["temporada"] >= minimo), key=lambda p: (p["fecha"], p["id"]))
    salida = dict(actualizado=datetime.utcnow().isoformat(timespec="seconds") + "Z",
                  fechas=sorted(f for f in hechas if temporada_de(f) >= minimo), partidos=partidos)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(salida, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return dict(dias=len(pendientes), errores=errores, partidos=len(partidos))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m comparam.nba")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("actualizar", help="descarga el historial de ESPN")
    a.add_argument("--temporadas", type=int, default=3)
    b = sub.add_parser("patrones", help="lista los patrones que cumplen el umbral")
    b.add_argument("--umbral", type=float, default=UMBRAL)
    b.add_argument("--minimo", type=int, default=MIN_MUESTRA)
    args = ap.parse_args(argv)
    if args.cmd == "actualizar":
        print(actualizar(args.temporadas))
        return
    est = estadisticas()
    if est is None:
        print("No hay historial. Corre primero: python -m comparam.nba actualizar")
        return
    print(f"{len(est.partidos)} partidos, temporadas {est.temporadas}\n")
    for d in est.patrones(args.umbral, args.minimo):
        v = d["validacion"] or {}
        val = f'  | temp. {v["temporada"]}: {v["prob_valid"]:.0%} de {v["n_valid"]}' if v.get("prob_valid") is not None else ""
        print(f'{d["prob"]:.0%} ({d["n"]:>4})  cuota mín. {d["cuota_minima"]:<5} {d["titulo"]} · {d["corte"]} · {d["tramo"]}{val}')


if __name__ == "__main__":
    main()
