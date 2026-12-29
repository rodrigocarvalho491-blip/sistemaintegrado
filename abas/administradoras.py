"""Aba 🏢 Administradoras: dimensionamento das administradoras de condomínios e cobertura da Consigaz.

Visão geral: todos os usuários veem e editam todos os registros.
  A = condomínios administrados | B = condomínios Consigaz
  Cobertura = B ÷ A            | Potencial em aberto = A − B
Para alterar esta aba, edite somente este arquivo.
"""

import altair as alt
import pandas as pd
import streamlit as st

from core.db import carregar_administradoras, excluir_administradora, salvar_administradora
from core.tema import cabecalho_pagina

# --- Ajustes fáceis ---
ROTULO_COBERTURA = "Cobertura"      # outras opções: "Participação", "Penetração"
FAIXA_VERMELHO = 20                 # cobertura (%) abaixo disso = 🔴
FAIXA_VERDE = 50                    # cobertura (%) a partir disso = 🟢 (entre as duas = 🟡)


def _pct(valor):
    return f"{valor:.1f}".replace(".", ",") + "%"


def _num(valor):
    return f"{int(valor):,}".replace(",", ".")


def _semaforo(cobertura):
    if cobertura < FAIXA_VERMELHO:
        return "🔴"
    if cobertura < FAIXA_VERDE:
        return "🟡"
    return "🟢"


def _montar_df(linhas):
    df = pd.DataFrame(linhas)
    df["cobertura"] = df.apply(
        lambda r: (r["qtd_consigaz"] / r["qtd_administrados"] * 100) if r["qtd_administrados"] > 0 else 0.0, axis=1)
    df["potencial"] = df["qtd_administrados"] - df["qtd_consigaz"]
    return df


