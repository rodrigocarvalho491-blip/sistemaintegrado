import os
import html as html_lib
import streamlit as st

# --- FORÇAR TEMA CLARO GLOBALMENTE NO STREAMLIT ---
os.makedirs(".streamlit", exist_ok=True)
with open(".streamlit/config.toml", "w", encoding="utf-8") as f:
    f.write(
        '[theme]\n'
        'base="light"\n'
        'primaryColor="#0055A5"\n'
        'backgroundColor="#FFFFFF"\n'
        'secondaryBackgroundColor="#F1F5FA"\n'
        'textColor="#1B2A3A"\n'
    )

# --- CONFIGURAÇÃO GLOBAL DA PÁGINA (precisa ser o primeiro comando Streamlit) ---
st.set_page_config(
    page_title="Agenda do Consultor Consigaz",
    page_icon="⚙️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- MÓDULOS DO SISTEMA ---
from banco import carregar_banco_usuarios, salvar_usuario
from visual import _logo_html, aplicar_css_global, cabecalho_pagina

import aba_tratativa
import aba_agenda
import aba_contratos
import aba_vendas
import aba_prospects
import aba_reativacao
import aba_consumo_extra
import aba_notas
import aba_admin

aplicar_css_global()

# --- GERENCIAMENTO DE ESTADO DE AUTENTICAÇÃO E SESSÃO ---
if "autenticado" not in st.session_state: st.session_state.autenticado = False
if "usuario_atual" not in st.session_state: st.session_state.usuario_atual = ""
if "e_admin" not in st.session_state: st.session_state.e_admin = False
if "e_supervisor" not in st.session_state: st.session_state.e_supervisor = False
if "troca_obrigatoria" not in st.session_state: st.session_state.troca_obrigatoria = False
if "filtro_dashboard_ativo" not in st.session_state: st.session_state.filtro_dashboard_ativo = "Todas"
if "ultimo_usuario_logado" not in st.session_state: st.session_state.ultimo_usuario_logado = ""
if "df_excel_agenda" not in st.session_state: st.session_state.df_excel_agenda = None

if "equipamentos" not in st.session_state: st.session_state.equipamentos = []
if "last_central" not in st.session_state: st.session_state.last_central = "Central"
if "reset_counter" not in st.session_state: st.session_state.reset_counter = 0
if "reset_counter_contrato" not in st.session_state: st.session_state.reset_counter_contrato = 0
if "reset_counter_fc" not in st.session_state: st.session_state.reset_counter_fc = 0
if "nota_selecionada_id" not in st.session_state: st.session_state.nota_selecionada_id = None


# =====================================================================
# TELA DE AUTENTICAÇÃO E TROCA OBRIGATÓRIA DE SENHA
# =====================================================================
banco_usuarios = carregar_banco_usuarios()

if not st.session_state.autenticado:
    side_logo_html = _logo_html("cg-side-logo", "cg-side-logo-wrapper")
    st.sidebar.markdown(
        f'<div class="cg-side-brand">{side_logo_html}'
        f'<div class="cg-side-name">Agenda do Consultor</div></div>',
        unsafe_allow_html=True,
    )

    _, col_login, _ = st.columns([1.1, 1.8, 1.1])
    with col_login:
        cabecalho_pagina("Acesso à Agenda do Consultor", "Plataforma Corporativa Consigaz • Insira suas credenciais para continuar.")

        with st.form("form_login_sistema"):
            usuario_input = st.text_input("Usuário", placeholder="Digite seu usuário").strip().lower()
            senha_input = st.text_input("Senha", type="password", placeholder="••••••••").strip()
            st.write("")
            btn_entrar = st.form_submit_button("Entrar no Sistema", type="primary")

            if btn_entrar:
                if usuario_input in banco_usuarios and banco_usuarios[usuario_input]["senha"] == senha_input:
                    usr_data = banco_usuarios[usuario_input]
                    st.session_state.autenticado = True
                    st.session_state.usuario_atual = usuario_input
                    nivel_acc = usr_data["nivel_acesso"]
                    st.session_state.e_admin = (nivel_acc == "admin")
                    st.session_state.e_supervisor = (nivel_acc == "supervisor")
                    st.session_state.troca_obrigatoria = usr_data["precisa_trocar_senha"] or (senha_input == "123456")
                    st.session_state.pop("menu_aba_ativa", None)

                    if st.session_state.ultimo_usuario_logado != usuario_input:
                        st.session_state.df_excel_agenda = None
                        st.session_state.ultimo_usuario_logado = usuario_input
                    st.rerun()
                else:
                    st.error("❌ Usuário ou senha incorretos!")
    st.stop()

if st.session_state.troca_obrigatoria:
    cabecalho_pagina("🔑 Alteração Obrigatória de Senha", "Sua conta está utilizando a senha temporária. Defina sua nova senha pessoal para prosseguir.")

    with st.form("form_troca_senha_obrigat"):
        nova_s1 = st.text_input("Nova Senha Pessoal *", type="password").strip()
        nova_s2 = st.text_input("Confirme a Nova Senha *", type="password").strip()
        btn_mudar_obrigat = st.form_submit_button("🔒 Salvar Nova Senha e Acessar", type="primary")

        if btn_mudar_obrigat:
            if not nova_s1 or not nova_s2:
                st.error("⚠️ Preencha ambos os campos de senha.")
            elif nova_s1 == "123456":
                st.error("⚠️ Escolha uma senha diferente da senha inicial '123456'.")
            elif nova_s1 != nova_s2:
                st.error("⚠️ As senhas digitadas não conferem.")
            else:
                curr_u = st.session_state.usuario_atual
                curr_nivel = banco_usuarios[curr_u]["nivel_acesso"]
                if salvar_usuario(curr_u, nova_s1, nivel_acesso=curr_nivel, precisa_trocar=False):
                    st.session_state.troca_obrigatoria = False
                    st.success("✅ Senha alterada com sucesso!")
                    st.rerun()
    st.stop()


# =====================================================================
# BARRA LATERAL: LOGO, LOGIN/PERFIL, MENU DE ABAS E LOGOUT
# =====================================================================
side_logo_html = _logo_html("cg-side-logo", "cg-side-logo-wrapper")
st.sidebar.markdown(
    f'<div class="cg-side-brand">{side_logo_html}'
    f'<div class="cg-side-name">Agenda do Consultor</div></div>',
    unsafe_allow_html=True,
)

perfil_label = "Administrador" if st.session_state.e_admin else ("Supervisor" if st.session_state.e_supervisor else "Colaborador")
perfil_icon = "⭐" if st.session_state.e_admin else ("📊" if st.session_state.e_supervisor else "👤")
st.sidebar.markdown(
    f'<div class="cg-user-card">'
    f'<div class="cg-user-name">👤 {html_lib.escape(st.session_state.usuario_atual)}</div>'
    f'<div class="cg-user-role">{perfil_icon} Perfil: {perfil_label}</div>'
    f'</div>',
    unsafe_allow_html=True,
)

if st.session_state.e_admin:
    lista_abas = ["⚙️ Painel Admin"]
else:
    lista_abas = [
        "🛠️ Tratativa de Ocorrências",
        "📊 Agenda de Ocorrências",
        "📄 Status de Contratos",
        "💰 Status de Vendas",
        "🎯 Indicação de Prospects",
        "🔁 Reativação de Clientes",
        "⛽ Consumo Extra",
        "📓 Bloco de Notas Pessoal",
    ]
    if st.session_state.e_supervisor:
        lista_abas.append("⚙️ Painel Admin")

if st.session_state.get("menu_aba_ativa") not in lista_abas:
    st.session_state["menu_aba_ativa"] = lista_abas[0]

st.sidebar.markdown('<div class="cg-nav-title">Menu do Sistema</div>', unsafe_allow_html=True)
aba_selecionada = st.sidebar.radio(
    "Navegação",
    lista_abas,
    key="menu_aba_ativa",
    label_visibility="collapsed",
)

# --- BARRA LATERAL LOGOUT ---
st.sidebar.divider()
if st.sidebar.button("🚪 Sair (Logout)", use_container_width=True):
    st.session_state.autenticado = False
    st.session_state.usuario_atual = ""
    st.session_state.e_admin = False
    st.session_state.e_supervisor = False
    st.session_state.troca_obrigatoria = False
    st.session_state.df_excel_agenda = None
    st.session_state.pop("menu_aba_ativa", None)
    st.rerun()


# =====================================================================
# ROTEAMENTO PARA O MÓDULO INDIVIDUAL DE CADA ABA
# =====================================================================
if aba_selecionada == "🛠️ Tratativa de Ocorrências":
    aba_tratativa.render()
elif aba_selecionada == "📊 Agenda de Ocorrências":
    aba_agenda.render()
elif aba_selecionada == "📄 Status de Contratos":
    aba_contratos.render()
elif aba_selecionada == "💰 Status de Vendas":
    aba_vendas.render()
elif aba_selecionada == "🎯 Indicação de Prospects":
    aba_prospects.render()
elif aba_selecionada == "🔁 Reativação de Clientes":
    aba_reativacao.render()
elif aba_selecionada == "⛽ Consumo Extra":
    aba_consumo_extra.render()
elif aba_selecionada == "📓 Bloco de Notas Pessoal":
    aba_notas.render()
elif aba_selecionada == "⚙️ Painel Admin":
    aba_admin.render(banco_usuarios)
