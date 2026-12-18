import os
import re
import uuid
import base64
import html as html_lib
import json
import pandas as pd
import numpy as np
import requests
import streamlit as st
import streamlit.components.v1 as components
import altair as alt
from datetime import datetime, timedelta
from io import BytesIO
from PIL import Image
from fpdf import FPDF
import tempfile

# --- FORÇAR TEMA CLARO GLOBALMENTE NO STREAMLIT ---
os.makedirs(".streamlit", exist_ok=True)
with open(".streamlit/config.toml", "w", encoding="utf-8") as f:
    f.write(
        '[theme]\n'
        'base="light"\n'
        'primaryColor="#0055A5"\n'
        'backgroundColor="#FFFFFF"\n'
        'secondaryBackgroundColor="#F1F5FA"\n'
        'textColor="#1B2A3A"\n'
    )

# --- CONFIGURAÇÃO GLOBAL DA PÁGINA ---
st.set_page_config(
    page_title="Agenda do Consultor Consigaz", 
    page_icon="⚙️", 
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- CONEXÃO COM O SUPABASE ---
from supabase import create_client, Client

def _criar_cliente_supabase(url, key):
    """Cria o cliente com limite de 30s por consulta (se a versão da biblioteca não suportar, usa o padrão)."""
    try:
        from supabase.lib.client_options import ClientOptions
        return create_client(url, key, options=ClientOptions(postgrest_client_timeout=30))
    except Exception:
        return create_client(url, key)

@st.cache_resource
def init_supabase() -> Client:
    try:
        url = st.secrets["supabase"]["URL"]
        key = st.secrets["supabase"]["KEY"]
        return _criar_cliente_supabase(url, key)
    except Exception as e:
        st.error(f"❌ Erro ao conectar ao banco de dados Supabase: {e}")
        st.stop()

supabase = init_supabase()

# --- CAMADA DE PERSISTÊNCIA NA NUVEM (SUPABASE) ---
def carregar_banco_usuarios():
    try:
        res = supabase.table("usuarios").select("*").execute()
        dados = {}
        for row in res.data:
            dados[row["usuario"]] = {
                "senha": row["senha"],
                "nivel_acesso": row.get("nivel_acesso", "convencional"),
                "precisa_trocar_senha": row.get("precisa_trocar_senha", False)
            }
        
        if "admin" not in dados:
            supabase.table("usuarios").insert({
                "usuario": "admin", 
                "senha": "admin", 
                "nivel_acesso": "admin", 
                "precisa_trocar_senha": False
            }).execute()
            dados["admin"] = {"senha": "admin", "nivel_acesso": "admin", "precisa_trocar_senha": False}
        return dados
    except Exception as e:
        st.error(f"Erro ao carregar usuários: {e}")
        return {"admin": {"senha": "admin", "nivel_acesso": "admin", "precisa_trocar_senha": False}}

def salvar_usuario(usuario, senha, nivel_acesso="convencional", precisa_trocar=False):
    try:
        usuario_norm = str(usuario).strip().lower()
        if usuario_norm == "admin":
            nivel_acesso = "admin"
        payload = {
            "usuario": usuario_norm,
            "senha": senha,
            "nivel_acesso": nivel_acesso,
            "precisa_trocar_senha": precisa_trocar
        }
        supabase.table("usuarios").upsert(payload).execute()
        return True
    except Exception as e:
        st.error(f"Erro ao salvar usuário: {e}")
        return False

def alterar_usuario(usuario_atual_nome, novo_usuario_nome, novo_nivel_acesso, dados_atual):
    try:
        usuario_atual_nome = str(usuario_atual_nome).strip().lower()
        novo_usuario_nome = str(novo_usuario_nome).strip().lower()
        if not novo_usuario_nome:
            return False, "Informe um nome de usuário válido."

        if usuario_atual_nome == "admin":
            novo_usuario_nome = "admin"
            novo_nivel_acesso = "admin"

        senha_atual = dados_atual.get("senha", "123456")
        precisa_trocar = bool(dados_atual.get("precisa_trocar_senha", False))

        if novo_usuario_nome != usuario_atual_nome:
            existente = supabase.table("usuarios").select("usuario").eq("usuario", novo_usuario_nome).execute()
            if existente.data:
                return False, f"O usuário '{novo_usuario_nome}' já está cadastrado no sistema."

            supabase.table("usuarios").insert({
                "usuario": novo_usuario_nome,
                "senha": senha_atual,
                "nivel_acesso": novo_nivel_acesso,
                "precisa_trocar_senha": precisa_trocar
            }).execute()

            supabase.table("notas").update({"usuario": novo_usuario_nome}).eq("usuario", usuario_atual_nome).execute()
            supabase.table("acompanhamento").update({"usuario": novo_usuario_nome}).eq("usuario", usuario_atual_nome).execute()
            supabase.table("usuarios").delete().eq("usuario", usuario_atual_nome).execute()
        else:
            supabase.table("usuarios").update({
                "nivel_acesso": novo_nivel_acesso
            }).eq("usuario", usuario_atual_nome).execute()

        return True, ""
    except Exception as e:
        return False, f"Erro ao alterar usuário: {e}"

def remover_usuario(usuario):
    if str(usuario).strip().lower() == "admin":
        st.error("⛔ O usuário master 'admin' não pode ser excluído.")
        return False
    try:
        supabase.table("usuarios").delete().eq("usuario", usuario).execute()
        supabase.table("notas").delete().eq("usuario", usuario).execute()
        supabase.table("acompanhamento").delete().eq("usuario", usuario).execute()
        return True
    except Exception as e:
        st.error(f"Erro ao remover usuário: {e}")
        return False

def carregar_banco_notas(usuario):
    try:
        res = supabase.table("notas").select("*").eq("usuario", usuario).execute()
        notas = {}
        for row in res.data:
            notas[row["id"]] = {
                "titulo": row["titulo"],
                "cliente": row["cliente"],
                "texto": row["texto"],
                "data_modificacao": row["data_modificacao"]
            }
        return notas
    except Exception as e:
        st.error(f"Erro ao carregar notas: {e}")
        return {}

def salvar_nota(nota_id, usuario, titulo, cliente, texto):
    try:
        data_mod = datetime.now().strftime("%d/%m/%Y %H:%M")
        payload = {
            "id": nota_id,
            "usuario": usuario,
            "titulo": titulo,
            "cliente": cliente,
            "texto": texto,
            "data_modificacao": data_mod
        }
        supabase.table("notas").upsert(payload).execute()
        return True
    except Exception as e:
        st.error(f"Erro ao salvar nota: {e}")
        return False

def apagar_nota(nota_id):
    try:
        supabase.table("notas").delete().eq("id", nota_id).execute()
        return True
    except Exception as e:
        st.error(f"Erro ao apagar nota: {e}")
        return False

# --- FUNÇÕES DE PERSISTÊNCIA: CONTRATOS, VENDAS & PROSPECTS ---
def parse_valor_moeda(val_raw):
    txt = " ".join(str(val_raw or "").split()).strip()
    if not txt:
        return None
    sem_rs = re.sub(r'^r\$\s*', '', txt, flags=re.IGNORECASE).strip()
    if not any(ch.isdigit() for ch in sem_rs):
        return None
    if re.match(r'^[\d.,]+$', sem_rs):
        try:
            if ',' in sem_rs and '.' in sem_rs:
                return float(sem_rs.replace('.', '').replace(',', '.'))
            elif ',' in sem_rs:
                return float(sem_rs.replace(',', '.'))
            elif '.' in sem_rs:
                partes = sem_rs.split('.')
                if len(partes[-1]) == 3 and len(partes) > 1:
                    return float(sem_rs.replace('.', ''))
                return float(sem_rs)
            else:
                return float(sem_rs)
        except ValueError:
            return None
    return None

def formatar_moeda_brl(valor_float):
    formatado = f"{float(valor_float):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatado}"

def formatar_valor_proposta(val_raw):
    txt = " ".join(str(val_raw or "").split()).strip()
    if not txt:
        return ""
    num = parse_valor_moeda(txt)
    if num is not None:
        return formatar_moeda_brl(num)
    sem_rs = re.sub(r'^r\$\s*', '', txt, flags=re.IGNORECASE).strip()
    return f"R$ {sem_rs}"

def _extrair_metadados_obs(obs_raw):
    txt = str(obs_raw or "")
    comissao_extraida = ""
    val_prop_extraido = ""
    cidade_extraida = ""

    m_com = re.search(r'\[\[COMISSAO:(20%|10%)\]\]', txt)
    if m_com:
        comissao_extraida = m_com.group(1)
        txt = re.sub(r'\s*\[\[COMISSAO:(?:20%|10%)\]\]', '', txt)

    m_val = re.search(r'\[\[VAL_PROP:(.*?)\]\]', txt)
    if m_val:
        val_prop_extraido = m_val.group(1).strip()
        txt = re.sub(r'\s*\[\[VAL_PROP:.*?\]\]', '', txt)

    m_cid = re.search(r'\[\[CIDADE:(.*?)\]\]', txt)
    if m_cid:
        cidade_extraida = m_cid.group(1).strip()
        txt = re.sub(r'\s*\[\[CIDADE:.*?\]\]', '', txt)

    return txt.strip(), comissao_extraida, val_prop_extraido, cidade_extraida

def _anexar_metadados_obs(obs_limpa, comissao="", valor_proposta="", cidade=""):
    partes = []
    base = str(obs_limpa or "").strip()
    if base:
        partes.append(base)
    com_clean = str(comissao or "").strip()
    if com_clean in ("20%", "10%"):
        partes.append(f"[[COMISSAO:{com_clean}]]")
    val_clean = str(valor_proposta or "").strip()
    if val_clean:
        partes.append(f"[[VAL_PROP:{val_clean}]]")
    cid_clean = str(cidade or "").strip()
    if cid_clean:
        partes.append(f"[[CIDADE:{cid_clean}]]")
    return "\n".join(partes).strip()

# --- COMODATO (CILINDROS E TANQUES): REATIVAÇÃO DE CLIENTES E CONSUMO EXTRA ---
CATALOGO_COMODATO = {
    "P13": 13, "P20": 20, "P45": 45,
    "B100": 100, "B125": 125, "B190": 190, "B500": 500,
    "B1000": 1000, "B2000": 2000, "B2500": 2500, "B4000": 4000, "B60000": 60000,
}
TIPOS_COMODATO = ("reativacao", "consumo_extra")

# Cores dos status (emoji usado nas abas antigas -> cor da barra lateral do cartão)
EMOJI_PARA_HEX = {
    "🔴": "#EF4444", "🟠": "#F97316", "🟡": "#EAB308", "🟢": "#22C55E",
    "🔵": "#2563EB", "🟣": "#8B5CF6", "💠": "#38BDF8", "🟤": "#92400E",
    "⚫": "#334155", "⚪": "#94A3B8",
}

def renderizar_legenda_status(lista_status, dict_cores, dict_hex=None):
    """Legenda de status com marcador colorido (mesma cor da barra lateral dos cartões)."""
    dict_hex = dict_hex or {}
    for st_name in lista_status:
        cor_hex = dict_hex.get(st_name) or EMOJI_PARA_HEX.get(dict_cores.get(st_name, ""), "#94A3B8")
        st.markdown(
            f'<div style="margin:2px 0;"><span style="display:inline-block;width:11px;height:11px;border-radius:50%;'
            f'background:{html_lib.escape(str(cor_hex))};margin-right:7px;vertical-align:middle;"></span>'
            f'<b>{html_lib.escape(str(st_name))}</b></div>',
            unsafe_allow_html=True,
        )

def _extrair_comodato_obs(obs_raw):
    """Separa o texto das observações da etiqueta [[COMODATO:P13:2;B1000:1]] (gravada na coluna 'observacoes')."""
    txt = str(obs_raw or "")
    comodato = ""
    m = re.search(r'\[\[COMODATO:(.*?)\]\]', txt)
    if m:
        comodato = m.group(1).strip()
        txt = re.sub(r'\s*\[\[COMODATO:.*?\]\]', '', txt)
    return txt.strip(), comodato

def _anexar_comodato_obs(obs_limpa, comodato=""):
    base = str(obs_limpa or "").strip()
    com = str(comodato or "").strip()
    if not com:
        return base
    tag = f"[[COMODATO:{com}]]"
    return f"{base}\n{tag}" if base else tag

def parse_comodato(comodato_str):
    """'P13:2;B1000:1' -> [('P13', 2), ('B1000', 1)]"""
    itens = []
    for parte in str(comodato_str or "").split(";"):
        if ":" not in parte:
            continue
        modelo, qtd_raw = parte.split(":", 1)
        modelo = modelo.strip().upper()
        try:
            qtd = int(str(qtd_raw).strip())
        except ValueError:
            continue
        if modelo and qtd > 0:
            itens.append((modelo, qtd))
    return itens

def serializar_comodato(itens):
    return ";".join(f"{m}:{int(q)}" for m, q in itens if int(q) > 0)

def calcular_volume_kg(comodato_str):
    """Soma (quantidade x kg do modelo) de todos os itens do comodato."""
    return sum(CATALOGO_COMODATO.get(m, 0) * q for m, q in parse_comodato(comodato_str))

def formatar_kg(valor):
    try:
        return f"{int(round(float(valor))):,}".replace(",", ".") + " kg"
    except (TypeError, ValueError):
        return "0 kg"

def resumo_comodato(comodato_str):
    return " + ".join(f"{q}x {m}" for m, q in parse_comodato(comodato_str))

def _processar_rows_acompanhamento(rows):
    dados = {}
    cache_vig = st.session_state.get("vigencia_local_cache", {})
    cache_val = st.session_state.get("valor_proposta_local_cache", {})
    cache_com = st.session_state.get("comissao_local_cache", {})
    cache_cid = st.session_state.get("cidade_local_cache", {})
    for row in (rows or []):
        obs_sem_comodato, comodato_obs = _extrair_comodato_obs(row.get("observacoes", ""))
        row["comodato"] = comodato_obs
        obs_limpa, com_obs, val_obs, cid_obs = _extrair_metadados_obs(obs_sem_comodato)
        row["observacoes"] = obs_limpa

        if row.get("vigencia") is None:
            row["vigencia"] = cache_vig.get(row["id"], "")

        val_db = str(row.get("valor_proposta") or "").strip()
        if not val_db:
            val_db = val_obs or cache_val.get(row["id"], "")
        row["valor_proposta"] = val_db

        com_db = str(row.get("comissao") or "").strip()
        if not com_db:
            com_db = com_obs or cache_com.get(row["id"], "")
        row["comissao"] = com_db

        cid_db = str(row.get("cidade") or "").strip()
        if not cid_db:
            cid_db = cid_obs or cache_cid.get(row["id"], "")
        row["cidade"] = cid_db

        dados[row["id"]] = row
    return dados

def carregar_acompanhamento(usuario, tipo):
    try:
        res = supabase.table("acompanhamento").select("*").eq("usuario", usuario).eq("tipo", tipo).execute()
        return _processar_rows_acompanhamento(res.data)
    except Exception:
        return {}

def carregar_acompanhamento_usuarios(usuarios_lista, tipo):
    if not usuarios_lista:
        return {}
    try:
        res = supabase.table("acompanhamento").select("*").eq("tipo", tipo).in_("usuario", list(usuarios_lista)).execute()
        return _processar_rows_acompanhamento(res.data)
    except Exception:
        try:
            res = supabase.table("acompanhamento").select("*").eq("tipo", tipo).execute()
            usuarios_set = set(usuarios_lista)
            rows_filtradas = [r for r in (res.data or []) if r.get("usuario") in usuarios_set]
            return _processar_rows_acompanhamento(rows_filtradas)
        except Exception:
            return {}

def salvar_acompanhamento(id_reg, usuario, tipo, codigo_cliente, nome_cliente, status, ano, mes, observacoes="", vigencia="", valor_proposta="", comissao="", cidade="", comodato=""):
    data_mod = datetime.now().strftime("%d/%m/%Y %H:%M")
    obs_limpa, _, _, _ = _extrair_metadados_obs(observacoes)
    obs_limpa, _ = _extrair_comodato_obs(obs_limpa)
    obs_limpa = _anexar_comodato_obs(obs_limpa, comodato)
    com_clean = str(comissao or "").strip()
    val_clean = str(valor_proposta or "").strip()
    cid_clean = str(cidade or "").strip()

    payload = {
        "id": id_reg,
        "usuario": usuario,
        "tipo": tipo,
        "codigo_cliente": codigo_cliente,
        "nome_cliente": nome_cliente,
        "status": status,
        "ano": int(ano),
        "mes": int(mes),
        "observacoes": obs_limpa,
        "vigencia": vigencia,
        "valor_proposta": val_clean,
        "comissao": com_clean,
        "cidade": cid_clean,
        "data_modificacao": data_mod
    }
    try:
        supabase.table("acompanhamento").upsert(payload).execute()
        if "vigencia_local_cache" in st.session_state:
            st.session_state["vigencia_local_cache"].pop(id_reg, None)
        if "valor_proposta_local_cache" in st.session_state:
            st.session_state["valor_proposta_local_cache"].pop(id_reg, None)
        if "comissao_local_cache" in st.session_state:
            st.session_state["comissao_local_cache"].pop(id_reg, None)
        if "cidade_local_cache" in st.session_state:
            st.session_state["cidade_local_cache"].pop(id_reg, None)
        return True
    except Exception as e:
        err_str = str(e)
        if "42501" in err_str or "row-level security" in err_str.lower():
            st.error("❌ Permissão bloqueada no Supabase (RLS ativo). Execute no SQL Editor do Supabase: `ALTER TABLE acompanhamento DISABLE ROW LEVEL SECURITY;`")
            return False
        # Tenta salvar sem 'cidade' caso a coluna ainda não exista, persistindo cidade nas observações do Supabase
        try:
            payload_sem_cid = {k: v for k, v in payload.items() if k != "cidade"}
            payload_sem_cid["observacoes"] = _anexar_metadados_obs(obs_limpa, cidade=cid_clean)
            supabase.table("acompanhamento").upsert(payload_sem_cid).execute()
            if "vigencia_local_cache" in st.session_state:
                st.session_state["vigencia_local_cache"].pop(id_reg, None)
            if "valor_proposta_local_cache" in st.session_state:
                st.session_state["valor_proposta_local_cache"].pop(id_reg, None)
            if "comissao_local_cache" in st.session_state:
                st.session_state["comissao_local_cache"].pop(id_reg, None)
            st.session_state.setdefault("cidade_local_cache", {})[id_reg] = cid_clean
            return True
        except Exception:
            pass
        # Tenta salvar sem 'comissao' e 'cidade'
        try:
            payload_sem_com = {k: v for k, v in payload.items() if k not in ["comissao", "cidade"]}
            payload_sem_com["observacoes"] = _anexar_metadados_obs(obs_limpa, comissao=com_clean, cidade=cid_clean)
            supabase.table("acompanhamento").upsert(payload_sem_com).execute()
            if "vigencia_local_cache" in st.session_state:
                st.session_state["vigencia_local_cache"].pop(id_reg, None)
            if "valor_proposta_local_cache" in st.session_state:
                st.session_state["valor_proposta_local_cache"].pop(id_reg, None)
            st.session_state.setdefault("comissao_local_cache", {})[id_reg] = com_clean
            st.session_state.setdefault("cidade_local_cache", {})[id_reg] = cid_clean
            return True
        except Exception:
            pass
        # Tenta salvar sem 'valor_proposta', 'comissao' e 'cidade'
        try:
            payload_sem_val = {k: v for k, v in payload.items() if k not in ["valor_proposta", "comissao", "cidade"]}
            payload_sem_val["observacoes"] = _anexar_metadados_obs(obs_limpa, comissao=com_clean, valor_proposta=val_clean, cidade=cid_clean)
            supabase.table("acompanhamento").upsert(payload_sem_val).execute()
            if "vigencia_local_cache" in st.session_state:
                st.session_state["vigencia_local_cache"].pop(id_reg, None)
            st.session_state.setdefault("valor_proposta_local_cache", {})[id_reg] = val_clean
            st.session_state.setdefault("comissao_local_cache", {})[id_reg] = com_clean
            st.session_state.setdefault("cidade_local_cache", {})[id_reg] = cid_clean
            return True
        except Exception:
            pass
        # Tenta salvar sem 'vigencia', 'valor_proposta', 'comissao' e 'cidade'
        try:
            payload_sem_extras = {k: v for k, v in payload.items() if k not in ["vigencia", "valor_proposta", "comissao", "cidade"]}
            payload_sem_extras["observacoes"] = _anexar_metadados_obs(obs_limpa, comissao=com_clean, valor_proposta=val_clean, cidade=cid_clean)
            supabase.table("acompanhamento").upsert(payload_sem_extras).execute()
            st.session_state.setdefault("vigencia_local_cache", {})[id_reg] = vigencia
            st.session_state.setdefault("valor_proposta_local_cache", {})[id_reg] = val_clean
            st.session_state.setdefault("comissao_local_cache", {})[id_reg] = com_clean
            st.session_state.setdefault("cidade_local_cache", {})[id_reg] = cid_clean
            if str(vigencia).strip():
                st.warning("⚠️ Registro salvo, mas falta a coluna 'vigencia' no Supabase. Execute no SQL Editor: `ALTER TABLE acompanhamento ADD COLUMN IF NOT EXISTS vigencia TEXT;`")
            return True
        except Exception:
            try:
                payload_fallback = {k: v for k, v in payload.items() if k not in ["observacoes", "nome_cliente", "vigencia", "valor_proposta", "comissao", "cidade"]}
                supabase.table("acompanhamento").upsert(payload_fallback).execute()
                st.session_state.setdefault("vigencia_local_cache", {})[id_reg] = vigencia
                st.session_state.setdefault("valor_proposta_local_cache", {})[id_reg] = val_clean
                st.session_state.setdefault("comissao_local_cache", {})[id_reg] = com_clean
                st.session_state.setdefault("cidade_local_cache", {})[id_reg] = cid_clean
                st.warning("⚠️ Registro salvo parcialmente. Adicione as colunas 'observacoes', 'nome_cliente', 'vigencia', 'valor_proposta', 'comissao' e 'cidade' no Supabase executando um ALTER TABLE.")
                return True
            except Exception as e2:
                st.error(f"Erro ao salvar acompanhamento: {e2}")
                return False

def apagar_acompanhamento(id_reg):
    try:
        supabase.table("acompanhamento").delete().eq("id", id_reg).execute()
        return True
    except Exception:
        return False


# --- CONSULTA CNPJ & IPCA ---
@st.cache_data(ttl=3600)
def consultar_cnpj_api(cnpj):
    try:
        cnpj_limpo = "".join(filter(str.isdigit, str(cnpj)))
        if len(cnpj_limpo) == 14:
            url = f"https://brasilapi.com.br/api/cnpj/v1/{cnpj_limpo}"
            resp = requests.get(url, timeout=5)
            if resp.status_code == 200:
                dados = resp.json()
                return {
                    "razao_social": dados.get("razao_social") or dados.get("nome_fantasia", ""),
                    "situacao_cadastral": dados.get("descricao_situacao_cadastral", "ATIVA")
                }
    except Exception:
        pass
    return None

def obter_ipca_acumulado_12m():
    """
    Consulta em tempo real o IPCA acumulado de 12 meses vigente no site oficial do IBGE
    (https://www.ibge.gov.br/explica/inflacao.php), com redundância nas APIs oficiais
    (IBGE SIDRA e Banco Central SGS). Retorna (valor_float, referencia_str) ou (None, None) em caso de erro.
    """
    meses_pt = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
        "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }

    # 1. Consulta direta em tempo real na página oficial do IBGE (Explica Inflação)
    try:
        url_ibge = "https://www.ibge.gov.br/explica/inflacao.php"
        resp = requests.get(url_ibge, headers=headers, timeout=6)
        if resp.status_code == 200 and resp.text:
            html_decodificado = html_lib.unescape(resp.text)
            html_sem_scripts = re.sub(r'<(script|style)[^>]*>.*?</\1>', ' ', html_decodificado, flags=re.IGNORECASE | re.DOTALL)
            texto_limpo = re.sub(r'<[^>]+>', ' ', html_sem_scripts)
            texto_limpo = re.sub(r'\s+', ' ', texto_limpo).strip()

            match = re.search(
                r'IPCA\s+acumulado\s+de\s+12\s+meses\s*[:\-]?\s*([0-9]+,[0-9]+)\s*%\s*([A-Za-zçÇ]{3,9}\s*/\s*[0-9]{4})?',
                texto_limpo,
                re.IGNORECASE
            )
            if match:
                val = float(match.group(1).replace(",", "."))
                periodo = (match.group(2) or "").replace(" ", "").strip()
                ref = f"{periodo} - IBGE" if periodo else "IBGE (Tempo Real)"
                return val, ref
    except Exception:
        pass

    # 2. Redundância em tempo real: API oficial SIDRA/IBGE (Tabela 1737, Variável 2265 - Acumulado 12 meses)
    try:
        url_sidra = "https://servicodados.ibge.gov.br/api/v3/agregados/1737/periodos/-1/variaveis/2265?localidades=N1[1]"
        resp_sidra = requests.get(url_sidra, headers=headers, timeout=6)
        if resp_sidra.status_code == 200:
            data = resp_sidra.json()
            resultado = data[0]["resultados"][0]
            series = resultado.get("series") or resultado.get("séries")
            serie = series[0].get("serie") or series[0].get("série")
            ultimo_periodo = sorted(serie.keys())[-1]
            val_str = str(serie[ultimo_periodo]).strip()
            if val_str and val_str not in ("-", "..", "...", "X"):
                val = float(val_str.replace(",", "."))
                if len(ultimo_periodo) == 6 and ultimo_periodo.isdigit():
                    mes_idx = int(ultimo_periodo[4:6]) - 1
                    ano_str = ultimo_periodo[0:4]
                    periodo_fmt = f"{meses_pt[mes_idx]}/{ano_str}" if 0 <= mes_idx < 12 else ultimo_periodo
                else:
                    periodo_fmt = ultimo_periodo
                return val, f"{periodo_fmt} - IBGE API"
    except Exception:
        pass

    # 3. Redundância em tempo real: API oficial Banco Central SGS (Série 13522 - IPCA Acumulado 12 meses)
    try:
        url_bcb = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.13522/dados/ultimos/1?formato=json"
        resp_bcb = requests.get(url_bcb, headers=headers, timeout=6)
        if resp_bcb.status_code == 200:
            data_bcb = resp_bcb.json()
            if data_bcb and isinstance(data_bcb, list):
                val = float(str(data_bcb[0]["valor"]).replace(",", "."))
                data_obj = datetime.strptime(data_bcb[0]["data"], "%d/%m/%Y")
                periodo_fmt = f"{meses_pt[data_obj.month - 1]}/{data_obj.year}"
                return val, f"{periodo_fmt} - BCB/IBGE"
    except Exception:
        pass

    return None, None

def formatar_ci_num(ci_str):
    digits = re.sub(r'\D', '', str(ci_str))
    if len(digits) == 9:
        return f"{digits[:3]}.{digits[3:6]}.{digits[6:]}"
    elif len(digits) == 11:
        return f"{digits[:3]}.{digits[3:6]}.{digits[6:9]}"
    elif digits:
        return ci_str.strip()
    return "000.000.000"


# --- LEITOR ROBUSTO DE ARQUIVOS (EXCEL / HTML) ---
def ler_arquivo_excel_robusto(uploaded_file):
    bytes_data = uploaded_file.getvalue()
    try:
        return pd.read_excel(BytesIO(bytes_data))
    except Exception:
        pass
    try:
        try:
            html_text = bytes_data.decode('utf-8')
        except UnicodeDecodeError:
            html_text = bytes_data.decode('ISO-8859-1', errors='ignore')
        import re
        table_match = re.search(r'<table[^>]*>(.*?)</table>', html_text, re.DOTALL | re.IGNORECASE)
        if not table_match:
            raise ValueError("Nenhuma tabela HTML encontrada.")
        table_content = table_match.group(1)
        rows = []
        for row_match in re.finditer(r'<tr[^>]*>(.*?)</tr>', table_content, re.DOTALL | re.IGNORECASE):
            row_content = row_match.group(1)
            cells = []
            for cell_match in re.finditer(r'<t[dh][^>]*>(.*?)</t[dh]>', row_content, re.DOTALL | re.IGNORECASE):
                cell_text = cell_match.group(1)
                cell_text = re.sub(r'<[^>]+>', '', cell_text)
                cell_text = cell_text.replace('&nbsp;', ' ').replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')
                cells.append(cell_text.strip())
            if cells:
                rows.append(cells)
        if not rows:
            raise ValueError("Tabela HTML extraída está vazia.")
        max_cols = max(len(r) for r in rows)
        header = rows[0]
        if len(header) < max_cols:
            header.extend([f"Col_{i}" for i in range(len(header), max_cols)])
        data_rows = []
        for r in rows[1:]:
            if len(r) < max_cols:
                r.extend([""] * (max_cols - len(r)))
            elif len(r) > max_cols:
                r = r[:max_cols]
            data_rows.append(r)
        df = pd.DataFrame(data_rows, columns=header)
        return df
    except Exception as e:
        raise ValueError(f"Formato de arquivo não suportado ou corrompido. Erro interno: {e}")


# --- GERADOR DE PDF DE RELATÓRIO FOTOGRÁFICO ---
class RelatorioPDF(FPDF):
    def __init__(self, cod_cliente="", nome_cliente="", logo_path=""):
        super().__init__()
        self.cod_cliente = cod_cliente.replace(".", "").strip().upper() if cod_cliente else ""
        self.nome_cliente = nome_cliente.strip().upper() if nome_cliente else ""
        self.logo_path = logo_path

    def header(self):
        if self.logo_path and os.path.exists(self.logo_path):
            self.image(self.logo_path, x=10, y=8, w=45)
            
        if self.page_no() == 1:
            self.set_y(10)
            self.set_font("Arial", "B", 14)
            self.set_x(60)
            self.cell(140, 8, "RELATÓRIO FOTOGRÁFICO", align="C", ln=1)
            
            info_cabecalho = f"{self.cod_cliente} | {self.nome_cliente}".strip(" |")
            if info_cabecalho:
                self.set_font("Arial", "B", 10)
                self.set_x(60)
                self.cell(140, 6, info_cabecalho, align="C", ln=1)
            
            self.set_y(35)
        else:
            self.set_y(30)

    def footer(self):
        self.set_y(-15)
        self.set_font("Arial", "I", 8)
        self.cell(0, 10, f"Página {self.page_no()}", align="C")

# --- AUXILIARES E VISUAL ---
DIRETORIO_ATUAL = os.path.dirname(os.path.abspath(__file__))
LOGO_PATH = os.path.join(DIRETORIO_ATUAL, "logo.png")  # Mantido exclusivamente para exportação em PDF
LOGO_APP_PATH = os.path.join(DIRETORIO_ATUAL, "logo_2.png")  # Novo logo exibido apenas nas telas do app
LOGO_APP_B64 = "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"

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Outfit:wght@500;600;700;800&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"], .stApp {
  font-family: 'Plus Jakarta Sans', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif !important;
  background-color: #EEF3F9 !important;
  color: #1B2A3A !important;
}

