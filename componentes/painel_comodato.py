"""Painel Kanban das abas Reativação de Clientes e Consumo Extra (comodato x quantidade = volume em kg)."""

import json
import streamlit as st
import uuid

from componentes.consolidado_comodato import renderizar_consolidado_comodato
from componentes.kanban_html import renderizar_kanban_interativo_html
from componentes.resumo_supervisor import renderizar_resumo_supervisor_usuarios
from core.comodato import CATALOGO_COMODATO, calcular_volume_kg, formatar_kg, parse_comodato, resumo_comodato, serializar_comodato
from core.db import apagar_acompanhamento, carregar_acompanhamento, carregar_acompanhamento_usuarios, carregar_banco_usuarios, salvar_acompanhamento
from core.observacoes import formatar_ci
from core.tema import renderizar_legenda_status


# --- WIDGET DE COMODATO (SELEÇÃO DE CILINDROS/TANQUES + QUANTIDADE = VOLUME EM KG) ---
def _comodato_do_estado(chave_base, padrao_str=""):
    """Lê do session_state o comodato que está sendo editado na tela (ou o valor salvo, se o widget ainda não existe)."""
    padrao_qtds = dict(parse_comodato(padrao_str))
    itens = []
    for modelo in CATALOGO_COMODATO:
        try:
            q = int(st.session_state.get(f"{chave_base}_qtd_{modelo}", padrao_qtds.get(modelo, 0)) or 0)
        except (TypeError, ValueError):
            q = 0
        if q > 0:
            itens.append((modelo, q))
    return serializar_comodato(itens)


def _widget_comodato(chave_base, rotulo, padrao_str="", mostrar_volume=True):
    """Lista fixa de cilindros/tanques com a quantidade de cada um (0 = não se aplica).
    Retorna (texto_serializado, volume_kg)."""
    padrao_qtds = dict(parse_comodato(padrao_str))
    modelos = list(CATALOGO_COMODATO.keys())
    st.markdown(f"**{rotulo}**")
    st.caption("Informe a quantidade de cada cilindro/tanque (deixe 0 nos que não se aplicam). Volume = quantidade × kg de cada item.")
    itens = []
    for ini_linha in range(0, len(modelos), 4):
        cols_q = st.columns(4)
        for col_q, modelo in zip(cols_q, modelos[ini_linha:ini_linha + 4]):
            with col_q:
                qtd = st.number_input(
                    f"{modelo} · {formatar_kg(CATALOGO_COMODATO[modelo])}",
                    min_value=0, value=int(padrao_qtds.get(modelo, 0)), step=1,
                    key=f"{chave_base}_qtd_{modelo}"
                )
            if int(qtd) > 0:
                itens.append((modelo, int(qtd)))
    com_str = serializar_comodato(itens)
    volume = calcular_volume_kg(com_str)
    if mostrar_volume:
        if itens:
            st.success(f"⚖️ **Volume total: {formatar_kg(volume)}**  •  {resumo_comodato(com_str)}")
        else:
            st.caption("⚖️ Volume total: 0 kg — informe a quantidade de ao menos um item.")
    else:
        st.caption("⚖️ O volume total (kg) é calculado automaticamente ao adicionar e aparece no cartão.")
    return com_str, volume


def _limpar_estado_edicao_comodato(tipo_acompanhamento, id_reg):
    for k_pfx in ["ed_cod", "ed_nom", "ed_st", "ed_ano", "ed_ms"]:
        st.session_state.pop(f"{k_pfx}_{tipo_acompanhamento}_{id_reg}", None)
    base = f"ed_com_{tipo_acompanhamento}_{id_reg}"
    for modelo in CATALOGO_COMODATO:
        st.session_state.pop(f"{base}_qtd_{modelo}", None)


