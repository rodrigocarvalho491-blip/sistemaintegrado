"""Aba ⚙️ Painel Admin."""

import pandas as pd
import streamlit as st

from core.db import alterar_usuario, carregar_banco_usuarios, remover_usuario, salvar_usuario
from core.tema import cabecalho_pagina


def renderizar(aba_admin):
    """Aba ⚙️ Painel Admin. Para alterar esta aba, edite somente este arquivo."""
    with aba_admin:
        is_master_admin = bool(st.session_state.get("e_admin", False))
        is_sup_access = bool(st.session_state.get("e_supervisor", False)) and not is_master_admin

        # Hierarquia oficial de perfis: 1º Administrador (Mestre) -> 2º Supervisor -> 3º Convencional
        ORDEM_HIERARQUIA = {"admin": 1, "supervisor": 2, "convencional": 3}
        NIVEIS_PERMITIDOS_CADASTRO = ["admin", "supervisor", "convencional"] if is_master_admin else ["supervisor", "convencional"]

        def _nivel_normalizado(info_u):
            n = str(info_u.get("nivel_acesso", "convencional")).strip().lower()
            return n if n in ORDEM_HIERARQUIA else "convencional"

        def _rotulo_nivel(nivel_str):
            n = str(nivel_str).strip().lower()
            if n == "admin":
                return "1º • Administrador (Mestre)"
            elif n == "supervisor":
                return "2º • Supervisor"
            return "3º • Convencional"

        def _pode_gerenciar_usuario(alvo_u, info_u):
            if is_master_admin:
                return True
            if is_sup_access:
                return (str(alvo_u).strip().lower() != "admin") and (_nivel_normalizado(info_u) in ("convencional", "supervisor"))
            return False

        if is_master_admin:
            cabecalho_pagina(
                "Painel de Administração Master",
                "Hierarquia de Perfis: 1º Administrador (Mestre) • 2º Supervisor • 3º Convencional — Gestão total de usuários."
            )
            st.info("⭐ **Acesso Master (Admin):** Você possui permissão total para incluir, modificar nomes e níveis, resetar senhas e excluir todos os usuários do sistema.")
        else:
            cabecalho_pagina(
                "Painel de Gestão de Usuários",
                "Hierarquia de Perfis: 2º Supervisor • 3º Convencional — Gestão restrita aos perfis Convencional e Supervisor."
            )
            st.info("📊 **Acesso Supervisor:** Você pode incluir, modificar nomes e níveis, resetar senhas e excluir apenas usuários de perfil **Convencional** e **Supervisor**. Contas **Administrador** são protegidas.")

        banco_usuarios = carregar_banco_usuarios()

        usuarios_ordenados_todos = sorted(
            banco_usuarios.keys(),
            key=lambda u: (
                0 if u == "admin" else 1,
                ORDEM_HIERARQUIA.get(_nivel_normalizado(banco_usuarios[u]), 99),
                u
            )
        )

        usuarios_gerenciaveis = [
            u for u in usuarios_ordenados_todos
            if _pode_gerenciar_usuario(u, banco_usuarios[u])
        ]

        col_adm1, col_adm2 = st.columns([1, 1])

        with col_adm1:
            st.subheader("1. Incluir Novo Usuário")
            st.caption("A senha inicial será sempre **123456** com troca obrigatória no primeiro acesso.")

            with st.form("form_novo_usuario"):
                novo_user = st.text_input("Nome do Usuário", placeholder="ex: rodrigo.carvalho").strip().lower()
                nivel_acesso = st.selectbox(
                    "Nível de Acesso (Ordem Hierárquica)",
                    NIVEIS_PERMITIDOS_CADASTRO,
                    index=len(NIVEIS_PERMITIDOS_CADASTRO) - 1,
                    format_func=_rotulo_nivel
                )
                btn_cadastrar = st.form_submit_button("➕ Cadastrar Usuário", type="primary")

                if btn_cadastrar:
                    if not novo_user:
                        st.error("⚠️ Preencha o nome do usuário.")
                    elif novo_user in banco_usuarios:
                        st.warning(f"⚠️ O usuário '{novo_user}' já existe.")
                    elif nivel_acesso not in NIVEIS_PERMITIDOS_CADASTRO:
                        st.error("⛔ Acesso negado: Você não tem permissão para atribuir este nível de acesso.")
                    else:
                        if salvar_usuario(novo_user, "123456", nivel_acesso=nivel_acesso, precisa_trocar=True):
                            st.success(f"✅ Usuário **{novo_user}** ({_rotulo_nivel(nivel_acesso)}) criado com sucesso!")
                            st.rerun()

        with col_adm2:
            st.subheader("2. Modificar Usuário, Nível & Reset de Senha")
            if usuarios_gerenciaveis:
                user_sel_gerenciar = st.selectbox(
                    "Selecione o Usuário:",
                    usuarios_gerenciaveis,
                    format_func=lambda u: f"{u} — {_rotulo_nivel(_nivel_normalizado(banco_usuarios[u]))}",
                    key="sel_gerenciar_usuario"
                )
                info_sel = banco_usuarios[user_sel_gerenciar]
                nivel_atual_sel = _nivel_normalizado(info_sel)
                is_root_admin = (user_sel_gerenciar == "admin")

                with st.form(f"form_alterar_usuario_{user_sel_gerenciar}"):
                    novo_nome_ed = st.text_input(
                        "Modificar Nome do Usuário",
                        value=user_sel_gerenciar,
                        disabled=is_root_admin
                    ).strip().lower()

                    opcoes_niv_ed = ["admin"] if is_root_admin else NIVEIS_PERMITIDOS_CADASTRO
                    idx_niv_ed = opcoes_niv_ed.index(nivel_atual_sel) if nivel_atual_sel in opcoes_niv_ed else 0
                    novo_nivel_ed = st.selectbox(
                        "Modificar Nível de Acesso",
                        opcoes_niv_ed,
                        index=idx_niv_ed,
                        format_func=_rotulo_nivel,
                        disabled=is_root_admin
                    )

                    if is_root_admin:
                        st.caption("🔒 A conta mestre raiz 'admin' mantém seu login e nível Administrador protegidos.")

                    btn_salvar_ed = st.form_submit_button("💾 Salvar Modificações do Usuário", type="primary")
                    if btn_salvar_ed:
                        banco_atualizado = carregar_banco_usuarios()
                        if user_sel_gerenciar not in banco_atualizado or not _pode_gerenciar_usuario(user_sel_gerenciar, banco_atualizado[user_sel_gerenciar]):
                            st.error("⛔ Acesso negado: Você não tem permissão para modificar este usuário.")
                        elif novo_nivel_ed not in opcoes_niv_ed:
                            st.error("⛔ Acesso negado: Nível de acesso não permitido para o seu perfil.")
                        else:
                            ok_alt, msg_erro = alterar_usuario(
                                user_sel_gerenciar,
                                novo_nome_ed,
                                novo_nivel_ed,
                                banco_atualizado[user_sel_gerenciar]
                            )
                            if ok_alt:
                                if st.session_state.usuario_atual == user_sel_gerenciar and novo_nome_ed != user_sel_gerenciar:
                                    st.session_state.usuario_atual = novo_nome_ed
                                if st.session_state.usuario_atual == novo_nome_ed:
                                    st.session_state.e_admin = (novo_nivel_ed == "admin")
                                    st.session_state.e_supervisor = (novo_nivel_ed == "supervisor")
                                st.success(f"✅ Usuário **{novo_nome_ed}** atualizado com sucesso!")
                                st.rerun()
                            else:
                                st.error(f"⚠️ {msg_erro}")

                if st.button("🔄 Resetar Senha para Inicial (123456)", type="secondary", key=f"btn_reset_senha_{user_sel_gerenciar}"):
                    banco_atualizado = carregar_banco_usuarios()
                    if user_sel_gerenciar not in banco_atualizado or not _pode_gerenciar_usuario(user_sel_gerenciar, banco_atualizado[user_sel_gerenciar]):
                        st.error("⛔ Acesso negado: Você não tem permissão para resetar a senha deste usuário.")
                    else:
                        curr_nivel = _nivel_normalizado(banco_atualizado[user_sel_gerenciar])
                        if salvar_usuario(user_sel_gerenciar, "123456", nivel_acesso=curr_nivel, precisa_trocar=True):
                            st.success(f"✅ Senha do usuário **{user_sel_gerenciar}** resetada para **123456**!")
                            st.rerun()
            else:
                st.info("ℹ️ Nenhum usuário disponível para modificação ou reset no seu nível de permissão.")

        st.divider()
        st.subheader("3. Usuários Cadastrados (Ordem Hierárquica) & Exclusão")

        data_users = []
        for k in usuarios_ordenados_todos:
            v = banco_usuarios[k]
            nivel_norm = _nivel_normalizado(v)
            nivel_txt = _rotulo_nivel(nivel_norm)
            if k == "admin":
                nivel_txt = "1º • Administrador (Mestre Raiz)"

            data_users.append({
                "Ordem": ORDEM_HIERARQUIA.get(nivel_norm, 99),
                "Usuário": k,
                "Nível de Acesso": nivel_txt,
                "Status Senha": "⚠️ Troca Pendente" if v["precisa_trocar_senha"] else "🟢 Definida"
            })

        st.dataframe(pd.DataFrame(data_users), hide_index=True, use_container_width=True)

        usuarios_excluiveis = [
            u for u in usuarios_gerenciaveis
            if u != "admin" and u != st.session_state.usuario_atual
        ]

        if usuarios_excluiveis:
            col_rem1, col_rem2 = st.columns([2, 1])
            with col_rem1:
                user_para_remover = st.selectbox(
                    "Selecione o usuário para excluir:",
                    usuarios_excluiveis,
                    format_func=lambda u: f"{u} — {_rotulo_nivel(_nivel_normalizado(banco_usuarios[u]))}",
                    key="sel_rem"
                )
            with col_rem2:
                st.write(""); st.write("")
                if st.button("🗑️ Excluir Usuário do Banco", key="btn_rem_u"):
                    banco_atualizado = carregar_banco_usuarios()
                    if user_para_remover not in banco_atualizado or not _pode_gerenciar_usuario(user_para_remover, banco_atualizado[user_para_remover]):
                        st.error("⛔ Acesso negado: Você não tem permissão para excluir este usuário.")
                    elif remover_usuario(user_para_remover):
                        st.success(f"✅ Usuário **{user_para_remover}** excluído do banco de dados!")
                        st.rerun()
        else:
            st.caption("ℹ️ Nenhum usuário disponível para exclusão no seu nível de acesso.")
