"""Motor de regras da Segmentação de Mercado (determinístico, custo zero, sem IA).

Fluxo:  CNPJ14 (estabelecimento) -> evidências (natureza, CNAE principal/secundário, razão social)
        -> pontuação por estabelecimento -> consolidação ponderada por emplacamentos na RAIZ
        -> + evidências de raiz (CRM como indício, vendedor da matriz) -> segmento, confiança, origem, motivo.
Regras de decisão (explícitas e versionadas em REGRA_VERSAO):
  ALTA   : top>=5 e margem>=2 e nenhum outro segmento com evidência >=2; ou top>=4 com >=2 fontes distintas (idem)
  MEDIA  : top>=3 e margem>=2 (teto Média: outro segmento com evidência >=2, divergência entre filiais, consórcio)
  senão  : NAO IDENTIFICADO (com motivo e, se houver, sugestão para a fila de revisão)
Estatais (natureza 2011/2038) = Órgãos públicos. Transportadora genérica NUNCA vira Carga geral automaticamente.
O CRM é só indício (nunca verdade). Correção manual não passa por aqui: vence o automático no banco.
Validado em 2026-12-03 contra o gabarito manual do usuário (ver tests/test_segmentacao_motor.py).
"""
from __future__ import annotations

import collections
import re
import unicodedata

REGRA_VERSAO = "2026.12.03-v1.2"

from .catalogo import INTERMEDIARIOS as _INTERM, NAO_IDENTIFICADO as NI

REV, CONC = "Revendas de caminhões", "Concessionárias"
REVCONC = "__REVENDA_CONC__"
INTERMEDIARIOS = set(_INTERM)


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().upper()
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9]+", " ", s)).strip()


def fmt_cnae(c):
    c = str(c or "").zfill(7)
    return f"{c[:4]}-{c[4]}/{c[5:]}"


