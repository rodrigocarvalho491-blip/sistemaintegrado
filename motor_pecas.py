"""Motor da lista de peças: lê o catálogo da ficha, entende o texto e gera as saídas.

Regra principal (rede de gás): nunca trocar bitola nem material em silêncio.
Status de cada item: ok | conferir (algo foi assumido) | escolher | fora (não está no catálogo).
"""
import io
import re
import unicodedata
from collections import Counter
from copy import copy

import openpyxl
from openpyxl.styles import Alignment, Font

# ---------------------------------------------------------------- equivalência (tabela da empresa)
# (multicamada mm, aço polegada, cobre mm) - editar aqui se a tabela mudar
EQUIVALENCIA = [("16", '3/8"', "15"), ("20", '1/2"', "22"), ("26", '3/4"', "28"), ("32", '1"', "35"),
                ("40", '1 1/4"', "42"), ("50", '1 1/2"', "54"), ("63", '2"', "66")]
COLUNA = {"multi": 0, "aco": 1, "rosca": 1, "cobre": 2}
NOME_REDE = {"multi": "multicamada", "aco": "aço", "cobre": "cobre"}
TUBULACAO = {"tubo", "cotovelo", "te", "luva", "conector", "suporte"}
# famílias em que a bitola da rede pode completar um pedido sem medida
COMPLETAVEIS = TUBULACAO | {"niple", "uniao", "caps", "plug", "valvula", "registro", "curva", "filtro", "meia luva"}


def converter(medida, material):
    """Leva uma medida de qualquer coluna da tabela para a coluna do material."""
    destino = COLUNA[material]
    for linha in EQUIVALENCIA:
        if medida == linha[destino]:
            return medida
    for linha in EQUIVALENCIA:
        if medida in linha:
            return linha[destino]
    return medida


def nome_da_rede(rede):
    multi, aco, cobre = next(l for l in EQUIVALENCIA if l[0] == rede["bitola"])
    atual = {"multi": f"{multi} mm", "aco": aco, "cobre": f"{cobre} mm"}[rede["material"]]
    return (f"{NOME_REDE[rede['material']]} {atual} (equivale a: multi {multi} mm = aço {aco} = cobre {cobre} mm)")


# ---------------------------------------------------------------- normalização
MM = {"15", "16", "20", "22", "25", "26", "28", "32", "35", "40", "42", "50", "54", "63", "66", "79", "110"}

NUMEROS = {
    "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7,
    "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13, "quatorze": 14, "catorze": 14,
    "quinze": 15, "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19, "vinte": 20,
    "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60, "setenta": 70, "oitenta": 80,
    "noventa": 90, "cem": 100,
}

SINONIMOS = [
    (r"\bjoelhos?\b", "cotovelo"), (r"\btampa(o|oes)\b|\bcaps?\b", "caps"), (r"\bbujao\b|\bbujoes\b", "plug"),
    (r"\bmulti ?camadas?\b|\bpex\b|\bmult\b|\bmulti(?=\d)", "multi "), (r"\bpolietileno\b|\beletro ?sold\w*\b|\bef\b|\bpe ?100\b", "pead"),
    (r"\bbronze\b", "cobre"), (r"\bred\b", "reducao"), (r"\bvalv?\b|\bval\b", "valvula"),
    (r"\besf\b|\besfera\b", "esferica"), (r"\bpig ?tail\b", "pigtail"), (r"\bt\b|\btee\b", "te"),
    (r"\bflexiveis\b|\bflex\b", "flexivel"), (r"\bpolegadas?\b|\bpol\b", '"'),
]


def sem_acento(t):
    return "".join(c for c in unicodedata.normalize("NFD", t) if not unicodedata.combining(c))


