"""Aba 🎯 Indicação de Prospects."""

from componentes.painel_acompanhamento import renderizar_painel_acompanhamento
from core.tema import cabecalho_pagina


def renderizar(aba_prospects):
    """Aba 🎯 Indicação de Prospects. Para alterar esta aba, edite somente este arquivo."""
    with aba_prospects:
        cabecalho_pagina("Indicação de Prospects", "Controle e acompanhamento de indicações de novos prospects.")
        status_prospects = ["Prospect Lançado", "Abastecimento Realizado", "Cliente Não Fechado"]
        cores_prospects = {
            "Prospect Lançado": "🔵",
            "Abastecimento Realizado": "🟢",
            "Cliente Não Fechado": "🔴"
        }
        renderizar_painel_acompanhamento("prospect", status_prospects, cores_prospects)
