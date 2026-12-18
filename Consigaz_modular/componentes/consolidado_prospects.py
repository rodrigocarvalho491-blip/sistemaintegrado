"""Consolidado da aba Indicação de Prospects."""

import pandas as pd
import streamlit as st


# --- CONSOLIDAÇÃO MENSAL DE INDICAÇÃO DE PROSPECTS ---
def renderizar_consolidado_prospects(dados, ano_selecionado, lista_status, dict_cores):
    meses_cols = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    contagem_por_status = {st_name: {m: 0 for m in range(1, 13)} for st_name in lista_status}
    totais_por_mes = {m: 0 for m in range(1, 13)}
    total_ano = 0

    for d in dados.values():
        if not isinstance(d, dict):
            continue
        if int(d.get("ano", 0)) != ano_selecionado:
            continue
        st_atual = str(d.get("status", "")).strip()
        if st_atual not in contagem_por_status:
            continue
        try:
            mes_num = int(d.get("mes", 0))
        except (TypeError, ValueError):
            continue
        if not (1 <= mes_num <= 12):
            continue

        contagem_por_status[st_atual][mes_num] += 1
        totais_por_mes[mes_num] += 1
        total_ano += 1

    st.divider()
    st.markdown(f"### 🎯 Consolidado — Indicação de Prospects ({ano_selecionado})")

    col_sub_p, col_filtro_mes_p = st.columns([3.3, 1.2])
    with col_sub_p:
        st.caption(f"Ano de referência: **{ano_selecionado}** • Filtre por mês para visualizar os indicadores superiores, mantendo a tabela completa abaixo.")
    with col_filtro_mes_p:
        mes_filtro_p = st.selectbox(
            "📅 Filtrar por Mês",
            ["Todos (Ano)"] + meses_cols,
            key=f"filtro_mes_consolidado_prospect_{ano_selecionado}"
        )

    if mes_filtro_p == "Todos (Ano)":
        periodo_lbl = f"Ano {ano_selecionado}"
        q_lancado = sum(contagem_por_status["Prospect Lançado"].values())
        q_abast = sum(contagem_por_status["Abastecimento Realizado"].values())
        q_nao_fech = sum(contagem_por_status["Cliente Não Fechado"].values())
        q_tot = total_ano
    else:
        m_idx_p = meses_cols.index(mes_filtro_p) + 1
        periodo_lbl = f"{mes_filtro_p}/{ano_selecionado}"
        q_lancado = contagem_por_status["Prospect Lançado"][m_idx_p]
        q_abast = contagem_por_status["Abastecimento Realizado"][m_idx_p]
        q_nao_fech = contagem_por_status["Cliente Não Fechado"][m_idx_p]
        q_tot = totais_por_mes[m_idx_p]

    c_k1, c_k2, c_k3, c_k4 = st.columns(4)
    c_k1.metric(f"🔵 Prospect Lançado ({periodo_lbl})", q_lancado)
    c_k2.metric(f"🟢 Abastecimento Realizado ({periodo_lbl})", q_abast)
    c_k3.metric(f"🔴 Cliente Não Fechado ({periodo_lbl})", q_nao_fech)
    c_k4.metric(f"📊 Total Prospects ({periodo_lbl})", q_tot)

    if total_ano == 0:
        st.info(f"Nenhuma indicação de prospect cadastrada para o ano de {ano_selecionado}.")
        return

    linhas_tabela = []
    for st_name in lista_status:
        cor = dict_cores.get(st_name, "⚪")
        linha = {"Status": f"{cor} {st_name}"}
        soma_st = 0
        for idx_m, mes_nome in enumerate(meses_cols):
            qtd_m = contagem_por_status[st_name][idx_m + 1]
            linha[mes_nome] = qtd_m
            soma_st += qtd_m
        linha["Total"] = soma_st
        linhas_tabela.append(linha)

    linha_total = {"Status": "Total Geral"}
    for idx_m, mes_nome in enumerate(meses_cols):
        linha_total[mes_nome] = totais_por_mes[idx_m + 1]
    linha_total["Total"] = total_ano
    linhas_tabela.append(linha_total)

    df_prospects = pd.DataFrame(linhas_tabela)
    st.dataframe(df_prospects, hide_index=True, use_container_width=True)
