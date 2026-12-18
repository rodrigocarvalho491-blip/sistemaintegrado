"""Painel Kanban das abas Status de Contratos, Status de Vendas e Indicação de Prospects."""

import json
import streamlit as st
import uuid

from componentes.consolidado_contratos import renderizar_consolidado_contratos_vigencia
from componentes.consolidado_prospects import renderizar_consolidado_prospects
from componentes.consolidado_vendas import renderizar_consolidado_vendas_comissao
from componentes.kanban_html import renderizar_kanban_interativo_html
from componentes.resumo_supervisor import renderizar_resumo_supervisor_usuarios
from core.db import apagar_acompanhamento, carregar_acompanhamento, carregar_acompanhamento_usuarios, carregar_banco_usuarios, salvar_acompanhamento
from core.formatacao import formatar_valor_proposta
from core.tema import renderizar_legenda_status


# --- GERENCIADOR DO PAINEL KANBAN (CONTRATOS, VENDAS E PROSPECTS) COM ESTILO VISUAL ---
def renderizar_painel_acompanhamento(tipo_acompanhamento, lista_status, dict_cores):
    usuario = st.session_state.usuario_atual
    is_supervisor = bool(st.session_state.get("e_supervisor", False))

    if is_supervisor:
        banco_users_ac = carregar_banco_usuarios()
        usuarios_padrao = sorted([
            u for u, info in banco_users_ac.items()
            if str(info.get("nivel_acesso", "convencional")).strip().lower() == "convencional"
        ])
        dados_todos_padrao = carregar_acompanhamento_usuarios(usuarios_padrao, tipo_acompanhamento)
    else:
        usuarios_padrao = [usuario]
        dados_todos_padrao = carregar_acompanhamento(usuario, tipo_acompanhamento)

    meses_nomes = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    anos_lista = [2024, 2025, 2026, 2027, 2028, 2029, 2030]
    is_contrato = (tipo_acompanhamento == "contrato")
    is_prospect = (tipo_acompanhamento == "prospect")

    key_edit_id = f"edit_id_{tipo_acompanhamento}"
    key_pending_id = f"pending_select_id_{tipo_acompanhamento}"
    key_last_bridge_ts = f"last_bridge_ts_{tipo_acompanhamento}"
    key_bridge_input = f"kb_bridge_input_{tipo_acompanhamento}"
    key_add_reset = f"add_reset_{tipo_acompanhamento}"

    if key_edit_id not in st.session_state:
        st.session_state[key_edit_id] = None
    if key_pending_id not in st.session_state:
        st.session_state[key_pending_id] = None
    if key_last_bridge_ts not in st.session_state:
        st.session_state[key_last_bridge_ts] = 0
    if key_add_reset not in st.session_state:
        st.session_state[key_add_reset] = 0

    st.markdown(
        f"""
        <style>
        div[data-testid="stTextInput"]:has(input[aria-label="kb_bridge_{tipo_acompanhamento}"]) {{
            position: fixed;
            left: -9999px;
            top: -9999px;
            width: 1px;
            height: 1px;
            opacity: 0;
            pointer-events: none;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
    bridge_raw = st.text_input(
        f"kb_bridge_{tipo_acompanhamento}",
        key=key_bridge_input,
        label_visibility="collapsed"
    )

    if bridge_raw:
        try:
            evt = json.loads(bridge_raw)
            evt_ts = evt.get("ts", 0)
            if evt_ts and evt_ts != st.session_state[key_last_bridge_ts]:
                st.session_state[key_last_bridge_ts] = evt_ts
                action = evt.get("action")
                target_id = evt.get("id")

                if action == "move" and target_id in dados_todos_padrao:
                    novo_mes = int(evt.get("mes", dados_todos_padrao[target_id]["mes"]))
                    reg_atual = dados_todos_padrao[target_id]
                    if int(reg_atual["mes"]) != novo_mes:
                        ok_move = salvar_acompanhamento(
                            target_id,
                            reg_atual.get("usuario", usuario),
                            tipo_acompanhamento,
                            reg_atual["codigo_cliente"],
                            reg_atual.get("nome_cliente", ""),
                            reg_atual["status"],
                            int(reg_atual["ano"]),
                            novo_mes,
                            reg_atual.get("observacoes", ""),
                            reg_atual.get("vigencia", ""),
                            reg_atual.get("valor_proposta", ""),
                            reg_atual.get("comissao", ""),
                            reg_atual.get("cidade", "")
                        )
                        if ok_move:
                            if st.session_state[key_edit_id] == target_id:
                                st.session_state[f"ed_ms_{tipo_acompanhamento}_{target_id}"] = meses_nomes[novo_mes - 1]
                            st.rerun()

                elif action == "change_status" and target_id in dados_todos_padrao:
                    novo_status = evt.get("status")
                    reg_atual = dados_todos_padrao[target_id]
                    if novo_status in lista_status and reg_atual.get("status") != novo_status:
                        ok_status = salvar_acompanhamento(
                            target_id,
                            reg_atual.get("usuario", usuario),
                            tipo_acompanhamento,
                            reg_atual["codigo_cliente"],
                            reg_atual.get("nome_cliente", ""),
                            novo_status,
                            int(reg_atual["ano"]),
                            int(reg_atual["mes"]),
                            reg_atual.get("observacoes", ""),
                            reg_atual.get("vigencia", ""),
                            reg_atual.get("valor_proposta", ""),
                            reg_atual.get("comissao", ""),
                            reg_atual.get("cidade", "")
                        )
                        if ok_status:
                            if st.session_state[key_edit_id] == target_id:
                                st.session_state[f"ed_st_{tipo_acompanhamento}_{target_id}"] = novo_status
                            st.rerun()

                elif action == "select" and target_id in dados_todos_padrao:
                    curr_edit = st.session_state[key_edit_id]
                    if curr_edit is None or curr_edit == target_id or curr_edit not in dados_todos_padrao:
                        st.session_state[key_edit_id] = target_id
                        st.session_state[key_pending_id] = None
                        st.rerun()
                    else:
                        d_curr = dados_todos_padrao[curr_edit]
                        val_cod = st.session_state.get(f"ed_cod_{tipo_acompanhamento}_{curr_edit}", d_curr["codigo_cliente"])
                        val_nom = st.session_state.get(f"ed_nom_{tipo_acompanhamento}_{curr_edit}", d_curr.get("nome_cliente", ""))
                        val_cid = st.session_state.get(f"ed_cid_{tipo_acompanhamento}_{curr_edit}", d_curr.get("cidade", "") or "")
                        val_st = st.session_state.get(f"ed_st_{tipo_acompanhamento}_{curr_edit}", d_curr["status"])
                        val_ano = st.session_state.get(f"ed_ano_{tipo_acompanhamento}_{curr_edit}", int(d_curr["ano"]))
                        idx_ms_orig = int(d_curr["mes"]) - 1 if 1 <= int(d_curr["mes"]) <= 12 else 0
                        val_ms = st.session_state.get(f"ed_ms_{tipo_acompanhamento}_{curr_edit}", meses_nomes[idx_ms_orig])
                        val_obs = st.session_state.get(f"ed_obs_{tipo_acompanhamento}_{curr_edit}", d_curr.get("observacoes", ""))
                        val_vig = st.session_state.get(f"ed_vig_{tipo_acompanhamento}_{curr_edit}", d_curr.get("vigencia", "") or "")
                        val_prop = st.session_state.get(f"ed_val_prop_{tipo_acompanhamento}_{curr_edit}", d_curr.get("valor_proposta", "") or "")
                        val_com = st.session_state.get(f"ed_comissao_{tipo_acompanhamento}_{curr_edit}", d_curr.get("comissao", "") or "") or ""

                        vig_alterada = is_contrato and (str(val_vig).strip() != str(d_curr.get("vigencia", "") or "").strip())
                        cid_alterada = is_prospect and (str(val_cid).strip() != str(d_curr.get("cidade", "") or "").strip())
                        prop_alterada = (not is_contrato and not is_prospect) and (str(val_prop).strip() != str(d_curr.get("valor_proposta", "") or "").strip())
                        com_alterada = (not is_contrato and not is_prospect) and (str(val_com).strip() != str(d_curr.get("comissao", "") or "").strip())

                        houve_alteracao = (
                            str(val_cod).strip() != str(d_curr["codigo_cliente"]).strip()
                            or str(val_nom).strip() != str(d_curr.get("nome_cliente", "")).strip()
                            or str(val_st) != str(d_curr["status"])
                            or int(val_ano) != int(d_curr["ano"])
                            or (meses_nomes.index(val_ms) + 1) != int(d_curr["mes"])
                            or str(val_obs).strip() != str(d_curr.get("observacoes", "")).strip()
                            or vig_alterada
                            or cid_alterada
                            or prop_alterada
                            or com_alterada
                        )

                        if houve_alteracao:
                            st.session_state[key_pending_id] = target_id
                            st.rerun()
                        else:
                            st.session_state[key_edit_id] = target_id
                            st.session_state[key_pending_id] = None
                            st.rerun()
        except Exception:
            pass

    col_menu_ac, col_conteudo_ac = st.columns([1, 4.3])
    
    with col_menu_ac:
        st.markdown("### 📌 Filtros")
        if is_supervisor:
            usuarios_selecionados = st.multiselect(
                "👥 Filtrar Usuários Padrão",
                options=usuarios_padrao,
                default=[],
                placeholder="Todos os usuários padrão",
                key=f"filtro_usuarios_padrao_{tipo_acompanhamento}"
            )
            if usuarios_selecionados:
                usuarios_ativos_set = set(usuarios_selecionados)
                dados = {k: v for k, v in dados_todos_padrao.items() if v.get("usuario") in usuarios_ativos_set}
                usuarios_exibidos = sorted(list(usuarios_ativos_set))
                st.caption(f"🔎 Acompanhando **{len(usuarios_exibidos)}** de **{len(usuarios_padrao)}** usuário(s) padrão.")
            else:
                dados = dados_todos_padrao
                usuarios_exibidos = usuarios_padrao
                st.caption(f"👥 Exibindo todos os usuários padrão (**{len(usuarios_padrao)}**).")
        else:
            usuarios_selecionados = []
            usuarios_exibidos = [usuario]
            dados = dados_todos_padrao

        ano_selecionado = st.selectbox("📅 Selecione o Ano", anos_lista, index=2, key=f"ano_sel_{tipo_acompanhamento}")
        filtro_status = st.selectbox("🏷️ Filtrar por Status", ["Todos"] + lista_status, key=f"filtro_st_{tipo_acompanhamento}")
        
        st.divider()
        st.markdown("### 🚦 Legenda de Status")
        renderizar_legenda_status(lista_status, dict_cores)

    with col_conteudo_ac:
        if is_supervisor and not usuarios_padrao:
            st.info("ℹ️ Nenhum usuário padrão (convencional) cadastrado no sistema para acompanhamento.")

        id_editando = st.session_state[key_edit_id]
        pending_id = st.session_state[key_pending_id]

        if id_editando and id_editando in dados:
            d_edit = dados[id_editando]

            if pending_id and pending_id in dados and pending_id != id_editando:
                d_prox = dados[pending_id]
                entidade_lbl = "prospect" if is_prospect else "cliente"
                st.warning(
                    f"⚠️ **Alterações não salvas!** Você modificou os dados do {entidade_lbl} **{d_edit['codigo_cliente']} - {d_edit.get('nome_cliente', '')}**. "
                    f"Deseja salvar as alterações antes de abrir o {entidade_lbl} **{d_prox['codigo_cliente']} - {d_prox.get('nome_cliente', '')}**?"
                )
                col_av1, col_av2, col_av3, _ = st.columns([2.3, 2.3, 2.3, 3.1])
                if col_av1.button("💾 Salvar e Trocar", type="primary", use_container_width=True, key=f"av_salv_{tipo_acompanhamento}"):
                    ed_cod_cur = st.session_state.get(f"ed_cod_{tipo_acompanhamento}_{id_editando}", d_edit["codigo_cliente"])
                    ed_nom_cur = st.session_state.get(f"ed_nom_{tipo_acompanhamento}_{id_editando}", d_edit.get("nome_cliente", ""))
                    ed_cid_cur = st.session_state.get(f"ed_cid_{tipo_acompanhamento}_{id_editando}", d_edit.get("cidade", "") or "") if is_prospect else ""
                    ed_st_cur = st.session_state.get(f"ed_st_{tipo_acompanhamento}_{id_editando}", d_edit["status"])
                    ed_ano_cur = st.session_state.get(f"ed_ano_{tipo_acompanhamento}_{id_editando}", int(d_edit["ano"]))
                    idx_ms_cur = int(d_edit["mes"]) - 1 if 1 <= int(d_edit["mes"]) <= 12 else 0
                    ed_ms_cur = st.session_state.get(f"ed_ms_{tipo_acompanhamento}_{id_editando}", meses_nomes[idx_ms_cur])
                    ed_obs_cur = st.session_state.get(f"ed_obs_{tipo_acompanhamento}_{id_editando}", d_edit.get("observacoes", ""))
                    ed_vig_cur = st.session_state.get(f"ed_vig_{tipo_acompanhamento}_{id_editando}", d_edit.get("vigencia", "") or "") if is_contrato else ""
                    ed_val_cur = formatar_valor_proposta(st.session_state.get(f"ed_val_prop_{tipo_acompanhamento}_{id_editando}", d_edit.get("valor_proposta", "") or "")) if (not is_contrato and not is_prospect) else ""
                    ed_com_cur = (st.session_state.get(f"ed_comissao_{tipo_acompanhamento}_{id_editando}", d_edit.get("comissao", "") or "") or "") if (not is_contrato and not is_prospect) else ""

                    if salvar_acompanhamento(
                        id_editando,
                        d_edit.get("usuario", usuario),
                        tipo_acompanhamento,
                        str(ed_cod_cur).strip(),
                        str(ed_nom_cur).strip(),
                        ed_st_cur,
                        int(ed_ano_cur),
                        meses_nomes.index(ed_ms_cur) + 1,
                        str(ed_obs_cur),
                        str(ed_vig_cur).strip(),
                        ed_val_cur,
                        str(ed_com_cur).strip(),
                        str(ed_cid_cur).strip()
                    ):
                        st.session_state[key_edit_id] = pending_id
                        st.session_state[key_pending_id] = None
                        st.rerun()

                if col_av2.button("🗑️ Descartar e Trocar", use_container_width=True, key=f"av_desc_{tipo_acompanhamento}"):
                    for k_pfx in ["ed_cod", "ed_nom", "ed_cid", "ed_st", "ed_ano", "ed_ms", "ed_vig", "ed_val_prop", "ed_comissao", "ed_obs"]:
                        st.session_state.pop(f"{k_pfx}_{tipo_acompanhamento}_{id_editando}", None)
                    st.session_state[key_edit_id] = pending_id
                    st.session_state[key_pending_id] = None
                    st.rerun()

                if col_av3.button("↩️ Continuar Editando", use_container_width=True, key=f"av_cont_{tipo_acompanhamento}"):
                    st.session_state[key_pending_id] = None
                    st.rerun()

            st.markdown("### ✏️ Edição de Prospect" if is_prospect else "### ✏️ Edição de Cliente")
            if is_supervisor:
                st.caption(f"👤 Usuário Padrão Responsável: **{d_edit.get('usuario', '')}**")
            with st.container(border=True):
                anos_ed_opcoes = sorted(list(set(anos_lista + [int(d_edit['ano'])])))
                idx_ano_ed = anos_ed_opcoes.index(int(d_edit['ano']))
                idx_ms = int(d_edit['mes']) - 1 if 1 <= int(d_edit['mes']) <= 12 else 0
                idx_st = lista_status.index(d_edit['status']) if d_edit['status'] in lista_status else 0

                if is_prospect:
                    c1, c2, c3, c4 = st.columns([2, 2.5, 3, 2.5])
                    with c1:
                        ed_cod = st.text_input("Nº do Prospect", value=d_edit['codigo_cliente'], key=f"ed_cod_{tipo_acompanhamento}_{id_editando}")
                    with c2:
                        ed_cid = st.text_input("Cidade", value=d_edit.get('cidade', '') or '', key=f"ed_cid_{tipo_acompanhamento}_{id_editando}")
                    with c3:
                        ed_nome = st.text_input("Nome", value=d_edit.get('nome_cliente', ''), key=f"ed_nom_{tipo_acompanhamento}_{id_editando}")
                    with c4:
                        ed_status = st.selectbox("Status", lista_status, index=idx_st, key=f"ed_st_{tipo_acompanhamento}_{id_editando}")

                    c5, c6, c7 = st.columns([1.8, 2.0, 6.2])
                    with c5:
                        ed_ano = st.selectbox("Ano", anos_ed_opcoes, index=idx_ano_ed, key=f"ed_ano_{tipo_acompanhamento}_{id_editando}")
                    with c6:
                        ed_mes = st.selectbox("Mês", meses_nomes, index=idx_ms, key=f"ed_ms_{tipo_acompanhamento}_{id_editando}")
                    with c7:
                        ed_obs = st.text_input("Obs.:", value=d_edit.get('observacoes', ''), key=f"ed_obs_{tipo_acompanhamento}_{id_editando}")
                    ed_vig = ""
                    ed_val_prop = ""
                    ed_comissao = ""
                elif is_contrato:
                    c1, c2, c3 = st.columns([2, 3, 3])
                    with c1:
                        ed_cod = st.text_input("Código do Cliente", value=d_edit['codigo_cliente'], key=f"ed_cod_{tipo_acompanhamento}_{id_editando}")
                    with c2:
                        ed_nome = st.text_input("Nome do Cliente", value=d_edit.get('nome_cliente', ''), key=f"ed_nom_{tipo_acompanhamento}_{id_editando}")
                    with c3: 
                        ed_status = st.selectbox("Status", lista_status, index=idx_st, key=f"ed_st_{tipo_acompanhamento}_{id_editando}")

                    c4, c5, c6, c7 = st.columns([1.6, 1.8, 2.2, 3.4])
                    with c4:
                        ed_ano = st.selectbox("Ano", anos_ed_opcoes, index=idx_ano_ed, key=f"ed_ano_{tipo_acompanhamento}_{id_editando}")
                    with c5:
                        ed_mes = st.selectbox("Mês de Alocação", meses_nomes, index=idx_ms, key=f"ed_ms_{tipo_acompanhamento}_{id_editando}")
                    with c6:
                        ed_vig = st.text_input("Vigência", value=d_edit.get('vigencia', '') or '', placeholder="Ex: 60 meses", key=f"ed_vig_{tipo_acompanhamento}_{id_editando}")
                    with c7:
                        ed_obs = st.text_input("Observações", value=d_edit.get('observacoes', ''), key=f"ed_obs_{tipo_acompanhamento}_{id_editando}")
                    ed_cid = ""
                    ed_val_prop = ""
                    ed_comissao = ""
                else:
                    c1, c2, c3 = st.columns([2, 3, 3])
                    with c1:
                        ed_cod = st.text_input("Código do Cliente", value=d_edit['codigo_cliente'], key=f"ed_cod_{tipo_acompanhamento}_{id_editando}")
                    with c2:
                        ed_nome = st.text_input("Nome do Cliente", value=d_edit.get('nome_cliente', ''), key=f"ed_nom_{tipo_acompanhamento}_{id_editando}")
                    with c3: 
                        ed_status = st.selectbox("Status", lista_status, index=idx_st, key=f"ed_st_{tipo_acompanhamento}_{id_editando}")

                    c4, c5, c6, c7 = st.columns([1.5, 1.8, 2.5, 2.2])
                    with c4:
                        ed_ano = st.selectbox("Ano", anos_ed_opcoes, index=idx_ano_ed, key=f"ed_ano_{tipo_acompanhamento}_{id_editando}")
                    with c5: 
                        ed_mes = st.selectbox("Mês de Alocação", meses_nomes, index=idx_ms, key=f"ed_ms_{tipo_acompanhamento}_{id_editando}")
                    with c6:
                        ed_val_prop = st.text_input("Valor da Proposta (R$)", value=d_edit.get('valor_proposta', '') or '', placeholder="Ex: R$ 15.000,00", key=f"ed_val_prop_{tipo_acompanhamento}_{id_editando}")
                    with c7:
                        com_atual = str(d_edit.get('comissao', '') or '').strip()
                        opcoes_com = ["20%", "10%"]
                        idx_com = opcoes_com.index(com_atual) if com_atual in opcoes_com else None
                        ed_comissao = st.radio("Comissão", opcoes_com, index=idx_com, horizontal=True, key=f"ed_comissao_{tipo_acompanhamento}_{id_editando}")
                    ed_obs = st.text_input("Observações", value=d_edit.get('observacoes', ''), key=f"ed_obs_{tipo_acompanhamento}_{id_editando}")
                    ed_cid = ""
                    ed_vig = ""
                
                b1, b2, b3, _ = st.columns([2, 2, 2, 4])
                if b1.button("💾 Salvar Alterações", type="primary", use_container_width=True, key=f"ed_salv_{tipo_acompanhamento}"):
                    val_prop_salv = formatar_valor_proposta(ed_val_prop) if (not is_contrato and not is_prospect) else ""
                    com_salv = (ed_comissao or "").strip() if (not is_contrato and not is_prospect) else ""
                    if salvar_acompanhamento(
                        id_editando,
                        d_edit.get("usuario", usuario),
                        tipo_acompanhamento,
                        ed_cod.strip(),
                        ed_nome.strip(),
                        ed_status,
                        int(ed_ano),
                        meses_nomes.index(ed_mes) + 1,
                        ed_obs,
                        ed_vig.strip() if is_contrato else "",
                        val_prop_salv,
                        com_salv,
                        ed_cid.strip() if is_prospect else ""
                    ):
                        st.session_state[key_edit_id] = None
                        st.session_state[key_pending_id] = None
                        st.rerun()
                if b2.button("❌ Cancelar", use_container_width=True, key=f"ed_canc_{tipo_acompanhamento}"):
                    for k_pfx in ["ed_cod", "ed_nom", "ed_cid", "ed_st", "ed_ano", "ed_ms", "ed_vig", "ed_val_prop", "ed_comissao", "ed_obs"]:
                        st.session_state.pop(f"{k_pfx}_{tipo_acompanhamento}_{id_editando}", None)
                    st.session_state[key_edit_id] = None
                    st.session_state[key_pending_id] = None
                    st.rerun()
                del_label = "🗑️ Excluir Prospect" if is_prospect else "🗑️ Excluir Cliente"
                if b3.button(del_label, use_container_width=True, key=f"ed_del_{tipo_acompanhamento}"):
                    apagar_acompanhamento(id_editando)
                    st.session_state[key_edit_id] = None
                    st.session_state[key_pending_id] = None
                    st.rerun()
            st.divider()

        arc = st.session_state[key_add_reset]
        expander_label = "➕ Adicionar Novo Prospect" if is_prospect else "➕ Adicionar Novo Cliente"
        with st.expander(expander_label, expanded=False):
            if is_supervisor:
                if usuarios_padrao:
                    default_u_idx = 0
                    if len(usuarios_selecionados) == 1 and usuarios_selecionados[0] in usuarios_padrao:
                        default_u_idx = usuarios_padrao.index(usuarios_selecionados[0])
                    usuario_destino_novo = st.selectbox(
                        "👤 Usuário Padrão Responsável",
                        usuarios_padrao,
                        index=default_u_idx,
                        key=f"n_usr_dest_{tipo_acompanhamento}_{arc}"
                    )
                else:
                    usuario_destino_novo = ""
                    st.warning("⚠️ Cadastre ao menos um usuário padrão no Painel Admin para vincular novos registros.")
            else:
                usuario_destino_novo = usuario

            if is_prospect:
                c_cod, c_cid, c_nom, c_st = st.columns([2, 2.5, 3, 2.5])
                with c_cod: novo_cod = st.text_input("Nº do Prospect", key=f"n_cod_{tipo_acompanhamento}_{arc}")
                with c_cid: novo_cid = st.text_input("Cidade", key=f"n_cid_{tipo_acompanhamento}_{arc}")
                with c_nom: novo_nome = st.text_input("Nome", key=f"n_nom_{tipo_acompanhamento}_{arc}")
                with c_st: novo_st = st.selectbox("Status", lista_status, key=f"n_st_{tipo_acompanhamento}_{arc}")

                c_ano, c_mes, c_obs, c_btn = st.columns([1.6, 1.8, 5.2, 1.4])
                with c_ano:
                    idx_ano_novo = anos_lista.index(ano_selecionado) if ano_selecionado in anos_lista else 2
                    novo_ano = st.selectbox("Ano", anos_lista, index=idx_ano_novo, key=f"n_ano_{tipo_acompanhamento}_{arc}")
                with c_mes:
                    novo_ms = st.selectbox("Mês", meses_nomes, key=f"n_ms_{tipo_acompanhamento}_{arc}")
                with c_obs:
                    novo_obs = st.text_input("Obs.:", placeholder="Detalhes ou anotações...", key=f"n_obs_{tipo_acompanhamento}_{arc}")
                with c_btn:
                    st.write(""); st.write("")
                    if st.button("Adicionar", key=f"btn_add_{tipo_acompanhamento}_{arc}", type="primary", use_container_width=True):
                        if not usuario_destino_novo:
                            st.warning("⚠️ Selecione um usuário padrão responsável.")
                        elif novo_cod.strip() and novo_nome.strip():
                            novo_id = str(uuid.uuid4())
                            if salvar_acompanhamento(novo_id, usuario_destino_novo, tipo_acompanhamento, novo_cod.strip(), novo_nome.strip(), novo_st, int(novo_ano), meses_nomes.index(novo_ms) + 1, novo_obs.strip(), "", "", "", novo_cid.strip()):
                                st.session_state[key_add_reset] += 1
                                st.rerun()
                        else:
                            st.warning("⚠️ Informe o Nº do Prospect e o Nome.")
            elif is_contrato:
                c_cod, c_nom, c_st, c_mes = st.columns([2, 3, 3, 2])
                with c_cod: novo_cod = st.text_input("Código", key=f"n_cod_{tipo_acompanhamento}_{arc}")
                with c_nom: novo_nome = st.text_input("Nome do Cliente", key=f"n_nom_{tipo_acompanhamento}_{arc}")
                with c_st: novo_st = st.selectbox("Status Inicial", lista_status, key=f"n_st_{tipo_acompanhamento}_{arc}")
                with c_mes: novo_ms = st.selectbox("Mês de Alocação", meses_nomes, key=f"n_ms_{tipo_acompanhamento}_{arc}")

                c_vig, c_obs, c_btn = st.columns([2, 4, 1.2])
                with c_vig: novo_vig = st.text_input("Vigência", placeholder="Ex: 60 meses", key=f"n_vig_{tipo_acompanhamento}_{arc}")
                with c_obs: novo_obs = st.text_input("Observações", placeholder="Detalhes ou anotações...", key=f"n_obs_{tipo_acompanhamento}_{arc}")
                with c_btn:
                    st.write(""); st.write("")
                    if st.button("Adicionar", key=f"btn_add_{tipo_acompanhamento}_{arc}", type="primary", use_container_width=True):
                        if not usuario_destino_novo:
                            st.warning("⚠️ Selecione um usuário padrão responsável.")
                        elif novo_cod.strip() and novo_nome.strip():
                            novo_id = str(uuid.uuid4())
                            if salvar_acompanhamento(novo_id, usuario_destino_novo, tipo_acompanhamento, novo_cod.strip(), novo_nome.strip(), novo_st, ano_selecionado, meses_nomes.index(novo_ms) + 1, novo_obs.strip(), novo_vig.strip(), "", "", ""):
                                st.session_state[key_add_reset] += 1
                                st.rerun()
                        else:
                            st.warning("⚠️ Informe o código e o nome do cliente.")
            else:
                c_cod, c_nom, c_st, c_mes = st.columns([2, 3, 3, 2])
                with c_cod: novo_cod = st.text_input("Código", key=f"n_cod_{tipo_acompanhamento}_{arc}")
                with c_nom: novo_nome = st.text_input("Nome do Cliente", key=f"n_nom_{tipo_acompanhamento}_{arc}")
                with c_st: novo_st = st.selectbox("Status Inicial", lista_status, key=f"n_st_{tipo_acompanhamento}_{arc}")
                with c_mes: novo_ms = st.selectbox("Mês de Alocação", meses_nomes, key=f"n_ms_{tipo_acompanhamento}_{arc}")

                c_val, c_com, c_obs, c_btn = st.columns([2.2, 2.0, 3.3, 1.3])
                with c_val: novo_val_prop = st.text_input("Valor da Proposta (R$)", placeholder="Ex: R$ 15.000,00", key=f"n_val_prop_{tipo_acompanhamento}_{arc}")
                with c_com: novo_comissao = st.radio("Comissão", ["20%", "10%"], horizontal=True, index=None, key=f"n_comissao_{tipo_acompanhamento}_{arc}")
                with c_obs: novo_obs = st.text_input("Observações", placeholder="Detalhes ou anotações...", key=f"n_obs_{tipo_acompanhamento}_{arc}")
                with c_btn:
                    st.write(""); st.write("")
                    if st.button("Adicionar", key=f"btn_add_{tipo_acompanhamento}_{arc}", type="primary", use_container_width=True):
                        if not usuario_destino_novo:
                            st.warning("⚠️ Selecione um usuário padrão responsável.")
                        elif novo_cod.strip() and novo_nome.strip():
                            novo_id = str(uuid.uuid4())
                            val_prop_fmt = formatar_valor_proposta(novo_val_prop)
                            com_fmt = (novo_comissao or "").strip()
                            if salvar_acompanhamento(novo_id, usuario_destino_novo, tipo_acompanhamento, novo_cod.strip(), novo_nome.strip(), novo_st, ano_selecionado, meses_nomes.index(novo_ms) + 1, novo_obs.strip(), "", val_prop_fmt, com_fmt, ""):
                                st.session_state[key_add_reset] += 1
                                st.rerun()
                        else:
                            st.warning("⚠️ Informe o código e o nome do cliente.")

        st.divider()
        st.caption("💡 Clique em um cartão para editar seus dados, clique com o botão direito para alterar o status rapidamente ou arraste-o para outra coluna para alterar o mês de alocação.")

        ordem_status = {st_nome: idx for idx, st_nome in enumerate(lista_status)}
        cards_por_mes = {m: [] for m in range(1, 13)}
        for id_reg, d in dados.items():
            if not isinstance(d, dict):
                continue
            if int(d.get('ano', 0)) == ano_selecionado and 1 <= int(d.get('mes', 0)) <= 12:
                st_atual = d.get('status', '')
                if filtro_status != "Todos" and st_atual != filtro_status:
                    continue
                cards_por_mes[int(d['mes'])].append({
                    "id": id_reg,
                    "status": st_atual,
                    "ordem_status": ordem_status.get(st_atual, len(lista_status)),
                    "cor": dict_cores.get(st_atual, "⚪"),
                    "codigo": d.get('codigo_cliente', ''),
                    "nome": d.get('nome_cliente', ''),
                    "usuario": str(d.get('usuario', '') or '').strip() if is_supervisor else "",
                    "cidade": d.get('cidade', '') or '',
                    "vigencia": d.get('vigencia', '') or '',
                    "valor_proposta": formatar_valor_proposta(d.get('valor_proposta', '') or ''),
                    "comissao": str(d.get('comissao', '') or '').strip()
                })

        for m in range(1, 13):
            cards_por_mes[m].sort(
                key=lambda item: (
                    item["ordem_status"],
                    str(item.get("codigo", "")).strip().lower(),
                    str(item.get("nome", "")).strip().lower(),
                )
            )

        renderizar_kanban_interativo_html(
            tipo_acompanhamento=tipo_acompanhamento,
            cards_por_mes=cards_por_mes,
            meses_nomes=meses_nomes,
            id_editando=id_editando,
            pending_target_id=pending_id,
            lista_status=lista_status,
            dict_cores=dict_cores
        )

        if is_contrato:
            renderizar_consolidado_contratos_vigencia(dados, ano_selecionado)
        elif is_prospect:
            renderizar_consolidado_prospects(dados, ano_selecionado, lista_status, dict_cores)
        else:
            renderizar_consolidado_vendas_comissao(dados, ano_selecionado)

        if is_supervisor and usuarios_exibidos:
            renderizar_resumo_supervisor_usuarios(
                dados=dados,
                ano_selecionado=ano_selecionado,
                tipo_acompanhamento=tipo_acompanhamento,
                lista_status=lista_status,
                dict_cores=dict_cores,
                usuarios_exibidos=usuarios_exibidos
            )
