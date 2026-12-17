"""
aba_tratativa.py — Aba 1: Tratativa de Ocorrências.
Contém os 5 módulos: Visita de Transferência, Elaboração de Contrato,
Aprovação de Contrato, Aniversário de Contrato e Ficha de Cliente.
Também reúne as funções usadas só aqui (CNPJ, IPCA, C.I. e gerador de PDF).
"""

import os
import re
import uuid
import html as html_lib
import tempfile
from datetime import datetime
import requests
import streamlit as st
from PIL import Image
from fpdf import FPDF

from visual import LOGO_PATH, cabecalho_pagina, botao_copiar_customizado

# --- CONSULTA CNPJ & IPCA ---
@st.cache_data(ttl=3600)
def consultar_cnpj_api(cnpj):
    try:
        cnpj_limpo = "".join(filter(str.isdigit, str(cnpj)))
        if len(cnpj_limpo) == 14:
            url = f"https://brasilapi.com.br/api/cnpj/v1/{cnpj_limpo}"
            resp = requests.get(url, timeout=5)
            if resp.status_code == 200:
                dados = resp.json()
                return {
                    "razao_social": dados.get("razao_social") or dados.get("nome_fantasia", ""),
                    "situacao_cadastral": dados.get("descricao_situacao_cadastral", "ATIVA")
                }
    except Exception:
        pass
    return None

def obter_ipca_acumulado_12m():
    """
    Consulta em tempo real o IPCA acumulado de 12 meses vigente no site oficial do IBGE
    (https://www.ibge.gov.br/explica/inflacao.php), com redundância nas APIs oficiais
    (IBGE SIDRA e Banco Central SGS). Retorna (valor_float, referencia_str) ou (None, None) em caso de erro.
    """
    meses_pt = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
        "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }

    # 1. Consulta direta em tempo real na página oficial do IBGE (Explica Inflação)
    try:
        url_ibge = "https://www.ibge.gov.br/explica/inflacao.php"
        resp = requests.get(url_ibge, headers=headers, timeout=6)
        if resp.status_code == 200 and resp.text:
            html_decodificado = html_lib.unescape(resp.text)
            html_sem_scripts = re.sub(r'<(script|style)[^>]*>.*?</\1>', ' ', html_decodificado, flags=re.IGNORECASE | re.DOTALL)
            texto_limpo = re.sub(r'<[^>]+>', ' ', html_sem_scripts)
            texto_limpo = re.sub(r'\s+', ' ', texto_limpo).strip()

            match = re.search(
                r'IPCA\s+acumulado\s+de\s+12\s+meses\s*[:\-]?\s*([0-9]+,[0-9]+)\s*%\s*([A-Za-zçÇ]{3,9}\s*/\s*[0-9]{4})?',
                texto_limpo,
                re.IGNORECASE
            )
            if match:
                val = float(match.group(1).replace(",", "."))
                periodo = (match.group(2) or "").replace(" ", "").strip()
                ref = f"{periodo} - IBGE" if periodo else "IBGE (Tempo Real)"
                return val, ref
    except Exception:
        pass

    # 2. Redundância em tempo real: API oficial SIDRA/IBGE (Tabela 1737, Variável 2265 - Acumulado 12 meses)
    try:
        url_sidra = "https://servicodados.ibge.gov.br/api/v3/agregados/1737/periodos/-1/variaveis/2265?localidades=N1[1]"
        resp_sidra = requests.get(url_sidra, headers=headers, timeout=6)
        if resp_sidra.status_code == 200:
            data = resp_sidra.json()
            resultado = data[0]["resultados"][0]
            series = resultado.get("series") or resultado.get("séries")
            serie = series[0].get("serie") or series[0].get("série")
            ultimo_periodo = sorted(serie.keys())[-1]
            val_str = str(serie[ultimo_periodo]).strip()
            if val_str and val_str not in ("-", "..", "...", "X"):
                val = float(val_str.replace(",", "."))
                if len(ultimo_periodo) == 6 and ultimo_periodo.isdigit():
                    mes_idx = int(ultimo_periodo[4:6]) - 1
                    ano_str = ultimo_periodo[0:4]
                    periodo_fmt = f"{meses_pt[mes_idx]}/{ano_str}" if 0 <= mes_idx < 12 else ultimo_periodo
                else:
                    periodo_fmt = ultimo_periodo
                return val, f"{periodo_fmt} - IBGE API"
    except Exception:
        pass

    # 3. Redundância em tempo real: API oficial Banco Central SGS (Série 13522 - IPCA Acumulado 12 meses)
    try:
        url_bcb = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.13522/dados/ultimos/1?formato=json"
        resp_bcb = requests.get(url_bcb, headers=headers, timeout=6)
        if resp_bcb.status_code == 200:
            data_bcb = resp_bcb.json()
            if data_bcb and isinstance(data_bcb, list):
                val = float(str(data_bcb[0]["valor"]).replace(",", "."))
                data_obj = datetime.strptime(data_bcb[0]["data"], "%d/%m/%Y")
                periodo_fmt = f"{meses_pt[data_obj.month - 1]}/{data_obj.year}"
                return val, f"{periodo_fmt} - BCB/IBGE"
    except Exception:
        pass

    return None, None

