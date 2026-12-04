"""Motor da Segmentação de Mercado: regras, calibração de confiança, cadastro incremental e idempotência do arquivo.

Casos sintéticos (CNPJs e nomes fictícios) que reproduzem os padrões validados manualmente em 03/12/2026.
"""
import json
from collections import Counter
from datetime import date, timedelta

import pytest

from segmentacao import pipeline, regras
from segmentacao.cadastro import Cadastro
from segmentacao.catalogo import INTERMEDIARIOS, NAO_IDENTIFICADO, SEGMENTOS

NI = NAO_IDENTIFICADO


def cad(cnae, razao, natureza=2062, matriz=True, sec=()):
    return {"razao_social": razao, "nome_fantasia": None, "situacao": "ATIVA", "matriz": matriz, "cnae": cnae,
            "cnae_desc": "", "cnaes_sec": list(sec), "natureza_id": natureza}


def classifica(nome, cnae, natureza=2062, n=10, crm=(), dealers=frozenset(), sec=()):
    c14 = "11222333000181"
    t = {"raiz": c14[:8], "n": n, "cnpjs": {c14: n}, "nome": nome, "nomes_cnpj": {c14: nome}}
    return regras.consolidar_raiz(t, {c14: cad(cnae, nome, natureza, sec=sec)}, list(crm), set(dealers))


def test_catalogo_tem_18_segmentos_e_intermediarios_coerentes():
    assert len(SEGMENTOS) == 20 and len(set(SEGMENTOS)) == 20 and {"CEASA", "Líquidos"} <= set(SEGMENTOS) and SEGMENTOS[-1] == NI
    assert set(INTERMEDIARIOS) == {"Concessionárias", "Revendas de caminhões", "Locadoras", "Implementadoras"} and set(INTERMEDIARIOS) <= set(SEGMENTOS)
    assert regras.INTERMEDIARIOS == set(INTERMEDIARIOS)


@pytest.mark.parametrize("nome,cnae,seg,conf", [
    ("ALFA CONSTRUTORA LTDA", 4313400, "Construção civil", "ALTA"),
    ("BETA MINERADORA LTDA", 721902, "Mineração", "ALTA"),
    ("GAMA FRIGORIFICO LTDA", 1011201, "Carga frigorificada", "ALTA"),
    ("USINA DELTA ACUCAR E ALCOOL LTDA", 1071600, "Canavieiro", "ALTA"),
    ("FAZENDA OMEGA AGRICOLA LTDA", 115600, "Grãos e insumos agrícolas", "ALTA"),
])
def test_setores_claros_saem_com_confianca_alta(nome, cnae, seg, conf):
    r = classifica(nome, cnae)
    assert (r["segmento"], r["confianca"]) == (seg, conf)


def test_transportadora_generica_nunca_vira_carga_geral():
    for cnae in (4930202, 4930201, 5250804):
        r = classifica("ZETA TRANSPORTES LTDA", cnae)
        assert r["segmento"] == NI and r["confianca"] is None and r["motivo"] == "TRANSPORTADORA_GENERICA"
    assert classifica("ZETA TRANSPORTES LTDA", 4930203)["motivo"] == "PRODUTOS_PERIGOSOS_SEM_DETALHE"


def test_estatal_e_orgao_publico_mesmo_com_cnae_de_saneamento():          # decisão validada: Codevasf, Saneago
    r = classifica("COMPANHIA ESTADUAL DE SANEAMENTO S/A", 3600601, natureza=2038)
    assert r["segmento"] == "Órgãos públicos" and r["confianca"] in ("ALTA", "MEDIA")
    assert classifica("COMPANHIA DE DESENVOLVIMENTO DO VALE", 8411600, natureza=2011)["segmento"] == "Órgãos públicos"


def test_administracao_publica_por_natureza_juridica():
    r = classifica("SECRETARIA MUNICIPAL DE OBRAS", 8411600, natureza=1031)
    assert r["segmento"] == "Órgãos públicos" and r["confianca"] == "ALTA" and "NATUREZA" in r["origens"]


def test_consorcio_de_coleta_de_residuos_e_orgao_publico_com_teto_media():
    r = classifica("CONSORCIO LIMPA CIDADE", 3811400, natureza=2151)
    assert r["segmento"] == "Órgãos públicos" and r["confianca"] == "MEDIA" and r["consorcio"] is True
    assert classifica("CONSORCIO LIMPA CIDADE", 3811400, natureza=2062)["segmento"] == "Coleta de resíduos e saneamento"


def test_evidencia_real_de_outro_segmento_impede_confianca_alta():
    # CNAE de locadora + nome de locadora (4 pontos) mas "LIMP" no nome aponta resíduos: no máximo Média
    r = classifica("ACME LIMP LOCADORA DE VEICULOS LTDA", 7711000)
    assert r["segmento"] == "Locadoras" and r["confianca"] == "MEDIA"


def test_locadora_sem_conflito_e_alta():
    assert classifica("OMEGA LOCADORA DE VEICULOS E EQUIPAMENTOS LTDA", 7711000)["confianca"] == "ALTA"


def test_secundario_nao_anula_principal_inequivoco():
    r = classifica("DELTA INDUSTRIA DE ACUCAR S/A", 1071600, sec=(4930202, 8211300, 4681802))
    assert r["segmento"] == "Canavieiro"


def test_cadastro_ausente_nao_quebra_e_marca_provisorio():
    c14 = "11222333000181"
    t = {"raiz": "11222333", "n": 5, "cnpjs": {c14: 5}, "nome": "OMEGA CONSTRUTORA LTDA", "nomes_cnpj": {c14: "OMEGA CONSTRUTORA LTDA"}}
    r = regras.consolidar_raiz(t, {}, [], set())
    assert r["cadastro_completo"] is False and r["segmento"] == NI          # só nome (peso 2) não basta: nunca chuta