def normalizar(t):
    t = t.lower().replace("½", " 1/2").replace("¾", " 3/4").replace("¼", " 1/4")
    t = sem_acento(t.replace("º", "°")).replace("''", '"').replace("”", '"').replace("“", '"')
    t = re.sub(r"\b(um|uma) e (meia|meio)\b", "1 1/2", t)
    t = re.sub(r"\b(um|uma) e (um )?quarto\b", "1 1/4", t)
    t = re.sub(r"\btres quartos?\b", "3/4", t)
    t = re.sub(r"\b(um )?quarto\b", "1/4", t)
    t = re.sub(r"\bmei[ao]\b(?! luva)", "1/2", t)
    for padrao, novo in SINONIMOS:
        t = re.sub(padrao, novo, t)
    # "vinte e cinco" -> 25
    t = re.sub(r"\b(vinte|trinta|quarenta|cinquenta|sessenta|setenta|oitenta|noventa) e (\w+)\b",
               lambda m: str(NUMEROS[m[1]] + NUMEROS[m[2]]) if NUMEROS.get(m[2], 99) < 10 else m[0], t)
    t = re.sub(r"\b(" + "|".join(NUMEROS) + r")\b", lambda m: str(NUMEROS[m[1]]), t)
    t = re.sub(r"\b([1-9])\.(1/[248]|3/[48])", r"\1 \2", t)      # 1.1/2 -> 1 1/2
    t = re.sub(r"\b11/([24])\b", r"1 1/\1", t)                    # 11/2 -> 1 1/2
    t = re.sub(r"\b1[.,]5\b", "1 1/2", t)
    t = re.sub(r"(?<=\d)\s*x\s*(?=\d)|(?<=\")\s*x\s*(?=\d)|(?<=mm)\s*x\s*(?=\d)", " x ", t)
    return " ".join(t.split())


# ---------------------------------------------------------------- atributos
FAMILIAS = ["meia luva", "adaptador", "suporte", "chumbador", "kit", "bucha", "caps", "conector", "cotovelo",
            "curva", "filtro", "flexivel", "luva", "manometro", "medidor", "niple", "pigtail", "plug", "porca",
            "reducao", "registro", "regulador", "tubo", "uniao", "valvula", "te"]

MEDIDA = re.compile(r"(?<![\w/.,])(\d+ \d/\d|\d/\d|\d+(?:[.,]\d+)?)(?![\d/]|[.,]\d)")


def familia(t):
    achados = [(m.start(), f) for f in FAMILIAS if (m := re.search(rf"\b{f}(s|es)?\b", t))]
    return min(achados)[1] if achados else None


def material(t, fam):
    for nome, padrao in (("multi", r"\bmulti\b"), ("pead", r"\bpead\b"), ("cobre", r"\bcobre\b"),
                         ("aco", r"\baco\b|\bsch\b|\bsolda\b|\bcarbono\b")):
        if re.search(padrao, t):
            return nome
    if re.search(r"\bnpt\b|\bgalvanizado\b|\bferro\b|\blibras\b|\blbs\b|\brosca\b", t) and fam in {
            "cotovelo", "te", "luva", "uniao", "caps", "niple", "plug", "bucha"}:
        return "rosca"
    return None


def extrair_medidas(t):
    """Devolve (medidas, texto sem os números que não são bitola)."""
    t = re.sub(r"\b\d+(?:[.,]\d+)?\s*(libras|lbs|wog|psig|psi|kg/h|kg|graus?)(?![a-z])|\d+\s*°|\bsch ?40\b|\bpn ?40\b|"
               r"\brolo \d+ ?m\b|\b\d+ tubos?\b|\b\d{5}(/\d+)?\b|\bg ?\d+(,\d+)?\b|\bp ?13\b", " ", t)
    t = re.sub(r"\b(16|20) x 2\b|\b(26|32) x 3\b(?!/)", lambda m: m[1] or m[2], t)  # parede do tubo multi
    medidas = []
    for m in MEDIDA.finditer(t):
        v = m[1]
        medidas.append(v if v in MM else v + '"')
    return medidas, MEDIDA.sub(" ", t)


