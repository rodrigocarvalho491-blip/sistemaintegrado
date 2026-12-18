import re
import streamlit as st

from servicos import consultar_cnpj_api
from visual import botao_copiar_customizado, cabecalho_pagina


def render():
    rcc = st.session_state.reset_counter_contrato
    cabecalho_pagina("Elaboração de Contrato", "Formulário de preenchimento e geração do padrão de solicitação de contrato.")

    if st.button("🔄 Novo Cliente / Limpar Tela", key=f"btn_limp_elab_{rcc}"):
        st.session_state.reset_counter_contrato += 1
        st.rerun()

    st.divider()

    st.subheader("1. Motivo")
    motivo_solicitacao = st.text_area("Descreva claramente o motivo da regularização do contrato:", key=f"motivo_{rcc}")

    st.divider()

    st.subheader("2. Dados do Cliente")
    col_cli1, col_cli2, col_cli3 = st.columns(3)
    with col_cli1: contato_contrato = st.text_input("Contato", key=f"contato_c_{rcc}")
    with col_cli2: telefone_contrato = st.text_input("Telefone", key=f"tel_c_{rcc}")
    with col_cli3: email_contrato = st.text_input("E-mail", key=f"email_c_{rcc}")

    st.divider()

    st.subheader("3. Solicitação")
    col_sol1, col_sol2 = st.columns(2)
    with col_sol1:
        tipo_fluxo = st.radio("Selecione o objetivo da solicitação:", ["Gerar Minuta", "Enviar para Assinatura"], horizontal=True, index=None, key=f"fluxo_c_{rcc}")
    with col_sol2:
        tipo_contrato = st.radio("Contrato / Aditamento / Distrato:", ["Contrato", "Aditamento", "Distrato"], horizontal=True, index=None, key=f"tp_cont_{rcc}")

    st.divider()

    st.subheader("4. Dados do Contrato")

    col_b2_1, col_b2_2 = st.columns(2)
    with col_b2_1:
        requisicao_opt = st.radio("Requisição:", ["Permanente", "Provisório"], horizontal=True, index=None, key=f"req_opt_{rcc}")
    with col_b2_2:
        mesmo_prop_opt = st.radio("Mesmo proprietário?", ["Sim", "Não"], horizontal=True, index=None, key=f"mesmo_prop_{rcc}")

    cnpj_campo_val, ie_campo_val = "", ""
    email_novo_prop = "N/A"

    col_b2_3, col_b2_4 = st.columns(2)
    with col_b2_3:
        mesmo_cnpj_opt = st.radio("Mesmo CNPJ?", ["Sim", "Não"], horizontal=True, index=None, key=f"mesmo_cnpj_{rcc}")

        if mesmo_cnpj_opt == "Sim":
            cnpj_campo_val = st.text_input("CNPJ:", key=f"cnpj_val_{rcc}")
            ie_campo_val = st.text_input("I.E.:", key=f"ie_val_{rcc}")
        elif mesmo_cnpj_opt == "Não":
            cnpj_campo_val = st.text_input("Novo CNPJ:", key=f"novo_cnpj_val_{rcc}")
            ie_campo_val = st.text_input("Nova I.E.:", key=f"nova_ie_val_{rcc}")

        if mesmo_prop_opt == "Não":
            email_novo_prop = st.text_input("E-mail do novo proprietário que receberá o novo contrato:", key=f"email_novo_{rcc}")

    with col_b2_4:
        if len("".join(filter(str.isdigit, str(cnpj_campo_val)))) == 14:
            dados_api = consultar_cnpj_api(cnpj_campo_val)
            if dados_api:
                st.markdown(f"✅ **Razão Social:** {dados_api.get('razao_social', 'Não encontrada')}")
                sit = dados_api.get("situacao_cadastral", "")
                st.markdown(f"🟢 **Status CNPJ:** {'Ativo' if sit == 2 or str(sit).upper() == 'ATIVA' else f'Inativa ({sit})'}")

    st.divider()

    st.subheader("5. Endereço / Equipamentos")
    col_b3_1, col_b3_2 = st.columns(2)
    with col_b3_1:
        endereco_padrao = st.text_input("Endereço padrão ou entrega?:", key=f"end_padrao_{rcc}")
    with col_b3_2:
        qtd_entregas_c = st.number_input("Quantidade de centrais / endereços:", min_value=1, value=1, step=1, key=f"qtd_ent_c_{rcc}")

    eq_dict_c = {}
    if qtd_entregas_c == 1:
        eq_dict_c[1] = st.text_input("Equipamentos Central 01:", key=f"eq_ent_1_{rcc}")
    else:
        st.markdown("**Equipamentos por Central / Endereço:**")
        cols_eq_b3 = st.columns(min(int(qtd_entregas_c), 3))
        for i in range(1, int(qtd_entregas_c) + 1):
            c_idx = (i - 1) % len(cols_eq_b3)
            with cols_eq_b3[c_idx]:
                eq_dict_c[i] = st.text_input(f"Equipamentos Central {i:02d}:", key=f"eq_ent_{i}_{rcc}")

    st.divider()

    st.subheader("6. Comodato / Fornecimento")
    tipo_fornecimento = st.radio("Tipo de Fornecimento:", ["Granel", "Cilindro", "Ambos"], horizontal=True, index=None, key=f"tp_forn_{rcc}")

    preco_granel, consumo_granel_input = "", ""
    p13_val, p20_val, p45_val = "", "", ""
    p13_qtd, p20_qtd, p45_qtd = 0, 0, 0
    consumo_cilindro_input_kg = ""
    consumo_cilindro_total_calc = 0

    if tipo_fornecimento in ["Granel", "Ambos"]:
        st.markdown("**Preço e Consumo Granel:**")
        col_g1, col_g2 = st.columns(2)
        with col_g1:
            preco_granel = st.text_input("Preço Granel (R$/kg):", key=f"preco_granel_{rcc}")
        with col_g2:
            consumo_granel_input = st.text_input("Consumo previsto (Granel) mensal:", placeholder="Ex: 100 ou 100 kgs", key=f"cons_granel_{rcc}")

    if tipo_fornecimento in ["Cilindro", "Ambos"]:
        st.markdown("**Preço Cilindro por Modelo:**")
        col_cp1, col_cp2, col_cp3 = st.columns(3)
        with col_cp1: p13_val = st.text_input("Preço P13 (R$):", key=f"p13_v_{rcc}")
        with col_cp2: p20_val = st.text_input("Preço P20 (R$):", key=f"p20_v_{rcc}")
        with col_cp3: p45_val = st.text_input("Preço P45 (R$):", key=f"p45_v_{rcc}")

        st.markdown("**Consumo previsto (Cilindro) mensal:**")
        tab_c1, tab_c2 = st.tabs(["Preenchimento por Quantidade de Cilindros", "Preenchimento Direto em KGs"])
        with tab_c1:
            col_cc1, col_cc2, col_cc3 = st.columns(3)
            with col_cc1: p13_qtd = st.number_input("Qtd Cilindros P13", min_value=0, value=0, step=1, key=f"p13_q_{rcc}")
            with col_cc2: p20_qtd = st.number_input("Qtd Cilindros P20", min_value=0, value=0, step=1, key=f"p20_q_{rcc}")
            with col_cc3: p45_qtd = st.number_input("Qtd Cilindros P45", min_value=0, value=0, step=1, key=f"p45_q_{rcc}")

            consumo_cilindro_total_calc = (p13_qtd * 13) + (p20_qtd * 20) + (p45_qtd * 45)
            if consumo_cilindro_total_calc > 0:
                st.info(f"💡 Consumo Calculado em KGs: **{consumo_cilindro_total_calc} kgs**")

        with tab_c2:
            consumo_cilindro_input_kg = st.text_input("Qual consumo previsto (Cilindro) mensal em kgs:", placeholder="Ex: 130 kgs", key=f"cons_cil_kg_{rcc}")

    col_cc_out1, col_cc_out2 = st.columns(2)
    with col_cc_out1:
        cond_pagamento = st.text_input("Condição de pagamento:", key=f"cond_pag_{rcc}")
    with col_cc_out2:
        vigencia = st.text_input("Vigência:", key=f"vigencia_{rcc}")

    st.divider()

    st.subheader("7. Financeiro e Assinaturas")
    col_fin1, col_fin2 = st.columns(2)
    with col_fin1:
        possui_debito_fin = st.radio("Possui NF's Pendentes?", ["Sim", "Não"], horizontal=True, index=None, key=f"possui_deb_{rcc}")
        resp_pendentes = "N/A"
        if possui_debito_fin == "Sim":
            resp_pendentes = st.text_input("Quem será o responsável pelas NF's pendentes?", key=f"resp_pend_{rcc}")
    with col_fin2:
        st.write("")

    nome_testemunha, email_testemunha = "", ""
    responsaveis_dados = []

    if tipo_fluxo == "Enviar para Assinatura":
        st.markdown("---")
        st.markdown("**Dados para Assinatura:**")
        col_t1, col_t2 = st.columns(2)
        with col_t1: nome_testemunha = st.text_input("Nome da Testemunha:", key=f"nome_test_{rcc}")
        with col_t2: email_testemunha = st.text_input("E-mail da Testemunha:", key=f"email_test_{rcc}")

        qtd_responsaveis = st.selectbox("Quantidade de Responsáveis pela Assinatura:", [1, 2, 3, 4], index=0, key=f"qtd_resp_{rcc}")
        for i in range(1, qtd_responsaveis + 1):
            col_r1, col_r2 = st.columns(2)
            with col_r1: n_r = st.text_input(f"Nome do Responsável pela assinatura {i:02d}:", key=f"nome_resp_{i}_{rcc}")
            with col_r2: e_r = st.text_input(f"E-mail do Responsável pela assinatura {i:02d}:", key=f"email_resp_{i}_{rcc}")
            responsaveis_dados.append({"nome": n_r, "email": e_r})

    st.divider()

    st.subheader("8. Condomínio CONTA SIM")
    conta_sim = st.radio("Condomínio CONTA SIM?:", ["Sim", "Não"], horizontal=True, index=None, key=f"conta_sim_{rcc}")
    num_unidades, qtd_torres, qtd_blocos, preco_religue, preco_servico = "", "", "", "", ""

    if conta_sim == "Sim":
        col_cs1, col_cs2, col_cs3 = st.columns(3)
        with col_cs1:
            num_unidades = st.text_input("N° Unid autônomas (Aptos + áreas comuns/zeladoria):", key=f"num_unid_{rcc}")
            qtd_torres = st.text_input("Qtd Torres:", key=f"qtd_torres_{rcc}")
        with col_cs2:
            qtd_blocos = st.text_input("Qtd Blocos:", key=f"qtd_blocos_{rcc}")
            preco_religue = st.text_input("Valor preço de religue: R$", key=f"preco_rel_{rcc}")
        with col_cs3:
            preco_servico = st.text_input("Valor preço de serviço: R$", key=f"preco_serv_{rcc}")

    st.divider()
    obs_contrato = st.text_area("Obs.:", key=f"obs_c_{rcc}")

    st.divider()

    if st.button("📝 Gerar Texto Padrão do Contrato", type="primary"):
        lines_out = []

        if tipo_fluxo == "Gerar Minuta":
            lines_out.append("** FAVOR GERAR MINUTA EM PDF PARA ENVIO AO CLIENTE **\n")

        if motivo_solicitacao and motivo_solicitacao.strip():
            lines_out.append(f"Descreva claramente o motivo da regularização do contrato: {motivo_solicitacao.strip()}")

        req_str = ""
        if requisicao_opt:
            req_str = f"Requisição ( {'X' if requisicao_opt == 'Permanente' else ' '} ) Permanente ( {'X' if requisicao_opt == 'Provisório' else ' '} ) Provisório:"

        prop_str = f"Mesmo proprietário?(sim/não): {mesmo_prop_opt}" if mesmo_prop_opt else ""

        parte_tp = f"Contrato / Aditamento / Distrato: {tipo_contrato}" if tipo_contrato else ""
        if req_str: parte_tp += f" {req_str}"
        if prop_str: parte_tp += f" {prop_str}"
        if parte_tp: lines_out.append(parte_tp)

        cnpj_linha = []
        if mesmo_cnpj_opt == "Não":
            if cnpj_campo_val.strip(): cnpj_linha.append(f"Novo CNPJ: {cnpj_campo_val.strip()}")
            if ie_campo_val.strip(): cnpj_linha.append(f"Nova I.E.: {ie_campo_val.strip()}")
        if cnpj_linha:
            lines_out.append(" ".join(cnpj_linha))

        if endereco_padrao and endereco_padrao.strip():
            lines_out.append(f"Endereço padrão ou entrega?: {endereco_padrao.strip()}")

        if tipo_fornecimento in ["Granel", "Ambos"] and preco_granel and preco_granel.strip():
            lines_out.append(f"Preço Granel: {preco_granel.strip()}")

        partes_cil = []
        if tipo_fornecimento in ["Cilindro", "Ambos"]:
            if p13_val.strip(): partes_cil.append(f"P13 = {p13_val.strip()}")
            if p20_val.strip(): partes_cil.append(f"P20 = {p20_val.strip()}")
            if p45_val.strip(): partes_cil.append(f"P45 = {p45_val.strip()}")
        if partes_cil:
            lines_out.append(f"Preço Cilindro: {' | '.join(partes_cil)}")

        if cond_pagamento and cond_pagamento.strip():
            lines_out.append(f"Condição de pagamento: {cond_pagamento.strip()}")

        if tipo_fornecimento in ["Granel", "Ambos"] and consumo_granel_input and consumo_granel_input.strip():
            val_g_fmt = consumo_granel_input.strip()
            if not re.search(r'(?i)\bkgs?\b', val_g_fmt): val_g_fmt += " kgs"
            lines_out.append(f"Consumo previsto (Granel) mensal: {val_g_fmt}")

        val_c_fmt = ""
        if tipo_fornecimento in ["Cilindro", "Ambos"]:
            if consumo_cilindro_input_kg and consumo_cilindro_input_kg.strip():
                val_c_fmt = consumo_cilindro_input_kg.strip()
                if not re.search(r'(?i)\bkgs?\b', val_c_fmt): val_c_fmt += " kgs"
            elif consumo_cilindro_total_calc > 0:
                val_c_fmt = f"{consumo_cilindro_total_calc} kgs"
        if val_c_fmt:
            lines_out.append(f"Qual consumo previsto (Cilindro) mensal: {val_c_fmt}")

        if vigencia and vigencia.strip():
            lines_out.append(f"Vigência: {vigencia.strip()}")

        eq_filled = []
        for i in range(1, int(qtd_entregas_c) + 1):
            val_eq = eq_dict_c.get(i, "").strip()
            if val_eq:
                if qtd_entregas_c == 1: eq_filled.append(val_eq)
                else: eq_filled.append(f"[Entrega {i:02d}] {val_eq}")
        if eq_filled:
            lines_out.append(f"Equipamentos: {' '.join(eq_filled)}")

        lines_out.append(f"Quem será o responsável pelas NF's pendentes? {resp_pendentes.strip()}")
        lines_out.append(f"E-mail do novo proprietário que receberá o novo contrato: {email_novo_prop.strip()}")

        if tipo_fluxo == "Enviar para Assinatura":
            if nome_testemunha and nome_testemunha.strip():
                lines_out.append(f"Nome da Testemunha: {nome_testemunha.strip()}")
            if email_testemunha and email_testemunha.strip():
                lines_out.append(f"E-mail da Testemunha: {email_testemunha.strip()}")

            if responsaveis_dados:
                for idx, resp in enumerate(responsaveis_dados, 1):
                    if resp['nome'].strip() or resp['email'].strip():
                        sfx = f" {idx}" if len(responsaveis_dados) > 1 else ""
                        if resp['nome'].strip():
                            lines_out.append(f"Nome do Responsável pela assinatura{sfx}: {resp['nome'].strip()}")
                        if resp['email'].strip():
                            lines_out.append(f"E-mail do Responsável pela assinatura{sfx}: {resp['email'].strip()}")

        if conta_sim:
            lines_out.append(f"Condomínio CONTA SIM?: {conta_sim}")
            if conta_sim == "Sim":
                if num_unidades and num_unidades.strip():
                    lines_out.append(f"N° Unid autônomas (Aptos + áreas comuns/zeladoria): {num_unidades.strip()}")
                if qtd_torres and qtd_torres.strip():
                    lines_out.append(f"Qtd Torres: {qtd_torres.strip()}")
                if qtd_blocos and qtd_blocos.strip():
                    lines_out.append(f"Qtd Blocos: {qtd_blocos.strip()}")
                if preco_religue and preco_religue.strip():
                    lines_out.append(f"Valor preço de religue: R$ {preco_religue.strip()}")
                if preco_servico and preco_servico.strip():
                    lines_out.append(f"Valor preço de serviço: R$ {preco_servico.strip()}")

        if obs_contrato and obs_contrato.strip():
            lines_out.append("")
            lines_out.append(f"Obs.: {obs_contrato.strip()}")

        texto_padrao_contrato = "\n".join(lines_out).strip()

        st.success("✅ Texto padrão gerado com sucesso!")
        st.text_area("Texto Gerado:", value=texto_padrao_contrato, height=450, key=f"txt_area_contrato_{rcc}")
        botao_copiar_customizado(texto_padrao_contrato, "contrato_txt")