def test_concessionaria_x_revenda_pelo_vendedor_da_matriz():
    nome = "TRUCK CAMINHOES E ONIBUS LTDA"
    assert classifica(nome, 4511104, dealers={regras.legal(nome)})["segmento"] == "Concessionárias"
    assert classifica(nome, 4511104)["segmento"] == "Revendas de caminhões"


def test_crm_sozinho_e_apenas_indicio():
    r = classifica("OMEGA SERVICOS LTDA", 7490104, crm=[("Mineração", 2)])
    assert r["segmento"] == NI


# ---------------------------------------------------------------- pipeline
def test_ranking_por_raiz_e_impacto():
    linhas = [{"raiz": "11111111", "cnpj": "11111111000101", "proprietario": "A"}] * 3 + \
             [{"raiz": "22222222", "cnpj": "22222222000102", "proprietario": "B"}] * 5 + [{"raiz": "", "cnpj": "", "proprietario": "PF"}]
    r = pipeline.ranking(linhas)
    assert [x["raiz"] for x in r] == ["22222222", "11111111"] and r[0]["n"] == 5 and r[0]["cnpjs"] == {"22222222000102": 5}


def test_arquivo_so_e_reescrito_quando_o_conteudo_muda(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "SEG_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "AUTO", tmp_path / "segmentos_auto.json")
    monkeypatch.setattr(pipeline, "STATUS", tmp_path / "status.json")
    auto = {"11111111": {"s": "Mineração", "e": 5.0, "c": "A"}}
    assert pipeline.grava_se_mudou(auto, {"x": 1}) is True
    primeiro = (tmp_path / "segmentos_auto.json").read_text(encoding="utf-8")
    assert pipeline.grava_se_mudou(auto, {"x": 2}) is False                    # sem mudança: sem commit no Actions
    assert (tmp_path / "segmentos_auto.json").read_text(encoding="utf-8") == primeiro
    assert pipeline.grava_se_mudou({**auto, "22222222": {"s": NI, "e": 0}}, {"x": 3}) is True


def test_status_cobertura_por_clientes_e_por_volume(tmp_path):
    rank = [{"raiz": "1", "n": 90, "cnpjs": {"a": 90}}, {"raiz": "2", "n": 10, "cnpjs": {"b": 10}}]
    auto = {"1": {"s": "Mineração", "c": "A", "e": 5}, "2": {"s": NI, "e": 0, "m": "TRANSPORTADORA_GENERICA"}}
    st = pipeline.calcula_status(rank, auto, Cadastro(tmp_path / "c.json"), {})
    assert st["identificado"]["pct_clientes"] == 50.0 and st["identificado"]["pct_volume"] == 90.0
    assert st["motivos_ni"] == {"TRANSPORTADORA_GENERICA": 1} and st["por_segmento"]["Mineração"]["volume"] == 90


# ---------------------------------------------------------------- cadastro incremental (sem rede)
def test_cadastro_nao_consulta_de_novo_e_respeita_orcamento_e_ordem(tmp_path, monkeypatch):
    c = Cadastro(tmp_path / "cad.json")
    chamados = []
    monkeypatch.setattr(Cadastro, "consulta", lambda self, cnpj, passo_s=1.0: (chamados.append(cnpj), self.dados.__setitem__(cnpj, {"cnae": 1, "consultado_em": date.today().isoformat()}))[0] or {})
    alvo = ["a", "b", "c", "d"]
    assert c.atualizar(alvo, max_consultas=2, log=lambda *_: None) == 2 and chamados == ["a", "b"]    # ordem por impacto + orçamento
    chamados.clear()
    c.atualizar(alvo, max_consultas=10, log=lambda *_: None)
    assert chamados == ["c", "d"]                                                                        # nunca repete o que está no cache
    assert Cadastro(tmp_path / "cad.json").dados.keys() == {"a", "b", "c", "d"}                         # persistido em disco


def test_cadastro_renova_so_o_vencido_e_depois_dos_novos(tmp_path):
    c = Cadastro(tmp_path / "cad.json")
    velho = (date.today() - timedelta(days=400)).isoformat()
    c.dados = {"v": {"cnae": 1, "consultado_em": velho}, "ok": {"cnae": 1, "consultado_em": date.today().isoformat()},
               "sd": {"sem_dados": True, "consultado_em": (date.today() - timedelta(days=5)).isoformat()}}
    assert c.pendentes(["v", "ok", "novo", "sd"]) == ["novo", "v"]        # novos primeiro; sem_dados recente espera 30 dias
    assert not c.vigente("v") and c.vigente("ok") and c.vigente("sd")


def test_cadastro_guarda_so_dados_da_empresa(tmp_path):
    from segmentacao.cadastro import recorte
    bruto = {"razao_social": "X LTDA", "cnae_fiscal": 4930202, "qsa": [{"nome_socio": "FULANO"}], "ddd_telefone_1": "6299999999",
             "email": "a@b.c", "logradouro": "RUA", "cnaes_secundarios": [{"codigo": 1, "descricao": "d"}], "capital_social": 1000}
    r = recorte(bruto)
    assert set(r) == {"razao_social", "nome_fantasia", "situacao", "matriz", "cnae", "cnae_desc", "cnaes_sec", "natureza_id", "natureza"}
    assert "qsa" not in json.dumps(r) and "FULANO" not in json.dumps(r) and r["cnaes_sec"] == [1]