def formatar_ci_num(ci_str):
    digits = re.sub(r'\D', '', str(ci_str))
    if len(digits) == 9:
        return f"{digits[:3]}.{digits[3:6]}.{digits[6:]}"
    elif len(digits) == 11:
        return f"{digits[:3]}.{digits[3:6]}.{digits[6:9]}"
    elif digits:
        return ci_str.strip()
    return "000.000.000"


# --- GERADOR DE PDF DE RELATÓRIO FOTOGRÁFICO ---
class RelatorioPDF(FPDF):
    def __init__(self, cod_cliente="", nome_cliente="", logo_path=""):
        super().__init__()
        self.cod_cliente = cod_cliente.replace(".", "").strip().upper() if cod_cliente else ""
        self.nome_cliente = nome_cliente.strip().upper() if nome_cliente else ""
        self.logo_path = logo_path

    def header(self):
        if self.logo_path and os.path.exists(self.logo_path):
            self.image(self.logo_path, x=10, y=8, w=45)
            
        if self.page_no() == 1:
            self.set_y(10)
            self.set_font("Arial", "B", 14)
            self.set_x(60)
            self.cell(140, 8, "RELATÓRIO FOTOGRÁFICO", align="C", ln=1)
            
            info_cabecalho = f"{self.cod_cliente} | {self.nome_cliente}".strip(" |")
            if info_cabecalho:
                self.set_font("Arial", "B", 10)
                self.set_x(60)
                self.cell(140, 6, info_cabecalho, align="C", ln=1)
            
            self.set_y(35)
        else:
            self.set_y(30)

    def footer(self):
        self.set_y(-15)
        self.set_font("Arial", "I", 8)
        self.cell(0, 10, f"Página {self.page_no()}", align="C")


