"""
Extractor de datos públicos de MediPort (Puerto de Veracruz) para el
dashboard ejecutivo de Grupo CSI.

Lee cuatro tableros públicos:
  - Buques programados  -> estatus "Por arribar"
  - Buques atracados    -> estatus "Atracado"
  - Buques fondeados    -> estatus "Fondeado"
  - Bitácora del puerto -> puerto abierto / cerrado por bahía

y guarda el resultado en data/buques.json y data/buques.csv.

Además lleva dos registros históricos que se acumulan y nunca se borran:
  - data/historico_buques.csv  (un renglón por viaje)
  - data/historico_puerto.csv  (cada apertura y cierre del puerto)
  - data/muelles.csv           (todos los muelles vistos, para marcar los libres)
El histórico de buques también se completa con la página "Histórico de
buques" de MediPort. Para llenar meses anteriores, corre la tarea a mano
con la fecha de inicio (variable HISTORICO_DESDE, formato dd/mm/aaaa).

Las tablas de MediPort se dibujan con JavaScript, por eso se usa un
navegador automático (Playwright con Chromium).
"""

import csv
import json
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = "https://www.mediport.com.mx/tableroOperativo/TablerosPublicos/"
PAGINAS = {
    "programados": BASE + "programados.aspx",
    "atracados": BASE + "atracados.aspx",
    "fondeados": BASE + "fondeados.aspx",
    "bitacora": BASE + "bitacoraBahiaPublica.aspx",
    "historico": BASE + "Historico.aspx",
}
ZONA = ZoneInfo("America/Mexico_City")
CARPETA = Path(__file__).resolve().parent / "data"

# Palabras que identifican embarcaciones de servicio (remolcadores,
# reparaciones, barcazas). El dashboard puede ocultarlas.
PALABRAS_SERVICIO = ("REMOL", "ABANDERAMIENTO", "REPARACION", "BARCAZA")
MUELLES_SERVICIO = ("REP.", "DIQUE")


# ----------------------------------------------------------------------
# Limpieza de textos
# ----------------------------------------------------------------------
def limpiar(texto):
    return re.sub(r"\s+", " ", (texto or "")).strip()


def limpiar_buque(nombre):
    # "LE HAVRE EXPRES ( Reg.0)" -> "LE HAVRE EXPRES"
    return limpiar(re.sub(r"\(\s*Reg\.?\s*\d*\s*\)", "", nombre or ""))


def limpiar_muelle(muelle):
    # "13 BAHIA NORTE / 14 BAHIA NORTE *" -> "13 BAHIA NORTE / 14 BAHIA NORTE"
    return limpiar((muelle or "").replace("*", ""))


def limpiar_terminal(texto):
    # "CICE/SSA/WST/" -> "CICE, SSA, WST"
    partes = [limpiar(p) for p in (texto or "").split("/") if limpiar(p)]
    return ", ".join(dict.fromkeys(partes))


def a_numero(texto):
    try:
        return float(str(texto).replace(",", ""))
    except (TypeError, ValueError):
        return None


def es_servicio(carga, muelle):
    carga = (carga or "").upper()
    muelle = (muelle or "").upper()
    return any(p in carga for p in PALABRAS_SERVICIO) or muelle.startswith(MUELLES_SERVICIO)


def filas_a_dicts(tabla):
    """Convierte {'encabezados': [...], 'filas': [[...]]} en una lista de dicts."""
    enc = [limpiar(h).upper() for h in tabla["encabezados"]]
    salida = []
    for fila in tabla["filas"]:
        if len(fila) < len(enc):
            fila = fila + [""] * (len(enc) - len(fila))
        salida.append({enc[i]: limpiar(fila[i]) for i in range(len(enc))})
    return salida