def renderizar(aba):
    with aba:
        cabecalho_pagina("Administradoras de Condomínios", f"Dimensionamento e {ROTULO_COBERTURA.lower()} da Consigaz")
        usuario = st.session_state.get("usuario_atual", "")

        linhas, erro = carregar_administradoras()
        if erro:
            st.error("⚠️ Não foi possível acessar a tabela de administradoras no banco. "
                     "Peça para criar a tabela (arquivo CRIAR_TABELA_ADMINISTRADORAS.sql no Supabase). "
                     f"Detalhe: {erro}")
            return

        # ------------------------------------------------------------ painel (dashboard)
        if linhas:
            df = _montar_df(linhas)
            tot_a = int(df["qtd_administrados"].sum())
            tot_b = int(df["qtd_consigaz"].sum())
            cob_geral = (tot_b / tot_a * 100) if tot_a > 0 else 0.0

            c1, c2, c3, c4, c5 = st.columns(5)
            c1.metric("🏢 Administradoras", _num(len(df)))
            c2.metric("A · Condomínios administrados", _num(tot_a))
            c3.metric("B · Condomínios Consigaz", _num(tot_b))
            c4.metric(f"B ÷ A · {ROTULO_COBERTURA}", _pct(cob_geral),
                      help="Condomínios Consigaz ÷ condomínios administrados")
            c5.metric("A − B · Potencial em aberto", _num(tot_a - tot_b),
                      help="Condomínios administrados que ainda não são Consigaz")
            st.progress(min(max(cob_geral / 100, 0.0), 1.0), text=f"{ROTULO_COBERTURA} geral: {_pct(cob_geral)}")

            st.markdown("#### 📊 Consigaz x potencial em aberto, por administradora")
            ordem_graf = st.radio(
                "Ordenar gráfico e tabela por",
                [f"Maior potencial em aberto", f"Maior {ROTULO_COBERTURA.lower()}", f"Menor {ROTULO_COBERTURA.lower()}", "Nome (A–Z)"],
                horizontal=True, key="adm_ordem")
            if ordem_graf.startswith("Maior potencial"):
                df = df.sort_values(["potencial", "nome"], ascending=[False, True])
            elif ordem_graf.startswith("Maior"):
                df = df.sort_values(["cobertura", "nome"], ascending=[False, True])
            elif ordem_graf.startswith("Menor"):
                df = df.sort_values(["cobertura", "nome"], ascending=[True, True])
            else:
                df = df.sort_values("nome", key=lambda s: s.str.lower())

            graf = pd.concat([
                pd.DataFrame({"Administradora": df["nome"], "Tipo": "B · Consigaz", "Condomínios": df["qtd_consigaz"]}),
                pd.DataFrame({"Administradora": df["nome"], "Tipo": "A − B · Potencial em aberto", "Condomínios": df["potencial"]}),
            ])
            chart = alt.Chart(graf).mark_bar(cornerRadiusEnd=4).encode(
                y=alt.Y("Administradora:N", sort=list(df["nome"]), title=None),
                x=alt.X("Condomínios:Q", stack="zero", title="Condomínios"),
                color=alt.Color("Tipo:N", title=None, sort=["B · Consigaz", "A − B · Potencial em aberto"],
                                scale=alt.Scale(domain=["B · Consigaz", "A − B · Potencial em aberto"],
                                                range=["#0055A5", "#F28C28"]),
                                legend=alt.Legend(orient="top")),
                order=alt.Order("Tipo:N", sort="descending"),
                tooltip=["Administradora", "Tipo", "Condomínios"],
            ).properties(height=max(120, 34 * len(df) + 50))
            st.altair_chart(chart, use_container_width=True)

            tabela = pd.DataFrame({
                "": df["cobertura"].apply(_semaforo),
                "Administradora": df["nome"],
                "Responsável": df["responsavel"],
                "Contato": df["contato"],
                "A · Administrados": df["qtd_administrados"],
                f"B ÷ A · {ROTULO_COBERTURA}": df["cobertura"],
                "B · Consigaz": df["qtd_consigaz"],
                "A − B · Potencial": df["potencial"],
                "Atualizado por": df["atualizado_por"],
                "Em": df["atualizado_em"],
            })
            st.dataframe(
                tabela, hide_index=True, use_container_width=True,
                column_config={
                    f"B ÷ A · {ROTULO_COBERTURA}": st.column_config.ProgressColumn(
                        f"B ÷ A · {ROTULO_COBERTURA}", min_value=0, max_value=100, format="%.1f%%"),
                },
            )
            st.caption(f"🔴 {ROTULO_COBERTURA} abaixo de {FAIXA_VERMELHO}%  ·  🟡 de {FAIXA_VERMELHO}% a {FAIXA_VERDE}%  ·  "
                       f"🟢 {FAIXA_VERDE}% ou mais")
        else:
            st.info("Ainda não há administradoras cadastradas. Cadastre a primeira abaixo.")

        st.divider()

        # ------------------------------------------------------------ cadastro / edição
        nomes_existentes = {l["nome"].strip().lower(): l["id"] for l in linhas}
        tab_novo, tab_editar = st.tabs(["➕ Nova administradora", "✏️ Editar ou excluir"])

        with tab_novo:
            with st.form("form_nova_adm", clear_on_submit=True):
                n1, n2, n3 = st.columns(3)
                nome = n1.text_input("Nome da administradora")
                responsavel = n2.text_input("Responsável", value=usuario)
                contato = n3.text_input("Contato")
                q1, q2 = st.columns(2)
                qtd_a = q1.number_input("A · Qtd. de condomínios administrados", min_value=0, step=1, value=0)
                qtd_b = q2.number_input("B · Qtd. de condomínios Consigaz", min_value=0, step=1, value=0)
                enviar = st.form_submit_button("💾 Cadastrar", type="primary")
            if enviar:
                if not nome.strip():
                    st.error("Informe o nome da administradora.")
                elif nome.strip().lower() in nomes_existentes:
                    st.error("Essa administradora já está cadastrada. Use a aba “Editar ou excluir”.")
                elif qtd_b > qtd_a:
                    st.error("B (condomínios Consigaz) não pode ser maior que A (condomínios administrados).")
                else:
                    ok, err = salvar_administradora("", nome, responsavel, contato, qtd_a, qtd_b, usuario)
                    if ok:
                        st.session_state.adm_msg = f"Administradora “{nome.strip()}” cadastrada."
                        st.rerun()
                    else:
                        st.error(f"Não foi possível gravar: {err}")

        with tab_editar:
            if not linhas:
                st.caption("Nenhuma administradora para editar.")
            else:
                por_id = {l["id"]: l for l in linhas}
                ordem_ids = sorted(por_id, key=lambda i: por_id[i]["nome"].lower())
                sel = st.selectbox("Administradora", ordem_ids, format_func=lambda i: por_id[i]["nome"], key="adm_sel_edicao")
                atual = por_id[sel]
                with st.form(f"form_editar_adm_{sel}"):
                    e1, e2, e3 = st.columns(3)
                    nome_e = e1.text_input("Nome da administradora", value=atual["nome"])
                    resp_e = e2.text_input("Responsável", value=atual["responsavel"])
                    cont_e = e3.text_input("Contato", value=atual["contato"])
                    f1, f2 = st.columns(2)
                    a_e = f1.number_input("A · Qtd. de condomínios administrados", min_value=0, step=1,
                                          value=int(atual["qtd_administrados"]))
                    b_e = f2.number_input("B · Qtd. de condomínios Consigaz", min_value=0, step=1,
                                          value=int(atual["qtd_consigaz"]))
                    salvar = st.form_submit_button("💾 Salvar alterações", type="primary")
                if salvar:
                    outro = nomes_existentes.get(nome_e.strip().lower())
                    if not nome_e.strip():
                        st.error("Informe o nome da administradora.")
                    elif outro and outro != sel:
                        st.error("Já existe outra administradora com esse nome.")
                    elif b_e > a_e:
                        st.error("B (condomínios Consigaz) não pode ser maior que A (condomínios administrados).")
                    else:
                        ok, err = salvar_administradora(sel, nome_e, resp_e, cont_e, a_e, b_e, usuario)
                        if ok:
                            st.session_state.adm_msg = f"Administradora “{nome_e.strip()}” atualizada."
                            st.rerun()
                        else:
                            st.error(f"Não foi possível gravar: {err}")

                with st.expander("🗑️ Excluir esta administradora"):
                    confirma = st.checkbox(f"Confirmo que quero excluir “{atual['nome']}”", key=f"adm_conf_exc_{sel}")
                    if st.button("🗑️ Excluir definitivamente", key=f"adm_btn_exc_{sel}", disabled=not confirma):
                        ok, err = excluir_administradora(sel)
                        if ok:
                            st.session_state.adm_msg = f"Administradora “{atual['nome']}” excluída."
                            st.rerun()
                        else:
                            st.error(f"Não foi possível excluir: {err}")

        if st.session_state.get("adm_msg"):
            st.success("✅ " + st.session_state.pop("adm_msg"))