# ------------------------------------------------------------------ tabela CNAE -> segmento (AUDITADA no IBGE/CONCLA)
# prefixo de dígitos do CNAE (4 a 7) -> (segmento, peso). O prefixo mais longo vence.
CNAE_V1 = {
    # Construção civil
    "42": ("Construção civil", 3), "43": ("Construção civil", 3), "4120": ("Construção civil", 3),
    "4110": ("Construção civil", 1), "7112": ("Construção civil", 1), "2330305": ("Construção civil", 3), "233": ("Construção civil", 1),
    # Mineração (06 e 0910 = petróleo e gás: fora)
    "05": ("Mineração", 3), "07": ("Mineração", 3), "08": ("Mineração", 3), "099": ("Mineração", 3), "2391": ("Mineração", 2),
    # Canavieiro (álcool 1931 também sai de mandioca/madeira: evidência fraca)
    "0113": ("Canavieiro", 4), "1071": ("Canavieiro", 4), "1072401": ("Canavieiro", 4), "1931": ("Canavieiro", 2),
    # Combustíveis (4930-2/03 = produtos perigosos em geral: só apoio)
    "4681801": ("Combustíveis", 3), "4681802": ("Combustíveis", 4), "4681803": ("Combustíveis", 3), "4681804": ("Combustíveis", 1),
    "4681805": ("Combustíveis", 1), "4682": ("Combustíveis", 3), "4731": ("Combustíveis", 3), "4732": ("Combustíveis", 1),
    "1921": ("Combustíveis", 2), "1932": ("Combustíveis", 2), "3520402": ("Combustíveis", 1), "4930203": ("Combustíveis", 1),
    # Locadoras (7711 = só automóveis; caminhões estão em 7719-5/99)
    "7719599": ("Locadoras", 3), "7711": ("Locadoras", 2), "7732201": ("Locadoras", 1), "7739001": ("Locadoras", 1),
    "7739099": ("Locadoras", 1), "4923002": ("Locadoras", 1),
    # Implementadoras (só 2930-1/01 é para caminhões)
    "2930101": ("Implementadoras", 4), "2930103": ("Implementadoras", 1), "4511105": ("Implementadoras", 1),
    # Revenda / concessionária (separadas depois pelo vendedor da matriz)
    "4511104": (REVCONC, 3), "4511101": (REVCONC, 2), "4511102": (REVCONC, 2), "4511103": (REVCONC, 2),
    "4511106": (REVCONC, 1), "4512902": (REVCONC, 1),
    # Grãos e insumos agrícolas
    "0111": ("Grãos e insumos agrícolas", 3), "0115": ("Grãos e insumos agrícolas", 3), "0116": ("Grãos e insumos agrícolas", 3),
    "0119905": ("Grãos e insumos agrícolas", 2), "1061": ("Grãos e insumos agrícolas", 3), "1066": ("Grãos e insumos agrícolas", 2),
    "4683": ("Grãos e insumos agrícolas", 3), "4623106": ("Grãos e insumos agrícolas", 3), "4623108": ("Grãos e insumos agrícolas", 2),
    "4623109": ("Grãos e insumos agrícolas", 2), "4623199": ("Grãos e insumos agrícolas", 2), "0161": ("Grãos e insumos agrícolas", 2),
    "0163": ("Grãos e insumos agrícolas", 2), "5211701": ("Grãos e insumos agrícolas", 1), "5211799": ("Grãos e insumos agrícolas", 1),
    # Florestal e madeira
    "0210": ("Florestal e madeira", 3), "0220901": ("Florestal e madeira", 3), "0220902": ("Florestal e madeira", 3), "0230": ("Florestal e madeira", 3),
    "1610203": ("Florestal e madeira", 3), "1610204": ("Florestal e madeira", 3), "1610205": ("Florestal e madeira", 3),
    "1710": ("Florestal e madeira", 2), "1621": ("Florestal e madeira", 1),
    # Coleta de resíduos e saneamento
    "3811": ("Coleta de resíduos e saneamento", 3), "3812": ("Coleta de resíduos e saneamento", 3), "3821": ("Coleta de resíduos e saneamento", 3),
    "3822": ("Coleta de resíduos e saneamento", 3), "3900": ("Coleta de resíduos e saneamento", 3), "3600601": ("Coleta de resíduos e saneamento", 3),
    "3600602": ("Coleta de resíduos e saneamento", 3), "3701": ("Coleta de resíduos e saneamento", 3), "3702": ("Coleta de resíduos e saneamento", 3),
    "383": ("Coleta de resíduos e saneamento", 2),
    # Distribuição urbana (4930-2/01 municipal é carga GERAL: não entra)
    "5320": ("Distribuição urbana", 3), "4635": ("Distribuição urbana", 2), "4639701": ("Distribuição urbana", 2),
    "4637": ("Distribuição urbana", 1), "1122": ("Distribuição urbana", 1), "4633801": ("Distribuição urbana", 2),
    "4711": ("Distribuição urbana", 1), "4712": ("Distribuição urbana", 1), "1091": ("Distribuição urbana", 1),
    # Carga frigorificada (não existe CNAE de transporte refrigerado: só indústria/atacado de carnes e afins)
    "1011": ("Carga frigorificada", 2), "1012": ("Carga frigorificada", 2), "1013": ("Carga frigorificada", 2),
    "1020": ("Carga frigorificada", 2), "4634": ("Carga frigorificada", 2), "1052": ("Carga frigorificada", 1),
    # Transporte de animais (não existe CNAE de transporte de animais vivos)
    "4623101": ("Transporte de animais", 2), "0151": ("Transporte de animais", 1), "0155": ("Transporte de animais", 1),
    # Órgãos públicos (administração pública)
    "84": ("Órgãos públicos", 3),
}
# Cargas especiais e indivisíveis: não há CNAE equivalente (só razão social / correção manual).
GENERICO = ("4930201", "4930202", "5250804", "5211", "5212", "5229", "4930204")   # transportadora genérica
PERIGOSOS = ("4930203",)
NAO_INFORMATIVO = ("82", "70", "68", "66", "69")                            # serviços administrativos, holdings...


def regra_cnae(cnae):
    c = str(cnae or "").zfill(7)
    for n in range(7, 1, -1):
        if c[:n] in CNAE_V1:
            return CNAE_V1[c[:n]]
    return None


