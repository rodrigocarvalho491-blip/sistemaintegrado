"""Conexão com o Supabase e todas as leituras/gravações (usuários, notas e acompanhamentos)."""

import streamlit as st
import uuid
from datetime import datetime
from supabase import Client, create_client

from core.comodato import _anexar_comodato_obs, _extrair_comodato_obs
from core.observacoes import _anexar_ci_obs, _anexar_metadados_obs, _extrair_ci_obs, _extrair_metadados_obs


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


def _processar_rows_acompanhamento(rows):
    dados = {}
    cache_vig = st.session_state.get("vigencia_local_cache", {})
    cache_val = st.session_state.get("valor_proposta_local_cache", {})
    cache_com = st.session_state.get("comissao_local_cache", {})
    cache_cid = st.session_state.get("cidade_local_cache", {})
    for row in (rows or []):
        obs_sem_comodato, comodato_obs = _extrair_comodato_obs(row.get("observacoes", ""))
        row["comodato"] = comodato_obs
        obs_sem_comodato, ci_obs = _extrair_ci_obs(obs_sem_comodato)
        row["ci"] = ci_obs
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


def salvar_acompanhamento(id_reg, usuario, tipo, codigo_cliente, nome_cliente, status, ano, mes, observacoes="", vigencia="", valor_proposta="", comissao="", cidade="", comodato="", ci=""):
    data_mod = datetime.now().strftime("%d/%m/%Y %H:%M")
    obs_limpa, _, _, _ = _extrair_metadados_obs(observacoes)
    obs_limpa, _ = _extrair_comodato_obs(obs_limpa)
    obs_limpa = _anexar_comodato_obs(obs_limpa, comodato)
    obs_limpa, _ = _extrair_ci_obs(obs_limpa)
    obs_limpa = _anexar_ci_obs(obs_limpa, ci)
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


# --- OCORRÊNCIAS TRATADAS (Agenda de Ocorrências) ---
# Tabela no Supabase: ocorrencias_tratadas (ver CRIAR_TABELA_OCORRENCIAS.sql).
# Regra: o arquivo importado é sempre a base. A marcação "tratada" é uma ponte temporária que
# vale SOMENTE para o arquivo em que foi feita (identificado pelo hash do conteúdo) e para o
# usuário que marcou. Ao importar um arquivo diferente, as marcações antigas deixam de valer
# e são apagadas: quem manda é o novo arquivo.

def carregar_ocorrencias_tratadas(usuario, arquivo_hash):
    """Devolve ({numero_ocorrencia: {dados}}, erro) das marcações do usuário feitas neste arquivo.
    Marcações de outros arquivos são apagadas. Em caso de erro (ex.: tabela não criada) devolve ({}, "mensagem")."""
    try:
        res = supabase.table("ocorrencias_tratadas").select("*").eq("usuario", usuario).execute()
        tratadas, obsoletas = {}, []
        for row in res.data or []:
            if row.get("arquivo_hash") == arquivo_hash:
                try:
                    tratadas[int(row["numero_ocorrencia"])] = row
                except Exception:
                    continue
            else:
                obsoletas.append(row.get("id"))
        for id_obs in obsoletas:
            try:
                supabase.table("ocorrencias_tratadas").delete().eq("id", id_obs).execute()
            except Exception:
                pass
        return tratadas, None
    except Exception as e:
        return {}, str(e)


def marcar_ocorrencias_tratadas(itens, usuario, arquivo_hash):
    """itens: lista de dicts {numero, cliente, classificacao}. Devolve (ok, erro)."""
    data_mod = datetime.now().strftime("%d/%m/%Y %H:%M")
    try:
        for it in itens:
            numero = int(it["numero"])
            supabase.table("ocorrencias_tratadas").upsert({
                "id": f"{usuario}|{numero}",
                "numero_ocorrencia": numero,
                "usuario": usuario,
                "arquivo_hash": arquivo_hash,
                "cliente": str(it.get("cliente", "") or ""),
                "classificacao": str(it.get("classificacao", "") or ""),
                "data_tratada": data_mod,
            }).execute()
        return True, None
    except Exception as e:
        return False, str(e)


def reabrir_ocorrencias(numeros, usuario):
    """Remove a marcação de 'tratada' do usuário. Devolve (ok, erro)."""
    try:
        for n in numeros:
            supabase.table("ocorrencias_tratadas").delete().eq("id", f"{usuario}|{int(n)}").execute()
        return True, None
    except Exception as e:
        return False, str(e)


# --- ADMINISTRADORAS DE CONDOMÍNIOS ---
# Tabela no Supabase: administradoras (ver CRIAR_TABELA_ADMINISTRADORAS.sql).
# Aba de visão geral: todos os usuários veem e editam todos os registros.

def carregar_administradoras():
    """Devolve (lista_de_dicts, erro). Em caso de erro (ex.: tabela não criada) devolve ([], "mensagem")."""
    try:
        res = supabase.table("administradoras").select("*").execute()
        linhas = []
        for r in res.data or []:
            linhas.append({
                "id": r.get("id"),
                "nome": str(r.get("nome") or ""),
                "responsavel": str(r.get("responsavel") or ""),
                "contato": str(r.get("contato") or ""),
                "qtd_administrados": int(r.get("qtd_administrados") or 0),
                "qtd_consigaz": int(r.get("qtd_consigaz") or 0),
                "atualizado_por": str(r.get("atualizado_por") or ""),
                "atualizado_em": str(r.get("atualizado_em") or ""),
            })
        return linhas, None
    except Exception as e:
        return [], str(e)


def salvar_administradora(id_adm, nome, responsavel, contato, qtd_administrados, qtd_consigaz, usuario):
    """Cria (id_adm vazio) ou atualiza uma administradora. Devolve (ok, erro)."""
    try:
        if not id_adm:
            id_adm = str(uuid.uuid4())
        supabase.table("administradoras").upsert({
            "id": id_adm,
            "nome": nome.strip(),
            "responsavel": responsavel.strip(),
            "contato": contato.strip(),
            "qtd_administrados": int(qtd_administrados),
            "qtd_consigaz": int(qtd_consigaz),
            "atualizado_por": usuario,
            "atualizado_em": datetime.now().strftime("%d/%m/%Y %H:%M"),
        }).execute()
        return True, None
    except Exception as e:
        return False, str(e)


def excluir_administradora(id_adm):
    """Remove uma administradora. Devolve (ok, erro)."""
    try:
        supabase.table("administradoras").delete().eq("id", id_adm).execute()
        return True, None
    except Exception as e:
        return False, str(e)