def carregar_catalogo(caminho):
    ws = openpyxl.load_workbook(caminho).active
    catalogo = []
    for linha in range(1, ws.max_row + 1):
        for col_cod, col_qtd in ((2, 1), (6, 5)):
            cod = str(ws.cell(linha, col_cod).value or "").strip()
            if not cod.startswith("PI"):
                continue
            desc = " ".join(str(ws.cell(linha, col_cod + 1).value or "").split())
            n = normalizar(desc)
            fam = familia(n)
            mat = material(n, fam)
            if fam == "tubo" and "aco carbono" in n:
                mat = "aco"
            if mat is None and fam in {"cotovelo", "te", "luva", "uniao", "caps", "niple", "plug", "bucha"}:
                mat = "rosca"
            catalogo.append({"code": cod, "desc": desc, "row": linha, "col_qty": col_qtd, "norm": n,
                             "familia": fam, "material": mat, "medidas": extrair_medidas(n)[0]})
    return catalogo


# ---------------------------------------------------------------- busca
IGNORAR = {"de", "da", "do", "para", "p", "pra", "com", "c", "em", "o", "a", "x", "mm", "m", "e", "tipo", "gas",
           "rede", "rosca", "multi", "cobre", "pead", "aco", "npt", "libras", "lbs", "vazao", "peca", "pecas",
           "tubo", "tubos", "bsp", "por", "mm", "preto", "graus", "grau", "carbono", "galvanizado", "ferro", "central"}


def _padrao(item, pedido):
    """Peso do item 'de linha' quando o técnico não disse o tipo (nunca decide bitola)."""
    n = item["norm"]
    pontos = 0
    if item["material"] == "rosca":
        pontos += 4
    if item["material"] == "multi":
        pontos += 3
    if "niple duplo" in n or "monobloco de 600 wog" in n or "150 libras" in n or "150 lbs" in n:
        pontos += 3
    if "suporte" in n and re.search(r"\bsimples\b", n):
        pontos += 3
    for extra in ("admissao", "latao", "borboleta", "pool", "reducao", "solda", "sae"):
        if extra in n and extra not in pedido:
            pontos -= 3
    return pontos


def buscar(pedido, catalogo, medidas_rede=None, mat_rede=None):
    """Devolve (status, item_ou_None, opções, aviso)."""
    t = normalizar(pedido)
    cod = re.search(r"\bpi ?(\d{4,5})\b", t)
    if cod:
        achado = [i for i in catalogo if i["code"] == "PI" + cod[1]]
        return ("ok", achado[0], achado, "") if achado else ("fora", None, [], "Código não existe na ficha.")

    fam = familia(t)
    if not fam:
        return "fora", None, [], "Não reconheci o tipo de peça."
    cands = [i for i in catalogo if i["familia"] == fam]
    if fam == "registro" and not re.search(r"alianca|angular", t):
        cands += [i for i in catalogo if "esferica" in i["norm"]]
    if not cands:
        return "fora", None, [], "Não há essa peça na ficha."

    medidas = extrair_medidas(t)[0] if medidas_rede is None else list(medidas_rede)
    mat = mat_rede or material(t, fam)
    avisos = []
    if mat == "rosca":
        cands = [i for i in cands if i["material"] in ("rosca", None)]
    elif mat:
        cands = [i for i in cands if i["material"] == mat]
    elif medidas and fam in {"cotovelo", "te", "luva", "tubo", "conector"}:
        mm = [m for m in medidas if m in MM]
        if mm:  # medida em mm: nunca é peça só de polegada
            cands = [i for i in cands if set(mm) <= set(i["medidas"])]

    graus = re.search(r"\b(45|90)\s*(°|graus?)|\bpead\b.*\b(45|90)\b", t)
    if graus and fam == "cotovelo":
        g = graus[1] or graus[3]
        if g == "45":
            cands = [i for i in cands if "45°" in i["norm"]]
        else:
            cands = [i for i in cands if "45°" not in i["norm"]]
        if graus[3]:
            medidas = [m for m in medidas if m != g + '"']

    # palavras que diferenciam (cor, modelo, 'retenção', 'fêmea', 'porca'...)
    palavras = [p for p in re.findall(r"[a-z0-9/]+", t) if p not in IGNORAR and familia(p) != fam
                and not re.fullmatch(r"\d{1,4}(mm|m)?|\d/\d", p)]
    modelos = re.findall(r"\bg ?\d+(?:,\d+)?\b|\b\d+ ?kg|\b\d+ tubos\b", t)
    for p in modelos + palavras:
        rx = re.compile(rf"(?<![a-z0-9,]){re.escape(p.replace(' ', '')).replace('kg', ' ?kg')}(?![0-9,])")
        if p.endswith("tubos"):
            rx = re.compile(rf"\b{p}\b")
        filtrados = [i for i in cands if rx.search(i["norm"].replace("g ", "g") if p.startswith("g") else i["norm"])]
        if filtrados:
            cands = filtrados
        else:
            avisos.append(f"não achei '{p}' nas opções")

    if medidas:
        quer = Counter(medidas)
        exatos = [i for i in cands if Counter(i["medidas"]) == quer]
        if not exatos:  # "te 20" = 20x20x20 ; "1/2 x 1/2" = 1/2
            exatos = [i for i in cands if set(i["medidas"]) == set(quer)]
        parciais = [i for i in cands if not (quer - Counter(i["medidas"]))]
        if exatos:
            cands = exatos
        elif parciais:
            return "escolher", None, parciais, "Falta uma medida. Escolha a correta."
        else:
            return "fora", None, cands, f"Não há {fam} nessa medida ({' x '.join(medidas)}) na ficha."

    if not cands:
        return "fora", None, [], "Não há essa combinação na ficha."
    if len(cands) == 1:
        status = "conferir" if avisos else "ok"
        return status, cands[0], cands, "; ".join(avisos)

    # vários: só assume o "de linha" se a bitola foi informada e as opções têm a mesma bitola
    mesma_bitola = len({tuple(sorted(i["medidas"])) for i in cands}) == 1
    if medidas and mesma_bitola:
        ordenados = sorted(cands, key=lambda i: _padrao(i, t), reverse=True)
        if _padrao(ordenados[0], t) > _padrao(ordenados[1], t):
            avisos.insert(0, "assumi o modelo mais usado")
            return "conferir", ordenados[0], ordenados, "; ".join(avisos)
    return "escolher", None, cands, "Há mais de uma opção. Escolha a correta."


