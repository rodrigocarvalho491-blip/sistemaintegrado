from kanban import renderizar_painel_comodato
from visual import cabecalho_pagina


def render():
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
