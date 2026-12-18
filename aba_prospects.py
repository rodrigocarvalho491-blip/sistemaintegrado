from kanban import renderizar_painel_acompanhamento
from visual import cabecalho_pagina


def render():
    cabecalho_pagina("Indicação de Prospects", "Controle e acompanhamento de indicações de novos prospects.")
    status_prospects = ["Prospect Lançado", "Abastecimento Realizado", "Cliente Não Fechado"]
    cores_prospects = {
        "Prospect Lançado": "🔵",
        "Abastecimento Realizado": "🟢",
        "Cliente Não Fechado": "🔴"
    }
    renderizar_painel_acompanhamento("prospect", status_prospects, cores_prospects)
