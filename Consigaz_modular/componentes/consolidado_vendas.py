"""Consolidado de comissões da aba Status de Vendas."""

import pandas as pd
import streamlit as st

from core.formatacao import formatar_moeda_brl, parse_valor_moeda


# --- CONSOLIDAÇÃO MENSAL DE COMISSÕES EM VENDAS EXECUTADAS ---
def renderizar_consolidado_vendas_comissao(dados, ano_selecionado):
    meses_cols = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    soma_20_por_mes = {m: 0.0 for m in range(1, 13)}
    soma_10_por_mes = {m: 0.0 for m in range(1, 13)}
    soma_prop_por_mes = {m: 0.0 for m in range(1, 13)}
    qtd_vendas_por_mes = {m: 0 for m in range(1, 13)}
    total_propostas_executadas = 0.0
    qtd_vendas_executadas = 0

    for d in dados.values():
        if not isinstance(d, dict):
            continue
        if int(d.get("ano", 0)) != ano_selecionado:
            continue
        if str(d.get("status", "")).strip().lower() != "instalação / serviço executado":
            continue
        try:
            mes_num = int(d.get("mes", 0))
        except (TypeError, ValueError):
            continue
        if not (1 <= mes_num <= 12):
            continue

        qtd_vendas_executadas += 1
        qtd_vendas_por_mes[mes_num] += 1
        val_num = parse_valor_moeda(d.get("valor_proposta", ""))
        if val_num is None:
            continue

        total_propostas_executadas += val_num
        soma_prop_por_mes[mes_num] += val_num
        comissao_sel = str(d.get("comissao", "") or "").strip()
        if comissao_sel == "20%":
            soma_20_por_mes[mes_num] += val_num * 0.20
        elif comissao_sel == "10%":
            soma_10_por_mes[mes_num] += val_num * 0.10

    total_comissao_20 = sum(soma_20_por_mes.values())
    total_comissao_10 = sum(soma_10_por_mes.values())
    total_geral_comissoes = total_comissao_20 + total_comissao_10

    st.divider()
    st.markdown(f"### 💰 Consolidado — Comissões \"Instalação / Serviço Executado\" ({ano_selecionado})")

    col_sub_v, col_filtro_mes_v = st.columns([3.3, 1.2])
    with col_sub_v:
        st.caption(f"Ano de referência: **{ano_selecionado}** • Filtre por mês para visualizar os valores nos indicadores superiores, mantendo a tabela completa abaixo.")
    with col_filtro_mes_v:
        mes_filtro_v = st.selectbox(
            "📅 Filtrar por Mês",
            ["Todos (Ano)"] + meses_cols,
            key=f"filtro_mes_consolidado_venda_{ano_selecionado}"
        )

    if mes_filtro_v == "Todos (Ano)":
        periodo_lbl = f"Ano {ano_selecionado}"
        val_20_top = total_comissao_20
        val_10_top = total_comissao_10
        val_tot_top = total_geral_comissoes
        val_prop_top = total_propostas_executadas
        qtd_top = qtd_vendas_executadas
    else:
        m_idx_v = meses_cols.index(mes_filtro_v) + 1
        periodo_lbl = f"{mes_filtro_v}/{ano_selecionado}"
        val_20_top = soma_20_por_mes[m_idx_v]
        val_10_top = soma_10_por_mes[m_idx_v]
        val_tot_top = val_20_top + val_10_top
        val_prop_top = soma_prop_por_mes[m_idx_v]
        qtd_top = qtd_vendas_por_mes[m_idx_v]

    c_k1, c_k2, c_k3, c_k4 = st.columns(4)
    c_k1.metric(f"🟢 Comissão 20% ({periodo_lbl})", formatar_moeda_brl(val_20_top))
    c_k2.metric(f"🟡 Comissão 10% ({periodo_lbl})", formatar_moeda_brl(val_10_top))
    c_k3.metric(f"💵 Total Comissões ({periodo_lbl})", formatar_moeda_brl(val_tot_top))
    c_k4.metric(f"📦 Propostas Executadas ({periodo_lbl})", f"{formatar_moeda_brl(val_prop_top)} ({qtd_top})")

    if qtd_vendas_executadas == 0:
        st.info(f"Nenhuma venda com status 'Instalação / Serviço executado' encontrada para o ano de {ano_selecionado}.")
        return

    linha_20 = {"Tipo de Comissão": "🟢 Comissão 20%"}
    linha_10 = {"Tipo de Comissão": "🟡 Comissão 10%"}
    linha_total = {"Tipo de Comissão": "Total Geral"}

    for idx_m, mes_nome in enumerate(meses_cols):
        mes_num = idx_m + 1
        v20 = soma_20_por_mes[mes_num]
        v10 = soma_10_por_mes[mes_num]
        linha_20[mes_nome] = formatar_moeda_brl(v20)
        linha_10[mes_nome] = formatar_moeda_brl(v10)
        linha_total[mes_nome] = formatar_moeda_brl(v20 + v10)

    linha_20["Total"] = formatar_moeda_brl(total_comissao_20)
    linha_10["Total"] = formatar_moeda_brl(total_comissao_10)
    linha_total["Total"] = formatar_moeda_brl(total_geral_comissoes)

    df_comissoes = pd.DataFrame([linha_20, linha_10, linha_total])
    st.dataframe(df_comissoes, hide_index=True, use_container_width=True)