# ---------------------------------------------------------------- texto -> itens
UNID = r"(metros?|mts?|m|unidades?|unid|und|un|pecas?|pcs?|pc|x)"


def separar_linhas(texto):
    partes = re.split(r"[\n;]|,(?!\d)|(?<!\d),|\bvirgula\b|\bvírgula\b|\bmais\b|\bdepois\b", texto)
    return [p.strip(" -•*\t.") for p in partes if p.strip(" -•*\t.,")]


def separar_quantidade(linha):
    """'25m tubo' -> (25, 'm', 'tubo'). Sem número = 1 un."""
    t = normalizar(linha)
    m = re.match(rf"^(\d+(?:[.,]\d+)?)(?![\d/\"])(?! \d/\d)\s*(?:{UNID}(?![a-z]))?\s*(?:de |- )?(.*)$", t)
    if not (m and m[3]):
        m2 = re.match(rf"^(.*?)[\s:-]+(\d+(?:[.,]\d+)?)\s*{UNID}$", t)
        if not m2:
            return 1, "un", t
        m = (None, m2[2], m2[3], m2[1])
    unid = "m" if (m[2] or "").startswith("m") else "un"
    q = float(m[1].replace(",", "."))
    return (int(q) if q == int(q) else q), unid, m[3].strip()


ROSQUEADA = r"\b(femea|macho|porca|rosca)\b"


