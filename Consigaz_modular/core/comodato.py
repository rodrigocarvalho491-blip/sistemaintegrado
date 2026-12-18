"""Comodato (cilindros e tanques): catálogo de pesos, leitura/gravação e cálculo do volume em kg."""

import re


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