# ----------------------------------------------------------------------
# Conversión de cada tablero al formato del dashboard
# ----------------------------------------------------------------------
def convertir_programados(tabla):
    buques = []
    for f in filas_a_dicts(tabla):
        carga = f.get("DESCRIPCION_CARGA", "")
        muelle = limpiar_muelle(f.get("MUELLE", ""))
        buques.append({
            "estatus": "Por arribar",
            "viaje": f.get("VIAJE", ""),
            "buque": limpiar_buque(f.get("BUQUE", "")),
            "muelle": muelle or "Por asignar",
            "terminal": limpiar_terminal(f.get("PERMISIONARIA", "")) or "Por asignar",
            "naviera": f.get("NAVIERA", ""),
            "carga": carga,
            "eta": limpiar(f"{f.get('F_ETA', '')} {f.get('H_ETA', '')}"),
            "etf": f.get("ETF", ""),
            "atraque": "",
            "pais": f.get("PAIS", ""),
            "eslora_m": a_numero(f.get("ESLORA")),
            "calado_m": a_numero(f.get("CALADO")),
            "toneladas": "",
            "motivo_fondeo": "",
            "servicio": es_servicio(carga, muelle),
        })
    return buques


def convertir_atracados(tabla):
    buques = []
    for f in filas_a_dicts(tabla):
        carga = f.get("DESCRIPCION", "")
        muelle = limpiar_muelle(f.get("MUELLE", ""))
        buques.append({
            "estatus": "Atracado",
            "viaje": f.get("VIAJE", ""),
            "buque": limpiar_buque(f.get("BUQUE", "")),
            "muelle": muelle,
            "terminal": limpiar_terminal(f.get("MANIOBRISTA", "")),
            "naviera": f.get("NAVIERA", ""),
            "carga": carga,
            "eta": f.get("ETA", ""),
            "etf": f.get("ETF", ""),
            "atraque": f.get("ATRAQUE", ""),
            "pais": "",
            "eslora_m": a_numero(f.get("ESLORA")),
            "calado_m": a_numero(f.get("CALADO")),
            "toneladas": f.get("TONELADAS", ""),
            "motivo_fondeo": "",
            "servicio": es_servicio(carga, muelle),
        })
    return buques


def convertir_fondeados(tabla):
    buques = []
    for f in filas_a_dicts(tabla):
        carga = f.get("CARGA", "")
        buques.append({
            "estatus": "Fondeado",
            "viaje": f.get("VIAJE", ""),
            "buque": limpiar_buque(f.get("BUQUE", "")),
            "muelle": "Fondeadero",
            "terminal": "Por asignar",
            "naviera": f.get("AGENCIA", ""),
            "carga": carga,
            "eta": f.get("FECHA", ""),  # fecha en que fondeó
            "etf": "",
            "atraque": "",
            "pais": "",
            "eslora_m": None,
            "calado_m": None,
            "toneladas": "",
            "motivo_fondeo": f.get("MOTIVO DE FONDEO", ""),
            "servicio": es_servicio(carga, ""),
        })
    return buques


def _fecha_evento(e):
    try:
        return datetime.strptime(f"{e['fecha']} {e['hora']}", "%d/%m/%Y %H:%M")
    except ValueError:
        return datetime.min


def convertir_bitacora(tabla):
    """Toma el evento más reciente de navegación mayor de cada bahía."""
    eventos = []
    for f in filas_a_dicts(tabla):
        eventos.append({
            "bahia": f.get("BAHIA", ""),
            "evento": f.get("EVENTO", ""),
            "motivo": f.get("MOTIVO", ""),
            "fecha": f.get("FECHA", ""),
            "hora": f.get("HORA", ""),
        })
    eventos.sort(key=_fecha_evento, reverse=True)

    bahias = {}
    for e in eventos:
        if "NAVEGACION MAYOR" not in e["evento"].upper():
            continue
        if e["bahia"] in bahias:
            continue
        e["abierto"] = e["evento"].upper().startswith("APERTURA")
        bahias[e["bahia"]] = e

    if not bahias:
        estatus = "DESCONOCIDO"
    elif all(b["abierto"] for b in bahias.values()):
        estatus = "ABIERTO"
    elif not any(b["abierto"] for b in bahias.values()):
        estatus = "CERRADO"
    else:
        estatus = "PARCIAL"

    return {
        "estatus": estatus,
        "bahias": list(bahias.values()),
        "ultimos_eventos": eventos[:10],
    }


