#!/usr/bin/env python3
"""Guarda cada día el boletín de aludes de Aragón para una microrregión y la previsión de Open-Meteo para Astún.

- dias/AAAA-MM-DD.json: el boletín de ese día (resumido) y la previsión que se dio la víspera.
- aludes.json: lo que lee el widget (hoy, mañana, los días siguientes y el historial).
Solo usa la biblioteca estándar de Python.
"""
import datetime, html, json, os, re, sys, time, urllib.error, urllib.request, zoneinfo

REGION, NOMBRE = "ES-AR-03", "Aspe-Somport"
BOLETIN = "https://static-aludes.aragon.es/bulletins/{d}/{d}_ES-AR_es_CAAMLv6.json"
ULTIMO = "https://static-aludes.aragon.es/bulletins/latest/ES-AR_es_CAAMLv6.json"
TIEMPO = ("https://api.open-meteo.com/v1/forecast?latitude=42.81&longitude=-0.51&elevation=1660"   # Astún, 1660 m
          "&daily=weather_code,temperature_2m_max,temperature_2m_min,snowfall_sum,precipitation_probability_max,wind_speed_10m_max,wind_gusts_10m_max"
          "&timezone=Europe%2FMadrid&forecast_days=7")


def cielo(c):
    if c is None: return None
    if c == 0: return "Despejado"
    if c <= 2: return "Poco nuboso"
    if c == 3: return "Cubierto"
    if c <= 48: return "Niebla"
    if c in (56, 57, 66, 67): return "Lluvia helada"
    if c <= 57: return "Llovizna"
    if c <= 65: return "Lluvia"
    if c <= 77: return "Nevadas"
    if c <= 82: return "Chubascos"
    if c <= 86: return "Chubascos de nieve"
    return "Tormenta"


def prevision(dato):
    """La previsión diaria de Open-Meteo, día a día, con las mismas claves de antes."""
    d, out = dato["daily"], {}
    r = lambda k, i: None if d[k][i] is None else round(d[k][i])
    for i, f in enumerate(d["time"]):
        out[f] = {"tmax": r("temperature_2m_max", i), "tmin": r("temperature_2m_min", i), "cielo": cielo(d["weather_code"][i]),
                  "nieve": None if d["snowfall_sum"][i] is None else round(d["snowfall_sum"][i], 1), "viento": r("wind_speed_10m_max", i),
                  "rachas": r("wind_gusts_10m_max", i), "prob": r("precipitation_probability_max", i), "fuente": "Open-Meteo"}
    return out
INICIO = datetime.date(2026, 11, 15)          # antes de esto no se busca en el archivo
NIVEL = {"low": 1, "moderate": 2, "considerable": 3, "high": 4, "very_high": 5}
AGENTE = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
AQUI = os.path.dirname(os.path.abspath(__file__))


def bajar(url):
    req = urllib.request.Request(url, headers={"User-Agent": AGENTE, "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
                                               "Accept-Language": "es-ES,es;q=0.9"})
    for intento in range(3):   # a veces un servidor tarda: se reintenta
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
            if intento == 2 or e.code < 500: raise
        except (urllib.error.URLError, TimeoutError):
            if intento == 2: raise
        time.sleep(10)


def texto(v):
    if not v: return ""
    v = re.sub(r"<br\s*/?>", "\n", v)
    v = html.unescape(re.sub(r"<[^>]+>", "", v))
    return "\n".join(l.strip() for l in v.splitlines() if l.strip())


def cota(e):
    e = e or {}
    return {"desde": e.get("lowerBound"), "hasta": e.get("upperBound")}


