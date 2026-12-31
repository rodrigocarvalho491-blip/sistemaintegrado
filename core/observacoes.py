"""Metadados (cidade, vigência, comissão...) gravados dentro do texto das observações."""

import re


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


# --- Nº da C.I. (aba Reativação de Clientes): gravado na observação como [[CI:588.591.909]] ---

def formatar_ci(valor):
    """Deixa só os números e agrupa de 3 em 3 a partir da direita: 588591909 -> 588.591.909."""
    digitos = re.sub(r"\D", "", str(valor or ""))[:12]
    grupos = []
    while len(digitos) > 3:
        grupos.insert(0, digitos[-3:])
        digitos = digitos[:-3]
    if digitos:
        grupos.insert(0, digitos)
    return ".".join(grupos)


def _extrair_ci_obs(obs_raw):
    txt = str(obs_raw or "")
    m = re.search(r'\[\[CI:(.*?)\]\]', txt)
    ci = m.group(1).strip() if m else ""
    txt = re.sub(r'\s*\[\[CI:.*?\]\]', '', txt)
    return txt.strip(), ci


def _anexar_ci_obs(obs_limpa, ci=""):
    base = str(obs_limpa or "").strip()
    ci_fmt = formatar_ci(ci)
    if ci_fmt:
        base = (base + "\n" if base else "") + f"[[CI:{ci_fmt}]]"
    return base.strip()