def renderizar_aba_tratativa():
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
                        "🗂️ Ficha de Cliente"
                    ],
                    label_visibility="collapsed"
                )

            with col_conteudo:
                rc = st.session_state.reset_counter

                # -------------------------------------------------------------
                # 1. VISITA DE TRANSFERÊNCIA
                # -------------------------------------------------------------
                if menu_tratativa == "📷 Visita de Transferência":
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
                    tipo_cliente_vazao = st.radio(
                        "Tipo de Cliente:",
                        ["Comércio/Indústria", "Condomínio"],
                        horizontal=True,
                        key=f"tipo_cli_vaz_{rc}"
                    )

                    if tipo_cliente_vazao == "Comércio/Indústria":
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
                                            "tipo": "comercio_industria",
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

                    elif tipo_cliente_vazao == "Condomínio":
                        c_cent_cond, c_qtd_ap, c_tipo_ap, c_qtd_pcc, c_btn_cond = st.columns([2, 1, 2, 2, 1])
                        with c_cent_cond:
                            central_dest = st.selectbox("Central", opcoes_centrais_list, key=f"sel_cent_cond_{rc}")
                        with c_qtd_ap:
                            qtd_aptos_add = st.number_input("Qtd. Apartamentos", min_value=0, value=0, step=1, key=f"qtd_aptos_cond_{rc}")
                        with c_tipo_ap:
                            tipo_ap_cond = st.selectbox("Apartamentos", ["fogão", "fogão + aquecedor"], key=f"tipo_ap_cond_{rc}")
                        with c_qtd_pcc:
                            qtd_pcc_add = st.number_input("Qtd. Pontos de Consumo Comum", min_value=0, value=0, step=1, key=f"qtd_pcc_cond_{rc}")
                        with c_btn_cond:
                            st.write(""); st.write("")
                            if st.button("➕ Add", key=f"btn_add_cond_vis_{rc}"):
                                q_ap = int(qtd_aptos_add)
                                q_pcc = int(qtd_pcc_add)
                                if q_ap == 0 and q_pcc == 0:
                                    st.warning("Informe a quantidade de apartamentos e/ou pontos de consumo comum.")
                                else:
                                    if q_ap > 0:
                                        st.session_state.equipamentos.append({
                                            "central": central_dest,
                                            "tipo": "condominio_apto",
                                            "qtd": q_ap,
                                            "nome": f"Apartamentos ({tipo_ap_cond})",
                                            "tipo_ap": tipo_ap_cond,
                                            "vazao_unit": 0.0,
                                            "vazao_total": 0.0
                                        })
                                    if q_pcc > 0:
                                        st.session_state.equipamentos.append({
                                            "central": central_dest,
                                            "tipo": "condominio_pcc",
                                            "qtd": q_pcc,
                                            "nome": "Pontos de Consumo Comum",
                                            "vazao_unit": 0.0,
                                            "vazao_total": 0.0
                                        })
                                    st.success("Adicionado!")
                                    st.rerun()

                    if st.session_state.equipamentos:
                        st.write("")
                        st.markdown("**Lista de Equipamentos Cadastrados:**")

                        centrais_unicas = sorted(list(set([e["central"] for e in st.session_state.equipamentos])))
                        vazao_geral_todas = 0.0
                        tem_vazao_em_algum = False

                        for c_nome in centrais_unicas:
                            st.markdown(f"🔹 **{c_nome.upper()}**")
                            vazao_c = 0.0
                            tem_vazao_c = False
                            for idx, item in enumerate(st.session_state.equipamentos):
                                if item["central"] == c_nome:
                                    c_txt, c_del = st.columns([5, 1])
                                    if item.get("tipo") == "condominio_apto":
                                        c_txt.text(f"• {item['qtd']:02d} apartamentos ({item.get('tipo_ap', 'fogão')})")
                                    elif item.get("tipo") == "condominio_pcc":
                                        c_txt.text(f"• {item['qtd']:02d} pontos de consumo comum")
                                    else:
                                        vazao_c += item["vazao_total"]
                                        vazao_geral_todas += item["vazao_total"]
                                        tem_vazao_c = True
                                        tem_vazao_em_algum = True
                                        v_unit_fmt = f"{item['vazao_unit']:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                                        c_txt.text(f"• {item['qtd']:02d} {item['nome']} - {v_unit_fmt} kg/h")
                                    if c_del.button("❌", key=f"del_eq_{idx}_{rc}"):
                                        st.session_state.equipamentos.pop(idx)
                                        st.rerun()

                            if tem_vazao_c:
                                v_str_c = f"{vazao_c:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                                st.caption(f"Vazão Subtotal {c_nome}: {v_str_c} kg/h")

                        if tem_vazao_em_algum:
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
                                tem_vazao_geral_txt = False

                                for c_n in centrais_cad:
                                    if qtd_centrais_visita > 1:
                                        texto_disp_equip += f"\n[{c_n.upper()}]\n"
                                    else:
                                        texto_disp_equip += "\n[CENTRAL]\n"

                                    vazao_c_sum = 0.0
                                    tem_vazao_c_txt = False
                                    for item in st.session_state.equipamentos:
                                        if item["central"] == c_n:
                                            if item.get("tipo") == "condominio_apto":
                                                texto_disp_equip += f"{item['qtd']:02d} apartamentos ({item.get('tipo_ap', 'fogão')})\n"
                                            elif item.get("tipo") == "condominio_pcc":
                                                texto_disp_equip += f"{item['qtd']:02d} pontos de consumo comum\n"
                                            else:
                                                v_unit_fmt = f"{item['vazao_unit']:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                                                texto_disp_equip += f"{item['qtd']:02d} {item['nome']} - {v_unit_fmt} kg/h\n"
                                                vazao_c_sum += item["vazao_total"]
                                                tot_vazao_geral += item["vazao_total"]
                                                tem_vazao_c_txt = True
                                                tem_vazao_geral_txt = True

                                    if tem_vazao_c_txt:
                                        v_c_sum_fmt = f"{vazao_c_sum:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                                        if qtd_centrais_visita > 1:
                                            texto_disp_equip += f"Vazão Subtotal {c_n}: {v_c_sum_fmt} kg/h\n"
                                        else:
                                            texto_disp_equip += f"Vazão Subtotal Central: {v_c_sum_fmt} kg/h\n"

                                if tem_vazao_geral_txt:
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
                                        itens_c_pdf = [it for it in st.session_state.equipamentos if it["central"] == c_n]
                                        tem_vazao_c_pdf = any(it.get("tipo") not in ("condominio_apto", "condominio_pcc") for it in itens_c_pdf)

                                        pdf.set_font("Arial", "B", 10)
                                        pdf.cell(0, 6, c_n.upper(), ln=1, align="L")

                                        pdf.set_fill_color(230, 230, 230)
                                        if tem_vazao_c_pdf:
                                            pdf.cell(20, 7, "QTD", border=1, align="C", fill=True)
                                            pdf.cell(115, 7, "EQUIPAMENTO", border=1, align="L", fill=True)
                                            pdf.cell(50, 7, "VAZÃO UNIT.", border=1, align="C", fill=True, ln=1)
                                        else:
                                            pdf.cell(20, 7, "QTD", border=1, align="C", fill=True)
                                            pdf.cell(165, 7, "DESCRIÇÃO / ITEM", border=1, align="L", fill=True, ln=1)

                                        pdf.set_font("Arial", "", 10)
                                        vazao_c_pdf = 0.0
                                        for item in itens_c_pdf:
                                            if item.get("tipo") == "condominio_apto":
                                                desc_pdf = f"Apartamentos ({item.get('tipo_ap', 'fogão')})"
                                                pdf.cell(20, 6, f"{item['qtd']:02d}", border=1, align="C")
                                                if tem_vazao_c_pdf:
                                                    pdf.cell(115, 6, desc_pdf, border=1, align="L")
                                                    pdf.cell(50, 6, "-", border=1, align="C", ln=1)
                                                else:
                                                    pdf.cell(165, 6, desc_pdf, border=1, align="L", ln=1)
                                            elif item.get("tipo") == "condominio_pcc":
                                                desc_pdf = "Pontos de Consumo Comum"
                                                pdf.cell(20, 6, f"{item['qtd']:02d}", border=1, align="C")
                                                if tem_vazao_c_pdf:
                                                    pdf.cell(115, 6, desc_pdf, border=1, align="L")
                                                    pdf.cell(50, 6, "-", border=1, align="C", ln=1)
                                                else:
                                                    pdf.cell(165, 6, desc_pdf, border=1, align="L", ln=1)
                                            else:
                                                v_unit_fmt = f"{item['vazao_unit']:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                                                pdf.cell(20, 6, f"{item['qtd']:02d}", border=1, align="C")
                                                pdf.cell(115, 6, f"{item['nome']}", border=1, align="L")
                                                pdf.cell(50, 6, f"{v_unit_fmt} kg/h", border=1, align="C", ln=1)
                                                vazao_c_pdf += item["vazao_total"]
                                                tot_pdf_geral += item["vazao_total"]

                                        if tem_vazao_c_pdf:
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

                # -------------------------------------------------------------
                # 2. ELABORAÇÃO DE CONTRATO
                # -------------------------------------------------------------
                elif menu_tratativa == "📝 Elaboração de Contrato":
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

                # -------------------------------------------------------------
                # 3. APROVAÇÃO DE CONTRATO
                # -------------------------------------------------------------
                elif menu_tratativa == "📋 Aprovação de Contrato":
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

                # -------------------------------------------------------------
                # 4. ANIVERSÁRIO DE CONTRATO
                # -------------------------------------------------------------
                elif menu_tratativa == "🎂 Aniversário de Contrato":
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

                # -------------------------------------------------------------
                # 5. FICHA DE CLIENTE
                # -------------------------------------------------------------
                elif menu_tratativa == "🗂️ Ficha de Cliente":
                    rcf = st.session_state.reset_counter_fc
                    cabecalho_pagina("Ficha de Cliente", "Preenchimento de condições contratuais e comerciais para ficha de cliente.")

                    if st.button("🔄 Novo Cliente / Limpar Tela", key=f"btn_limp_fc_{rcf}"):
                        st.session_state.reset_counter_fc += 1
                        st.rerun()

                    st.divider()

                    motivo_fc = st.text_input("Motivo:", key=f"fc_motivo_{rcf}")

                    col_fc_c1, col_fc_c2 = st.columns(2)
                    with col_fc_c1:
                        contrato_ant_fc = st.text_input("Contrato / Aditamento Anterior:", key=f"fc_cont_ant_{rcf}")
                    with col_fc_c2:
                        contrato_novo_fc = st.text_input("Contrato Novo:", key=f"fc_cont_novo_{rcf}")

                    comodato_fc = st.text_input("Comodato:", key=f"fc_comodato_{rcf}")

                    st.divider()

                    tipo_forn_fc = st.radio(
                        "Tipo de Fornecimento:",
                        ["Granel", "Cilindro", "Ambos"],
                        horizontal=True,
                        index=None,
                        key=f"fc_tp_forn_{rcf}"
                    )

                    preco_granel_fc = ""
                    p13_fc, p20_fc, p45_fc = "", "", ""
                    consumo_granel_fc = ""
                    consumo_cil_fc = ""

                    if tipo_forn_fc in ["Granel", "Ambos"]:
                        st.markdown("**Dados Granel:**")
                        col_fc_g1, col_fc_g2 = st.columns(2)
                        with col_fc_g1:
                            preco_granel_fc = st.text_input("Preço Granel (/kg):", key=f"fc_preco_granel_{rcf}")
                        with col_fc_g2:
                            consumo_granel_fc = st.text_input("Consumo Mensal Previsto (Granel):", key=f"fc_cons_granel_{rcf}")

                    if tipo_forn_fc in ["Cilindro", "Ambos"]:
                        st.markdown("**Dados Cilindro:**")
                        col_fc_p1, col_fc_p2, col_fc_p3 = st.columns(3)
                        with col_fc_p1:
                            p13_fc = st.text_input("Preço P13 (/und P13):", key=f"fc_p13_{rcf}")
                        with col_fc_p2:
                            p20_fc = st.text_input("Preço P20 (/und P20):", key=f"fc_p20_{rcf}")
                        with col_fc_p3:
                            p45_fc = st.text_input("Preço P45 (/und P45):", key=f"fc_p45_{rcf}")
                        consumo_cil_fc = st.text_input("Consumo Mensal Previsto (Cilindro):", key=f"fc_cons_cil_{rcf}")

                    st.divider()

                    col_fc_v1, col_fc_v2 = st.columns(2)
                    with col_fc_v1:
                        cond_pag_fc = st.text_input("Condição de Pagamento:", key=f"fc_cond_pag_{rcf}")
                    with col_fc_v2:
                        vigencia_fc = st.text_input("Vigência:", key=f"fc_vigencia_{rcf}")

                    obs_fc = st.text_area("Obs.:", key=f"fc_obs_{rcf}")

                    st.divider()

                    if st.button("📝 Gerar Texto da Ficha de Cliente", type="primary", key=f"btn_gerar_fc_{rcf}"):
                        linhas_fc = []
                        linhas_fc.append(f"CONTRATO / ADITAMENTO ANTERIOR: {contrato_ant_fc.strip()}".rstrip())
                        linhas_fc.append(f"CONTRATO NOVO: {contrato_novo_fc.strip()}".rstrip())
                        linhas_fc.append(f"COMODATO: {comodato_fc.strip()}".rstrip())

                        if tipo_forn_fc in ["Granel", "Ambos"]:
                            p_g = preco_granel_fc.strip()
                            if p_g:
                                p_g_clean = re.sub(r'(?i)\s*/\s*kg\s*$', '', p_g).strip()
                                linhas_fc.append(f"PREÇO GRANEL: {p_g_clean} /kg")
                            else:
                                linhas_fc.append("PREÇO GRANEL:")

                        if tipo_forn_fc in ["Cilindro", "Ambos"]:
                            partes_cil_fc = []
                            if p13_fc.strip():
                                p13_clean = re.sub(r'(?i)\s*/\s*und(\s*p13)?\s*$', '', p13_fc.strip()).strip()
                                partes_cil_fc.append(f"{p13_clean} /und P13")
                            if p20_fc.strip():
                                p20_clean = re.sub(r'(?i)\s*/\s*und(\s*p20)?\s*$', '', p20_fc.strip()).strip()
                                partes_cil_fc.append(f"{p20_clean} /und P20")
                            if p45_fc.strip():
                                p45_clean = re.sub(r'(?i)\s*/\s*und(\s*p45)?\s*$', '', p45_fc.strip()).strip()
                                partes_cil_fc.append(f"{p45_clean} /und P45")
                            linhas_fc.append(f"PREÇO CILINDRO: {' | '.join(partes_cil_fc)}".rstrip())

                        if tipo_forn_fc in ["Granel", "Ambos"]:
                            linhas_fc.append(f"CONSUMO MENSAL PREVISTO GRANEL: {consumo_granel_fc.strip()}".rstrip())

                        if tipo_forn_fc in ["Cilindro", "Ambos"]:
                            linhas_fc.append(f"CONSUMO MENSAL PREVISTO CILINDRO: {consumo_cil_fc.strip()}".rstrip())

                        linhas_fc.append(f"CONDIÇÃO DE PAGAMENTO: {cond_pag_fc.strip()}".rstrip())
                        linhas_fc.append(f"VIGÊNCIA: {vigencia_fc.strip()}".rstrip())
                        linhas_fc.append("")
                        linhas_fc.append(f"Motivo: {motivo_fc.strip()}".rstrip())

                        if obs_fc.strip():
                            linhas_fc.append("")
                            linhas_fc.append(f"Obs.: {obs_fc.strip()}")

                        texto_ficha_cliente = "\n".join(linhas_fc)

                        st.success("✅ Texto da Ficha de Cliente gerado com sucesso!")
                        st.text_area("Texto Gerado:", value=texto_ficha_cliente, height=320, key=f"txt_area_fc_{rcf}")
                        botao_copiar_customizado(texto_ficha_cliente, "ficha_cliente_txt")