# ----------------------------------------------------------------------
# Lectura con el navegador
# ----------------------------------------------------------------------
JS_LEER_TABLA = """
t => {
  const trs = [...t.querySelectorAll('tr')];
  const enc = trs.find(tr => tr.querySelector('th'));
  return {
    encabezados: enc ? [...enc.querySelectorAll('th, td')].map(x => x.innerText.trim()) : [],
    filas: trs.filter(tr => tr !== enc && tr.querySelector('td'))
              .map(tr => [...tr.querySelectorAll('td, th')].map(x => x.innerText.trim()))
              .filter(f => f.length > 1)
  };
}
"""


def buscar_tabla(page, encabezado):
    """Devuelve la tabla de la página que contiene ese encabezado."""
    tablas = page.locator("table")
    for i in range(tablas.count()):
        t = tablas.nth(i)
        textos = [limpiar(x).upper() for x in t.locator("th").all_inner_texts()]
        if encabezado in textos:
            return t
    raise RuntimeError(f"No se encontró una tabla con la columna {encabezado}")


def leer_con_paginas(page, tabla, max_paginas=30):
    """Lee todas las páginas de una tabla con paginación « 1 2 » de MediPort."""
    datos = tabla.evaluate(JS_LEER_TABLA)
    vistas = {tuple(f) for f in datos["filas"]}
    contenedor = tabla.locator("xpath=ancestor::*[.//a[normalize-space()='»']][1]")
    if contenedor.count() == 0:
        return datos

    for _ in range(max_paginas):
        siguiente = contenedor.locator("a", has_text="»").first
        if siguiente.count() == 0 or not siguiente.is_visible():
            break
        siguiente.click()
        page.wait_for_timeout(1000)
        nuevas = [f for f in tabla.evaluate(JS_LEER_TABLA)["filas"] if tuple(f) not in vistas]
        if not nuevas:
            break
        for f in nuevas:
            vistas.add(tuple(f))
        datos["filas"].extend(nuevas)
    return datos


def leer_bitacora(page, tabla, max_paginas=4):
    """La bitácora usa otra paginación (flechas ‹ ›). Lee las primeras páginas."""
    datos = tabla.evaluate(JS_LEER_TABLA)
    vistas = {tuple(f) for f in datos["filas"]}
    for _ in range(max_paginas - 1):
        boton = page.locator(
            "button[aria-label*='Next' i], button[aria-label*='Siguiente' i], "
            "button[title*='Next' i], button[title*='Siguiente' i]"
        ).first
        if boton.count() == 0 or not boton.is_enabled():
            break
        boton.click()
        page.wait_for_timeout(1000)
        nuevas = [f for f in tabla.evaluate(JS_LEER_TABLA)["filas"] if tuple(f) not in vistas]
        if not nuevas:
            break
        for f in nuevas:
            vistas.add(tuple(f))
        datos["filas"].extend(nuevas)
    return datos


def abrir(page, url, encabezado):
    page.goto(url, wait_until="domcontentloaded", timeout=90_000)
    page.wait_for_selector(f"th:has-text('{encabezado}')", timeout=90_000)
    page.wait_for_timeout(1500)  # tiempo para que termine de llenar la tabla
    return buscar_tabla(page, encabezado)


# ----------------------------------------------------------------------
# Página "Histórico de buques" de MediPort
# ----------------------------------------------------------------------
def fecha_historico(texto):
    """'04/12/2026 11:00:00 p. m.' -> '2026-12-04 23:00'"""
    t = limpiar(texto).lower().replace(".", "").replace(" ", "")
    m = re.match(r"(\d{2}/\d{2}/\d{4})(\d{1,2}):(\d{2})(?::\d{2})?(am|pm)?", t)
    if not m:
        return a_iso(texto)
    fecha, hora, minuto, ampm = m.groups()
    hora = int(hora)
    if ampm == "pm" and hora < 12:
        hora += 12
    if ampm == "am" and hora == 12:
        hora = 0
    return a_iso(f"{fecha} {hora:02d}:{minuto}")