[data-testid="stHeader"] { background: transparent !important; }
#MainMenu, footer { visibility: hidden; }

/* --- TIPOGRAFIA DE TÍTULOS EM EVIDÊNCIA --- */
h1, h2, h3, .cg-title, [data-testid="stHeading"] {
  font-family: 'Outfit', 'Plus Jakarta Sans', sans-serif !important;
  letter-spacing: -0.02em !important;
  color: #0A2540 !important;
}

[data-testid="stMainBlockContainer"] h1 {
  font-size: 2rem !important;
  font-weight: 800 !important;
}

[data-testid="stMainBlockContainer"] h2 {
  font-size: 1.45rem !important;
  font-weight: 700 !important;
  color: #003366 !important;
  margin-top: 0.6rem !important;
}

[data-testid="stMainBlockContainer"] h3 {
  font-size: 1.22rem !important;
  font-weight: 700 !important;
  color: #0A2540 !important;
  padding: 0.25rem 0 0.25rem 0.8rem !important;
  border-left: 4px solid #0055A5 !important;
  margin-top: 0.4rem !important;
  margin-bottom: 0.85rem !important;
}

[data-testid="stSidebar"] h3 {
  font-family: 'Outfit', sans-serif !important;
  font-size: 0.88rem !important;
  font-weight: 800 !important;
  text-transform: uppercase !important;
  letter-spacing: 0.06em !important;
  color: #0055A5 !important;
  padding-bottom: 0.2rem !important;
  margin-bottom: 0.5rem !important;
}

/* --- NAVEGAÇÃO SUPERIOR (ABAS FIXAS) --- */
div[data-testid="stTabs"] > div[data-baseweb="tab-list"] {
  position: sticky !important;
  top: 0px !important;
  z-index: 9999 !important;
  background: rgba(255, 255, 255, 0.96) !important;
  backdrop-filter: blur(8px) !important;
  padding: 0.7rem 0.6rem 0.55rem 0.6rem !important;
  margin-bottom: 1.25rem !important;
  border-bottom: 2px solid #E2E8F0 !important;
  gap: 0.45rem !important;
}

div[data-testid="stTabs"] button[role="tab"] {
  font-family: 'Outfit', 'Plus Jakarta Sans', sans-serif !important;
  font-size: 0.98rem !important;
  font-weight: 600 !important;
  color: #475569 !important;
  background-color: #F8FAFC !important;
  border: 1px solid #E2E8F0 !important;
  border-radius: 10px !important;
  padding: 0.55rem 1.05rem !important;
  transition: all 0.18s ease !important;
}

div[data-testid="stTabs"] button[role="tab"]:hover {
  background-color: #EFF6FF !important;
  color: #0055A5 !important;
  border-color: #BFDBFE !important;
}

div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
  background: linear-gradient(135deg, #0055A5 0%, #003D7A 100%) !important;
  color: #FFFFFF !important;
  font-weight: 700 !important;
  border-color: #003D7A !important;
  box-shadow: 0 4px 12px rgba(0, 85, 165, 0.22) !important;
}

div[data-testid="stTabs"] div[data-baseweb="tab-highlight"] {
  display: none !important;
}

/* --- CONTAINER PRINCIPAL --- */
.block-container, [data-testid="stMainBlockContainer"] {
  max-width: 1460px !important;
  margin: 1.1rem auto 2rem auto !important;
  padding: 1.7rem 2.3rem 2.4rem 2.3rem !important;
  background: #FFFFFF !important;
  border-radius: 18px !important;
  border: 1px solid #E2E8F0 !important;
  box-shadow: 0 2px 6px rgba(10, 37, 64, 0.04), 0 12px 32px rgba(10, 37, 64, 0.07) !important;
}

/* --- CABEÇALHO EXECUTIVO CONSIGAZ --- */
.cg-header { 
  display: flex; 
  align-items: center; 
  gap: 1.4rem; 
  position: relative;
  padding: 1.1rem 1.4rem;
  margin-bottom: 1.75rem; 
  background: linear-gradient(135deg, #F8FBFF 0%, #EDF4FC 100%);
  border: 1px solid #D6E4F5;
  border-radius: 14px;
  box-shadow: 0 2px 10px rgba(0, 85, 165, 0.05);
}
.cg-header::after { 
  content: ""; 
  position: absolute; 
  left: 1.4rem; 
  bottom: -1px; 
  width: 150px; 
  height: 4px; 
  border-radius: 4px; 
  background: linear-gradient(90deg, #0055A5 0%, #F28C28 100%); 
}

.cg-logo-wrapper {
  background: #FFFFFF;
  padding: 8px 14px;
  border-radius: 12px;
  box-shadow: 0 3px 10px rgba(10, 37, 64, 0.07);
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1px solid #E2E8F0;
  flex-shrink: 0;
}
.cg-logo { height: 50px; max-width: 100%; width: auto; display: block; object-fit: contain; }
.cg-header-sep { width: 2px; align-self: stretch; background: linear-gradient(180deg, #CBD5E1 0%, #E2E8F0 100%); }
.cg-title { 
  font-family: 'Outfit', sans-serif !important;
  font-size: 1.82rem !important; 
  font-weight: 800 !important; 
  line-height: 1.18 !important; 
  color: #0A2540 !important; 
  letter-spacing: -0.025em !important;
}
.cg-subtitle { 
  font-size: 0.95rem !important; 
  margin-top: 0.28rem !important; 
  color: #475569 !important; 
  font-weight: 500 !important; 
}

/* --- BARRA LATERAL --- */
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #FFFFFF 0%, #F8FAFC 100%) !important;
  border-right: 1px solid #E2E8F0 !important;
}
.cg-side-brand { 
  padding: 0.9rem 0.6rem 1.2rem 0.6rem; 
  margin-bottom: 1rem; 
  border-bottom: 1px solid #E2E8F0; 
  text-align: center;
}
.cg-side-logo-wrapper {
  background: #FFFFFF;
  padding: 8px 14px;
  border-radius: 12px;
  display: inline-block;
  border: 1px solid #E2E8F0;
  box-shadow: 0 3px 10px rgba(10, 37, 64, 0.06);
}
.cg-side-logo { height: 36px; max-width: 100%; width: auto; display: inline-block; object-fit: contain; }
.cg-side-name { 
  margin-top: 0.65rem; 
  font-family: 'Outfit', sans-serif !important;
  font-size: 0.74rem; 
  font-weight: 700; 
  color: #0055A5 !important; 
  letter-spacing: 0.09em; 
  text-transform: uppercase; 
}

.cg-user-card {
  background: #F0F7FF;
  border: 1px solid #BFDBFE;
  border-left: 4px solid #0055A5;
  border-radius: 10px;
  padding: 0.65rem 0.85rem;
  margin-bottom: 0.75rem;
}
.cg-user-name {
  font-size: 0.88rem;
  font-weight: 700;
  color: #0A2540;
}
.cg-user-role {
  font-size: 0.76rem;
  font-weight: 600;
  color: #0055A5;
  margin-top: 2px;
}

/* --- BOTÕES PADRÃO --- */
div.stButton > button,
div.stFormSubmitButton > button,
div.stDownloadButton > button {
  width: 100%;
  padding: 0.62rem 0.85rem !important;
  border-radius: 10px !important;
  font-family: 'Plus Jakarta Sans', sans-serif !important;
  font-weight: 700 !important;
  transition: all 0.2s ease !important;
}

div.stButton > button[kind="primary"],
div.stFormSubmitButton > button[kind="primary"],
div.stDownloadButton > button {
  background: linear-gradient(135deg, #0055A5 0%, #003F7F 100%) !important;
  color: #FFFFFF !important;
  border: none !important;
  box-shadow: 0 3px 10px rgba(0, 85, 165, 0.22) !important;
}

div.stButton > button[kind="primary"]:hover,
div.stFormSubmitButton > button[kind="primary"]:hover,
div.stDownloadButton > button:hover {
  transform: translateY(-2px) !important;
  box-shadow: 0 6px 16px rgba(0, 85, 165, 0.3) !important;
}

div.stButton > button[kind="secondary"] {
  background-color: #FFFFFF !important;
  color: #0A2540 !important;
  border: 1px solid #CBD5E1 !important;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.05) !important;
}

div.stButton > button[kind="secondary"]:hover {
  transform: translateY(-2px) !important;
  background-color: #F0F7FF !important;
  border-color: #0055A5 !important;
  color: #0055A5 !important;
  box-shadow: 0 4px 12px rgba(0, 85, 165, 0.14) !important;
}

/* --- PAINEL DE BOTÕES KPI DA AGENDA DE OCORRÊNCIAS (MESMO LAYOUT DOS CARDS DE MÉTRICAS) --- */
.element-container:has(.cg-kpi-marker) + .element-container [data-testid="stHorizontalBlock"],
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] [data-testid="stHorizontalBlock"] {
  gap: 0.85rem !important;
  margin-top: 0.35rem !important;
  margin-bottom: 0.5rem !important;
}

.element-container:has(.cg-kpi-marker) + .element-container div.stButton > button,
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] div.stButton > button {
  min-height: 92px !important;
  padding: 0.8rem 1rem !important;
  border-radius: 12px !important;
  display: flex !important;
  flex-direction: column !important;
  align-items: flex-start !important;
  justify-content: center !important;
  text-align: left !important;
  transition: all 0.2s ease !important;
}

/* Cartões Inativos com o mesmo layout limpo dos cards de métrica */
.element-container:has(.cg-kpi-marker) + .element-container div.stButton > button[kind="secondary"],
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] div.stButton > button[kind="secondary"] {
  background: #F8FAFC !important;
  border: 1px solid #E2E8F0 !important;
  border-top: 3px solid #0055A5 !important;
  color: #0A2540 !important;
  box-shadow: none !important;
}

.element-container:has(.cg-kpi-marker) + .element-container div.stButton > button[kind="secondary"]:hover,
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] div.stButton > button[kind="secondary"]:hover {
  transform: translateY(-2px) !important;
  background: #F0F7FF !important;
  border-color: #BFDBFE !important;
  border-top: 3px solid #0055A5 !important;
  box-shadow: 0 4px 12px rgba(0, 85, 165, 0.12) !important;
}

