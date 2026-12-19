"""
Extractor de datos públicos de MediPort (Puerto de Veracruz) para el
dashboard ejecutivo de Grupo CSI.

Lee cuatro tableros públicos:
  - Buques programados  -> estatus "Por arribar"
  - Buques atracados    -> estatus "Atracado"
  - Buques fondeados    -> estatus "Fondeado"
  - Bitácora del puerto -> puerto abierto / cerrado por bahía

y guarda el resultado en data/buques.json y data/buques.csv.

Las tablas de MediPort se dibujan con JavaScript, por eso se usa un
navegador automático (Playwright con Chromium).
"""

import csv
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = "https://www.mediport.com.mx/tableroOperativo/TablerosPublicos/"
PAGINAS = {
    "programados": BASE + "programados.aspx",
    "atracados": BASE + "atracados.aspx",
    "fondeados": BASE + "fondeados.aspx",
    "bitacora": BASE + "bitacoraBahiaPublica.aspx",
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
t => ({
  encabezados: [...t.querySelectorAll('thead th')].map(x => x.innerText.trim()),
  filas: [...t.querySelectorAll('tbody tr')]
           .map(tr => [...tr.querySelectorAll('td, th')].map(x => x.innerText.trim()))
           .filter(f => f.length > 1)
})
"""


def buscar_tabla(page, encabezado):
    """Devuelve la tabla de la página que contiene ese encabezado."""
    tablas = page.locator("table")
    for i in range(tablas.count()):
        t = tablas.nth(i)
        textos = [limpiar(x).upper() for x in t.locator("thead th").all_inner_texts()]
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


def extraer():
    from playwright.sync_api import sync_playwright

    resultado = {"buques": [], "puerto": None, "errores": []}
    with sync_playwright() as p:
        navegador = p.chromium.launch()
        page = navegador.new_page(locale="es-MX", timezone_id="America/Mexico_City")

        tareas = [
            ("programados", "MUELLE", leer_con_paginas, convertir_programados),
            ("atracados", "MANIOBRISTA", leer_con_paginas, convertir_atracados),
            ("fondeados", "MOTIVO DE FONDEO", leer_con_paginas, convertir_fondeados),
            ("bitacora", "EVENTO", leer_bitacora, convertir_bitacora),
        ]
        for nombre, encabezado, lector, convertidor in tareas:
            try:
                tabla = abrir(page, PAGINAS[nombre], encabezado)
                datos = convertidor(lector(page, tabla))
                if nombre == "bitacora":
                    resultado["puerto"] = datos
                else:
                    resultado["buques"].extend(datos)
                print(f"OK  {nombre}")
            except Exception as e:  # una página caída no detiene a las demás
                print(f"ERR {nombre}: {e}", file=sys.stderr)
                resultado["errores"].append(f"{nombre}: {e}")
        navegador.close()
    return resultado


# ----------------------------------------------------------------------
# Guardado
# ----------------------------------------------------------------------
def guardar(resultado):
    CARPETA.mkdir(exist_ok=True)
    resultado["actualizado"] = datetime.now(ZONA).strftime("%Y-%m-%d %H:%M")
    resultado["fuente"] = "MediPort · tableros públicos del Puerto de Veracruz"

    (CARPETA / "buques.json").write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if resultado["buques"]:
        with open(CARPETA / "buques.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(resultado["buques"][0].keys()))
            w.writeheader()
            w.writerows(resultado["buques"])


def main():
    resultado = extraer()
    total = len(resultado["buques"])
    print(f"Buques leídos: {total}  ·  Puerto: {(resultado['puerto'] or {}).get('estatus')}")
    if total == 0 and resultado["puerto"] is None:
        # Nada funcionó: no sobrescribimos los datos anteriores.
        print("No se obtuvo ningún dato; se conservan los anteriores.", file=sys.stderr)
        sys.exit(1)
    guardar(resultado)


if __name__ == "__main__":
    main()