def convertir_historico_mediport(tabla):
    salida = []
    for f in filas_a_dicts(tabla):
        viaje = f.get("VID", "")
        if not viaje:
            continue
        salida.append({
            "viaje": viaje,
            "buque": limpiar_buque(f.get("NOMBRE", "") or f.get("ID", "")),
            "pais": f.get("PAIS", ""),
            "eslora_m": a_numero(f.get("ESLORA")),
            "trb": f.get("TRB", ""),
            "terminal": limpiar_terminal(f.get("MANIOBRISTA", "")),
            "naviera": f.get("NAVIERA", ""),
            "eta": fecha_historico(f.get("ETA", "")),
            "etf": fecha_historico(f.get("ETF", "")),
        })
    return salida


JS_TABLA_HISTORICO = """() => {
  const t = [...document.querySelectorAll('table')].find(x => x.innerText.includes('TRB'));
  return t ? t.innerHTML : '';
}"""


def leer_historico_mediport(page, desde, hasta, errores, dias_por_busqueda=7):
    """Busca en la página Histórico de MediPort por bloques de fechas."""
    page.goto(PAGINAS["historico"], wait_until="domcontentloaded", timeout=90_000)
    page.wait_for_selector("input[placeholder='Fecha Inicial']", timeout=90_000)
    filas = []
    inicio = desde
    while inicio <= hasta:
        fin = min(inicio + timedelta(days=dias_por_busqueda - 1), hasta)
        page.fill("input[placeholder='Fecha Inicial']", inicio.strftime("%d/%m/%Y"))
        page.fill("input[placeholder='Fecha Final']", fin.strftime("%d/%m/%Y"))
        page.keyboard.press("Escape")
        antes = page.evaluate(JS_TABLA_HISTORICO)
        page.get_by_role("button", name="Buscar").click()
        # Esperar a que MediPort cambie la tabla con los resultados nuevos.
        try:
            page.wait_for_function(f"prev => ({JS_TABLA_HISTORICO})() !== prev", arg=antes, timeout=45_000)
        except Exception:
            pass  # si no cambió (p. ej. 0 resultados dos veces seguidas), se lee lo que haya
        page.wait_for_timeout(1500)
        try:
            tabla = buscar_tabla(page, "TRB")
            nuevas = convertir_historico_mediport(leer_con_paginas(page, tabla))
            filas.extend(nuevas)
            print(f"    histórico {inicio:%d/%m/%Y}-{fin:%d/%m/%Y}: {len(nuevas)}")
        except Exception as e:
            print(f"    histórico {inicio:%d/%m/%Y}-{fin:%d/%m/%Y}: error {e}", file=sys.stderr)
            errores.append(f"historico {inicio:%d/%m/%Y}-{fin:%d/%m/%Y}: {str(e)[:120]}")
        inicio = fin + timedelta(days=1)
    return filas


