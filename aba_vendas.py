from kanban import renderizar_painel_acompanhamento
from visual import cabecalho_pagina


def render():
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
