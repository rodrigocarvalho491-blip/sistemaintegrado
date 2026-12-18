"""Serviços externos: consulta de CNPJ e IPCA acumulado (IBGE)."""

import html as html_lib
import re
import requests
import streamlit as st
from datetime import datetime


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
