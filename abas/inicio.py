"""Tela inicial (Menu): atalhos (ícone + título) para todas as abas do sistema."""

import html as html_lib
import streamlit as st

from core.tema import cabecalho_pagina

NOME_INICIO = "🏠 Início"

COLUNAS = 3


def renderizar(aba_inicio, lista_abas):
    """Tela Menu. Para alterar esta tela, edite somente este arquivo."""
    with aba_inicio:
        cabecalho_pagina("Menu Inicial", "Acesso rápido a todos os módulos do sistema")

        usuario = html_lib.escape(str(st.session_state.get("usuario_atual", "")))
        st.markdown(f"### 👋 Olá, {usuario}! Para onde vamos?")

        atalhos = [nome for nome in lista_abas if nome != NOME_INICIO]
        for ini in range(0, len(atalhos), COLUNAS):
            colunas = st.columns(COLUNAS)
            for col, (pos, nome) in zip(colunas, enumerate(atalhos[ini:ini + COLUNAS], start=ini)):
                with col:
                    if st.button(
                        nome,
                        key=f"home_card_{pos}",
                        use_container_width=True,
                    ):
                        st.session_state.aba_ativa = nome
                        st.rerun()
