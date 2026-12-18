import os
import base64
import html as html_lib
import json
import streamlit as st
import streamlit.components.v1 as components


# Cores dos status (emoji usado nas abas antigas -> cor da barra lateral do cartão)
EMOJI_PARA_HEX = {
    "🔴": "#EF4444", "🟠": "#F97316", "🟡": "#EAB308", "🟢": "#22C55E",
    "🔵": "#2563EB", "🟣": "#8B5CF6", "💠": "#38BDF8", "🟤": "#92400E",
    "⚫": "#334155", "⚪": "#94A3B8",
}

def renderizar_legenda_status(lista_status, dict_cores, dict_hex=None):
    """Legenda de status com marcador colorido (mesma cor da barra lateral dos cartões)."""
    dict_hex = dict_hex or {}
    for st_name in lista_status:
        cor_hex = dict_hex.get(st_name) or EMOJI_PARA_HEX.get(dict_cores.get(st_name, ""), "#94A3B8")
        st.markdown(
            f'<div style="margin:2px 0;"><span style="display:inline-block;width:11px;height:11px;border-radius:50%;'
            f'background:{html_lib.escape(str(cor_hex))};margin-right:7px;vertical-align:middle;"></span>'
            f'<b>{html_lib.escape(str(st_name))}</b></div>',
            unsafe_allow_html=True,
        )

# --- AUXILIARES E VISUAL ---
DIRETORIO_ATUAL = os.path.dirname(os.path.abspath(__file__))
LOGO_PATH = os.path.join(DIRETORIO_ATUAL, "logo.png")  # Mantido exclusivamente para exportação em PDF
LOGO_APP_PATH = os.path.join(DIRETORIO_ATUAL, "logo_2.png")  # Novo logo exibido apenas nas telas do app
LOGO_APP_B64 = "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"

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Outfit:wght@500;600;700;800&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"], .stApp {
  font-family: 'Plus Jakarta Sans', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif !important;
  background-color: #EEF3F9 !important;
  color: #1B2A3A !important;
}

[data-testid="stHeader"] { background: transparent !important; }
#MainMenu, footer { visibility: hidden; }

/* --- TIPOGRAFIA DE TÍTULOS EM EVIDÊNCIA --- */
h1, h2, h3, .cg-title, [data-testid="stHeading"] {
  font-family: 'Outfit', 'Plus Jakarta Sans', sans-serif !important;
  letter-spacing: -0.02em !important;
  color: #0A2540 !important;
}

[data-testid="stMainBlockContainer"] h1 {
  font-size: 2rem !important;
  font-weight: 800 !important;
}

[data-testid="stMainBlockContainer"] h2 {
  font-size: 1.45rem !important;
  font-weight: 700 !important;
  color: #003366 !important;
  margin-top: 0.6rem !important;
}

[data-testid="stMainBlockContainer"] h3 {
  font-size: 1.22rem !important;
  font-weight: 700 !important;
  color: #0A2540 !important;
  padding: 0.25rem 0 0.25rem 0.8rem !important;
  border-left: 4px solid #0055A5 !important;
  margin-top: 0.4rem !important;
  margin-bottom: 0.85rem !important;
}

[data-testid="stSidebar"] h3 {
  font-family: 'Outfit', sans-serif !important;
  font-size: 0.88rem !important;
  font-weight: 800 !important;
  text-transform: uppercase !important;
  letter-spacing: 0.06em !important;
  color: #0055A5 !important;
  padding-bottom: 0.2rem !important;
  margin-bottom: 0.5rem !important;
}

/* --- SUB-ABAS INTERNAS --- */
div[data-testid="stTabs"] > div[data-baseweb="tab-list"] {
  background: rgba(255, 255, 255, 0.96) !important;
  padding: 0.55rem 0.5rem 0.45rem 0.5rem !important;
  margin-bottom: 1.1rem !important;
  border-bottom: 2px solid #E2E8F0 !important;
  gap: 0.45rem !important;
}

/* --- MENU DE NAVEGAÇÃO NA BARRA LATERAL --- */
[data-testid="stSidebar"] .cg-nav-title {
  font-family: 'Outfit', sans-serif !important;
  font-size: 0.76rem !important;
  font-weight: 800 !important;
  text-transform: uppercase !important;
  letter-spacing: 0.08em !important;
  color: #0055A5 !important;
  margin: 0.35rem 0 0.35rem 0.15rem !important;
}

