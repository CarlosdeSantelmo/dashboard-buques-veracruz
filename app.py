"""
Dashboard ejecutivo · Programación de buques del Puerto de Veracruz
Grupo CSI · Datos públicos de MediPort (actualizados cada 30 min por GitHub Actions)
"""

import base64
import html
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests
import streamlit as st

# ----------------------------------------------------------------------
# Configuración
# ----------------------------------------------------------------------
REPO = "CarlosdeSantelmo/dashboard-buques-veracruz"
URL_DATOS = f"https://raw.githubusercontent.com/{REPO}/main/data/buques.json"
CARPETA = Path(__file__).resolve().parent
ZONA = ZoneInfo("America/Mexico_City")

st.set_page_config(
    page_title="Programación de buques · Veracruz · Grupo CSI",
    page_icon="⚓",
    layout="wide",
    initial_sidebar_state="collapsed",
)

COLORES_ESTATUS = {
    "Atracado": ("#DCE9F8", "#0B4A8C"),
    "Por arribar": ("#FDEBD3", "#8A3B00"),
    "Fondeado": ("#E3E8EF", "#2F3B4C"),
}

st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap');
      html, body, [class*="css"], .stApp { font-family: Inter, system-ui, sans-serif; }
      .stApp { background: #EEF1F5; }
      header[data-testid="stHeader"] { background: transparent; }
      .block-container { padding-top: 1rem; max-width: 1400px; }
      .csi-header { background:#262626; color:#fff; border-radius:14px; padding:18px 24px;
                    display:flex; flex-wrap:wrap; gap:16px; align-items:center; justify-content:space-between; }
      .csi-header .izq { display:flex; flex-wrap:wrap; gap:22px; align-items:center; }
      .csi-header img { height:48px; }
      .csi-header .sep { width:1px; height:44px; background:#4A4A4A; }
      .csi-header .sub { font-size:12px; letter-spacing:.08em; text-transform:uppercase; color:#B8B8B8; }
      .csi-header h1 { margin:0; padding:0; font-family:'Space Grotesk',Inter,sans-serif; font-size:28px; font-weight:600; color:#fff; }
      .csi-header .act { font-size:13px; color:#D4D4D4; }
      .csi-header .act b { color:#fff; }
      .banner { border-radius:14px; padding:16px 22px; display:flex; flex-wrap:wrap; gap:20px;
                align-items:center; justify-content:space-between; margin-top:16px; }
      .banner .titulo { font-family:'Space Grotesk',Inter,sans-serif; font-size:26px; font-weight:700; }
      .banner .punto { width:14px; height:14px; border-radius:50%; display:inline-block; margin-right:14px; }
      .banner .det { display:flex; flex-wrap:wrap; gap:24px; font-size:14px; }
      .kpi { background:#fff; border:1px solid #E3E8EF; border-radius:14px; padding:16px 20px; height:100%; }
      .kpi .t { font-size:13px; color:#4A5568; }
      .kpi .v { font-family:'Space Grotesk',Inter,sans-serif; font-size:40px; font-weight:700; line-height:1.15; }
      .kpi .n { font-size:12px; color:#5A6578; }
      .tarjeta { background:#fff; border:1px solid #E3E8EF; border-radius:14px; padding:16px 20px; }
      .tarjeta h3 { margin:0 0 12px 0; font-size:16px; font-weight:600; }
      .barra { display:grid; grid-template-columns:170px 1fr 36px; gap:12px; align-items:center; font-size:13px; margin-bottom:9px; }
      .barra .fondo { height:14px; background:#EEF1F5; border-radius:7px; }
      .barra .lleno { height:14px; background:#0B5CAD; border-radius:7px; }
      .muelles { display:grid; grid-template-columns:repeat(auto-fill,minmax(140px,1fr)); gap:8px; }
      .barras { display:grid; grid-template-columns:repeat(auto-fit,minmax(380px,1fr)); column-gap:40px; }
      .muelle { background:#0B5CAD; color:#fff; border-radius:8px; padding:8px 10px; font-size:12px; }
      .muelle b { display:block; font-size:13px; }
      .muelle.libre { background:#E3E8EF; color:#2F3B4C; }
      .bahia { font-size:12px; font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:#4A5568; margin:12px 0 6px; }
      .muelle span { font-size:11px; }
      .leyenda { display:flex; flex-wrap:wrap; gap:6px 14px; align-items:center; font-size:12px; color:#4A5568; margin:-4px 0 10px; }
      .leyenda .c { width:12px; height:12px; border-radius:3px; display:inline-block; margin-right:-8px; }
      .leyenda .azul { background:#0B5CAD; } .leyenda .gris { background:#C3CCD8; }
      .pie { font-size:12px; color:#5A6578; display:flex; flex-wrap:wrap; gap:8px; justify-content:space-between; margin-top:12px; }
    </style>
    """,
    unsafe_allow_html=True,
)


# ----------------------------------------------------------------------
# Datos
# ----------------------------------------------------------------------
@st.cache_data(ttl=300, show_spinner=False)
def cargar_datos():
    """Lee el JSON más reciente de GitHub; si falla, usa la copia local."""
    try:
        r = requests.get(URL_DATOS, timeout=15)
        r.raise_for_status()
        return r.json()
    except Exception:
        return json.loads((CARPETA / "data" / "buques.json").read_text(encoding="utf-8"))


@st.cache_data(show_spinner=False)
def logo_base64():
    ruta = CARPETA / "logo-grupo-csi.png"
    return base64.b64encode(ruta.read_bytes()).decode() if ruta.exists() else ""


def a_fecha(texto):
    try:
        return datetime.strptime(str(texto).strip(), "%d/%m/%Y %H:%M").replace(tzinfo=ZONA)
    except ValueError:
        return None


def grupo_carga(carga):
    c = (carga or "").upper()
    if "CONTENEDOR" in c:
        return "Contenedores"
    if "GRANEL AGRICOLA" in c:
        return "Granel agrícola"
    if "GRANEL MINERAL" in c:
        return "Granel mineral"
    if "AUTOMOVIL" in c:
        return "Automóviles (Ro-Ro)"
    if "CARGA GENERAL" in c:
        return "Carga general"
    if "COMBUSTIBLE" in c or "LIQUIDO" in c or "FLUIDO" in c:
        return "Fluidos / petrolíferos"
    return "Otros"


# Línea naviera según el nombre del buque. MediPort solo publica la agencia
# que representa al buque en Veracruz; la línea se deduce del nombre.
# "(probable)" = patrón de nombres típico de esa línea, no confirmado.
LINEAS_PREFIJO = [
    ("MSC ", "MSC"), ("MAERSK", "Maersk"), ("CMA CGM", "CMA CGM"), ("APL ", "CMA CGM (APL)"),
    ("HAPAG", "Hapag-Lloyd"), ("ONE ", "ONE"), ("OOCL", "OOCL (COSCO)"), ("COSCO", "COSCO"),
    ("EVER ", "Evergreen"), ("YM ", "Yang Ming"), ("ZIM ", "ZIM"), ("HMM ", "HMM"),
    ("HYUNDAI ", "HMM"), ("WAN HAI", "Wan Hai"), ("X-PRESS", "X-Press Feeders"),
    ("SEABOARD", "Seaboard Marine"), ("GLOVIS", "Hyundai Glovis"), ("HOEGH", "Höegh Autoliners"),
    ("HÖEGH", "Höegh Autoliners"), ("SIEM ", "Siem Car Carriers"), ("GRANDE ", "Grimaldi"),
    ("BBC ", "BBC Chartering"), ("STOLT", "Stolt Tankers"), ("FEDERAL ", "Fednav"),
    ("ARDMORE", "Ardmore Shipping"), ("STI ", "Scorpio Tankers"), ("TORM ", "Torm"),
    ("NAVIOS", "Navios"), ("PEMEX", "Pemex"),
]
LINEAS_SUFIJO = [
    (" LEADER", "NYK (probable)"), (" HIGHWAY", "K Line (probable)"),
    (" ACE", "MOL (probable)"), (" EXPRESS", "Hapag-Lloyd (probable)"),
]


def linea_naviera(buque):
    b = (buque or "").upper().strip()
    for prefijo, linea in LINEAS_PREFIJO:
        if b.startswith(prefijo):
            return linea
    for sufijo, linea in LINEAS_SUFIJO:
        if b.endswith(sufijo):
            return linea
    return ""


def separar_muelles(texto):
    partes = []
    for p in str(texto or "").split("/"):
        p = re.sub(r"\(.*?\)", "", p.replace("*", "")).strip()
        p = re.sub(r"\s+", " ", p)
        if p and p.upper() not in ("POR ASIGNAR", "FONDEADERO"):
            partes.append(p)
    return partes


def orden_muelle(nombre):
    m = re.match(r"(\d+)\s*(.*)", nombre)
    return (0, int(m.group(1)), m.group(2)) if m else (1, 0, nombre)


# Posiciones de atraque oficiales: Reglas de Operación del Puerto de Veracruz
# (autorizadas el 31/03/2025), Regla 40. (bahía, clave, nombre, carga prioritaria)
MUELLES_OFICIALES = [
    ("Bahía Norte", "N10", "Muelle 10", "Hidrocarburos"),
    ("Bahía Norte", "N11", "Muelle 11", "Carga mixta"),
    ("Bahía Norte", "N12", "Muelle 12", "Carga mixta"),
    ("Bahía Norte", "N13", "Muelle 13", "Contenedores"),
    ("Bahía Norte", "N14", "Muelle 14", "Contenedores"),
    ("Bahía Norte", "N15", "Muelle 15", "Contenedores"),
    ("Bahía Norte", "N16", "Muelle 16", "Granel agrícola"),
    ("Bahía Norte", "N17", "Muelle 17", "Granel mineral"),
    ("Bahía Sur", "1 SUR", "1 Sur", "Carga general"),
    ("Bahía Sur", "1 NORTE", "1 Norte", "Autos"),
    ("Bahía Sur", "2 SUR", "2 Sur", "Carga general"),
    ("Bahía Sur", "2 NORTE", "2 Norte", "Carga general"),
    ("Bahía Sur", "4 SUR RINCON", "4 Sur Rincón", "Granel mineral"),
    ("Bahía Sur", "4 SUR PUNTA", "4 Sur Punta", "Granel mineral"),
    ("Bahía Sur", "4 NORTE RINCON", "4 Norte Rincón", "Granel agrícola"),
    ("Bahía Sur", "4 NORTE PUNTA", "4 Norte Punta", "Granel agrícola"),
    ("Bahía Sur", "4 ESTE", "4 Este", "Carga general"),
    ("Bahía Sur", "5 SUR", "5 Sur", "Carga general"),
    ("Bahía Sur", "5 NORTE", "5 Norte", "Granel agrícola"),
    ("Bahía Sur", "6 SUR", "6 Sur", "Granel mineral"),
    ("Bahía Sur", "6 NORTE", "6 Norte", "Autos"),
    ("Bahía Sur", "7 SUR", "7 Sur", "Contenedores"),
    ("Bahía Sur", "7 ESTE", "7 Este", "Fluidos"),
    ("Bahía Sur", "CEMENTOS", "Cementos", "Fluidos"),
    ("Bahía Sur", "8 OESTE", "8 Oeste", "Granel agrícola"),
    ("Bahía Sur", "8 ESTE", "8 Este", "Granel agrícola"),
    ("Bahía Sur", "9 SUR", "9 Sur", "Autos"),
    ("Bahía Sur", "9 NORTE", "9 Norte", "Cabotaje"),
    ("Bahía Sur", "TNG", "Talleres Navales", "Reparaciones"),
    ("Bahía Sur", "PEMEX", "PEMEX", "Hidrocarburos"),
    ("Bahía Sur", "TURISTICO", "Turístico", "Cruceros"),
]
SUFIJOS = {"S": "SUR", "SUR": "SUR", "N": "NORTE", "NORTE": "NORTE", "E": "ESTE", "ESTE": "ESTE",
           "O": "OESTE", "OESTE": "OESTE", "W": "OESTE", "SP": "SUR PUNTA", "SR": "SUR RINCON",
           "NP": "NORTE PUNTA", "NR": "NORTE RINCON"}


def clave_muelle(nombre):
    """Convierte el nombre de MediPort ('4 NP', '13 BAHIA NORTE', 'CEM') a la clave oficial."""
    u = re.sub(r"\s+", " ", str(nombre or "").upper().replace("Í", "I").replace("Ó", "O")).strip()
    m = re.fullmatch(r"(\d+) ?BAHIA NORTE", u)
    if m:
        return f"N{int(m.group(1))}"
    m = re.fullmatch(r"(\d+) ?([A-Z]+)", u)
    if m and m.group(2) in SUFIJOS:
        return f"{int(m.group(1))} {SUFIJOS[m.group(2)]}"
    if u.startswith("CEM"):
        return "CEMENTOS"
    if u.startswith("PEMEX"):
        return "PEMEX"
    if u.startswith(("TURIST", "CRUCER")):
        return "TURISTICO"
    if u.startswith(("DIQUE", "REP. NAV", "REP NAV", "TNG", "TALLER")):
        return "TNG"
    return u


def bahia_de(muelle):
    """'Norte' si el buque está en Bahía Norte, 'Sur' si está en Bahía Sur, '' si no tiene muelle."""
    claves = [clave_muelle(m) for m in separar_muelles(muelle)]
    if not claves:
        return ""
    return "Norte" if any(re.fullmatch(r"N\d+", c) for c in claves) else "Sur"


def tarjeta_muelles(atracados_todos):
    """Las posiciones oficiales del puerto: ocupadas en azul y libres en gris."""
    ocultar_servicio = st.session_state.get("ocultar_servicio", True)
    ocupados = {}
    for r in atracados_todos.itertuples():
        # Con el interruptor activo, los remolcadores y barcazas no se nombran,
        # pero el muelle sí cuenta como ocupado.
        nombre = "" if (ocultar_servicio and r.servicio) else r.buque.title()
        for m in separar_muelles(r.muelle):
            ocupados.setdefault(clave_muelle(m), []).append(nombre)

    # Último buque conocido de cada muelle (aprendido en data/muelles.csv)
    ultimo = {}
    catalogo = cargar_csv("muelles.csv")
    if not catalogo.empty:
        for r in catalogo.sort_values("ultima_vez_ocupado").itertuples():
            if r.ultimo_buque:
                ultimo[clave_muelle(r.muelle)] = (r.ultimo_buque.title(), r.ultima_vez_ocupado)

    oficiales = {clave for _, clave, _, _ in MUELLES_OFICIALES}
    secciones, n_ocup, n_libre = [], 0, 0
    for bahia in ("Bahía Norte", "Bahía Sur"):
        tarjetas = []
        for b, clave, nombre, carga in MUELLES_OFICIALES:
            if b != bahia or (ocultar_servicio and clave == "TNG"):
                continue
            if clave in ocupados:
                n_ocup += 1
                buques = " · ".join(n for n in ocupados[clave] if n) or "Embarcación de servicio"
                tarjetas.append(f'<div class="muelle"><b>{e(nombre)}</b>{e(buques)}'
                                f'<br><span>{e(carga)}</span></div>')
            else:
                n_libre += 1
                detalle = ""
                if clave in ultimo:
                    fecha = pd.to_datetime(ultimo[clave][1], errors="coerce")
                    detalle = f" · último: {e(ultimo[clave][0])}" + (f", {fecha:%d/%m}" if pd.notna(fecha) else "")
                tarjetas.append(f'<div class="muelle libre"><b>{e(nombre)}</b>Libre'
                                f'<br><span>{e(carga)}{detalle}</span></div>')
        secciones.append(f'<div class="bahia">{bahia}</div><div class="muelles">{"".join(tarjetas)}</div>')

    # Posiciones que MediPort usa y no están en la lista oficial (p. ej. remolcadores)
    extras = sorted(k for k in ocupados if k not in oficiales)
    if extras and not ocultar_servicio:
        tarjetas = "".join(f'<div class="muelle"><b>{e(k.title())}</b>{e(" · ".join(n for n in ocupados[k] if n))}</div>'
                           for k in extras)
        secciones.append(f'<div class="bahia">Otras posiciones</div><div class="muelles">{tarjetas}</div>')

    resumen = (f'<div class="leyenda"><span class="c azul"></span>Ocupado ({n_ocup})'
               f'<span class="c gris"></span>Libre ({n_libre})</div>')
    return (f'<div class="tarjeta"><h3>Ocupación de muelles</h3>{resumen}{"".join(secciones)}'
            '<div class="leyenda" style="margin-top:10px">Posiciones de atraque oficiales: Reglas de '
            'Operación del Puerto de Veracruz, Regla 40.</div></div>')

def corto(fecha):
    return fecha.strftime("%d/%m %H:%M") if pd.notna(fecha) else "—"


def e(texto):
    return html.escape(str(texto or ""))


# ----------------------------------------------------------------------
# Pantalla
# ----------------------------------------------------------------------
@st.fragment(run_every="5min")
def dashboard():
    datos = cargar_datos()
    ahora = datetime.now(ZONA)

    # --- Encabezado ---
    logo = logo_base64()
    img = f'<img src="data:image/png;base64,{logo}" alt="Grupo CSI"><span class="sep"></span>' if logo else ""
    st.markdown(
        f"""
        <div class="csi-header">
          <div class="izq">{img}
            <div><div class="sub">Grupo CSI · Inteligencia portuaria</div>
            <h1>Programación de buques — Puerto de Veracruz</h1></div>
          </div>
          <div class="act">Última actualización: <b>{e(datos.get('actualizado'))}</b> · cada 30 min</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    pestana_actual, pestana_historico = st.tabs(["En tiempo real", "Histórico"])
    with pestana_actual:
        vista_tiempo_real(datos, ahora)
    with pestana_historico:
        vista_historico()


def vista_tiempo_real(datos, ahora):
    df = pd.DataFrame(datos.get("buques", []))
    if df.empty:
        st.warning("Todavía no hay datos de buques. Revisa la tarea de GitHub Actions.")
        return
    df["eta_dt"] = df["eta"].map(a_fecha)
    df["etf_dt"] = df["etf"].map(a_fecha)
    df["grupo"] = df["carga"].map(grupo_carga)
    df["linea"] = df["buque"].map(linea_naviera)

    # --- Estatus del puerto ---
    puerto = datos.get("puerto") or {}
    estatus = puerto.get("estatus", "DESCONOCIDO")
    estilos = {
        "ABIERTO": ("#E7F6EE", "#9ED9B9", "#12804A", "#0B5A33", "PUERTO ABIERTO a la navegación"),
        "CERRADO": ("#FDECEC", "#F1A9A9", "#B42318", "#8A1C12", "PUERTO CERRADO a la navegación"),
        "PARCIAL": ("#FEF6E7", "#F5C97A", "#B45309", "#7A3A00", "PUERTO PARCIALMENTE CERRADO"),
    }
    fondo, borde, punto, texto, titulo = estilos.get(
        estatus, ("#F1F3F6", "#CBD3DE", "#5A6578", "#2F3B4C", "Estatus del puerto no disponible")
    )
    detalle = "".join(
        f"<div>{e(b['bahia'].title())}: <b>{'Abierta' if b['abierto'] else 'Cerrada'}</b>"
        f" desde {e(b['fecha'])} {e(b['hora'])}"
        f"{' · ' + e(b['motivo'].capitalize()) if b.get('motivo') not in ('', 'N/A', None) else ''}</div>"
        for b in puerto.get("bahias", [])
    )
    st.markdown(
        f"""
        <div class="banner" style="background:{fondo}; border:1px solid {borde}; color:{texto}">
          <div style="display:flex; align-items:center">
            <span class="punto" style="background:{punto}"></span>
            <div><div style="font-size:13px">Estatus del puerto · Bitácora de Capitanía (navegación mayor)</div>
            <div class="titulo">{titulo}</div></div>
          </div>
          <div class="det">{detalle}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.write("")
    ocultar = st.toggle(
        "Ocultar embarcaciones de servicio (remolcadores, reparaciones, barcazas)", value=True,
        key="ocultar_servicio",
    )
    base = df[~df["servicio"]] if ocultar else df

    # --- Indicadores ---
    atracados = base[base["estatus"] == "Atracado"]
    por_arribar = base[base["estatus"] == "Por arribar"]
    proximos = por_arribar[por_arribar["eta_dt"].map(lambda d: pd.notna(d) and d <= ahora + timedelta(hours=72))]
    fondeados = base[base["estatus"] == "Fondeado"]
    salidas_hoy = atracados[atracados["etf_dt"].map(lambda d: pd.notna(d) and d.date() == ahora.date())]
    siguiente = por_arribar[por_arribar["eta_dt"].map(lambda d: pd.notna(d) and d >= ahora)]["eta_dt"].min()

    kpis = [
        ("Buques atracados", len(atracados), "#0B5CAD", f"en {atracados['muelle'].nunique()} muelles"),
        ("Por arribar (72 h)", len(proximos), "#B45309",
         f"próximo ETA {corto(siguiente) if pd.notna(siguiente) else '—'}"),
        ("Fondeados en espera", len(fondeados), "#3D4A5C", "en fondeadero"),
        ("Salidas estimadas hoy", len(salidas_hoy), "#12804A", "según ETF de MediPort"),
    ]
    for col, (t, v, color, nota) in zip(st.columns(4), kpis):
        col.markdown(
            f'<div class="kpi"><div class="t">{t}</div><div class="v" style="color:{color}">{v}</div>'
            f'<div class="n">{e(nota)}</div></div>',
            unsafe_allow_html=True,
        )

    st.write("")

    # --- Tipo de carga y muelles ---
    # Muelles a todo lo ancho (horizontal) y, debajo, el tipo de carga en dos columnas.
    st.markdown(tarjeta_muelles(df[df["estatus"] == "Atracado"]), unsafe_allow_html=True)
    st.write("")
    conteo = base["grupo"].value_counts()
    maximo = int(conteo.max()) if not conteo.empty else 1
    barras = "".join(
        f'<div class="barra"><span>{e(g)}</span><div class="fondo">'
        f'<div class="lleno" style="width:{n / maximo * 100:.0f}%"></div></div><b>{n}</b></div>'
        for g, n in conteo.items()
    )
    st.markdown(f'<div class="tarjeta"><h3>Buques por tipo de carga</h3><div class="barras">{barras}</div></div>',
                unsafe_allow_html=True)

    st.write("")

    # --- Tabla ---
    with st.container(border=True):
        st.markdown("#### Programación de buques")
        f0, f1, f2, f3 = st.columns([1.1, 1.7, 1, 1])
        bahia_sel = f0.segmented_control("Bahía", ["Ambas", "Sur", "Norte"], default="Ambas",
                                         key="filtro_bahia") or "Ambas"
        texto_buscar = f1.text_input("Buscar", placeholder="Buque, línea, agencia o terminal")
        estatus_sel = f2.multiselect("Estatus", ["Atracado", "Por arribar", "Fondeado"],
                                     default=["Atracado", "Por arribar", "Fondeado"])
        cargas_sel = f3.multiselect("Tipo de carga", sorted(base["grupo"].unique()), placeholder="Todas")

        tabla = base[base["estatus"].isin(estatus_sel)]
        if bahia_sel != "Ambas":
            # Los buques sin muelle asignado (fondeados, por asignar) se muestran siempre.
            bahias = tabla["muelle"].map(bahia_de)
            tabla = tabla[(bahias == bahia_sel) | (bahias == "")]
        if cargas_sel:
            tabla = tabla[tabla["grupo"].isin(cargas_sel)]
        if texto_buscar:
            t = texto_buscar.upper()
            tabla = tabla[
                tabla["buque"].str.upper().str.contains(t, regex=False)
                | tabla["naviera"].str.upper().str.contains(t, regex=False)
                | tabla["terminal"].str.upper().str.contains(t, regex=False)
                | tabla["linea"].str.upper().str.contains(t, regex=False)
            ]

        orden = {"Atracado": 0, "Por arribar": 1, "Fondeado": 2}
        tabla = tabla.assign(_o=tabla["estatus"].map(orden),
                             _f=tabla["eta_dt"])
        tabla = tabla.sort_values(["_o", "_f"], na_position="last")

        vista = pd.DataFrame({
            "Buque": tabla["buque"],
            "Línea naviera": tabla["linea"].replace("", "—"),
            "Muelle": tabla["muelle"],
            "Terminal / maniobrista": tabla["terminal"].replace("", "—"),
            "Agencia naviera": tabla["naviera"],
            "Tipo de carga": tabla["carga"].replace("", "—"),
            "ETA": tabla["eta_dt"].map(corto),
            "ETF": tabla["etf_dt"].map(corto),
            "Estatus": tabla["estatus"],
        })

        def pintar(valor):
            fondo, letra = COLORES_ESTATUS.get(valor, ("#FFFFFF", "#0F1B2D"))
            return f"background-color:{fondo}; color:{letra}; font-weight:600"

        st.dataframe(
            vista.style.map(pintar, subset=["Estatus"]),
            hide_index=True,
            width="stretch",
            height=min(620, 38 + 35 * max(len(vista), 1)),
        )
        nota_bahia = (f" · Bahía {bahia_sel}, más los buques sin muelle asignado" if bahia_sel != "Ambas" else "")
        st.caption(f"{len(vista)} buques{nota_bahia} · ETA de fondeados = hora en que fondearon")
        st.download_button(
            "Descargar en Excel (CSV)",
            vista.to_csv(index=False).encode("utf-8-sig"),
            file_name="programacion_buques_veracruz.csv",
            mime="text/csv",
            key="desc_actual",
        )

    if datos.get("errores"):
        st.info("Algunas páginas de MediPort no respondieron en la última actualización: "
                + "; ".join(datos["errores"]))

    st.markdown(
        f'<div class="pie"><span>Fuente: {e(datos.get("fuente"))}. Información pública, sujeta a cambios de la autoridad portuaria.</span>'
        '<span>Preparado por Carlos de Santelmo · Ejecutivo Comercial, Grupo CSI</span></div>',
        unsafe_allow_html=True,
    )



# ----------------------------------------------------------------------
# Histórico
# ----------------------------------------------------------------------
URL_HIST = f"https://raw.githubusercontent.com/{REPO}/main/data/"


@st.cache_data(ttl=600, show_spinner=False)
def cargar_csv(nombre):
    """Lee un CSV histórico de GitHub; si falla, usa la copia local."""
    for origen in (URL_HIST + nombre, CARPETA / "data" / nombre):
        try:
            return pd.read_csv(origen, dtype=str, encoding="utf-8-sig").fillna("")
        except Exception:
            continue
    return pd.DataFrame()


def a_fecha_iso(serie):
    return pd.to_datetime(serie, format="%Y-%m-%d %H:%M", errors="coerce")


def descargar(df, nombre, etiqueta):
    st.download_button(
        etiqueta,
        df.to_csv(index=False).encode("utf-8-sig"),
        file_name=nombre,
        mime="text/csv",
        key=f"desc_{nombre}",
    )


def horas_cerrado(eventos):
    """Duración de cada cierre a la navegación mayor, por bahía."""
    ev = eventos[eventos["navegacion"] == "Mayor"].copy()
    ev["dt"] = a_fecha_iso(ev["fecha_hora"])
    ev = ev.dropna(subset=["dt"]).sort_values("dt")
    cierres = []
    for bahia, grupo in ev.groupby("bahia"):
        inicio = None
        motivo = ""
        for r in grupo.itertuples():
            if r.tipo == "Cierre" and inicio is None:
                inicio, motivo = r.dt, r.motivo
            elif r.tipo == "Apertura" and inicio is not None:
                cierres.append({"Bahía": bahia.title(), "Cerró": inicio, "Abrió": r.dt,
                                "Horas cerrado": round((r.dt - inicio).total_seconds() / 3600, 1),
                                "Motivo": motivo.capitalize()})
                inicio = None
        if inicio is not None:
            cierres.append({"Bahía": bahia.title(), "Cerró": inicio, "Abrió": pd.NaT,
                            "Horas cerrado": None, "Motivo": motivo.capitalize() + " (sigue cerrado)"})
    return pd.DataFrame(cierres)


def vista_historico():
    buques = cargar_csv("historico_buques.csv")
    puerto = cargar_csv("historico_puerto.csv")
    if buques.empty and puerto.empty:
        st.info("El histórico se empezará a llenar con la siguiente actualización de datos.")
        return

    hoy = datetime.now(ZONA).date()
    c1, c2 = st.columns([1, 2])
    rango = c1.date_input(
        "Periodo",
        value=(hoy - timedelta(days=90), hoy + timedelta(days=15)),
        format="DD/MM/YYYY",
        key="hist_rango",
    )
    if not isinstance(rango, (list, tuple)) or len(rango) != 2:
        st.caption("Elige la fecha final del periodo.")
        return
    desde, hasta = pd.Timestamp(rango[0]), pd.Timestamp(rango[1]) + pd.Timedelta(days=1)
    c2.caption(
        "El periodo se aplica a la ETA de cada buque (o a su fecha de fondeo) y a la fecha de cada evento del puerto. "
        "Desde que se activó el registro, también se guardan muelle, carga, fondeo, atraque y salida aproximada."
    )

    # --- Buques ---
    st.markdown("#### Buques")
    if buques.empty:
        st.caption("Sin registros de buques todavía.")
    else:
        b = buques.copy()
        b["eta_dt"] = (a_fecha_iso(b["eta"])
                       .fillna(a_fecha_iso(b["fecha_fondeo"]))
                       .fillna(a_fecha_iso(b["primera_vez_visto"])))
        b["grupo"] = b["carga"].map(lambda c: grupo_carga(c) if c else "Sin dato")
        b["linea"] = b["buque"].map(linea_naviera).replace("", "Sin identificar")
        b = b[(b["eta_dt"] >= desde) & (b["eta_dt"] < hasta)]

        f1, f2, f3, f4, f5 = st.columns([1.8, 1.2, 1.3, 1.2, 1])
        buscar = f1.text_input("Buscar", placeholder="Buque, viaje, línea, agencia o terminal", key="hist_buscar")
        lineas = f2.multiselect("Línea naviera", sorted(b["linea"].unique()), key="hist_linea", placeholder="Todas")
        navieras = f3.multiselect("Agencia naviera", sorted(n for n in b["naviera"].unique() if n), key="hist_nav", placeholder="Todas")
        cargas = f4.multiselect("Tipo de carga", sorted(b["grupo"].unique()), key="hist_carga", placeholder="Todas")
        sin_servicio = f5.toggle("Ocultar servicio", value=True, key="hist_serv")

        if sin_servicio:
            b = b[b["servicio"] != "si"]
        if lineas:
            b = b[b["linea"].isin(lineas)]
        if navieras:
            b = b[b["naviera"].isin(navieras)]
        if cargas:
            b = b[b["grupo"].isin(cargas)]
        if buscar:
            t = buscar.upper()
            b = b[b[["buque", "viaje", "naviera", "terminal", "linea"]].apply(
                lambda fila: fila.str.upper().str.contains(t, regex=False)).any(axis=1)]

        atraque = a_fecha_iso(b["fecha_atraque"])
        salida = a_fecha_iso(b["fecha_salida_aprox"])
        estadia = ((salida - atraque).dt.total_seconds() / 86400).dropna()
        kpis = [
            ("Buques en el periodo", len(b), "#0B5CAD", "según su ETA"),
            ("Líneas navieras", b.loc[b["linea"] != "Sin identificar", "linea"].str.replace(" (probable)", "", regex=False).nunique(),
             "#3D4A5C", f'{b["naviera"].replace("", pd.NA).nunique()} agencias navieras'),
            ("Fondeos registrados", int((b["fecha_fondeo"] != "").sum()), "#B45309", "buques que esperaron en fondeadero"),
            ("Estadía promedio en muelle", f"{estadia.mean():.1f} d" if len(estadia) else "—", "#12804A",
             f"de {len(estadia)} buques con atraque y salida registrados"),
        ]
        for col, (t, v, color, nota) in zip(st.columns(4), kpis):
            col.markdown(
                f'<div class="kpi"><div class="t">{t}</div><div class="v" style="color:{color}">{v}</div>'
                f'<div class="n">{e(nota)}</div></div>',
                unsafe_allow_html=True,
            )

        if not b.empty:
            st.write("")
            por_mes = (b.assign(Mes=b["eta_dt"].dt.strftime("%Y-%m"))
                         .groupby(["Mes", "grupo"]).size().unstack(fill_value=0))
            st.markdown("**Buques por mes y tipo de carga**")
            st.bar_chart(por_mes, height=260)

        vista = pd.DataFrame({
            "Viaje": b["viaje"],
            "Buque": b["buque"],
            "Línea naviera": b["linea"],
            "Agencia naviera": b["naviera"],
            "Terminal / maniobrista": b["terminal"],
            "Tipo de carga": b["carga"],
            "Muelle": b["muelle"],
            "País": b["pais"],
            "Eslora (m)": b["eslora_m"],
            "TRB": b["trb"],
            "ETA": b["eta"],
            "ETF": b["etf"],
            "Fondeo": b["fecha_fondeo"],
            "Motivo de fondeo": b["motivo_fondeo"],
            "Atraque": b["fecha_atraque"],
            "Salida aprox.": b["fecha_salida_aprox"],
            "Último estatus": b["ultimo_estatus"],
        }).sort_values("ETA", ascending=False)
        st.dataframe(vista, hide_index=True, width="stretch", height=min(520, 38 + 35 * max(len(vista), 1)))
        st.caption(f"{len(vista)} buques en el periodo")
        descargar(vista, "historico_buques_veracruz.csv", "Descargar histórico de buques en Excel (CSV)")

    # --- Puerto ---
    st.write("")
    st.markdown("#### Aperturas y cierres del puerto")
    if puerto.empty:
        st.caption("Sin eventos del puerto todavía.")
        return
    p = puerto.copy()
    p["dt"] = a_fecha_iso(p["fecha_hora"])
    p = p[(p["dt"] >= desde) & (p["dt"] < hasta)]

    cierres = horas_cerrado(puerto)
    if not cierres.empty:
        cierres = cierres[(cierres["Cerró"] >= desde) & (cierres["Cerró"] < hasta)]

    k1, k2, k3 = st.columns(3)
    total_horas = cierres["Horas cerrado"].dropna().sum() if not cierres.empty else 0
    for col, (t, v, color, nota) in zip((k1, k2, k3), [
        ("Cierres a navegación mayor", len(cierres), "#B42318", "en el periodo, ambas bahías"),
        ("Horas de cierre", f"{total_horas:,.0f}", "#B45309", "suma de todas las bahías"),
        ("Eventos registrados", len(p), "#3D4A5C", "aperturas y cierres, mayor y menor"),
    ]):
        col.markdown(
            f'<div class="kpi"><div class="t">{t}</div><div class="v" style="color:{color}">{v}</div>'
            f'<div class="n">{e(nota)}</div></div>',
            unsafe_allow_html=True,
        )
    st.write("")

    if not cierres.empty:
        st.markdown("**Cierres a la navegación mayor**")
        tabla_c = cierres.assign(
            **{"Cerró": cierres["Cerró"].dt.strftime("%d/%m/%Y %H:%M"),
               "Abrió": cierres["Abrió"].dt.strftime("%d/%m/%Y %H:%M").fillna("—")}
        ).sort_values("Cerró", ascending=False)
        st.dataframe(tabla_c, hide_index=True, width="stretch")
        descargar(tabla_c, "cierres_puerto_veracruz.csv", "Descargar cierres en Excel (CSV)")

    st.markdown("**Todos los eventos de la bitácora**")
    eventos = pd.DataFrame({
        "Fecha": p["fecha"], "Hora": p["hora"], "Bahía": p["bahia"].str.title(),
        "Evento": p["evento"].str.capitalize(), "Navegación": p["navegacion"], "Motivo": p["motivo"],
    })
    st.dataframe(eventos, hide_index=True, width="stretch", height=min(420, 38 + 35 * max(len(eventos), 1)))
    descargar(eventos, "bitacora_puerto_veracruz.csv", "Descargar bitácora en Excel (CSV)")


dashboard()
