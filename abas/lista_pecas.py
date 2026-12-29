"""Aba 📦 Lista de Peças (gerador de lista de peças com texto/voz, copiar texto e planilha)."""

import datetime
import io
import re
from pathlib import Path

import streamlit as st

from core.tema import botao_copiar_customizado, cabecalho_pagina

# O motor de cálculo e a planilha-modelo ficam na raiz do projeto (junto do app.py).
# Se faltarem, só esta aba mostra o aviso; o resto do sistema continua funcionando.
try:
    import motor_pecas as motor
except ImportError:
    motor = None

PASTA = Path(__file__).resolve().parent.parent  # raiz do projeto
MODELO = PASTA / "lista_peças.xlsx"
ICONE = {"ok": "✅", "conferir": "🟡", "escolher": "❓", "fora": "⚠️"}
GRUPOS = {
    "Multicamada": lambda p: p["material"] == "multi",
    "Aço e rosca": lambda p: p["material"] in ("aco", "rosca"),
    "Cobre": lambda p: p["material"] == "cobre",
    "PEAD": lambda p: p["material"] == "pead",
    "Válvulas e registros": lambda p: p["familia"] in ("valvula", "registro"),
    "Reguladores e medidores": lambda p: p["familia"] in ("regulador", "medidor", "manometro"),
    "Todos": lambda p: True,
}
@st.cache_data
def catalogo_da_ficha(modificado_em):
    return motor.carregar_catalogo(MODELO)


def novo_item(**campos):
    st.session_state.seq += 1
    st.session_state.itens.append({"id": st.session_state.seq, **campos})


def adicionar_texto(catalogo):
    for item in motor.interpretar(st.session_state.entrada, catalogo, st.session_state.rede):
        novo_item(**item)
    st.session_state.entrada = ""


def limpar():
    st.session_state.itens = []
    st.session_state.rede = {}


def esquecer_rede():
    st.session_state.rede = {}


def remover(item_id):
    st.session_state.itens = [i for i in st.session_state.itens if i["id"] != item_id]


def mover(item_id, destino):
    """Reordena a lista. destino: 'topo', 'cima' ou 'baixo'. A ordem da lista é a ordem do texto e da planilha."""
    itens = st.session_state.itens
    pos = next((n for n, i in enumerate(itens) if i["id"] == item_id), None)
    if pos is None:
        return
    item = itens.pop(pos)
    novo = {"topo": 0, "cima": max(pos - 1, 0), "baixo": min(pos + 1, len(itens))}[destino]
    itens.insert(novo, item)


def escolher(item, chave):
    codigo = st.session_state[chave]
    if codigo:
        item.update(code=None if codigo == "FORA" else codigo, aviso="",
                    status="fora" if codigo == "FORA" else "ok")


def ouvir_microfone():
    try:
        import speech_recognition as sr
        from streamlit_mic_recorder import mic_recorder
    except ImportError:
        st.caption("🎙️ Voz indisponível (instale streamlit-mic-recorder e SpeechRecognition).")
        return
    audio = mic_recorder(start_prompt="🎙️ Falar lista", stop_prompt="⏹️ Finalizar",
                         format="wav", just_once=True, key="gravador")
    if audio and audio.get("bytes"):
        try:
            r = sr.Recognizer()
            with sr.AudioFile(io.BytesIO(audio["bytes"])) as fonte:
                falado = r.recognize_google(r.record(fonte), language="pt-BR")
            st.session_state.entrada = (st.session_state.get("entrada", "") + "\n" + falado).strip()
            st.success(f"Entendi: **{falado}**. Confira abaixo e toque em Adicionar.")
        except Exception:
            st.error("Não consegui entender o áudio. Tente de novo, falando 'mais' entre um item e outro.")


