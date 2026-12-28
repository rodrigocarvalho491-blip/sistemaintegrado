"""Aba 📊 Agenda de Ocorrências."""

import altair as alt
import hashlib
import io
import pandas as pd
import re
import streamlit as st
from datetime import datetime, timedelta

from core.db import carregar_ocorrencias_tratadas, marcar_ocorrencias_tratadas, reabrir_ocorrencias
from core.excel import ler_arquivo_excel_robusto
from core.tema import cabecalho_pagina


def renderizar(aba_agenda):
    """Aba 📊 Agenda de Ocorrências. Para alterar esta aba, edite somente este arquivo."""
    with aba_agenda:
        COL_OCORRENCIA = "Número da ocorrência"
        COL_CLIENTE = "Nome do cliente"
        COL_ENDERECO = "Endereço de Entrega"
        COL_ABERTURA = "Data/Hora de abertura"
        COL_PRAZO = "Prazo de Atendimento"
        COL_FECHAMENTO = "Data/Hora de fechamento"
        COL_SUB_CLASSIF = "Subclassificação Ocorrência"
        COL_PROPRIETARIO = "Proprietário da ocorrência"

        def extrair_cidade(endereco):
            if pd.isna(endereco):
                return "-"
            s = str(endereco).strip()
            s_norm = s.replace(';', ',').replace('|', ',')
            partes = [p.strip() for p in s_norm.split(',')]
            if len(partes) >= 2:
                cidade = partes[-2].strip()
                if cidade.isdigit() and len(partes) >= 3:
                    cidade = partes[-3].strip()
                return cidade.title()
            return s.title()

        def limpar_classificacao(texto):
            if pd.isna(texto):
                return "-"
            texto_limpo = re.sub(r'\[.*?\]', '', str(texto)).strip()
            return texto_limpo if texto_limpo else str(texto)

        def classificar_status_abertura(row, hoje_ref):
            abertura = row['Abertura_DT']
            
            if pd.isna(abertura):
                return "🟢 1ª Semana"
                
            abertura_dia = pd.Timestamp(abertura).normalize()
            hoje = pd.Timestamp(hoje_ref).normalize()
            dias_abertura = (hoje - abertura_dia).days
            
            if dias_abertura <= 7:
                return "🟢 1ª Semana"
            elif dias_abertura <= 14:
                return "🟡 2ª Semana"
            else:
                return "🔴 3ª Semana"

        def classificar_status_geral(row, hoje_ref):
            prazo = row['Prazo_DT']
            if pd.isna(prazo):
                return "Normal"
            
            prazo_dia = pd.Timestamp(prazo).normalize()
            hoje = pd.Timestamp(hoje_ref).normalize()
            
            amanha = hoje + timedelta(days=1)
            dias_para_sexta = (4 - hoje.weekday()) % 7
            sexta_semana = hoje + timedelta(days=dias_para_sexta)
            
            if prazo_dia < hoje:
                return "🔴 Vencido"
            elif prazo_dia == hoje:
                return "🔵 Vence Hoje"
            elif prazo_dia == amanha:
                return "🟠 Vence Amanhã"
            elif prazo_dia <= sexta_semana:
                return "🟡 Vence na Semana"
            else:
                return "🟢 No Prazo"

        col_menu_agenda, col_conteudo_agenda = st.columns([1, 4])

        with col_menu_agenda:
            st.markdown("### 📌 Filtros")
            arquivo_enviado = st.file_uploader(
                "📂 Importar Planilha Excel", 
                type=["xlsx", "xls"],
                key=f"uploader_agenda_excel_novo_{st.session_state.get('agenda_uploader_ver', 0)}"
            )

            # O arquivo fica guardado na sessão: continua disponível ao navegar por outras abas.
            # Só é trocado quando um novo arquivo é enviado, removido pelo botão abaixo, ou no logout/login.
            if arquivo_enviado is not None:
                st.session_state.agenda_arquivo_nome = arquivo_enviado.name
                st.session_state.agenda_arquivo_bytes = arquivo_enviado.getvalue()

            arquivo_excel = None
            if st.session_state.get("agenda_arquivo_bytes"):
                arquivo_excel = io.BytesIO(st.session_state.agenda_arquivo_bytes)
                arquivo_excel.name = st.session_state.get("agenda_arquivo_nome", "planilha.xlsx")
                if arquivo_enviado is None:
                    st.caption(f"📎 Arquivo em uso: **{arquivo_excel.name}**")
                    st.caption("Para atualizar, envie um novo arquivo acima.")
                if st.button("🗑️ Remover arquivo carregado", key="btn_remover_arquivo_agenda", use_container_width=True):
                    for k in ("agenda_arquivo_nome", "agenda_arquivo_bytes", "agenda_hash_arquivo"):
                        st.session_state.pop(k, None)
                    st.session_state.agenda_uploader_ver = st.session_state.get("agenda_uploader_ver", 0) + 1
                    st.rerun()
            
            st.divider()
            
            opcoes_visao = ["Todas Ocorrências", "Comodato Inativo", "Ocorrências por Cidade"]
            if st.session_state.e_supervisor:
                opcoes_visao.append("📊 Dashboard de Gestão (Gráficos)")
                opcoes_visao.append("📈 Ocorrências por Classificação")

            tipo_visao_agenda = st.radio(
                "Visualização:",
                opcoes_visao,
                label_visibility="collapsed"
            )

            if "ultima_visao_agenda" not in st.session_state:
                st.session_state.ultima_visao_agenda = tipo_visao_agenda
            elif st.session_state.ultima_visao_agenda != tipo_visao_agenda:
                st.session_state.ultima_visao_agenda = tipo_visao_agenda
                st.session_state.filtro_dashboard_ativo = "Todas"

            st.divider()
            st.markdown("### 🏷️ Legenda de Status")
            if tipo_visao_agenda == "Comodato Inativo":
                st.markdown("🟢 **1ª Semana**")
                st.markdown("🟡 **2ª Semana**")
                st.markdown("🔴 **3ª Semana**")
            else:
                st.markdown("🔴 **Vencido**")
                st.markdown("🔵 **Vence Hoje**")
                st.markdown("🟠 **Vence Amanhã**")
                st.markdown("🟡 **Vence na Semana**")
                st.markdown("🟢 **No Prazo**")

        with col_conteudo_agenda:
            cabecalho_pagina("Módulo de Pós-Vendas & Atendimento", "Agenda do Consultor • Gestão de Ocorrências por Prazos, SLAs e Geografia")

            if arquivo_excel is not None:
                try:
                    df = ler_arquivo_excel_robusto(arquivo_excel)
                    df.columns = [str(c).strip() for c in df.columns]
                    
                    if COL_OCORRENCIA not in df.columns:
                        for idx_r, row in df.iterrows():
                            row_str = " ".join([str(val) for val in row.values if pd.notna(val)])
                            if COL_OCORRENCIA in row_str:
                                df.columns = [str(c).strip() for c in df.iloc[idx_r].values]
                                df = df.iloc[idx_r+1:].reset_index(drop=True)
                                break

                    if COL_OCORRENCIA not in df.columns:
                        st.error(f"❌ A coluna obrigatória '{COL_OCORRENCIA}' não foi encontrada no arquivo. Verifique se o relatório está correto.")
                        st.stop()

                    df = df.dropna(subset=[COL_OCORRENCIA])
                    
                    # O arquivo importado é sempre a base. As marcações "tratada" só valem para ESTE arquivo
                    # (identificado pelo conteúdo) e para o usuário logado; arquivo novo = marcações antigas descartadas.
                    usuario_agenda = st.session_state.get("usuario_atual", "")
                    hash_arquivo = hashlib.md5(arquivo_excel.getvalue()).hexdigest()
                    if st.session_state.get("agenda_hash_arquivo") != hash_arquivo:
                        st.session_state.agenda_hash_arquivo = hash_arquivo
                        st.session_state.Tratadas_Temp = set()
                        st.session_state.agenda_editor_versao = st.session_state.get("agenda_editor_versao", 0) + 1
                    tratadas_db, erro_tratadas = carregar_ocorrencias_tratadas(usuario_agenda, hash_arquivo)
                    if "Tratadas_Temp" not in st.session_state:
                        st.session_state.Tratadas_Temp = set()
                    if not erro_tratadas:
                        st.session_state.Tratadas_Temp = set(tratadas_db.keys())  # o banco é a fonte da verdade
                    if erro_tratadas:
                        st.warning(
                            "⚠️ Não foi possível acessar a tabela de ocorrências tratadas no banco. "
                            "As marcações valem só até você sair do sistema. "
                            "Peça para criar a tabela (arquivo CRIAR_TABELA_OCORRENCIAS.sql). "
                            f"Detalhe: {erro_tratadas}"
                        )

                    df_pendentes = df[df[COL_FECHAMENTO].isna()].copy()
                    df_pendentes[COL_OCORRENCIA] = pd.to_numeric(df_pendentes[COL_OCORRENCIA], errors='coerce')
                    df_pendentes = df_pendentes.dropna(subset=[COL_OCORRENCIA])
                    df_pendentes[COL_OCORRENCIA] = df_pendentes[COL_OCORRENCIA].astype(int)
                    
                    df_ja_tratadas = df_pendentes[df_pendentes[COL_OCORRENCIA].isin(st.session_state.Tratadas_Temp)].copy()
                    df_pendentes = df_pendentes[~df_pendentes[COL_OCORRENCIA].isin(st.session_state.Tratadas_Temp)]
                    
                    df_pendentes['Prazo_DT'] = pd.to_datetime(df_pendentes[COL_PRAZO], format="%d/%m/%Y %H:%M", errors='coerce')
                    abertura_parsed = pd.to_datetime(df_pendentes[COL_ABERTURA], format="%d/%m/%Y %H:%M", errors='coerce')
                    mask_na_abertura = abertura_parsed.isna() & df_pendentes[COL_ABERTURA].notna()
                    if mask_na_abertura.any():
                        abertura_parsed.loc[mask_na_abertura] = pd.to_datetime(
                            df_pendentes.loc[mask_na_abertura, COL_ABERTURA], dayfirst=True, errors='coerce'
                        )
                    df_pendentes['Abertura_DT'] = abertura_parsed
                    df_pendentes = df_pendentes.dropna(subset=['Prazo_DT'])
                    
                    df_pendentes['Cidade'] = df_pendentes[COL_ENDERECO].apply(extrair_cidade)
                    df_pendentes['Classificação Limpa'] = df_pendentes[COL_SUB_CLASSIF].apply(limpar_classificacao)
                    
                    if st.session_state.e_supervisor:
                        if COL_PROPRIETARIO in df_pendentes.columns:
                            df_pendentes['Consultor'] = df_pendentes[COL_PROPRIETARIO].fillna("Não Atribuído").astype(str)
                        elif 'Vendedor/Consultor' in df_pendentes.columns:
                            df_pendentes['Consultor'] = df_pendentes['Vendedor/Consultor'].fillna("Não Atribuído").astype(str)
                        else:
                            df_pendentes['Consultor'] = "Geral"
                    else:
                        df_pendentes['Consultor'] = "Geral"

                    hoje = datetime.now()
                    dias_para_sexta = (4 - hoje.weekday()) % 7
                    sexta_semana = hoje + timedelta(days=dias_para_sexta)
                    sexta_semana = sexta_semana.replace(hour=23, minute=59, second=59)

                    if tipo_visao_agenda == "Comodato Inativo":
                        df_pendentes['Status Geral'] = df_pendentes.apply(lambda r: classificar_status_abertura(r, hoje), axis=1)
                    else:
                        df_pendentes['Status Geral'] = df_pendentes.apply(lambda r: classificar_status_geral(r, hoje), axis=1)

                    df_pendentes = df_pendentes.sort_values(by='Prazo_DT', ascending=True)
                    df_base_visao = df_pendentes.copy()

                    if tipo_visao_agenda == "Comodato Inativo":
                        df_base_visao = df_base_visao[df_base_visao['Classificação Limpa'].str.contains("Comodato Inativo", case=False, na=False)]
                        st.subheader("⚠️ Relatório Específico: Comodato Inativo")
                    elif tipo_visao_agenda == "Ocorrências por Cidade":
                        st.subheader("🏙️ Ocorrências por Cidade")
                        col_tabela_cidade, col_grafico_cidade = st.columns(2)
                        with col_tabela_cidade:
                            st.markdown("**Tabela Consolidada por Cidade**")
                            df_mapa_agrup = df_base_visao.groupby('Cidade').size().reset_index(name='Total Ocorrências')
                            st.dataframe(df_mapa_agrup.sort_values(by='Total Ocorrências', ascending=False), hide_index=True, use_container_width=True)
                        with col_grafico_cidade:
                            st.markdown("**Gráfico de OCs por Cidade**")
                            chart = alt.Chart(df_mapa_agrup).mark_bar(color="#0055A5", cornerRadiusTopLeft=6, cornerRadiusTopRight=6).encode(
                                x=alt.X('Cidade:N', sort='-y', title='Cidade'),
                                y=alt.Y('Total Ocorrências:Q', title='Qtd Ocorrências'),
                                tooltip=['Cidade', 'Total Ocorrências']
                            ).properties(height=280)
                            st.altair_chart(chart, use_container_width=True)
                        st.stop()
                    else:
                        st.subheader("Agenda Geral de Visitas Pendentes")

                    st.markdown("#### 🎯 Filtros Rápidos por Status e Prazos")
                    total_visitas = len(df_base_visao)
                    filtro_atual_agenda = st.session_state.filtro_dashboard_ativo
                    
                    if tipo_visao_agenda == "Comodato Inativo":
                        vencidas_qt = len(df_base_visao[df_base_visao['Status Geral'] == '🔴 3ª Semana'])
                        hoje_qt = len(df_base_visao[df_base_visao['Status Geral'] == '🟡 2ª Semana'])
                        amanha_qt = len(df_base_visao[df_base_visao['Status Geral'] == '🟢 1ª Semana'])
                        
                        st.markdown('<div class="cg-kpi-marker"></div>', unsafe_allow_html=True)
                        c1, c2, c3, c4 = st.columns(4)
                        with c1:
                            if st.button(
                                f"📋 Total\n\n**{total_visitas}**",
                                type="primary" if filtro_atual_agenda == "Todas" else "secondary",
                                use_container_width=True,
                                key="btn_kpi_ci_total"
                            ):
                                st.session_state.filtro_dashboard_ativo = "Todas"
                                st.rerun()
                        with c2:
                            if st.button(
                                f"🔴 3ª Semana\n\n**{vencidas_qt}**",
                                type="primary" if filtro_atual_agenda == "🔴 3ª Semana" else "secondary",
                                use_container_width=True,
                                key="btn_kpi_ci_3sem"
                            ):
                                st.session_state.filtro_dashboard_ativo = "🔴 3ª Semana"
                                st.rerun()
                        with c3:
                            if st.button(
                                f"🟡 2ª Semana\n\n**{hoje_qt}**",
                                type="primary" if filtro_atual_agenda == "🟡 2ª Semana" else "secondary",
                                use_container_width=True,
                                key="btn_kpi_ci_2sem"
                            ):
                                st.session_state.filtro_dashboard_ativo = "🟡 2ª Semana"
                                st.rerun()
                        with c4:
                            if st.button(
                                f"🟢 1ª Semana\n\n**{amanha_qt}**",
                                type="primary" if filtro_atual_agenda == "🟢 1ª Semana" else "secondary",
                                use_container_width=True,
                                key="btn_kpi_ci_1sem"
                            ):
                                st.session_state.filtro_dashboard_ativo = "🟢 1ª Semana"
                                st.rerun()
                    else:
                        vencidas_qt = len(df_base_visao[df_base_visao['Status Geral'] == '🔴 Vencido'])
                        hoje_qt = len(df_base_visao[df_base_visao['Status Geral'] == '🔵 Vence Hoje'])
                        amanha_qt = len(df_base_visao[df_base_visao['Status Geral'] == '🟠 Vence Amanhã'])
                        semana_qt = len(df_base_visao[df_base_visao['Status Geral'] == '🟡 Vence na Semana'])
                        cinco_dias_qt = len(df_base_visao[df_base_visao['Prazo_DT'] <= sexta_semana])

                        st.markdown('<div class="cg-kpi-marker"></div>', unsafe_allow_html=True)
                        c1, c2, c3, c4, c5 = st.columns(5)
                        with c1:
                            if st.button(
                                f"📋 Total\n\n**{total_visitas}**",
                                type="primary" if filtro_atual_agenda == "Todas" else "secondary",
                                use_container_width=True,
                                key="btn_kpi_ag_total"
                            ):
                                st.session_state.filtro_dashboard_ativo = "Todas"
                                st.rerun()
                        with c2:
                            if st.button(
                                f"🔴 Vencidas\n\n**{vencidas_qt}**",
                                type="primary" if filtro_atual_agenda == "🔴 Vencido" else "secondary",
                                use_container_width=True,
                                key="btn_kpi_ag_vencidas"
                            ):
                                st.session_state.filtro_dashboard_ativo = "🔴 Vencido"
                                st.rerun()
                        with c3:
                            if st.button(
                                f"🔵 Vence Hoje\n\n**{hoje_qt}**",
                                type="primary" if filtro_atual_agenda == "🔵 Vence Hoje" else "secondary",
                                use_container_width=True,
                                key="btn_kpi_ag_hoje"
                            ):
                                st.session_state.filtro_dashboard_ativo = "🔵 Vence Hoje"
                                st.rerun()
                        with c4:
                            if st.button(
                                f"🟠 Vence Amanhã\n\n**{amanha_qt}**",
                                type="primary" if filtro_atual_agenda == "🟠 Vence Amanhã" else "secondary",
                                use_container_width=True,
                                key="btn_kpi_ag_amanha"
                            ):
                                st.session_state.filtro_dashboard_ativo = "🟠 Vence Amanhã"
                                st.rerun()
                        with c5:
                            if st.button(
                                f"🟡 Vence na Semana\n\n**{semana_qt}**",
                                type="primary" if filtro_atual_agenda == "🟡 Vence na Semana" else "secondary",
                                use_container_width=True,
                                key="btn_kpi_ag_semana"
                            ):
                                st.session_state.filtro_dashboard_ativo = "🟡 Vence na Semana"
                                st.rerun()

                    st.caption(f"🔎 Filtro ativo no painel: **{st.session_state.filtro_dashboard_ativo}**")
                    st.divider()

                    if st.session_state.e_supervisor:
                        col_fc1, col_fc2, col_fc3 = st.columns(3)
                        lista_consultores = ["Todos"] + sorted(list(df_base_visao['Consultor'].unique()))
                        lista_cidades_filtro = ["Todas"] + sorted(list(df_base_visao['Cidade'].unique()))
                        lista_class_filtro = ["Todas"] + sorted(list(df_base_visao['Classificação Limpa'].unique()))

                        with col_fc1: consultor_sel = st.selectbox("Consultor:", lista_consultores)
                        with col_fc2: cidade_filtro_sel = st.selectbox("Cidade:", lista_cidades_filtro)
                        with col_fc3: class_filtro_sel = st.selectbox("Classificação:", lista_class_filtro)
                    else:
                        col_fc1, col_fc2 = st.columns(2)
                        lista_cidades_filtro = ["Todas"] + sorted(list(df_base_visao['Cidade'].unique()))
                        lista_class_filtro = ["Todas"] + sorted(list(df_base_visao['Classificação Limpa'].unique()))

                        with col_fc1: cidade_filtro_sel = st.selectbox("Filtrar por Cidade:", lista_cidades_filtro)
                        with col_fc2: class_filtro_sel = st.selectbox("Filtrar por Classificação:", lista_class_filtro)

                    df_filtrado = df_base_visao.copy()
                    
                    if st.session_state.filtro_dashboard_ativo != "Todas":
                        df_filtrado = df_filtrado[df_filtrado['Status Geral'] == st.session_state.filtro_dashboard_ativo]

                    if st.session_state.e_supervisor and consultor_sel != "Todos":
                        df_filtrado = df_filtrado[df_filtrado['Consultor'] == consultor_sel]
                    if cidade_filtro_sel != "Todas":
                        df_filtrado = df_filtrado[df_filtrado['Cidade'] == cidade_filtro_sel]
                    if class_filtro_sel != "Todas":
                        df_filtrado = df_filtrado[df_filtrado['Classificação Limpa'] == class_filtro_sel]

                    df_filtrado['Prazo'] = df_filtrado['Prazo_DT'].dt.strftime('%d/%m/%Y')

                    if df_filtrado.empty:
                        st.success("✅ Excelente! Não há nenhuma ocorrência pendente para os filtros selecionados.")
                    else:
                        if st.session_state.e_supervisor:
                            df_exibicao = df_filtrado[[
                                'Status Geral', COL_OCORRENCIA, COL_CLIENTE, 
                                'Cidade', 'Classificação Limpa', 'Prazo', 'Consultor'
                            ]].copy()
                            df_exibicao.columns = ['Status', 'Nº OC', 'Cliente', 'Cidade', 'Classificação', 'Prazo', 'Consultor']
                        else:
                            df_exibicao = df_filtrado[[
                                'Status Geral', COL_OCORRENCIA, COL_CLIENTE, 
                                'Cidade', 'Classificação Limpa', 'Prazo'
                            ]].copy()
                            df_exibicao.columns = ['Status', 'Nº OC', 'Cliente', 'Cidade', 'Classificação', 'Prazo']

                        df_exibicao['Nº OC'] = df_exibicao['Nº OC'].astype(str)
                        df_exibicao.insert(0, 'Tratada', False)

                        # A chave do editor muda quando a lista exibida muda (filtros) ou depois de confirmar/cancelar,
                        # para uma marcação nunca "escorregar" para outra linha.
                        versao_editor = st.session_state.get("agenda_editor_versao", 0)
                        assinatura = abs(hash(tuple(df_exibicao['Nº OC']))) % 10**8
                        st.caption("☑️ Marque a caixa **Tratada** quando a ocorrência já tiver sido resolvida. Será pedida uma confirmação.")
                        df_editado = st.data_editor(
                            df_exibicao,
                            hide_index=True,
                            use_container_width=True,
                            key=f"agenda_editor_{versao_editor}_{assinatura}",
                            disabled=[c for c in df_exibicao.columns if c != 'Tratada'],
                            column_config={
                                "Tratada": st.column_config.CheckboxColumn(
                                    "✔ Tratada", help="Marque para dar a ocorrência como tratada", default=False
                                )
                            },
                        )

                        marcadas = df_editado[df_editado['Tratada'] == True]
                        if not marcadas.empty:
                            with st.container(border=True):
                                st.warning(f"⚠️ Confirma que **{len(marcadas)}** ocorrência(s) já foram tratadas? "
                                           "Elas deixarão de aparecer na agenda até você importar um novo arquivo (o novo arquivo sempre vale como base).")
                                st.dataframe(marcadas[['Nº OC', 'Cliente', 'Classificação']], hide_index=True, use_container_width=True)
                                col_ok, col_cancel, _ = st.columns([1, 1, 2])
                                if col_ok.button("✅ Confirmar", type="primary", key="btn_confirmar_tratadas", use_container_width=True):
                                    itens_marcados = [
                                        {"numero": int(r['Nº OC']), "cliente": r['Cliente'], "classificacao": r['Classificação']}
                                        for _, r in marcadas.iterrows()
                                    ]
                                    ok, erro = marcar_ocorrencias_tratadas(itens_marcados, usuario_agenda, hash_arquivo)
                                    if ok or erro_tratadas:
                                        # Se o banco está indisponível (tabela não criada), vale só nesta sessão
                                        st.session_state.Tratadas_Temp |= {i["numero"] for i in itens_marcados}
                                        st.session_state.agenda_editor_versao = versao_editor + 1
                                        if ok:
                                            st.session_state.agenda_msg_ok = f"{len(itens_marcados)} ocorrência(s) marcada(s) como tratada(s)."
                                        st.rerun()
                                    else:
                                        st.error(f"❌ Não foi possível gravar no banco: {erro}")
                                if col_cancel.button("✖️ Cancelar", key="btn_cancelar_tratadas", use_container_width=True):
                                    st.session_state.agenda_editor_versao = versao_editor + 1
                                    st.rerun()

                    if st.session_state.get("agenda_msg_ok"):
                        st.success("✅ " + st.session_state.pop("agenda_msg_ok"))

                    if not df_ja_tratadas.empty:
                        with st.expander(f"✅ Ocorrências que você marcou como tratadas neste arquivo ({len(df_ja_tratadas)}) — reabrir se marcou por engano"):
                            df_reab = pd.DataFrame({
                                'Nº OC': df_ja_tratadas[COL_OCORRENCIA].astype(str),
                                'Cliente': df_ja_tratadas[COL_CLIENTE],
                                'Classificação': df_ja_tratadas[COL_SUB_CLASSIF].apply(limpar_classificacao),
                                'Em': df_ja_tratadas[COL_OCORRENCIA].map(
                                    lambda n: tratadas_db.get(int(n), {}).get("data_tratada", "")),
                            })
                            st.dataframe(df_reab, hide_index=True, use_container_width=True)
                            reabrir_sel = st.multiselect("Reabrir ocorrência(s):", list(df_reab['Nº OC']), key="ms_reabrir_ocorrencias")
                            if st.button("↩️ Reabrir selecionadas", key="btn_reabrir_ocorrencias", disabled=not reabrir_sel):
                                ok, erro = reabrir_ocorrencias([int(n) for n in reabrir_sel], usuario_agenda)
                                if ok:
                                    st.session_state.Tratadas_Temp -= {int(n) for n in reabrir_sel}
                                    st.session_state.agenda_msg_ok = f"{len(reabrir_sel)} ocorrência(s) reaberta(s)."
                                    st.rerun()
                                else:
                                    st.error(f"Não foi possível reabrir: {erro}")

                except Exception as e:
                    st.error(f"⚠️ Ocorreu um erro ao processar o arquivo. Certifique-se de que é o relatório correto. Erro técnico: {e}")
            else:
                st.info("👆 Por favor, faça o upload da planilha atualizada de ocorrências no menu lateral esquerdo para carregar o dashboard.")