# --- PAINEL KANBAN: REATIVAÇÃO DE CLIENTES E CONSUMO EXTRA ---
def renderizar_painel_comodato(tipo_acompanhamento, lista_status, dict_cores, dict_hex, rotulo_comodato="Comodato", ci_status=None):
    """ci_status: nome do status que pede o Nº da C.I. (ex.: "C.I. Lançada"). None = a aba não usa C.I."""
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

    def _salvar_reg(reg, **ov):
        """Salva um registro existente alterando apenas os campos informados (mantém o comodato)."""
        return salvar_acompanhamento(
            reg["id"],
            reg.get("usuario", usuario),
            tipo_acompanhamento,
            str(ov.get("codigo", reg["codigo_cliente"])).strip(),
            str(ov.get("nome", reg.get("nome_cliente", ""))).strip(),
            ov.get("status", reg["status"]),
            int(ov.get("ano", reg["ano"])),
            int(ov.get("mes", reg["mes"])),
            reg.get("observacoes", ""),
            "", "", "", "",
            comodato=ov.get("comodato", reg.get("comodato", "")),
            ci=ov.get("ci", reg.get("ci", ""))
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
                    reg_atual = dados_todos_padrao[target_id]
                    novo_mes = int(evt.get("mes", reg_atual["mes"]))
                    if int(reg_atual["mes"]) != novo_mes:
                        if _salvar_reg(reg_atual, mes=novo_mes):
                            if st.session_state[key_edit_id] == target_id:
                                st.session_state[f"ed_ms_{tipo_acompanhamento}_{target_id}"] = meses_nomes[novo_mes - 1]
                            st.rerun()

                elif action == "change_status" and target_id in dados_todos_padrao:
                    novo_status = evt.get("status")
                    reg_atual = dados_todos_padrao[target_id]
                    ci_evt = formatar_ci(evt.get("ci", "")) if (ci_status and "ci" in evt) else None
                    mudou_ci = (ci_evt is not None and ci_evt != str(reg_atual.get("ci", "") or ""))
                    if novo_status in lista_status and (reg_atual.get("status") != novo_status or mudou_ci):
                        ov_status = {"status": novo_status}
                        if ci_evt is not None:
                            ov_status["ci"] = ci_evt
                        if _salvar_reg(reg_atual, **ov_status):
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
                        val_st = st.session_state.get(f"ed_st_{tipo_acompanhamento}_{curr_edit}", d_curr["status"])
                        val_ano = st.session_state.get(f"ed_ano_{tipo_acompanhamento}_{curr_edit}", int(d_curr["ano"]))
                        idx_ms_orig = int(d_curr["mes"]) - 1 if 1 <= int(d_curr["mes"]) <= 12 else 0
                        val_ms = st.session_state.get(f"ed_ms_{tipo_acompanhamento}_{curr_edit}", meses_nomes[idx_ms_orig])
                        val_com = _comodato_do_estado(f"ed_com_{tipo_acompanhamento}_{curr_edit}", d_curr.get("comodato", ""))
                        val_ci = formatar_ci(st.session_state.get(f"ed_ci_{tipo_acompanhamento}_{curr_edit}", d_curr.get("ci", "")))

                        houve_alteracao = (
                            str(val_cod).strip() != str(d_curr["codigo_cliente"]).strip()
                            or str(val_nom).strip() != str(d_curr.get("nome_cliente", "")).strip()
                            or str(val_st) != str(d_curr["status"])
                            or int(val_ano) != int(d_curr["ano"])
                            or (meses_nomes.index(val_ms) + 1) != int(d_curr["mes"])
                            or val_com != serializar_comodato(parse_comodato(d_curr.get("comodato", "")))
                            or (bool(ci_status) and val_ci != str(d_curr.get("ci", "") or ""))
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
        renderizar_legenda_status(lista_status, dict_cores, dict_hex)

    with col_conteudo_ac:
        if is_supervisor and not usuarios_padrao:
            st.info("ℹ️ Nenhum usuário padrão (convencional) cadastrado no sistema para acompanhamento.")

        id_editando = st.session_state[key_edit_id]
        pending_id = st.session_state[key_pending_id]

        if id_editando and id_editando in dados:
            d_edit = dados[id_editando]

            if pending_id and pending_id in dados and pending_id != id_editando:
                d_prox = dados[pending_id]
                st.warning(
                    f"⚠️ **Alterações não salvas!** Você modificou os dados do cliente **{d_edit['codigo_cliente']} - {d_edit.get('nome_cliente', '')}**. "
                    f"Deseja salvar as alterações antes de abrir o cliente **{d_prox['codigo_cliente']} - {d_prox.get('nome_cliente', '')}**?"
                )
                col_av1, col_av2, col_av3, _ = st.columns([2.3, 2.3, 2.3, 3.1])
                if col_av1.button("💾 Salvar e Trocar", type="primary", use_container_width=True, key=f"av_salv_{tipo_acompanhamento}"):
                    ed_cod_cur = st.session_state.get(f"ed_cod_{tipo_acompanhamento}_{id_editando}", d_edit["codigo_cliente"])
                    ed_nom_cur = st.session_state.get(f"ed_nom_{tipo_acompanhamento}_{id_editando}", d_edit.get("nome_cliente", ""))
                    ed_st_cur = st.session_state.get(f"ed_st_{tipo_acompanhamento}_{id_editando}", d_edit["status"])
                    ed_ano_cur = st.session_state.get(f"ed_ano_{tipo_acompanhamento}_{id_editando}", int(d_edit["ano"]))
                    idx_ms_cur = int(d_edit["mes"]) - 1 if 1 <= int(d_edit["mes"]) <= 12 else 0
                    ed_ms_cur = st.session_state.get(f"ed_ms_{tipo_acompanhamento}_{id_editando}", meses_nomes[idx_ms_cur])
                    ed_com_cur = _comodato_do_estado(f"ed_com_{tipo_acompanhamento}_{id_editando}", d_edit.get("comodato", ""))
                    ed_ci_cur = formatar_ci(st.session_state.get(f"ed_ci_{tipo_acompanhamento}_{id_editando}", d_edit.get("ci", "")))

                    if not ed_com_cur:
                        st.warning(f"⚠️ Informe a quantidade de ao menos um item de {rotulo_comodato.lower()} antes de salvar.")
                    elif _salvar_reg(
                        d_edit,
                        codigo=ed_cod_cur, nome=ed_nom_cur, status=ed_st_cur,
                        ano=ed_ano_cur, mes=meses_nomes.index(ed_ms_cur) + 1,
                        comodato=ed_com_cur, ci=ed_ci_cur
                    ):
                        st.session_state[key_edit_id] = pending_id
                        st.session_state[key_pending_id] = None
                        st.rerun()

                if col_av2.button("🗑️ Descartar e Trocar", use_container_width=True, key=f"av_desc_{tipo_acompanhamento}"):
                    _limpar_estado_edicao_comodato(tipo_acompanhamento, id_editando)
                    st.session_state[key_edit_id] = pending_id
                    st.session_state[key_pending_id] = None
                    st.rerun()

                if col_av3.button("↩️ Continuar Editando", use_container_width=True, key=f"av_cont_{tipo_acompanhamento}"):
                    st.session_state[key_pending_id] = None
                    st.rerun()

            st.markdown("### ✏️ Edição de Cliente")
            if is_supervisor:
                st.caption(f"👤 Usuário Padrão Responsável: **{d_edit.get('usuario', '')}**")
            with st.container(border=True):
                anos_ed_opcoes = sorted(list(set(anos_lista + [int(d_edit['ano'])])))
                idx_ano_ed = anos_ed_opcoes.index(int(d_edit['ano']))
                idx_ms = int(d_edit['mes']) - 1 if 1 <= int(d_edit['mes']) <= 12 else 0
                idx_st = lista_status.index(d_edit['status']) if d_edit['status'] in lista_status else 0

                c1, c2, c3 = st.columns([2, 3, 3])
                with c1:
                    ed_cod = st.text_input("Código do Cliente", value=d_edit['codigo_cliente'], key=f"ed_cod_{tipo_acompanhamento}_{id_editando}")
                with c2:
                    ed_nome = st.text_input("Nome do Cliente", value=d_edit.get('nome_cliente', ''), key=f"ed_nom_{tipo_acompanhamento}_{id_editando}")
                with c3:
                    ed_status = st.selectbox("Status", lista_status, index=idx_st, key=f"ed_st_{tipo_acompanhamento}_{id_editando}")

                c4, c5, _c6 = st.columns([1.6, 1.8, 5])
                with c4:
                    ed_ano = st.selectbox("Ano", anos_ed_opcoes, index=idx_ano_ed, key=f"ed_ano_{tipo_acompanhamento}_{id_editando}")
                with c5:
                    ed_mes = st.selectbox("Mês", meses_nomes, index=idx_ms, key=f"ed_ms_{tipo_acompanhamento}_{id_editando}")
                ed_ci = d_edit.get("ci", "")
                if ci_status and ed_status == ci_status:
                    with _c6:
                        ed_ci = st.text_input("🧾 Nº da C.I.", value=d_edit.get("ci", ""), placeholder="000.000.000",
                                              key=f"ed_ci_{tipo_acompanhamento}_{id_editando}")

                ed_com_str, _ed_vol = _widget_comodato(
                    f"ed_com_{tipo_acompanhamento}_{id_editando}",
                    f"{rotulo_comodato} x Quantidade",
                    d_edit.get("comodato", "")
                )

                b1, b2, b3, _ = st.columns([2, 2, 2, 4])
                if b1.button("💾 Salvar Alterações", type="primary", use_container_width=True, key=f"ed_salv_{tipo_acompanhamento}"):
                    if not ed_cod.strip() or not ed_nome.strip():
                        st.warning("⚠️ Informe o código e o nome do cliente.")
                    elif not ed_com_str:
                        st.warning(f"⚠️ Informe a quantidade de ao menos um item de {rotulo_comodato.lower()}.")
                    elif _salvar_reg(
                        d_edit,
                        codigo=ed_cod, nome=ed_nome, status=ed_status,
                        ano=ed_ano, mes=meses_nomes.index(ed_mes) + 1,
                        comodato=ed_com_str, ci=formatar_ci(ed_ci)
                    ):
                        st.session_state[key_edit_id] = None
                        st.session_state[key_pending_id] = None
                        st.rerun()
                if b2.button("❌ Cancelar", use_container_width=True, key=f"ed_canc_{tipo_acompanhamento}"):
                    _limpar_estado_edicao_comodato(tipo_acompanhamento, id_editando)
                    st.session_state[key_edit_id] = None
                    st.session_state[key_pending_id] = None
                    st.rerun()
                if b3.button("🗑️ Excluir Cliente", use_container_width=True, key=f"ed_del_{tipo_acompanhamento}"):
                    apagar_acompanhamento(id_editando)
                    st.session_state[key_edit_id] = None
                    st.session_state[key_pending_id] = None
                    st.rerun()
            st.divider()

        arc = st.session_state[key_add_reset]
        with st.expander("➕ Adicionar Novo Cliente", expanded=False):
            with st.form(key=f"form_add_{tipo_acompanhamento}_{arc}", clear_on_submit=False):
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

                c_cod, c_nom, c_st = st.columns([2, 3, 3])
                with c_cod: novo_cod = st.text_input("Código", key=f"n_cod_{tipo_acompanhamento}_{arc}")
                with c_nom: novo_nome = st.text_input("Nome do Cliente", key=f"n_nom_{tipo_acompanhamento}_{arc}")
                with c_st: novo_st = st.selectbox("Status", lista_status, key=f"n_st_{tipo_acompanhamento}_{arc}")

                c_ano, c_mes, _c_sp = st.columns([1.6, 1.8, 5])
                with c_ano:
                    idx_ano_novo = anos_lista.index(ano_selecionado) if ano_selecionado in anos_lista else 2
                    novo_ano = st.selectbox("Ano", anos_lista, index=idx_ano_novo, key=f"n_ano_{tipo_acompanhamento}_{arc}")
                with c_mes:
                    novo_ms = st.selectbox("Mês", meses_nomes, key=f"n_ms_{tipo_acompanhamento}_{arc}")

                novo_com_str, _novo_vol = _widget_comodato(
                    f"n_com_{tipo_acompanhamento}_{arc}",
                    f"{rotulo_comodato} x Quantidade",
                    mostrar_volume=False
                )
                enviou_novo = st.form_submit_button("Adicionar", type="primary")

            if enviou_novo:
                if not usuario_destino_novo:
                    st.warning("⚠️ Selecione um usuário padrão responsável.")
                elif not (novo_cod.strip() and novo_nome.strip()):
                    st.warning("⚠️ Informe o código e o nome do cliente.")
                elif not novo_com_str:
                    st.warning(f"⚠️ Informe a quantidade de ao menos um item de {rotulo_comodato.lower()}.")
                else:
                    novo_id = str(uuid.uuid4())
                    if salvar_acompanhamento(
                        novo_id, usuario_destino_novo, tipo_acompanhamento,
                        novo_cod.strip(), novo_nome.strip(), novo_st,
                        int(novo_ano), meses_nomes.index(novo_ms) + 1,
                        "", "", "", "", "",
                        comodato=novo_com_str
                    ):
                        st.session_state[key_add_reset] += 1
                        st.rerun()

        st.divider()
        st.caption("💡 Clique em um cartão para editar seus dados, clique com o botão direito para alterar o status rapidamente ou arraste-o para outra coluna para alterar o mês.")

        ordem_status = {st_nome: idx for idx, st_nome in enumerate(lista_status)}
        cards_por_mes = {m: [] for m in range(1, 13)}
        for id_reg, d in dados.items():
            if not isinstance(d, dict):
                continue
            if int(d.get('ano', 0)) == ano_selecionado and 1 <= int(d.get('mes', 0)) <= 12:
                st_atual = d.get('status', '')
                if filtro_status != "Todos" and st_atual != filtro_status:
                    continue
                com_reg = d.get('comodato', '') or ''
                cards_por_mes[int(d['mes'])].append({
                    "id": id_reg,
                    "status": st_atual,
                    "ordem_status": ordem_status.get(st_atual, len(lista_status)),
                    "cor": dict_cores.get(st_atual, "⚪"),
                    "codigo": d.get('codigo_cliente', ''),
                    "nome": d.get('nome_cliente', ''),
                    "usuario": str(d.get('usuario', '') or '').strip() if is_supervisor else "",
                    "volume_kg": calcular_volume_kg(com_reg),
                    "comodato_resumo": resumo_comodato(com_reg),
                    "ci": str(d.get('ci', '') or ''),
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
            dict_cores=dict_cores,
            dict_hex=dict_hex,
            ci_status=ci_status
        )

        renderizar_consolidado_comodato(dados, ano_selecionado, lista_status, dict_cores, tipo_acompanhamento)

        if is_supervisor and usuarios_exibidos:
            renderizar_resumo_supervisor_usuarios(
                dados=dados,
                ano_selecionado=ano_selecionado,
                tipo_acompanhamento=tipo_acompanhamento,
                lista_status=lista_status,
                dict_cores=dict_cores,
                usuarios_exibidos=usuarios_exibidos
            )