/* Cartão Ativo (Filtro Selecionado) */
.element-container:has(.cg-kpi-marker) + .element-container div.stButton > button[kind="primary"],
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] div.stButton > button[kind="primary"] {
  background: linear-gradient(135deg, #0055A5 0%, #003F7F 100%) !important;
  border: 1px solid #003F7F !important;
  border-top: 3px solid #F28C28 !important;
  color: #FFFFFF !important;
  box-shadow: 0 6px 16px rgba(0, 85, 165, 0.24) !important;
  transform: translateY(-1px) !important;
}

.element-container:has(.cg-kpi-marker) + .element-container div.stButton > button[kind="primary"] p,
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] div.stButton > button[kind="primary"] p {
  color: #FFFFFF !important;
}

/* Rótulo no topo (1ª linha) e Número em evidência embaixo (2ª linha), igual ao st.metric */
.element-container:has(.cg-kpi-marker) + .element-container div.stButton > button p:first-child,
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] div.stButton > button p:first-child {
  font-family: 'Plus Jakarta Sans', sans-serif !important;
  font-size: 0.86rem !important;
  font-weight: 600 !important;
  color: #475569 !important;
  line-height: 1.25 !important;
  margin: 0 0 6px 0 !important;
  letter-spacing: 0 !important;
}

.element-container:has(.cg-kpi-marker) + .element-container div.stButton > button[kind="primary"] p:first-child,
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] div.stButton > button[kind="primary"] p:first-child {
  color: #DBEAFE !important;
}

.element-container:has(.cg-kpi-marker) + .element-container div.stButton > button p:last-child,
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] div.stButton > button p:last-child {
  font-family: 'Outfit', sans-serif !important;
  font-size: 1.95rem !important;
  font-weight: 800 !important;
  color: #0A2540 !important;
  line-height: 1.1 !important;
  margin: 0 !important;
  letter-spacing: -0.02em !important;
}

.element-container:has(.cg-kpi-marker) + .element-container div.stButton > button[kind="primary"] p:last-child,
[data-testid="stElementContainer"]:has(.cg-kpi-marker) + [data-testid="stElementContainer"] div.stButton > button[kind="primary"] p:last-child {
  color: #FFFFFF !important;
}

/* --- CARDS DE MÉTRICAS, INPUTS E EXPANDERS (TEMA CLARO LIMPO) --- */
[data-testid="stMetric"] {
  background: #F8FAFC !important;
  border: 1px solid #E2E8F0 !important;
  border-top: 3px solid #0055A5 !important;
  border-radius: 12px !important;
  padding: 0.8rem 1rem !important;
}
[data-testid="stMetricValue"] {
  font-family: 'Outfit', sans-serif !important;
  font-weight: 800 !important;
  color: #0A2540 !important;
}

[data-testid="stExpander"] {
  background-color: #FFFFFF !important;
  border: 1px solid #CBD5E1 !important;
  border-radius: 12px !important;
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04) !important;
}

div[data-baseweb="input"] > div,
div[data-baseweb="textarea"] > div,
div[data-baseweb="select"] > div {
  border-radius: 10px !important;
  border-color: #CBD5E1 !important;
  background-color: #FFFFFF !important;
}

div[data-baseweb="input"] > div:focus-within,
div[data-baseweb="textarea"] > div:focus-within,
div[data-baseweb="select"] > div:focus-within {
  border-color: #0055A5 !important;
  box-shadow: 0 0 0 3px rgba(0, 85, 165, 0.12) !important;
}

hr {
  border-color: #E2E8F0 !important;
  margin-top: 1.15rem !important;
  margin-bottom: 1.15rem !important;
}
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

def botao_copiar_customizado(texto_para_copiar, chave_unica, label_btn="📄 Copiar Texto Completo"):
    texto_norm = str(texto_para_copiar).replace("\r\n", "\n").replace("\r", "\n")
    texto_js = json.dumps(texto_norm).replace("</", "<\\/")
    component_html = f"""
    <div style="margin-top: 5px; margin-bottom: 10px;">
        <button id="btn_{chave_unica}" onclick="copiarTexto_{chave_unica}()" style="
            background: linear-gradient(135deg, #0055A5 0%, #003F7F 100%); color: white; padding: 9px 18px; border: none;
            border-radius: 10px; font-family: 'Plus Jakarta Sans', sans-serif; font-weight: 700; font-size: 13.5px; cursor: pointer;
            display: inline-flex; align-items: center; gap: 8px; box-shadow: 0 3px 10px rgba(0,85,165,0.22);
        ">{label_btn}</button>
        <span id="msg_{chave_unica}" style="margin-left: 10px; color: #15803D; font-family: 'Plus Jakarta Sans', sans-serif; font-weight: 700; font-size: 13px; display: none;">Copiado com sucesso!</span>
    </div>
    <script>
    const TEXTO_{chave_unica} = {texto_js};

    function escapeHtml_{chave_unica}(s) {{
        return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }}

    function copiarFallback_{chave_unica}(texto) {{
        const ta = document.createElement('textarea');
        ta.value = texto;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.focus();
        ta.select();
        let ok = false;
        try {{ ok = document.execCommand('copy'); }} catch (e) {{ ok = false; }}
        document.body.removeChild(ta);
        return ok;
    }}

    function mostrarMsg_{chave_unica}(ok) {{
        const msg = document.getElementById("msg_{chave_unica}");
        msg.textContent = ok ? "Copiado com sucesso!" : "Não foi possível copiar. Selecione o texto acima e use Ctrl+C.";
        msg.style.color = ok ? "#15803D" : "#b00020";
        msg.style.display = "inline";
        setTimeout(function() {{ msg.style.display = "none"; }}, ok ? 2500 : 5000);
    }}

    async function copiarTexto_{chave_unica}() {{
        const texto = TEXTO_{chave_unica};
        let ok = false;
        try {{
            if (navigator.clipboard && navigator.clipboard.write && window.ClipboardItem) {{
                const html = '<div>' + escapeHtml_{chave_unica}(texto).replace(/\\n/g, '<br>') + '</div>';
                const item = new ClipboardItem({{
                    'text/plain': new Blob([texto], {{ type: 'text/plain' }}),
                    'text/html': new Blob([html], {{ type: 'text/html' }})
                }});
                await navigator.clipboard.write([item]);
                ok = true;
            }} else if (navigator.clipboard && navigator.clipboard.writeText) {{
                await navigator.clipboard.writeText(texto);
                ok = true;
            }}
        }} catch (e) {{
            ok = false;
        }}
        if (!ok) {{
            ok = copiarFallback_{chave_unica}(texto);
        }}
        mostrarMsg_{chave_unica}(ok);
    }}
    </script>
    """
    components.html(component_html, height=52)

@st.cache_data(show_spinner=False)
def _logo_base64(caminho):
    if LOGO_APP_B64:
        return LOGO_APP_B64
    try:
        with open(caminho, "rb") as f:
            return base64.b64encode(f.read()).decode("ascii")
    except Exception:
        return ""

def _logo_html(classe_img, classe_wrapper=""):
    b64 = _logo_base64(LOGO_APP_PATH)
    if not b64: return ""
    img_tag = f'<img class="{classe_img}" src="data:image/png;base64,{b64}" alt="Consigaz">'
    return f'<div class="{classe_wrapper}">{img_tag}</div>' if classe_wrapper else img_tag

def cabecalho_pagina(titulo, subtitulo):
    logo = _logo_html("cg-logo", "cg-logo-wrapper")
    separador = '<div class="cg-header-sep"></div>' if logo else ""
    st.markdown(
        f'<div class="cg-header">{logo}{separador}<div>'
        f'<div class="cg-title">{html_lib.escape(titulo)}</div>'
        f'<div class="cg-subtitle">{html_lib.escape(subtitulo)}</div>'
        f'</div></div>',
        unsafe_allow_html=True,
    )

