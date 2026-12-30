"""Identidade visual: CSS, logo, cabeçalho das telas, legenda de status e botão de copiar."""

import base64
import html as html_lib
import json
import streamlit as st
import streamlit.components.v1 as components

from core.config import LOGO_APP_B64, LOGO_APP_PATH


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


CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Outfit:wght@500;600;700;800&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"], .stApp {
  font-family: 'Plus Jakarta Sans', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif !important;
  background: linear-gradient(180deg, #F4F7FB 0%, #EAF0F7 100%) !important;
  color: #1B2A3A !important;
  -webkit-font-smoothing: antialiased;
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

/* --- NAVEGAÇÃO SUPERIOR (ABAS FIXAS) --- */
div[data-testid="stTabs"] > div[data-baseweb="tab-list"] {
  position: sticky !important;
  top: 0px !important;
  z-index: 9999 !important;
  background: rgba(255, 255, 255, 0.96) !important;
  backdrop-filter: blur(8px) !important;
  padding: 0.7rem 0.6rem 0.55rem 0.6rem !important;
  margin-bottom: 1.25rem !important;
  border-bottom: 2px solid #E2E8F0 !important;
  gap: 0.45rem !important;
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

/* --- CONTAINER PRINCIPAL (conteúdo direto sobre o fundo; cada bloco é seu próprio cartão) --- */
.block-container, [data-testid="stMainBlockContainer"] {
  max-width: 1480px !important;
  margin: 0.4rem auto 2rem auto !important;
  padding: 1.4rem 2rem 2.4rem 2rem !important;
  background: transparent !important;
  border: none !important;
  box-shadow: none !important;
}

/* --- CABEÇALHO EXECUTIVO CONSIGAZ --- */
.cg-header { 
  display: flex; 
  align-items: center; 
  gap: 1.4rem; 
  position: relative;
  padding: 1.1rem 1.4rem;
  margin-bottom: 1.75rem; 
  background: #FFFFFF;
  border: 1px solid #E2E8F0;
  border-radius: 16px;
  box-shadow: 0 1px 3px rgba(10, 37, 64, 0.05), 0 8px 24px rgba(10, 37, 64, 0.06);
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

/* --- BARRA LATERAL (azul institucional escuro) --- */
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #0A2540 0%, #0B3260 100%) !important;
  border-right: none !important;
  box-shadow: 4px 0 24px rgba(10, 37, 64, 0.18) !important;
}
[data-testid="stSidebar"] hr { border-color: rgba(255, 255, 255, 0.14) !important; }
[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button,
[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] svg,
[data-testid="stSidebarCollapseButton"] svg { color: #CBD5E1 !important; fill: #CBD5E1 !important; }
.cg-side-brand { 
  padding: 0.6rem 0.4rem 1.1rem 0.4rem; 
  margin-bottom: 0.9rem; 
  border-bottom: 1px solid rgba(255, 255, 255, 0.14); 
  text-align: center;
}
.cg-side-logo-wrapper {
  background: #FFFFFF;
  padding: 8px 16px;
  border-radius: 12px;
  display: inline-block;
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.22);
}
.cg-side-logo { height: 36px; max-width: 100%; width: auto; display: inline-block; object-fit: contain; }
.cg-side-name { 
  margin-top: 0.7rem; 
  font-family: 'Outfit', sans-serif !important;
  font-size: 0.72rem; 
  font-weight: 700; 
  color: #F5A94F !important; 
  letter-spacing: 0.14em; 
  text-transform: uppercase; 
}

.cg-user-card {
  background: rgba(255, 255, 255, 0.07);
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-left: 4px solid #F28C28;
  border-radius: 12px;
  padding: 0.65rem 0.85rem;
  margin-bottom: 0.9rem;
}
.cg-user-name {
  font-size: 0.88rem;
  font-weight: 700;
  color: #FFFFFF !important;
}
.cg-user-role {
  font-size: 0.76rem;
  font-weight: 600;
  color: #9CC4F0 !important;
  margin-top: 2px;
}

/* --- MENU LATERAL (abas como botões) --- */
.cg-menu-titulo {
  font-family: 'Outfit', sans-serif !important;
  font-size: 0.7rem; font-weight: 700; letter-spacing: 0.14em;
  text-transform: uppercase; color: #7F9BBF !important;
  margin: 0.3rem 0 0.45rem 0.25rem;
}
[data-testid="stSidebar"] div.stButton > button {
  justify-content: flex-start !important;
  text-align: left !important;
  padding: 0.6rem 0.85rem !important;
}
[data-testid="stSidebar"] div.stButton > button p { text-align: left !important; }
[data-testid="stSidebar"] div.stButton > button[kind="secondary"] {
  background: transparent !important;
  color: #D5E2F2 !important;
  border: 1px solid transparent !important;
  box-shadow: none !important;
  font-weight: 600 !important;
}
[data-testid="stSidebar"] div.stButton > button[kind="secondary"] p { color: #D5E2F2 !important; }
[data-testid="stSidebar"] div.stButton > button[kind="secondary"]:hover {
  background: rgba(255, 255, 255, 0.10) !important;
  border-color: rgba(255, 255, 255, 0.16) !important;
  transform: none !important;
  box-shadow: none !important;
}
[data-testid="stSidebar"] div.stButton > button[kind="secondary"]:hover p { color: #FFFFFF !important; }
[data-testid="stSidebar"] div.stButton > button[kind="primary"] {
  background: #0055A5 !important;
  color: #FFFFFF !important;
  border: 1px solid #2B7BD0 !important;
  border-left: 4px solid #F28C28 !important;
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.25) !important;
  transform: none !important;
}
[data-testid="stSidebar"] div.stButton > button[kind="primary"] p { color: #FFFFFF !important; }

/* --- TELA INICIAL: atalhos (botões com ícone + título) --- */
[class*="st-key-home_card_"] div.stButton > button[kind="secondary"] {
  min-height: 84px !important;
  padding: 0.9rem 1.2rem !important;
  border-radius: 14px !important;
  justify-content: flex-start !important;
  text-align: left !important;
  background: #FFFFFF !important;
  border: 1px solid #E2E8F0 !important;
  border-left: 5px solid #0055A5 !important;
  box-shadow: 0 1px 3px rgba(10, 37, 64, 0.05) !important;
  transition: all 0.18s ease !important;
}
[class*="st-key-home_card_"] div.stButton > button[kind="secondary"] p {
  font-family: 'Outfit', sans-serif !important;
  font-size: 1.08rem !important;
  font-weight: 700 !important;
  color: #0A2540 !important;
  text-align: left !important;
  margin: 0 !important;
}
[class*="st-key-home_card_"] div.stButton > button[kind="secondary"]:hover {
  transform: translateY(-2px) !important;
  border-left-color: #F28C28 !important;
  box-shadow: 0 8px 20px rgba(0, 85, 165, 0.14) !important;
}
[class*="st-key-home_card_"] div.stButton > button[kind="secondary"]:hover p { color: #0055A5 !important; }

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
  border-radius: 14px !important;
  padding: 0.8rem 1rem !important;
  background: #FFFFFF !important;
  box-shadow: 0 1px 3px rgba(10, 37, 64, 0.05) !important;
}
[data-testid="stMetricValue"] {
  font-family: 'Outfit', sans-serif !important;
  font-weight: 800 !important;
  color: #0A2540 !important;
  font-size: clamp(1.35rem, 1.75vw, 2rem) !important;
  line-height: 1.15 !important;
}
/* Mostra o valor completo (sem "...") quando o cartão é estreito: o texto quebra de linha em vez de ser cortado */
[data-testid="stMetricValue"],
[data-testid="stMetricValue"] > div,
[data-testid="stMetricValue"] div,
[data-testid="stMetricValue"] p {
  overflow: visible !important;
  text-overflow: clip !important;
  white-space: normal !important;
  word-break: normal !important;
  overflow-wrap: anywhere !important;
}
[data-testid="stMetricLabel"], [data-testid="stMetricLabel"] * {
  overflow: visible !important;
  text-overflow: clip !important;
  white-space: normal !important;
}

[data-testid="stExpander"] {
  background-color: #FFFFFF !important;
  border: 1px solid #E2E8F0 !important;
  border-radius: 14px !important;
  box-shadow: 0 1px 3px rgba(10, 37, 64, 0.05) !important;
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

/* Barra de rolagem discreta */
::-webkit-scrollbar { width: 10px; height: 10px; }
::-webkit-scrollbar-thumb { background: #C3CFDD; border-radius: 8px; border: 2px solid transparent; background-clip: content-box; }
::-webkit-scrollbar-thumb:hover { background: #9FB1C6; background-clip: content-box; border: 2px solid transparent; }

hr {
  border-color: #E2E8F0 !important;
  margin-top: 1.15rem !important;
  margin-bottom: 1.15rem !important;
}

/* ====================== CELULAR E TABLET ====================== */
@media (max-width: 900px) {
  .block-container, [data-testid="stMainBlockContainer"] {
    padding: 0.9rem 1rem 2rem 1rem !important;
    margin-top: 0 !important;
  }
  .cg-header { flex-wrap: wrap; gap: 0.8rem; padding: 0.9rem 1rem; margin-bottom: 1.2rem; }
  .cg-title { font-size: 1.4rem !important; }
  .cg-subtitle { font-size: 0.85rem !important; }
  .cg-logo-wrapper { padding: 6px 10px; }
  .cg-header-sep { display: none; }
  .cg-header::after { left: 1rem; width: 110px; }
  /* colunas do Streamlit: 2 por linha em tablet pequeno */
  [data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; row-gap: 0.6rem !important; }
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
  [data-testid="stHorizontalBlock"] > [data-testid="column"] {
    min-width: calc(50% - 1rem) !important;
    flex: 1 1 calc(50% - 1rem) !important;
  }
  /* tabelas e editores rolam para o lado dentro do próprio quadro, sem invadir o conteúdo */
  [data-testid="stDataFrame"], [data-testid="stDataFrameResizable"], [data-testid="stTable"] {
    max-width: 100% !important; overflow-x: auto !important;
  }
  [data-testid="stTable"] table { display: block; overflow-x: auto; white-space: nowrap; }
  /* toque: botões com área confortável */
  div.stButton > button, div.stDownloadButton > button, div[data-testid="stFormSubmitButton"] > button {
    min-height: 2.8rem !important;
  }
  /* 16px nos campos evita o zoom automático do iPhone ao digitar */
  input, textarea, select, [data-baseweb="select"] * { font-size: 16px !important; }
  [data-testid="stMetric"] { padding: 0.65rem 0.8rem !important; }
  h1 { font-size: 1.6rem !important; } h2 { font-size: 1.35rem !important; } h3 { font-size: 1.15rem !important; }
}
@media (max-width: 560px) {
  .block-container, [data-testid="stMainBlockContainer"] { padding: 0.7rem 0.6rem 2rem 0.6rem !important; }
  /* celular: uma coluna por linha (formulários e cartões não se espremem) */
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
  [data-testid="stHorizontalBlock"] > [data-testid="column"] {
    min-width: 100% !important;
    flex: 1 1 100% !important;
  }
  .cg-title { font-size: 1.2rem !important; }
  [class*="st-key-home_card_"] div.stButton > button[kind="secondary"] { min-height: 64px !important; }
  [data-testid="stMetricValue"] { font-size: 1.5rem !important; }
}
</style>
"""


def aplicar_tema():
    """Aplica o CSS da identidade visual (deve ser chamada a cada execução da página)."""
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


def css_logo_botao_inicio():
    """CSS que transforma o botão de chave 'logo_voltar_inicio' (menu lateral) no logo clicável.
    Devolve '' se o arquivo do logo não existir (nesse caso o botão aparece como texto)."""
    b64 = _logo_base64(LOGO_APP_PATH)
    if not b64:
        return ""
    sel = '[data-testid="stSidebar"] [class*="st-key-logo_voltar_inicio"] div.stButton > button[kind="secondary"]'
    regra = (
        "{ height: 64px !important; min-height: 64px !important; width: 100% !important;"
        f" background: #FFFFFF url(data:image/png;base64,{b64}) center / auto 36px no-repeat !important;"
        " border: none !important; border-radius: 12px !important; padding: 0 !important;"
        " box-shadow: 0 4px 14px rgba(0,0,0,0.22) !important; color: transparent !important;"
        " font-size: 0 !important; cursor: pointer !important; transition: transform .15s ease, box-shadow .15s ease !important; }"
    )
    hover = "{ transform: translateY(-2px) !important; box-shadow: 0 8px 20px rgba(0,0,0,0.32) !important; background-color: #FFFFFF !important; }"
    return f"<style>{sel}{regra} {sel}:hover{hover} {sel} p{{ display: none !important; }}</style>"
