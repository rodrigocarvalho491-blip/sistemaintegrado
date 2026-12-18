"""Aba 📄 Status de Contratos."""

from componentes.painel_acompanhamento import renderizar_painel_acompanhamento
from core.tema import cabecalho_pagina


def renderizar(aba_contratos):
    """Aba 📄 Status de Contratos. Para alterar esta aba, edite somente este arquivo."""
    with aba_contratos:
        cabecalho_pagina("Status de Contratos", "Acompanhamento de clientes em processo de contrato.")
        status_contratos = ["Elaboração de Contrato", "Aguardando Ass do Cliente", "Aguardando Ass do Gerente", "Processo Enviado"]
        cores_contratos = {
            "Elaboração de Contrato": "🔴", 
            "Aguardando Ass do Cliente": "🟠", 
            "Aguardando Ass do Gerente": "🟡", 
            "Processo Enviado": "🟢"
        }
        renderizar_painel_acompanhamento("contrato", status_contratos, cores_contratos)
