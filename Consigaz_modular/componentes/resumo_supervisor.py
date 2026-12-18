"""Resumo por usuário exibido para o supervisor nas abas de acompanhamento."""

import pandas as pd
import streamlit as st

from core.comodato import TIPOS_COMODATO, calcular_volume_kg, formatar_kg
from core.formatacao import formatar_moeda_brl, parse_valor_moeda


# --- CONSOLIDAÇÃO POR USUÁRIO PADRÃO (EXCLUSIVO SUPERVISOR) ---
def renderizar_resumo_supervisor_usuarios(dados, ano_selecionado, tipo_acompanhamento, lista_status, dict_cores, usuarios_exibidos):
    if not usuarios_exibidos:
        return

    st.markdown(f"#### 👥 Acompanhamento por Usuário Padrão ({ano_selecionado})")
    linhas = []
    for u_nome in sorted(usuarios_exibidos):
        regs_u = [
            d for d in dados.values()
            if isinstance(d, dict)
            and str(d.get("usuario", "")).strip() == u_nome
            and int(d.get("ano", 0)) == ano_selecionado
        ]
        linha = {"Usuário Padrão": u_nome}
        for st_name in lista_status:
            cor = dict_cores.get(st_name, "⚪")
            linha[f"{cor} {st_name}"] = sum(1 for r in regs_u if str(r.get("status", "")).strip() == st_name)
        linha["Total Registros"] = len(regs_u)

        if tipo_acompanhamento == "venda":
            val_prop_tot = 0.0
            val_prop_exec = 0.0
            val_com_tot = 0.0
            for r in regs_u:
                v_num = parse_valor_moeda(r.get("valor_proposta", "")) or 0.0
                val_prop_tot += v_num
                if str(r.get("status", "")).strip().lower() == "instalação / serviço executado":
                    val_prop_exec += v_num
                    com_sel = str(r.get("comissao", "") or "").strip()
                    if com_sel == "20%":
                        val_com_tot += v_num * 0.20
                    elif com_sel == "10%":
                        val_com_tot += v_num * 0.10
            linha["Propostas (Total)"] = formatar_moeda_brl(val_prop_tot)
            linha["Propostas Executadas"] = formatar_moeda_brl(val_prop_exec)
            linha["Comissões Executadas"] = formatar_moeda_brl(val_com_tot)
        elif tipo_acompanhamento in TIPOS_COMODATO:
            vol_user = sum(calcular_volume_kg(r.get("comodato", "")) for r in regs_u)
            linha["Volume Total (kg)"] = formatar_kg(vol_user)

        linhas.append(linha)

    if linhas:
        st.dataframe(pd.DataFrame(linhas), hide_index=True, use_container_width=True)
