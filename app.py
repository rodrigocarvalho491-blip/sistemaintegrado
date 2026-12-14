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

@st.cache_resource
def init_supabase() -> Client:
    try:
        url = st.secrets["supabase"]["URL"]
        key = st.secrets["supabase"]["KEY"]
        return create_client(url, key)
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
        if usuario == "admin":
            nivel_acesso = "admin"
        payload = {
            "usuario": usuario,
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

def _processar_rows_acompanhamento(rows):
    dados = {}
    cache_vig = st.session_state.get("vigencia_local_cache", {})
    cache_val = st.session_state.get("valor_proposta_local_cache", {})
    cache_com = st.session_state.get("comissao_local_cache", {})
    cache_cid = st.session_state.get("cidade_local_cache", {})
    for row in (rows or []):
        obs_limpa, com_obs, val_obs, cid_obs = _extrair_metadados_obs(row.get("observacoes", ""))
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

def salvar_acompanhamento(id_reg, usuario, tipo, codigo_cliente, nome_cliente, status, ano, mes, observacoes="", vigencia="", valor_proposta="", comissao="", cidade=""):
    data_mod = datetime.now().strftime("%d/%m/%Y %H:%M")
    obs_limpa, _, _, _ = _extrair_metadados_obs(observacoes)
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
LOGO_PATH = os.path.join(DIRETORIO_ATUAL, "logo.png")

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
.cg-logo { height: 54px; width: auto; display: block; }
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
.cg-side-logo { height: 42px; width: auto; display: inline-block; }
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

LOGO_EMBEDDED_B64 = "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"

def obter_logo_pdf_path():
    try:
        os.makedirs(".streamlit", exist_ok=True)
        caminho_cache = os.path.join(".streamlit", "logo_atualizado.png")
        with open(caminho_cache, "wb") as f_img:
            f_img.write(base64.b64decode(LOGO_EMBEDDED_B64))
        return caminho_cache
    except Exception:
        return LOGO_PATH

@st.cache_data(show_spinner=False)
def _logo_base64(caminho):
    if LOGO_EMBEDDED_B64:
        return LOGO_EMBEDDED_B64
    try:
        with open(caminho, "rb") as f:
            return base64.b64encode(f.read()).decode("ascii")
    except Exception:
        return ""

def _logo_html(classe_img, classe_wrapper=""):
    b64 = _logo_base64(LOGO_PATH)
    if not b64: return ""
    img_tag = f'<img class="{classe_img}" src="data:image/png;base64,{b64}" alt="Logo">'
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
def renderizar_kanban_interativo_html(tipo_acompanhamento, cards_por_mes, meses_nomes, id_editando, pending_target_id, lista_status=None, dict_cores=None):
    is_contrato = (tipo_acompanhamento == "contrato")
    is_prospect = (tipo_acompanhamento == "prospect")
    lista_status = lista_status or []
    dict_cores = dict_cores or {}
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

            partes_meta = []
            if usr_dono:
                partes_meta.append(f'<div class="kb-card-meta kb-card-user">👤 {usr_dono}</div>')

            if is_contrato and vig:
                partes_meta.append(f'<div class="kb-card-meta kb-card-vig">📅 {vig}</div>')
            elif is_prospect and cid_prospect:
                partes_meta.append(f'<div class="kb-card-meta kb-card-vig">📍 {cid_prospect}</div>')
            elif not is_contrato and not is_prospect:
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

            meta_div = f'<div class="kb-card-meta-group">{"".join(partes_meta)}</div>' if partes_meta else ""

            cards_html += f"""
            <div class="kb-card {is_selected}" draggable="true" data-id="{cid}" data-status="{st_atual}"
                 ondragstart="handleDragStart(event, '{cid}')"
                 ondragend="handleDragEnd(event)"
                 onclick="handleCardClick(event, '{cid}')"
                 oncontextmenu="handleCardContextMenu(event, '{cid}')">
                <div class="kb-card-top">{cor} {cod}</div>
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
        for st_name in lista_status:
            cor = dict_cores.get(st_name, "⚪")
            st.markdown(f"{cor} **{st_name}**")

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
    aba_notas = None
else:
    aba_tratativa = abas_sistema[0]
    aba_agenda = abas_sistema[1]
    aba_contratos = abas_sistema[2]
    aba_vendas = abas_sistema[3]
    aba_prospects = abas_sistema[4]
    aba_notas = abas_sistema[5]
    aba_admin = abas_sistema[6] if st.session_state.e_supervisor else None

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
                            pdf = RelatorioPDF(cod_cliente=cod_cliente, nome_cliente=nome_cliente, logo_path=obter_logo_pdf_path())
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

        if is_master_admin:
            cabecalho_pagina(
                "Painel de Administração Master",
                "Controle total de colaboradores, supervisores e administradores: cadastro, alteração, reset de senha e exclusão."
            )
            st.info("⭐ **Acesso Master (Admin):** Você possui permissão total para cadastrar, alterar, resetar senhas e excluir todos os usuários do sistema.")
        else:
            cabecalho_pagina(
                "Painel de Gestão de Usuários",
                "Cadastro, alteração, reset de senha e exclusão restritos exclusivamente aos usuários convencionais."
            )
            st.info("📊 **Acesso Supervisor:** Você pode cadastrar, alterar, resetar e excluir apenas usuários de perfil **convencional**. Contas de Administrador e Supervisor são protegidas.")

        banco_usuarios = carregar_banco_usuarios()

        def _nivel_normalizado(info_u):
            return str(info_u.get("nivel_acesso", "convencional")).strip().lower()

        def _pode_gerenciar_usuario(alvo_u, info_u):
            if is_master_admin:
                return True
            if is_sup_access:
                return (alvo_u != "admin") and (_nivel_normalizado(info_u) == "convencional")
            return False

        def _rotulo_nivel(nivel_str):
            n = str(nivel_str).strip().lower()
            if n == "admin":
                return "Administrador"
            elif n == "supervisor":
                return "Supervisor"
            return "Convencional"

        usuarios_gerenciaveis = sorted(
            [u for u, info in banco_usuarios.items() if _pode_gerenciar_usuario(u, info)],
            key=lambda x: (0 if x == "admin" else 1, x)
        )

        col_adm1, col_adm2 = st.columns([1, 1])

        with col_adm1:
            st.subheader("1. Cadastrar Novo Usuário")
            st.caption("A senha inicial será sempre **123456** com troca obrigatória no primeiro acesso.")

            with st.form("form_novo_usuario"):
                novo_user = st.text_input("Nome do Usuário", placeholder="ex: rodrigo.carvalho").strip().lower()
                if is_master_admin:
                    nivel_acesso = st.selectbox("Nível de Acesso", ["convencional", "supervisor", "admin"])
                else:
                    nivel_acesso = st.selectbox("Nível de Acesso", ["convencional"], disabled=True)
                btn_cadastrar = st.form_submit_button("➕ Cadastrar Usuário", type="primary")

                if btn_cadastrar:
                    if not novo_user:
                        st.error("⚠️ Preencha o nome do usuário.")
                    elif novo_user in banco_usuarios:
                        st.warning(f"⚠️ O usuário '{novo_user}' já existe.")
                    elif not is_master_admin and nivel_acesso != "convencional":
                        st.error("⛔ Acesso negado: Supervisores podem cadastrar apenas usuários convencionais.")
                    else:
                        nivel_destino = nivel_acesso if is_master_admin else "convencional"
                        if salvar_usuario(novo_user, "123456", nivel_acesso=nivel_destino, precisa_trocar=True):
                            st.success(f"✅ Usuário **{novo_user}** criado com sucesso no banco de dados!")
                            st.rerun()

        with col_adm2:
            st.subheader("2. Alterar Usuário & Reset de Senha")
            if usuarios_gerenciaveis:
                user_sel_gerenciar = st.selectbox(
                    "Selecione o Usuário:",
                    usuarios_gerenciaveis,
                    format_func=lambda u: f"{u} ({_rotulo_nivel(banco_usuarios[u].get('nivel_acesso', 'convencional'))})",
                    key="sel_gerenciar_usuario"
                )
                info_sel = banco_usuarios[user_sel_gerenciar]
                nivel_atual_sel = _nivel_normalizado(info_sel)
                is_root_admin = (user_sel_gerenciar == "admin")

                with st.form(f"form_alterar_usuario_{user_sel_gerenciar}"):
                    novo_nome_ed = st.text_input(
                        "Alterar Nome de Usuário",
                        value=user_sel_gerenciar,
                        disabled=is_root_admin
                    ).strip().lower()

                    if is_master_admin:
                        opcoes_niv_ed = ["convencional", "supervisor", "admin"]
                        idx_niv_ed = opcoes_niv_ed.index(nivel_atual_sel) if nivel_atual_sel in opcoes_niv_ed else 0
                        novo_nivel_ed = st.selectbox(
                            "Alterar Nível de Acesso",
                            opcoes_niv_ed,
                            index=idx_niv_ed,
                            disabled=is_root_admin
                        )
                    else:
                        novo_nivel_ed = "convencional"
                        st.selectbox(
                            "Nível de Acesso",
                            ["convencional"],
                            index=0,
                            disabled=True
                        )

                    if is_root_admin:
                        st.caption("🔒 O login master 'admin' mantém seu nome e nível Administrador protegidos.")

                    btn_salvar_ed = st.form_submit_button("💾 Salvar Alterações do Usuário", type="primary")
                    if btn_salvar_ed:
                        banco_atualizado = carregar_banco_usuarios()
                        if user_sel_gerenciar not in banco_atualizado or not _pode_gerenciar_usuario(user_sel_gerenciar, banco_atualizado[user_sel_gerenciar]):
                            st.error("⛔ Acesso negado: Você não tem permissão para alterar este usuário.")
                        elif not is_master_admin and novo_nivel_ed != "convencional":
                            st.error("⛔ Acesso negado: Supervisores podem gerenciar apenas usuários convencionais.")
                        else:
                            nivel_final_ed = novo_nivel_ed if is_master_admin else "convencional"
                            ok_alt, msg_erro = alterar_usuario(
                                user_sel_gerenciar,
                                novo_nome_ed,
                                nivel_final_ed,
                                banco_atualizado[user_sel_gerenciar]
                            )
                            if ok_alt:
                                if st.session_state.usuario_atual == user_sel_gerenciar and novo_nome_ed != user_sel_gerenciar:
                                    st.session_state.usuario_atual = novo_nome_ed
                                st.success(f"✅ Dados do usuário **{novo_nome_ed}** atualizados com sucesso!")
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
                st.info("ℹ️ Nenhum usuário disponível para alteração ou reset no seu nível de permissão.")

        st.divider()
        st.subheader("3. Usuários Cadastrados & Exclusão")

        data_users = []
        for k in sorted(banco_usuarios.keys(), key=lambda x: (0 if x == "admin" else 1, x)):
            v = banco_usuarios[k]
            nivel_txt = _rotulo_nivel(v.get("nivel_acesso", "convencional"))
            if k == "admin":
                nivel_txt = "Administrador (Master)"

            data_users.append({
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
                    format_func=lambda u: f"{u} ({_rotulo_nivel(banco_usuarios[u].get('nivel_acesso', 'convencional'))})",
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