# ------------------------------------------------------------------ razão social (peso 2 = palavra explícita de atividade)
NOME_V1 = [
    (r"\bLOCADORA\b|\bLOCACOES\b|\bLOCACAO\b", "Locadoras", 2),
    (r"\bFROTAS?\b", "Locadoras", 1),
    (r"\bIMPLEMENTOS?\b|\bCARROCERIAS?\b|\bSEMI ?REBOQUES?\b|\bREBOQUES?\b", "Implementadoras", 2),
    (r"\bCONCESSIONARIA\b|CAMINHOES E ONIBUS|COMERCIO DE CAMINHOES|COMERCIO DE VEICULOS|\bREVENDA\b|VEICULOS PESADOS|DISTRIBUIDORA DE MAQUINAS", REVCONC, 2),
    (r"COMBUSTIVE(L|IS)|PETROLEO|\bGLP\b|GAS LIQUEFEITO|\bGNL\b|\bGNV\b|GAS NATURAL|\bPOSTOS?\b|BIOCOMBUSTIVE", "Combustíveis", 2),
    (r"\bUSINA\b|SUCRO|ACUCAR|CANAVIEIR|\bCANA DE\b", "Canavieiro", 2),
    (r"MINERACAO|MINERADORA|\bMINERAIS\b|PEDREIRA|\bBRITA\b|CALCARIO|\bAREIA\b|CASCALHO|\bSAIBRO\b", "Mineração", 2),
    (r"CONSTRUTORA|CONSTRUCOES|ENGENHARIA|TERRAPL[AE]NAGEM|PAVIMENTA|CONCRETO|ASFALT|EMPREITEIRA", "Construção civil", 2),
    (r"PREFEITURA|MUNICIPIO DE|\bSECRETARIA\b|CAMARA MUNICIPAL|GOVERNO DO ESTADO|FUNDO MUNICIPAL|CONSORCIO PUBLICO", "Órgãos públicos", 2),
    (r"FRIGORIFIC|\bFRIGO\w*|REFRIGERAD\w*|\bCARNES?\b|PESCADOS?|LATICINIOS", "Carga frigorificada", 2),
    (r"BOIADEIR|\bGADO\b|ANIMAIS VIVOS", "Transporte de animais", 2),
    (r"\bGRAOS\b|CEREAIS|SEMENTES|FERTILIZANTES|DEFENSIVOS|\bSOJA\b", "Grãos e insumos agrícolas", 2),
    (r"\bAGRO\w*|AGRICOLA|AGROPECUARI", "Grãos e insumos agrícolas", 1),
    (r"MADEIR|FLORESTAL|CELULOSE|SERRARIA|\bCARVAO\b|EUCALIPT|REFLORESTAMENTO", "Florestal e madeira", 2),
    (r"\bCOLETA\b|RESIDUOS|\bLIXO\b|ENTULHO|SANEAMENTO|LIMPEZA URBANA|\bLIMP\w*|RECICLAGEM|ESGOTO", "Coleta de resíduos e saneamento", 2),
    (r"INDIVISIV|EXCEPCIONA|CARGAS? ESPECIAIS|CARGAS? PESADAS|\bPRANCHA\b|\bMUNCK\b|ICAMENTO|\bGUINDASTES?\b", "Cargas especiais e indivisíveis", 2),
    (r"\bDISTRIBUIDORA\b|\bDISTRIBUICAO\b|\bENTREGAS?\b|\bEXPRESS\b|\bBEBIDAS?\b|REFRESCOS|REFRIGERANTES?|CERVEJ", "Distribuição urbana", 1),
]
NOME_RX = [(re.compile(p), s, w) for p, s, w in NOME_V1]

# ------------------------------------------------------------------ CRM (INDÍCIO, nunca verdade): rótulo -> (segmento, peso)
CRM_V1 = {
    "MINERAÇÃO": ("Mineração", 2), "AREIEIRO": ("Mineração", 2), "CONSTRUÇÃO": ("Construção civil", 2), "CONCRETEIRA": ("Construção civil", 2),
    "POSTO DE COMBUSTÍVEL": ("Combustíveis", 2), "DISTRIBUIDOR DE GÁS": ("Combustíveis", 2),
    "GRÃOS": ("Grãos e insumos agrícolas", 2), "BENEFICIADORA DE GRÃOS": ("Grãos e insumos agrícolas", 2),
    "PRODUTOR RURAL": ("Grãos e insumos agrícolas", 1), "AGRICULTURA E PECUÁRIA": ("Grãos e insumos agrícolas", 1),
    "MADEIRA": ("Florestal e madeira", 2), "FLORESTAL": ("Florestal e madeira", 2), "ADMINISTRAÇÃO PÚBLICA": ("Órgãos públicos", 2),
    "ÁGUA, ESGOTO E ATIVIDADES DE GESTÃO DE RESIDUOS": ("Coleta de resíduos e saneamento", 2), "RECICLAGEM": ("Coleta de resíduos e saneamento", 2),
    "FRIGORÍFICO": ("Carga frigorificada", 1), "ALUGUEL DE MÁQUINAS E EQUIPAMENTOS": ("Locadoras", 1),
    "BEBIDAS": ("Distribuição urbana", 1), "SUPERMECADO": ("Distribuição urbana", 1), "CEASA": ("Distribuição urbana", 1), "HORTIGRANJEIRO": ("Distribuição urbana", 1),
}   # varejo/atacado, transporte de carga, indústria, serviços etc. NÃO viram evidência (rótulo de setor, não de operação)


