"""Aba 💰 Status de Vendas."""

from componentes.painel_acompanhamento import renderizar_painel_acompanhamento
from core.tema import cabecalho_pagina


def renderizar(aba_vendas):
    """Aba 💰 Status de Vendas. Para alterar esta aba, edite somente este arquivo."""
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