def resumir(caaml):
    """De todo el boletín de Aragón, lo de nuestra microrregión."""
    for b in caaml.get("bulletins", []):
        if not any(r.get("regionID") == REGION for r in b.get("regions", [])): continue
        dia = (b.get("customData", {}).get("ALBINA", {}).get("mainDate")
               or b["validTime"]["endTime"][:10])
        niveles = [{"nivel": NIVEL.get(r.get("mainValue"), 0), "periodo": r.get("validTimePeriod", "all_day"), **cota(r.get("elevation"))}
                   for r in b.get("dangerRatings", [])]
        problemas = [{"tipo": p.get("problemType"), "orientaciones": p.get("aspects", []), "periodo": p.get("validTimePeriod", "all_day"),
                      "tamano": p.get("avalancheSize"), "frecuencia": p.get("frequency"), "estabilidad": p.get("snowpackStability"),
                      "clase": p.get("customData", {}).get("ALBINA", {}).get("avalancheType"), "nivel": NIVEL.get(p.get("dangerRatingValue"), 0),
                      **cota(p.get("elevation"))} for p in b.get("avalancheProblems", [])]
        tend = (b.get("tendency") or [{}])[0]
        act = b.get("avalancheActivity") or {}
        return {
            "fecha": dia, "zona": NOMBRE, "publicado": b.get("publicationTime"),
            "max": max([n["nivel"] for n in niveles] or [0]),
            "niveles": niveles, "problemas": problemas,
            "titular": texto(act.get("highlights")),
            "actividad": texto(act.get("comment")),
            "manto": texto((b.get("snowpackStructure") or {}).get("comment")),
            "consejo": texto((b.get("travelAdvisory") or {}).get("comment")),
            "tendencia": {"tipo": tend.get("tendencyType"), "texto": texto(tend.get("highlights")),
                          "fecha": ((tend.get("validTime") or {}).get("endTime") or "")[:10]} if tend else None,
        }
    return None


def leer_json(ruta, defecto=None):
    try:
        with open(ruta, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return defecto


def guardar(ruta, dato):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f: json.dump(dato, f, ensure_ascii=False, indent=1)


def main():
    hoy = datetime.datetime.now(zoneinfo.ZoneInfo("Europe/Madrid")).date()
    carpeta = os.path.join(AQUI, "dias")
    try:   # si la previsión falla, se guarda igualmente el boletín
        previsto = prevision(json.loads(bajar(TIEMPO)))
    except Exception as e:
        print("Open-Meteo no responde:", e)
        previsto = {}

    # El boletín vigente y el de hoy (a veces se corrige por la mañana), y los días que falten del archivo.
    nuevos = {}
    ultimo = bajar(ULTIMO)
    if ultimo:
        r = resumir(json.loads(ultimo))
        if r: nuevos[r["fecha"]] = r
    d = INICIO
    while d <= hoy:
        f = d.isoformat()
        if f not in nuevos and (d >= hoy - datetime.timedelta(days=1) or not os.path.exists(os.path.join(carpeta, f + ".json"))):
            raw = bajar(BOLETIN.format(d=f))
            r = resumir(json.loads(raw)) if raw else None
            if r: nuevos[f] = r
        d += datetime.timedelta(days=1)

    for f, r in nuevos.items():
        ruta = os.path.join(carpeta, f + ".json")
        viejo = leer_json(ruta, {})
        # La previsión del día se guarda una vez, la víspera o el mismo día, y no se cambia después.
        r["tiempo"] = viejo.get("tiempo") or (previsto.get(f) if f >= hoy.isoformat() else None)
        r["tiempo_de"] = viejo.get("tiempo_de") or (hoy.isoformat() if r["tiempo"] else None)
        guardar(ruta, r)

    # Lo que lee el widget.
    todos = sorted(n[:-5] for n in os.listdir(carpeta) if n.endswith(".json"))
    detalle = {}
    for f in todos[-3:]:
        detalle[f] = leer_json(os.path.join(carpeta, f + ".json"))
    ultimo_dia = todos[-1] if todos else hoy.isoformat()
    futuro = []
    for f, t in sorted(previsto.items()):
        if f <= ultimo_dia: continue
        futuro.append({"fecha": f, "tiempo": {k: t[k] for k in ("tmax", "tmin", "cielo", "nieve", "viento", "rachas", "prob")}})
        if len(futuro) == 4: break
    historial = []
    for f in reversed(todos):
        r = leer_json(os.path.join(carpeta, f + ".json"), {})
        t = r.get("tiempo") or {}
        historial.append({"fecha": f, "max": r.get("max", 0),
                          "niveles": sorted({n["nivel"] for n in r.get("niveles", [])}),
                          "nieve": t.get("nieve"), "tmax": t.get("tmax"), "tmin": t.get("tmin")})
    guardar(os.path.join(AQUI, "aludes.json"), {
        "at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "zona": NOMBRE, "region": REGION, "detalle": detalle, "futuro": futuro, "historial": historial[:150],
    })
    print(NOMBRE, "días guardados:", len(todos), "nuevos:", sorted(nuevos), "previsión:", len(previsto))


if __name__ == "__main__":
    sys.exit(main())
