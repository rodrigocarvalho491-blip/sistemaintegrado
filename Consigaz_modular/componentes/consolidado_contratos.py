"""Consolidado de vigência da aba Status de Contratos."""

import pandas as pd
import re
import streamlit as st


# --- HELPERS DE CONSOLIDAÇÃO DE CONTRATOS POR VIGÊNCIA E TRIMESTRE ---
def normalizar_vigencia_label(vig_raw):
    txt = " ".join(str(vig_raw or "").split()).strip()
    if not txt:
        return "Não informada"
    m = re.match(r"^(\d+)\s*(?:m[eê]s(?:es)?)?$", txt, flags=re.IGNORECASE)
    if m:
        qtd = int(m.group(1))
        return f"{qtd} mês" if qtd == 1 else f"{qtd} meses"
    return txt


def _ordenacao_vigencia_key(vig_label):
    if vig_label == "Não informada":
        return (2, 0, "")
    m = re.match(r"^(\d+)\s*m[eê]s(?:es)?$", vig_label, flags=re.IGNORECASE)
    if m:
        return (0, int(m.group(1)), vig_label.lower())
    return (1, 0, vig_label.lower())


def renderizar_consolidado_contratos_vigencia(dados, ano_selecionado):
    meses_cols = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    trimestres_cols = [
        "1º Tri (Jan, Fev, Mar)",
        "2º Tri (Abr, Mai, Jun)",
        "3º Tri (Jul, Ago, Set)",
        "4º Tri (Out, Nov, Dez)"
    ]
    contagem_por_vigencia = {}
    totais_tri = {t: 0 for t in trimestres_cols}
    totais_por_mes = {m: 0 for m in range(1, 13)}

    for d in dados.values():
        if not isinstance(d, dict):
            continue
        if int(d.get("ano", 0)) != ano_selecionado:
            continue
        if str(d.get("status", "")).strip() != "Processo Enviado":
            continue
        try:
            mes_num = int(d.get("mes", 0))
        except (TypeError, ValueError):
            continue
        if not (1 <= mes_num <= 12):
            continue

        if mes_num in (1, 2, 3):
            tri_nome = trimestres_cols[0]
        elif mes_num in (4, 5, 6):
            tri_nome = trimestres_cols[1]
        elif mes_num in (7, 8, 9):
            tri_nome = trimestres_cols[2]
        else:
            tri_nome = trimestres_cols[3]

        vig_label = normalizar_vigencia_label(d.get("vigencia", ""))
        if vig_label not in contagem_por_vigencia:
            contagem_por_vigencia[vig_label] = {t: 0 for t in trimestres_cols}

        contagem_por_vigencia[vig_label][tri_nome] += 1
        totais_tri[tri_nome] += 1
        totais_por_mes[mes_num] += 1

    st.divider()
    st.markdown(f"### 📊 Consolidado — Contratos \"Processo Enviado\" por Vigência ({ano_selecionado})")

    col_sub_c, col_filtro_mes_c = st.columns([3.3, 1.2])
    with col_sub_c:
        st.caption(f"Ano de referência: **{ano_selecionado}** • Filtre por mês para atualizar os indicadores superiores mantendo a tabela completa abaixo.")
    with col_filtro_mes_c:
        mes_filtro_c = st.selectbox(
            "📅 Filtrar por Mês",
            ["Todos (Ano)"] + meses_cols,
            key=f"filtro_mes_consolidado_contrato_{ano_selecionado}"
        )

    total_geral = sum(totais_tri.values())
    if mes_filtro_c == "Todos (Ano)":
        c_k1, c_k2, c_k3, c_k4, c_k5 = st.columns(5)
        c_k1.metric(f"1º Tri ({ano_selecionado})", totais_tri[trimestres_cols[0]])
        c_k2.metric(f"2º Tri ({ano_selecionado})", totais_tri[trimestres_cols[1]])
        c_k3.metric(f"3º Tri ({ano_selecionado})", totais_tri[trimestres_cols[2]])
        c_k4.metric(f"4º Tri ({ano_selecionado})", totais_tri[trimestres_cols[3]])
        c_k5.metric(f"Total Enviado ({ano_selecionado})", total_geral)
    else:
        m_idx_c = meses_cols.index(mes_filtro_c) + 1
        qtd_mes_c = totais_por_mes[m_idx_c]
        if m_idx_c in (1, 2, 3):
            tri_ref_lbl, tri_ref_val = "1º Tri (Jan-Mar)", totais_tri[trimestres_cols[0]]
        elif m_idx_c in (4, 5, 6):
            tri_ref_lbl, tri_ref_val = "2º Tri (Abr-Jun)", totais_tri[trimestres_cols[1]]
        elif m_idx_c in (7, 8, 9):
            tri_ref_lbl, tri_ref_val = "3º Tri (Jul-Set)", totais_tri[trimestres_cols[2]]
        else:
            tri_ref_lbl, tri_ref_val = "4º Tri (Out-Dez)", totais_tri[trimestres_cols[3]]

        c_k1, c_k2, c_k3 = st.columns(3)
        c_k1.metric(f"📄 Enviados em {mes_filtro_c}/{ano_selecionado}", qtd_mes_c)
        c_k2.metric(f"📅 {tri_ref_lbl} ({ano_selecionado})", tri_ref_val)
        c_k3.metric(f"📊 Total Enviado ({ano_selecionado})", total_geral)

    if not contagem_por_vigencia:
        st.info(f"Nenhum contrato com status 'Processo Enviado' encontrado para o ano de {ano_selecionado}.")
        return

    linhas_tabela = []
    for vig_label in sorted(contagem_por_vigencia.keys(), key=_ordenacao_vigencia_key):
        valores = contagem_por_vigencia[vig_label]
        total_linha = sum(valores.values())
        linhas_tabela.append({
            "Vigência": vig_label,
            trimestres_cols[0]: valores[trimestres_cols[0]],
            trimestres_cols[1]: valores[trimestres_cols[1]],
            trimestres_cols[2]: valores[trimestres_cols[2]],
            trimestres_cols[3]: valores[trimestres_cols[3]],
            "Total": total_linha
        })

    linhas_tabela.append({
        "Vigência": "Total Geral",
        trimestres_cols[0]: totais_tri[trimestres_cols[0]],
        trimestres_cols[1]: totais_tri[trimestres_cols[1]],
        trimestres_cols[2]: totais_tri[trimestres_cols[2]],
        trimestres_cols[3]: totais_tri[trimestres_cols[3]],
        "Total": total_geral
    })

    df_consolidado = pd.DataFrame(linhas_tabela)
    st.dataframe(df_consolidado, hide_index=True, use_container_width=True)
