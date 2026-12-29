"""
Agenda do Consultor Consigaz — arquivo principal (casca do sistema).

Aqui ficam apenas: tema, login, menu lateral e a criação das abas.
O conteúdo de cada aba está em abas/<nome>.py; componentes compartilhados em componentes/ e infraestrutura em core/.
Consulte o GUIA_ESTRUTURA.md para saber qual arquivo editar em cada caso.
"""
import html as html_lib
import os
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

# --- CONFIGURAÇÃO GLOBAL DA PÁGINA ---
st.set_page_config(
    page_title="Agenda do Consultor Consigaz", 
    page_icon="⚙️", 
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- MÓDULOS DO SISTEMA (importados depois do set_page_config, que deve ser o 1º comando do Streamlit) ---
from core.db import carregar_banco_usuarios, salvar_usuario
from core.tema import _logo_html, aplicar_tema, cabecalho_pagina, css_logo_botao_inicio
from abas import admin, administradoras, agenda, consumo_extra, contratos, inicio, lista_pecas, notas, prospects, reativacao, tratativa, vendas

aplicar_tema()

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
                    
                    if st.session_state.ultimo_usuario_logado != usuario_input:
                        st.session_state.df_excel_agenda = None
                        for _k in ("agenda_arquivo_nome", "agenda_arquivo_bytes", "agenda_hash_arquivo", "Tratadas_Temp"):
                            st.session_state.pop(_k, None)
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
# SISTEMA AUTENTICADO & ABAS SUPERIORES
# =====================================================================
# Logo clicável: leva para a tela inicial (Menu). O CSS transforma este botão no logo.
_css_logo = css_logo_botao_inicio()
if _css_logo:
    st.sidebar.markdown(_css_logo, unsafe_allow_html=True)
if st.sidebar.button(
    "Início" if _css_logo else "🏠 Voltar ao início",
    key="logo_voltar_inicio",
    help="Voltar ao menu inicial",
    use_container_width=True,
):
    if not st.session_state.e_admin:
        st.session_state.aba_ativa = inicio.NOME_INICIO
    st.rerun()
st.sidebar.markdown('<div class="cg-side-brand"><div class="cg-side-name">Agenda do Consultor</div></div>', unsafe_allow_html=True)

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
        inicio.NOME_INICIO,
        "🛠️ Tratativa de Ocorrências",
        "📊 Agenda de Ocorrências",
        "📄 Status de Contratos",
        "💰 Status de Vendas",
        "🎯 Indicação de Prospects",
        "🔁 Reativação de Clientes",
        "⛽ Consumo Extra",
        "🏢 Administradoras",
        "📦 Lista de Peças",
        "📓 Bloco de Notas Pessoal"
    ]
    if st.session_state.e_supervisor:
        lista_abas.append("⚙️ Painel Admin")

# --- MENU LATERAL (substitui as abas superiores) ---
if st.session_state.get("aba_ativa") not in lista_abas:
    st.session_state.aba_ativa = lista_abas[0]

st.sidebar.markdown('<div class="cg-menu-titulo">Menu</div>', unsafe_allow_html=True)
for _i, _nome_aba in enumerate(lista_abas):
    _ativa = (st.session_state.aba_ativa == _nome_aba)
    if st.sidebar.button(
        _nome_aba,
        key=f"menu_aba_{_i}",
        type="primary" if _ativa else "secondary",
        use_container_width=True,
    ):
        if not _ativa:
            st.session_state.aba_ativa = _nome_aba
            st.rerun()

def _aba_se_ativa(nome):
    """Devolve um container para a aba escolhida no menu; None para as demais."""
    return st.container() if st.session_state.aba_ativa == nome else None

if st.session_state.e_admin:
    aba_admin = _aba_se_ativa("⚙️ Painel Admin")
    aba_tratativa = None
    aba_agenda = None
    aba_contratos = None
    aba_vendas = None
    aba_prospects = None
    aba_reativacao = None
    aba_consumo_extra = None
    aba_notas = None
    aba_inicio = None
    aba_lista_pecas = None
    aba_administradoras = None
