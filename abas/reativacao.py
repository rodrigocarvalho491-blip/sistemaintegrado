"""Aba 🔁 Reativação de Clientes."""

from componentes.painel_comodato import renderizar_painel_comodato
from core.tema import cabecalho_pagina


def renderizar(aba_reativacao):
    """Aba 🔁 Reativação de Clientes. Para alterar esta aba, edite somente este arquivo."""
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
        renderizar_painel_comodato("reativacao", status_reativacao, cores_reativacao, hex_reativacao, "Comodato", ci_status="C.I. Lançada")
