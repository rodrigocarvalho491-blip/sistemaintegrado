import streamlit as st

from visual import botao_copiar_customizado, cabecalho_pagina


def render():
    rcap = st.session_state.reset_counter
    cabecalho_pagina("Aprovação de Contrato", "Formulário de solicitação de aprovação de contrato.")

    if st.button("🔄 Novo Cliente / Limpar Tela", key=f"btn_limp_aprov_{rcap}"):
        st.session_state.reset_counter += 1
        st.rerun()

    st.divider()

    st.subheader("1. Motivo")
    motivo_reg = st.text_input("Motivo da regularização *", key=f"ap_motivo_{rcap}")

    st.divider()

    st.subheader("2. Informações de Contato")
    c_ap1, c_ap2, c_ap3 = st.columns(3)
    with c_ap1: contato_ap = st.text_input("Contato *", key=f"ap_cont_{rcap}")
    with c_ap2: telefone_ap = st.text_input("Telefone *", key=f"ap_tel_{rcap}")
    with c_ap3: email_ap = st.text_input("E-mail *", key=f"ap_email_{rcap}")

    c_ap4, c_ap5 = st.columns(2)
    with c_ap4: 
        atualizar_email = st.radio("Atualizar E-mail? *", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_atu_email_{rcap}")

    novo_email_ap = ""
    if atualizar_email == "Sim":
        novo_email_ap = st.text_input("Novo E-mail *", key=f"ap_novo_email_{rcap}")

    st.divider()

    st.subheader("3. Dados do Contrato")
    c_ap6, c_ap7 = st.columns(2)
    with c_ap6: contrato_adit = st.radio("Contrato / Aditamento *", ["Contrato", "Aditamento"], horizontal=True, index=None, key=f"ap_tp_cont_{rcap}")
    with c_ap7: vigencia_ap = st.text_input("Vigência *", key=f"ap_vig_{rcap}")

    qtd_entregas_ap = st.number_input("Quantidade de endereços/centrais", min_value=1, value=1, step=1, key=f"qtd_ent_ap_{rcap}")
    equipamentos_ap = ""
    eq_dict_ap = {}
    if qtd_entregas_ap == 1:
        equipamentos_ap = st.text_input("Equipamentos *", key=f"ap_eq_{rcap}")
    else:
        st.markdown("**Equipamentos por Endereço de Entrega:**")
        for i in range(1, int(qtd_entregas_ap) + 1):
            eq_dict_ap[i] = st.text_input(f"Equipamentos - [Entrega {i}] *", key=f"ap_eq_ent_{i}_{rcap}")

    especificidade_ap = st.text_input("Existe especificidade sobre a solicitação? *", key=f"ap_esp_{rcap}")

    st.divider()

    st.subheader("4. Redimensionamento")
    redim = st.radio("Redimensionamento: *", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_redim_{rcap}")
    comodato_de, comodato_para, inc_tanques, env_pecas = "", "", "Não", "Não"

    if redim == "Sim":
        c_p1, c_p2 = st.columns(2)
        with c_p1: comodato_de = st.text_input("Comodato passou de:", key=f"ap_com_de_{rcap}")
        with c_p2: comodato_para = st.text_input("Para:", key=f"ap_com_para_{rcap}")

        c_p3, c_p4 = st.columns(2)
        with c_p3: inc_tanques = st.radio("Inclusão de tanques?", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_inc_tanq_{rcap}")
        with c_p4: env_pecas = st.radio("Necessário lista de peças?", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_env_pec_{rcap}")

    st.divider()

    st.subheader("5. Condomínio Conta Sim & Portaria")
    implantacao_csim = st.radio("Implantação de conta sim: *", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_csim_{rcap}")
    env_pecas_ficha, env_ficha_cliente, tp_portaria, contato_resp_port, part_local, contato_sindico = "Não", "Não", "", "", "", ""

    if implantacao_csim == "Sim":
        col_cs1, col_cs2 = st.columns(2)
        with col_cs1: env_pecas_ficha = st.radio("Foi enviado lista de peças?", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_csim_pec_{rcap}")
        with col_cs2: env_ficha_cliente = st.radio("Foi enviado ficha de clientes?", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_csim_ficha_{rcap}")

        tp_portaria = st.text_input("Tipo de portaria", key=f"ap_tp_port_{rcap}")
        contato_resp_port = st.text_input("Contato do responsável (nº ap ou contato remota)", key=f"ap_cont_resp_{rcap}")
        part_local = st.text_input("Particularidades do local", key=f"ap_part_local_{rcap}")
        contato_sindico = st.text_input("Contato atualizado do síndico", key=f"ap_cont_sind_{rcap}")

    st.divider()

    st.subheader("6. Alteração de CNPJ & Títulos em Aberto")
    alt_cnpj = st.radio("Alteração de CNPJ ou razão social? *", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_alt_cnpj_{rcap}")
    mesmo_prop_opt = st.radio("Se trata do mesmo proprietário: *", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_mesmo_prop_{rcap}")
    possui_titulos_aberto = st.radio("Possui títulos em aberto? *", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_tit_aberto_{rcap}")

    neg_tit_input = ""
    if possui_titulos_aberto == "Sim":
        neg_tit_input = st.text_input("Descreva a negociação realizada com o novo proprietário relacionado aos títulos em aberto:", key=f"ap_neg_tit_{rcap}")

    st.divider()

    st.subheader("7. Redução de Vigência")
    red_vig = st.radio("Redução de vigência? *", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_red_vig_{rcap}")
    motivo_red_vig = ""
    if red_vig == "Sim":
        motivo_red_vig = st.text_input("(Se sim, descreva o motivo):", key=f"ap_mot_red_{rcap}")

    st.divider()

    st.subheader("8. Projeto Padrão")
    col_proj1, col_proj2 = st.columns([3, 1])
    with col_proj1:
        projeto_num_bloco7 = st.text_input("Projeto (Informe o número completo do projeto): *", key=f"ap_proj7_{rcap}")
    with col_proj2:
        st.write(""); st.write("")
        is_cilindros = st.checkbox("Cilindros", key=f"ap_cil_{rcap}")

    st.divider()

    if st.button("📝 Gerar Texto de Aprovação de Contrato", type="primary"):
        campos_faltantes = []
        if not motivo_reg.strip(): campos_faltantes.append("Motivo da regularização")
        if not contato_ap.strip(): campos_faltantes.append("Contato")
        if not telefone_ap.strip(): campos_faltantes.append("Telefone")
        if not email_ap.strip(): campos_faltantes.append("E-mail")

        if not atualizar_email: 
            campos_faltantes.append("Atualizar E-mail?")
        elif atualizar_email == "Sim" and not novo_email_ap.strip(): 
            campos_faltantes.append("Novo E-mail")

        if not contrato_adit: campos_faltantes.append("Contrato / Aditamento")
        if not vigencia_ap.strip(): campos_faltantes.append("Vigência")

        eq_ap_texto = ""
        if qtd_entregas_ap == 1:
            if not equipamentos_ap.strip(): campos_faltantes.append("Equipamentos")
            eq_ap_texto = equipamentos_ap.strip()
        else:
            eq_ap_linhas = []
            for i in range(1, int(qtd_entregas_ap) + 1):
                val_e = eq_dict_ap[i].strip()
                if not val_e:
                    campos_faltantes.append(f"Equipamentos [Entrega {i}]")
                else:
                    eq_ap_linhas.append(f"[Entrega {i}] {val_e}")
            eq_ap_texto = " ".join(eq_ap_linhas)

        if not especificidade_ap.strip(): campos_faltantes.append("Existe especificidade sobre a solicitação")
        if not redim: campos_faltantes.append("Redimensionamento")
        if not implantacao_csim: campos_faltantes.append("Implantação de conta sim")
        if not alt_cnpj: campos_faltantes.append("Alteração de CNPJ ou razão social?")
        if not mesmo_prop_opt: campos_faltantes.append("Se trata do mesmo proprietário")
        if not possui_titulos_aberto: campos_faltantes.append("Possui títulos em aberto?")
        if not is_cilindros and not projeto_num_bloco7.strip(): campos_faltantes.append("Projeto (Bloco 08)")
        if not red_vig: campos_faltantes.append("Redução de vigência?")

        if campos_faltantes:
            st.error("⚠️ Não foi possível gerar o texto. Preencha as seguintes informações obrigatórias:\n\n- " + "\n- ".join(campos_faltantes))
        else:
            def sim_nao_box(val):
                if val == "Sim": return "[ x ] sim [   ] não"
                elif val == "Não": return "[   ] sim [ x ] não"
                return "[   ] sim [   ] não"

            def sim_nao_parentheses(val):
                if val == "Sim": return "( X ) SIM (   ) NÃO"
                elif val == "Não": return "(   ) SIM ( X ) NÃO"
                return "(   ) SIM (   ) NÃO"

            linhas_texto = []
            proj_final = "N/A" if is_cilindros else projeto_num_bloco7.strip()
            neg_final = neg_tit_input.strip() if possui_titulos_aberto == "Sim" and neg_tit_input.strip() else "n/a"

            linhas_texto.append(f"Motivo da regularização: {motivo_reg.strip()}")
            linhas_texto.append("")

            linhas_texto.append(f"Contato: {contato_ap.strip()}")
            linhas_texto.append(f"Telefone: {telefone_ap.strip()}")
            linhas_texto.append(f"E-mail: {email_ap.strip()}")
            if atualizar_email == "Sim":
                linhas_texto.append(f"Atualizar E-mail? {sim_nao_box(atualizar_email)} - Novo E-mail: {novo_email_ap.strip()}")
            else:
                linhas_texto.append(f"Atualizar E-mail? {sim_nao_box(atualizar_email)}")
            linhas_texto.append("")

            linhas_texto.append(f"Contrato / Aditamento: {contrato_adit}")
            linhas_texto.append(f"Vigência: {vigencia_ap.strip()}")
            linhas_texto.append(f"Equipamentos: {eq_ap_texto}")
            linhas_texto.append(f"Existe especificidade sobre a solicitação: {especificidade_ap.strip()}")
            linhas_texto.append("")

            linhas_texto.append(f"Redimensionamento: {sim_nao_box(redim)}")
            if redim == "Sim":
                linhas_texto.append(f"Comodato passou de: {comodato_de.strip()}")
                linhas_texto.append(f"Para: {comodato_para.strip()}")
                linhas_texto.append(f"Inclusão de tanques? {sim_nao_box(inc_tanques)}")
                linhas_texto.append(f"Necessário lista de peças? {sim_nao_box(env_pecas)}")
            linhas_texto.append("")

            linhas_texto.append(f"Implantação de conta sim: {sim_nao_box(implantacao_csim)}")
            if implantacao_csim == "Sim":
                linhas_texto.append(f"Foi enviado lista de peças? {sim_nao_box(env_pecas_ficha)}")
                linhas_texto.append(f"Foi enviado ficha de clientes? {sim_nao_box(env_ficha_cliente)}")
                linhas_texto.append(f"Tipo de portaria: {tp_portaria.strip()}")
                linhas_texto.append(f"Contato do responsável: {contato_resp_port.strip()}")
                linhas_texto.append(f"Particularidades do local: {part_local.strip()}")
                linhas_texto.append(f"Contato atualizado do síndico: {contato_sindico.strip()}")
            linhas_texto.append("")

            linhas_texto.append(f"Alteração de CNPJ ou razão social? {sim_nao_box(alt_cnpj)}")
            linhas_texto.append(f"Se trata do mesmo proprietário: {sim_nao_parentheses(mesmo_prop_opt)}")
            linhas_texto.append(f"Possui títulos em aberto {sim_nao_box(possui_titulos_aberto)}")
            linhas_texto.append(f"Descreva a negociação realizada com o novo proprietário relacionado aos títulos em aberto: {neg_final}")
            linhas_texto.append("")

            linhas_texto.append(f"Projeto (Informe o número completo do projeto): {proj_final}")
            linhas_texto.append("")

            linhas_texto.append(f"Redução de vigência? {sim_nao_box(red_vig)}")
            if red_vig == "Sim":
                linhas_texto.append(f"(Se sim, descreva o motivo): {motivo_red_vig.strip()}")

            texto_aprovacao = "\n".join(linhas_texto)

            st.success("✅ Texto de Aprovação gerado com sucesso!")
            st.text_area("Texto Gerado:", value=texto_aprovacao, height=500, key=f"txt_area_aprov_{rcap}")
            botao_copiar_customizado(texto_aprovacao, "aprovacao_txt")
