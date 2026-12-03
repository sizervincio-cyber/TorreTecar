"""Pipeline da Segmentação de Mercado: matriz de emplacamentos + CRM + cadastro por CNPJ -> segmentos_auto.json.

Saídas em `Analityc share/segmentacao/` (dado derivado de fonte pública; correções comerciais NUNCA vêm para cá):
  cadastro_cnpj.json   cache persistente do cadastro (incremental)
  segmentos_auto.json  segmento automático por CNPJ raiz (compacto)
  status.json          cobertura, motivos e consumo, por clientes e por volume de emplacamentos
"""
from __future__ import annotations

import collections
import json
from datetime import date, datetime, timezone
from pathlib import Path

from . import regras
from .cadastro import Cadastro
from .catalogo import INTERMEDIARIOS, NAO_IDENTIFICADO, SEGMENTOS

REPO = Path(__file__).resolve().parents[1]
DATA = REPO / "Analityc share"
MATRIZ = DATA / "consolidado_emplacamentos_2020_2026.xlsx"
HTML = REPO / "Analitycmbb.html"
FORNECEDOR_MARCA = DATA / "licitacoes" / "fornecedor_marca.json"
SEG_DIR = DATA / "segmentacao"
CADASTRO = SEG_DIR / "cadastro_cnpj.json"
AUTO = SEG_DIR / "segmentos_auto.json"
STATUS = SEG_DIR / "status.json"


def le_matriz(caminho: Path = MATRIZ) -> list[dict]:
    from mcp_torre.dados import _le_matriz      # mesmo leitor do MCP: um só jeito de ler a matriz
    return _le_matriz(caminho)


def ranking(linhas: list[dict]) -> list[dict]:
    """Clientes PJ por CNPJ raiz, do maior para o menor volume de emplacamentos (impacto)."""
    g: dict[str, dict] = {}
    for o in linhas:
        if not o.get("raiz"):
            continue
        t = g.setdefault(o["raiz"], {"raiz": o["raiz"], "n": 0, "cnpjs": collections.Counter(),
                                     "_nomes": collections.Counter(), "_nomes_cnpj": collections.defaultdict(collections.Counter)})
        t["n"] += 1
        t["cnpjs"][o["cnpj"]] += 1
        t["_nomes"][o["proprietario"]] += 1
        t["_nomes_cnpj"][o["cnpj"]][o["proprietario"]] += 1
    out = []
    for t in g.values():
        out.append({"raiz": t["raiz"], "n": t["n"], "cnpjs": dict(t["cnpjs"]), "nome": t["_nomes"].most_common(1)[0][0],
                    "nomes_cnpj": {c: n.most_common(1)[0][0] for c, n in t["_nomes_cnpj"].items()}})
    out.sort(key=lambda t: (-t["n"], t["raiz"]))
    return out


def crm_por_raiz(html: Path = HTML) -> tuple[dict, dict]:
    """Rótulos de setor do CRM por raiz (INDÍCIO): {raiz: [(segmento, peso)]} e rótulos brutos."""
    if not html.is_file():
        return {}, {}
    from mcp_torre.dados import _le_crm
    mapa, brutos = collections.defaultdict(set), collections.defaultdict(set)
    for c in _le_crm(html)["contas"]:
        if c["tipo"] == "PJ" and c["raiz"] and c["segmento"]:
            brutos[c["raiz"]].add(c["segmento"])
            if c["segmento"] in regras.CRM_V1:
                mapa[c["raiz"]].add(regras.CRM_V1[c["segmento"]])
    return {r: sorted(v) for r, v in mapa.items()}, brutos


def concessionarias_normalizadas(linhas: list[dict]) -> set[str]:
    nomes = {o["concessionario"] for o in linhas if o.get("concessionario")}
    if FORNECEDOR_MARCA.is_file():
        nomes |= set(json.loads(FORNECEDOR_MARCA.read_text(encoding="utf-8")).get("mapa", {}))
    return {regras.legal(d) for d in nomes if d and d != "None"}


def classifica_todos(rank: list[dict], cad: dict, crm: dict, dealers: set[str]) -> dict[str, dict]:
    out = {}
    for t in rank:
        r = regras.consolidar_raiz(t, cad, crm.get(t["raiz"], []), dealers)
        item = {"s": r["segmento"], "e": r["score"]}
        if r["confianca"]:
            item["c"] = "A" if r["confianca"] == "ALTA" else "M"
        if r["origens"]:
            item["o"] = r["origens"]
        if r["motivo"]:
            item["m"] = r["motivo"]
        if r["sugestao"] and r["score"] >= 2:
            item["g"] = r["sugestao"]
        if r["divergencia_filiais"]:
            item["d"] = 1
        if not r["cadastro_completo"]:
            item["k"] = 0                     # cadastro ainda não consultado: classificação provisória
        out[t["raiz"]] = item
    return out


