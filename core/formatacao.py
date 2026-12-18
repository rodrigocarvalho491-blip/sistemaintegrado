"""Formatação e conversão de valores (moeda, C.I.)."""

import re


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


def formatar_ci_num(ci_str):
    digits = re.sub(r'\D', '', str(ci_str))
    if len(digits) == 9:
        return f"{digits[:3]}.{digits[3:6]}.{digits[6:]}"
    elif len(digits) == 11:
        return f"{digits[:3]}.{digits[3:6]}.{digits[6:9]}"
    elif digits:
        return ci_str.strip()
    return "000.000.000"
