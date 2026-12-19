"""
Dashboard ejecutivo · Programación de buques del Puerto de Veracruz
Grupo CSI · Datos públicos de MediPort (actualizados cada 30 min por GitHub Actions)
"""

import base64
import html
import json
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
      .muelles { display:grid; grid-template-columns:repeat(auto-fill,minmax(150px,1fr)); gap:8px; }
      .muelle { background:#0B5CAD; color:#fff; border-radius:8px; padding:8px 10px; font-size:12px; }
      .muelle b { display:block; font-size:13px; }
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

    df = pd.DataFrame(datos.get("buques", []))
    if df.empty:
        st.warning("Todavía no hay datos de buques. Revisa la tarea de GitHub Actions.")
        return
    df["eta_dt"] = df["eta"].map(a_fecha)
    df["etf_dt"] = df["etf"].map(a_fecha)
    df["grupo"] = df["carga"].map(grupo_carga)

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
        "Ocultar embarcaciones de servicio (remolcadores, reparaciones, barcazas)", value=True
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
    izq, der = st.columns([1.3, 1])
    conteo = base["grupo"].value_counts()
    maximo = int(conteo.max()) if not conteo.empty else 1
    barras = "".join(
        f'<div class="barra"><span>{e(g)}</span><div class="fondo">'
        f'<div class="lleno" style="width:{n / maximo * 100:.0f}%"></div></div><b>{n}</b></div>'
        for g, n in conteo.items()
    )
    izq.markdown(f'<div class="tarjeta"><h3>Buques por tipo de carga</h3>{barras}</div>', unsafe_allow_html=True)

    tarjetas = "".join(
        f'<div class="muelle"><b>{e(r.muelle)}</b>{e(r.buque.title())}</div>'
        for r in atracados.sort_values("muelle").itertuples()
    )
    der.markdown(
        f'<div class="tarjeta"><h3>Ocupación de muelles</h3><div class="muelles">'
        f'{tarjetas or "Sin buques atracados"}</div></div>',
        unsafe_allow_html=True,
    )

    st.write("")

    # --- Tabla ---
    with st.container(border=True):
        st.markdown("#### Programación de buques")
        f1, f2, f3 = st.columns([2, 1, 1])
        texto_buscar = f1.text_input("Buscar", placeholder="Buque, naviera o terminal")
        estatus_sel = f2.multiselect("Estatus", ["Atracado", "Por arribar", "Fondeado"],
                                     default=["Atracado", "Por arribar", "Fondeado"])
        cargas_sel = f3.multiselect("Tipo de carga", sorted(base["grupo"].unique()))

        tabla = base[base["estatus"].isin(estatus_sel)]
        if cargas_sel:
            tabla = tabla[tabla["grupo"].isin(cargas_sel)]
        if texto_buscar:
            t = texto_buscar.upper()
            tabla = tabla[
                tabla["buque"].str.upper().str.contains(t, regex=False)
                | tabla["naviera"].str.upper().str.contains(t, regex=False)
                | tabla["terminal"].str.upper().str.contains(t, regex=False)
            ]

        orden = {"Atracado": 0, "Por arribar": 1, "Fondeado": 2}
        tabla = tabla.assign(_o=tabla["estatus"].map(orden),
                             _f=tabla["eta_dt"])
        tabla = tabla.sort_values(["_o", "_f"], na_position="last")

        vista = pd.DataFrame({
            "Buque": tabla["buque"],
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
        st.caption(f"{len(vista)} buques · ETA de fondeados = hora en que fondearon")
        st.download_button(
            "Descargar en Excel (CSV)",
            vista.to_csv(index=False).encode("utf-8-sig"),
            file_name="programacion_buques_veracruz.csv",
            mime="text/csv",
        )

    if datos.get("errores"):
        st.info("Algunas páginas de MediPort no respondieron en la última actualización: "
                + "; ".join(datos["errores"]))

    st.markdown(
        f'<div class="pie"><span>Fuente: {e(datos.get("fuente"))}. Información pública, sujeta a cambios de la autoridad portuaria.</span>'
        '<span>Preparado por Carlos de Santelmo · Ejecutivo Comercial, Grupo CSI</span></div>',
        unsafe_allow_html=True,
    )


dashboard()