# --- COMPONENTE INTERATIVO DE QUADRO KANBAN COM DRAG & DROP, MENU DE CONTEXTO E ALTURA DINÂMICA ---
def renderizar_kanban_interativo_html(tipo_acompanhamento, cards_por_mes, meses_nomes, id_editando, pending_target_id, lista_status=None, dict_cores=None, dict_hex=None):
    is_contrato = (tipo_acompanhamento == "contrato")
    is_prospect = (tipo_acompanhamento == "prospect")
    is_comodato = (tipo_acompanhamento in TIPOS_COMODATO)
    lista_status = lista_status or []
    dict_cores = dict_cores or {}
    dict_hex = dict_hex or {}
    status_options_json = json.dumps(
        [{"status": s, "cor": dict_cores.get(s, "⚪")} for s in lista_status],
        ensure_ascii=False
    )

    colunas_html = ""
    for idx_m, mes_nome in enumerate(meses_nomes):
        mes_num = idx_m + 1
        itens_mes = cards_por_mes.get(mes_num, [])
        qtd_mes = len(itens_mes)
        cards_html = ""
        for item in itens_mes:
            cid = html_lib.escape(str(item["id"]))
            st_atual = html_lib.escape(str(item.get("status", "")))
            cor = html_lib.escape(str(item["cor"]))
            cod = html_lib.escape(str(item["codigo"]))
            nome = html_lib.escape(str(item["nome"]))
            vig = html_lib.escape(str(item.get("vigencia", "") or "").strip())
            cid_prospect = html_lib.escape(str(item.get("cidade", "") or "").strip())
            usr_dono = html_lib.escape(str(item.get("usuario", "") or "").strip())
            val_prop_raw = str(item.get("valor_proposta", "") or "").strip()
            val_prop = html_lib.escape(val_prop_raw)
            comissao = str(item.get("comissao", "") or "").strip()
            is_selected = "selected-card" if str(item["id"]) == str(id_editando) else ""
            nome_div = f'<div class="kb-card-name">{nome}</div>' if nome else ""

            st_nome_item = str(item.get("status", "") or "")
            hex_cor = html_lib.escape(str(dict_hex.get(st_nome_item) or EMOJI_PARA_HEX.get(cor, "#94A3B8")))
            card_attrs = f' style="border-left:4px solid {hex_cor}"'
            if is_comodato:
                resumo_tt = html_lib.escape(str(item.get("comodato_resumo", "") or ""))
                card_attrs = f' style="border-left:4px solid {hex_cor}" title="{resumo_tt}"'

            partes_meta = []
            if usr_dono:
                partes_meta.append(f'<div class="kb-card-meta kb-card-user">👤 {usr_dono}</div>')

            if is_contrato and vig:
                partes_meta.append(f'<div class="kb-card-meta kb-card-vig">📅 {vig}</div>')
            elif is_prospect and cid_prospect:
                partes_meta.append(f'<div class="kb-card-meta kb-card-vig">📍 {cid_prospect}</div>')
            elif not is_contrato and not is_prospect and not is_comodato:
                if val_prop:
                    partes_meta.append(f'<div class="kb-card-meta kb-card-val-neutro">💰 {val_prop}</div>')
                if comissao in ("20%", "10%"):
                    classe_com = "kb-card-val-verde" if comissao == "20%" else "kb-card-val-amarelo"
                    val_num = parse_valor_moeda(val_prop_raw)
                    if val_num is not None:
                        perc = 0.20 if comissao == "20%" else 0.10
                        val_com_fmt = html_lib.escape(formatar_moeda_brl(val_num * perc))
                        partes_meta.append(
                            f'<div class="kb-card-meta {classe_com}">💵 {val_com_fmt}</div>'
                        )
                    else:
                        partes_meta.append(
                            f'<div class="kb-card-meta {classe_com}">💵 {html_lib.escape(comissao)}</div>'
                        )

            st_txt = html_lib.escape(st_nome_item)
            if st_txt:
                partes_meta.insert(0, f'<div class="kb-card-meta kb-card-status" style="background:{hex_cor}26;border:1px solid {hex_cor}">{st_txt}</div>')
            if is_comodato:
                kg_txt = html_lib.escape(formatar_kg(item.get("volume_kg", 0) or 0))
                partes_meta.insert(1, f'<div class="kb-card-meta kb-card-kg">⚖️ {kg_txt}</div>')

            meta_div = f'<div class="kb-card-meta-group">{"".join(partes_meta)}</div>' if partes_meta else ""

            cards_html += f"""
            <div class="kb-card {is_selected}" draggable="true" data-id="{cid}" data-status="{st_atual}"{card_attrs}
                 ondragstart="handleDragStart(event, '{cid}')"
                 ondragend="handleDragEnd(event)"
                 onclick="handleCardClick(event, '{cid}')"
                 oncontextmenu="handleCardContextMenu(event, '{cid}')">
                <div class="kb-card-top">{cod}</div>
                {nome_div}
                {meta_div}
            </div>
            """
        colunas_html += f"""
        <div class="kb-col" data-mes="{mes_num}"
             ondragenter="handleDragEnter(event)"
             ondragover="handleDragOver(event)"
             ondragleave="handleDragLeave(event)"
             ondrop="handleDrop(event, {mes_num})">
            <div class="kb-col-header">
                <span class="kb-col-title">{html_lib.escape(mes_nome)}</span>
                <span class="kb-col-count">{qtd_mes}</span>
            </div>
            <div class="kb-col-body">
                {cards_html}
            </div>
        </div>
        """

    def _estimar_altura_card(item):
        nome_txt = str(item.get("nome", "") or "").strip()
        val_txt = str(item.get("valor_proposta", "") or "").strip()
        com_txt = str(item.get("comissao", "") or "").strip()
        tem_usr = bool(str(item.get("usuario", "") or "").strip())
        tem_vig = is_contrato and bool(str(item.get("vigencia", "") or "").strip())
        tem_cid = is_prospect and bool(str(item.get("cidade", "") or "").strip())
        tem_val = (not is_contrato and not is_prospect) and bool(val_txt)
        tem_com = (not is_contrato and not is_prospect) and (com_txt in ("20%", "10%"))
        alt = 42
        if nome_txt:
            linhas_nome = max(1, (len(nome_txt) + 15) // 16)
            alt += 3 + (linhas_nome * 16)
        if tem_usr:
            alt += 5 + 23
        if tem_vig or tem_cid:
            alt += 5 + 23
        if tem_val:
            alt += 5 + 23
        if tem_com:
            alt += 4 + 26
        st_len = len(str(item.get("status", "") or ""))
        if st_len:
            alt += 4 + 23 + (14 if st_len > 18 else 0)
        if is_comodato:
            alt += 4 + 23
        return alt

    alturas_meses = {}
    for m in range(1, 13):
        itens = cards_por_mes.get(m, [])
        soma_cards = sum(_estimar_altura_card(it) for it in itens)
        alturas_meses[m] = max(215, 58 + soma_cards)

    alt_r1 = max(alturas_meses[m] for m in range(1, 7))
    alt_r2 = max(alturas_meses[m] for m in range(7, 13))
    altura_iframe = alt_r1 + alt_r2 + 32

    html_board = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="utf-8">
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@700;800&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');
        * {{
            box-sizing: border-box;
            font-family: 'Plus Jakarta Sans', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
        }}
        html, body {{
            margin: 0;
            padding: 2px 0 8px 0;
            width: 100%;
            height: auto;
            overflow-x: hidden;
            overflow-y: visible;
            background: transparent;
        }}
        .kb-grid {{
            display: grid;
            grid-template-columns: repeat(6, minmax(0, 1fr));
            gap: 10px;
            width: 100%;
            align-items: stretch;
        }}
        @media (max-width: 1050px) {{
            .kb-grid {{
                grid-template-columns: repeat(4, minmax(0, 1fr));
            }}
        }}
        @media (max-width: 720px) {{
            .kb-grid {{
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }}
        }}
        .kb-col {{
            min-width: 0;
            width: 100%;
            height: auto;
            background: #F8FAFC;
            border: 1px solid #D8E2EE;
            border-radius: 12px;
            padding: 9px 7px;
            min-height: 205px;
            display: flex;
            flex-direction: column;
            transition: background-color 0.15s ease, border-color 0.15s ease, box-shadow 0.15s ease;
        }}
        .kb-col.drag-over {{
            background: #EFF6FF;
            border: 2px dashed #0055A5;
            box-shadow: inset 0 0 0 2px rgba(0, 85, 165, 0.08);
        }}
        .kb-col-header {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            font-family: 'Outfit', sans-serif;
            font-weight: 800;
            color: #0055A5;
            border-bottom: 2px solid #0055A5;
            padding: 0 3px 6px 3px;
            margin-bottom: 8px;
            font-size: 14px;
        }}
        .kb-col-count {{
            background: #E0ECFF;
            color: #003D7A;
            font-size: 11px;
            font-weight: 800;
            padding: 2px 7px;
            border-radius: 999px;
            line-height: 1.3;
        }}
        .kb-col-body {{
            display: flex;
            flex-direction: column;
            gap: 7px;
            flex: 1;
            min-height: 140px;
        }}
        .kb-card {{
            background: #FFFFFF;
            border: 1px solid #CBD5E1;
            border-radius: 9px;
            padding: 7px 8px;
            cursor: grab;
            box-shadow: 0 1px 4px rgba(10,37,64,0.05);
            transition: transform 0.14s ease, box-shadow 0.14s ease, border-color 0.14s ease;
            user-select: none;
            word-wrap: break-word;
            overflow-wrap: break-word;
            white-space: normal;
        }}
        .kb-card * {{
            pointer-events: none;
        }}
        .kb-card:hover {{
            transform: translateY(-2px);
            box-shadow: 0 5px 12px rgba(0,85,165,0.15);
            border-color: #0055A5;
        }}
        .kb-card:active {{
            cursor: grabbing;
        }}
        .kb-card.dragging {{
            opacity: 0.45;
        }}
        .kb-card.selected-card {{
            border: 2px solid #0055A5;
            background-color: #F0F7FF;
        }}
        .kb-card-top {{
            font-weight: 700;
            font-size: 12.5px;
            color: #0A2540;
            line-height: 1.25;
        }}
        .kb-card-name {{
            font-weight: 500;
            font-size: 11.5px;
            color: #334155;
            margin-top: 3px;
            line-height: 1.25;
        }}
        .kb-card-meta-group {{
            margin-top: 5px;
            display: flex;
            flex-direction: column;
            align-items: flex-start;
            gap: 4px;
            width: 100%;
        }}
        .kb-card-meta {{
            padding: 2px 6px;
            border-radius: 5px;
            font-size: 10.5px;
            font-weight: 600;
            line-height: 1.25;
            display: inline-block;
            max-width: 100%;
            word-wrap: break-word;
            overflow-wrap: break-word;
            white-space: normal;
        }}
        .kb-card-user {{
            background: #EEF2FF;
            color: #1E3A8A;
            border: 1px solid #C7D2FE;
            font-weight: 700;
        }}
        .kb-card-vig {{
            background: #EFF6FF;
            color: #0055A5;
            border: 1px solid #BFDBFE;
        }}
        .kb-card-val-verde {{
            background: #DCFCE7;
            color: #15803D;
            border: 1px solid #86EFAC;
        }}
        .kb-card-val-amarelo {{
            background: #FEF9C3;
            color: #A16207;
            border: 1px solid #FDE047;
        }}
        .kb-card-val-neutro {{
            background: #F1F5F9;
            color: #334155;
            border: 1px solid #CBD5E1;
        }}
        .kb-dot {{
            display: inline-block;
            width: 9px;
            height: 9px;
            border-radius: 50%;
            margin-right: 2px;
            vertical-align: middle;
        }}
        .kb-card-status {{
            color: #1B2A3A;
            font-weight: 700;
        }}
        .kb-card-kg {{
            background: #ECFDF5;
            color: #065F46;
            border: 1px solid #A7F3D0;
            font-weight: 700;
        }}
        .kb-saving-toast {{
            position: fixed;
            bottom: 10px;
            right: 12px;
            background: #0055A5;
            color: #FFFFFF;
            padding: 6px 12px;
            border-radius: 8px;
            font-size: 12px;
            font-weight: 600;
            box-shadow: 0 4px 12px rgba(0,0,0,0.18);
            display: none;
            z-index: 9999;
        }}
        .kb-ctx-menu {{
            position: fixed;
            min-width: 225px;
            max-width: 280px;
            background: #FFFFFF;
            border: 1px solid #CBD5E1;
            border-radius: 10px;
            box-shadow: 0 10px 26px rgba(15, 23, 42, 0.22);
            padding: 6px;
            display: none;
            z-index: 10000;
        }}
        .kb-ctx-header {{
            font-size: 11px;
            font-weight: 700;
            color: #64748B;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            padding: 4px 8px 6px 8px;
            border-bottom: 1px solid #E2E8F0;
            margin-bottom: 4px;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        .kb-ctx-item {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            padding: 7px 9px;
            border-radius: 7px;
            font-size: 12px;
            font-weight: 600;
            color: #1B2A3A;
            cursor: pointer;
            transition: background-color 0.12s ease, color 0.12s ease;
        }}
        .kb-ctx-item:hover {{
            background-color: #EFF6FF;
            color: #0055A5;
        }}
        .kb-ctx-item.active {{
            background-color: #F0F7FF;
            color: #0055A5;
        }}
        .kb-ctx-check {{
            font-weight: 800;
            color: #0055A5;
            font-size: 12px;
        }}
    </style>
    </head>
    <body>
        <div class="kb-grid" id="kb-grid">
            {colunas_html}
        </div>
        <div class="kb-ctx-menu" id="kb-ctx-menu"></div>
        <div class="kb-saving-toast" id="kb-saving-toast">💾 Salvando alteração...</div>
        <script>
            const STATUS_OPTIONS = {status_options_json};
            let draggedId = null;
            let isDragging = false;

            function ajustarAlturaIframe() {{
                const grid = document.getElementById("kb-grid");
                if (!grid) return;
                const alturaReal = Math.ceil(grid.getBoundingClientRect().height) + 18;
                if (window.frameElement) {{
                    window.frameElement.style.height = alturaReal + "px";
                    window.frameElement.style.minHeight = alturaReal + "px";
                    window.frameElement.setAttribute("height", String(alturaReal));
                    const parentEl = window.frameElement.parentElement;
                    if (parentEl && parentEl.style && parentEl.style.height) {{
                        parentEl.style.height = alturaReal + "px";
                    }}
                }}
            }}

            window.addEventListener("DOMContentLoaded", ajustarAlturaIframe);
            window.addEventListener("load", ajustarAlturaIframe);
            window.addEventListener("resize", ajustarAlturaIframe);
            if (document.fonts && document.fonts.ready) {{
                document.fonts.ready.then(ajustarAlturaIframe);
            }}
            if (typeof ResizeObserver !== "undefined") {{
                const ro = new ResizeObserver(ajustarAlturaIframe);
                ro.observe(document.body);
                const gridEl = document.getElementById("kb-grid");
                if (gridEl) ro.observe(gridEl);
            }}
            setTimeout(ajustarAlturaIframe, 80);
            setTimeout(ajustarAlturaIframe, 350);

            function showSavingToast() {{
                const t = document.getElementById("kb-saving-toast");
                if (t) t.style.display = "block";
            }}

            function hideContextMenu() {{
                const menu = document.getElementById("kb-ctx-menu");
                if (menu) menu.style.display = "none";
            }}

            function handleCardContextMenu(e, id) {{
                e.preventDefault();
                e.stopPropagation();
                if (!STATUS_OPTIONS || !STATUS_OPTIONS.length) return;

                const menu = document.getElementById("kb-ctx-menu");
                if (!menu) return;

                const cardEl = e.currentTarget;
                const currentStatus = cardEl ? (cardEl.getAttribute("data-status") || "") : "";
                const topEl = cardEl ? cardEl.querySelector(".kb-card-top") : null;
                const cardLabel = topEl ? topEl.textContent.trim() : "";

                menu.innerHTML = "";

                const headerEl = document.createElement("div");
                headerEl.className = "kb-ctx-header";
                headerEl.textContent = cardLabel ? ("Alterar Status • " + cardLabel) : "Alterar Status";
                menu.appendChild(headerEl);

                STATUS_OPTIONS.forEach(function(opt) {{
                    const isCurrent = (opt.status === currentStatus);
                    const itemEl = document.createElement("div");
                    itemEl.className = "kb-ctx-item" + (isCurrent ? " active" : "");

                    const labelSpan = document.createElement("span");
                    labelSpan.textContent = opt.cor + " " + opt.status;
                    itemEl.appendChild(labelSpan);

                    if (isCurrent) {{
                        const chkSpan = document.createElement("span");
                        chkSpan.className = "kb-ctx-check";
                        chkSpan.textContent = "✓";
                        itemEl.appendChild(chkSpan);
                    }}

                    itemEl.addEventListener("click", function(ev) {{
                        ev.stopPropagation();
                        hideContextMenu();
                        if (opt.status !== currentStatus) {{
                            showSavingToast();
                            sendToStreamlit({{
                                action: "change_status",
                                id: id,
                                status: opt.status,
                                ts: Date.now()
                            }});
                        }}
                    }});

                    menu.appendChild(itemEl);
                }});

                menu.style.visibility = "hidden";
                menu.style.display = "block";

                const pad = 6;
                const menuW = menu.offsetWidth || 235;
                const menuH = menu.offsetHeight || 180;
                const winW = window.innerWidth || document.documentElement.clientWidth;
                const winH = window.innerHeight || document.documentElement.clientHeight;

                let posX = e.clientX;
                let posY = e.clientY;

                if (posX + menuW + pad > winW) {{
                    posX = Math.max(pad, winW - menuW - pad);
                }}
                if (posY + menuH + pad > winH) {{
                    posY = Math.max(pad, e.clientY - menuH);
                }}

                menu.style.left = posX + "px";
                menu.style.top = posY + "px";
                menu.style.visibility = "visible";
            }}

            document.addEventListener("click", function(e) {{
                const menu = document.getElementById("kb-ctx-menu");
                if (menu && !menu.contains(e.target)) {{
                    hideContextMenu();
                }}
            }});

            document.addEventListener("contextmenu", function(e) {{
                const menu = document.getElementById("kb-ctx-menu");
                if (menu && !e.target.closest(".kb-card") && !menu.contains(e.target)) {{
                    hideContextMenu();
                }}
            }});

            document.addEventListener("keydown", function(e) {{
                if (e.key === "Escape") {{
                    hideContextMenu();
                }}
            }});

            window.addEventListener("blur", hideContextMenu);

            function sendToStreamlit(payload) {{
                const doc = window.parent.document;
                const inputs = doc.querySelectorAll('input[aria-label="kb_bridge_{tipo_acompanhamento}"]');
                const serialized = JSON.stringify(payload);
                inputs.forEach(function(targetInput) {{
                    try {{
                        if (targetInput._valueTracker) {{
                            targetInput._valueTracker.setValue("");
                        }}
                        const nativeInputValueSetter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
                        nativeInputValueSetter.call(targetInput, serialized);
                        targetInput.dispatchEvent(new Event('input', {{ bubbles: true }}));
                        targetInput.dispatchEvent(new Event('change', {{ bubbles: true }}));
                        targetInput.dispatchEvent(new KeyboardEvent('keydown', {{
                            key: 'Enter',
                            code: 'Enter',
                            keyCode: 13,
                            which: 13,
                            bubbles: true,
                            cancelable: true
                        }}));
                        targetInput.dispatchEvent(new KeyboardEvent('keyup', {{
                            key: 'Enter',
                            code: 'Enter',
                            keyCode: 13,
                            which: 13,
                            bubbles: true
                        }}));
                        targetInput.dispatchEvent(new FocusEvent('blur', {{ bubbles: true }}));
                    }} catch (err) {{
                        console.error("Erro ao comunicar com Streamlit:", err);
                    }}
                }});
            }}

            function handleDragStart(e, id) {{
                hideContextMenu();
                isDragging = true;
                draggedId = id;
                if (e.dataTransfer) {{
                    e.dataTransfer.setData("text/plain", id);
                    e.dataTransfer.effectAllowed = "move";
                }}
                setTimeout(() => {{
                    if (e.target) e.target.classList.add("dragging");
                }}, 0);
            }}

            function handleDragEnd(e) {{
                if (e.target) e.target.classList.remove("dragging");
                document.querySelectorAll('.kb-col').forEach(c => c.classList.remove('drag-over'));
                setTimeout(() => {{ isDragging = false; }}, 80);
            }}

            function handleDragEnter(e) {{
                e.preventDefault();
                e.currentTarget.classList.add("drag-over");
            }}

            function handleDragOver(e) {{
                e.preventDefault();
                if (e.dataTransfer) {{
                    e.dataTransfer.dropEffect = "move";
                }}
                e.currentTarget.classList.add("drag-over");
            }}

            function handleDragLeave(e) {{
                if (!e.currentTarget.contains(e.relatedTarget)) {{
                    e.currentTarget.classList.remove("drag-over");
                }}
            }}

            function handleDrop(e, novoMes) {{
                e.preventDefault();
                e.stopPropagation();
                e.currentTarget.classList.remove("drag-over");
                const id = (e.dataTransfer ? e.dataTransfer.getData("text/plain") : "") || draggedId;
                draggedId = null;
                if (id) {{
                    showSavingToast();
                    sendToStreamlit({{
                        action: "move",
                        id: id,
                        mes: novoMes,
                        ts: Date.now()
                    }});
                }}
            }}

            function handleCardClick(e, id) {{
                hideContextMenu();
                if (isDragging) return;
                sendToStreamlit({{
                    action: "select",
                    id: id,
                    ts: Date.now()
                }});
            }}
        </script>
    </body>
    </html>
    """
    components.html(html_board, height=altura_iframe, scrolling=False)

# --- HELPERS DE CONSOLIDAÇÃO DE CONTRATOS POR VIGÊNCIA E TRIMESTRE ---
def normalizar_vigencia_label(vig_raw):
    txt = " ".join(str(vig_raw or "").split()).strip()
    if not txt:
        return "Não informada"
    m = re.match(r"^(\d+)\s*(?:m[eê]s(?:es)?)?$", txt, flags=re.IGNORECASE)
    if m:
        qtd = int(m.group(1))
        return f"{qtd} mês" if qtd == 1 else f"{qtd} meses"
    return txt

def _ordenacao_vigencia_key(vig_label):
    if vig_label == "Não informada":
        return (2, 0, "")
    m = re.match(r"^(\d+)\s*m[eê]s(?:es)?$", vig_label, flags=re.IGNORECASE)
    if m:
        return (0, int(m.group(1)), vig_label.lower())
    return (1, 0, vig_label.lower())

def renderizar_consolidado_contratos_vigencia(dados, ano_selecionado):
    meses_cols = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    trimestres_cols = [
        "1º Tri (Jan, Fev, Mar)",
        "2º Tri (Abr, Mai, Jun)",
        "3º Tri (Jul, Ago, Set)",
        "4º Tri (Out, Nov, Dez)"
    ]
    contagem_por_vigencia = {}
    totais_tri = {t: 0 for t in trimestres_cols}
    totais_por_mes = {m: 0 for m in range(1, 13)}

    for d in dados.values():
        if not isinstance(d, dict):
            continue
        if int(d.get("ano", 0)) != ano_selecionado:
            continue
        if str(d.get("status", "")).strip() != "Processo Enviado":
            continue
        try:
            mes_num = int(d.get("mes", 0))
        except (TypeError, ValueError):
            continue
        if not (1 <= mes_num <= 12):
            continue

        if mes_num in (1, 2, 3):
            tri_nome = trimestres_cols[0]
        elif mes_num in (4, 5, 6):
            tri_nome = trimestres_cols[1]
        elif mes_num in (7, 8, 9):
            tri_nome = trimestres_cols[2]
        else:
            tri_nome = trimestres_cols[3]

        vig_label = normalizar_vigencia_label(d.get("vigencia", ""))
        if vig_label not in contagem_por_vigencia:
            contagem_por_vigencia[vig_label] = {t: 0 for t in trimestres_cols}

        contagem_por_vigencia[vig_label][tri_nome] += 1
        totais_tri[tri_nome] += 1
        totais_por_mes[mes_num] += 1

    st.divider()
    st.markdown(f"### 📊 Consolidado — Contratos \"Processo Enviado\" por Vigência ({ano_selecionado})")

    col_sub_c, col_filtro_mes_c = st.columns([3.3, 1.2])
    with col_sub_c:
        st.caption(f"Ano de referência: **{ano_selecionado}** • Filtre por mês para atualizar os indicadores superiores mantendo a tabela completa abaixo.")
    with col_filtro_mes_c:
        mes_filtro_c = st.selectbox(
            "📅 Filtrar por Mês",
            ["Todos (Ano)"] + meses_cols,
            key=f"filtro_mes_consolidado_contrato_{ano_selecionado}"
        )

    total_geral = sum(totais_tri.values())
    if mes_filtro_c == "Todos (Ano)":
        c_k1, c_k2, c_k3, c_k4, c_k5 = st.columns(5)
        c_k1.metric(f"1º Tri ({ano_selecionado})", totais_tri[trimestres_cols[0]])
        c_k2.metric(f"2º Tri ({ano_selecionado})", totais_tri[trimestres_cols[1]])
        c_k3.metric(f"3º Tri ({ano_selecionado})", totais_tri[trimestres_cols[2]])
        c_k4.metric(f"4º Tri ({ano_selecionado})", totais_tri[trimestres_cols[3]])
        c_k5.metric(f"Total Enviado ({ano_selecionado})", total_geral)
    else:
        m_idx_c = meses_cols.index(mes_filtro_c) + 1
        qtd_mes_c = totais_por_mes[m_idx_c]
        if m_idx_c in (1, 2, 3):
            tri_ref_lbl, tri_ref_val = "1º Tri (Jan-Mar)", totais_tri[trimestres_cols[0]]
        elif m_idx_c in (4, 5, 6):
            tri_ref_lbl, tri_ref_val = "2º Tri (Abr-Jun)", totais_tri[trimestres_cols[1]]
        elif m_idx_c in (7, 8, 9):
            tri_ref_lbl, tri_ref_val = "3º Tri (Jul-Set)", totais_tri[trimestres_cols[2]]
        else:
            tri_ref_lbl, tri_ref_val = "4º Tri (Out-Dez)", totais_tri[trimestres_cols[3]]

        c_k1, c_k2, c_k3 = st.columns(3)
        c_k1.metric(f"📄 Enviados em {mes_filtro_c}/{ano_selecionado}", qtd_mes_c)
        c_k2.metric(f"📅 {tri_ref_lbl} ({ano_selecionado})", tri_ref_val)
        c_k3.metric(f"📊 Total Enviado ({ano_selecionado})", total_geral)

    if not contagem_por_vigencia:
        st.info(f"Nenhum contrato com status 'Processo Enviado' encontrado para o ano de {ano_selecionado}.")
        return

    linhas_tabela = []
    for vig_label in sorted(contagem_por_vigencia.keys(), key=_ordenacao_vigencia_key):
        valores = contagem_por_vigencia[vig_label]
        total_linha = sum(valores.values())
        linhas_tabela.append({
            "Vigência": vig_label,
            trimestres_cols[0]: valores[trimestres_cols[0]],
            trimestres_cols[1]: valores[trimestres_cols[1]],
            trimestres_cols[2]: valores[trimestres_cols[2]],
            trimestres_cols[3]: valores[trimestres_cols[3]],
            "Total": total_linha
        })

    linhas_tabela.append({
        "Vigência": "Total Geral",
        trimestres_cols[0]: totais_tri[trimestres_cols[0]],
        trimestres_cols[1]: totais_tri[trimestres_cols[1]],
        trimestres_cols[2]: totais_tri[trimestres_cols[2]],
        trimestres_cols[3]: totais_tri[trimestres_cols[3]],
        "Total": total_geral
    })

    df_consolidado = pd.DataFrame(linhas_tabela)
    st.dataframe(df_consolidado, hide_index=True, use_container_width=True)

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
def renderizar_painel_comodato(tipo_acompanhamento, lista_status, dict_cores, dict_hex, rotulo_comodato="Comodato"):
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
            comodato=ov.get("comodato", reg.get("comodato", ""))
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
                    if novo_status in lista_status and reg_atual.get("status") != novo_status:
                        if _salvar_reg(reg_atual, status=novo_status):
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

                        houve_alteracao = (
                            str(val_cod).strip() != str(d_curr["codigo_cliente"]).strip()
                            or str(val_nom).strip() != str(d_curr.get("nome_cliente", "")).strip()
                            or str(val_st) != str(d_curr["status"])
                            or int(val_ano) != int(d_curr["ano"])
                            or (meses_nomes.index(val_ms) + 1) != int(d_curr["mes"])
                            or val_com != serializar_comodato(parse_comodato(d_curr.get("comodato", "")))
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

                    if not ed_com_cur:
                        st.warning(f"⚠️ Informe a quantidade de ao menos um item de {rotulo_comodato.lower()} antes de salvar.")
                    elif _salvar_reg(
                        d_edit,
                        codigo=ed_cod_cur, nome=ed_nom_cur, status=ed_st_cur,
                        ano=ed_ano_cur, mes=meses_nomes.index(ed_ms_cur) + 1,
                        comodato=ed_com_cur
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
                        comodato=ed_com_str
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
            dict_hex=dict_hex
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

# --- GERENCIAMENTO DE ESTADO DE AUTENTICAÇÃO E SESSÃO ---
if "autenticado" not in st.session_state: st.session_state.autenticado = False
if "usuario_atual" not in st.session_state: st.session_state.usuario_atual = ""
if "e_admin" not in st.session_state: st.session_state.e_admin = False
if "e_supervisor" not in st.session_state: st.session_state.e_supervisor = False
if "troca_obrigatoria" not in st.session_state: st.session_state.troca_obrigatoria = False
if "filtro_dashboard_ativo" not in st.session_state: st.session_state.filtro_dashboard_ativo = "Todas"
if "ultimo_usuario_logado" not in st.session_state: st.session_state.ultimo_usuario_logado = ""
if "df_excel_agenda" not in st.session_state: st.session_state.df_excel_agenda = None

if "equipamentos" not in st.session_state: st.session_state.equipamentos = []
if "last_central" not in st.session_state: st.session_state.last_central = "Central"
if "reset_counter" not in st.session_state: st.session_state.reset_counter = 0
if "reset_counter_contrato" not in st.session_state: st.session_state.reset_counter_contrato = 0
if "reset_counter_fc" not in st.session_state: st.session_state.reset_counter_fc = 0


# =====================================================================
# TELA DE AUTENTICAÇÃO E TROCA OBRIGATÓRIA DE SENHA
# =====================================================================
banco_usuarios = carregar_banco_usuarios()

if not st.session_state.autenticado:
    side_logo_html = _logo_html("cg-side-logo", "cg-side-logo-wrapper")
    st.sidebar.markdown(
        f'<div class="cg-side-brand">{side_logo_html}'
        f'<div class="cg-side-name">Agenda do Consultor</div></div>',
        unsafe_allow_html=True,
    )
    
    _, col_login, _ = st.columns([1.1, 1.8, 1.1])
    with col_login:
        cabecalho_pagina("Acesso à Agenda do Consultor", "Plataforma Corporativa Consigaz • Insira suas credenciais para continuar.")

        with st.form("form_login_sistema"):
            usuario_input = st.text_input("Usuário", placeholder="Digite seu usuário").strip().lower()
            senha_input = st.text_input("Senha", type="password", placeholder="••••••••").strip()
            st.write("")
            btn_entrar = st.form_submit_button("Entrar no Sistema", type="primary")
            
            if btn_entrar:
                if usuario_input in banco_usuarios and banco_usuarios[usuario_input]["senha"] == senha_input:
                    usr_data = banco_usuarios[usuario_input]
                    st.session_state.autenticado = True
                    st.session_state.usuario_atual = usuario_input
                    nivel_acc = usr_data["nivel_acesso"]
                    st.session_state.e_admin = (nivel_acc == "admin")
                    st.session_state.e_supervisor = (nivel_acc == "supervisor")
                    st.session_state.troca_obrigatoria = usr_data["precisa_trocar_senha"] or (senha_input == "123456")
                    
                    if st.session_state.ultimo_usuario_logado != usuario_input:
                        st.session_state.df_excel_agenda = None
                        st.session_state.ultimo_usuario_logado = usuario_input
                    st.rerun()
                else:
                    st.error("❌ Usuário ou senha incorretos!")
    st.stop()

if st.session_state.troca_obrigatoria:
    cabecalho_pagina("🔑 Alteração Obrigatória de Senha", "Sua conta está utilizando a senha temporária. Defina sua nova senha pessoal para prosseguir.")
    
    with st.form("form_troca_senha_obrigat"):
        nova_s1 = st.text_input("Nova Senha Pessoal *", type="password").strip()
        nova_s2 = st.text_input("Confirme a Nova Senha *", type="password").strip()
        btn_mudar_obrigat = st.form_submit_button("🔒 Salvar Nova Senha e Acessar", type="primary")
        
        if btn_mudar_obrigat:
            if not nova_s1 or not nova_s2:
                st.error("⚠️ Preencha ambos os campos de senha.")
            elif nova_s1 == "123456":
                st.error("⚠️ Escolha uma senha diferente da senha inicial '123456'.")
            elif nova_s1 != nova_s2:
                st.error("⚠️ As senhas digitadas não conferem.")
            else:
                curr_u = st.session_state.usuario_atual
                curr_nivel = banco_usuarios[curr_u]["nivel_acesso"]
                if salvar_usuario(curr_u, nova_s1, nivel_acesso=curr_nivel, precisa_trocar=False):
                    st.session_state.troca_obrigatoria = False
                    st.success("✅ Senha alterada com sucesso!")
                    st.rerun()
    st.stop()

# =====================================================================
# SISTEMA AUTENTICADO & ABAS SUPERIORES
# =====================================================================
side_logo_html = _logo_html("cg-side-logo", "cg-side-logo-wrapper")
st.sidebar.markdown(
    f'<div class="cg-side-brand">{side_logo_html}'
    f'<div class="cg-side-name">Agenda do Consultor</div></div>',
    unsafe_allow_html=True,
)

perfil_label = "Administrador" if st.session_state.e_admin else ("Supervisor" if st.session_state.e_supervisor else "Colaborador")
perfil_icon = "⭐" if st.session_state.e_admin else ("📊" if st.session_state.e_supervisor else "👤")
st.sidebar.markdown(
    f'<div class="cg-user-card">'
    f'<div class="cg-user-name">👤 {html_lib.escape(st.session_state.usuario_atual)}</div>'
    f'<div class="cg-user-role">{perfil_icon} Perfil: {perfil_label}</div>'
    f'</div>',
    unsafe_allow_html=True,
)

if st.session_state.e_admin:
    lista_abas = ["⚙️ Painel Admin"]
else:
    lista_abas = [
        "🛠️ Tratativa de Ocorrências",
        "📊 Agenda de Ocorrências",
        "📄 Status de Contratos",
        "💰 Status de Vendas",
        "🎯 Indicação de Prospects",
        "🔁 Reativação de Clientes",
        "⛽ Consumo Extra",
        "📓 Bloco de Notas Pessoal"
    ]
    if st.session_state.e_supervisor:
        lista_abas.append("⚙️ Painel Admin")

abas_sistema = st.tabs(lista_abas)

if st.session_state.e_admin:
    aba_admin = abas_sistema[0]
    aba_tratativa = None
    aba_agenda = None
    aba_contratos = None
    aba_vendas = None
    aba_prospects = None
    aba_reativacao = None
    aba_consumo_extra = None
    aba_notas = None
else:
    aba_tratativa = abas_sistema[0]
    aba_agenda = abas_sistema[1]
    aba_contratos = abas_sistema[2]
    aba_vendas = abas_sistema[3]
    aba_prospects = abas_sistema[4]
    aba_reativacao = abas_sistema[5]
    aba_consumo_extra = abas_sistema[6]
    aba_notas = abas_sistema[7]
    aba_admin = abas_sistema[8] if st.session_state.e_supervisor else None

if "nota_selecionada_id" not in st.session_state: st.session_state.nota_selecionada_id = None

# =====================================================================
# ABA 1: TRATATIVA DE OCORRÊNCIAS
# =====================================================================
if aba_tratativa is not None:
    with aba_tratativa:
        col_menu, col_conteudo = st.columns([1, 4])
        
        with col_menu:
            st.markdown("### 📌 Módulos de Tratativa")
            menu_tratativa = st.radio(
                "Selecione a operação:", 
                [
                    "📷 Visita de Transferência",
                    "📝 Elaboração de Contrato",
                    "📋 Aprovação de Contrato",
                    "🎂 Aniversário de Contrato",
                    "🗂️ Ficha de Cliente"
                ],
                label_visibility="collapsed"
            )
                
        with col_conteudo:
            rc = st.session_state.reset_counter

            # -------------------------------------------------------------
            # 1. VISITA DE TRANSFERÊNCIA
            # -------------------------------------------------------------
            if menu_tratativa == "📷 Visita de Transferência":
                cabecalho_pagina("Visita de Transferência & Relatório Técnico", "Gerador automatizado de relatórios técnicos, formulários e inspeções fotográficas.")
                
                if st.button("🔄 Novo Cliente / Limpar Tela", key=f"btn_novo_vis_{rc}"):
                    st.session_state.reset_counter += 1
                    st.session_state.equipamentos = []
                    st.rerun()

                st.divider()
                st.subheader("1. Identificação do Cliente")
                s1_l1_c1, s1_l1_c2, s1_l1_c3 = st.columns(3)
                with s1_l1_c1: cod_cliente = st.text_input("Código do Cliente *", key=f"vis_cod_{rc}")
                with s1_l1_c2: nome_cliente = st.text_input("Nome / Razão Social *", key=f"vis_nome_{rc}")
                with s1_l1_c3: telefone = st.text_input("Telefone *", key=f"vis_tel_{rc}")

                s1_l2_c1, s1_l2_c2, s1_l2_c3 = st.columns(3)
                with s1_l2_c1: contato = st.text_input("Contato *", key=f"vis_cont_{rc}")
                with s1_l2_c2: departamento = st.text_input("Sobrenome ou Departamento *", key=f"vis_dep_{rc}")
                with s1_l2_c3: st.write("")

                st.divider()
                st.subheader("2. Informações Contratuais & Centrais")
                
                qtd_centrais_visita = st.number_input("Quantidade de Centrais no Cliente *", min_value=1, max_value=10, value=1, step=1, key=f"vis_qtd_centrais_{rc}")
                st.write("")

                eq_dict_visita = {}
                if qtd_centrais_visita == 1:
                    col_eq_c1, col_eq_c2 = st.columns(2)
                    with col_eq_c1:
                        eq_contrato = st.radio("Equipamentos de acordo com contrato? *", ["Sim", "Não"], horizontal=True, index=None, key=f"eq_cont_{rc}")
                    with col_eq_c2:
                        desc_eq_contrato = st.text_input("Quais equipamentos contratados? *", placeholder="Ex: 01 B190 + 01 CC", key=f"desc_eq_{rc}")
                        eq_dict_visita[1] = desc_eq_contrato
                else:
                    eq_contrato = st.radio("Equipamentos de acordo com contrato? *", ["Sim", "Não"], horizontal=True, index=None, key=f"eq_cont_{rc}")
                    st.markdown("**Equipamentos Contratados por Central:**")
                    cols_cent = st.columns(min(int(qtd_centrais_visita), 3))
                    for i in range(1, int(qtd_centrais_visita) + 1):
                        c_idx = (i - 1) % len(cols_cent)
                        with cols_cent[c_idx]:
                            eq_dict_visita[i] = st.text_input(f"Equipamentos Central {i:02d} *", placeholder="Ex: 01 B190 + 01 CC", key=f"desc_eq_cent_{i}_{rc}")

                st.write("")
                s2_l1_c3, s2_l1_c4 = st.columns(2)
                with s2_l1_c3:
                    tem_freq = st.radio("Possui programação cadastrada? *", ["Sim", "Não"], horizontal=True, index=None, key=f"tem_freq_{rc}")
                with s2_l1_c4:
                    desc_freq = ""
                    if tem_freq == "Sim":
                        desc_freq = st.text_input("Qual a programação? *", key=f"desc_freq_{rc}")
                    elif tem_freq == "Não":
                        desc_freq = st.text_input("Nº OC de Cadastramento *", key=f"desc_freq_nao_{rc}")

                s2_l2_c1, s2_l2_c2 = st.columns(2)
                with s2_l2_c1: consumo_previsto = st.text_input("Consumo Previsto (kg) *", key=f"cons_prev_{rc}")
                with s2_l2_c2: consumo_real = st.text_input("Consumo Real/Médio (kg) *", key=f"cons_real_{rc}")
                    
                s2_l3_c1, s2_l3_c2 = st.columns(2)
                with s2_l3_c1: possui_art = st.radio("Laudo ART emitido? *", ["Sim", "Não"], horizontal=True, index=None, key=f"possui_art_{rc}")
                with s2_l3_c2:
                    desc_art = ""
                    if possui_art == "Sim":
                        desc_art = st.text_input("Número da ART *", key=f"desc_art_sim_{rc}")
                    elif possui_art == "Não":
                        desc_art = st.text_input("Nº OC de Solicitação de Laudo *", key=f"desc_art_nao_{rc}")

                s2_l4_c1, s2_l4_c2 = st.columns(2)
                with s2_l4_c1: possui_debitos = st.radio("Cliente possui débitos? *", ["Sim", "Não"], horizontal=True, index=None, key=f"possui_deb_{rc}")
                with s2_l4_c2:
                    desc_debitos = ""
                    if possui_debitos == "Sim":
                        desc_debitos = st.text_input("Detalhes dos Débitos", key=f"desc_deb_{rc}")

                s2_l5_c1, s2_l5_c2 = st.columns(2)
                with s2_l5_c1: central_norma = st.radio("Central atende as normas? *", ["Sim", "Não"], horizontal=True, index=None, key=f"central_norma_{rc}")
                with s2_l5_c2:
                    desc_central_norma = ""
                    if central_norma == "Não":
                        desc_central_norma = st.text_input("Motivo Central fora de norma", key=f"desc_norma_{rc}")

                s2_l6_c1, s2_l6_c2 = st.columns(2)
                with s2_l6_c1: rep2_correto = st.radio("Representante 2 está correto? *", ["Sim", "Não"], horizontal=True, index=None, key=f"rep2_{rc}")
                with s2_l6_c2:
                    desc_rep2 = ""
                    if rep2_correto == "Não":
                        desc_rep2 = st.text_input("Nº OC de Regularização", key=f"desc_rep2_{rc}")

                st.divider()
                st.subheader("3. Equipamentos Disponíveis no Cliente (Cálculo de Vazão)")
                
                opcoes_centrais_list = [f"Central {i:02d}" for i in range(1, int(qtd_centrais_visita) + 1)] if qtd_centrais_visita > 1 else ["Central"]
                
                c_cent_sel, c_qtd_eq, c_nome_eq, c_vaz_eq, c_btn_eq = st.columns([2, 1, 3, 2, 1])
                with c_cent_sel:
                    central_dest = st.selectbox("Central", opcoes_centrais_list, key=f"sel_cent_dest_{rc}")
                with c_qtd_eq:
                    qtd_eq_add = st.number_input("Qtd", min_value=1, value=1, step=1, key=f"qtd_eq_add_{rc}")
                with c_nome_eq:
                    nome_eq_add = st.text_input("Equipamento", placeholder="Ex: Forno Industrial", key=f"nome_eq_add_{rc}")
                with c_vaz_eq:
                    vazao_eq_add = st.text_input("Vazão Unit. (kg/h)", placeholder="Ex: 1,6 ou 0,5", key=f"vazao_eq_add_{rc}")
                with c_btn_eq:
                    st.write(""); st.write("")
                    if st.button("➕ Add", key=f"btn_add_eq_vis_{rc}"):
                        if nome_eq_add.strip() and vazao_eq_add.strip():
                            try:
                                v_unit = float(vazao_eq_add.replace(",", ".").lower().replace("kg/h", "").strip())
                                q_num = int(qtd_eq_add)
                                v_tot_item = v_unit * q_num
                                
                                st.session_state.equipamentos.append({
                                    "central": central_dest,
                                    "qtd": q_num,
                                    "nome": nome_eq_add.strip().title(),
                                    "vazao_unit": v_unit,
                                    "vazao_total": v_tot_item
                                })
                                st.success("Adicionado!")
                                st.rerun()
                            except ValueError:
                                st.error("Digite um valor numérico para a vazão.")
                        else:
                            st.warning("Preencha o nome e vazão.")

                if st.session_state.equipamentos:
                    st.write("")
                    st.markdown("**Lista de Equipamentos Cadastrados:**")
                    
                    centrais_unicas = sorted(list(set([e["central"] for e in st.session_state.equipamentos])))
                    vazao_geral_todas = 0.0

                    for c_nome in centrais_unicas:
                        st.markdown(f"🔹 **{c_nome.upper()}**")
                        vazao_c = 0.0
                        for idx, item in enumerate(st.session_state.equipamentos):
                            if item["central"] == c_nome:
                                vazao_c += item["vazao_total"]
                                vazao_geral_todas += item["vazao_total"]
                                
                                c_txt, c_del = st.columns([5, 1])
                                v_unit_fmt = f"{item['vazao_unit']:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                                c_txt.text(f"• {item['qtd']:02d} {item['nome']} - {v_unit_fmt} kg/h")
                                if c_del.button("❌", key=f"del_eq_{idx}_{rc}"):
                                    st.session_state.equipamentos.pop(idx)
                                    st.rerun()
                        
                        v_str_c = f"{vazao_c:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                        st.caption(f"Vazão Subtotal {c_nome}: {v_str_c} kg/h")
                    
                    st.write("")
                    v_str_geral = f"{vazao_geral_todas:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                    st.markdown(f"🔥 **Total - {v_str_geral} kg/h**")

                st.divider()
                st.subheader("4. Novos Negócios & Satisfação")
                s3_c1, s3_c2 = st.columns(2)
                with s3_c1:
                    indica_negocios = st.radio("Indicação de novos negócios? *", ["Sim", "Não"], horizontal=True, index=None, key=f"ind_neg_{rc}")
                    desc_negocios = ""
                    if indica_negocios == "Sim":
                        desc_negocios = st.text_input("Detalhes da indicação", key=f"desc_neg_{rc}")
                with s3_c2:
                    cliente_satisfeito = st.radio("Cliente satisfeito com a Consigaz? *", ["Sim", "Não"], horizontal=True, index=None, key=f"cli_sat_{rc}")
                    desc_satisfacao = ""
                    if cliente_satisfeito:
                        desc_satisfacao = st.text_input("Observação sobre satisfação", key=f"desc_sat_{rc}")

                observacoes = st.text_area("Observações Gerais", key=f"obs_transf_{rc}")

                st.divider()
                st.subheader("5. Relatório Fotográfico - Upload de Imagens")
                
                def carregar_fotos(label, key_suffix=None):
                    k_up = f"up_{key_suffix or label}_{rc}"
                    return st.file_uploader(label, type=["png", "jpg", "jpeg"], accept_multiple_files=True, key=k_up)

                dic_fotos_final = {}
                col_f1, col_f2 = st.columns(2)
                with col_f1: dic_fotos_final["FACHADA"] = carregar_fotos("📸 FACHADA", key_suffix="FACHADA")
                with col_f2: dic_fotos_final["CILINDROS"] = carregar_fotos("📸 CILINDROS", key_suffix="CILINDROS")

                st.write("---")
                if qtd_centrais_visita == 1:
                    c1, c2, c3 = st.columns(3)
                    with c1: dic_fotos_final["ABRIGO"] = carregar_fotos("📸 ABRIGO", key_suffix="ABRIGO")
                    with c2: dic_fotos_final["CENTRAL"] = carregar_fotos("📸 CENTRAL", key_suffix="CENTRAL")
                    with c3: dic_fotos_final["EQUIPAMENTOS"] = carregar_fotos("📸 EQUIPAMENTOS", key_suffix="EQUIPAMENTOS")
                else:
                    for i in range(1, int(qtd_centrais_visita) + 1):
                        st.markdown(f"**📸 FOTOS - CENTRAL {i:02d}**")
                        c1, c2, c3 = st.columns(3)
                        with c1:
                            nome_abrigo = f"ABRIGO CENTRAL {i:02d}"
                            dic_fotos_final[nome_abrigo] = carregar_fotos(f"📸 {nome_abrigo}", key_suffix=nome_abrigo)
                        with c2:
                            nome_central = f"CENTRAL {i:02d}"
                            dic_fotos_final[nome_central] = carregar_fotos(f"📸 {nome_central}", key_suffix=nome_central)
                        with c3:
                            nome_equip = f"EQUIPAMENTOS CENTRAL {i:02d}"
                            dic_fotos_final[nome_equip] = carregar_fotos(f"📸 {nome_equip}", key_suffix=nome_equip)

                st.write("---")
                col_div1, col_div2 = st.columns([1, 2])
                with col_div1:
                    titulo_fotos_diversas = st.text_input(
                        "Título das Fotos Diversas",
                        placeholder="Ex: Caminho da Mangueira",
                        key=f"titulo_fotos_diversas_{rc}"
                    )
                with col_div2:
                    fotos_diversas = carregar_fotos("📸 FOTOS DIVERSAS", key_suffix="FOTOS_DIVERSAS")

                nome_cat_diversas = titulo_fotos_diversas.strip() if titulo_fotos_diversas and titulo_fotos_diversas.strip() else "FOTOS DIVERSAS"
                dic_fotos_final[nome_cat_diversas] = fotos_diversas

                st.divider()
                col_b1, col_b2 = st.columns(2)
                with col_b1:
                    if st.button("📝 Gerar Texto para Sistema", type="primary"):
                        linha_art = "( ) Sim ( ) Não"
                        if possui_art == "Sim":
                            linha_art = f"(x) Sim ( ) Não {desc_art.strip()}"
                        elif possui_art == "Não":
                            linha_art = f"( ) Sim (x) Não {desc_art.strip()}"

                        if qtd_centrais_visita == 1:
                            desc_eq_val = eq_dict_visita.get(1, "").strip()
                            texto_eq_contrato = f"{eq_contrato or ''}. {desc_eq_val}".strip()
                        else:
                            linhas_eq_contr = [f"[Equipamentos Central {i:02d}: {eq_dict_visita.get(i, '').strip()}]" for i in range(1, int(qtd_centrais_visita) + 1)]
                            texto_eq_contrato = f"{eq_contrato or ''}. " + " ".join(linhas_eq_contr)

                        texto_rep2 = f"{rep2_correto or ''}" + (f" - {desc_rep2.strip()}" if rep2_correto == "Não" and desc_rep2.strip() else "")
                        texto_freq = f"{tem_freq or ''}" + (f" - {desc_freq.strip()}" if desc_freq.strip() else "")
                        texto_debitos = f"{possui_debitos or ''}" + (f" - {desc_debitos.strip()}" if possui_debitos == "Sim" and desc_debitos.strip() else "")
                        texto_central_norma = f"{central_norma or ''}" + (f" - {desc_central_norma.strip()}" if central_norma == "Não" and desc_central_norma.strip() else "")
                        texto_negocios = f"{indica_negocios or ''}" + (f" - {desc_negocios.strip()}" if indica_negocios == "Sim" and desc_negocios.strip() else "")
                        texto_satisfacao = f"{cliente_satisfeito or ''}" + (f", {desc_satisfacao.strip()}" if desc_satisfacao.strip() else "")

                        texto_disp_equip = ""
                        if st.session_state.equipamentos:
                            centrais_cad = sorted(list(set([e["central"] for e in st.session_state.equipamentos])))
                            tot_vazao_geral = 0.0
                            
                            for c_n in centrais_cad:
                                if qtd_centrais_visita > 1:
                                    texto_disp_equip += f"\n[{c_n.upper()}]\n"
                                else:
                                    texto_disp_equip += "\n[CENTRAL]\n"

                                vazao_c_sum = 0.0
                                for item in st.session_state.equipamentos:
                                    if item["central"] == c_n:
                                        v_unit_fmt = f"{item['vazao_unit']:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                                        texto_disp_equip += f"{item['qtd']:02d} {item['nome']} - {v_unit_fmt} kg/h\n"
                                        vazao_c_sum += item["vazao_total"]
                                        tot_vazao_geral += item["vazao_total"]
                                
                                v_c_sum_fmt = f"{vazao_c_sum:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                                if qtd_centrais_visita > 1:
                                    texto_disp_equip += f"Vazão Subtotal {c_n}: {v_c_sum_fmt} kg/h\n"
                                else:
                                    texto_disp_equip += f"Vazão Subtotal Central: {v_c_sum_fmt} kg/h\n"
                            
                            tot_g_fmt = f"{tot_vazao_geral:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                            texto_disp_equip += f"\nTotal - {tot_g_fmt} kg/h"
                        else:
                            texto_disp_equip = "\nTotal - 0 kg/h"

                        texto_final = f"""Contato: {contato}
Sobrenome ou departamento: {departamento}
Telefone: {telefone}

Equipamentos de acordo com o contrato vigente? {texto_eq_contrato}
Representante 2 está correto? {texto_rep2}
Possui programação cadastrada? {texto_freq}
Consumo de acordo com o contrato vigente? Consumo previsto: {consumo_previsto} kg | Consumo médio: {consumo_real} kg
Laudo ART emitido? {linha_art} Central atende as normas? {texto_central_norma}

Quais equipamentos disponíveis no cliente?
{texto_disp_equip}

Indicação de novos negócios do cliente: {texto_negocios}
Cliente possui débitos? {texto_debitos}
Cliente está satisfeito com o atendimento da Consigaz? {texto_satisfacao}

Obs.: {observacoes}"""

                        st.success("✅ Texto para o Sistema gerado com sucesso!")
                        st.text_area("Texto Gerado:", value=texto_final, height=350, key=f"txt_area_transf_{rc}")
                        botao_copiar_customizado(texto_final, "transf_txt")

                with col_b2:
                    if st.button("📄 Gerar PDF do Relatório Fotográfico"):
                        if not cod_cliente or not nome_cliente:
                            st.error("⚠️ Preencha o Código do Cliente e Nome/Razão Social.")
                        else:
                            pdf = RelatorioPDF(cod_cliente=cod_cliente, nome_cliente=nome_cliente, logo_path=LOGO_PATH)
                            pdf.set_margins(10, 32, 10)
                            pdf.set_auto_page_break(auto=True, margin=20)
                            
                            for categoria, arquivos in dic_fotos_final.items():
                                if arquivos:
                                    pdf.add_page()
                                    pdf.set_font("Arial", "B", 11)
                                    cat_titulo = categoria.upper().encode("latin-1", errors="replace").decode("latin-1")
                                    pdf.cell(0, 6, cat_titulo, ln=1, align="L")
                                    pdf.ln(4)
                                    
                                    for idx, arq in enumerate(arquivos):
                                        temp_path = None
                                        try:
                                            img = Image.open(arq)
                                            if img.mode != "RGB":
                                                img = img.convert("RGB")
                                            
                                            fd, temp_path = tempfile.mkstemp(suffix=f"_{uuid.uuid4().hex}.jpg")
                                            os.close(fd)
                                            img.save(temp_path, format="JPEG")
                                            
                                            img_w_px, img_h_px = img.size
                                            proporcao = img_h_px / img_w_px
                                            w_alvo = 130
                                            h_alvo = w_alvo * proporcao
                                            
                                            if h_alvo > 110:
                                                h_alvo = 110
                                                w_alvo = h_alvo / proporcao
                                            
                                            pos_x_centro = (210 - w_alvo) / 2
                                            
                                            if pdf.get_y() + h_alvo > 270:
                                                pdf.add_page()
                                            
                                            pdf.image(temp_path, x=pos_x_centro, y=pdf.get_y(), w=w_alvo, h=h_alvo)
                                            pdf.set_y(pdf.get_y() + h_alvo + 10)
                                        except Exception:
                                            pass
                                        finally:
                                            if temp_path and os.path.exists(temp_path):
                                                try:
                                                    os.remove(temp_path)
                                                except OSError:
                                                    pass

                            if st.session_state.equipamentos:
                                pdf.add_page()
                                pdf.set_font("Arial", "B", 11)
                                pdf.cell(0, 6, "EQUIPAMENTOS DISPONÍVEIS NO CLIENTE", ln=1, align="L")
                                pdf.ln(4)
                                
                                centrais_cad = sorted(list(set([e["central"] for e in st.session_state.equipamentos])))
                                tot_pdf_geral = 0.0

                                for c_n in centrais_cad:
                                    pdf.set_font("Arial", "B", 10)
                                    pdf.cell(0, 6, c_n.upper(), ln=1, align="L")
                                    
                                    pdf.set_fill_color(230, 230, 230)
                                    pdf.cell(20, 7, "QTD", border=1, align="C", fill=True)
                                    pdf.cell(115, 7, "EQUIPAMENTO", border=1, align="L", fill=True)
                                    pdf.cell(50, 7, "VAZÃO UNIT.", border=1, align="C", fill=True, ln=1)
                                    
                                    pdf.set_font("Arial", "", 10)
                                    vazao_c_pdf = 0.0
                                    for item in st.session_state.equipamentos:
                                        if item["central"] == c_n:
                                            v_unit_fmt = f"{item['vazao_unit']:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                                            pdf.cell(20, 6, f"{item['qtd']:02d}", border=1, align="C")
                                            pdf.cell(115, 6, f"{item['nome']}", border=1, align="L")
                                            pdf.cell(50, 6, f"{v_unit_fmt} kg/h", border=1, align="C", ln=1)
                                            vazao_c_pdf += item["vazao_total"]
                                            tot_pdf_geral += item["vazao_total"]

                                    v_c_pdf_fmt = f"{vazao_c_pdf:.2f}".replace(".", ",").rstrip("0").rstrip(",")
                                    pdf.set_font("Arial", "B", 10)
                                    pdf.cell(135, 7, f"VAZÃO TOTAL {c_n.upper()}:", border=1, align="R", fill=True)
                                    pdf.cell(50, 7, f"{v_c_pdf_fmt} kg/h", border=1, align="C", fill=True, ln=1)
                                    pdf.ln(4)

                            cod_limpo = re.sub(r'\D', '', str(cod_cliente))
                            data_str = datetime.now().strftime("%d-%m-%y")
                            nome_arquivo_pdf = f"relatorio_{cod_limpo}_{data_str}.pdf"
                            
                            pdf_output = pdf.output(dest='S')
                            if isinstance(pdf_output, str):
                                pdf_bytes = pdf_output.encode('latin-1', errors='replace')
                            else:
                                pdf_bytes = bytes(pdf_output)

                            st.download_button(
                                label="💾 Baixar PDF Gerado",
                                data=pdf_bytes,
                                file_name=nome_arquivo_pdf,
                                mime="application/pdf"
                            )

            # -------------------------------------------------------------
            # 2. ELABORAÇÃO DE CONTRATO
            # -------------------------------------------------------------
            elif menu_tratativa == "📝 Elaboração de Contrato":
                rcc = st.session_state.reset_counter_contrato
                cabecalho_pagina("Elaboração de Contrato", "Formulário de preenchimento e geração do padrão de solicitação de contrato.")
                
                if st.button("🔄 Novo Cliente / Limpar Tela", key=f"btn_limp_elab_{rcc}"):
                    st.session_state.reset_counter_contrato += 1
                    st.rerun()

                st.divider()

                st.subheader("1. Motivo")
                motivo_solicitacao = st.text_area("Descreva claramente o motivo da regularização do contrato:", key=f"motivo_{rcc}")

                st.divider()

                st.subheader("2. Dados do Cliente")
                col_cli1, col_cli2, col_cli3 = st.columns(3)
                with col_cli1: contato_contrato = st.text_input("Contato", key=f"contato_c_{rcc}")
                with col_cli2: telefone_contrato = st.text_input("Telefone", key=f"tel_c_{rcc}")
                with col_cli3: email_contrato = st.text_input("E-mail", key=f"email_c_{rcc}")

                st.divider()

                st.subheader("3. Solicitação")
                col_sol1, col_sol2 = st.columns(2)
                with col_sol1:
                    tipo_fluxo = st.radio("Selecione o objetivo da solicitação:", ["Gerar Minuta", "Enviar para Assinatura"], horizontal=True, index=None, key=f"fluxo_c_{rcc}")
                with col_sol2:
                    tipo_contrato = st.radio("Contrato / Aditamento / Distrato:", ["Contrato", "Aditamento", "Distrato"], horizontal=True, index=None, key=f"tp_cont_{rcc}")

                st.divider()

                st.subheader("4. Dados do Contrato")
                
                col_b2_1, col_b2_2 = st.columns(2)
                with col_b2_1:
                    requisicao_opt = st.radio("Requisição:", ["Permanente", "Provisório"], horizontal=True, index=None, key=f"req_opt_{rcc}")
                with col_b2_2:
                    mesmo_prop_opt = st.radio("Mesmo proprietário?", ["Sim", "Não"], horizontal=True, index=None, key=f"mesmo_prop_{rcc}")

                cnpj_campo_val, ie_campo_val = "", ""
                email_novo_prop = "N/A"

                col_b2_3, col_b2_4 = st.columns(2)
                with col_b2_3:
                    mesmo_cnpj_opt = st.radio("Mesmo CNPJ?", ["Sim", "Não"], horizontal=True, index=None, key=f"mesmo_cnpj_{rcc}")
                    
                    if mesmo_cnpj_opt == "Sim":
                        cnpj_campo_val = st.text_input("CNPJ:", key=f"cnpj_val_{rcc}")
                        ie_campo_val = st.text_input("I.E.:", key=f"ie_val_{rcc}")
                    elif mesmo_cnpj_opt == "Não":
                        cnpj_campo_val = st.text_input("Novo CNPJ:", key=f"novo_cnpj_val_{rcc}")
                        ie_campo_val = st.text_input("Nova I.E.:", key=f"nova_ie_val_{rcc}")
                    
                    if mesmo_prop_opt == "Não":
                        email_novo_prop = st.text_input("E-mail do novo proprietário que receberá o novo contrato:", key=f"email_novo_{rcc}")

                with col_b2_4:
                    if len("".join(filter(str.isdigit, str(cnpj_campo_val)))) == 14:
                        dados_api = consultar_cnpj_api(cnpj_campo_val)
                        if dados_api:
                            st.markdown(f"✅ **Razão Social:** {dados_api.get('razao_social', 'Não encontrada')}")
                            sit = dados_api.get("situacao_cadastral", "")
                            st.markdown(f"🟢 **Status CNPJ:** {'Ativo' if sit == 2 or str(sit).upper() == 'ATIVA' else f'Inativa ({sit})'}")

                st.divider()

                st.subheader("5. Endereço / Equipamentos")
                col_b3_1, col_b3_2 = st.columns(2)
                with col_b3_1:
                    endereco_padrao = st.text_input("Endereço padrão ou entrega?:", key=f"end_padrao_{rcc}")
                with col_b3_2:
                    qtd_entregas_c = st.number_input("Quantidade de centrais / endereços:", min_value=1, value=1, step=1, key=f"qtd_ent_c_{rcc}")

                eq_dict_c = {}
                if qtd_entregas_c == 1:
                    eq_dict_c[1] = st.text_input("Equipamentos Central 01:", key=f"eq_ent_1_{rcc}")
                else:
                    st.markdown("**Equipamentos por Central / Endereço:**")
                    cols_eq_b3 = st.columns(min(int(qtd_entregas_c), 3))
                    for i in range(1, int(qtd_entregas_c) + 1):
                        c_idx = (i - 1) % len(cols_eq_b3)
                        with cols_eq_b3[c_idx]:
                            eq_dict_c[i] = st.text_input(f"Equipamentos Central {i:02d}:", key=f"eq_ent_{i}_{rcc}")

                st.divider()

                st.subheader("6. Comodato / Fornecimento")
                tipo_fornecimento = st.radio("Tipo de Fornecimento:", ["Granel", "Cilindro", "Ambos"], horizontal=True, index=None, key=f"tp_forn_{rcc}")
                
                preco_granel, consumo_granel_input = "", ""
                p13_val, p20_val, p45_val = "", "", ""
                p13_qtd, p20_qtd, p45_qtd = 0, 0, 0
                consumo_cilindro_input_kg = ""
                consumo_cilindro_total_calc = 0

                if tipo_fornecimento in ["Granel", "Ambos"]:
                    st.markdown("**Preço e Consumo Granel:**")
                    col_g1, col_g2 = st.columns(2)
                    with col_g1:
                        preco_granel = st.text_input("Preço Granel (R$/kg):", key=f"preco_granel_{rcc}")
                    with col_g2:
                        consumo_granel_input = st.text_input("Consumo previsto (Granel) mensal:", placeholder="Ex: 100 ou 100 kgs", key=f"cons_granel_{rcc}")

                if tipo_fornecimento in ["Cilindro", "Ambos"]:
                    st.markdown("**Preço Cilindro por Modelo:**")
                    col_cp1, col_cp2, col_cp3 = st.columns(3)
                    with col_cp1: p13_val = st.text_input("Preço P13 (R$):", key=f"p13_v_{rcc}")
                    with col_cp2: p20_val = st.text_input("Preço P20 (R$):", key=f"p20_v_{rcc}")
                    with col_cp3: p45_val = st.text_input("Preço P45 (R$):", key=f"p45_v_{rcc}")

                    st.markdown("**Consumo previsto (Cilindro) mensal:**")
                    tab_c1, tab_c2 = st.tabs(["Preenchimento por Quantidade de Cilindros", "Preenchimento Direto em KGs"])
                    with tab_c1:
                        col_cc1, col_cc2, col_cc3 = st.columns(3)
                        with col_cc1: p13_qtd = st.number_input("Qtd Cilindros P13", min_value=0, value=0, step=1, key=f"p13_q_{rcc}")
                        with col_cc2: p20_qtd = st.number_input("Qtd Cilindros P20", min_value=0, value=0, step=1, key=f"p20_q_{rcc}")
                        with col_cc3: p45_qtd = st.number_input("Qtd Cilindros P45", min_value=0, value=0, step=1, key=f"p45_q_{rcc}")
                        
                        consumo_cilindro_total_calc = (p13_qtd * 13) + (p20_qtd * 20) + (p45_qtd * 45)
                        if consumo_cilindro_total_calc > 0:
                            st.info(f"💡 Consumo Calculado em KGs: **{consumo_cilindro_total_calc} kgs**")

                    with tab_c2:
                        consumo_cilindro_input_kg = st.text_input("Qual consumo previsto (Cilindro) mensal em kgs:", placeholder="Ex: 130 kgs", key=f"cons_cil_kg_{rcc}")

                col_cc_out1, col_cc_out2 = st.columns(2)
                with col_cc_out1:
                    cond_pagamento = st.text_input("Condição de pagamento:", key=f"cond_pag_{rcc}")
                with col_cc_out2:
                    vigencia = st.text_input("Vigência:", key=f"vigencia_{rcc}")

                st.divider()

                st.subheader("7. Financeiro e Assinaturas")
                col_fin1, col_fin2 = st.columns(2)
                with col_fin1:
                    possui_debito_fin = st.radio("Possui NF's Pendentes?", ["Sim", "Não"], horizontal=True, index=None, key=f"possui_deb_{rcc}")
                    resp_pendentes = "N/A"
                    if possui_debito_fin == "Sim":
                        resp_pendentes = st.text_input("Quem será o responsável pelas NF's pendentes?", key=f"resp_pend_{rcc}")
                with col_fin2:
                    st.write("")

                nome_testemunha, email_testemunha = "", ""
                responsaveis_dados = []

                if tipo_fluxo == "Enviar para Assinatura":
                    st.markdown("---")
                    st.markdown("**Dados para Assinatura:**")
                    col_t1, col_t2 = st.columns(2)
                    with col_t1: nome_testemunha = st.text_input("Nome da Testemunha:", key=f"nome_test_{rcc}")
                    with col_t2: email_testemunha = st.text_input("E-mail da Testemunha:", key=f"email_test_{rcc}")

                    qtd_responsaveis = st.selectbox("Quantidade de Responsáveis pela Assinatura:", [1, 2, 3, 4], index=0, key=f"qtd_resp_{rcc}")
                    for i in range(1, qtd_responsaveis + 1):
                        col_r1, col_r2 = st.columns(2)
                        with col_r1: n_r = st.text_input(f"Nome do Responsável pela assinatura {i:02d}:", key=f"nome_resp_{i}_{rcc}")
                        with col_r2: e_r = st.text_input(f"E-mail do Responsável pela assinatura {i:02d}:", key=f"email_resp_{i}_{rcc}")
                        responsaveis_dados.append({"nome": n_r, "email": e_r})

                st.divider()

                st.subheader("8. Condomínio CONTA SIM")
                conta_sim = st.radio("Condomínio CONTA SIM?:", ["Sim", "Não"], horizontal=True, index=None, key=f"conta_sim_{rcc}")
                num_unidades, qtd_torres, qtd_blocos, preco_religue, preco_servico = "", "", "", "", ""

                if conta_sim == "Sim":
                    col_cs1, col_cs2, col_cs3 = st.columns(3)
                    with col_cs1:
                        num_unidades = st.text_input("N° Unid autônomas (Aptos + áreas comuns/zeladoria):", key=f"num_unid_{rcc}")
                        qtd_torres = st.text_input("Qtd Torres:", key=f"qtd_torres_{rcc}")
                    with col_cs2:
                        qtd_blocos = st.text_input("Qtd Blocos:", key=f"qtd_blocos_{rcc}")
                        preco_religue = st.text_input("Valor preço de religue: R$", key=f"preco_rel_{rcc}")
                    with col_cs3:
                        preco_servico = st.text_input("Valor preço de serviço: R$", key=f"preco_serv_{rcc}")

                st.divider()
                obs_contrato = st.text_area("Obs.:", key=f"obs_c_{rcc}")

                st.divider()

                if st.button("📝 Gerar Texto Padrão do Contrato", type="primary"):
                    lines_out = []

                    if tipo_fluxo == "Gerar Minuta":
                        lines_out.append("** FAVOR GERAR MINUTA EM PDF PARA ENVIO AO CLIENTE **\n")

                    if motivo_solicitacao and motivo_solicitacao.strip():
                        lines_out.append(f"Descreva claramente o motivo da regularização do contrato: {motivo_solicitacao.strip()}")

                    req_str = ""
                    if requisicao_opt:
                        req_str = f"Requisição ( {'X' if requisicao_opt == 'Permanente' else ' '} ) Permanente ( {'X' if requisicao_opt == 'Provisório' else ' '} ) Provisório:"
                    
                    prop_str = f"Mesmo proprietário?(sim/não): {mesmo_prop_opt}" if mesmo_prop_opt else ""
                    
                    parte_tp = f"Contrato / Aditamento / Distrato: {tipo_contrato}" if tipo_contrato else ""
                    if req_str: parte_tp += f" {req_str}"
                    if prop_str: parte_tp += f" {prop_str}"
                    if parte_tp: lines_out.append(parte_tp)

                    cnpj_linha = []
                    if mesmo_cnpj_opt == "Não":
                        if cnpj_campo_val.strip(): cnpj_linha.append(f"Novo CNPJ: {cnpj_campo_val.strip()}")
                        if ie_campo_val.strip(): cnpj_linha.append(f"Nova I.E.: {ie_campo_val.strip()}")
                    if cnpj_linha:
                        lines_out.append(" ".join(cnpj_linha))

                    if endereco_padrao and endereco_padrao.strip():
                        lines_out.append(f"Endereço padrão ou entrega?: {endereco_padrao.strip()}")
                    
                    if tipo_fornecimento in ["Granel", "Ambos"] and preco_granel and preco_granel.strip():
                        lines_out.append(f"Preço Granel: {preco_granel.strip()}")

                    partes_cil = []
                    if tipo_fornecimento in ["Cilindro", "Ambos"]:
                        if p13_val.strip(): partes_cil.append(f"P13 = {p13_val.strip()}")
                        if p20_val.strip(): partes_cil.append(f"P20 = {p20_val.strip()}")
                        if p45_val.strip(): partes_cil.append(f"P45 = {p45_val.strip()}")
                    if partes_cil:
                        lines_out.append(f"Preço Cilindro: {' | '.join(partes_cil)}")
                    
                    if cond_pagamento and cond_pagamento.strip():
                        lines_out.append(f"Condição de pagamento: {cond_pagamento.strip()}")
                    
                    if tipo_fornecimento in ["Granel", "Ambos"] and consumo_granel_input and consumo_granel_input.strip():
                        val_g_fmt = consumo_granel_input.strip()
                        if not re.search(r'(?i)\bkgs?\b', val_g_fmt): val_g_fmt += " kgs"
                        lines_out.append(f"Consumo previsto (Granel) mensal: {val_g_fmt}")
                    
                    val_c_fmt = ""
                    if tipo_fornecimento in ["Cilindro", "Ambos"]:
                        if consumo_cilindro_input_kg and consumo_cilindro_input_kg.strip():
                            val_c_fmt = consumo_cilindro_input_kg.strip()
                            if not re.search(r'(?i)\bkgs?\b', val_c_fmt): val_c_fmt += " kgs"
                        elif consumo_cilindro_total_calc > 0:
                            val_c_fmt = f"{consumo_cilindro_total_calc} kgs"
                    if val_c_fmt:
                        lines_out.append(f"Qual consumo previsto (Cilindro) mensal: {val_c_fmt}")
                    
                    if vigencia and vigencia.strip():
                        lines_out.append(f"Vigência: {vigencia.strip()}")
                    
                    eq_filled = []
                    for i in range(1, int(qtd_entregas_c) + 1):
                        val_eq = eq_dict_c.get(i, "").strip()
                        if val_eq:
                            if qtd_entregas_c == 1: eq_filled.append(val_eq)
                            else: eq_filled.append(f"[Entrega {i:02d}] {val_eq}")
                    if eq_filled:
                        lines_out.append(f"Equipamentos: {' '.join(eq_filled)}")
                    
                    lines_out.append(f"Quem será o responsável pelas NF's pendentes? {resp_pendentes.strip()}")
                    lines_out.append(f"E-mail do novo proprietário que receberá o novo contrato: {email_novo_prop.strip()}")
                    
                    if tipo_fluxo == "Enviar para Assinatura":
                        if nome_testemunha and nome_testemunha.strip():
                            lines_out.append(f"Nome da Testemunha: {nome_testemunha.strip()}")
                        if email_testemunha and email_testemunha.strip():
                            lines_out.append(f"E-mail da Testemunha: {email_testemunha.strip()}")
                        
                        if responsaveis_dados:
                            for idx, resp in enumerate(responsaveis_dados, 1):
                                if resp['nome'].strip() or resp['email'].strip():
                                    sfx = f" {idx}" if len(responsaveis_dados) > 1 else ""
                                    if resp['nome'].strip():
                                        lines_out.append(f"Nome do Responsável pela assinatura{sfx}: {resp['nome'].strip()}")
                                    if resp['email'].strip():
                                        lines_out.append(f"E-mail do Responsável pela assinatura{sfx}: {resp['email'].strip()}")
                    
                    if conta_sim:
                        lines_out.append(f"Condomínio CONTA SIM?: {conta_sim}")
                        if conta_sim == "Sim":
                            if num_unidades and num_unidades.strip():
                                lines_out.append(f"N° Unid autônomas (Aptos + áreas comuns/zeladoria): {num_unidades.strip()}")
                            if qtd_torres and qtd_torres.strip():
                                lines_out.append(f"Qtd Torres: {qtd_torres.strip()}")
                            if qtd_blocos and qtd_blocos.strip():
                                lines_out.append(f"Qtd Blocos: {qtd_blocos.strip()}")
                            if preco_religue and preco_religue.strip():
                                lines_out.append(f"Valor preço de religue: R$ {preco_religue.strip()}")
                            if preco_servico and preco_servico.strip():
                                lines_out.append(f"Valor preço de serviço: R$ {preco_servico.strip()}")

                    if obs_contrato and obs_contrato.strip():
                        lines_out.append("")
                        lines_out.append(f"Obs.: {obs_contrato.strip()}")

                    texto_padrao_contrato = "\n".join(lines_out).strip()

                    st.success("✅ Texto padrão gerado com sucesso!")
                    st.text_area("Texto Gerado:", value=texto_padrao_contrato, height=450, key=f"txt_area_contrato_{rcc}")
                    botao_copiar_customizado(texto_padrao_contrato, "contrato_txt")

            # -------------------------------------------------------------
            # 3. APROVAÇÃO DE CONTRATO
            # -------------------------------------------------------------
            elif menu_tratativa == "📋 Aprovação de Contrato":
                rcap = st.session_state.reset_counter
                cabecalho_pagina("Aprovação de Contrato", "Formulário de solicitação de aprovação de contrato.")

                if st.button("🔄 Novo Cliente / Limpar Tela", key=f"btn_limp_aprov_{rcap}"):
                    st.session_state.reset_counter += 1
                    st.rerun()

                st.divider()

                st.subheader("1. Motivo")
                motivo_reg = st.text_input("Motivo da regularização *", key=f"ap_motivo_{rcap}")
                
                st.divider()

                st.subheader("2. Informações de Contato")
                c_ap1, c_ap2, c_ap3 = st.columns(3)
                with c_ap1: contato_ap = st.text_input("Contato *", key=f"ap_cont_{rcap}")
                with c_ap2: telefone_ap = st.text_input("Telefone *", key=f"ap_tel_{rcap}")
                with c_ap3: email_ap = st.text_input("E-mail *", key=f"ap_email_{rcap}")
                
                c_ap4, c_ap5 = st.columns(2)
                with c_ap4: 
                    atualizar_email = st.radio("Atualizar E-mail? *", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_atu_email_{rcap}")
                
                novo_email_ap = ""
                if atualizar_email == "Sim":
                    novo_email_ap = st.text_input("Novo E-mail *", key=f"ap_novo_email_{rcap}")

                st.divider()

                st.subheader("3. Dados do Contrato")
                c_ap6, c_ap7 = st.columns(2)
                with c_ap6: contrato_adit = st.radio("Contrato / Aditamento *", ["Contrato", "Aditamento"], horizontal=True, index=None, key=f"ap_tp_cont_{rcap}")
                with c_ap7: vigencia_ap = st.text_input("Vigência *", key=f"ap_vig_{rcap}")

                qtd_entregas_ap = st.number_input("Quantidade de endereços/centrais", min_value=1, value=1, step=1, key=f"qtd_ent_ap_{rcap}")
                equipamentos_ap = ""
                eq_dict_ap = {}
                if qtd_entregas_ap == 1:
                    equipamentos_ap = st.text_input("Equipamentos *", key=f"ap_eq_{rcap}")
                else:
                    st.markdown("**Equipamentos por Endereço de Entrega:**")
                    for i in range(1, int(qtd_entregas_ap) + 1):
                        eq_dict_ap[i] = st.text_input(f"Equipamentos - [Entrega {i}] *", key=f"ap_eq_ent_{i}_{rcap}")

                especificidade_ap = st.text_input("Existe especificidade sobre a solicitação? *", key=f"ap_esp_{rcap}")

                st.divider()

                st.subheader("4. Redimensionamento")
                redim = st.radio("Redimensionamento: *", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_redim_{rcap}")
                comodato_de, comodato_para, inc_tanques, env_pecas = "", "", "Não", "Não"
                
                if redim == "Sim":
                    c_p1, c_p2 = st.columns(2)
                    with c_p1: comodato_de = st.text_input("Comodato passou de:", key=f"ap_com_de_{rcap}")
                    with c_p2: comodato_para = st.text_input("Para:", key=f"ap_com_para_{rcap}")
                    
                    c_p3, c_p4 = st.columns(2)
                    with c_p3: inc_tanques = st.radio("Inclusão de tanques?", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_inc_tanq_{rcap}")
                    with c_p4: env_pecas = st.radio("Necessário lista de peças?", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_env_pec_{rcap}")

                st.divider()

                st.subheader("5. Condomínio Conta Sim & Portaria")
                implantacao_csim = st.radio("Implantação de conta sim: *", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_csim_{rcap}")
                env_pecas_ficha, env_ficha_cliente, tp_portaria, contato_resp_port, part_local, contato_sindico = "Não", "Não", "", "", "", ""
                
                if implantacao_csim == "Sim":
                    col_cs1, col_cs2 = st.columns(2)
                    with col_cs1: env_pecas_ficha = st.radio("Foi enviado lista de peças?", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_csim_pec_{rcap}")
                    with col_cs2: env_ficha_cliente = st.radio("Foi enviado ficha de clientes?", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_csim_ficha_{rcap}")
                    
                    tp_portaria = st.text_input("Tipo de portaria", key=f"ap_tp_port_{rcap}")
                    contato_resp_port = st.text_input("Contato do responsável (nº ap ou contato remota)", key=f"ap_cont_resp_{rcap}")
                    part_local = st.text_input("Particularidades do local", key=f"ap_part_local_{rcap}")
                    contato_sindico = st.text_input("Contato atualizado do síndico", key=f"ap_cont_sind_{rcap}")

                st.divider()

                st.subheader("6. Alteração de CNPJ & Títulos em Aberto")
                alt_cnpj = st.radio("Alteração de CNPJ ou razão social? *", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_alt_cnpj_{rcap}")
                mesmo_prop_opt = st.radio("Se trata do mesmo proprietário: *", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_mesmo_prop_{rcap}")
                possui_titulos_aberto = st.radio("Possui títulos em aberto? *", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_tit_aberto_{rcap}")
                
                neg_tit_input = ""
                if possui_titulos_aberto == "Sim":
                    neg_tit_input = st.text_input("Descreva a negociação realizada com o novo proprietário relacionado aos títulos em aberto:", key=f"ap_neg_tit_{rcap}")

                st.divider()

                st.subheader("7. Redução de Vigência")
                red_vig = st.radio("Redução de vigência? *", ["Sim", "Não"], horizontal=True, index=None, key=f"ap_red_vig_{rcap}")
                motivo_red_vig = ""
                if red_vig == "Sim":
                    motivo_red_vig = st.text_input("(Se sim, descreva o motivo):", key=f"ap_mot_red_{rcap}")

                st.divider()
                
                st.subheader("8. Projeto Padrão")
                col_proj1, col_proj2 = st.columns([3, 1])
                with col_proj1:
                    projeto_num_bloco7 = st.text_input("Projeto (Informe o número completo do projeto): *", key=f"ap_proj7_{rcap}")
                with col_proj2:
                    st.write(""); st.write("")
                    is_cilindros = st.checkbox("Cilindros", key=f"ap_cil_{rcap}")

                st.divider()

                if st.button("📝 Gerar Texto de Aprovação de Contrato", type="primary"):
                    campos_faltantes = []
                    if not motivo_reg.strip(): campos_faltantes.append("Motivo da regularização")
                    if not contato_ap.strip(): campos_faltantes.append("Contato")
                    if not telefone_ap.strip(): campos_faltantes.append("Telefone")
                    if not email_ap.strip(): campos_faltantes.append("E-mail")
                    
                    if not atualizar_email: 
                        campos_faltantes.append("Atualizar E-mail?")
                    elif atualizar_email == "Sim" and not novo_email_ap.strip(): 
                        campos_faltantes.append("Novo E-mail")
                        
                    if not contrato_adit: campos_faltantes.append("Contrato / Aditamento")
                    if not vigencia_ap.strip(): campos_faltantes.append("Vigência")
                    
                    eq_ap_texto = ""
                    if qtd_entregas_ap == 1:
                        if not equipamentos_ap.strip(): campos_faltantes.append("Equipamentos")
                        eq_ap_texto = equipamentos_ap.strip()
                    else:
                        eq_ap_linhas = []
                        for i in range(1, int(qtd_entregas_ap) + 1):
                            val_e = eq_dict_ap[i].strip()
                            if not val_e:
                                campos_faltantes.append(f"Equipamentos [Entrega {i}]")
                            else:
                                eq_ap_linhas.append(f"[Entrega {i}] {val_e}")
                        eq_ap_texto = " ".join(eq_ap_linhas)

                    if not especificidade_ap.strip(): campos_faltantes.append("Existe especificidade sobre a solicitação")
                    if not redim: campos_faltantes.append("Redimensionamento")
                    if not implantacao_csim: campos_faltantes.append("Implantação de conta sim")
                    if not alt_cnpj: campos_faltantes.append("Alteração de CNPJ ou razão social?")
                    if not mesmo_prop_opt: campos_faltantes.append("Se trata do mesmo proprietário")
                    if not possui_titulos_aberto: campos_faltantes.append("Possui títulos em aberto?")
                    if not is_cilindros and not projeto_num_bloco7.strip(): campos_faltantes.append("Projeto (Bloco 08)")
                    if not red_vig: campos_faltantes.append("Redução de vigência?")

                    if campos_faltantes:
                        st.error("⚠️ Não foi possível gerar o texto. Preencha as seguintes informações obrigatórias:\n\n- " + "\n- ".join(campos_faltantes))
                    else:
                        def sim_nao_box(val):
                            if val == "Sim": return "[ x ] sim [   ] não"
                            elif val == "Não": return "[   ] sim [ x ] não"
                            return "[   ] sim [   ] não"

                        def sim_nao_parentheses(val):
                            if val == "Sim": return "( X ) SIM (   ) NÃO"
                            elif val == "Não": return "(   ) SIM ( X ) NÃO"
                            return "(   ) SIM (   ) NÃO"

                        linhas_texto = []
                        proj_final = "N/A" if is_cilindros else projeto_num_bloco7.strip()
                        neg_final = neg_tit_input.strip() if possui_titulos_aberto == "Sim" and neg_tit_input.strip() else "n/a"

                        linhas_texto.append(f"Motivo da regularização: {motivo_reg.strip()}")
                        linhas_texto.append("")
                        
                        linhas_texto.append(f"Contato: {contato_ap.strip()}")
                        linhas_texto.append(f"Telefone: {telefone_ap.strip()}")
                        linhas_texto.append(f"E-mail: {email_ap.strip()}")
                        if atualizar_email == "Sim":
                            linhas_texto.append(f"Atualizar E-mail? {sim_nao_box(atualizar_email)} - Novo E-mail: {novo_email_ap.strip()}")
                        else:
                            linhas_texto.append(f"Atualizar E-mail? {sim_nao_box(atualizar_email)}")
                        linhas_texto.append("")
                        
                        linhas_texto.append(f"Contrato / Aditamento: {contrato_adit}")
                        linhas_texto.append(f"Vigência: {vigencia_ap.strip()}")
                        linhas_texto.append(f"Equipamentos: {eq_ap_texto}")
                        linhas_texto.append(f"Existe especificidade sobre a solicitação: {especificidade_ap.strip()}")
                        linhas_texto.append("")

                        linhas_texto.append(f"Redimensionamento: {sim_nao_box(redim)}")
                        if redim == "Sim":
                            linhas_texto.append(f"Comodato passou de: {comodato_de.strip()}")
                            linhas_texto.append(f"Para: {comodato_para.strip()}")
                            linhas_texto.append(f"Inclusão de tanques? {sim_nao_box(inc_tanques)}")
                            linhas_texto.append(f"Necessário lista de peças? {sim_nao_box(env_pecas)}")
                        linhas_texto.append("")

                        linhas_texto.append(f"Implantação de conta sim: {sim_nao_box(implantacao_csim)}")
                        if implantacao_csim == "Sim":
                            linhas_texto.append(f"Foi enviado lista de peças? {sim_nao_box(env_pecas_ficha)}")
                            linhas_texto.append(f"Foi enviado ficha de clientes? {sim_nao_box(env_ficha_cliente)}")
                            linhas_texto.append(f"Tipo de portaria: {tp_portaria.strip()}")
                            linhas_texto.append(f"Contato do responsável: {contato_resp_port.strip()}")
                            linhas_texto.append(f"Particularidades do local: {part_local.strip()}")
                            linhas_texto.append(f"Contato atualizado do síndico: {contato_sindico.strip()}")
                        linhas_texto.append("")

                        linhas_texto.append(f"Alteração de CNPJ ou razão social? {sim_nao_box(alt_cnpj)}")
                        linhas_texto.append(f"Se trata do mesmo proprietário: {sim_nao_parentheses(mesmo_prop_opt)}")
                        linhas_texto.append(f"Possui títulos em aberto {sim_nao_box(possui_titulos_aberto)}")
                        linhas_texto.append(f"Descreva a negociação realizada com o novo proprietário relacionado aos títulos em aberto: {neg_final}")
                        linhas_texto.append("")

                        linhas_texto.append(f"Projeto (Informe o número completo do projeto): {proj_final}")
                        linhas_texto.append("")

                        linhas_texto.append(f"Redução de vigência? {sim_nao_box(red_vig)}")
                        if red_vig == "Sim":
                            linhas_texto.append(f"(Se sim, descreva o motivo): {motivo_red_vig.strip()}")

                        texto_aprovacao = "\n".join(linhas_texto)

                        st.success("✅ Texto de Aprovação gerado com sucesso!")
                        st.text_area("Texto Gerado:", value=texto_aprovacao, height=500, key=f"txt_area_aprov_{rcap}")
                        botao_copiar_customizado(texto_aprovacao, "aprovacao_txt")

            # -------------------------------------------------------------
            # 4. ANIVERSÁRIO DE CONTRATO
            # -------------------------------------------------------------
            elif menu_tratativa == "🎂 Aniversário de Contrato":
                rca = st.session_state.reset_counter
                cabecalho_pagina("Aniversário de Contrato", "Calculadora de reajuste por IPCA acumulado de 12M e geração de formulário.")

                if st.button("🔄 Novo Cliente / Limpar Tela", key=f"btn_limp_aniv_{rca}"):
                    st.session_state.reset_counter += 1
                    st.rerun()

                st.divider()
                ipca_api, ipca_periodo = obter_ipca_acumulado_12m()
                if ipca_api is not None:
                    ipca_vigente = ipca_api
                    st.success(f"📊 **IPCA Acumulado de 12 meses (Consulta em tempo real — {ipca_periodo}):** `{ipca_vigente:.2f}%`")
                else:
                    st.warning(
                        "⚠️ **Erro ao consultar a inflação em tempo real.** "
                        "Não foi possível obter o índice atualizado no site do IBGE no momento. "
                        "Sugerimos informar o valor do **IPCA acumulado de 12 meses (%)** de forma manual abaixo:"
                    )
                    ipca_vigente = st.number_input(
                        "IPCA acumulado de 12 meses (%) — Preenchimento Manual",
                        min_value=0.0,
                        value=0.0,
                        step=0.01,
                        format="%.2f",
                        key=f"ipca_manual_{rca}"
                    )

                col_an1, col_an2 = st.columns(2)
                with col_an1: preco_anterior_input = st.text_input("Preço Anterior (R$)", value="7,7400", key=f"preco_ant_{rca}")
                with col_an2: clausula_contrato = st.radio("Cliente possui cláusula em contrato?", ["Sim", "Não"], horizontal=True, index=None, key=f"clausula_{rca}")

                st.divider()
                p_aniv_str = "0,0000"
                try:
                    val_limpo = preco_anterior_input.replace("R$", "").replace(" ", "").replace(".", "").replace(",", ".")
                    p_ant = float(val_limpo)
                    p_aniv = p_ant * (1 + (ipca_vigente / 100.0))
                    p_aniv_str = f"{p_aniv:.4f}".replace(".", ",")
                except ValueError:
                    pass

                if st.button("📝 Gerar Texto de Aniversário de Contrato", type="primary"):
                    if ipca_api is None and ipca_vigente <= 0.0:
                        st.warning("⚠️ **Atenção:** A consulta automática falhou e o IPCA manual está em 0,00%. Informe o índice manualmente acima caso necessário.")

                    if clausula_contrato == "Não":
                        st.warning("⚠️ **Atenção:** O cliente selecionado não possui cláusula de reajuste em contrato.")

                    clausula_txt = "\n\nCliente possui cláusula em contrato." if clausula_contrato == "Sim" else ""
                    
                    p_ant_fmt = preco_anterior_input.strip()
                    if not p_ant_fmt.startswith("R$"):
                        p_ant_fmt = f"R$ {p_ant_fmt}"

                    texto_aniversario = (
                        f"Aumento de Aniversário de contrato, IPCA - {ipca_vigente:.2f}%.{clausula_txt}\n\n"
                        f"Preço anterior: {p_ant_fmt}\n"
                        f"Preço Aniversário: R$ {p_aniv_str}"
                    )

                    st.success("✅ Texto gerado com sucesso!")
                    
                    col_v1, col_v2 = st.columns([1, 2])
                    with col_v1:
                        st.text_input("Preço Novo para Abertura da CI:", value=f"R$ {p_aniv_str}", disabled=False, key=f"valor_novo_ci_{rca}")
                    with col_v2:
                        st.write(""); st.write("")
                        botao_copiar_customizado(f"R$ {p_aniv_str}", "btn_copy_val_novo", label_btn="💵 Copiar Valor Novo")

                    st.text_area("Texto Gerado:", value=texto_aniversario, height=180, key=f"txt_area_aniv_{rca}")
                    botao_copiar_customizado(texto_aniversario, "aniversario_txt")

                st.divider()
                st.subheader("Tratativa com C.I.")
                ci_input = st.text_input("Número da C.I. (9 ou 11 dígitos)", placeholder="Ex: 588358982 ou 588.358.982", key=f"ci_num_{rca}")

                if st.button("📝 Gerar Texto Final com C.I.", type="primary"):
                    if ipca_api is None and ipca_vigente <= 0.0:
                        st.warning("⚠️ **Atenção:** A consulta automática falhou e o IPCA manual está em 0,00%. Informe o índice manualmente acima caso necessário.")

                    clausula_txt = "\n\nCliente possui cláusula em contrato." if clausula_contrato == "Sim" else ""
                    
                    p_ant_fmt = preco_anterior_input.strip()
                    if not p_ant_fmt.startswith("R$"):
                        p_ant_fmt = f"R$ {p_ant_fmt}"

                    ci_fmt = formatar_ci_num(ci_input)

                    texto_ci = (
                        f"Aumento de Aniversário de contrato, IPCA - {ipca_vigente:.2f}%.{clausula_txt}\n\n"
                        f"Preço anterior: {p_ant_fmt}\n"
                        f"Preço Aniversário: R$ {p_aniv_str}\n\n"
                        f"CI.: {ci_fmt} - Preço Aniversário"
                    )

                    st.success("✅ Texto com C.I. gerado com sucesso!")
                    st.text_area("Texto com C.I.:", value=texto_ci, height=220, key=f"txt_area_ci_{rca}")
                    botao_copiar_customizado(texto_ci, "ci_txt")

            # -------------------------------------------------------------
            # 5. FICHA DE CLIENTE
            # -------------------------------------------------------------
            elif menu_tratativa == "🗂️ Ficha de Cliente":
                rcf = st.session_state.reset_counter_fc
                cabecalho_pagina("Ficha de Cliente", "Preenchimento de condições contratuais e comerciais para ficha de cliente.")

                if st.button("🔄 Novo Cliente / Limpar Tela", key=f"btn_limp_fc_{rcf}"):
                    st.session_state.reset_counter_fc += 1
                    st.rerun()

                st.divider()

                motivo_fc = st.text_input("Motivo:", key=f"fc_motivo_{rcf}")

                col_fc_c1, col_fc_c2 = st.columns(2)
                with col_fc_c1:
                    contrato_ant_fc = st.text_input("Contrato / Aditamento Anterior:", key=f"fc_cont_ant_{rcf}")
                with col_fc_c2:
                    contrato_novo_fc = st.text_input("Contrato Novo:", key=f"fc_cont_novo_{rcf}")

                comodato_fc = st.text_input("Comodato:", key=f"fc_comodato_{rcf}")

                st.divider()

                tipo_forn_fc = st.radio(
                    "Tipo de Fornecimento:",
                    ["Granel", "Cilindro", "Ambos"],
                    horizontal=True,
                    index=None,
                    key=f"fc_tp_forn_{rcf}"
                )

                preco_granel_fc = ""
                p13_fc, p20_fc, p45_fc = "", "", ""
                consumo_granel_fc = ""
                consumo_cil_fc = ""

                if tipo_forn_fc in ["Granel", "Ambos"]:
                    st.markdown("**Dados Granel:**")
                    col_fc_g1, col_fc_g2 = st.columns(2)
                    with col_fc_g1:
                        preco_granel_fc = st.text_input("Preço Granel (/kg):", key=f"fc_preco_granel_{rcf}")
                    with col_fc_g2:
                        consumo_granel_fc = st.text_input("Consumo Mensal Previsto (Granel):", key=f"fc_cons_granel_{rcf}")

                if tipo_forn_fc in ["Cilindro", "Ambos"]:
                    st.markdown("**Dados Cilindro:**")
                    col_fc_p1, col_fc_p2, col_fc_p3 = st.columns(3)
                    with col_fc_p1:
                        p13_fc = st.text_input("Preço P13 (/und P13):", key=f"fc_p13_{rcf}")
                    with col_fc_p2:
                        p20_fc = st.text_input("Preço P20 (/und P20):", key=f"fc_p20_{rcf}")
                    with col_fc_p3:
                        p45_fc = st.text_input("Preço P45 (/und P45):", key=f"fc_p45_{rcf}")
                    consumo_cil_fc = st.text_input("Consumo Mensal Previsto (Cilindro):", key=f"fc_cons_cil_{rcf}")

                st.divider()

                col_fc_v1, col_fc_v2 = st.columns(2)
                with col_fc_v1:
                    cond_pag_fc = st.text_input("Condição de Pagamento:", key=f"fc_cond_pag_{rcf}")
                with col_fc_v2:
                    vigencia_fc = st.text_input("Vigência:", key=f"fc_vigencia_{rcf}")

                obs_fc = st.text_area("Obs.:", key=f"fc_obs_{rcf}")

                st.divider()

                if st.button("📝 Gerar Texto da Ficha de Cliente", type="primary", key=f"btn_gerar_fc_{rcf}"):
                    linhas_fc = []
                    linhas_fc.append(f"CONTRATO / ADITAMENTO ANTERIOR: {contrato_ant_fc.strip()}".rstrip())
                    linhas_fc.append(f"CONTRATO NOVO: {contrato_novo_fc.strip()}".rstrip())
                    linhas_fc.append(f"COMODATO: {comodato_fc.strip()}".rstrip())

                    if tipo_forn_fc in ["Granel", "Ambos"]:
                        p_g = preco_granel_fc.strip()
                        if p_g:
                            p_g_clean = re.sub(r'(?i)\s*/\s*kg\s*$', '', p_g).strip()
                            linhas_fc.append(f"PREÇO GRANEL: {p_g_clean} /kg")
                        else:
                            linhas_fc.append("PREÇO GRANEL:")

                    if tipo_forn_fc in ["Cilindro", "Ambos"]:
                        partes_cil_fc = []
                        if p13_fc.strip():
                            p13_clean = re.sub(r'(?i)\s*/\s*und(\s*p13)?\s*$', '', p13_fc.strip()).strip()
                            partes_cil_fc.append(f"{p13_clean} /und P13")
                        if p20_fc.strip():
                            p20_clean = re.sub(r'(?i)\s*/\s*und(\s*p20)?\s*$', '', p20_fc.strip()).strip()
                            partes_cil_fc.append(f"{p20_clean} /und P20")
                        if p45_fc.strip():
                            p45_clean = re.sub(r'(?i)\s*/\s*und(\s*p45)?\s*$', '', p45_fc.strip()).strip()
                            partes_cil_fc.append(f"{p45_clean} /und P45")
                        linhas_fc.append(f"PREÇO CILINDRO: {' | '.join(partes_cil_fc)}".rstrip())

                    if tipo_forn_fc in ["Granel", "Ambos"]:
                        linhas_fc.append(f"CONSUMO MENSAL PREVISTO GRANEL: {consumo_granel_fc.strip()}".rstrip())

                    if tipo_forn_fc in ["Cilindro", "Ambos"]:
                        linhas_fc.append(f"CONSUMO MENSAL PREVISTO CILINDRO: {consumo_cil_fc.strip()}".rstrip())

                    linhas_fc.append(f"CONDIÇÃO DE PAGAMENTO: {cond_pag_fc.strip()}".rstrip())
                    linhas_fc.append(f"VIGÊNCIA: {vigencia_fc.strip()}".rstrip())
                    linhas_fc.append("")
                    linhas_fc.append(f"Motivo: {motivo_fc.strip()}".rstrip())

                    if obs_fc.strip():
                        linhas_fc.append("")
                        linhas_fc.append(f"Obs.: {obs_fc.strip()}")

                    texto_ficha_cliente = "\n".join(linhas_fc)

                    st.success("✅ Texto da Ficha de Cliente gerado com sucesso!")
                    st.text_area("Texto Gerado:", value=texto_ficha_cliente, height=320, key=f"txt_area_fc_{rcf}")
                    botao_copiar_customizado(texto_ficha_cliente, "ficha_cliente_txt")


# =====================================================================
# ABA 2: AGENDA DE OCORRÊNCIAS
# =====================================================================
if aba_agenda is not None:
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
            arquivo_excel = st.file_uploader(
                "📂 Importar Planilha Excel", 
                type=["xlsx", "xls"],
                key="uploader_agenda_excel_novo"
            )
            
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
                    
                    if "Tratadas_Temp" not in st.session_state:
                        st.session_state.Tratadas_Temp = set()

                    df_pendentes = df[df[COL_FECHAMENTO].isna()].copy()
                    df_pendentes[COL_OCORRENCIA] = pd.to_numeric(df_pendentes[COL_OCORRENCIA], errors='coerce')
                    df_pendentes = df_pendentes.dropna(subset=[COL_OCORRENCIA])
                    df_pendentes[COL_OCORRENCIA] = df_pendentes[COL_OCORRENCIA].astype(int)
                    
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
                        st.dataframe(df_exibicao, hide_index=True, use_container_width=True)

                except Exception as e:
                    st.error(f"⚠️ Ocorreu um erro ao processar o arquivo. Certifique-se de que é o relatório correto. Erro técnico: {e}")
            else:
                st.info("👆 Por favor, faça o upload da planilha atualizada de ocorrências no menu lateral esquerdo para carregar o dashboard.")


# =====================================================================
# ABA 3: STATUS DE CONTRATOS
# =====================================================================
if aba_contratos is not None:
    with aba_contratos:
        cabecalho_pagina("Status de Contratos", "Acompanhamento de clientes em processo de contrato.")
        status_contratos = ["Elaboração de Contrato", "Aguardando Ass do Cliente", "Aguardando Ass do Gerente", "Processo Enviado"]
        cores_contratos = {
            "Elaboração de Contrato": "🔴", 
            "Aguardando Ass do Cliente": "🟠", 
            "Aguardando Ass do Gerente": "🟡", 
            "Processo Enviado": "🟢"
        }
        renderizar_painel_acompanhamento("contrato", status_contratos, cores_contratos)


# =====================================================================
# ABA 4: STATUS DE VENDAS
# =====================================================================
if aba_vendas is not None:
    with aba_vendas:
        cabecalho_pagina("Status de Vendas", "Acompanhamento de clientes em negociação e venda.")
        status_vendas = ["Negociação Criada", "Aguardando Ass Cliente", "Processo despachado", "OC Venda de peça externo aberta", "Instalação / Serviço executado"]
        cores_vendas = {
            "Negociação Criada": "🔴", 
            "Aguardando Ass Cliente": "🟠", 
            "Processo despachado": "🟡", 
            "OC Venda de peça externo aberta": "🔵", 
            "Instalação / Serviço executado": "🟢"
        }
        renderizar_painel_acompanhamento("venda", status_vendas, cores_vendas)


# =====================================================================
# ABA 5: INDICAÇÃO DE PROSPECTS
# =====================================================================
if aba_prospects is not None:
    with aba_prospects:
        cabecalho_pagina("Indicação de Prospects", "Controle e acompanhamento de indicações de novos prospects.")
        status_prospects = ["Prospect Lançado", "Abastecimento Realizado", "Cliente Não Fechado"]
        cores_prospects = {
            "Prospect Lançado": "🔵",
            "Abastecimento Realizado": "🟢",
            "Cliente Não Fechado": "🔴"
        }
        renderizar_painel_acompanhamento("prospect", status_prospects, cores_prospects)


# =====================================================================
# ABA: REATIVAÇÃO DE CLIENTES
# =====================================================================
if aba_reativacao is not None:
    with aba_reativacao:
        cabecalho_pagina("Reativação de Clientes", "Acompanhamento de clientes em reativação e do volume (kg) do comodato.")
        status_reativacao = [
            "Negociação Iniciada", "1º Abastecimento", "2º Abastecimento", "3º Abastecimento",
            "C.I. Lançada", "Pago", "Cancelamento"
        ]
        cores_reativacao = {
            "Negociação Iniciada": "🟣",   # Roxo
            "1º Abastecimento": "🟡",      # Amarelo
            "2º Abastecimento": "🟠",      # Laranja
            "3º Abastecimento": "💠",      # Azul-Claro
            "C.I. Lançada": "🔵",          # Azul-Escuro
            "Pago": "🟢",                  # Verde
            "Cancelamento": "🔴"           # Vermelho
        }
        hex_reativacao = {
            "Negociação Iniciada": "#8B5CF6",
            "1º Abastecimento": "#EAB308",
            "2º Abastecimento": "#F97316",
            "3º Abastecimento": "#38BDF8",
            "C.I. Lançada": "#1D4ED8",
            "Pago": "#22C55E",
            "Cancelamento": "#EF4444"
        }
        renderizar_painel_comodato("reativacao", status_reativacao, cores_reativacao, hex_reativacao, "Comodato")


# =====================================================================
# ABA: CONSUMO EXTRA
# =====================================================================
if aba_consumo_extra is not None:
    with aba_consumo_extra:
        cabecalho_pagina("Consumo Extra", "Acompanhamento de comodato adicionado e do volume (kg) de consumo extra.")
        status_consumo_extra = [
            "Negociação Iniciada", "Contrato Assinado", "Instalado", "Abastecido",
            "C.I. Lançada", "Pago", "Declinado"
        ]
        cores_consumo_extra = {
            "Negociação Iniciada": "🟣",   # Roxo
            "Contrato Assinado": "🟡",     # Amarelo
            "Instalado": "🟠",             # Laranja
            "Abastecido": "💠",            # Azul-Claro
            "C.I. Lançada": "🔵",          # Azul-Escuro
            "Pago": "🟢",                  # Verde
            "Declinado": "🔴"              # Vermelho
        }
        hex_consumo_extra = {
            "Negociação Iniciada": "#8B5CF6",
            "Contrato Assinado": "#EAB308",
            "Instalado": "#F97316",
            "Abastecido": "#38BDF8",
            "C.I. Lançada": "#1D4ED8",
            "Pago": "#22C55E",
            "Declinado": "#EF4444"
        }
        renderizar_painel_comodato("consumo_extra", status_consumo_extra, cores_consumo_extra, hex_consumo_extra, "Comodato Adicionado")


# =====================================================================
# ABA 6: BLOCO DE NOTAS PESSOAL
# =====================================================================
if aba_notas is not None:
    with aba_notas:
        col_menu_notas, col_conteudo_notas = st.columns([1, 4])
        usuario_atual = st.session_state.usuario_atual
        notas_usuario = carregar_banco_notas(usuario_atual)

        with col_menu_notas:
            st.markdown("### 📓 Minhas Notas")
            if st.button("➕ Nova Nota", type="primary", use_container_width=True):
                st.session_state.nota_selecionada_id = None
                st.rerun()
                
            st.divider()
            if not notas_usuario:
                st.caption("Nenhuma nota cadastrada.")
            else:
                for n_id, n_data in notas_usuario.items():
                    if st.button(n_data.get("titulo", "Sem Título"), key=f"btn_n_{n_id}", use_container_width=True):
                        st.session_state.nota_selecionada_id = n_id
                        st.rerun()

        with col_conteudo_notas:
            cabecalho_pagina("Bloco de Notas Pessoal", "Anotações vinculadas à sua conta e salvas na nuvem.")
            id_atual = st.session_state.nota_selecionada_id
            
            t_val = notas_usuario[id_atual]["titulo"] if id_atual in notas_usuario else ""
            c_val = notas_usuario[id_atual]["cliente"] if id_atual in notas_usuario else ""
            txt_val = notas_usuario[id_atual]["texto"] if id_atual in notas_usuario else ""

            with st.form("form_nota"):
                c1, c2 = st.columns(2)
                with c1: tit = st.text_input("Título", value=t_val)
                with c2: cli = st.text_input("Cliente", value=c_val)
                txt = st.text_area("Anotação", value=txt_val, height=200)
                
                b1, b2, _ = st.columns([1.4, 1.2, 3.4])
                with b1: btn_s = st.form_submit_button("💾 Salvar na Nuvem", type="primary")
                with b2: btn_d = st.form_submit_button("🗑️ Apagar") if id_atual else False

                if btn_s and tit:
                    target_id = id_atual if id_atual else str(uuid.uuid4())
                    if salvar_nota(target_id, usuario_atual, tit, cli, txt):
                        st.session_state.nota_selecionada_id = target_id
                        st.success("✅ Salvo com sucesso no banco de dados!")
                        st.rerun()
                if btn_d and id_atual:
                    if apagar_nota(id_atual):
                        st.session_state.nota_selecionada_id = None
                        st.rerun()


# =====================================================================
# PAINEL ADMIN / SUPERVISOR
# =====================================================================
if aba_admin is not None:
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

# --- BARRA LATERAL LOGOUT ---
st.sidebar.divider()
if st.sidebar.button("🚪 Sair (Logout)", use_container_width=True):
    st.session_state.autenticado = False
    st.session_state.usuario_atual = ""
    st.session_state.e_admin = False
    st.session_state.e_supervisor = False
    st.session_state.troca_obrigatoria = False
    st.session_state.df_excel_agenda = None
    st.rerun()
