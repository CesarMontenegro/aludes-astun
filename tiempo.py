"""Lee la previsión de eltiempo.es para Astún (página de 14 días) y la resume por día."""
import re, html, datetime

MESES = {"ENE": 1, "FEB": 2, "MAR": 3, "ABR": 4, "MAY": 5, "JUN": 6, "JUL": 7, "AGO": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DIC": 12}


def _num(txt, etiqueta):
    m = re.search(r'>\s*' + etiqueta + r'\s*</p>\s*<p[^>]*>.*?</i>\s*(?:<span[^>]*data-speed="(-?[\d.,]+)"[^>]*>[^<]*</span>|(-?[\d.,]+))', txt, re.S)
    if m: return float((m.group(1) or m.group(2)).replace(',', '.'))
    return None


def leer(pagina, hoy):
    """Devuelve {"AAAA-MM-DD": {...}} con lo previsto para cada día."""
    dias = {}
    # Cabecera: un <th> por día con su máxima y su mínima.
    for m in re.finditer(r'<th scope="col">\s*<span class="text-poppins-bold">\s*([^<]+?)\s*</span>\s*<div class="datetime">\s*<span[^>]*>\s*(\d+)\s+([A-Z]{3})\s*</span>.*?data-temperature="(-?\d+)".*?data-temperature="(-?\d+)"', pagina, re.S):
        _, d, mes, tmax, tmin = m.groups()
        f = _fecha(int(d), MESES.get(mes, 0), hoy)
        if f: dias.setdefault(f, {"tmax": int(tmax), "tmin": int(tmin), "franjas": []})
    # Cada celda de la tabla abre una ficha con el detalle de esa hora.
    for m in re.finditer(r'<td class="modal_trigger temperature">(.*?)</article>', pagina, re.S):
        c = m.group(1)
        cab = re.search(r'(\d+) de ([A-Z]{3})</span>\s*<span[^>]*>[^<]*?a las (\d\d:\d\d)', c)
        if not cab: continue
        f = _fecha(int(cab.group(1)), MESES.get(cab.group(2), 0), hoy)
        if not f: continue
        cielo = re.search(r'<img [^>]*alt="([^"]*)"', c)
        t = re.search(r'data-temperature="(-?\d+)"', c)
        dias.setdefault(f, {"franjas": []})["franjas"].append({
            "hora": cab.group(3),
            "cielo": html.unescape(cielo.group(1)) if cielo else "",
            "icono": re.search(r'/svg/\d+/([a-z0-9]+)\.svg', c).group(1) if re.search(r'/svg/\d+/([a-z0-9]+)\.svg', c) else "",
            "t": int(t.group(1)) if t else None,
            "viento": _num(c, "Viento"), "rachas": _num(c, "Rachas"),
            "lluvia": _num(c, "Lluvia"), "nieve": _num(c, "Nieve"),
            "nubes": _num(c, "Nubes"), "prob": _num(c, r"Prob\. de precipitación"),
        })
    out = {}
    for f, d in sorted(dias.items()):
        fr = d.get("franjas", [])
        if not fr and "tmax" not in d: continue
        mitad = next((x for x in fr if x["hora"] >= "12:00"), fr[0] if fr else None)
        out[f] = {
            "tmax": d.get("tmax"), "tmin": d.get("tmin"),
            "cielo": mitad["cielo"] if mitad else "",
            "nieve": round(sum(x["nieve"] or 0 for x in fr), 1) if fr else None,
            "lluvia": round(sum(x["lluvia"] or 0 for x in fr), 1) if fr else None,
            "viento": max((x["viento"] or 0 for x in fr), default=None) if fr else None,
            "rachas": max((x["rachas"] or 0 for x in fr), default=None) if fr else None,
            "prob": max((x["prob"] or 0 for x in fr), default=None) if fr else None,
            "franjas": [{k: x[k] for k in ("hora", "cielo", "t", "nieve", "viento", "rachas")} for x in fr],
        }
    return out


def _fecha(d, mes, hoy):
    if not mes: return None
    for anio in (hoy.year, hoy.year + 1, hoy.year - 1):
        try: f = datetime.date(anio, mes, d)
        except ValueError: continue
        if -40 <= (f - hoy).days <= 20: return f.isoformat()
    return None