# ----------------------------------------------------------------------
# Extracción completa
# ----------------------------------------------------------------------
def extraer(paginas_bitacora=4, historico_desde=None):
    from playwright.sync_api import sync_playwright

    resultado = {"buques": [], "puerto": None, "errores": [], "leidas": [],
                 "historico_mediport": []}
    with sync_playwright() as p:
        navegador = p.chromium.launch()
        page = navegador.new_page(locale="es-MX", timezone_id="America/Mexico_City")

        tareas = [
            ("programados", "MUELLE", leer_con_paginas, convertir_programados),
            ("atracados", "MANIOBRISTA", leer_con_paginas, convertir_atracados),
            ("fondeados", "MOTIVO DE FONDEO", leer_con_paginas, convertir_fondeados),
            ("bitacora", "EVENTO",
             lambda pg, t: leer_bitacora(pg, t, max_paginas=paginas_bitacora),
             lambda d: {"tabla": d, **convertir_bitacora(d)}),
        ]
        for nombre, encabezado, lector, convertidor in tareas:
            try:
                tabla = abrir(page, PAGINAS[nombre], encabezado)
                datos = convertidor(lector(page, tabla))
                if nombre == "bitacora":
                    resultado["puerto"] = datos
                else:
                    resultado["buques"].extend(datos)
                resultado["leidas"].append(nombre)
                print(f"OK  {nombre}")
            except Exception as e:  # una página caída no detiene a las demás
                print(f"ERR {nombre}: {e}", file=sys.stderr)
                resultado["errores"].append(f"{nombre}: {e}")

        # Histórico de MediPort: en cada corrida, los últimos 3 días;
        # en una corrida manual con HISTORICO_DESDE, desde esa fecha.
        hoy = datetime.now(ZONA).replace(tzinfo=None)
        desde = historico_desde or (hoy - timedelta(days=3))
        try:
            resultado["historico_mediport"] = leer_historico_mediport(page, desde, hoy, resultado["errores"])
            print(f"OK  historico ({len(resultado['historico_mediport'])} renglones)")
        except Exception as e:
            print(f"ERR historico: {e}", file=sys.stderr)
            resultado["errores"].append(f"historico: {e}")
        navegador.close()
    return resultado


# ----------------------------------------------------------------------
# Registros históricos
# ----------------------------------------------------------------------
CAMPOS_HIST_BUQUES = [
    "viaje", "buque", "pais", "eslora_m", "trb", "terminal", "naviera", "carga",
    "muelle", "eta", "etf", "fecha_fondeo", "motivo_fondeo", "fecha_atraque",
    "fecha_salida_aprox", "ultimo_estatus", "primera_vez_visto", "ultima_vez_visto",
    "servicio",
]
CAMPOS_HIST_PUERTO = ["bahia", "tipo", "navegacion", "evento", "motivo", "fecha", "hora", "fecha_hora"]


