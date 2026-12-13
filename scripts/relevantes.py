"""Arma relevantes.json para el orden "Más relevantes" de la web.

Lee de la API de GoatCounter (fogon.goatcounter.com) los eventos ver-<producto> y
carrito-<producto> de los últimos 60 días y ordena por carrito x 3 + ver
(empate: más veces al carrito). Guarda solo el orden, nunca las cifras.
Si hay menos de 10 eventos o la API falla, no toca el archivo anterior.
Lo corre .github/workflows/relevantes.yml todos los lunes.
"""
import datetime
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

TOKEN = os.environ.get("GOATCOUNTER_TOKEN", "").strip()
if not TOKEN:
    sys.exit("Falta el secret GOATCOUNTER_TOKEN")

BASE = "https://fogon.goatcounter.com/api/v0/stats/hits"
DIAS = 60
end = datetime.date.today()
start = end - datetime.timedelta(days=DIAS)

def pedir(url):
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + TOKEN,
        "Content-Type": "application/json",
        "User-Agent": "fogon-relevantes/1.0",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        cuerpo = e.read().decode("utf-8", "replace")[:500]
        print(f"GoatCounter respondió {e.code} en {url}\n{cuerpo}")
        diagnostico()
        sys.exit(1)


def diagnostico():
    """Prueba otras rutas para saber si falla la clave, la ruta o el sitio.
    El repo es público: solo muestra códigos y mensajes de error, nunca datos de la cuenta ni la clave."""
    print(f"Clave: {len(TOKEN)} caracteres" + (" (tiene espacios adentro)" if any(c.isspace() for c in TOKEN) else ""))
    hoy = datetime.date.today().isoformat()
    pruebas = [
        ("me (con clave)", "https://fogon.goatcounter.com/api/v0/me", True),
        ("total (con clave)", f"https://fogon.goatcounter.com/api/v0/stats/total?start={hoy}&end={hoy}", True),
        ("hits (sin clave)", BASE + "?limit=1", False),
        ("sitio", "https://fogon.goatcounter.com/", False),
    ]
    for nombre, url, con_clave in pruebas:
        h = {"User-Agent": "fogon-relevantes/1.0"}
        if con_clave:
            h["Authorization"] = "Bearer " + TOKEN
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30) as r:
                print(f"  {nombre}: {r.status}")
        except urllib.error.HTTPError as e:
            print(f"  {nombre}: {e.code} {e.read().decode('utf-8', 'replace')[:150]}")
        except Exception as e:
            print(f"  {nombre}: {type(e).__name__}")


ver, carrito, vistos = {}, {}, []
while True:
    q = {"start": start.isoformat(), "end": end.isoformat(), "limit": 100}
    if vistos:
        q["exclude_paths"] = ",".join(map(str, vistos))
    data = pedir(BASE + "?" + urllib.parse.urlencode(q))
    hits = data.get("hits") or []
    for h in hits:
        vistos.append(h["path_id"])
        m = re.match(r"^/?(?:evento/)?(ver|carrito)-([a-z0-9_]+)$", h.get("path", ""))
        if m:
            d = ver if m.group(1) == "ver" else carrito
            d[m.group(2)] = d.get(m.group(2), 0) + int(h.get("count", 0))
    if not data.get("more") or not hits:
        break

total = sum(ver.values()) + sum(carrito.values())
if total < 10:
    print(f"Pocos datos ({total} eventos en {DIAS} días): se deja el archivo anterior")
    sys.exit(0)

prods = set(ver) | set(carrito)
orden = sorted(prods, key=lambda p: (-(carrito.get(p, 0) * 3 + ver.get(p, 0)), -carrito.get(p, 0), p))
with open("relevantes.json", "w", encoding="utf-8") as f:
    json.dump({"actualizado": end.isoformat(), "dias": DIAS, "orden": orden}, f, ensure_ascii=False, indent=1)
    f.write("\n")
print("Orden nuevo:", ", ".join(orden))