def legal(s):
    return re.sub(r"\b(LTDA|S A|SA|EIRELI|ME|EPP|CIA|COMPANHIA|SOCIEDADE ANONIMA)\b", " ", norm(s)).strip()


def evidencias_est(cad, nomes):
    """Pontuação de UM estabelecimento por família de fonte. Retorna {segmento: {familia: peso}} + notas."""
    ev = collections.defaultdict(dict)
    nota = []
    nat = cad.get("natureza_id")
    if nat and str(nat).startswith("1"):
        ev["Órgãos públicos"]["NATUREZA"] = 6; nota.append(f"natureza {nat} (administração pública)")
    elif nat in (2011, 2038):   # empresa pública / sociedade de economia mista: decisão validada pelo usuário (Codevasf, Saneago)
        ev["Órgãos públicos"]["NATUREZA"] = 8; nota.append(f"natureza {nat} (estatal)")
    cnae = str(cad.get("cnae") or "").zfill(7)
    r = regra_cnae(cnae)
    if nat == 2151 and r and r[0] == "Coleta de resíduos e saneamento":
        ev["Órgãos públicos"]["NATUREZA"] = 7; nota.append("consórcio de sociedades em resíduos/saneamento (contrato público)")
    if r:
        ev[r[0]]["CNAE"] = max(ev[r[0]].get("CNAE", 0), r[1]); nota.append(f"CNAE {fmt_cnae(cnae)}")
    if not r:   # CNAE secundário só apoia quando o principal não aponta segmento (evita anular um principal inequívoco)
        for sc in cad.get("cnaes_sec") or []:
            rs = regra_cnae(sc)
            if rs and rs[1] >= 2:
                ev[rs[0]]["CNAE"] = max(ev[rs[0]].get("CNAE", 0), 1)
    txt = norm(" ".join(n for n in nomes if n))     # fantasia/razão nulas (a API devolve null) não podem derrubar o lote
    for rx, seg, w in NOME_RX:
        if rx.search(txt):
            ev[seg]["RAZAO_SOCIAL"] = max(ev[seg].get("RAZAO_SOCIAL", 0), w)
    if re.search(r"TRANSPORT|LOGISTIC", txt):   # contra-evidência: nome de operador de carga em CNAE de intermediário
        for seg in (REVCONC, "Implementadoras"):
            if seg in ev:
                ev[seg]["RAZAO_SOCIAL"] = ev[seg].get("RAZAO_SOCIAL", 0) - 2
    return ev, nota


def tipo_cnae(cnae):
    c = str(cnae or "").zfill(7)
    if c in PERIGOSOS: return "PRODUTOS_PERIGOSOS_SEM_DETALHE"
    if any(c.startswith(g) for g in GENERICO): return "TRANSPORTADORA_GENERICA"
    if c.startswith("64"): return "INSTITUICAO_FINANCEIRA_PROPRIEDADE_FIDUCIARIA"
    if any(c.startswith(g) for g in NAO_INFORMATIVO): return "SERVICO_NAO_INFORMATIVO"
    return None


def classificar(V, fontes):
    ordem = sorted(V.items(), key=lambda kv: -kv[1])
    if not ordem or ordem[0][1] <= 0:
        return None, None, 0.0, 0.0
    top_seg, top = ordem[0]
    segundo = ordem[1][1] if len(ordem) > 1 else 0.0
    margem = top - segundo
    nfont = len(fontes.get(top_seg, []))
    if margem >= 2 and (top >= 5 or (top >= 4 and nfont >= 2)):
        return top_seg, ("ALTA" if segundo < 2 else "MEDIA"), top, margem   # outro segmento com evidência real: no máximo Média
    if margem >= 2 and top >= 3:
        return top_seg, "MEDIA", top, margem
    return top_seg, "BAIXA", top, margem          # BAIXA = só sugestão (não conta como identificado)