def a_iso(texto):
    """'21/12/2026 06:00' -> '2026-12-21 06:00' (vacío si no se puede leer)."""
    texto = limpiar(texto)
    for formato in ("%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(texto, formato).strftime("%Y-%m-%d %H:%M")
        except ValueError:
            pass
    return ""


def leer_csv(ruta):
    if not ruta.exists():
        return []
    with open(ruta, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def escribir_csv(ruta, filas, campos):
    with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)


def _poner(r, campo, valor, reemplazar=False):
    if valor in (None, ""):
        return
    if reemplazar or not r.get(campo):
        r[campo] = valor


def actualizar_historico_buques(historico, resultado, ahora):
    """historico: dict viaje -> renglón. Se modifica en su lugar."""
    actuales = {}
    for b in resultado["buques"]:
        if not b.get("viaje"):
            continue
        actuales[b["viaje"]] = b["estatus"]
        r = historico.setdefault(b["viaje"], {"viaje": b["viaje"]})
        _poner(r, "buque", b["buque"])
        _poner(r, "pais", b["pais"])
        _poner(r, "eslora_m", b["eslora_m"])
        _poner(r, "naviera", b["naviera"])
        _poner(r, "carga", b["carga"], reemplazar=True)
        if b["terminal"] != "Por asignar":
            _poner(r, "terminal", b["terminal"], reemplazar=True)
        if b["muelle"] not in ("Por asignar", "Fondeadero"):
            _poner(r, "muelle", b["muelle"], reemplazar=True)
        if b["estatus"] == "Fondeado":
            _poner(r, "fecha_fondeo", a_iso(b["eta"]))
            _poner(r, "motivo_fondeo", b["motivo_fondeo"])
        else:
            _poner(r, "eta", a_iso(b["eta"]), reemplazar=True)
            _poner(r, "etf", a_iso(b["etf"]), reemplazar=True)
        if b["estatus"] == "Atracado":
            _poner(r, "fecha_atraque", a_iso(b["atraque"]))
        r["ultimo_estatus"] = b["estatus"]
        r["fecha_salida_aprox"] = ""
        r["servicio"] = "si" if b["servicio"] else "no"
        _poner(r, "primera_vez_visto", ahora)
        r["ultima_vez_visto"] = ahora

    # Si un buque estaba atracado y ya no aparece en ninguna lista, zarpó.
    paginas_ok = {"programados", "atracados", "fondeados"} <= set(resultado["leidas"])
    if paginas_ok:
        for viaje, r in historico.items():
            if r.get("ultimo_estatus") == "Atracado" and viaje not in actuales:
                r["ultimo_estatus"] = "Zarpó"
                r["fecha_salida_aprox"] = r.get("ultima_vez_visto", "")

    # Datos de la página Histórico de MediPort (ETA y ETF ya registrados).
    for h in resultado["historico_mediport"]:
        r = historico.setdefault(h["viaje"], {"viaje": h["viaje"]})
        for campo in ("buque", "pais", "eslora_m", "trb", "terminal", "naviera"):
            _poner(r, campo, h[campo])
        if h["viaje"] not in actuales:
            _poner(r, "eta", h["eta"], reemplazar=True)
            _poner(r, "etf", h["etf"], reemplazar=True)
        _poner(r, "ultimo_estatus", "Registrado en histórico")
        _poner(r, "servicio", "no")


def actualizar_historico_puerto(eventos_previos, tabla_bitacora):
    vistos = {(e["bahia"], e["evento"], e["fecha"], e["hora"]) for e in eventos_previos}
    for f in filas_a_dicts(tabla_bitacora):
        e = {
            "bahia": f.get("BAHIA", ""), "evento": f.get("EVENTO", ""),
            "motivo": f.get("MOTIVO", ""), "fecha": f.get("FECHA", ""), "hora": f.get("HORA", ""),
        }
        clave = (e["bahia"], e["evento"], e["fecha"], e["hora"])
        if not e["evento"] or clave in vistos:
            continue
        vistos.add(clave)
        ev = e["evento"].upper()
        e["tipo"] = "Apertura" if ev.startswith("APERTURA") else "Cierre" if ev.startswith("CIERRE") else "Otro"
        e["navegacion"] = "Mayor" if "MAYOR" in ev else "Menor" if "MENOR" in ev else ""
        e["fecha_hora"] = a_iso(f"{e['fecha']} {e['hora']}")
        eventos_previos.append(e)
    eventos_previos.sort(key=lambda e: e.get("fecha_hora", ""), reverse=True)
    return eventos_previos


# ----------------------------------------------------------------------
# Catálogo de muelles (se aprende solo)
# ----------------------------------------------------------------------
CAMPOS_MUELLES = ["muelle", "ultimo_buque", "ultima_vez_ocupado", "solo_servicio", "primera_vez_visto"]


def separar_muelles(texto):
    """'13 BAHIA NORTE / 14 BAHIA NORTE' -> ['13 BAHIA NORTE', '14 BAHIA NORTE']"""
    partes = []
    for p in (texto or "").split("/"):
        p = limpiar(re.sub(r"\(.*?\)", "", p.replace("*", "")))
        if p and p.upper() not in ("POR ASIGNAR", "FONDEADERO"):
            partes.append(p)
    return partes


def actualizar_muelles(muelles, resultado, ahora):
    """muelles: dict nombre -> renglón. Se modifica en su lugar."""
    for b in resultado["buques"]:
        if b["estatus"] not in ("Atracado", "Por arribar"):
            continue
        for m in separar_muelles(b["muelle"]):
            r = muelles.setdefault(m, {"muelle": m, "solo_servicio": "si", "primera_vez_visto": ahora})
            if not b["servicio"]:
                r["solo_servicio"] = "no"
            if b["estatus"] == "Atracado":
                r["ultimo_buque"] = b["buque"]
                r["ultima_vez_ocupado"] = ahora


# ----------------------------------------------------------------------
# Guardado
# ----------------------------------------------------------------------
def guardar(resultado):
    CARPETA.mkdir(exist_ok=True)
    ahora = datetime.now(ZONA).strftime("%Y-%m-%d %H:%M")
    tabla_bitacora = (resultado["puerto"] or {}).pop("tabla", None)

    salida = {k: v for k, v in resultado.items() if k not in ("historico_mediport", "leidas")}
    salida["actualizado"] = ahora
    salida["fuente"] = "MediPort · tableros públicos del Puerto de Veracruz"
    (CARPETA / "buques.json").write_text(
        json.dumps(salida, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if resultado["buques"]:
        with open(CARPETA / "buques.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(resultado["buques"][0].keys()))
            w.writeheader()
            w.writerows(resultado["buques"])

    # Histórico de buques
    ruta_b = CARPETA / "historico_buques.csv"
    historico = {r["viaje"]: r for r in leer_csv(ruta_b)}
    actualizar_historico_buques(historico, resultado, ahora)
    filas = sorted(historico.values(), key=lambda r: r.get("eta") or r.get("primera_vez_visto") or "", reverse=True)
    escribir_csv(ruta_b, filas, CAMPOS_HIST_BUQUES)

    # Catálogo de muelles
    if "atracados" in resultado["leidas"]:
        ruta_m = CARPETA / "muelles.csv"
        muelles = {r["muelle"]: r for r in leer_csv(ruta_m)}
        actualizar_muelles(muelles, resultado, ahora)
        escribir_csv(ruta_m, sorted(muelles.values(), key=lambda r: r["muelle"]), CAMPOS_MUELLES)

    # Histórico del puerto
    if tabla_bitacora:
        ruta_p = CARPETA / "historico_puerto.csv"
        eventos = actualizar_historico_puerto(leer_csv(ruta_p), tabla_bitacora)
        escribir_csv(ruta_p, eventos, CAMPOS_HIST_PUERTO)


RESULTADO_TEMPORAL = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "resultado_mediport.json"


def main():
    """MODO=extraer: solo lee MediPort y deja el resultado en un archivo temporal.
    MODO=guardar: combina ese resultado con los datos más recientes del repositorio.
    Sin MODO: hace las dos cosas (para correrlo a mano)."""
    modo = os.environ.get("MODO", "").strip().lower()

    if modo in ("", "extraer"):
        desde_txt = os.environ.get("HISTORICO_DESDE", "").strip()
        historico_desde = None
        if desde_txt:
            historico_desde = datetime.strptime(desde_txt, "%d/%m/%Y")
            print(f"Llenando histórico desde {desde_txt}")
        # La primera vez (o al llenar histórico) se lee toda la bitácora del puerto.
        primera_vez = not (CARPETA / "historico_puerto.csv").exists()
        paginas_bitacora = 60 if (primera_vez or historico_desde) else 4

        resultado = extraer(paginas_bitacora=paginas_bitacora, historico_desde=historico_desde)
        total = len(resultado["buques"])
        print(f"Buques leídos: {total}  ·  Puerto: {(resultado['puerto'] or {}).get('estatus')}")
        if total == 0 and resultado["puerto"] is None and not resultado["historico_mediport"]:
            # Nada funcionó: no sobrescribimos los datos anteriores.
            print("No se obtuvo ningún dato; se conservan los anteriores.", file=sys.stderr)
            sys.exit(1)
        if modo == "extraer":
            RESULTADO_TEMPORAL.write_text(json.dumps(resultado, ensure_ascii=False), encoding="utf-8")
            return
    else:
        resultado = json.loads(RESULTADO_TEMPORAL.read_text(encoding="utf-8"))

    guardar(resultado)

if __name__ == "__main__":
    main()