def completar(pedido, catalogo, rede):
    """Aplica a rede em uso. Devolve (medidas, material, notas, houve_suposição)."""
    t = normalizar(pedido)
    fam = familia(t)
    medidas = extrair_medidas(t)[0]
    dito = material(t, fam)
    if not fam or re.search(r"\bpi ?\d{4}", t) or dito == "pead":
        return None, None, [], False

    mm = [m for m in medidas if m in MM]
    mat = dito
    if not mat and rede:  # herda o material, a não ser que a medida aponte outra coisa
        coluna = COLUNA[rede["material"]]
        if not medidas or (mm and all(converter(m, rede["material"]) == m for m in mm)
                           and coluna != 1):
            mat = rede["material"]
    if not mat and any(m in ("22", "28") for m in mm) and re.search(r"\bmulti\b", t):
        mat = "multi"
    if not mat:
        return None, None, [], False

    # a peça existe nesse material? registro, niple etc. são rosqueados (polegada)
    if not any(i["familia"] == fam and i["material"] == mat for i in catalogo):
        mat = "rosca"
    notas, suposto = [], False
    rosqueada = fam == "conector" or (mat in ("multi", "cobre") and re.search(ROSQUEADA, t))
    novas = list(medidas)

    if mat in ("multi", "cobre"):
        if mm:
            novas = [converter(m, mat) if m in MM else m for m in medidas]
        elif medidas and not rosqueada:  # "cotovelo multi 1/2" -> 20
            novas = [converter(m, mat) for m in medidas]
        if novas != medidas:
            notas.append(f"{' x '.join(medidas)} = {' x '.join(novas)} pela equivalência")
            suposto = True
    elif mm:  # "tubo aço 20" -> 1/2"
        novas = [converter(m, mat) for m in medidas]
        notas.append(f"{' x '.join(medidas)} = {' x '.join(novas)} pela equivalência")
        suposto = True

    completar_tubo = not any(m in MM for m in novas) if mat in ("multi", "cobre") else not novas
    if rede and completar_tubo and fam in COMPLETAVEIS and not (fam == "luva" and "reducao" in t):
        bitola = converter(rede["bitola"], mat)
        novas = [bitola] + novas
        notas.append(f"bitola da rede: {bitola}")
    if rosqueada and len(novas) == 1 and novas[0] in MM:
        rosca = converter(novas[0], "rosca")
        novas.append(rosca)
        notas.append(f"rosca {rosca} pela equivalência")
        suposto = True
    return novas, mat, notas, suposto


def definir_rede(pedido, rede):
    """Atualiza a rede quando o texto a define. Depois de definida, só 'tubo' ou 'rede ...' trocam."""
    t = normalizar(pedido)
    fam = familia(t)
    cabecalho = bool(re.match(r"^rede\b", t))
    if not (cabecalho or fam in TUBULACAO) or (rede and not (cabecalho or fam == "tubo")):
        return
    medidas = extrair_medidas(t)[0]
    mm = [m for m in medidas if m in MM]
    mat = material(t, fam)
    if not mat and mm and mm[0] in {l[0] for l in EQUIVALENCIA}:
        mat = "multi"
    if mat not in NOME_REDE:
        return
    base = mm if mat != "aco" else (mm or medidas)
    if not base and mat != "aco" and not re.search(ROSQUEADA, t):
        base = medidas
    if len(set(base)) != 1:
        return
    bitola = converter(base[0], "multi")
    if bitola in {l[0] for l in EQUIVALENCIA}:
        rede.update(material=mat, bitola=bitola)


def interpretar(texto, catalogo, rede=None):
    """'rede' é um dict que guarda material e bitola entre um pedido e outro."""
    rede = {} if rede is None else rede
    linhas = separar_linhas(texto)
    if not rede:  # peça citada antes do tubo também usa a rede do texto
        for linha in linhas:
            definir_rede(separar_quantidade(linha)[2], rede)
            if rede:
                break
    itens = []
    for linha in linhas:
        qtd, unid, pedido = separar_quantidade(linha)
        definir_rede(pedido, rede)
        if re.match(r"^rede\b", normalizar(pedido)):
            continue
        medidas, mat, notas, suposto = completar(pedido, catalogo, rede)
        status, item, opcoes, aviso = buscar(pedido, catalogo, medidas, mat)
        if notas:
            aviso = "; ".join(notas + ([aviso] if aviso else []))
            if suposto and item:
                status = "conferir"
                # mantém à mão as alternativas sem a suposição
                opcoes = opcoes + [o for o in buscar(pedido, catalogo)[2] if o not in opcoes]
        if item and item["familia"] == "tubo" and unid == "un":
            status, aviso = "conferir", "tubo sem 'm': são metros, barras ou rolos?"
        itens.append({"qtd": qtd, "unid": unid, "pedido": linha, "status": status,
                      "code": item["code"] if item else None, "opcoes": [o["code"] for o in opcoes], "aviso": aviso})
    return itens


