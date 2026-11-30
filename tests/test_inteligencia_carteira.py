"""Menu Carteira da Torre: 34 oculto (dados do CRM), 35 nativo (market share e cobertura por município), 36 em iframe.

O 35 usa só os emplacamentos já carregados na Torre e os filtros do painel; nenhum dado do CRM.
A página antiga inteligencia-carteira.html (com dados do CRM) não fica mais no repositório.
"""
import re
from pathlib import Path

from server.app import site

ROOT = Path(__file__).resolve().parents[1]
TORRE = (ROOT / "Analitycmbb.html").read_text(encoding="utf-8")


def _grupo_carteira():
    return re.search(r"\{name:'Carteira',items:\[(.*?)\]\}", TORRE).group(1)


def test_menu_carteira_sem_o_modulo_do_crm():
    grupo = _grupo_carteira()
    assert "id:'carteira'" in grupo
    assert "crm_atendimento" not in grupo, "módulo 34 (CRM) deve ficar oculto"
    assert "id:'crm_emplacamentos',label:'Emplacamentos por região'" in grupo
    assert "crm_cobertura" not in grupo  # 36 foi para Governança
    # implementação preservada: o link antigo cai no 35
    assert "if(p==='crm_atendimento')p='crm_emplacamentos'" in TORRE


def test_emplacamentos_por_regiao_e_pagina_nativa_com_os_filtros_da_torre():
    assert "<template v-if=\"page==='crm_emplacamentos'\">" in TORRE
    assert "if(this.page==='crm_emplacamentos')this.renderMs();" in TORRE
    # base = this.filtered (os filtros do painel) e cliente único = id do cliente da Torre, sem PF não identificada
    assert "msBase(){const idx=this.customerByRecordKey,recs=this.filtered;" in TORRE
    assert "`PF:${r.key}`" in TORRE and "function isPfMasc(id)" in TORRE  # PF = 1 cliente por caminhão
    for canvas in ("msDonCob", "msDonVol", "msDonCli", "msMap"):
        assert f'id="{canvas}"' in TORRE
    # cobertura territorial e market share aparecem separados
    assert "Cobertura territorial</span>" in TORRE and "Market share · veículos</span>" in TORRE and "Market share · clientes</span>" in TORRE
    # nada do CRM no módulo
    i = TORRE.index("<template v-if=\"page==='crm_emplacamentos'\">")
    j = TORRE.index("<!-- TERRITORIO -->", i)
    trecho = TORRE[i:j]
    for campo in ("responsavel", "part.", "obsOf", "profile", "mbbMacro"):
        assert campo not in trecho, campo


def test_ordenacao_usa_o_padrao_table_cols():
    assert '"ms1": {"var": "m"' in TORRE and '"ms2": {"var": "m"' in TORRE
    assert "tabelaOrdenada(msRows,'ms1')" in TORRE and "tabelaOrdenada(msOport,'ms2')" in TORRE


def test_iframe_so_para_a_cobertura_territorial():
    assert '<div id="ciModule" hidden>' in TORRE and '<iframe id="ciFrame"' in TORRE
    assert "if(_ci){const on=this.page==='crm_cobertura';_ci.hidden=!on;" in TORRE
    assert "TORRE_LOGIN_URL+arq" not in TORRE


def test_coordenadas_dos_municipios_das_aops():
    coords = re.search(r"MUNI_COORDS=(\{.*?\});", TORRE).group(1)
    for k in ("PIUM|TO", "ORIZONA|GO", "SAO FELIX DO ARAGUAIA|MT", "POXOREO|MT", "SAO VALERIO DA NATIVIDADE|TO"):
        assert f'"{k}"' in coords, k


def test_pagina_do_crm_fora_do_repositorio():
    assert not (ROOT / "inteligencia-carteira.html").exists()
    assert site.classifica("cobertura-territorial.html") == "dados"


def test_mapa_por_poligono_municipal_e_nao_por_pontos():
    i = TORRE.index(" renderMs(){")
    j = TORRE.index(" renderTerritory(){", i)
    trecho = TORRE[i:j]
    assert "fetch('ASSETS/geo/municipios_go_to_mt_df.json')" in trecho and "L.geoJSON(" in trecho
    assert "circleMarker" not in trecho
    assert (ROOT / "ASSETS" / "geo" / "municipios_go_to_mt_df.json").exists()
    assert site.classifica("ASSETS/geo/municipios_go_to_mt_df.json") == "pagina"
    for modo in ("presenca", "share", "lider"):
        assert f"msMapMode==='{modo}'" in TORRE


def test_pessoa_fisica_conta_um_cliente_por_caminhao():
    # CPF e nome vêm mascarados: no módulo 35 cada caminhão de PF é um cliente; sem proprietário fica fora e aparece ao lado
    assert "`PF:${r.key}`" in TORRE and "function isPfMasc(id)" in TORRE
    assert "else{pf++;m.nd++}if(r.docType==='FISICA')m.pf++}" in TORRE
    assert "+{{fmtInt(m.nd)}} sem proprietário" in TORRE


def test_detalhe_do_municipio_lista_clientes_por_marca():
    assert "msSelClientes(){" in TORRE and 'v-for="g in msSelClientes"' in TORRE
    assert "Pessoas físicas (CPF mascarado; 1 por caminhão)" in TORRE  # PF nunca aparece com nome
    assert "ex-MBB" in TORRE


def test_layout_do_modulo_35_nao_estoura_a_largura():
    # tabela compacta do detalhe encolhe no painel; faixas de indicadores quebram linha; filtro lateral cabe na janela
    assert ".table.mscompact{min-width:0;width:100%}" in TORRE
    assert ".msstrip{grid-template-columns:repeat(auto-fit,minmax(150px,1fr))}" in TORRE
    assert "width:min(372px,calc(100vw - 12px))" in TORRE


def test_roscas_mostram_volume_e_percentual():
    assert "const labels=nomes.map((n,i)=>`${n} · ${fi(data[i])} (${fp(pcts[i])})`)" in TORRE
    assert "id:'msCentro'" in TORRE


def test_cards_de_cobertura_e_mercado_integrados():
    # grupos com/sem MBB com municípios, clientes e emplacamentos; card do mercado segue a seleção
    assert "msGrupos(){" in TORRE and "msMercado(){" in TORRE
    assert 'v-for="g in msGrupos"' in TORRE and 'v-for="sg in msMercado.segs"' in TORRE
    assert "msSetPresTo(v){this.msPres=v;nextTick(()=>this.renderMsCharts())}" in TORRE
    assert "Restaurar visão geral" in TORRE
    assert "Potencial não explorado" in TORRE


def test_governanca_no_fim_do_menu_com_os_modulos_de_apoio():
    nav = re.search(r"navGroups:\[(.*?)\]\}\]", TORRE).group(1)
    gov = re.search(r"\{name:'Governança',sep:true,items:\[(.*?)\]\}$", nav + "]}").group(1)
    for ident in ("importacoes", "regras", "crm_cobertura", "graph", "sensibilidade", "quality", "leads", "fenatran"):
        assert f"id:'{ident}'" in gov, ident
    assert nav.rstrip("]}").rfind("Governança") > nav.find("Gestão")
