import os
import re
import tempfile
import uuid
from datetime import datetime
from PIL import Image
import streamlit as st

from servicos import RelatorioPDF
from visual import LOGO_PATH, botao_copiar_customizado, cabecalho_pagina


def render():
    rc = st.session_state.reset_counter
    cabecalho_pagina("Visita de Transferência & Relatório Técnico", "Gerador automatizado de relatórios técnicos, formulários e inspeções fotográficas.")

    if st.button("🔄 Novo Cliente / Limpar Tela", key=f"btn_novo_vis_{rc}"):
        st.session_state.reset_counter += 1
        st.session_state.equipamentos = []
        st.rerun()

    st.divider()
    st.subheader("1. Identificação do Cliente")
    s1_l1_c1, s1_l1_c2, s1_l1_c3 = st.columns(3)
    with s1_l1_c1: cod_cliente = st.text_input("Código do Cliente *", key=f"vis_cod_{rc}")
    with s1_l1_c2: nome_cliente = st.text_input("Nome / Razão Social *", key=f"vis_nome_{rc}")
    with s1_l1_c3: telefone = st.text_input("Telefone *", key=f"vis_tel_{rc}")

    s1_l2_c1, s1_l2_c2, s1_l2_c3 = st.columns(3)
    with s1_l2_c1: contato = st.text_input("Contato *", key=f"vis_cont_{rc}")
    with s1_l2_c2: departamento = st.text_input("Sobrenome ou Departamento *", key=f"vis_dep_{rc}")
    with s1_l2_c3: st.write("")

    st.divider()
    st.subheader("2. Informações Contratuais & Centrais")

    qtd_centrais_visita = st.number_input("Quantidade de Centrais no Cliente *", min_value=1, max_value=10, value=1, step=1, key=f"vis_qtd_centrais_{rc}")
    st.write("")

    eq_dict_visita = {}
    if qtd_centrais_visita == 1:
        col_eq_c1, col_eq_c2 = st.columns(2)
        with col_eq_c1:
            eq_contrato = st.radio("Equipamentos de acordo com contrato? *", ["Sim", "Não"], horizontal=True, index=None, key=f"eq_cont_{rc}")
        with col_eq_c2:
            desc_eq_contrato = st.text_input("Quais equipamentos contratados? *", placeholder="Ex: 01 B190 + 01 CC", key=f"desc_eq_{rc}")
            eq_dict_visita[1] = desc_eq_contrato
    else:
        eq_contrato = st.radio("Equipamentos de acordo com contrato? *", ["Sim", "Não"], horizontal=True, index=None, key=f"eq_cont_{rc}")
        st.markdown("**Equipamentos Contratados por Central:**")
        cols_cent = st.columns(min(int(qtd_centrais_visita), 3))
        for i in range(1, int(qtd_centrais_visita) + 1):
            c_idx = (i - 1) % len(cols_cent)
            with cols_cent[c_idx]:
                eq_dict_visita[i] = st.text_input(f"Equipamentos Central {i:02d} *", placeholder="Ex: 01 B190 + 01 CC", key=f"desc_eq_cent_{i}_{rc}")

    st.write("")
    s2_l1_c3, s2_l1_c4 = st.columns(2)
    with s2_l1_c3:
        tem_freq = st.radio("Possui programação cadastrada? *", ["Sim", "Não"], horizontal=True, index=None, key=f"tem_freq_{rc}")
    with s2_l1_c4:
        desc_freq = ""
        if tem_freq == "Sim":
            desc_freq = st.text_input("Qual a programação? *", key=f"desc_freq_{rc}")
        elif tem_freq == "Não":
            desc_freq = st.text_input("Nº OC de Cadastramento *", key=f"desc_freq_nao_{rc}")

    s2_l2_c1, s2_l2_c2 = st.columns(2)
    with s2_l2_c1: consumo_previsto = st.text_input("Consumo Previsto (kg) *", key=f"cons_prev_{rc}")
    with s2_l2_c2: consumo_real = st.text_input("Consumo Real/Médio (kg) *", key=f"cons_real_{rc}")

    s2_l3_c1, s2_l3_c2 = st.columns(2)
    with s2_l3_c1: possui_art = st.radio("Laudo ART emitido? *", ["Sim", "Não"], horizontal=True, index=None, key=f"possui_art_{rc}")
    with s2_l3_c2:
        desc_art = ""
        if possui_art == "Sim":
            desc_art = st.text_input("Número da ART *", key=f"desc_art_sim_{rc}")
        elif possui_art == "Não":
            desc_art = st.text_input("Nº OC de Solicitação de Laudo *", key=f"desc_art_nao_{rc}")

    s2_l4_c1, s2_l4_c2 = st.columns(2)
    with s2_l4_c1: possui_debitos = st.radio("Cliente possui débitos? *", ["Sim", "Não"], horizontal=True, index=None, key=f"possui_deb_{rc}")
    with s2_l4_c2:
        desc_debitos = ""
        if possui_debitos == "Sim":
            desc_debitos = st.text_input("Detalhes dos Débitos", key=f"desc_deb_{rc}")

    s2_l5_c1, s2_l5_c2 = st.columns(2)
    with s2_l5_c1: central_norma = st.radio("Central atende as normas? *", ["Sim", "Não"], horizontal=True, index=None, key=f"central_norma_{rc}")
    with s2_l5_c2:
        desc_central_norma = ""
        if central_norma == "Não":
            desc_central_norma = st.text_input("Motivo Central fora de norma", key=f"desc_norma_{rc}")

    s2_l6_c1, s2_l6_c2 = st.columns(2)
    with s2_l6_c1: rep2_correto = st.radio("Representante 2 está correto? *", ["Sim", "Não"], horizontal=True, index=None, key=f"rep2_{rc}")
    with s2_l6_c2:
        desc_rep2 = ""
        if rep2_correto == "Não":
            desc_rep2 = st.text_input("Nº OC de Regularização", key=f"desc_rep2_{rc}")

    st.divider()
    st.subheader("3. Equipamentos Disponíveis no Cliente (Cálculo de Vazão)")

    opcoes_centrais_list = [f"Central {i:02d}" for i in range(1, int(qtd_centrais_visita) + 1)] if qtd_centrais_visita > 1 else ["Central"]

    c_cent_sel, c_qtd_eq, c_nome_eq, c_vaz_eq, c_btn_eq = st.columns([2, 1, 3, 2, 1])
    with c_cent_sel:
        central_dest = st.selectbox("Central", opcoes_centrais_list, key=f"sel_cent_dest_{rc}")
    with c_qtd_eq:
        qtd_eq_add = st.number_input("Qtd", min_value=1, value=1, step=1, key=f"qtd_eq_add_{rc}")
    with c_nome_eq:
        nome_eq_add = st.text_input("Equipamento", placeholder="Ex: Forno Industrial", key=f"nome_eq_add_{rc}")
    with c_vaz_eq:
        vazao_eq_add = st.text_input("Vazão Unit. (kg/h)", placeholder="Ex: 1,6 ou 0,5", key=f"vazao_eq_add_{rc}")
    with c_btn_eq:
        st.write(""); st.write("")
        if st.button("➕ Add", key=f"btn_add_eq_vis_{rc}"):
            if nome_eq_add.strip() and vazao_eq_add.strip():
                try:
                    v_unit = float(vazao_eq_add.replace(",", ".").lower().replace("kg/h", "").strip())
                    q_num = int(qtd_eq_add)
                    v_tot_item = v_unit * q_num

                    st.session_state.equipamentos.append({
                        "central": central_dest,
                        "qtd": q_num,
                        "nome": nome_eq_add.strip().title(),
                        "vazao_unit": v_unit,
                        "vazao_total": v_tot_item
                    })
                    st.success("Adicionado!")
                    st.rerun()
                except ValueError:
                    st.error("Digite um valor numérico para a vazão.")
            else:
                st.warning("Preencha o nome e vazão.")

    if st.session_state.equipamentos:
        st.write("")
        st.markdown("**Lista de Equipamentos Cadastrados:**")

        centrais_unicas = sorted(list(set([e["central"] for e in st.session_state.equipamentos])))
        vazao_geral_todas = 0.0

        for c_nome in centrais_unicas:
            st.markdown(f"🔹 **{c_nome.upper()}**")
            vazao_c = 0.0
            for idx, item in enumerate(st.session_state.equipamentos):
                if item["central"] == c_nome:
                    vazao_c += item["vazao_total"]
                    vazao_geral_todas += item["vazao_total"]

                    c_txt, c_del = st.columns([5, 1])
                    v_unit_fmt = f"{item['vazao_unit']:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                    c_txt.text(f"• {item['qtd']:02d} {item['nome']} - {v_unit_fmt} kg/h")
                    if c_del.button("❌", key=f"del_eq_{idx}_{rc}"):
                        st.session_state.equipamentos.pop(idx)
                        st.rerun()

            v_str_c = f"{vazao_c:.2f}".replace(".", ",").rstrip("0").rstrip(",")
            st.caption(f"Vazão Subtotal {c_nome}: {v_str_c} kg/h")

        st.write("")
        v_str_geral = f"{vazao_geral_todas:.2f}".replace(".", ",").rstrip("0").rstrip(",")
        st.markdown(f"🔥 **Total - {v_str_geral} kg/h**")

    st.divider()
    st.subheader("4. Novos Negócios & Satisfação")
    s3_c1, s3_c2 = st.columns(2)
    with s3_c1:
        indica_negocios = st.radio("Indicação de novos negócios? *", ["Sim", "Não"], horizontal=True, index=None, key=f"ind_neg_{rc}")
        desc_negocios = ""
        if indica_negocios == "Sim":
            desc_negocios = st.text_input("Detalhes da indicação", key=f"desc_neg_{rc}")
    with s3_c2:
        cliente_satisfeito = st.radio("Cliente satisfeito com a Consigaz? *", ["Sim", "Não"], horizontal=True, index=None, key=f"cli_sat_{rc}")
        desc_satisfacao = ""
        if cliente_satisfeito:
            desc_satisfacao = st.text_input("Observação sobre satisfação", key=f"desc_sat_{rc}")

    observacoes = st.text_area("Observações Gerais", key=f"obs_transf_{rc}")

    st.divider()
    st.subheader("5. Relatório Fotográfico - Upload de Imagens")

    def carregar_fotos(label, key_suffix=None):
        k_up = f"up_{key_suffix or label}_{rc}"
        return st.file_uploader(label, type=["png", "jpg", "jpeg"], accept_multiple_files=True, key=k_up)

    dic_fotos_final = {}
    col_f1, col_f2 = st.columns(2)
    with col_f1: dic_fotos_final["FACHADA"] = carregar_fotos("📸 FACHADA", key_suffix="FACHADA")
    with col_f2: dic_fotos_final["CILINDROS"] = carregar_fotos("📸 CILINDROS", key_suffix="CILINDROS")

    st.write("---")
    if qtd_centrais_visita == 1:
        c1, c2, c3 = st.columns(3)
        with c1: dic_fotos_final["ABRIGO"] = carregar_fotos("📸 ABRIGO", key_suffix="ABRIGO")
        with c2: dic_fotos_final["CENTRAL"] = carregar_fotos("📸 CENTRAL", key_suffix="CENTRAL")
        with c3: dic_fotos_final["EQUIPAMENTOS"] = carregar_fotos("📸 EQUIPAMENTOS", key_suffix="EQUIPAMENTOS")
    else:
        for i in range(1, int(qtd_centrais_visita) + 1):
            st.markdown(f"**📸 FOTOS - CENTRAL {i:02d}**")
            c1, c2, c3 = st.columns(3)
            with c1:
                nome_abrigo = f"ABRIGO CENTRAL {i:02d}"
                dic_fotos_final[nome_abrigo] = carregar_fotos(f"📸 {nome_abrigo}", key_suffix=nome_abrigo)
            with c2:
                nome_central = f"CENTRAL {i:02d}"
                dic_fotos_final[nome_central] = carregar_fotos(f"📸 {nome_central}", key_suffix=nome_central)
            with c3:
                nome_equip = f"EQUIPAMENTOS CENTRAL {i:02d}"
                dic_fotos_final[nome_equip] = carregar_fotos(f"📸 {nome_equip}", key_suffix=nome_equip)

    st.write("---")
    col_div1, col_div2 = st.columns([1, 2])
    with col_div1:
        titulo_fotos_diversas = st.text_input(
            "Título das Fotos Diversas",
            placeholder="Ex: Caminho da Mangueira",
            key=f"titulo_fotos_diversas_{rc}"
        )
    with col_div2:
        fotos_diversas = carregar_fotos("📸 FOTOS DIVERSAS", key_suffix="FOTOS_DIVERSAS")

    nome_cat_diversas = titulo_fotos_diversas.strip() if titulo_fotos_diversas and titulo_fotos_diversas.strip() else "FOTOS DIVERSAS"
    dic_fotos_final[nome_cat_diversas] = fotos_diversas

    st.divider()
    col_b1, col_b2 = st.columns(2)
    with col_b1:
        if st.button("📝 Gerar Texto para Sistema", type="primary"):
            linha_art = "( ) Sim ( ) Não"
            if possui_art == "Sim":
                linha_art = f"(x) Sim ( ) Não {desc_art.strip()}"
            elif possui_art == "Não":
                linha_art = f"( ) Sim (x) Não {desc_art.strip()}"

            if qtd_centrais_visita == 1:
                desc_eq_val = eq_dict_visita.get(1, "").strip()
                texto_eq_contrato = f"{eq_contrato or ''}. {desc_eq_val}".strip()
            else:
                linhas_eq_contr = [f"[Equipamentos Central {i:02d}: {eq_dict_visita.get(i, '').strip()}]" for i in range(1, int(qtd_centrais_visita) + 1)]
                texto_eq_contrato = f"{eq_contrato or ''}. " + " ".join(linhas_eq_contr)

            texto_rep2 = f"{rep2_correto or ''}" + (f" - {desc_rep2.strip()}" if rep2_correto == "Não" and desc_rep2.strip() else "")
            texto_freq = f"{tem_freq or ''}" + (f" - {desc_freq.strip()}" if desc_freq.strip() else "")
            texto_debitos = f"{possui_debitos or ''}" + (f" - {desc_debitos.strip()}" if possui_debitos == "Sim" and desc_debitos.strip() else "")
            texto_central_norma = f"{central_norma or ''}" + (f" - {desc_central_norma.strip()}" if central_norma == "Não" and desc_central_norma.strip() else "")
            texto_negocios = f"{indica_negocios or ''}" + (f" - {desc_negocios.strip()}" if indica_negocios == "Sim" and desc_negocios.strip() else "")
            texto_satisfacao = f"{cliente_satisfeito or ''}" + (f", {desc_satisfacao.strip()}" if desc_satisfacao.strip() else "")

            texto_disp_equip = ""
            if st.session_state.equipamentos:
                centrais_cad = sorted(list(set([e["central"] for e in st.session_state.equipamentos])))
                tot_vazao_geral = 0.0

                for c_n in centrais_cad:
                    if qtd_centrais_visita > 1:
                        texto_disp_equip += f"\n[{c_n.upper()}]\n"
                    else:
                        texto_disp_equip += "\n[CENTRAL]\n"

                    vazao_c_sum = 0.0
                    for item in st.session_state.equipamentos:
                        if item["central"] == c_n:
                            v_unit_fmt = f"{item['vazao_unit']:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                            texto_disp_equip += f"{item['qtd']:02d} {item['nome']} - {v_unit_fmt} kg/h\n"
                            vazao_c_sum += item["vazao_total"]
                            tot_vazao_geral += item["vazao_total"]

                    v_c_sum_fmt = f"{vazao_c_sum:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                    if qtd_centrais_visita > 1:
                        texto_disp_equip += f"Vazão Subtotal {c_n}: {v_c_sum_fmt} kg/h\n"
                    else:
                        texto_disp_equip += f"Vazão Subtotal Central: {v_c_sum_fmt} kg/h\n"

                tot_g_fmt = f"{tot_vazao_geral:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                texto_disp_equip += f"\nTotal - {tot_g_fmt} kg/h"
            else:
                texto_disp_equip = "\nTotal - 0 kg/h"

            texto_final = f"""Contato: {contato}
Sobrenome ou departamento: {departamento}
Telefone: {telefone}

Equipamentos de acordo com o contrato vigente? {texto_eq_contrato}
Representante 2 está correto? {texto_rep2}
Possui programação cadastrada? {texto_freq}
Consumo de acordo com o contrato vigente? Consumo previsto: {consumo_previsto} kg | Consumo médio: {consumo_real} kg
Laudo ART emitido? {linha_art} Central atende as normas? {texto_central_norma}

Quais equipamentos disponíveis no cliente?
{texto_disp_equip}

Indicação de novos negócios do cliente: {texto_negocios}
Cliente possui débitos? {texto_debitos}
Cliente está satisfeito com o atendimento da Consigaz? {texto_satisfacao}

Obs.: {observacoes}"""

            st.success("✅ Texto para o Sistema gerado com sucesso!")
            st.text_area("Texto Gerado:", value=texto_final, height=350, key=f"txt_area_transf_{rc}")
            botao_copiar_customizado(texto_final, "transf_txt")

    with col_b2:
        if st.button("📄 Gerar PDF do Relatório Fotográfico"):
            if not cod_cliente or not nome_cliente:
                st.error("⚠️ Preencha o Código do Cliente e Nome/Razão Social.")
            else:
                pdf = RelatorioPDF(cod_cliente=cod_cliente, nome_cliente=nome_cliente, logo_path=LOGO_PATH)
                pdf.set_margins(10, 32, 10)
                pdf.set_auto_page_break(auto=True, margin=20)

                for categoria, arquivos in dic_fotos_final.items():
                    if arquivos:
                        pdf.add_page()
                        pdf.set_font("Arial", "B", 11)
                        cat_titulo = categoria.upper().encode("latin-1", errors="replace").decode("latin-1")
                        pdf.cell(0, 6, cat_titulo, ln=1, align="L")
                        pdf.ln(4)

                        for idx, arq in enumerate(arquivos):
                            temp_path = None
                            try:
                                img = Image.open(arq)
                                if img.mode != "RGB":
                                    img = img.convert("RGB")

                                fd, temp_path = tempfile.mkstemp(suffix=f"_{uuid.uuid4().hex}.jpg")
                                os.close(fd)
                                img.save(temp_path, format="JPEG")

                                img_w_px, img_h_px = img.size
                                proporcao = img_h_px / img_w_px
                                w_alvo = 130
                                h_alvo = w_alvo * proporcao

                                if h_alvo > 110:
                                    h_alvo = 110
                                    w_alvo = h_alvo / proporcao

                                pos_x_centro = (210 - w_alvo) / 2

                                if pdf.get_y() + h_alvo > 270:
                                    pdf.add_page()

                                pdf.image(temp_path, x=pos_x_centro, y=pdf.get_y(), w=w_alvo, h=h_alvo)
                                pdf.set_y(pdf.get_y() + h_alvo + 10)
                            except Exception:
                                pass
                            finally:
                                if temp_path and os.path.exists(temp_path):
                                    try:
                                        os.remove(temp_path)
                                    except OSError:
                                        pass

                if st.session_state.equipamentos:
                    pdf.add_page()
                    pdf.set_font("Arial", "B", 11)
                    pdf.cell(0, 6, "EQUIPAMENTOS DISPONÍVEIS NO CLIENTE", ln=1, align="L")
                    pdf.ln(4)

                    centrais_cad = sorted(list(set([e["central"] for e in st.session_state.equipamentos])))
                    tot_pdf_geral = 0.0

                    for c_n in centrais_cad:
                        pdf.set_font("Arial", "B", 10)
                        pdf.cell(0, 6, c_n.upper(), ln=1, align="L")

                        pdf.set_fill_color(230, 230, 230)
                        pdf.cell(20, 7, "QTD", border=1, align="C", fill=True)
                        pdf.cell(115, 7, "EQUIPAMENTO", border=1, align="L", fill=True)
                        pdf.cell(50, 7, "VAZÃO UNIT.", border=1, align="C", fill=True, ln=1)

                        pdf.set_font("Arial", "", 10)
                        vazao_c_pdf = 0.0
                        for item in st.session_state.equipamentos:
                            if item["central"] == c_n:
                                v_unit_fmt = f"{item['vazao_unit']:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                                pdf.cell(20, 6, f"{item['qtd']:02d}", border=1, align="C")
                                pdf.cell(115, 6, f"{item['nome']}", border=1, align="L")
                                pdf.cell(50, 6, f"{v_unit_fmt} kg/h", border=1, align="C", ln=1)
                                vazao_c_pdf += item["vazao_total"]
                                tot_pdf_geral += item["vazao_total"]

                        v_c_pdf_fmt = f"{vazao_c_pdf:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                        pdf.set_font("Arial", "B", 10)
                        pdf.cell(135, 7, f"VAZÃO TOTAL {c_n.upper()}:", border=1, align="R", fill=True)
                        pdf.cell(50, 7, f"{v_c_pdf_fmt} kg/h", border=1, align="C", fill=True, ln=1)
                        pdf.ln(4)

                cod_limpo = re.sub(r'\D', '', str(cod_cliente))
                data_str = datetime.now().strftime("%d-%m-%y")
                nome_arquivo_pdf = f"relatorio_{cod_limpo}_{data_str}.pdf"

                pdf_output = pdf.output(dest='S')
                if isinstance(pdf_output, str):
                    pdf_bytes = pdf_output.encode('latin-1', errors='replace')
                else:
                    pdf_bytes = bytes(pdf_output)

                st.download_button(
                    label="💾 Baixar PDF Gerado",
                    data=pdf_bytes,
                    file_name=nome_arquivo_pdf,
                    mime="application/pdf"
                )
