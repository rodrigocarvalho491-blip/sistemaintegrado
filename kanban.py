import html as html_lib
import json
import re
import uuid
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from banco import (
    CATALOGO_COMODATO,
    TIPOS_COMODATO,
    apagar_acompanhamento,
    calcular_volume_kg,
    carregar_acompanhamento,
    carregar_acompanhamento_usuarios,
    carregar_banco_usuarios,
    formatar_kg,
    formatar_moeda_brl,
    formatar_valor_proposta,
    parse_comodato,
    parse_valor_moeda,
    resumo_comodato,
    salvar_acompanhamento,
    serializar_comodato,
)
from visual import EMOJI_PARA_HEX, renderizar_legenda_status


# --- COMPONENTE INTERATIVO DE QUADRO KANBAN COM DRAG & DROP, MENU DE CONTEXTO E ALTURA DINÂMICA ---
def renderizar_kanban_interativo_html(tipo_acompanhamento, cards_por_mes, meses_nomes, id_editando, pending_target_id, lista_status=None, dict_cores=None, dict_hex=None):
    is_contrato = (tipo_acompanhamento == "contrato")
    is_prospect = (tipo_acompanhamento == "prospect")
    is_comodato = (tipo_acompanhamento in TIPOS_COMODATO)
    lista_status = lista_status or []
    dict_cores = dict_cores or {}
    dict_hex = dict_hex or {}
    status_options_json = json.dumps(
        [{"status": s, "cor": dict_cores.get(s, "⚪")} for s in lista_status],
        ensure_ascii=False
    )

    colunas_html = ""
    for idx_m, mes_nome in enumerate(meses_nomes):
        mes_num = idx_m + 1
        itens_mes = cards_por_mes.get(mes_num, [])
        qtd_mes = len(itens_mes)
        cards_html = ""
        for item in itens_mes:
            cid = html_lib.escape(str(item["id"]))
            st_atual = html_lib.escape(str(item.get("status", "")))
            cor = html_lib.escape(str(item["cor"]))
            cod = html_lib.escape(str(item["codigo"]))
            nome = html_lib.escape(str(item["nome"]))
            vig = html_lib.escape(str(item.get("vigencia", "") or "").strip())
            cid_prospect = html_lib.escape(str(item.get("cidade", "") or "").strip())
            usr_dono = html_lib.escape(str(item.get("usuario", "") or "").strip())
            val_prop_raw = str(item.get("valor_proposta", "") or "").strip()
            val_prop = html_lib.escape(val_prop_raw)
            comissao = str(item.get("comissao", "") or "").strip()
            is_selected = "selected-card" if str(item["id"]) == str(id_editando) else ""
            nome_div = f'<div class="kb-card-name">{nome}</div>' if nome else ""

            st_nome_item = str(item.get("status", "") or "")
            hex_cor = html_lib.escape(str(dict_hex.get(st_nome_item) or EMOJI_PARA_HEX.get(cor, "#94A3B8")))
            card_attrs = f' style="border-left:4px solid {hex_cor}"'
            if is_comodato:
                resumo_tt = html_lib.escape(str(item.get("comodato_resumo", "") or ""))
                card_attrs = f' style="border-left:4px solid {hex_cor}" title="{resumo_tt}"'

            partes_meta = []
            if usr_dono:
                partes_meta.append(f'<div class="kb-card-meta kb-card-user">👤 {usr_dono}</div>')

            if is_contrato and vig:
                partes_meta.append(f'<div class="kb-card-meta kb-card-vig">📅 {vig}</div>')
            elif is_prospect and cid_prospect:
                partes_meta.append(f'<div class="kb-card-meta kb-card-vig">📍 {cid_prospect}</div>')
            elif not is_contrato and not is_prospect and not is_comodato:
                if val_prop:
                    partes_meta.append(f'<div class="kb-card-meta kb-card-val-neutro">💰 {val_prop}</div>')
                if comissao in ("20%", "10%"):
                    classe_com = "kb-card-val-verde" if comissao == "20%" else "kb-card-val-amarelo"
                    val_num = parse_valor_moeda(val_prop_raw)
                    if val_num is not None:
                        perc = 0.20 if comissao == "20%" else 0.10
                        val_com_fmt = html_lib.escape(formatar_moeda_brl(val_num * perc))
                        partes_meta.append(
                            f'<div class="kb-card-meta {classe_com}">💵 {val_com_fmt}</div>'
                        )
                    else:
                        partes_meta.append(
                            f'<div class="kb-card-meta {classe_com}">💵 {html_lib.escape(comissao)}</div>'
                        )

            st_txt = html_lib.escape(st_nome_item)
            if st_txt:
                partes_meta.insert(0, f'<div class="kb-card-meta kb-card-status" style="background:{hex_cor}26;border:1px solid {hex_cor}">{st_txt}</div>')
            if is_comodato:
                kg_txt = html_lib.escape(formatar_kg(item.get("volume_kg", 0) or 0))
                partes_meta.insert(1, f'<div class="kb-card-meta kb-card-kg">⚖️ {kg_txt}</div>')

            meta_div = f'<div class="kb-card-meta-group">{"".join(partes_meta)}</div>' if partes_meta else ""

            cards_html += f"""
            <div class="kb-card {is_selected}" draggable="true" data-id="{cid}" data-status="{st_atual}"{card_attrs}
                 ondragstart="handleDragStart(event, '{cid}')"
                 ondragend="handleDragEnd(event)"
                 onclick="handleCardClick(event, '{cid}')"
                 oncontextmenu="handleCardContextMenu(event, '{cid}')">
                <div class="kb-card-top">{cod}</div>
                {nome_div}
                {meta_div}
            </div>
            """
        colunas_html += f"""
        <div class="kb-col" data-mes="{mes_num}"
             ondragenter="handleDragEnter(event)"
             ondragover="handleDragOver(event)"
             ondragleave="handleDragLeave(event)"
             ondrop="handleDrop(event, {mes_num})">
            <div class="kb-col-header">
                <span class="kb-col-title">{html_lib.escape(mes_nome)}</span>
                <span class="kb-col-count">{qtd_mes}</span>
            </div>
            <div class="kb-col-body">
                {cards_html}
            </div>
        </div>
        """

    def _estimar_altura_card(item):
        nome_txt = str(item.get("nome", "") or "").strip()
        val_txt = str(item.get("valor_proposta", "") or "").strip()
        com_txt = str(item.get("comissao", "") or "").strip()
        tem_usr = bool(str(item.get("usuario", "") or "").strip())
        tem_vig = is_contrato and bool(str(item.get("vigencia", "") or "").strip())
        tem_cid = is_prospect and bool(str(item.get("cidade", "") or "").strip())
        tem_val = (not is_contrato and not is_prospect) and bool(val_txt)
        tem_com = (not is_contrato and not is_prospect) and (com_txt in ("20%", "10%"))
        alt = 42
        if nome_txt:
            linhas_nome = max(1, (len(nome_txt) + 15) // 16)
            alt += 3 + (linhas_nome * 16)
        if tem_usr:
            alt += 5 + 23
        if tem_vig or tem_cid:
            alt += 5 + 23
        if tem_val:
            alt += 5 + 23
        if tem_com:
            alt += 4 + 26
        st_len = len(str(item.get("status", "") or ""))
        if st_len:
            alt += 4 + 23 + (14 if st_len > 18 else 0)
        if is_comodato:
            alt += 4 + 23
        return alt

    alturas_meses = {}
    for m in range(1, 13):
        itens = cards_por_mes.get(m, [])
        soma_cards = sum(_estimar_altura_card(it) for it in itens)
        alturas_meses[m] = max(215, 58 + soma_cards)

    alt_r1 = max(alturas_meses[m] for m in range(1, 7))
    alt_r2 = max(alturas_meses[m] for m in range(7, 13))
    altura_iframe = alt_r1 + alt_r2 + 32

    html_board = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="utf-8">
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@700;800&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');
        * {{
            box-sizing: border-box;
            font-family: 'Plus Jakarta Sans', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
        }}
        html, body {{
            margin: 0;
            padding: 2px 0 8px 0;
            width: 100%;
            height: auto;
            overflow-x: hidden;
            overflow-y: visible;
            background: transparent;
        }}
        .kb-grid {{
            display: grid;
            grid-template-columns: repeat(6, minmax(0, 1fr));
            gap: 10px;
            width: 100%;
            align-items: stretch;
        }}
        @media (max-width: 1050px) {{
            .kb-grid {{
                grid-template-columns: repeat(4, minmax(0, 1fr));
            }}
        }}
        @media (max-width: 720px) {{
            .kb-grid {{
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }}
        }}
        .kb-col {{
            min-width: 0;
            width: 100%;
            height: auto;
            background: #F8FAFC;
            border: 1px solid #D8E2EE;
            border-radius: 12px;
            padding: 9px 7px;
            min-height: 205px;
            display: flex;
            flex-direction: column;
            transition: background-color 0.15s ease, border-color 0.15s ease, box-shadow 0.15s ease;
        }}
        .kb-col.drag-over {{
            background: #EFF6FF;
            border: 2px dashed #0055A5;
            box-shadow: inset 0 0 0 2px rgba(0, 85, 165, 0.08);
        }}
        .kb-col-header {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            font-family: 'Outfit', sans-serif;
            font-weight: 800;
            color: #0055A5;
            border-bottom: 2px solid #0055A5;
            padding: 0 3px 6px 3px;
            margin-bottom: 8px;
            font-size: 14px;
        }}
        .kb-col-count {{
            background: #E0ECFF;
            color: #003D7A;
            font-size: 11px;
            font-weight: 800;
            padding: 2px 7px;
            border-radius: 999px;
            line-height: 1.3;
        }}
        .kb-col-body {{
            display: flex;
            flex-direction: column;
            gap: 7px;
            flex: 1;
            min-height: 140px;
        }}
        .kb-card {{
            background: #FFFFFF;
            border: 1px solid #CBD5E1;
            border-radius: 9px;
            padding: 7px 8px;
            cursor: grab;
            box-shadow: 0 1px 4px rgba(10,37,64,0.05);
            transition: transform 0.14s ease, box-shadow 0.14s ease, border-color 0.14s ease;
            user-select: none;
            word-wrap: break-word;
            overflow-wrap: break-word;
            white-space: normal;
        }}
        .kb-card * {{
            pointer-events: none;
        }}
        .kb-card:hover {{
            transform: translateY(-2px);
            box-shadow: 0 5px 12px rgba(0,85,165,0.15);
            border-color: #0055A5;
        }}
        .kb-card:active {{
            cursor: grabbing;
        }}
        .kb-card.dragging {{
            opacity: 0.45;
        }}
        .kb-card.selected-card {{
            border: 2px solid #0055A5;
            background-color: #F0F7FF;
        }}
        .kb-card-top {{
            font-weight: 700;
            font-size: 12.5px;
            color: #0A2540;
            line-height: 1.25;
        }}
        .kb-card-name {{
            font-weight: 500;
            font-size: 11.5px;
            color: #334155;
            margin-top: 3px;
            line-height: 1.25;
        }}
        .kb-card-meta-group {{
            margin-top: 5px;
            display: flex;
            flex-direction: column;
            align-items: flex-start;
            gap: 4px;
            width: 100%;
        }}
        .kb-card-meta {{
            padding: 2px 6px;
            border-radius: 5px;
            font-size: 10.5px;
            font-weight: 600;
            line-height: 1.25;
            display: inline-block;
            max-width: 100%;
            word-wrap: break-word;
            overflow-wrap: break-word;
            white-space: normal;
        }}
        .kb-card-user {{
            background: #EEF2FF;
            color: #1E3A8A;
            border: 1px solid #C7D2FE;
            font-weight: 700;
        }}
        .kb-card-vig {{
            background: #EFF6FF;
            color: #0055A5;
            border: 1px solid #BFDBFE;
        }}
        .kb-card-val-verde {{
            background: #DCFCE7;
            color: #15803D;
            border: 1px solid #86EFAC;
        }}
        .kb-card-val-amarelo {{
            background: #FEF9C3;
            color: #A16207;
            border: 1px solid #FDE047;
        }}
        .kb-card-val-neutro {{
            background: #F1F5F9;
            color: #334155;
            border: 1px solid #CBD5E1;
        }}
        .kb-dot {{
            display: inline-block;
            width: 9px;
            height: 9px;
            border-radius: 50%;
            margin-right: 2px;
            vertical-align: middle;
        }}
        .kb-card-status {{
            color: #1B2A3A;
            font-weight: 700;
        }}
        .kb-card-kg {{
            background: #ECFDF5;
            color: #065F46;
            border: 1px solid #A7F3D0;
            font-weight: 700;
        }}
        .kb-saving-toast {{
            position: fixed;
            bottom: 10px;
            right: 12px;
            background: #0055A5;
            color: #FFFFFF;
            padding: 6px 12px;
            border-radius: 8px;
            font-size: 12px;
            font-weight: 600;
            box-shadow: 0 4px 12px rgba(0,0,0,0.18);
            display: none;
            z-index: 9999;
        }}
        .kb-ctx-menu {{
            position: fixed;
            min-width: 225px;
            max-width: 280px;
            background: #FFFFFF;
            border: 1px solid #CBD5E1;
            border-radius: 10px;
            box-shadow: 0 10px 26px rgba(15, 23, 42, 0.22);
            padding: 6px;
            display: none;
            z-index: 10000;
        }}
        .kb-ctx-header {{
            font-size: 11px;
            font-weight: 700;
            color: #64748B;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            padding: 4px 8px 6px 8px;
            border-bottom: 1px solid #E2E8F0;
            margin-bottom: 4px;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        .kb-ctx-item {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            padding: 7px 9px;
            border-radius: 7px;
            font-size: 12px;
            font-weight: 600;
            color: #1B2A3A;
            cursor: pointer;
            transition: background-color 0.12s ease, color 0.12s ease;
        }}
        .kb-ctx-item:hover {{
            background-color: #EFF6FF;
            color: #0055A5;
        }}
        .kb-ctx-item.active {{
            background-color: #F0F7FF;
            color: #0055A5;
        }}
        .kb-ctx-check {{
            font-weight: 800;
            color: #0055A5;
            font-size: 12px;
        }}
    </style>
    </head>
    <body>
        <div class="kb-grid" id="kb-grid">
            {colunas_html}
        </div>
        <div class="kb-ctx-menu" id="kb-ctx-menu"></div>
        <div class="kb-saving-toast" id="kb-saving-toast">💾 Salvando alteração...</div>
        <script>
            const STATUS_OPTIONS = {status_options_json};
            let draggedId = null;
            let isDragging = false;

            function ajustarAlturaIframe() {{
                const grid = document.getElementById("kb-grid");
                if (!grid) return;
                const alturaReal = Math.ceil(grid.getBoundingClientRect().height) + 18;
                if (window.frameElement) {{
                    window.frameElement.style.height = alturaReal + "px";
                    window.frameElement.style.minHeight = alturaReal + "px";
                    window.frameElement.setAttribute("height", String(alturaReal));
                    const parentEl = window.frameElement.parentElement;
                    if (parentEl && parentEl.style && parentEl.style.height) {{
                        parentEl.style.height = alturaReal + "px";
                    }}
                }}
            }}

            window.addEventListener("DOMContentLoaded", ajustarAlturaIframe);
            window.addEventListener("load", ajustarAlturaIframe);
            window.addEventListener("resize", ajustarAlturaIframe);
            if (document.fonts && document.fonts.ready) {{
                document.fonts.ready.then(ajustarAlturaIframe);
            }}
            if (typeof ResizeObserver !== "undefined") {{
                const ro = new ResizeObserver(ajustarAlturaIframe);
                ro.observe(document.body);
                const gridEl = document.getElementById("kb-grid");
                if (gridEl) ro.observe(gridEl);
            }}
            setTimeout(ajustarAlturaIframe, 80);
            setTimeout(ajustarAlturaIframe, 350);

            function showSavingToast() {{
                const t = document.getElementById("kb-saving-toast");
                if (t) t.style.display = "block";
            }}

            function hideContextMenu() {{
                const menu = document.getElementById("kb-ctx-menu");
                if (menu) menu.style.display = "none";
            }}

            function handleCardContextMenu(e, id) {{
                e.preventDefault();
                e.stopPropagation();
                if (!STATUS_OPTIONS || !STATUS_OPTIONS.length) return;

                const menu = document.getElementById("kb-ctx-menu");
                if (!menu) return;

                const cardEl = e.currentTarget;
                const currentStatus = cardEl ? (cardEl.getAttribute("data-status") || "") : "";
                const topEl = cardEl ? cardEl.querySelector(".kb-card-top") : null;
                const cardLabel = topEl ? topEl.textContent.trim() : "";

                menu.innerHTML = "";

                const headerEl = document.createElement("div");
                headerEl.className = "kb-ctx-header";
                headerEl.textContent = cardLabel ? ("Alterar Status • " + cardLabel) : "Alterar Status";
                menu.appendChild(headerEl);

                STATUS_OPTIONS.forEach(function(opt) {{
                    const isCurrent = (opt.status === currentStatus);
                    const itemEl = document.createElement("div");
                    itemEl.className = "kb-ctx-item" + (isCurrent ? " active" : "");

                    const labelSpan = document.createElement("span");
                    labelSpan.textContent = opt.cor + " " + opt.status;
                    itemEl.appendChild(labelSpan);

                    if (isCurrent) {{
                        const chkSpan = document.createElement("span");
                        chkSpan.className = "kb-ctx-check";
                        chkSpan.textContent = "✓";
                        itemEl.appendChild(chkSpan);
                    }}

                    itemEl.addEventListener("click", function(ev) {{
                        ev.stopPropagation();
                        hideContextMenu();
                        if (opt.status !== currentStatus) {{
                            showSavingToast();
                            sendToStreamlit({{
                                action: "change_status",
                                id: id,
                                status: opt.status,
                                ts: Date.now()
                            }});
                        }}
                    }});

                    menu.appendChild(itemEl);
                }});

                menu.style.visibility = "hidden";
                menu.style.display = "block";

                const pad = 6;
                const menuW = menu.offsetWidth || 235;
                const menuH = menu.offsetHeight || 180;
                const winW = window.innerWidth || document.documentElement.clientWidth;
                const winH = window.innerHeight || document.documentElement.clientHeight;

                let posX = e.clientX;
                let posY = e.clientY;

                if (posX + menuW + pad > winW) {{
                    posX = Math.max(pad, winW - menuW - pad);
                }}
                if (posY + menuH + pad > winH) {{
                    posY = Math.max(pad, e.clientY - menuH);
                }}

                menu.style.left = posX + "px";
                menu.style.top = posY + "px";
                menu.style.visibility = "visible";
            }}

            document.addEventListener("click", function(e) {{
                const menu = document.getElementById("kb-ctx-menu");
                if (menu && !menu.contains(e.target)) {{
                    hideContextMenu();
                }}
            }});

            document.addEventListener("contextmenu", function(e) {{
                const menu = document.getElementById("kb-ctx-menu");
                if (menu && !e.target.closest(".kb-card") && !menu.contains(e.target)) {{
                    hideContextMenu();
                }}
            }});

            document.addEventListener("keydown", function(e) {{
                if (e.key === "Escape") {{
                    hideContextMenu();
                }}
            }});

            window.addEventListener("blur", hideContextMenu);

            function sendToStreamlit(payload) {{
                const doc = window.parent.document;
                const inputs = doc.querySelectorAll('input[aria-label="kb_bridge_{tipo_acompanhamento}"]');
                const serialized = JSON.stringify(payload);
                inputs.forEach(function(targetInput) {{
                    try {{
                        if (targetInput._valueTracker) {{
                            targetInput._valueTracker.setValue("");
                        }}
                        const nativeInputValueSetter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
                        nativeInputValueSetter.call(targetInput, serialized);
                        targetInput.dispatchEvent(new Event('input', {{ bubbles: true }}));
                        targetInput.dispatchEvent(new Event('change', {{ bubbles: true }}));
                        targetInput.dispatchEvent(new KeyboardEvent('keydown', {{
                            key: 'Enter',
                            code: 'Enter',
                            keyCode: 13,
                            which: 13,
                            bubbles: true,
                            cancelable: true
                        }}));
                        targetInput.dispatchEvent(new KeyboardEvent('keyup', {{
                            key: 'Enter',
                            code: 'Enter',
                            keyCode: 13,
                            which: 13,
                            bubbles: true
                        }}));
                        targetInput.dispatchEvent(new FocusEvent('blur', {{ bubbles: true }}));
                    }} catch (err) {{
                        console.error("Erro ao comunicar com Streamlit:", err);
                    }}
                }});
            }}

            function handleDragStart(e, id) {{
                hideContextMenu();
                isDragging = true;
                draggedId = id;
                if (e.dataTransfer) {{
                    e.dataTransfer.setData("text/plain", id);
                    e.dataTransfer.effectAllowed = "move";
                }}
                setTimeout(() => {{
                    if (e.target) e.target.classList.add("dragging");
                }}, 0);
            }}

            function handleDragEnd(e) {{
                if (e.target) e.target.classList.remove("dragging");
                document.querySelectorAll('.kb-col').forEach(c => c.classList.remove('drag-over'));
                setTimeout(() => {{ isDragging = false; }}, 80);
            }}

            function handleDragEnter(e) {{
                e.preventDefault();
                e.currentTarget.classList.add("drag-over");
            }}

            function handleDragOver(e) {{
                e.preventDefault();
                if (e.dataTransfer) {{
                    e.dataTransfer.dropEffect = "move";
                }}
                e.currentTarget.classList.add("drag-over");
            }}

            function handleDragLeave(e) {{
                if (!e.currentTarget.contains(e.relatedTarget)) {{
                    e.currentTarget.classList.remove("drag-over");
                }}
            }}

            function handleDrop(e, novoMes) {{
                e.preventDefault();
                e.stopPropagation();
                e.currentTarget.classList.remove("drag-over");
                const id = (e.dataTransfer ? e.dataTransfer.getData("text/plain") : "") || draggedId;
                draggedId = null;
                if (id) {{
                    showSavingToast();
                    sendToStreamlit({{
                        action: "move",
                        id: id,
                        mes: novoMes,
                        ts: Date.now()
                    }});
                }}
            }}

            function handleCardClick(e, id) {{
                hideContextMenu();
                if (isDragging) return;
                sendToStreamlit({{
                    action: "select",
                    id: id,
                    ts: Date.now()
                }});
            }}
        </script>
    </body>
    </html>
    """
    components.html(html_board, height=altura_iframe, scrolling=False)

# --- HELPERS DE CONSOLIDAÇÃO DE CONTRATOS POR VIGÊNCIA E TRIMESTRE ---
def normalizar_vigencia_label(vig_raw):
    txt = " ".join(str(vig_raw or "").split()).strip()
    if not txt:
        return "Não informada"
    m = re.match(r"^(\d+)\s*(?:m[eê]s(?:es)?)?$", txt, flags=re.IGNORECASE)
    if m:
        qtd = int(m.group(1))
        return f"{qtd} mês" if qtd == 1 else f"{qtd} meses"
    return txt

def _ordenacao_vigencia_key(vig_label):
    if vig_label == "Não informada":
        return (2, 0, "")
    m = re.match(r"^(\d+)\s*m[eê]s(?:es)?$", vig_label, flags=re.IGNORECASE)
    if m:
        return (0, int(m.group(1)), vig_label.lower())
    return (1, 0, vig_label.lower())

def renderizar_consolidado_contratos_vigencia(dados, ano_selecionado):
    meses_cols = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    trimestres_cols = [
        "1º Tri (Jan, Fev, Mar)",
        "2º Tri (Abr, Mai, Jun)",
        "3º Tri (Jul, Ago, Set)",
        "4º Tri (Out, Nov, Dez)"
    ]
    contagem_por_vigencia = {}
    totais_tri = {t: 0 for t in trimestres_cols}
    totais_por_mes = {m: 0 for m in range(1, 13)}

    for d in dados.values():
        if not isinstance(d, dict):
            continue
        if int(d.get("ano", 0)) != ano_selecionado:
            continue
        if str(d.get("status", "")).strip() != "Processo Enviado":
            continue
        try:
            mes_num = int(d.get("mes", 0))
        except (TypeError, ValueError):
            continue
        if not (1 <= mes_num <= 12):
            continue

        if mes_num in (1, 2, 3):
            tri_nome = trimestres_cols[0]
        elif mes_num in (4, 5, 6):
            tri_nome = trimestres_cols[1]
        elif mes_num in (7, 8, 9):
            tri_nome = trimestres_cols[2]
        else:
            tri_nome = trimestres_cols[3]

        vig_label = normalizar_vigencia_label(d.get("vigencia", ""))
        if vig_label not in contagem_por_vigencia:
            contagem_por_vigencia[vig_label] = {t: 0 for t in trimestres_cols}

        contagem_por_vigencia[vig_label][tri_nome] += 1
        totais_tri[tri_nome] += 1
        totais_por_mes[mes_num] += 1

    st.divider()
    st.markdown(f"### 📊 Consolidado — Contratos \"Processo Enviado\" por Vigência ({ano_selecionado})")

    col_sub_c, col_filtro_mes_c = st.columns([3.3, 1.2])
    with col_sub_c:
        st.caption(f"Ano de referência: **{ano_selecionado}** • Filtre por mês para atualizar os indicadores superiores mantendo a tabela completa abaixo.")
    with col_filtro_mes_c:
        mes_filtro_c = st.selectbox(
            "📅 Filtrar por Mês",
            ["Todos (Ano)"] + meses_cols,
            key=f"filtro_mes_consolidado_contrato_{ano_selecionado}"
        )

    total_geral = sum(totais_tri.values())
    if mes_filtro_c == "Todos (Ano)":
        c_k1, c_k2, c_k3, c_k4, c_k5 = st.columns(5)
        c_k1.metric(f"1º Tri ({ano_selecionado})", totais_tri[trimestres_cols[0]])
        c_k2.metric(f"2º Tri ({ano_selecionado})", totais_tri[trimestres_cols[1]])
        c_k3.metric(f"3º Tri ({ano_selecionado})", totais_tri[trimestres_cols[2]])
        c_k4.metric(f"4º Tri ({ano_selecionado})", totais_tri[trimestres_cols[3]])
        c_k5.metric(f"Total Enviado ({ano_selecionado})", total_geral)
    else:
        m_idx_c = meses_cols.index(mes_filtro_c) + 1
        qtd_mes_c = totais_por_mes[m_idx_c]
        if m_idx_c in (1, 2, 3):
            tri_ref_lbl, tri_ref_val = "1º Tri (Jan-Mar)", totais_tri[trimestres_cols[0]]
        elif m_idx_c in (4, 5, 6):
            tri_ref_lbl, tri_ref_val = "2º Tri (Abr-Jun)", totais_tri[trimestres_cols[1]]
        elif m_idx_c in (7, 8, 9):
            tri_ref_lbl, tri_ref_val = "3º Tri (Jul-Set)", totais_tri[trimestres_cols[2]]
        else:
            tri_ref_lbl, tri_ref_val = "4º Tri (Out-Dez)", totais_tri[trimestres_cols[3]]

        c_k1, c_k2, c_k3 = st.columns(3)
        c_k1.metric(f"📄 Enviados em {mes_filtro_c}/{ano_selecionado}", qtd_mes_c)
        c_k2.metric(f"📅 {tri_ref_lbl} ({ano_selecionado})", tri_ref_val)
        c_k3.metric(f"📊 Total Enviado ({ano_selecionado})", total_geral)

    if not contagem_por_vigencia:
        st.info(f"Nenhum contrato com status 'Processo Enviado' encontrado para o ano de {ano_selecionado}.")
        return

    linhas_tabela = []
    for vig_label in sorted(contagem_por_vigencia.keys(), key=_ordenacao_vigencia_key):
        valores = contagem_por_vigencia[vig_label]
        total_linha = sum(valores.values())
        linhas_tabela.append({
            "Vigência": vig_label,
            trimestres_cols[0]: valores[trimestres_cols[0]],
            trimestres_cols[1]: valores[trimestres_cols[1]],
            trimestres_cols[2]: valores[trimestres_cols[2]],
            trimestres_cols[3]: valores[trimestres_cols[3]],
            "Total": total_linha
        })

    linhas_tabela.append({
        "Vigência": "Total Geral",
        trimestres_cols[0]: totais_tri[trimestres_cols[0]],
        trimestres_cols[1]: totais_tri[trimestres_cols[1]],
        trimestres_cols[2]: totais_tri[trimestres_cols[2]],
        trimestres_cols[3]: totais_tri[trimestres_cols[3]],
        "Total": total_geral
    })

    df_consolidado = pd.DataFrame(linhas_tabela)
    st.dataframe(df_consolidado, hide_index=True, use_container_width=True)

# --- CONSOLIDAÇÃO MENSAL DE COMISSÕES EM VENDAS EXECUTADAS ---
def renderizar_consolidado_vendas_comissao(dados, ano_selecionado):
    meses_cols = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    soma_20_por_mes = {m: 0.0 for m in range(1, 13)}
    soma_10_por_mes = {m: 0.0 for m in range(1, 13)}
    soma_prop_por_mes = {m: 0.0 for m in range(1, 13)}
    qtd_vendas_por_mes = {m: 0 for m in range(1, 13)}
    total_propostas_executadas = 0.0
    qtd_vendas_executadas = 0

    for d in dados.values():
        if not isinstance(d, dict):
            continue
        if int(d.get("ano", 0)) != ano_selecionado:
            continue
        if str(d.get("status", "")).strip().lower() != "instalação / serviço executado":
            continue
        try:
            mes_num = int(d.get("mes", 0))
        except (TypeError, ValueError):
            continue
        if not (1 <= mes_num <= 12):
            continue

        qtd_vendas_executadas += 1
        qtd_vendas_por_mes[mes_num] += 1
        val_num = parse_valor_moeda(d.get("valor_proposta", ""))
        if val_num is None:
            continue

        total_propostas_executadas += val_num
        soma_prop_por_mes[mes_num] += val_num
        comissao_sel = str(d.get("comissao", "") or "").strip()
        if comissao_sel == "20%":
            soma_20_por_mes[mes_num] += val_num * 0.20
        elif comissao_sel == "10%":
            soma_10_por_mes[mes_num] += val_num * 0.10

    total_comissao_20 = sum(soma_20_por_mes.values())
    total_comissao_10 = sum(soma_10_por_mes.values())
    total_geral_comissoes = total_comissao_20 + total_comissao_10

    st.divider()
    st.markdown(f"### 💰 Consolidado — Comissões \"Instalação / Serviço Executado\" ({ano_selecionado})")

    col_sub_v, col_filtro_mes_v = st.columns([3.3, 1.2])
    with col_sub_v:
        st.caption(f"Ano de referência: **{ano_selecionado}** • Filtre por mês para visualizar os valores nos indicadores superiores, mantendo a tabela completa abaixo.")
    with col_filtro_mes_v:
        mes_filtro_v = st.selectbox(
            "📅 Filtrar por Mês",
            ["Todos (Ano)"] + meses_cols,
            key=f"filtro_mes_consolidado_venda_{ano_selecionado}"
        )

    if mes_filtro_v == "Todos (Ano)":
        periodo_lbl = f"Ano {ano_selecionado}"
        val_20_top = total_comissao_20
        val_10_top = total_comissao_10
        val_tot_top = total_geral_comissoes
        val_prop_top = total_propostas_executadas
        qtd_top = qtd_vendas_executadas
    else:
        m_idx_v = meses_cols.index(mes_filtro_v) + 1
        periodo_lbl = f"{mes_filtro_v}/{ano_selecionado}"
        val_20_top = soma_20_por_mes[m_idx_v]
        val_10_top = soma_10_por_mes[m_idx_v]
        val_tot_top = val_20_top + val_10_top
        val_prop_top = soma_prop_por_mes[m_idx_v]
        qtd_top = qtd_vendas_por_mes[m_idx_v]

    c_k1, c_k2, c_k3, c_k4 = st.columns(4)
    c_k1.metric(f"🟢 Comissão 20% ({periodo_lbl})", formatar_moeda_brl(val_20_top))
    c_k2.metric(f"🟡 Comissão 10% ({periodo_lbl})", formatar_moeda_brl(val_10_top))
    c_k3.metric(f"💵 Total Comissões ({periodo_lbl})", formatar_moeda_brl(val_tot_top))
    c_k4.metric(f"📦 Propostas Executadas ({periodo_lbl})", f"{formatar_moeda_brl(val_prop_top)} ({qtd_top})")

    if qtd_vendas_executadas == 0:
        st.info(f"Nenhuma venda com status 'Instalação / Serviço executado' encontrada para o ano de {ano_selecionado}.")
        return

    linha_20 = {"Tipo de Comissão": "🟢 Comissão 20%"}
    linha_10 = {"Tipo de Comissão": "🟡 Comissão 10%"}
    linha_total = {"Tipo de Comissão": "Total Geral"}

    for idx_m, mes_nome in enumerate(meses_cols):
        mes_num = idx_m + 1
        v20 = soma_20_por_mes[mes_num]
        v10 = soma_10_por_mes[mes_num]
        linha_20[mes_nome] = formatar_moeda_brl(v20)
        linha_10[mes_nome] = formatar_moeda_brl(v10)
        linha_total[mes_nome] = formatar_moeda_brl(v20 + v10)

    linha_20["Total"] = formatar_moeda_brl(total_comissao_20)
    linha_10["Total"] = formatar_moeda_brl(total_comissao_10)
    linha_total["Total"] = formatar_moeda_brl(total_geral_comissoes)

    df_comissoes = pd.DataFrame([linha_20, linha_10, linha_total])
    st.dataframe(df_comissoes, hide_index=True, use_container_width=True)

# --- CONSOLIDAÇÃO MENSAL DE INDICAÇÃO DE PROSPECTS ---
def renderizar_consolidado_prospects(dados, ano_selecionado, lista_status, dict_cores):
    meses_cols = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    contagem_por_status = {st_name: {m: 0 for m in range(1, 13)} for st_name in lista_status}
    totais_por_mes = {m: 0 for m in range(1, 13)}
    total_ano = 0

    for d in dados.values():
        if not isinstance(d, dict):
            continue
        if int(d.get("ano", 0)) != ano_selecionado:
            continue
        st_atual = str(d.get("status", "")).strip()
        if st_atual not in contagem_por_status:
            continue
        try:
            mes_num = int(d.get("mes", 0))
        except (TypeError, ValueError):
            continue
        if not (1 <= mes_num <= 12):
            continue

        contagem_por_status[st_atual][mes_num] += 1
        totais_por_mes[mes_num] += 1
        total_ano += 1

    st.divider()
    st.markdown(f"### 🎯 Consolidado — Indicação de Prospects ({ano_selecionado})")

    col_sub_p, col_filtro_mes_p = st.columns([3.3, 1.2])
    with col_sub_p:
        st.caption(f"Ano de referência: **{ano_selecionado}** • Filtre por mês para visualizar os indicadores superiores, mantendo a tabela completa abaixo.")
    with col_filtro_mes_p:
        mes_filtro_p = st.selectbox(
            "📅 Filtrar por Mês",
            ["Todos (Ano)"] + meses_cols,
            key=f"filtro_mes_consolidado_prospect_{ano_selecionado}"
        )

    if mes_filtro_p == "Todos (Ano)":
        periodo_lbl = f"Ano {ano_selecionado}"
        q_lancado = sum(contagem_por_status["Prospect Lançado"].values())
        q_abast = sum(contagem_por_status["Abastecimento Realizado"].values())
        q_nao_fech = sum(contagem_por_status["Cliente Não Fechado"].values())
        q_tot = total_ano
    else:
        m_idx_p = meses_cols.index(mes_filtro_p) + 1
        periodo_lbl = f"{mes_filtro_p}/{ano_selecionado}"
        q_lancado = contagem_por_status["Prospect Lançado"][m_idx_p]
        q_abast = contagem_por_status["Abastecimento Realizado"][m_idx_p]
        q_nao_fech = contagem_por_status["Cliente Não Fechado"][m_idx_p]
        q_tot = totais_por_mes[m_idx_p]

    c_k1, c_k2, c_k3, c_k4 = st.columns(4)
    c_k1.metric(f"🔵 Prospect Lançado ({periodo_lbl})", q_lancado)
    c_k2.metric(f"🟢 Abastecimento Realizado ({periodo_lbl})", q_abast)
    c_k3.metric(f"🔴 Cliente Não Fechado ({periodo_lbl})", q_nao_fech)
    c_k4.metric(f"📊 Total Prospects ({periodo_lbl})", q_tot)

    if total_ano == 0:
        st.info(f"Nenhuma indicação de prospect cadastrada para o ano de {ano_selecionado}.")
        return

    linhas_tabela = []
    for st_name in lista_status:
        cor = dict_cores.get(st_name, "⚪")
        linha = {"Status": f"{cor} {st_name}"}
        soma_st = 0
        for idx_m, mes_nome in enumerate(meses_cols):
            qtd_m = contagem_por_status[st_name][idx_m + 1]
            linha[mes_nome] = qtd_m
            soma_st += qtd_m
        linha["Total"] = soma_st
        linhas_tabela.append(linha)

    linha_total = {"Status": "Total Geral"}
    for idx_m, mes_nome in enumerate(meses_cols):
        linha_total[mes_nome] = totais_por_mes[idx_m + 1]
    linha_total["Total"] = total_ano
    linhas_tabela.append(linha_total)

    df_prospects = pd.DataFrame(linhas_tabela)
    st.dataframe(df_prospects, hide_index=True, use_container_width=True)

# --- CONSOLIDAÇÃO POR USUÁRIO PADRÃO (EXCLUSIVO SUPERVISOR) ---
def renderizar_resumo_supervisor_usuarios(dados, ano_selecionado, tipo_acompanhamento, lista_status, dict_cores, usuarios_exibidos):
    if not usuarios_exibidos:
        return

    st.markdown(f"#### 👥 Acompanhamento por Usuário Padrão ({ano_selecionado})")
    linhas = []
    for u_nome in sorted(usuarios_exibidos):
        regs_u = [
            d for d in dados.values()
            if isinstance(d, dict)
            and str(d.get("usuario", "")).strip() == u_nome
            and int(d.get("ano", 0)) == ano_selecionado
        ]
        linha = {"Usuário Padrão": u_nome}
        for st_name in lista_status:
            cor = dict_cores.get(st_name, "⚪")
            linha[f"{cor} {st_name}"] = sum(1 for r in regs_u if str(r.get("status", "")).strip() == st_name)
        linha["Total Registros"] = len(regs_u)

        if tipo_acompanhamento == "venda":
            val_prop_tot = 0.0
            val_prop_exec = 0.0
            val_com_tot = 0.0
            for r in regs_u:
                v_num = parse_valor_moeda(r.get("valor_proposta", "")) or 0.0
                val_prop_tot += v_num
                if str(r.get("status", "")).strip().lower() == "instalação / serviço executado":
                    val_prop_exec += v_num
                    com_sel = str(r.get("comissao", "") or "").strip()
                    if com_sel == "20%":
                        val_com_tot += v_num * 0.20
                    elif com_sel == "10%":
                        val_com_tot += v_num * 0.10
            linha["Propostas (Total)"] = formatar_moeda_brl(val_prop_tot)
            linha["Propostas Executadas"] = formatar_moeda_brl(val_prop_exec)
            linha["Comissões Executadas"] = formatar_moeda_brl(val_com_tot)
        elif tipo_acompanhamento in TIPOS_COMODATO:
            vol_user = sum(calcular_volume_kg(r.get("comodato", "")) for r in regs_u)
            linha["Volume Total (kg)"] = formatar_kg(vol_user)

        linhas.append(linha)

    if linhas:
        st.dataframe(pd.DataFrame(linhas), hide_index=True, use_container_width=True)

# --- GERENCIADOR DO PAINEL KANBAN (CONTRATOS, VENDAS E PROSPECTS) COM ESTILO VISUAL ---
def renderizar_painel_acompanhamento(tipo_acompanhamento, lista_status, dict_cores):
    usuario = st.session_state.usuario_atual
    is_supervisor = bool(st.session_state.get("e_supervisor", False))

    if is_supervisor:
        banco_users_ac = carregar_banco_usuarios()
        usuarios_padrao = sorted([
            u for u, info in banco_users_ac.items()
            if str(info.get("nivel_acesso", "convencional")).strip().lower() == "convencional"
        ])
        dados_todos_padrao = carregar_acompanhamento_usuarios(usuarios_padrao, tipo_acompanhamento)
    else:
        usuarios_padrao = [usuario]
        dados_todos_padrao = carregar_acompanhamento(usuario, tipo_acompanhamento)

    meses_nomes = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    anos_lista = [2024, 2025, 2026, 2027, 2028, 2029, 2030]
    is_contrato = (tipo_acompanhamento == "contrato")
    is_prospect = (tipo_acompanhamento == "prospect")

    key_edit_id = f"edit_id_{tipo_acompanhamento}"
    key_pending_id = f"pending_select_id_{tipo_acompanhamento}"
    key_last_bridge_ts = f"last_bridge_ts_{tipo_acompanhamento}"
    key_bridge_input = f"kb_bridge_input_{tipo_acompanhamento}"
    key_add_reset = f"add_reset_{tipo_acompanhamento}"

    if key_edit_id not in st.session_state:
        st.session_state[key_edit_id] = None
    if key_pending_id not in st.session_state:
        st.session_state[key_pending_id] = None
    if key_last_bridge_ts not in st.session_state:
        st.session_state[key_last_bridge_ts] = 0
    if key_add_reset not in st.session_state:
        st.session_state[key_add_reset] = 0

    st.markdown(
        f"""
        <style>
        div[data-testid="stTextInput"]:has(input[aria-label="kb_bridge_{tipo_acompanhamento}"]) {{
            position: fixed;
            left: -9999px;
            top: -9999px;
            width: 1px;
            height: 1px;
            opacity: 0;
            pointer-events: none;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
    bridge_raw = st.text_input(
        f"kb_bridge_{tipo_acompanhamento}",
        key=key_bridge_input,
        label_visibility="collapsed"
    )

    if bridge_raw:
        try:
            evt = json.loads(bridge_raw)
            evt_ts = evt.get("ts", 0)
            if evt_ts and evt_ts != st.session_state[key_last_bridge_ts]:
                st.session_state[key_last_bridge_ts] = evt_ts
                action = evt.get("action")
                target_id = evt.get("id")

                if action == "move" and target_id in dados_todos_padrao:
                    novo_mes = int(evt.get("mes", dados_todos_padrao[target_id]["mes"]))
                    reg_atual = dados_todos_padrao[target_id]
                    if int(reg_atual["mes"]) != novo_mes:
                        ok_move = salvar_acompanhamento(
                            target_id,
                            reg_atual.get("usuario", usuario),
                            tipo_acompanhamento,
                            reg_atual["codigo_cliente"],
                            reg_atual.get("nome_cliente", ""),
                            reg_atual["status"],
                            int(reg_atual["ano"]),
                            novo_mes,
                            reg_atual.get("observacoes", ""),
                            reg_atual.get("vigencia", ""),
                            reg_atual.get("valor_proposta", ""),
                            reg_atual.get("comissao", ""),
                            reg_atual.get("cidade", "")
                        )
                        if ok_move:
                            if st.session_state[key_edit_id] == target_id:
                                st.session_state[f"ed_ms_{tipo_acompanhamento}_{target_id}"] = meses_nomes[novo_mes - 1]
                            st.rerun()

                elif action == "change_status" and target_id in dados_todos_padrao:
                    novo_status = evt.get("status")
                    reg_atual = dados_todos_padrao[target_id]
                    if novo_status in lista_status and reg_atual.get("status") != novo_status:
                        ok_status = salvar_acompanhamento(
                            target_id,
                            reg_atual.get("usuario", usuario),
                            tipo_acompanhamento,
                            reg_atual["codigo_cliente"],
                            reg_atual.get("nome_cliente", ""),
                            novo_status,
                            int(reg_atual["ano"]),
                            int(reg_atual["mes"]),
                            reg_atual.get("observacoes", ""),
                            reg_atual.get("vigencia", ""),
                            reg_atual.get("valor_proposta", ""),
                            reg_atual.get("comissao", ""),
                            reg_atual.get("cidade", "")
                        )
                        if ok_status:
                            if st.session_state[key_edit_id] == target_id:
                                st.session_state[f"ed_st_{tipo_acompanhamento}_{target_id}"] = novo_status
                            st.rerun()

                elif action == "select" and target_id in dados_todos_padrao:
                    curr_edit = st.session_state[key_edit_id]
                    if curr_edit is None or curr_edit == target_id or curr_edit not in dados_todos_padrao:
                        st.session_state[key_edit_id] = target_id
                        st.session_state[key_pending_id] = None
                        st.rerun()
                    else:
                        d_curr = dados_todos_padrao[curr_edit]
                        val_cod = st.session_state.get(f"ed_cod_{tipo_acompanhamento}_{curr_edit}", d_curr["codigo_cliente"])
                        val_nom = st.session_state.get(f"ed_nom_{tipo_acompanhamento}_{curr_edit}", d_curr.get("nome_cliente", ""))
                        val_cid = st.session_state.get(f"ed_cid_{tipo_acompanhamento}_{curr_edit}", d_curr.get("cidade", "") or "")
                        val_st = st.session_state.get(f"ed_st_{tipo_acompanhamento}_{curr_edit}", d_curr["status"])
                        val_ano = st.session_state.get(f"ed_ano_{tipo_acompanhamento}_{curr_edit}", int(d_curr["ano"]))
                        idx_ms_orig = int(d_curr["mes"]) - 1 if 1 <= int(d_curr["mes"]) <= 12 else 0
                        val_ms = st.session_state.get(f"ed_ms_{tipo_acompanhamento}_{curr_edit}", meses_nomes[idx_ms_orig])
                        val_obs = st.session_state.get(f"ed_obs_{tipo_acompanhamento}_{curr_edit}", d_curr.get("observacoes", ""))
                        val_vig = st.session_state.get(f"ed_vig_{tipo_acompanhamento}_{curr_edit}", d_curr.get("vigencia", "") or "")
                        val_prop = st.session_state.get(f"ed_val_prop_{tipo_acompanhamento}_{curr_edit}", d_curr.get("valor_proposta", "") or "")
                        val_com = st.session_state.get(f"ed_comissao_{tipo_acompanhamento}_{curr_edit}", d_curr.get("comissao", "") or "") or ""

                        vig_alterada = is_contrato and (str(val_vig).strip() != str(d_curr.get("vigencia", "") or "").strip())
                        cid_alterada = is_prospect and (str(val_cid).strip() != str(d_curr.get("cidade", "") or "").strip())
                        prop_alterada = (not is_contrato and not is_prospect) and (str(val_prop).strip() != str(d_curr.get("valor_proposta", "") or "").strip())
                        com_alterada = (not is_contrato and not is_prospect) and (str(val_com).strip() != str(d_curr.get("comissao", "") or "").strip())

                        houve_alteracao = (
                            str(val_cod).strip() != str(d_curr["codigo_cliente"]).strip()
                            or str(val_nom).strip() != str(d_curr.get("nome_cliente", "")).strip()
                            or str(val_st) != str(d_curr["status"])
                            or int(val_ano) != int(d_curr["ano"])
                            or (meses_nomes.index(val_ms) + 1) != int(d_curr["mes"])
                            or str(val_obs).strip() != str(d_curr.get("observacoes", "")).strip()
                            or vig_alterada
                            or cid_alterada
                            or prop_alterada
                            or com_alterada
                        )

                        if houve_alteracao:
                            st.session_state[key_pending_id] = target_id
                            st.rerun()
                        else:
                            st.session_state[key_edit_id] = target_id
                            st.session_state[key_pending_id] = None
                            st.rerun()
        except Exception:
            pass

    col_menu_ac, col_conteudo_ac = st.columns([1, 4.3])
    
    with col_menu_ac:
        st.markdown("### 📌 Filtros")
        if is_supervisor:
            usuarios_selecionados = st.multiselect(
                "👥 Filtrar Usuários Padrão",
                options=usuarios_padrao,
                default=[],
                placeholder="Todos os usuários padrão",
                key=f"filtro_usuarios_padrao_{tipo_acompanhamento}"
            )
            if usuarios_selecionados:
                usuarios_ativos_set = set(usuarios_selecionados)
                dados = {k: v for k, v in dados_todos_padrao.items() if v.get("usuario") in usuarios_ativos_set}
                usuarios_exibidos = sorted(list(usuarios_ativos_set))
                st.caption(f"🔎 Acompanhando **{len(usuarios_exibidos)}** de **{len(usuarios_padrao)}** usuário(s) padrão.")
            else:
                dados = dados_todos_padrao
                usuarios_exibidos = usuarios_padrao
                st.caption(f"👥 Exibindo todos os usuários padrão (**{len(usuarios_padrao)}**).")
        else:
            usuarios_selecionados = []
            usuarios_exibidos = [usuario]
            dados = dados_todos_padrao

        ano_selecionado = st.selectbox("📅 Selecione o Ano", anos_lista, index=2, key=f"ano_sel_{tipo_acompanhamento}")
        filtro_status = st.selectbox("🏷️ Filtrar por Status", ["Todos"] + lista_status, key=f"filtro_st_{tipo_acompanhamento}")
        
        st.divider()
        st.markdown("### 🚦 Legenda de Status")
        renderizar_legenda_status(lista_status, dict_cores)

    with col_conteudo_ac:
        if is_supervisor and not usuarios_padrao:
            st.info("ℹ️ Nenhum usuário padrão (convencional) cadastrado no sistema para acompanhamento.")

        id_editando = st.session_state[key_edit_id]
        pending_id = st.session_state[key_pending_id]

        if id_editando and id_editando in dados:
            d_edit = dados[id_editando]

            if pending_id and pending_id in dados and pending_id != id_editando:
                d_prox = dados[pending_id]
                entidade_lbl = "prospect" if is_prospect else "cliente"
                st.warning(
                    f"⚠️ **Alterações não salvas!** Você modificou os dados do {entidade_lbl} **{d_edit['codigo_cliente']} - {d_edit.get('nome_cliente', '')}**. "
                    f"Deseja salvar as alterações antes de abrir o {entidade_lbl} **{d_prox['codigo_cliente']} - {d_prox.get('nome_cliente', '')}**?"
                )
                col_av1, col_av2, col_av3, _ = st.columns([2.3, 2.3, 2.3, 3.1])
                if col_av1.button("💾 Salvar e Trocar", type="primary", use_container_width=True, key=f"av_salv_{tipo_acompanhamento}"):
                    ed_cod_cur = st.session_state.get(f"ed_cod_{tipo_acompanhamento}_{id_editando}", d_edit["codigo_cliente"])
                    ed_nom_cur = st.session_state.get(f"ed_nom_{tipo_acompanhamento}_{id_editando}", d_edit.get("nome_cliente", ""))
                    ed_cid_cur = st.session_state.get(f"ed_cid_{tipo_acompanhamento}_{id_editando}", d_edit.get("cidade", "") or "") if is_prospect else ""
                    ed_st_cur = st.session_state.get(f"ed_st_{tipo_acompanhamento}_{id_editando}", d_edit["status"])
                    ed_ano_cur = st.session_state.get(f"ed_ano_{tipo_acompanhamento}_{id_editando}", int(d_edit["ano"]))
                    idx_ms_cur = int(d_edit["mes"]) - 1 if 1 <= int(d_edit["mes"]) <= 12 else 0
                    ed_ms_cur = st.session_state.get(f"ed_ms_{tipo_acompanhamento}_{id_editando}", meses_nomes[idx_ms_cur])
                    ed_obs_cur = st.session_state.get(f"ed_obs_{tipo_acompanhamento}_{id_editando}", d_edit.get("observacoes", ""))
                    ed_vig_cur = st.session_state.get(f"ed_vig_{tipo_acompanhamento}_{id_editando}", d_edit.get("vigencia", "") or "") if is_contrato else ""
                    ed_val_cur = formatar_valor_proposta(st.session_state.get(f"ed_val_prop_{tipo_acompanhamento}_{id_editando}", d_edit.get("valor_proposta", "") or "")) if (not is_contrato and not is_prospect) else ""
                    ed_com_cur = (st.session_state.get(f"ed_comissao_{tipo_acompanhamento}_{id_editando}", d_edit.get("comissao", "") or "") or "") if (not is_contrato and not is_prospect) else ""

                    if salvar_acompanhamento(
                        id_editando,
                        d_edit.get("usuario", usuario),
                        tipo_acompanhamento,
                        str(ed_cod_cur).strip(),
                        str(ed_nom_cur).strip(),
                        ed_st_cur,
                        int(ed_ano_cur),
                        meses_nomes.index(ed_ms_cur) + 1,
                        str(ed_obs_cur),
                        str(ed_vig_cur).strip(),
                        ed_val_cur,
                        str(ed_com_cur).strip(),
                        str(ed_cid_cur).strip()
                    ):
                        st.session_state[key_edit_id] = pending_id
                        st.session_state[key_pending_id] = None
                        st.rerun()

                if col_av2.button("🗑️ Descartar e Trocar", use_container_width=True, key=f"av_desc_{tipo_acompanhamento}"):
                    for k_pfx in ["ed_cod", "ed_nom", "ed_cid", "ed_st", "ed_ano", "ed_ms", "ed_vig", "ed_val_prop", "ed_comissao", "ed_obs"]:
                        st.session_state.pop(f"{k_pfx}_{tipo_acompanhamento}_{id_editando}", None)
                    st.session_state[key_edit_id] = pending_id
                    st.session_state[key_pending_id] = None
                    st.rerun()

                if col_av3.button("↩️ Continuar Editando", use_container_width=True, key=f"av_cont_{tipo_acompanhamento}"):
                    st.session_state[key_pending_id] = None
                    st.rerun()

            st.markdown("### ✏️ Edição de Prospect" if is_prospect else "### ✏️ Edição de Cliente")
            if is_supervisor:
                st.caption(f"👤 Usuário Padrão Responsável: **{d_edit.get('usuario', '')}**")
            with st.container(border=True):
                anos_ed_opcoes = sorted(list(set(anos_lista + [int(d_edit['ano'])])))
                idx_ano_ed = anos_ed_opcoes.index(int(d_edit['ano']))
                idx_ms = int(d_edit['mes']) - 1 if 1 <= int(d_edit['mes']) <= 12 else 0
                idx_st = lista_status.index(d_edit['status']) if d_edit['status'] in lista_status else 0

                if is_prospect:
                    c1, c2, c3, c4 = st.columns([2, 2.5, 3, 2.5])
                    with c1:
                        ed_cod = st.text_input("Nº do Prospect", value=d_edit['codigo_cliente'], key=f"ed_cod_{tipo_acompanhamento}_{id_editando}")
                    with c2:
                        ed_cid = st.text_input("Cidade", value=d_edit.get('cidade', '') or '', key=f"ed_cid_{tipo_acompanhamento}_{id_editando}")
                    with c3:
                        ed_nome = st.text_input("Nome", value=d_edit.get('nome_cliente', ''), key=f"ed_nom_{tipo_acompanhamento}_{id_editando}")
                    with c4:
                        ed_status = st.selectbox("Status", lista_status, index=idx_st, key=f"ed_st_{tipo_acompanhamento}_{id_editando}")

                    c5, c6, c7 = st.columns([1.8, 2.0, 6.2])
                    with c5:
                        ed_ano = st.selectbox("Ano", anos_ed_opcoes, index=idx_ano_ed, key=f"ed_ano_{tipo_acompanhamento}_{id_editando}")
                    with c6:
                        ed_mes = st.selectbox("Mês", meses_nomes, index=idx_ms, key=f"ed_ms_{tipo_acompanhamento}_{id_editando}")
                    with c7:
                        ed_obs = st.text_input("Obs.:", value=d_edit.get('observacoes', ''), key=f"ed_obs_{tipo_acompanhamento}_{id_editando}")
                    ed_vig = ""
                    ed_val_prop = ""
                    ed_comissao = ""
                elif is_contrato:
                    c1, c2, c3 = st.columns([2, 3, 3])
                    with c1:
                        ed_cod = st.text_input("Código do Cliente", value=d_edit['codigo_cliente'], key=f"ed_cod_{tipo_acompanhamento}_{id_editando}")
                    with c2:
                        ed_nome = st.text_input("Nome do Cliente", value=d_edit.get('nome_cliente', ''), key=f"ed_nom_{tipo_acompanhamento}_{id_editando}")
                    with c3: 
                        ed_status = st.selectbox("Status", lista_status, index=idx_st, key=f"ed_st_{tipo_acompanhamento}_{id_editando}")

                    c4, c5, c6, c7 = st.columns([1.6, 1.8, 2.2, 3.4])
                    with c4:
                        ed_ano = st.selectbox("Ano", anos_ed_opcoes, index=idx_ano_ed, key=f"ed_ano_{tipo_acompanhamento}_{id_editando}")
                    with c5:
                        ed_mes = st.selectbox("Mês de Alocação", meses_nomes, index=idx_ms, key=f"ed_ms_{tipo_acompanhamento}_{id_editando}")
                    with c6:
                        ed_vig = st.text_input("Vigência", value=d_edit.get('vigencia', '') or '', placeholder="Ex: 60 meses", key=f"ed_vig_{tipo_acompanhamento}_{id_editando}")
                    with c7:
                        ed_obs = st.text_input("Observações", value=d_edit.get('observacoes', ''), key=f"ed_obs_{tipo_acompanhamento}_{id_editando}")
                    ed_cid = ""
                    ed_val_prop = ""
                    ed_comissao = ""
                else:
                    c1, c2, c3 = st.columns([2, 3, 3])
                    with c1:
                        ed_cod = st.text_input("Código do Cliente", value=d_edit['codigo_cliente'], key=f"ed_cod_{tipo_acompanhamento}_{id_editando}")
                    with c2:
                        ed_nome = st.text_input("Nome do Cliente", value=d_edit.get('nome_cliente', ''), key=f"ed_nom_{tipo_acompanhamento}_{id_editando}")
                    with c3: 
                        ed_status = st.selectbox("Status", lista_status, index=idx_st, key=f"ed_st_{tipo_acompanhamento}_{id_editando}")

                    c4, c5, c6, c7 = st.columns([1.5, 1.8, 2.5, 2.2])
                    with c4:
                        ed_ano = st.selectbox("Ano", anos_ed_opcoes, index=idx_ano_ed, key=f"ed_ano_{tipo_acompanhamento}_{id_editando}")
                    with c5: 
                        ed_mes = st.selectbox("Mês de Alocação", meses_nomes, index=idx_ms, key=f"ed_ms_{tipo_acompanhamento}_{id_editando}")
                    with c6:
                        ed_val_prop = st.text_input("Valor da Proposta (R$)", value=d_edit.get('valor_proposta', '') or '', placeholder="Ex: R$ 15.000,00", key=f"ed_val_prop_{tipo_acompanhamento}_{id_editando}")
                    with c7:
                        com_atual = str(d_edit.get('comissao', '') or '').strip()
                        opcoes_com = ["20%", "10%"]
                        idx_com = opcoes_com.index(com_atual) if com_atual in opcoes_com else None
                        ed_comissao = st.radio("Comissão", opcoes_com, index=idx_com, horizontal=True, key=f"ed_comissao_{tipo_acompanhamento}_{id_editando}")
                    ed_obs = st.text_input("Observações", value=d_edit.get('observacoes', ''), key=f"ed_obs_{tipo_acompanhamento}_{id_editando}")
                    ed_cid = ""
                    ed_vig = ""
                
                b1, b2, b3, _ = st.columns([2, 2, 2, 4])
                if b1.button("💾 Salvar Alterações", type="primary", use_container_width=True, key=f"ed_salv_{tipo_acompanhamento}"):
                    val_prop_salv = formatar_valor_proposta(ed_val_prop) if (not is_contrato and not is_prospect) else ""
                    com_salv = (ed_comissao or "").strip() if (not is_contrato and not is_prospect) else ""
                    if salvar_acompanhamento(
                        id_editando,
                        d_edit.get("usuario", usuario),
                        tipo_acompanhamento,
                        ed_cod.strip(),
                        ed_nome.strip(),
                        ed_status,
                        int(ed_ano),
                        meses_nomes.index(ed_mes) + 1,
                        ed_obs,
                        ed_vig.strip() if is_contrato else "",
                        val_prop_salv,
                        com_salv,
                        ed_cid.strip() if is_prospect else ""
                    ):
                        st.session_state[key_edit_id] = None
                        st.session_state[key_pending_id] = None
                        st.rerun()
                if b2.button("❌ Cancelar", use_container_width=True, key=f"ed_canc_{tipo_acompanhamento}"):
                    for k_pfx in ["ed_cod", "ed_nom", "ed_cid", "ed_st", "ed_ano", "ed_ms", "ed_vig", "ed_val_prop", "ed_comissao", "ed_obs"]:
                        st.session_state.pop(f"{k_pfx}_{tipo_acompanhamento}_{id_editando}", None)
                    st.session_state[key_edit_id] = None
                    st.session_state[key_pending_id] = None
                    st.rerun()
                del_label = "🗑️ Excluir Prospect" if is_prospect else "🗑️ Excluir Cliente"
                if b3.button(del_label, use_container_width=True, key=f"ed_del_{tipo_acompanhamento}"):
                    apagar_acompanhamento(id_editando)
                    st.session_state[key_edit_id] = None
                    st.session_state[key_pending_id] = None
                    st.rerun()
            st.divider()

        arc = st.session_state[key_add_reset]
        expander_label = "➕ Adicionar Novo Prospect" if is_prospect else "➕ Adicionar Novo Cliente"
        with st.expander(expander_label, expanded=False):
            if is_supervisor:
                if usuarios_padrao:
                    default_u_idx = 0
                    if len(usuarios_selecionados) == 1 and usuarios_selecionados[0] in usuarios_padrao:
                        default_u_idx = usuarios_padrao.index(usuarios_selecionados[0])
                    usuario_destino_novo = st.selectbox(
                        "👤 Usuário Padrão Responsável",
                        usuarios_padrao,
                        index=default_u_idx,
                        key=f"n_usr_dest_{tipo_acompanhamento}_{arc}"
                    )
                else:
                    usuario_destino_novo = ""
                    st.warning("⚠️ Cadastre ao menos um usuário padrão no Painel Admin para vincular novos registros.")
            else:
                usuario_destino_novo = usuario

            if is_prospect:
                c_cod, c_cid, c_nom, c_st = st.columns([2, 2.5, 3, 2.5])
                with c_cod: novo_cod = st.text_input("Nº do Prospect", key=f"n_cod_{tipo_acompanhamento}_{arc}")
                with c_cid: novo_cid = st.text_input("Cidade", key=f"n_cid_{tipo_acompanhamento}_{arc}")
                with c_nom: novo_nome = st.text_input("Nome", key=f"n_nom_{tipo_acompanhamento}_{arc}")
                with c_st: novo_st = st.selectbox("Status", lista_status, key=f"n_st_{tipo_acompanhamento}_{arc}")

                c_ano, c_mes, c_obs, c_btn = st.columns([1.6, 1.8, 5.2, 1.4])
                with c_ano:
                    idx_ano_novo = anos_lista.index(ano_selecionado) if ano_selecionado in anos_lista else 2
                    novo_ano = st.selectbox("Ano", anos_lista, index=idx_ano_novo, key=f"n_ano_{tipo_acompanhamento}_{arc}")
                with c_mes:
                    novo_ms = st.selectbox("Mês", meses_nomes, key=f"n_ms_{tipo_acompanhamento}_{arc}")
                with c_obs:
                    novo_obs = st.text_input("Obs.:", placeholder="Detalhes ou anotações...", key=f"n_obs_{tipo_acompanhamento}_{arc}")
                with c_btn:
                    st.write(""); st.write("")
                    if st.button("Adicionar", key=f"btn_add_{tipo_acompanhamento}_{arc}", type="primary", use_container_width=True):
                        if not usuario_destino_novo:
                            st.warning("⚠️ Selecione um usuário padrão responsável.")
                        elif novo_cod.strip() and novo_nome.strip():
                            novo_id = str(uuid.uuid4())
                            if salvar_acompanhamento(novo_id, usuario_destino_novo, tipo_acompanhamento, novo_cod.strip(), novo_nome.strip(), novo_st, int(novo_ano), meses_nomes.index(novo_ms) + 1, novo_obs.strip(), "", "", "", novo_cid.strip()):
                                st.session_state[key_add_reset] += 1
                                st.rerun()
                        else:
                            st.warning("⚠️ Informe o Nº do Prospect e o Nome.")
            elif is_contrato:
                c_cod, c_nom, c_st, c_mes = st.columns([2, 3, 3, 2])
                with c_cod: novo_cod = st.text_input("Código", key=f"n_cod_{tipo_acompanhamento}_{arc}")
                with c_nom: novo_nome = st.text_input("Nome do Cliente", key=f"n_nom_{tipo_acompanhamento}_{arc}")
                with c_st: novo_st = st.selectbox("Status Inicial", lista_status, key=f"n_st_{tipo_acompanhamento}_{arc}")
                with c_mes: novo_ms = st.selectbox("Mês de Alocação", meses_nomes, key=f"n_ms_{tipo_acompanhamento}_{arc}")

                c_vig, c_obs, c_btn = st.columns([2, 4, 1.2])
                with c_vig: novo_vig = st.text_input("Vigência", placeholder="Ex: 60 meses", key=f"n_vig_{tipo_acompanhamento}_{arc}")
                with c_obs: novo_obs = st.text_input("Observações", placeholder="Detalhes ou anotações...", key=f"n_obs_{tipo_acompanhamento}_{arc}")
                with c_btn:
                    st.write(""); st.write("")
                    if st.button("Adicionar", key=f"btn_add_{tipo_acompanhamento}_{arc}", type="primary", use_container_width=True):
                        if not usuario_destino_novo:
                            st.warning("⚠️ Selecione um usuário padrão responsável.")
                        elif novo_cod.strip() and novo_nome.strip():
                            novo_id = str(uuid.uuid4())
                            if salvar_acompanhamento(novo_id, usuario_destino_novo, tipo_acompanhamento, novo_cod.strip(), novo_nome.strip(), novo_st, ano_selecionado, meses_nomes.index(novo_ms) + 1, novo_obs.strip(), novo_vig.strip(), "", "", ""):
                                st.session_state[key_add_reset] += 1
                                st.rerun()
                        else:
                            st.warning("⚠️ Informe o código e o nome do cliente.")
            else:
                c_cod, c_nom, c_st, c_mes = st.columns([2, 3, 3, 2])
                with c_cod: novo_cod = st.text_input("Código", key=f"n_cod_{tipo_acompanhamento}_{arc}")
                with c_nom: novo_nome = st.text_input("Nome do Cliente", key=f"n_nom_{tipo_acompanhamento}_{arc}")
                with c_st: novo_st = st.selectbox("Status Inicial", lista_status, key=f"n_st_{tipo_acompanhamento}_{arc}")
                with c_mes: novo_ms = st.selectbox("Mês de Alocação", meses_nomes, key=f"n_ms_{tipo_acompanhamento}_{arc}")

                c_val, c_com, c_obs, c_btn = st.columns([2.2, 2.0, 3.3, 1.3])
                with c_val: novo_val_prop = st.text_input("Valor da Proposta (R$)", placeholder="Ex: R$ 15.000,00", key=f"n_val_prop_{tipo_acompanhamento}_{arc}")
                with c_com: novo_comissao = st.radio("Comissão", ["20%", "10%"], horizontal=True, index=None, key=f"n_comissao_{tipo_acompanhamento}_{arc}")
                with c_obs: novo_obs = st.text_input("Observações", placeholder="Detalhes ou anotações...", key=f"n_obs_{tipo_acompanhamento}_{arc}")
                with c_btn:
                    st.write(""); st.write("")
                    if st.button("Adicionar", key=f"btn_add_{tipo_acompanhamento}_{arc}", type="primary", use_container_width=True):
                        if not usuario_destino_novo:
                            st.warning("⚠️ Selecione um usuário padrão responsável.")
                        elif novo_cod.strip() and novo_nome.strip():
                            novo_id = str(uuid.uuid4())
                            val_prop_fmt = formatar_valor_proposta(novo_val_prop)
                            com_fmt = (novo_comissao or "").strip()
                            if salvar_acompanhamento(novo_id, usuario_destino_novo, tipo_acompanhamento, novo_cod.strip(), novo_nome.strip(), novo_st, ano_selecionado, meses_nomes.index(novo_ms) + 1, novo_obs.strip(), "", val_prop_fmt, com_fmt, ""):
                                st.session_state[key_add_reset] += 1
                                st.rerun()
                        else:
                            st.warning("⚠️ Informe o código e o nome do cliente.")

        st.divider()
        st.caption("💡 Clique em um cartão para editar seus dados, clique com o botão direito para alterar o status rapidamente ou arraste-o para outra coluna para alterar o mês de alocação.")

        ordem_status = {st_nome: idx for idx, st_nome in enumerate(lista_status)}
        cards_por_mes = {m: [] for m in range(1, 13)}
        for id_reg, d in dados.items():
            if not isinstance(d, dict):
                continue
            if int(d.get('ano', 0)) == ano_selecionado and 1 <= int(d.get('mes', 0)) <= 12:
                st_atual = d.get('status', '')
                if filtro_status != "Todos" and st_atual != filtro_status:
                    continue
                cards_por_mes[int(d['mes'])].append({
                    "id": id_reg,
                    "status": st_atual,
                    "ordem_status": ordem_status.get(st_atual, len(lista_status)),
                    "cor": dict_cores.get(st_atual, "⚪"),
                    "codigo": d.get('codigo_cliente', ''),
                    "nome": d.get('nome_cliente', ''),
                    "usuario": str(d.get('usuario', '') or '').strip() if is_supervisor else "",
                    "cidade": d.get('cidade', '') or '',
                    "vigencia": d.get('vigencia', '') or '',
                    "valor_proposta": formatar_valor_proposta(d.get('valor_proposta', '') or ''),
                    "comissao": str(d.get('comissao', '') or '').strip()
                })

        for m in range(1, 13):
            cards_por_mes[m].sort(
                key=lambda item: (
                    item["ordem_status"],
                    str(item.get("codigo", "")).strip().lower(),
                    str(item.get("nome", "")).strip().lower(),
                )
            )

        renderizar_kanban_interativo_html(
            tipo_acompanhamento=tipo_acompanhamento,
            cards_por_mes=cards_por_mes,
            meses_nomes=meses_nomes,
            id_editando=id_editando,
            pending_target_id=pending_id,
            lista_status=lista_status,
            dict_cores=dict_cores
        )

        if is_contrato:
            renderizar_consolidado_contratos_vigencia(dados, ano_selecionado)
        elif is_prospect:
            renderizar_consolidado_prospects(dados, ano_selecionado, lista_status, dict_cores)
        else:
            renderizar_consolidado_vendas_comissao(dados, ano_selecionado)

        if is_supervisor and usuarios_exibidos:
            renderizar_resumo_supervisor_usuarios(
                dados=dados,
                ano_selecionado=ano_selecionado,
                tipo_acompanhamento=tipo_acompanhamento,
                lista_status=lista_status,
                dict_cores=dict_cores,
                usuarios_exibidos=usuarios_exibidos
            )

# --- CONSOLIDADO: REATIVAÇÃO DE CLIENTES E CONSUMO EXTRA (CLIENTES E VOLUME EM KG) ---
def renderizar_consolidado_comodato(dados, ano_selecionado, lista_status, dict_cores, tipo_acompanhamento):
    meses_cols = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    titulo = "Reativação de Clientes" if tipo_acompanhamento == "reativacao" else "Consumo Extra"
    cont = {s: {m: 0 for m in range(1, 13)} for s in lista_status}
    vol = {s: {m: 0 for m in range(1, 13)} for s in lista_status}
    tot_cli_mes = {m: 0 for m in range(1, 13)}
    tot_vol_mes = {m: 0 for m in range(1, 13)}
    total_cli = 0

    for d in dados.values():
        if not isinstance(d, dict):
            continue
        try:
            if int(d.get("ano", 0)) != ano_selecionado:
                continue
            mes_num = int(d.get("mes", 0))
        except (TypeError, ValueError):
            continue
        st_atual = str(d.get("status", "")).strip()
        if st_atual not in cont or not (1 <= mes_num <= 12):
            continue
        v = calcular_volume_kg(d.get("comodato", ""))
        cont[st_atual][mes_num] += 1
        vol[st_atual][mes_num] += v
        tot_cli_mes[mes_num] += 1
        tot_vol_mes[mes_num] += v
        total_cli += 1

    st.divider()
    st.markdown(f"### 📊 Consolidado — {titulo} ({ano_selecionado})")

    col_sub, col_filtro_mes = st.columns([3.3, 1.2])
    with col_sub:
        st.caption(f"Ano de referência: **{ano_selecionado}** • Filtre por mês para ver os indicadores superiores, mantendo as tabelas completas abaixo.")
    with col_filtro_mes:
        mes_filtro = st.selectbox(
            "📅 Filtrar por Mês",
            ["Todos (Ano)"] + meses_cols,
            key=f"filtro_mes_consolidado_{tipo_acompanhamento}_{ano_selecionado}"
        )

    st_pago = "Pago"
    st_final = lista_status[-1]
    if mes_filtro == "Todos (Ano)":
        periodo_lbl = f"Ano {ano_selecionado}"
        q_cli = total_cli
        q_vol = sum(tot_vol_mes.values())
        q_pago = sum(vol[st_pago].values()) if st_pago in vol else 0
        q_final = sum(vol[st_final].values())
    else:
        m_idx = meses_cols.index(mes_filtro) + 1
        periodo_lbl = f"{mes_filtro}/{ano_selecionado}"
        q_cli = tot_cli_mes[m_idx]
        q_vol = tot_vol_mes[m_idx]
        q_pago = vol[st_pago][m_idx] if st_pago in vol else 0
        q_final = vol[st_final][m_idx]

    c_k1, c_k2, c_k3, c_k4 = st.columns(4)
    c_k1.metric(f"👥 Clientes ({periodo_lbl})", q_cli)
    c_k2.metric(f"⚖️ Volume Total ({periodo_lbl})", formatar_kg(q_vol))
    c_k3.metric(f"{dict_cores.get(st_pago, '🟢')} Volume Pago ({periodo_lbl})", formatar_kg(q_pago))
    c_k4.metric(f"{dict_cores.get(st_final, '🔴')} Volume {st_final} ({periodo_lbl})", formatar_kg(q_final))

    if total_cli == 0:
        st.info(f"Nenhum registro cadastrado em {titulo} para o ano de {ano_selecionado}.")
        return

    def _fmt_milhar(n):
        return f"{int(n):,}".replace(",", ".")

    aba_vol, aba_cli = st.tabs(["⚖️ Volume (kg) por Status e Mês", "👥 Clientes por Status e Mês"])

    with aba_vol:
        linhas_vol = []
        for st_name in lista_status:
            linha = {"Status": f"{dict_cores.get(st_name, '⚪')} {st_name}"}
            for idx_m, mes_nome in enumerate(meses_cols):
                linha[mes_nome] = _fmt_milhar(vol[st_name][idx_m + 1])
            linha["Total"] = _fmt_milhar(sum(vol[st_name].values()))
            linhas_vol.append(linha)
        linha_tot = {"Status": "Total Geral"}
        for idx_m, mes_nome in enumerate(meses_cols):
            linha_tot[mes_nome] = _fmt_milhar(tot_vol_mes[idx_m + 1])
        linha_tot["Total"] = _fmt_milhar(sum(tot_vol_mes.values()))
        linhas_vol.append(linha_tot)
        st.dataframe(pd.DataFrame(linhas_vol), hide_index=True, use_container_width=True)

    with aba_cli:
        linhas_cli = []
        for st_name in lista_status:
            linha = {"Status": f"{dict_cores.get(st_name, '⚪')} {st_name}"}
            for idx_m, mes_nome in enumerate(meses_cols):
                linha[mes_nome] = cont[st_name][idx_m + 1]
            linha["Total"] = sum(cont[st_name].values())
            linhas_cli.append(linha)
        linha_tot_c = {"Status": "Total Geral"}
        for idx_m, mes_nome in enumerate(meses_cols):
            linha_tot_c[mes_nome] = tot_cli_mes[idx_m + 1]
        linha_tot_c["Total"] = total_cli
        linhas_cli.append(linha_tot_c)
        st.dataframe(pd.DataFrame(linhas_cli), hide_index=True, use_container_width=True)


# --- WIDGET DE COMODATO (SELEÇÃO DE CILINDROS/TANQUES + QUANTIDADE = VOLUME EM KG) ---
def _comodato_do_estado(chave_base, padrao_str=""):
    """Lê do session_state o comodato que está sendo editado na tela (ou o valor salvo, se o widget ainda não existe)."""
    padrao_qtds = dict(parse_comodato(padrao_str))
    itens = []
    for modelo in CATALOGO_COMODATO:
        try:
            q = int(st.session_state.get(f"{chave_base}_qtd_{modelo}", padrao_qtds.get(modelo, 0)) or 0)
        except (TypeError, ValueError):
            q = 0
        if q > 0:
            itens.append((modelo, q))
    return serializar_comodato(itens)

def _widget_comodato(chave_base, rotulo, padrao_str="", mostrar_volume=True):
    """Lista fixa de cilindros/tanques com a quantidade de cada um (0 = não se aplica).
    Retorna (texto_serializado, volume_kg)."""
    padrao_qtds = dict(parse_comodato(padrao_str))
    modelos = list(CATALOGO_COMODATO.keys())
    st.markdown(f"**{rotulo}**")
    st.caption("Informe a quantidade de cada cilindro/tanque (deixe 0 nos que não se aplicam). Volume = quantidade × kg de cada item.")
    itens = []
    for ini_linha in range(0, len(modelos), 4):
        cols_q = st.columns(4)
        for col_q, modelo in zip(cols_q, modelos[ini_linha:ini_linha + 4]):
            with col_q:
                qtd = st.number_input(
                    f"{modelo} · {formatar_kg(CATALOGO_COMODATO[modelo])}",
                    min_value=0, value=int(padrao_qtds.get(modelo, 0)), step=1,
                    key=f"{chave_base}_qtd_{modelo}"
                )
            if int(qtd) > 0:
                itens.append((modelo, int(qtd)))
    com_str = serializar_comodato(itens)
    volume = calcular_volume_kg(com_str)
    if mostrar_volume:
        if itens:
            st.success(f"⚖️ **Volume total: {formatar_kg(volume)}**  •  {resumo_comodato(com_str)}")
        else:
            st.caption("⚖️ Volume total: 0 kg — informe a quantidade de ao menos um item.")
    else:
        st.caption("⚖️ O volume total (kg) é calculado automaticamente ao adicionar e aparece no cartão.")
    return com_str, volume

def _limpar_estado_edicao_comodato(tipo_acompanhamento, id_reg):
    for k_pfx in ["ed_cod", "ed_nom", "ed_st", "ed_ano", "ed_ms"]:
        st.session_state.pop(f"{k_pfx}_{tipo_acompanhamento}_{id_reg}", None)
    base = f"ed_com_{tipo_acompanhamento}_{id_reg}"
    for modelo in CATALOGO_COMODATO:
        st.session_state.pop(f"{base}_qtd_{modelo}", None)


# --- PAINEL KANBAN: REATIVAÇÃO DE CLIENTES E CONSUMO EXTRA ---
def renderizar_painel_comodato(tipo_acompanhamento, lista_status, dict_cores, dict_hex, rotulo_comodato="Comodato"):
    usuario = st.session_state.usuario_atual
    is_supervisor = bool(st.session_state.get("e_supervisor", False))

    if is_supervisor:
        banco_users_ac = carregar_banco_usuarios()
        usuarios_padrao = sorted([
            u for u, info in banco_users_ac.items()
            if str(info.get("nivel_acesso", "convencional")).strip().lower() == "convencional"
        ])
        dados_todos_padrao = carregar_acompanhamento_usuarios(usuarios_padrao, tipo_acompanhamento)
    else:
        usuarios_padrao = [usuario]
        dados_todos_padrao = carregar_acompanhamento(usuario, tipo_acompanhamento)

    meses_nomes = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    anos_lista = [2024, 2025, 2026, 2027, 2028, 2029, 2030]

    key_edit_id = f"edit_id_{tipo_acompanhamento}"
    key_pending_id = f"pending_select_id_{tipo_acompanhamento}"
    key_last_bridge_ts = f"last_bridge_ts_{tipo_acompanhamento}"
    key_bridge_input = f"kb_bridge_input_{tipo_acompanhamento}"
    key_add_reset = f"add_reset_{tipo_acompanhamento}"

    if key_edit_id not in st.session_state:
        st.session_state[key_edit_id] = None
    if key_pending_id not in st.session_state:
        st.session_state[key_pending_id] = None
    if key_last_bridge_ts not in st.session_state:
        st.session_state[key_last_bridge_ts] = 0
    if key_add_reset not in st.session_state:
        st.session_state[key_add_reset] = 0

    st.markdown(
        f"""
        <style>
        div[data-testid="stTextInput"]:has(input[aria-label="kb_bridge_{tipo_acompanhamento}"]) {{
            position: fixed;
            left: -9999px;
            top: -9999px;
            width: 1px;
            height: 1px;
            opacity: 0;
            pointer-events: none;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
    bridge_raw = st.text_input(
        f"kb_bridge_{tipo_acompanhamento}",
        key=key_bridge_input,
        label_visibility="collapsed"
    )

    def _salvar_reg(reg, **ov):
        """Salva um registro existente alterando apenas os campos informados (mantém o comodato)."""
        return salvar_acompanhamento(
            reg["id"],
            reg.get("usuario", usuario),
            tipo_acompanhamento,
            str(ov.get("codigo", reg["codigo_cliente"])).strip(),
            str(ov.get("nome", reg.get("nome_cliente", ""))).strip(),
            ov.get("status", reg["status"]),
            int(ov.get("ano", reg["ano"])),
            int(ov.get("mes", reg["mes"])),
            reg.get("observacoes", ""),
            "", "", "", "",
            comodato=ov.get("comodato", reg.get("comodato", ""))
        )

    if bridge_raw:
        try:
            evt = json.loads(bridge_raw)
            evt_ts = evt.get("ts", 0)
            if evt_ts and evt_ts != st.session_state[key_last_bridge_ts]:
                st.session_state[key_last_bridge_ts] = evt_ts
                action = evt.get("action")
                target_id = evt.get("id")

                if action == "move" and target_id in dados_todos_padrao:
                    reg_atual = dados_todos_padrao[target_id]
                    novo_mes = int(evt.get("mes", reg_atual["mes"]))
                    if int(reg_atual["mes"]) != novo_mes:
                        if _salvar_reg(reg_atual, mes=novo_mes):
                            if st.session_state[key_edit_id] == target_id:
                                st.session_state[f"ed_ms_{tipo_acompanhamento}_{target_id}"] = meses_nomes[novo_mes - 1]
                            st.rerun()

                elif action == "change_status" and target_id in dados_todos_padrao:
                    novo_status = evt.get("status")
                    reg_atual = dados_todos_padrao[target_id]
                    if novo_status in lista_status and reg_atual.get("status") != novo_status:
                        if _salvar_reg(reg_atual, status=novo_status):
                            if st.session_state[key_edit_id] == target_id:
                                st.session_state[f"ed_st_{tipo_acompanhamento}_{target_id}"] = novo_status
                            st.rerun()

                elif action == "select" and target_id in dados_todos_padrao:
                    curr_edit = st.session_state[key_edit_id]
                    if curr_edit is None or curr_edit == target_id or curr_edit not in dados_todos_padrao:
                        st.session_state[key_edit_id] = target_id
                        st.session_state[key_pending_id] = None
                        st.rerun()
                    else:
                        d_curr = dados_todos_padrao[curr_edit]
                        val_cod = st.session_state.get(f"ed_cod_{tipo_acompanhamento}_{curr_edit}", d_curr["codigo_cliente"])
                        val_nom = st.session_state.get(f"ed_nom_{tipo_acompanhamento}_{curr_edit}", d_curr.get("nome_cliente", ""))
                        val_st = st.session_state.get(f"ed_st_{tipo_acompanhamento}_{curr_edit}", d_curr["status"])
                        val_ano = st.session_state.get(f"ed_ano_{tipo_acompanhamento}_{curr_edit}", int(d_curr["ano"]))
                        idx_ms_orig = int(d_curr["mes"]) - 1 if 1 <= int(d_curr["mes"]) <= 12 else 0
                        val_ms = st.session_state.get(f"ed_ms_{tipo_acompanhamento}_{curr_edit}", meses_nomes[idx_ms_orig])
                        val_com = _comodato_do_estado(f"ed_com_{tipo_acompanhamento}_{curr_edit}", d_curr.get("comodato", ""))

                        houve_alteracao = (
                            str(val_cod).strip() != str(d_curr["codigo_cliente"]).strip()
                            or str(val_nom).strip() != str(d_curr.get("nome_cliente", "")).strip()
                            or str(val_st) != str(d_curr["status"])
                            or int(val_ano) != int(d_curr["ano"])
                            or (meses_nomes.index(val_ms) + 1) != int(d_curr["mes"])
                            or val_com != serializar_comodato(parse_comodato(d_curr.get("comodato", "")))
                        )

                        if houve_alteracao:
                            st.session_state[key_pending_id] = target_id
                            st.rerun()
                        else:
                            st.session_state[key_edit_id] = target_id
                            st.session_state[key_pending_id] = None
                            st.rerun()
        except Exception:
            pass

    col_menu_ac, col_conteudo_ac = st.columns([1, 4.3])

    with col_menu_ac:
        st.markdown("### 📌 Filtros")
        if is_supervisor:
            usuarios_selecionados = st.multiselect(
                "👥 Filtrar Usuários Padrão",
                options=usuarios_padrao,
                default=[],
                placeholder="Todos os usuários padrão",
                key=f"filtro_usuarios_padrao_{tipo_acompanhamento}"
            )
            if usuarios_selecionados:
                usuarios_ativos_set = set(usuarios_selecionados)
                dados = {k: v for k, v in dados_todos_padrao.items() if v.get("usuario") in usuarios_ativos_set}
                usuarios_exibidos = sorted(list(usuarios_ativos_set))
                st.caption(f"🔎 Acompanhando **{len(usuarios_exibidos)}** de **{len(usuarios_padrao)}** usuário(s) padrão.")
            else:
                dados = dados_todos_padrao
                usuarios_exibidos = usuarios_padrao
                st.caption(f"👥 Exibindo todos os usuários padrão (**{len(usuarios_padrao)}**).")
        else:
            usuarios_selecionados = []
            usuarios_exibidos = [usuario]
            dados = dados_todos_padrao

        ano_selecionado = st.selectbox("📅 Selecione o Ano", anos_lista, index=2, key=f"ano_sel_{tipo_acompanhamento}")
        filtro_status = st.selectbox("🏷️ Filtrar por Status", ["Todos"] + lista_status, key=f"filtro_st_{tipo_acompanhamento}")

        st.divider()
        st.markdown("### 🚦 Legenda de Status")
        renderizar_legenda_status(lista_status, dict_cores, dict_hex)

    with col_conteudo_ac:
        if is_supervisor and not usuarios_padrao:
            st.info("ℹ️ Nenhum usuário padrão (convencional) cadastrado no sistema para acompanhamento.")

        id_editando = st.session_state[key_edit_id]
        pending_id = st.session_state[key_pending_id]

        if id_editando and id_editando in dados:
            d_edit = dados[id_editando]

            if pending_id and pending_id in dados and pending_id != id_editando:
                d_prox = dados[pending_id]
                st.warning(
                    f"⚠️ **Alterações não salvas!** Você modificou os dados do cliente **{d_edit['codigo_cliente']} - {d_edit.get('nome_cliente', '')}**. "
                    f"Deseja salvar as alterações antes de abrir o cliente **{d_prox['codigo_cliente']} - {d_prox.get('nome_cliente', '')}**?"
                )
                col_av1, col_av2, col_av3, _ = st.columns([2.3, 2.3, 2.3, 3.1])
                if col_av1.button("💾 Salvar e Trocar", type="primary", use_container_width=True, key=f"av_salv_{tipo_acompanhamento}"):
                    ed_cod_cur = st.session_state.get(f"ed_cod_{tipo_acompanhamento}_{id_editando}", d_edit["codigo_cliente"])
                    ed_nom_cur = st.session_state.get(f"ed_nom_{tipo_acompanhamento}_{id_editando}", d_edit.get("nome_cliente", ""))
                    ed_st_cur = st.session_state.get(f"ed_st_{tipo_acompanhamento}_{id_editando}", d_edit["status"])
                    ed_ano_cur = st.session_state.get(f"ed_ano_{tipo_acompanhamento}_{id_editando}", int(d_edit["ano"]))
                    idx_ms_cur = int(d_edit["mes"]) - 1 if 1 <= int(d_edit["mes"]) <= 12 else 0
                    ed_ms_cur = st.session_state.get(f"ed_ms_{tipo_acompanhamento}_{id_editando}", meses_nomes[idx_ms_cur])
                    ed_com_cur = _comodato_do_estado(f"ed_com_{tipo_acompanhamento}_{id_editando}", d_edit.get("comodato", ""))

                    if not ed_com_cur:
                        st.warning(f"⚠️ Informe a quantidade de ao menos um item de {rotulo_comodato.lower()} antes de salvar.")
                    elif _salvar_reg(
                        d_edit,
                        codigo=ed_cod_cur, nome=ed_nom_cur, status=ed_st_cur,
                        ano=ed_ano_cur, mes=meses_nomes.index(ed_ms_cur) + 1,
                        comodato=ed_com_cur
                    ):
                        st.session_state[key_edit_id] = pending_id
                        st.session_state[key_pending_id] = None
                        st.rerun()

                if col_av2.button("🗑️ Descartar e Trocar", use_container_width=True, key=f"av_desc_{tipo_acompanhamento}"):
                    _limpar_estado_edicao_comodato(tipo_acompanhamento, id_editando)
                    st.session_state[key_edit_id] = pending_id
                    st.session_state[key_pending_id] = None
                    st.rerun()

                if col_av3.button("↩️ Continuar Editando", use_container_width=True, key=f"av_cont_{tipo_acompanhamento}"):
                    st.session_state[key_pending_id] = None
                    st.rerun()

            st.markdown("### ✏️ Edição de Cliente")
            if is_supervisor:
                st.caption(f"👤 Usuário Padrão Responsável: **{d_edit.get('usuario', '')}**")
            with st.container(border=True):
                anos_ed_opcoes = sorted(list(set(anos_lista + [int(d_edit['ano'])])))
                idx_ano_ed = anos_ed_opcoes.index(int(d_edit['ano']))
                idx_ms = int(d_edit['mes']) - 1 if 1 <= int(d_edit['mes']) <= 12 else 0
                idx_st = lista_status.index(d_edit['status']) if d_edit['status'] in lista_status else 0

                c1, c2, c3 = st.columns([2, 3, 3])
                with c1:
                    ed_cod = st.text_input("Código do Cliente", value=d_edit['codigo_cliente'], key=f"ed_cod_{tipo_acompanhamento}_{id_editando}")
                with c2:
                    ed_nome = st.text_input("Nome do Cliente", value=d_edit.get('nome_cliente', ''), key=f"ed_nom_{tipo_acompanhamento}_{id_editando}")
                with c3:
                    ed_status = st.selectbox("Status", lista_status, index=idx_st, key=f"ed_st_{tipo_acompanhamento}_{id_editando}")

                c4, c5, _c6 = st.columns([1.6, 1.8, 5])
                with c4:
                    ed_ano = st.selectbox("Ano", anos_ed_opcoes, index=idx_ano_ed, key=f"ed_ano_{tipo_acompanhamento}_{id_editando}")
                with c5:
                    ed_mes = st.selectbox("Mês", meses_nomes, index=idx_ms, key=f"ed_ms_{tipo_acompanhamento}_{id_editando}")

                ed_com_str, _ed_vol = _widget_comodato(
                    f"ed_com_{tipo_acompanhamento}_{id_editando}",
                    f"{rotulo_comodato} x Quantidade",
                    d_edit.get("comodato", "")
                )

                b1, b2, b3, _ = st.columns([2, 2, 2, 4])
                if b1.button("💾 Salvar Alterações", type="primary", use_container_width=True, key=f"ed_salv_{tipo_acompanhamento}"):
                    if not ed_cod.strip() or not ed_nome.strip():
                        st.warning("⚠️ Informe o código e o nome do cliente.")
                    elif not ed_com_str:
                        st.warning(f"⚠️ Informe a quantidade de ao menos um item de {rotulo_comodato.lower()}.")
                    elif _salvar_reg(
                        d_edit,
                        codigo=ed_cod, nome=ed_nome, status=ed_status,
                        ano=ed_ano, mes=meses_nomes.index(ed_mes) + 1,
                        comodato=ed_com_str
                    ):
                        st.session_state[key_edit_id] = None
                        st.session_state[key_pending_id] = None
                        st.rerun()
                if b2.button("❌ Cancelar", use_container_width=True, key=f"ed_canc_{tipo_acompanhamento}"):
                    _limpar_estado_edicao_comodato(tipo_acompanhamento, id_editando)
                    st.session_state[key_edit_id] = None
                    st.session_state[key_pending_id] = None
                    st.rerun()
                if b3.button("🗑️ Excluir Cliente", use_container_width=True, key=f"ed_del_{tipo_acompanhamento}"):
                    apagar_acompanhamento(id_editando)
                    st.session_state[key_edit_id] = None
                    st.session_state[key_pending_id] = None
                    st.rerun()
            st.divider()

        arc = st.session_state[key_add_reset]
        with st.expander("➕ Adicionar Novo Cliente", expanded=False):
            with st.form(key=f"form_add_{tipo_acompanhamento}_{arc}", clear_on_submit=False):
                if is_supervisor:
                    if usuarios_padrao:
                        default_u_idx = 0
                        if len(usuarios_selecionados) == 1 and usuarios_selecionados[0] in usuarios_padrao:
                            default_u_idx = usuarios_padrao.index(usuarios_selecionados[0])
                        usuario_destino_novo = st.selectbox(
                            "👤 Usuário Padrão Responsável",
                            usuarios_padrao,
                            index=default_u_idx,
                            key=f"n_usr_dest_{tipo_acompanhamento}_{arc}"
                        )
                    else:
                        usuario_destino_novo = ""
                        st.warning("⚠️ Cadastre ao menos um usuário padrão no Painel Admin para vincular novos registros.")
                else:
                    usuario_destino_novo = usuario

                c_cod, c_nom, c_st = st.columns([2, 3, 3])
                with c_cod: novo_cod = st.text_input("Código", key=f"n_cod_{tipo_acompanhamento}_{arc}")
                with c_nom: novo_nome = st.text_input("Nome do Cliente", key=f"n_nom_{tipo_acompanhamento}_{arc}")
                with c_st: novo_st = st.selectbox("Status", lista_status, key=f"n_st_{tipo_acompanhamento}_{arc}")

                c_ano, c_mes, _c_sp = st.columns([1.6, 1.8, 5])
                with c_ano:
                    idx_ano_novo = anos_lista.index(ano_selecionado) if ano_selecionado in anos_lista else 2
                    novo_ano = st.selectbox("Ano", anos_lista, index=idx_ano_novo, key=f"n_ano_{tipo_acompanhamento}_{arc}")
                with c_mes:
                    novo_ms = st.selectbox("Mês", meses_nomes, key=f"n_ms_{tipo_acompanhamento}_{arc}")

                novo_com_str, _novo_vol = _widget_comodato(
                    f"n_com_{tipo_acompanhamento}_{arc}",
                    f"{rotulo_comodato} x Quantidade",
                    mostrar_volume=False
                )
                enviou_novo = st.form_submit_button("Adicionar", type="primary")

            if enviou_novo:
                if not usuario_destino_novo:
                    st.warning("⚠️ Selecione um usuário padrão responsável.")
                elif not (novo_cod.strip() and novo_nome.strip()):
                    st.warning("⚠️ Informe o código e o nome do cliente.")
                elif not novo_com_str:
                    st.warning(f"⚠️ Informe a quantidade de ao menos um item de {rotulo_comodato.lower()}.")
                else:
                    novo_id = str(uuid.uuid4())
                    if salvar_acompanhamento(
                        novo_id, usuario_destino_novo, tipo_acompanhamento,
                        novo_cod.strip(), novo_nome.strip(), novo_st,
                        int(novo_ano), meses_nomes.index(novo_ms) + 1,
                        "", "", "", "", "",
                        comodato=novo_com_str
                    ):
                        st.session_state[key_add_reset] += 1
                        st.rerun()

        st.divider()
        st.caption("💡 Clique em um cartão para editar seus dados, clique com o botão direito para alterar o status rapidamente ou arraste-o para outra coluna para alterar o mês.")

        ordem_status = {st_nome: idx for idx, st_nome in enumerate(lista_status)}
        cards_por_mes = {m: [] for m in range(1, 13)}
        for id_reg, d in dados.items():
            if not isinstance(d, dict):
                continue
            if int(d.get('ano', 0)) == ano_selecionado and 1 <= int(d.get('mes', 0)) <= 12:
                st_atual = d.get('status', '')
                if filtro_status != "Todos" and st_atual != filtro_status:
                    continue
                com_reg = d.get('comodato', '') or ''
                cards_por_mes[int(d['mes'])].append({
                    "id": id_reg,
                    "status": st_atual,
                    "ordem_status": ordem_status.get(st_atual, len(lista_status)),
                    "cor": dict_cores.get(st_atual, "⚪"),
                    "codigo": d.get('codigo_cliente', ''),
                    "nome": d.get('nome_cliente', ''),
                    "usuario": str(d.get('usuario', '') or '').strip() if is_supervisor else "",
                    "volume_kg": calcular_volume_kg(com_reg),
                    "comodato_resumo": resumo_comodato(com_reg),
                })

        for m in range(1, 13):
            cards_por_mes[m].sort(
                key=lambda item: (
                    item["ordem_status"],
                    str(item.get("codigo", "")).strip().lower(),
                    str(item.get("nome", "")).strip().lower(),
                )
            )

        renderizar_kanban_interativo_html(
            tipo_acompanhamento=tipo_acompanhamento,
            cards_por_mes=cards_por_mes,
            meses_nomes=meses_nomes,
            id_editando=id_editando,
            pending_target_id=pending_id,
            lista_status=lista_status,
            dict_cores=dict_cores,
            dict_hex=dict_hex
        )

        renderizar_consolidado_comodato(dados, ano_selecionado, lista_status, dict_cores, tipo_acompanhamento)

        if is_supervisor and usuarios_exibidos:
            renderizar_resumo_supervisor_usuarios(
                dados=dados,
                ano_selecionado=ano_selecionado,
                tipo_acompanhamento=tipo_acompanhamento,
                lista_status=lista_status,
                dict_cores=dict_cores,
                usuarios_exibidos=usuarios_exibidos
            )