def aba_lista_de_pecas():
    """Conteúdo da aba. Pode ser chamada dentro de qualquer st.tabs do sistema."""
    st.session_state.setdefault("itens", [])
    st.session_state.setdefault("seq", 0)
    st.session_state.setdefault("rede", {})
    if motor is None:
        st.error("Arquivo 'motor_pecas.py' não encontrado na raiz do projeto (junto do app.py).")
        return
    if not MODELO.exists():
        st.error("Arquivo 'lista_peças.xlsx' não encontrado na pasta do projeto.")
        return
    catalogo = catalogo_da_ficha(MODELO.stat().st_mtime)
    por_cod = {p["code"]: p for p in catalogo}

    with st.expander("Dados do cliente (opcional)"):
        c1, c2, c3 = st.columns(3)
        dados = {
            "cliente": c1.text_input("Nome do cliente"),
            "cod_cliente": c2.text_input("Código do cliente"),
            "os": c3.text_input("Nº da OS"),
            "endereco": st.text_input("Endereço"),
            "data": st.date_input("Data", datetime.date.today(), format="DD/MM/YYYY").strftime("%d/%m/%Y"),
        }

    with st.expander("📏 Tabela de equivalência (Multicamada x Aço x Cobre)"):
        st.table([{"Multicamada": f"{m} mm", "Aço": aco, "Cobre": f"{c} mm"} for m, aco, c in motor.EQUIVALENCIA])

    st.subheader("1. Adicione as peças")
    escrever, clicar = st.tabs(["✍️ Escrever ou falar", "👆 Escolher na lista"])
    with escrever:
        if st.session_state.rede:
            a, b = st.columns([5, 1])
            a.info("Rede em uso: " + motor.nome_da_rede(st.session_state.rede))
            b.button("Trocar rede", on_click=esquecer_rede)
        else:
            st.caption("Comece citando a rede (ex.: 'rede multi 20') e as próximas peças seguem essa bitola.")
        ouvir_microfone()
        st.text_area("Um item por linha (ou separado por vírgula)", key="entrada", height=140,
                     placeholder="25m tubo multi 20\n10 suporte multi 20\n2 joelho multi 20\n1 registro esfera meia")
        st.button("➕ Adicionar à lista", type="primary", on_click=adicionar_texto, args=(catalogo,))
        st.caption("Pode escrever do jeito que fala: joelho, tê, meia, três quartos. "
                   "Sem número, conta 1. Use 'm' para metros.")
    with clicar:
        grupo = st.selectbox("Material ou tipo", list(GRUPOS))
        codigos = [p["code"] for p in catalogo if GRUPOS[grupo](p)]
        with st.form("escolha", clear_on_submit=True):
            codigo = st.selectbox("Peça (digite para procurar)", codigos, index=None,
                                  format_func=lambda c: f"{por_cod[c]['desc']}  ({c})")
            a, b = st.columns(2)
            qtd = a.number_input("Quantidade", min_value=1.0, value=1.0, step=1.0, format="%g")
            unid = b.radio("Unidade", ["un", "m"], horizontal=True)
            if st.form_submit_button("➕ Adicionar", type="primary") and codigo:
                novo_item(qtd=qtd, unid=unid, code=codigo, pedido=por_cod[codigo]["desc"],
                          status="ok", opcoes=[codigo], aviso="")

    itens = st.session_state.itens
    if not itens:
        st.info("A lista está vazia.")
        return

    st.subheader("2. Confira")
    pendentes = sum(i["status"] == "escolher" for i in itens)
    if pendentes:
        st.warning(f"Falta escolher {pendentes} item(ns) marcado(s) com ❓.")
    st.caption("↕️ A ordem abaixo é a ordem do texto e da planilha. Use ⏫ (primeiro), 🔼 (subir) e 🔽 (descer) para reordenar.")
    for pos, item in enumerate(itens):
        with st.container(border=True):
            a, b, t, u, v, c = st.columns([6, 2, 1, 1, 1, 1])
            nome = por_cod[item["code"]]["desc"] if item["code"] else item["pedido"]
            a.markdown(f"**{pos + 1}.** {ICONE[item['status']]} **{nome}**")
            a.caption(" · ".join(x for x in (item["code"] or "sem código", f"você pediu: {item['pedido']}",
                                             item["aviso"]) if x))
            item["qtd"] = b.number_input(f"Qtd. ({item['unid']})", min_value=0.01, value=float(item["qtd"]),
                                         step=1.0, format="%g", key=f"q{item['id']}")
            t.button("⏫", key=f"top{item['id']}", on_click=mover, args=(item["id"], "topo"),
                     help="Colocar em primeiro lugar", disabled=pos == 0)
            u.button("🔼", key=f"up{item['id']}", on_click=mover, args=(item["id"], "cima"),
                     help="Subir uma posição", disabled=pos == 0)
            v.button("🔽", key=f"dn{item['id']}", on_click=mover, args=(item["id"], "baixo"),
                     help="Descer uma posição", disabled=pos == len(itens) - 1)
            c.button("🗑️", key=f"d{item['id']}", on_click=remover, args=(item["id"],), help="Remover")
            if item["status"] != "ok" and (item["opcoes"] or item["status"] == "escolher"):
                chave = f"s{item['id']}"
                st.selectbox("Qual é a peça certa?", item["opcoes"] + ["FORA"], index=None, key=chave,
                             placeholder="Escolha aqui", on_change=escolher, args=(item, chave),
                             format_func=lambda x: "Nenhuma: enviar como OUTROS" if x == "FORA"
                             else f"{por_cod[x]['desc']}  ({x})")

    # lembretes de obra: só avisam, nunca incluem peça sozinhos
    pecas = [por_cod[i["code"]] for i in itens if i["code"]]
    for p in {m for x in pecas if x["familia"] == "tubo" and x["material"] == "multi" for m in x["medidas"]}:
        tem = {x["familia"] for x in pecas if p in x["medidas"]}
        falta = [n for n, f in (("suporte", "suporte"), ("conector", "conector")) if f not in tem]
        if falta:
            st.info(f"Lembrete: tubo multicamada {p} mm sem {' nem '.join(falta)} na lista.")
    st.button("Limpar lista", on_click=limpar)

    st.subheader("3. Copie ou baixe")
    if any(i["status"] == "escolher" for i in itens):
        st.info("Escolha os itens ❓ para liberar o texto e a planilha.")
        return
    texto = motor.gerar_texto(itens, catalogo, dados)
    st.code(texto, language=None)
    a, b = st.columns(2)
    with a:
        botao_copiar_customizado(texto, "lista_pecas_txt", "📋 Copiar texto")
    sufixo = re.sub(r"[^\w-]+", "_", dados["cliente"]).strip("_")
    b.download_button("📥 Baixar planilha", motor.gerar_excel(itens, catalogo, MODELO, dados),
                      file_name=f"Lista_{sufixo or 'de_Pecas'}.xlsx", use_container_width=True,
                      mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def renderizar(aba):
    """Aba 📦 Lista de Peças. Para alterar esta aba, edite somente este arquivo."""
    with aba:
        cabecalho_pagina("Lista de Peças", "Monte a lista, copie o texto ou baixe a planilha")
        aba_lista_de_pecas()