else:
    aba_inicio = _aba_se_ativa(inicio.NOME_INICIO)
    aba_tratativa = _aba_se_ativa("🛠️ Tratativa de Ocorrências")
    aba_agenda = _aba_se_ativa("📊 Agenda de Ocorrências")
    aba_contratos = _aba_se_ativa("📄 Status de Contratos")
    aba_vendas = _aba_se_ativa("💰 Status de Vendas")
    aba_prospects = _aba_se_ativa("🎯 Indicação de Prospects")
    aba_reativacao = _aba_se_ativa("🔁 Reativação de Clientes")
    aba_consumo_extra = _aba_se_ativa("⛽ Consumo Extra")
    aba_administradoras = _aba_se_ativa("🏢 Administradoras")
    aba_lista_pecas = _aba_se_ativa("📦 Lista de Peças")
    aba_notas = _aba_se_ativa("📓 Bloco de Notas Pessoal")
    aba_admin = _aba_se_ativa("⚙️ Painel Admin") if st.session_state.e_supervisor else None

if "nota_selecionada_id" not in st.session_state: st.session_state.nota_selecionada_id = None

# =====================================================================
# ABA 1: TRATATIVA DE OCORRÊNCIAS
# =====================================================================
if aba_inicio is not None:
    inicio.renderizar(aba_inicio, lista_abas)

if aba_administradoras is not None:
    administradoras.renderizar(aba_administradoras)

if aba_lista_pecas is not None:
    lista_pecas.renderizar(aba_lista_pecas)

if aba_tratativa is not None:
    tratativa.renderizar(aba_tratativa)


# =====================================================================
# ABA 2: AGENDA DE OCORRÊNCIAS
# =====================================================================
if aba_agenda is not None:
    agenda.renderizar(aba_agenda)


# =====================================================================
# ABA 3: STATUS DE CONTRATOS
# =====================================================================
if aba_contratos is not None:
    contratos.renderizar(aba_contratos)


# =====================================================================
# ABA 4: STATUS DE VENDAS
# =====================================================================
if aba_vendas is not None:
    vendas.renderizar(aba_vendas)


# =====================================================================
# ABA 5: INDICAÇÃO DE PROSPECTS
# =====================================================================
if aba_prospects is not None:
    prospects.renderizar(aba_prospects)


# =====================================================================
# ABA: REATIVAÇÃO DE CLIENTES
# =====================================================================
if aba_reativacao is not None:
    reativacao.renderizar(aba_reativacao)


# =====================================================================
# ABA: CONSUMO EXTRA
# =====================================================================
if aba_consumo_extra is not None:
    consumo_extra.renderizar(aba_consumo_extra)


# =====================================================================
# ABA 6: BLOCO DE NOTAS PESSOAL
# =====================================================================
if aba_notas is not None:
    notas.renderizar(aba_notas)


# =====================================================================
# PAINEL ADMIN / SUPERVISOR
# =====================================================================
if aba_admin is not None:
    admin.renderizar(aba_admin)

# --- BARRA LATERAL LOGOUT ---
st.sidebar.divider()
if st.sidebar.button("🚪 Sair (Logout)", use_container_width=True):
    st.session_state.autenticado = False
    st.session_state.usuario_atual = ""
    st.session_state.e_admin = False
    st.session_state.e_supervisor = False
    st.session_state.troca_obrigatoria = False
    st.session_state.df_excel_agenda = None
    for _k in ("agenda_arquivo_nome", "agenda_arquivo_bytes", "agenda_hash_arquivo", "Tratadas_Temp"):
        st.session_state.pop(_k, None)  # logout libera um novo upload na Agenda
    st.session_state.pop("aba_ativa", None)
    st.rerun()