# ---------------------------------------------------------------- saídas
def fmt_qtd(qtd, unid):
    n = int(qtd) if float(qtd) == int(qtd) else str(round(float(qtd), 2)).replace(".", ",")
    return f"{n}m" if unid == "m" else n


def consolidar(itens):
    """Soma peças repetidas. Itens sem código continuam separados (nada some)."""
    soma = {}
    for i, it in enumerate(itens):
        chave = (it["code"] or f"fora{i}", it["unid"])
        if chave in soma:
            soma[chave]["qtd"] += it["qtd"]
        else:
            soma[chave] = dict(it)
    return list(soma.values())


def descricao_livre(pedido):
    """Texto de um item fora do catálogo, sem repetir a quantidade."""
    return re.sub(rf"^\s*\d+(?:[.,]\d+)?\s+(?:{UNID}\s+)?(?:de\s+)?(?!\d/\d)", "", pedido, flags=re.I) or pedido


def gerar_texto(itens, catalogo, dados=None):
    por_cod = {i["code"]: i for i in catalogo}
    dados = dados or {}
    linhas = [f"{rotulo}: {dados[k]}" for k, rotulo in (("cliente", "Cliente"), ("cod_cliente", "Cód. Cliente"),
              ("os", "OS"), ("endereco", "Endereço"), ("data", "Data")) if dados.get(k)]
    if linhas:
        linhas.append("")
    for it in consolidar(itens):
        if it["code"]:
            linhas.append(f"{fmt_qtd(it['qtd'], it['unid'])} - {it['code']} - {por_cod[it['code']]['desc']}")
        else:
            linhas.append(f"{fmt_qtd(it['qtd'], it['unid'])} - OUTROS - {descricao_livre(it['pedido'])}")
    return "\n".join(linhas)


def gerar_excel(itens, catalogo, modelo, dados=None):
    """Preenche a ficha em branco e devolve os bytes do .xlsx."""
    dados = dados or {}
    wb = openpyxl.load_workbook(modelo)
    ws = wb.active
    fonte = Font(name="Calibri", size=18, bold=True)
    for celula, chave, rotulo in (("A4", "data", " Data: "), ("C4", "cliente", "Cliente: "), ("E4", "os", "OS: "),
                                  ("G4", "cod_cliente", "Cód. Cliente: "), ("A5", "endereco", " Endereço: ")):
        if dados.get(chave):
            ws[celula] = rotulo + str(dados[chave])
            ws[celula].font = fonte

    por_cod = {i["code"]: i for i in catalogo}
    extras = []
    por_celula = {}
    for it in consolidar(itens):
        if not it["code"]:
            extras.append((fmt_qtd(it["qtd"], it["unid"]), descricao_livre(it["pedido"])))
            continue
        p = por_cod[it["code"]]
        por_celula.setdefault((p["row"], p["col_qty"]), []).append(fmt_qtd(it["qtd"], it["unid"]))
    for (linha, coluna), valores in por_celula.items():
        c = ws.cell(linha, coluna, valores[0] if len(valores) == 1 else " + ".join(map(str, valores)))
        al = copy(c.alignment)
        c.alignment = Alignment(horizontal="center", vertical=al.vertical or "center", shrink_to_fit=True)

    if extras:  # itens fora do catálogo vão para o fim da ficha, sem se perder
        ini = ws.max_row + 2
        ws.cell(ini, 1, "OUTROS ITENS (fora do catálogo)").font = Font(name="Calibri", size=14, bold=True)
        for n, (qtd, desc) in enumerate(extras, 1):
            ws.cell(ini + n, 1, qtd).alignment = Alignment(horizontal="center")
            ws.cell(ini + n, 3, desc)
        ws.print_area = f"A1:G{ini + len(extras)}"

    saida = io.BytesIO()
    wb.save(saida)
    return saida.getvalue()
