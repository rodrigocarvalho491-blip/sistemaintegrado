"""Consolidado (clientes e volume em kg) das abas Reativação de Clientes e Consumo Extra."""

import pandas as pd
import streamlit as st

from core.comodato import calcular_volume_kg, formatar_kg


# --- CONSOLIDADO: REATIVAÇÃO DE CLIENTES E CONSUMO EXTRA (CLIENTES E VOLUME EM KG) ---
def renderizar_consolidado_comodato(dados, ano_selecionado, lista_status, dict_cores, tipo_acompanhamento):
    meses_cols = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    titulo = "Reativação de Clientes" if tipo_acompanhamento == "reativacao" else "Consumo Extra"
    cont = {s: {m: 0 for m in range(1, 13)} for s in lista_status}
    vol = {s: {m: 0 for m in range(1, 13)} for s in lista_status}
    tot_cli_mes = {m: 0 for m in range(1, 13)}
    tot_vol_mes = {m: 0 for m in range(1, 13)}
    total_cli = 0

    for d in dados.values():
        if not isinstance(d, dict):
            continue
        try:
            if int(d.get("ano", 0)) != ano_selecionado:
                continue
            mes_num = int(d.get("mes", 0))
        except (TypeError, ValueError):
            continue
        st_atual = str(d.get("status", "")).strip()
        if st_atual not in cont or not (1 <= mes_num <= 12):
            continue
        v = calcular_volume_kg(d.get("comodato", ""))
        cont[st_atual][mes_num] += 1
        vol[st_atual][mes_num] += v
        tot_cli_mes[mes_num] += 1
        tot_vol_mes[mes_num] += v
        total_cli += 1

    st.divider()
    st.markdown(f"### 📊 Consolidado — {titulo} ({ano_selecionado})")

    col_sub, col_filtro_mes = st.columns([3.3, 1.2])
    with col_sub:
        st.caption(f"Ano de referência: **{ano_selecionado}** • Filtre por mês para ver os indicadores superiores, mantendo as tabelas completas abaixo.")
    with col_filtro_mes:
        mes_filtro = st.selectbox(
            "📅 Filtrar por Mês",
            ["Todos (Ano)"] + meses_cols,
            key=f"filtro_mes_consolidado_{tipo_acompanhamento}_{ano_selecionado}"
        )

    st_pago = "Pago"
    st_final = lista_status[-1]
    if mes_filtro == "Todos (Ano)":
        periodo_lbl = f"Ano {ano_selecionado}"
        q_cli = total_cli
        q_vol = sum(tot_vol_mes.values())
        q_pago = sum(vol[st_pago].values()) if st_pago in vol else 0
        q_final = sum(vol[st_final].values())
    else:
        m_idx = meses_cols.index(mes_filtro) + 1
        periodo_lbl = f"{mes_filtro}/{ano_selecionado}"
        q_cli = tot_cli_mes[m_idx]
        q_vol = tot_vol_mes[m_idx]
        q_pago = vol[st_pago][m_idx] if st_pago in vol else 0
        q_final = vol[st_final][m_idx]

    c_k1, c_k2, c_k3, c_k4 = st.columns(4)
    c_k1.metric(f"👥 Clientes ({periodo_lbl})", q_cli)
    c_k2.metric(f"⚖️ Volume Total ({periodo_lbl})", formatar_kg(q_vol))
    c_k3.metric(f"{dict_cores.get(st_pago, '🟢')} Volume Pago ({periodo_lbl})", formatar_kg(q_pago))
    c_k4.metric(f"{dict_cores.get(st_final, '🔴')} Volume {st_final} ({periodo_lbl})", formatar_kg(q_final))

    if total_cli == 0:
        st.info(f"Nenhum registro cadastrado em {titulo} para o ano de {ano_selecionado}.")
        return

    def _fmt_milhar(n):
        return f"{int(n):,}".replace(",", ".")

    aba_vol, aba_cli = st.tabs(["⚖️ Volume (kg) por Status e Mês", "👥 Clientes por Status e Mês"])

    with aba_vol:
        linhas_vol = []
        for st_name in lista_status:
            linha = {"Status": f"{dict_cores.get(st_name, '⚪')} {st_name}"}
            for idx_m, mes_nome in enumerate(meses_cols):
                linha[mes_nome] = _fmt_milhar(vol[st_name][idx_m + 1])
            linha["Total"] = _fmt_milhar(sum(vol[st_name].values()))
            linhas_vol.append(linha)
        linha_tot = {"Status": "Total Geral"}
        for idx_m, mes_nome in enumerate(meses_cols):
            linha_tot[mes_nome] = _fmt_milhar(tot_vol_mes[idx_m + 1])
        linha_tot["Total"] = _fmt_milhar(sum(tot_vol_mes.values()))
        linhas_vol.append(linha_tot)
        st.dataframe(pd.DataFrame(linhas_vol), hide_index=True, use_container_width=True)

    with aba_cli:
        linhas_cli = []
        for st_name in lista_status:
            linha = {"Status": f"{dict_cores.get(st_name, '⚪')} {st_name}"}
            for idx_m, mes_nome in enumerate(meses_cols):
                linha[mes_nome] = cont[st_name][idx_m + 1]
            linha["Total"] = sum(cont[st_name].values())
            linhas_cli.append(linha)
        linha_tot_c = {"Status": "Total Geral"}
        for idx_m, mes_nome in enumerate(meses_cols):
            linha_tot_c[mes_nome] = tot_cli_mes[idx_m + 1]
        linha_tot_c["Total"] = total_cli
        linhas_cli.append(linha_tot_c)
        st.dataframe(pd.DataFrame(linhas_cli), hide_index=True, use_container_width=True)
