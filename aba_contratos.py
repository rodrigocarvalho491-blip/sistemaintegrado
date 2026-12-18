from kanban import renderizar_painel_acompanhamento
from visual import cabecalho_pagina


def render():
    cabecalho_pagina("Status de Contratos", "Acompanhamento de clientes em processo de contrato.")
    status_contratos = ["Elaboração de Contrato", "Aguardando Ass do Cliente", "Aguardando Ass do Gerente", "Processo Enviado"]
    cores_contratos = {
        "Elaboração de Contrato": "🔴", 
        "Aguardando Ass do Cliente": "🟠", 
        "Aguardando Ass do Gerente": "🟡", 
        "Processo Enviado": "🟢"
    }
    renderizar_painel_acompanhamento("contrato", status_contratos, cores_contratos)
