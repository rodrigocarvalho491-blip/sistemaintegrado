"""Tela inicial (Menu): atalhos para todas as abas do sistema."""

import html as html_lib
import streamlit as st

from core.tema import cabecalho_pagina

NOME_INICIO = "🏠 Início"

# Descrição curta exibida em cada atalho (a chave é o nome do botão no menu lateral).
DESCRICOES = {
    "🛠️ Tratativa de Ocorrências": "Registre e acompanhe as tratativas de ocorrências com os clientes.",
    "📊 Agenda de Ocorrências": "Importe a planilha e acompanhe prazos, SLAs e ocorrências por cidade.",
    "📄 Status de Contratos": "Quadro Kanban com o andamento dos contratos, mês a mês.",
    "💰 Status de Vendas": "Quadro Kanban com as vendas, valores e comissões.",
    "🎯 Indicação de Prospects": "Acompanhe os prospects indicados e seus status.",
    "🔁 Reativação de Clientes": "Kanban de reativação, com comodato e volume em kg.",
    "⛽ Consumo Extra": "Kanban de consumo extra, com comodato adicionado e volume em kg.",
    "📦 Lista de Peças": "Monte a lista de peças, envie pelo WhatsApp ou baixe a planilha.",
    "📓 Bloco de Notas Pessoal": "Suas anotações pessoais, salvas na sua conta.",
    "⚙️ Painel Admin": "Gestão de usuários, perfis e acessos ao sistema.",
}

COLUNAS = 3


def renderizar(aba_inicio, lista_abas):
    """Tela Menu. Para alterar esta tela, edite somente este arquivo."""
    with aba_inicio:
        cabecalho_pagina("Menu Inicial", "Acesso rápido a todos os módulos do sistema")

        usuario = html_lib.escape(str(st.session_state.get("usuario_atual", "")))
        st.markdown(f"### 👋 Olá, {usuario}! Para onde vamos?")

        atalhos = [nome for nome in lista_abas if nome != NOME_INICIO]
        for ini in range(0, len(atalhos), COLUNAS):
            st.markdown('<div class="cg-home-marker"></div>', unsafe_allow_html=True)
            colunas = st.columns(COLUNAS)
            for col, nome in zip(colunas, atalhos[ini:ini + COLUNAS]):
                with col:
                    desc = DESCRICOES.get(nome, "Abrir módulo.")
                    if st.button(
                        f"{nome}\n\n{desc}",
                        key=f"home_card_{nome}",
                        use_container_width=True,
                    ):
                        st.session_state.aba_ativa = nome
                        st.rerun()