def consolidar_raiz(t, cad, crm_labels, dealers_norm):
    vol_total = t["n"]
    # 1) por estabelecimento (CNPJ14), ANTES de consolidar na raiz
    est_res = {}
    Vfam = collections.defaultdict(lambda: collections.defaultdict(float))   # seg -> familia -> peso ponderado
    notas, tipos = [], collections.Counter()
    for c, n in t["cnpjs"].items():
        e = cad.get(c) or {}
        nomes = [e.get("razao_social"), e.get("nome_fantasia")]
        if not any(nomes):                     # sem cadastro: só o nome da matriz de emplacamentos
            nomes = [(t.get("nomes_cnpj") or {}).get(c) or t["nome"]]
        ev, nota = evidencias_est(e, nomes)
        w = n / vol_total
        for seg, fams in ev.items():
            for f, p in fams.items():
                Vfam[seg][f] += p * w
        V_e = {s: sum(f.values()) for s, f in ev.items()}
        fon_e = {s: list(f) for s, f in ev.items()}
        seg_e, conf_e, top_e, _ = classificar(V_e, fon_e)
        ident = seg_e if conf_e in ("ALTA", "MEDIA") else None
        tp = tipo_cnae(e.get("cnae"))
        if tp: tipos[tp] += n
        est_res[c] = {"vol": n, "cnae": e.get("cnae"), "seg": ident, "conf": conf_e, "matriz": e.get("matriz"), "situacao": e.get("situacao"), "tipo": tp}
        notas += nota
    # 2) evidências de RAIZ (CRM como indício, vendedor da matriz)
    for seg, w in crm_labels:
        Vfam[seg]["CRM"] = max(Vfam[seg].get("CRM", 0), w)
    nome_proprio = {legal(n) for n in [t["nome"]] + [(cad.get(c) or {}).get("razao_social") for c in t["cnpjs"]]}
    eh_dealer = bool(nome_proprio & dealers_norm)
    if eh_dealer:
        Vfam[REVCONC]["VENDEDOR_MATRIZ"] = 4
    V = {s: sum(f.values()) for s, f in Vfam.items()}
    fontes = {s: [f for f, p in fams.items() if p > 0] for s, fams in Vfam.items()}
    seg, conf, top, margem = classificar(V, fontes)
    # 3) divergência entre filiais (>=20% do volume com outro segmento identificado)
    div = False
    if seg:
        for c, r in est_res.items():
            if r["seg"] and r["seg"] != seg and r["vol"] / vol_total >= 0.20:
                div = True
    motivo, sugestao = None, None
    seg_final, conf_final = seg, conf
    if conf in (None, "BAIXA"):
        sugestao = seg
        seg_final, conf_final = NI, None
        segundo = sorted(V.values(), reverse=True)[1] if len(V) > 1 else 0
        if seg and top >= 2 and segundo >= 2 and margem < 2:
            motivo = "CONFLITO_ENTRE_EVIDENCIAS"
        elif tipos:
            motivo = tipos.most_common(1)[0][0]
        elif seg:
            motivo = "EVIDENCIA_INSUFICIENTE"
        else:
            motivo = "SEM_EVIDENCIA"
        # transportadora genérica explícita vence "evidência insuficiente" quando nada específico existe
        if tipos and (not seg or top < 3):
            motivo = tipos.most_common(1)[0][0]
    if seg_final == REVCONC:
        seg_final = CONC if eh_dealer else REV
    if sugestao == REVCONC:
        sugestao = CONC if eh_dealer else REV
    consorcio = any((cad.get(c) or {}).get("natureza_id") == 2151 for c in t["cnpjs"])
    if (div or consorcio) and conf_final == "ALTA":
        conf_final = "MEDIA"
    if div and seg_final != NI:
        motivo = "DIVERGENCIA_ENTRE_FILIAIS"
    # 4) conflito com o CRM (indício não confirmado)
    crm_seg = {s for s, _ in crm_labels}
    crm_conflito = bool(crm_seg and seg_final not in (NI, None) and seg_final not in crm_seg and (CONC not in crm_seg))
    origens = sorted({f for f in fontes.get(seg, [])}) if seg and seg_final != NI else []
    return {"segmento": seg_final, "confianca": conf_final, "score": round(top, 2), "margem": round(margem, 2),
            "origens": origens, "motivo": motivo, "sugestao": sugestao, "divergencia_filiais": div,
            "conflito_crm": crm_conflito, "consorcio": consorcio, "cadastro_completo": all(cad.get(c) and not cad[c].get("sem_dados") for c in t["cnpjs"]), "intermediario": seg_final in INTERMEDIARIOS, "crm_mapeado": sorted(crm_seg),
            "estabelecimentos": est_res, "dealer": eh_dealer, "evidencias": notas[:6]}
