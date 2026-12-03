"""Clientes por três dimensões: porte histórico, classe no período filtrado e ritmo/ciclo de compra (aprovado em 03/12/2026)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TORRE = (ROOT / "Analitycmbb.html").read_text(encoding="utf-8")


def test_criterio_periodo_filtrado_e_padrao_e_os_quatro_antigos_continuam():
    assert "const DEFAULT_RULES={version:2,classMode:'periodo'" in TORRE
    for k in ("periodo", "ativos", "pico", "cobertura", "janela"):
        assert f"{{k:'{k}'," in TORRE.replace(" ", "")
    # regras salvas antes da versão 2 voltam ao novo critério e aos novos pesos
    assert "if(s.version!==2){delete s.classMode;delete s.weights;s.version=2}" in TORRE


def test_classe_no_periodo_sem_circularidade_e_mesma_base_no_drill():
    assert " baseFiltered(){" in TORRE and "periodClassMap(){" in TORRE
    base = TORRE[TORRE.index(" baseFiltered(){"):TORRE.index(" /* classe vigente")]
    assert "sCod.has" not in base and "sMac.has" not in base  # o cálculo da classe não usa o filtro de classe
    assert "if(sCod&&!sCod.has(this.classeCod(c)))return false" in TORRE
    assert "this.classeCod(idx[r.key])" in TORRE  # tabela Classificação MBB e drill usam a mesma classe
    assert "idx[r.key]?.mbbCode||'NA'" not in TORRE
    # acima de 12 meses vira média anual
    assert "anos=dias>366?dias/365.25:1" in TORRE


def test_porte_historico_nao_depende_dos_filtros():
    i = TORRE.index("{const anoRef=this.maxYear||0,anos=[];")
    trecho = TORRE[i:i + 400]
    assert "filters" not in trecho and "refDate" not in trecho
    assert "c.porteRate=anos.length?anos.reduce((a,b)=>a+b,0)/anos.length:null" in trecho


def test_perfil_comercial_segue_historico():
    assert "(this.rules.classMode==='periodo'?c.histRate:c.annualized)<=this.rules.retailMax?'VAREJO'" in TORRE


def test_ritmo_e_ciclo_na_data_de_referencia_do_periodo():
    assert "refDate(){return this.periodBounds.fim||this.maxDate}" in TORRE
    assert "c.ritmoLbl=c.ritmo==null?'Sem base':c.ritmo<.5?'Queda forte':c.ritmo<.8?'Queda':c.ritmo<=1.2?'Estável':'Acelerando'" in TORRE
    assert "c.ciclo=q>=1.5?'Atrasado':q>=.8?'Janela aberta':'No ritmo'" in TORRE
    assert "'Lote único'" in TORRE and "'Cliente novo'" in TORRE and "'Histórico insuficiente'" in TORRE


def test_score_usa_porte_ritmo_e_ciclo():
    assert "weights:{volume:25,whitespace:20,recurrence:15,window:15,territory:5,multibrand:5,growth:15}" in TORRE
    assert "volume:clamp(Math.log1p(c.porteRate||0)/Math.log1p(p95v))" in TORRE
    assert "window:CICLO_PESO[c.ciclo]??.1" in TORRE and "growth:RITMO_PESO[c.ritmoLbl]??.2" in TORRE
    assert "growth:0}" not in TORRE


def test_tela_clientes_e_customer360():
    for txt in ("Porte histórico", "Ritmo vs anos anteriores", "Última compra", "Ciclo de compra", "Contas grandes em queda", "porQue(selectedCustomer)"):
        assert txt in TORRE, txt
    cols = re.search(r'"t8": \{"var": "c", "cols": \[([^\]]*)\]\}', TORRE).group(1)
    assert "c.porteRate||0" in cols and "c.cicloOrd" in cols
