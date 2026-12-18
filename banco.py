import re
from datetime import datetime
import streamlit as st
from supabase import create_client, Client


# --- CONEXÃO COM O SUPABASE ---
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