def calcula_status(rank: list[dict], auto: dict[str, dict], cadastro: Cadastro, stats: dict) -> dict:
    vol = {t["raiz"]: t["n"] for t in rank}
    total_n, total_v = len(rank), sum(vol.values())

    def bloco(filtro):
        ids = [r for r, a in auto.items() if filtro(a)]
        return {"clientes": len(ids), "pct_clientes": round(100 * len(ids) / total_n, 1) if total_n else 0,
                "volume": sum(vol[r] for r in ids), "pct_volume": round(100 * sum(vol[r] for r in ids) / total_v, 1) if total_v else 0}

    por_seg = {s: {"clientes": 0, "volume": 0} for s in SEGMENTOS}
    for r, a in auto.items():
        por_seg[a["s"]]["clientes"] += 1
        por_seg[a["s"]]["volume"] += vol[r]
    todos = [c for t in rank for c in t["cnpjs"]]
    return {"gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"), "versao_regra": regras.REGRA_VERSAO,
            "clientes_pj": total_n, "emplacamentos_pj": total_v,
            "identificado": bloco(lambda a: a["s"] != NAO_IDENTIFICADO), "alta": bloco(lambda a: a.get("c") == "A"),
            "media": bloco(lambda a: a.get("c") == "M"), "nao_identificado": bloco(lambda a: a["s"] == NAO_IDENTIFICADO),
            "cadastro_pendente": bloco(lambda a: a.get("k") == 0),
            "intermediarios": bloco(lambda a: a["s"] in INTERMEDIARIOS),
            "motivos_ni": dict(collections.Counter(a.get("m", "") for a in auto.values() if a["s"] == NAO_IDENTIFICADO)),
            "por_segmento": por_seg,
            "cadastro": {"cnpjs_total": len(todos), "no_cache": sum(1 for c in todos if c in cadastro.dados),
                         "sem_dados": sum(1 for c in todos if cadastro.dados.get(c, {}).get("sem_dados")), "consumo_execucao": stats}}


def _estavel(a: dict) -> str:
    return json.dumps(a, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def grava_se_mudou(auto: dict, status: dict) -> bool:
    """Só reescreve segmentos_auto.json quando o conteúdo muda (evita commit vazio no GitHub Actions)."""
    SEG_DIR.mkdir(parents=True, exist_ok=True)
    antigo = json.loads(AUTO.read_text(encoding="utf-8")) if AUTO.is_file() else {}
    mudou = antigo.get("versao_regra") != regras.REGRA_VERSAO or antigo.get("por_raiz") != auto
    if mudou:
        AUTO.write_text(json.dumps({"versao_regra": regras.REGRA_VERSAO, "gerado_em": date.today().isoformat(),
                                    "segmentos": list(SEGMENTOS), "intermediarios": list(INTERMEDIARIOS), "por_raiz": auto},
                                   ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    STATUS.write_text(json.dumps(status, ensure_ascii=False, indent=1), encoding="utf-8")
    return mudou


def executar(max_consultas: int = 0, log=print) -> dict:
    """max_consultas=0: só classifica com o cache atual (sem rede). >0: antes, consulta até N CNPJs pendentes."""
    linhas = le_matriz()
    rank = ranking(linhas)
    cadastro = Cadastro(CADASTRO)
    if max_consultas > 0:
        alvo = [c for t in rank for c in t["cnpjs"]]
        log(f"cadastro: {len(cadastro.pendentes(alvo))} CNPJs pendentes; consultando até {max_consultas} (por impacto)")
        cadastro.atualizar(alvo, max_consultas, log=log)
    crm, _ = crm_por_raiz()
    auto = classifica_todos(rank, cadastro.dados, crm, concessionarias_normalizadas(linhas))
    status = calcula_status(rank, auto, cadastro, cadastro.stats)
    mudou = grava_se_mudou(auto, status)
    log(f"{len(auto)} clientes PJ | identificados {status['identificado']['pct_clientes']}% dos clientes e "
        f"{status['identificado']['pct_volume']}% do volume | regras {regras.REGRA_VERSAO} | {'gravado' if mudou else 'sem mudança'}")
    return status
