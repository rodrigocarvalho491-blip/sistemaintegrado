import streamlit as st

import tratativa_aniversario
import tratativa_aprovacao
import tratativa_elaboracao
import tratativa_ficha
import tratativa_visita


def render():
    col_menu, col_conteudo = st.columns([1, 4])

    with col_menu:
        st.markdown("### 📌 Módulos de Tratativa")
        menu_tratativa = st.radio(
            "Selecione a operação:",
            [
                "📷 Visita de Transferência",
                "📝 Elaboração de Contrato",
                "📋 Aprovação de Contrato",
                "🎂 Aniversário de Contrato",
                "🗂️ Ficha de Cliente",
            ],
            label_visibility="collapsed",
        )

    with col_conteudo:
        if menu_tratativa == "📷 Visita de Transferência":
            tratativa_visita.render()
        elif menu_tratativa == "📝 Elaboração de Contrato":
            tratativa_elaboracao.render()
        elif menu_tratativa == "📋 Aprovação de Contrato":
            tratativa_aprovacao.render()
        elif menu_tratativa == "🎂 Aniversário de Contrato":
            tratativa_aniversario.render()
        elif menu_tratativa == "🗂️ Ficha de Cliente":
            tratativa_ficha.render()
