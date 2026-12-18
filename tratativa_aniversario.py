import streamlit as st

from servicos import formatar_ci_num, obter_ipca_acumulado_12m
from visual import botao_copiar_customizado, cabecalho_pagina


def render():
    rca = st.session_state.reset_counter
    cabecalho_pagina("Aniversário de Contrato", "Calculadora de reajuste por IPCA acumulado de 12M e geração de formulário.")

    if st.button("🔄 Novo Cliente / Limpar Tela", key=f"btn_limp_aniv_{rca}"):
        st.session_state.reset_counter += 1
        st.rerun()

    st.divider()
    ipca_api, ipca_periodo = obter_ipca_acumulado_12m()
    if ipca_api is not None:
        ipca_vigente = ipca_api
        st.success(f"📊 **IPCA Acumulado de 12 meses (Consulta em tempo real — {ipca_periodo}):** `{ipca_vigente:.2f}%`")
    else:
        st.warning(
            "⚠️ **Erro ao consultar a inflação em tempo real.** "
            "Não foi possível obter o índice atualizado no site do IBGE no momento. "
            "Sugerimos informar o valor do **IPCA acumulado de 12 meses (%)** de forma manual abaixo:"
        )
        ipca_vigente = st.number_input(
            "IPCA acumulado de 12 meses (%) — Preenchimento Manual",
            min_value=0.0,
            value=0.0,
            step=0.01,
            format="%.2f",
            key=f"ipca_manual_{rca}"
        )

    col_an1, col_an2 = st.columns(2)
    with col_an1: preco_anterior_input = st.text_input("Preço Anterior (R$)", value="7,7400", key=f"preco_ant_{rca}")
    with col_an2: clausula_contrato = st.radio("Cliente possui cláusula em contrato?", ["Sim", "Não"], horizontal=True, index=None, key=f"clausula_{rca}")

    st.divider()
    p_aniv_str = "0,0000"
    try:
        val_limpo = preco_anterior_input.replace("R$", "").replace(" ", "").replace(".", "").replace(",", ".")
        p_ant = float(val_limpo)
        p_aniv = p_ant * (1 + (ipca_vigente / 100.0))
        p_aniv_str = f"{p_aniv:.4f}".replace(".", ",")
    except ValueError:
        pass

    if st.button("📝 Gerar Texto de Aniversário de Contrato", type="primary"):
        if ipca_api is None and ipca_vigente <= 0.0:
            st.warning("⚠️ **Atenção:** A consulta automática falhou e o IPCA manual está em 0,00%. Informe o índice manualmente acima caso necessário.")

        if clausula_contrato == "Não":
            st.warning("⚠️ **Atenção:** O cliente selecionado não possui cláusula de reajuste em contrato.")

        clausula_txt = "\n\nCliente possui cláusula em contrato." if clausula_contrato == "Sim" else ""

        p_ant_fmt = preco_anterior_input.strip()
        if not p_ant_fmt.startswith("R$"):
            p_ant_fmt = f"R$ {p_ant_fmt}"

        texto_aniversario = (
            f"Aumento de Aniversário de contrato, IPCA - {ipca_vigente:.2f}%.{clausula_txt}\n\n"
            f"Preço anterior: {p_ant_fmt}\n"
            f"Preço Aniversário: R$ {p_aniv_str}"
        )

        st.success("✅ Texto gerado com sucesso!")

        col_v1, col_v2 = st.columns([1, 2])
        with col_v1:
            st.text_input("Preço Novo para Abertura da CI:", value=f"R$ {p_aniv_str}", disabled=False, key=f"valor_novo_ci_{rca}")
        with col_v2:
            st.write(""); st.write("")
            botao_copiar_customizado(f"R$ {p_aniv_str}", "btn_copy_val_novo", label_btn="💵 Copiar Valor Novo")

        st.text_area("Texto Gerado:", value=texto_aniversario, height=180, key=f"txt_area_aniv_{rca}")
        botao_copiar_customizado(texto_aniversario, "aniversario_txt")

    st.divider()
    st.subheader("Tratativa com C.I.")
    ci_input = st.text_input("Número da C.I. (9 ou 11 dígitos)", placeholder="Ex: 588358982 ou 588.358.982", key=f"ci_num_{rca}")

    if st.button("📝 Gerar Texto Final com C.I.", type="primary"):
        if ipca_api is None and ipca_vigente <= 0.0:
            st.warning("⚠️ **Atenção:** A consulta automática falhou e o IPCA manual está em 0,00%. Informe o índice manualmente acima caso necessário.")

        clausula_txt = "\n\nCliente possui cláusula em contrato." if clausula_contrato == "Sim" else ""

        p_ant_fmt = preco_anterior_input.strip()
        if not p_ant_fmt.startswith("R$"):
            p_ant_fmt = f"R$ {p_ant_fmt}"

        ci_fmt = formatar_ci_num(ci_input)

        texto_ci = (
            f"Aumento de Aniversário de contrato, IPCA - {ipca_vigente:.2f}%.{clausula_txt}\n\n"
            f"Preço anterior: {p_ant_fmt}\n"
            f"Preço Aniversário: R$ {p_aniv_str}\n\n"
            f"CI.: {ci_fmt} - Preço Aniversário"
        )

        st.success("✅ Texto com C.I. gerado com sucesso!")
        st.text_area("Texto com C.I.:", value=texto_ci, height=220, key=f"txt_area_ci_{rca}")
        botao_copiar_customizado(texto_ci, "ci_txt")
