"""Quadro Kanban interativo (HTML/JS) usado por todas as abas de acompanhamento."""

import html as html_lib
import json
import streamlit.components.v1 as components

from core.comodato import TIPOS_COMODATO, formatar_kg
from core.formatacao import formatar_moeda_brl, parse_valor_moeda
from core.observacoes import formatar_ci
from core.tema import EMOJI_PARA_HEX


# --- COMPONENTE INTERATIVO DE QUADRO KANBAN COM DRAG & DROP, MENU DE CONTEXTO E ALTURA DINÂMICA ---
def renderizar_kanban_interativo_html(tipo_acompanhamento, cards_por_mes, meses_nomes, id_editando, pending_target_id, lista_status=None, dict_cores=None, dict_hex=None, ci_status=None):
    is_contrato = (tipo_acompanhamento == "contrato")
    is_prospect = (tipo_acompanhamento == "prospect")
    is_comodato = (tipo_acompanhamento in TIPOS_COMODATO)
    lista_status = lista_status or []
    dict_cores = dict_cores or {}
    dict_hex = dict_hex or {}
    ci_status_json = json.dumps(ci_status or "", ensure_ascii=False)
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
            st_tt = html_lib.escape(st_nome_item)
            card_attrs = f' style="border-left:4px solid {hex_cor}" title="{st_tt}"'
            if is_comodato:
                resumo_tt = html_lib.escape(str(item.get("comodato_resumo", "") or ""))
                card_attrs = f' style="border-left:4px solid {hex_cor}" title="{st_tt} — {resumo_tt}"'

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

            # O status é indicado apenas pela cor da barra lateral (sem selo de texto).
            if is_comodato:
                kg_txt = html_lib.escape(formatar_kg(item.get("volume_kg", 0) or 0))
                partes_meta.insert(0, f'<div class="kb-card-meta kb-card-kg">⚖️ {kg_txt}</div>')

            ci_card = formatar_ci(item.get("ci", "")) if (ci_status and st_atual == ci_status) else ""
            if ci_card:
                partes_meta.append(f'<div class="kb-card-meta kb-card-ci">🧾 C.I. {html_lib.escape(ci_card)}</div>')

            meta_div = f'<div class="kb-card-meta-group">{"".join(partes_meta)}</div>' if partes_meta else ""

            cards_html += f"""
            <div class="kb-card {is_selected}" draggable="true" data-id="{cid}" data-status="{st_atual}" data-ci="{html_lib.escape(str(item.get('ci', '') or ''), quote=True)}"{card_attrs}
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
        if is_comodato:
            alt += 4 + 23
        if ci_status and str(item.get("status", "")) == ci_status and str(item.get("ci", "") or "").strip():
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
        @media (max-width: 440px) {{
            .kb-grid {{
                grid-template-columns: repeat(1, minmax(0, 1fr));
            }}
        }}
        .kb-card-ci {{
            background: #EEF2FF;
            border: 1px solid #C7D2FE;
            color: #3730A3;
            font-weight: 700;
        }}
        .kb-ci-pop {{
            position: fixed;
            display: none;
            z-index: 10001;
            width: 238px;
            background: #FFFFFF;
            border: 1px solid #CBD5E1;
            border-radius: 12px;
            box-shadow: 0 12px 28px rgba(15, 23, 42, 0.28);
            padding: 10px 12px 12px 12px;
        }}
        .kb-ci-pop::before {{
            content: "";
            position: absolute;
            top: -8px;
            left: 22px;
            border: 8px solid transparent;
            border-top: 0;
            border-bottom-color: #CBD5E1;
        }}
        .kb-ci-pop::after {{
            content: "";
            position: absolute;
            top: -6px;
            left: 23px;
            border: 7px solid transparent;
            border-top: 0;
            border-bottom-color: #FFFFFF;
        }}
        .kb-ci-title {{ font-size: 12px; font-weight: 800; color: #0A2540; margin-bottom: 6px; }}
        .kb-ci-input {{
            width: 100%;
            font-size: 16px;
            font-weight: 700;
            letter-spacing: 0.04em;
            padding: 8px 10px;
            border: 1.5px solid #94A3B8;
            border-radius: 8px;
            outline: none;
            color: #0A2540;
        }}
        .kb-ci-input:focus {{ border-color: #0055A5; box-shadow: 0 0 0 3px rgba(0,85,165,0.15); }}
        .kb-ci-btns {{ display: flex; gap: 6px; margin-top: 8px; }}
        .kb-ci-btn {{
            flex: 1; border: none; border-radius: 8px; padding: 8px 6px; cursor: pointer;
            font-size: 12px; font-weight: 700;
        }}
        .kb-ci-ok {{ background: #0055A5; color: #FFFFFF; }}
        .kb-ci-cancel {{ background: #E2E8F0; color: #334155; }}
        .kb-card {{
            -webkit-touch-callout: none;
            -webkit-user-select: none;
            user-select: none;
        }}
        .kb-col {{
            min-width: 0;
            width: 100%;
            height: auto;
            background: #F1F5F9;
            border: 1px solid #E2E8F0;
            border-radius: 14px;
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
            border-bottom: 2px solid #D6E4F5;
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
            border: 1px solid #E2E8F0;
            border-radius: 11px;
            padding: 7px 8px;
            cursor: grab;
            box-shadow: 0 1px 2px rgba(10,37,64,0.06), 0 2px 6px rgba(10,37,64,0.04);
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
            box-shadow: 0 8px 18px rgba(0,85,165,0.16);
            border-color: #9CC0E8;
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
        <div class="kb-ci-pop" id="kb-ci-pop">
            <div class="kb-ci-title">🧾 Nº da C.I.</div>
            <input class="kb-ci-input" id="kb-ci-input" type="text" inputmode="numeric" autocomplete="off" placeholder="000.000.000">
            <div class="kb-ci-btns">
                <button class="kb-ci-btn kb-ci-ok" id="kb-ci-ok" type="button">✓ Confirmar</button>
                <button class="kb-ci-btn kb-ci-cancel" id="kb-ci-cancel" type="button">Cancelar</button>
            </div>
        </div>
        <div class="kb-saving-toast" id="kb-saving-toast">💾 Salvando alteração...</div>
        <script>
            const STATUS_OPTIONS = {status_options_json};
            const CI_STATUS = {ci_status_json};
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

            function formatarCI(v) {{
                let d = String(v || "").replace(/\\D/g, "").slice(0, 12);
                const partes = [];
                while (d.length > 3) {{ partes.unshift(d.slice(-3)); d = d.slice(0, -3); }}
                if (d) partes.unshift(d);
                return partes.join(".");
            }}

            let ciAlvo = null;
            function fecharBalaoCI() {{
                const pop = document.getElementById("kb-ci-pop");
                if (pop) pop.style.display = "none";
                ciAlvo = null;
            }}
            function abrirBalaoCI(id, status, x, y, atual) {{
                const pop = document.getElementById("kb-ci-pop");
                const inp = document.getElementById("kb-ci-input");
                if (!pop || !inp) return;
                ciAlvo = {{ id: id, status: status }};
                inp.value = formatarCI(atual);
                pop.style.visibility = "hidden";
                pop.style.display = "block";
                const pw = pop.offsetWidth || 238, ph = pop.offsetHeight || 130;
                const winW = window.innerWidth || document.documentElement.clientWidth;
                const winH = window.innerHeight || document.documentElement.clientHeight;
                pop.style.left = Math.max(6, Math.min(x, winW - pw - 6)) + "px";
                pop.style.top = Math.max(6, Math.min(y, winH - ph - 6)) + "px";
                pop.style.visibility = "visible";
                setTimeout(function() {{ inp.focus(); inp.select(); }}, 30);
            }}
            function confirmarBalaoCI() {{
                if (!ciAlvo) return;
                const inp = document.getElementById("kb-ci-input");
                const alvo = ciAlvo;
                fecharBalaoCI();
                showSavingToast();
                sendToStreamlit({{
                    action: "change_status",
                    id: alvo.id,
                    status: alvo.status,
                    ci: formatarCI(inp ? inp.value : ""),
                    ts: Date.now()
                }});
            }}
            (function() {{
                const inp = document.getElementById("kb-ci-input");
                const ok = document.getElementById("kb-ci-ok");
                const cancel = document.getElementById("kb-ci-cancel");
                const pop = document.getElementById("kb-ci-pop");
                if (!inp) return;
                inp.addEventListener("input", function() {{ inp.value = formatarCI(inp.value); }});
                inp.addEventListener("keydown", function(e) {{
                    if (e.key === "Enter") {{ e.preventDefault(); confirmarBalaoCI(); }}
                    else if (e.key === "Escape") {{ e.preventDefault(); fecharBalaoCI(); }}
                }});
                ok.addEventListener("click", function(e) {{ e.stopPropagation(); confirmarBalaoCI(); }});
                cancel.addEventListener("click", function(e) {{ e.stopPropagation(); fecharBalaoCI(); }});
                pop.addEventListener("click", function(e) {{ e.stopPropagation(); }});
                document.addEventListener("click", function(e) {{
                    if (ciAlvo && !pop.contains(e.target)) fecharBalaoCI();
                }});
            }})();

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
                        if (CI_STATUS && opt.status === CI_STATUS) {{
                            // C.I. Lançada: abre o balão para digitar o número da C.I. (o status só muda ao confirmar)
                            const px = parseInt(menu.style.left) || 10;
                            const py = (parseInt(menu.style.top) || 10) + 8;
                            hideContextMenu();
                            abrirBalaoCI(id, opt.status, px, py, cardEl ? (cardEl.getAttribute("data-ci") || "") : "");
                            return;
                        }}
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

            // Celular/tablet: tocar e segurar o cartão abre o menu "Alterar Status"
            // (no computador continua o botão direito; arrastar continua funcionando no computador).
            (function() {{
                let timer = null, startX = 0, startY = 0, disparou = false;
                function cancelar() {{ if (timer) {{ clearTimeout(timer); timer = null; }} }}
                document.addEventListener("touchstart", function(ev) {{
                    const card = ev.target.closest ? ev.target.closest(".kb-card") : null;
                    if (!card || !ev.touches || ev.touches.length !== 1) return;
                    disparou = false;
                    startX = ev.touches[0].clientX;
                    startY = ev.touches[0].clientY;
                    cancelar();
                    timer = setTimeout(function() {{
                        disparou = true;
                        handleCardContextMenu({{
                            preventDefault: function() {{}}, stopPropagation: function() {{}},
                            currentTarget: card, clientX: startX, clientY: startY
                        }}, card.getAttribute("data-id"));
                    }}, 550);
                }}, {{ passive: true }});
                document.addEventListener("touchmove", function(ev) {{
                    if (!timer || !ev.touches || !ev.touches.length) return;
                    if (Math.abs(ev.touches[0].clientX - startX) > 10 || Math.abs(ev.touches[0].clientY - startY) > 10) cancelar();
                }}, {{ passive: true }});
                document.addEventListener("touchend", function(ev) {{
                    cancelar();
                    if (disparou) {{ ev.preventDefault(); disparou = false; }}  // evita o "clique" que fecharia o menu
                }}, {{ passive: false }});
                document.addEventListener("touchcancel", cancelar, {{ passive: true }});
            }})();
        </script>
    </body>
    </html>
    """
    components.html(html_board, height=altura_iframe, scrolling=False)