[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] {
  display: flex !important;
  flex-direction: column !important;
  gap: 0.32rem !important;
}

[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label {
  width: 100% !important;
  margin: 0 !important;
  padding: 0.56rem 0.8rem !important;
  border-radius: 10px !important;
  border: 1px solid #E2E8F0 !important;
  background-color: #FFFFFF !important;
  cursor: pointer !important;
  transition: all 0.18s ease !important;
  display: flex !important;
  align-items: center !important;
}

[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label:hover {
  background-color: #EFF6FF !important;
  border-color: #BFDBFE !important;
  transform: translateX(2px) !important;
}

[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label > div:first-child {
  display: none !important;
}

[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label p {
  font-family: 'Outfit', 'Plus Jakarta Sans', sans-serif !important;
  font-size: 0.92rem !important;
  font-weight: 600 !important;
  color: #334155 !important;
  margin: 0 !important;
  line-height: 1.25 !important;
}

[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label:hover p {
  color: #0055A5 !important;
}

[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label:has(input:checked) {
  background: linear-gradient(135deg, #0055A5 0%, #003D7A 100%) !important;
  border-color: #003D7A !important;
  box-shadow: 0 4px 12px rgba(0, 85, 165, 0.22) !important;
}

[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label:has(input:checked) p {
  color: #FFFFFF !important;
  font-weight: 700 !important;
}

div[data-testid="stTabs"] button[role="tab"] {
  font-family: 'Outfit', 'Plus Jakarta Sans', sans-serif !important;
  font-size: 0.98rem !important;
  font-weight: 600 !important;
  color: #475569 !important;
  background-color: #F8FAFC !important;
  border: 1px solid #E2E8F0 !important;
  border-radius: 10px !important;
  padding: 0.55rem 1.05rem !important;
  transition: all 0.18s ease !important;
}

div[data-testid="stTabs"] button[role="tab"]:hover {
  background-color: #EFF6FF !important;
  color: #0055A5 !important;
  border-color: #BFDBFE !important;
}

div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
  background: linear-gradient(135deg, #0055A5 0%, #003D7A 100%) !important;
  color: #FFFFFF !important;
  font-weight: 700 !important;
  border-color: #003D7A !important;
  box-shadow: 0 4px 12px rgba(0, 85, 165, 0.22) !important;
}

div[data-testid="stTabs"] div[data-baseweb="tab-highlight"] {
  display: none !important;
}

/* --- CONTAINER PRINCIPAL --- */
.block-container, [data-testid="stMainBlockContainer"] {
  max-width: 1460px !important;
  margin: 1.1rem auto 2rem auto !important;
  padding: 1.7rem 2.3rem 2.4rem 2.3rem !important;
  background: #FFFFFF !important;
  border-radius: 18px !important;
  border: 1px solid #E2E8F0 !important;
  box-shadow: 0 2px 6px rgba(10, 37, 64, 0.04), 0 12px 32px rgba(10, 37, 64, 0.07) !important;
}

/* --- CABEÇALHO EXECUTIVO CONSIGAZ --- */
.cg-header { 
  display: flex; 
  align-items: center; 
  gap: 1.4rem; 
  position: relative;
  padding: 1.1rem 1.4rem;
  margin-bottom: 1.75rem; 
  background: linear-gradient(135deg, #F8FBFF 0%, #EDF4FC 100%);
  border: 1px solid #D6E4F5;
  border-radius: 14px;
  box-shadow: 0 2px 10px rgba(0, 85, 165, 0.05);
}
.cg-header::after { 
  content: ""; 
  position: absolute; 
  left: 1.4rem; 
  bottom: -1px; 
  width: 150px; 
  height: 4px; 
  border-radius: 4px; 
  background: linear-gradient(90deg, #0055A5 0%, #F28C28 100%); 
}

.cg-logo-wrapper {
  background: #FFFFFF;
  padding: 8px 14px;
  border-radius: 12px;
  box-shadow: 0 3px 10px rgba(10, 37, 64, 0.07);
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1px solid #E2E8F0;
  flex-shrink: 0;
}
.cg-logo { height: 50px; max-width: 100%; width: auto; display: block; object-fit: contain; }
.cg-header-sep { width: 2px; align-self: stretch; background: linear-gradient(180deg, #CBD5E1 0%, #E2E8F0 100%); }
.cg-title { 
  font-family: 'Outfit', sans-serif !important;
  font-size: 1.82rem !important; 
  font-weight: 800 !important; 
  line-height: 1.18 !important; 
  color: #0A2540 !important; 
  letter-spacing: -0.025em !important;
}
.cg-subtitle { 
  font-size: 0.95rem !important; 
  margin-top: 0.28rem !important; 
  color: #475569 !important; 
  font-weight: 500 !important; 
}

/* --- BARRA LATERAL --- */
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #FFFFFF 0%, #F8FAFC 100%) !important;
  border-right: 1px solid #E2E8F0 !important;
}
.cg-side-brand { 
  padding: 0.9rem 0.6rem 1.2rem 0.6rem; 
  margin-bottom: 1rem; 
  border-bottom: 1px solid #E2E8F0; 
  text-align: center;
}
.cg-side-logo-wrapper {
  background: #FFFFFF;
  padding: 8px 14px;
  border-radius: 12px;
  display: inline-block;
  border: 1px solid #E2E8F0;
  box-shadow: 0 3px 10px rgba(10, 37, 64, 0.06);
}
.cg-side-logo { height: 36px; max-width: 100%; width: auto; display: inline-block; object-fit: contain; }
.cg-side-name { 
  margin-top: 0.65rem; 
  font-family: 'Outfit', sans-serif !important;
  font-size: 0.74rem; 
  font-weight: 700; 
  color: #0055A5 !important; 
  letter-spacing: 0.09em; 
  text-transform: uppercase; 
}

.cg-user-card {
  background: #F0F7FF;
  border: 1px solid #BFDBFE;
  border-left: 4px solid #0055A5;
  border-radius: 10px;
  padding: 0.65rem 0.85rem;
  margin-bottom: 0.75rem;
}
.cg-user-name {
  font-size: 0.88rem;
  font-weight: 700;
  color: #0A2540;
}
.cg-user-role {
  font-size: 0.76rem;
  font-weight: 600;
  color: #0055A5;
  margin-top: 2px;
}

/* --- BOTÕES PADRÃO --- */
div.stButton > button,
div.stFormSubmitButton > button,
div.stDownloadButton > button {
  width: 100%;
  padding: 0.62rem 0.85rem !important;
  border-radius: 10px !important;
  font-family: 'Plus Jakarta Sans', sans-serif !important;
  font-weight: 700 !important;
  transition: all 0.2s ease !important;
}

div.stButton > button[kind="primary"],
div.stFormSubmitButton > button[kind="primary"],
div.stDownloadButton > button {
  background: linear-gradient(135deg, #0055A5 0%, #003F7F 100%) !important;
  color: #FFFFFF !important;
  border: none !important;
  box-shadow: 0 3px 10px rgba(0, 85, 165, 0.22) !important;
}

div.stButton > button[kind="primary"]:hover,
div.stFormSubmitButton > button[kind="primary"]:hover,
div.stDownloadButton > button:hover {
  transform: translateY(-2px) !important;
  box-shadow: 0 6px 16px rgba(0, 85, 165, 0.3) !important;
}

div.stButton > button[kind="secondary"] {
  background-color: #FFFFFF !important;
  color: #0A2540 !important;
  border: 1px solid #CBD5E1 !important;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.05) !important;
}

div.stButton > button[kind="secondary"]:hover {
  transform: translateY(-2px) !important;
  background-color: #F0F7FF !important;
  border-color: #0055A5 !important;
  color: #0055A5 !important;
  box-shadow: 0 4px 12px rgba(0, 85, 165, 0.14) !important;
}

/* --- PAINEL DE BOTÕES KPI DA AGENDA DE OCORRÊNCIAS (MESMO LAYOUT DOS CARDS DE MÉTRICAS) --- */
.element-container:has(.cg-kpi-marker) + .element-container [data-testid="stHorizontalBlock"],
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] [data-testid="stHorizontalBlock"] {
  gap: 0.85rem !important;
  margin-top: 0.35rem !important;
  margin-bottom: 0.5rem !important;
}

.element-container:has(.cg-kpi-marker) + .element-container div.stButton > button,
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] div.stButton > button {
  min-height: 92px !important;
  padding: 0.8rem 1rem !important;
  border-radius: 12px !important;
  display: flex !important;
  flex-direction: column !important;
  align-items: flex-start !important;
  justify-content: center !important;
  text-align: left !important;
  transition: all 0.2s ease !important;
}

/* Cartões Inativos com o mesmo layout limpo dos cards de métrica */
.element-container:has(.cg-kpi-marker) + .element-container div.stButton > button[kind="secondary"],
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] div.stButton > button[kind="secondary"] {
  background: #F8FAFC !important;
  border: 1px solid #E2E8F0 !important;
  border-top: 3px solid #0055A5 !important;
  color: #0A2540 !important;
  box-shadow: none !important;
}

.element-container:has(.cg-kpi-marker) + .element-container div.stButton > button[kind="secondary"]:hover,
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] div.stButton > button[kind="secondary"]:hover {
  transform: translateY(-2px) !important;
  background: #F0F7FF !important;
  border-color: #BFDBFE !important;
  border-top: 3px solid #0055A5 !important;
  box-shadow: 0 4px 12px rgba(0, 85, 165, 0.12) !important;
}

/* Cartão Ativo (Filtro Selecionado) */
.element-container:has(.cg-kpi-marker) + .element-container div.stButton > button[kind="primary"],
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] div.stButton > button[kind="primary"] {
  background: linear-gradient(135deg, #0055A5 0%, #003F7F 100%) !important;
  border: 1px solid #003F7F !important;
  border-top: 3px solid #F28C28 !important;
  color: #FFFFFF !important;
  box-shadow: 0 6px 16px rgba(0, 85, 165, 0.24) !important;
  transform: translateY(-1px) !important;
}

.element-container:has(.cg-kpi-marker) + .element-container div.stButton > button[kind="primary"] p,
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] div.stButton > button[kind="primary"] p {
  color: #FFFFFF !important;
}

/* Rótulo no topo (1ª linha) e Número em evidência embaixo (2ª linha), igual ao st.metric */
.element-container:has(.cg-kpi-marker) + .element-container div.stButton > button p:first-child,
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] div.stButton > button p:first-child {
  font-family: 'Plus Jakarta Sans', sans-serif !important;
  font-size: 0.86rem !important;
  font-weight: 600 !important;
  color: #475569 !important;
  line-height: 1.25 !important;
  margin: 0 0 6px 0 !important;
  letter-spacing: 0 !important;
}

.element-container:has(.cg-kpi-marker) + .element-container div.stButton > button[kind="primary"] p:first-child,
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] div.stButton > button[kind="primary"] p:first-child {
  color: #DBEAFE !important;
}

.element-container:has(.cg-kpi-marker) + .element-container div.stButton > button p:last-child,
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] div.stButton > button p:last-child {
  font-family: 'Outfit', sans-serif !important;
  font-size: 1.95rem !important;
  font-weight: 800 !important;
  color: #0A2540 !important;
  line-height: 1.1 !important;
  margin: 0 !important;
  letter-spacing: -0.02em !important;
}

.element-container:has(.cg-kpi-marker) + .element-container div.stButton > button[kind="primary"] p:last-child,
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] div.stButton > button[kind="primary"] p:last-child {
  color: #FFFFFF !important;
}

/* --- CARDS DE MÉTRICAS, INPUTS E EXPANDERS (TEMA CLARO LIMPO) --- */
[data-testid="stMetric"] {
  background: #F8FAFC !important;
  border: 1px solid #E2E8F0 !important;
  border-top: 3px solid #0055A5 !important;
  border-radius: 12px !important;
  padding: 0.8rem 1rem !important;
}
[data-testid="stMetricValue"] {
  font-family: 'Outfit', sans-serif !important;
  font-weight: 800 !important;
  color: #0A2540 !important;
}

[data-testid="stExpander"] {
  background-color: #FFFFFF !important;
  border: 1px solid #CBD5E1 !important;
  border-radius: 12px !important;
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04) !important;
}

div[data-baseweb="input"] > div,
div[data-baseweb="textarea"] > div,
div[data-baseweb="select"] > div {
  border-radius: 10px !important;
  border-color: #CBD5E1 !important;
  background-color: #FFFFFF !important;
}

div[data-baseweb="input"] > div:focus-within,
div[data-baseweb="textarea"] > div:focus-within,
div[data-baseweb="select"] > div:focus-within {
  border-color: #0055A5 !important;
  box-shadow: 0 0 0 3px rgba(0, 85, 165, 0.12) !important;
}

hr {
  border-color: #E2E8F0 !important;
  margin-top: 1.15rem !important;
  margin-bottom: 1.15rem !important;
}
</style>
"""


def aplicar_css_global():
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def botao_copiar_customizado(texto_para_copiar, chave_unica, label_btn="📄 Copiar Texto Completo"):
    texto_norm = str(texto_para_copiar).replace("\r\n", "\n").replace("\r", "\n")
    texto_js = json.dumps(texto_norm).replace("</", "<\\/")
    component_html = f"""
    <div style="margin-top: 5px; margin-bottom: 10px;">
        <button id="btn_{chave_unica}" onclick="copiarTexto_{chave_unica}()" style="
            background: linear-gradient(135deg, #0055A5 0%, #003F7F 100%); color: white; padding: 9px 18px; border: none;
            border-radius: 10px; font-family: 'Plus Jakarta Sans', sans-serif; font-weight: 700; font-size: 13.5px; cursor: pointer;
            display: inline-flex; align-items: center; gap: 8px; box-shadow: 0 3px 10px rgba(0,85,165,0.22);
        ">{label_btn}</button>
        <span id="msg_{chave_unica}" style="margin-left: 10px; color: #15803D; font-family: 'Plus Jakarta Sans', sans-serif; font-weight: 700; font-size: 13px; display: none;">Copiado com sucesso!</span>
    </div>
    <script>
    const TEXTO_{chave_unica} = {texto_js};

    function escapeHtml_{chave_unica}(s) {{
        return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }}

    function copiarFallback_{chave_unica}(texto) {{
        const ta = document.createElement('textarea');
        ta.value = texto;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.focus();
        ta.select();
        let ok = false;
        try {{ ok = document.execCommand('copy'); }} catch (e) {{ ok = false; }}
        document.body.removeChild(ta);
        return ok;
    }}

    function mostrarMsg_{chave_unica}(ok) {{
        const msg = document.getElementById("msg_{chave_unica}");
        msg.textContent = ok ? "Copiado com sucesso!" : "Não foi possível copiar. Selecione o texto acima e use Ctrl+C.";
        msg.style.color = ok ? "#15803D" : "#b00020";
        msg.style.display = "inline";
        setTimeout(function() {{ msg.style.display = "none"; }}, ok ? 2500 : 5000);
    }}

    async function copiarTexto_{chave_unica}() {{
        const texto = TEXTO_{chave_unica};
        let ok = false;
        try {{
            if (navigator.clipboard && navigator.clipboard.write && window.ClipboardItem) {{
                const html = '<div>' + escapeHtml_{chave_unica}(texto).replace(/\\n/g, '<br>') + '</div>';
                const item = new ClipboardItem({{
                    'text/plain': new Blob([texto], {{ type: 'text/plain' }}),
                    'text/html': new Blob([html], {{ type: 'text/html' }})
                }});
                await navigator.clipboard.write([item]);
                ok = true;
            }} else if (navigator.clipboard && navigator.clipboard.writeText) {{
                await navigator.clipboard.writeText(texto);
                ok = true;
            }}
        }} catch (e) {{
            ok = false;
        }}
        if (!ok) {{
            ok = copiarFallback_{chave_unica}(texto);
        }}
        mostrarMsg_{chave_unica}(ok);
    }}
    </script>
    """
    components.html(component_html, height=52)

@st.cache_data(show_spinner=False)
def _logo_base64(caminho):
    if LOGO_APP_B64:
        return LOGO_APP_B64
    try:
        with open(caminho, "rb") as f:
            return base64.b64encode(f.read()).decode("ascii")
    except Exception:
        return ""

def _logo_html(classe_img, classe_wrapper=""):
    b64 = _logo_base64(LOGO_APP_PATH)
    if not b64: return ""
    img_tag = f'<img class="{classe_img}" src="data:image/png;base64,{b64}" alt="Consigaz">'
    return f'<div class="{classe_wrapper}">{img_tag}</div>' if classe_wrapper else img_tag

def cabecalho_pagina(titulo, subtitulo):
    logo = _logo_html("cg-logo", "cg-logo-wrapper")
    separador = '<div class="cg-header-sep"></div>' if logo else ""
    st.markdown(
        f'<div class="cg-header">{logo}{separador}<div>'
        f'<div class="cg-title">{html_lib.escape(titulo)}</div>'
        f'<div class="cg-subtitle">{html_lib.escape(subtitulo)}</div>'
        f'</div></div>',
        unsafe_allow_html=True,
    )
