"""Segmentação de Mercado no servidor: correções manuais gravadas no banco, vencem o automático e têm histórico."""
import pytest

pytest.importorskip("fastapi", reason="dependências do servidor (server/requirements.txt) não instaladas")
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from server.app.auth import hash_senha  # noqa: E402
from server.app.config import Settings  # noqa: E402
from server.app.db import Base, make_engine, make_sessionmaker  # noqa: E402
from server.app.main import create_app  # noqa: E402
from server.app.models import SegmentacaoCorrecao, SegmentacaoHistorico, Usuario  # noqa: E402

SENHA = "senha-forte-123"
RAIZ = "05128774"
ACAO = {"X-Torre-Acao": "1"}


@pytest.fixture
def amb(tmp_path):
    site = tmp_path / "site"
    site.mkdir()
    (site / "Analitycmbb.html").write_text("<html><head></head><body>t</body></html>", encoding="utf-8")
    engine = make_engine(f"sqlite:///{tmp_path / 'torre.db'}")
    Base.metadata.create_all(engine)
    S = make_sessionmaker(engine)
    with S() as db:
        for login, perfil in (("admin", "admin"), ("gestor", "gestor"), ("vend", "vendedor"), ("sim", "simulacao")):
            db.add(Usuario(login=login, nome=login, perfil=perfil, senha_hash=hash_senha(SENHA)))
        db.commit()
    return Settings(site_root=site.resolve()), engine, S


def logado(amb, login="admin", host="torre.test"):
    cfg, engine, _ = amb
    c = TestClient(create_app(cfg, engine), base_url=f"https://{host}", follow_redirects=False)
    assert c.post("/login", data={"login": login, "senha": SENHA, "next": "/"}).status_code == 303
    return c


def test_exige_login_e_perfil(amb):
    cfg, engine, _ = amb
    anon = TestClient(create_app(cfg, engine), base_url="https://torre.test", follow_redirects=False)
    assert anon.get("/api/segmentacao/correcoes").status_code == 401
    assert logado(amb, "sim").get("/api/segmentacao/correcoes").status_code == 403      # simulação não vê dados
    v = logado(amb, "vend")
    r = v.get("/api/segmentacao/correcoes")
    assert r.status_code == 200 and r.json()["pode_editar"] is False and len(r.json()["segmentos"]) == 20
    assert v.put(f"/api/segmentacao/correcoes/{RAIZ}", json={"segmento": "Mineração"}, headers=ACAO).status_code == 403
    assert logado(amb, "gestor").get("/api/segmentacao/correcoes").json()["pode_editar"] is True


def test_host_publico_nao_expoe(amb):
    c = logado(amb)
    pub = TestClient(c.app, base_url="https://simule.test", follow_redirects=False)
    assert pub.get("/api/segmentacao/correcoes").status_code == 404


def test_escrita_exige_cabecalho_do_painel_e_mesma_origem(amb):
    c = logado(amb)
    url = f"/api/segmentacao/correcoes/{RAIZ}"
    assert c.put(url, json={"segmento": "Mineração"}).status_code == 403                                  # sem X-Torre-Acao
    assert c.put(url, json={"segmento": "Mineração"}, headers={**ACAO, "Origin": "https://evil.test"}).status_code == 403
    assert c.put(url, json={"segmento": "Mineração"}, headers={**ACAO, "Origin": "https://torre.test"}).status_code == 200
    assert c.delete(url).status_code == 403
    assert c.delete(url, headers=ACAO).status_code == 200


def test_correcao_fica_gravada_e_sobrevive_a_reinicio(amb):
    cfg, engine, S = amb
    c = logado(amb)
    r = c.put(f"/api/segmentacao/correcoes/{RAIZ}", json={"segmento": "Combustíveis", "observacao": "frota própria de distribuidora"}, headers=ACAO)
    assert r.status_code == 200 and r.json()["alterado"] is True and r.json()["correcao"]["por"] == "admin"
    novo = logado(amb, "vend")                                    # outra instância do app, outro usuário: banco é a fonte
    lista = novo.get("/api/segmentacao/correcoes").json()
    assert lista["total"] == 1
    assert lista["correcoes"][RAIZ]["s"] == "Combustíveis" and lista["correcoes"][RAIZ]["o"] == "frota própria de distribuidora"
    assert lista["correcoes"][RAIZ]["em"]


def test_historico_acrescenta_autor_data_anterior_e_novo(amb):
    cfg, engine, S = amb
    adm, ges = logado(amb), logado(amb, "gestor")
    url = f"/api/segmentacao/correcoes/{RAIZ}"
    adm.put(url, json={"segmento": "Mineração"}, headers=ACAO)
    ges.put(url, json={"segmento": "Construção civil", "observacao": "revisado"}, headers=ACAO)
    adm.delete(url, headers=ACAO)
    h = adm.get(f"/api/segmentacao/historico/{RAIZ}").json()["historico"]
    assert [(x["acao"], x["de"], x["para"], x["por"]) for x in h] == [
        ("remover", "Construção civil", None, "admin"),
        ("alterar", "Mineração", "Construção civil", "gestor"),
        ("definir", None, "Mineração", "admin")]
    assert all(x["em"] for x in h)
    assert adm.get("/api/segmentacao/correcoes").json()["total"] == 0          # removida: volta ao automático
    with S() as db:                                                            # a trilha continua no banco
        assert len(db.scalars(select(SegmentacaoHistorico)).all()) == 3
        assert db.get(SegmentacaoCorrecao, RAIZ) is None


def test_mesma_correcao_repetida_nao_duplica_historico(amb):
    c = logado(amb)
    url = f"/api/segmentacao/correcoes/{RAIZ}"
    assert c.put(url, json={"segmento": "Mineração"}, headers=ACAO).json()["alterado"] is True
    assert c.put(url, json={"segmento": "Mineração"}, headers=ACAO).json()["alterado"] is False
    assert len(c.get(f"/api/segmentacao/historico/{RAIZ}").json()["historico"]) == 1
    assert c.delete(f"/api/segmentacao/correcoes/{'99999999'}", headers=ACAO).json()["removida"] is False


@pytest.mark.parametrize("raiz,corpo,codigo", [
    ("1234567", {"segmento": "Mineração"}, 422), ("abcdefgh", {"segmento": "Mineração"}, 422),
    (RAIZ, {"segmento": "Segmento inventado"}, 422), (RAIZ, {"segmento": ""}, 422), (RAIZ, {"segmento": "Pessoa física"}, 422),
])
def test_validacao(amb, raiz, corpo, codigo):
    r = logado(amb).put(f"/api/segmentacao/correcoes/{raiz}", json=corpo, headers=ACAO)
    assert r.status_code == codigo


def test_nao_identificado_manual_e_observacao_longa_truncada(amb):
    c = logado(amb)
    r = c.put(f"/api/segmentacao/correcoes/{RAIZ}", json={"segmento": "Não identificado", "observacao": "x" * 900}, headers=ACAO)
    assert r.status_code == 200 and len(r.json()["correcao"]["o"]) == 500


def test_json_invalido(amb):
    r = logado(amb).put(f"/api/segmentacao/correcoes/{RAIZ}", content=b"{nao-json", headers=ACAO)
    assert r.status_code == 400


def test_dados_automaticos_servidos_mas_cadastro_bruto_nao(amb, tmp_path):
    cfg, engine, _ = amb
    d = cfg.site_root / "Analityc share" / "segmentacao"
    d.mkdir(parents=True)
    (d / "segmentos_auto.json").write_text('{"por_raiz":{}}', encoding="utf-8")
    (d / "cadastro_cnpj.json").write_text('{"cnpjs":{}}', encoding="utf-8")
    c = logado(amb)
    assert c.get("/Analityc share/segmentacao/segmentos_auto.json").status_code == 200
    assert c.get("/Analityc share/segmentacao/cadastro_cnpj.json").status_code == 404
    assert logado(amb, "sim").get("/Analityc share/segmentacao/segmentos_auto.json").status_code == 403


def test_migracao_0004_cria_e_reverte(tmp_path, monkeypatch):
    pytest.importorskip("alembic")
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import inspect
    url = f"sqlite:///{tmp_path / 'mig.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    cfg = Config("server/alembic.ini")
    cfg.set_main_option("script_location", "server/migrations")
    command.upgrade(cfg, "head")
    eng = make_engine(url)
    assert {"segmentacao_correcoes", "segmentacao_historico"} <= set(inspect(eng).get_table_names())
    command.downgrade(cfg, "0003")
    tabelas = set(inspect(make_engine(url)).get_table_names())
    assert "segmentacao_correcoes" not in tabelas and "usuarios" in tabelas and "comercial_campanhas" in tabelas


def test_cli_importa_correcoes_validadas_e_e_idempotente(amb, tmp_path):
    import json

    from server.app import cli

    _, engine, S = amb
    arq = tmp_path / "corr.json"
    arq.write_text(json.dumps({"itens": {RAIZ: {"cliente": "X", "segmento_correto": "Mineração", "observacao": "validado"},
                                         "00350232": "Carga geral"}}), encoding="utf-8")
    assert cli.main(["segmentacao-importar", "--arquivo", str(arq), "--login", "admin", "--simular"], engine=engine) == 0
    with S() as db:
        assert db.scalar(select(SegmentacaoCorrecao).where(SegmentacaoCorrecao.raiz == RAIZ)) is None   # simulação não grava
    assert cli.main(["segmentacao-importar", "--arquivo", str(arq), "--login", "admin"], engine=engine) == 0
    assert cli.main(["segmentacao-importar", "--arquivo", str(arq), "--login", "admin"], engine=engine) == 0
    with S() as db:
        c = db.get(SegmentacaoCorrecao, RAIZ)
        assert c.segmento == "Mineração" and c.por == "admin" and c.versao == 1
        assert len(db.scalars(select(SegmentacaoHistorico).where(SegmentacaoHistorico.raiz == RAIZ)).all()) == 1
    arq.write_text(json.dumps({RAIZ: "Segmento inexistente"}), encoding="utf-8")
    with pytest.raises(SystemExit):
        cli.main(["segmentacao-importar", "--arquivo", str(arq), "--login", "admin"], engine=engine)


def test_cli_exporta_copia_publica_sem_autor_nem_observacao(amb, tmp_path):
    import json

    from server.app import cli

    _, engine, S = amb
    arq = tmp_path / "corr.json"
    arq.write_text(json.dumps({"itens": {RAIZ: {"segmento_correto": "CEASA", "observacao": "fonte interna"}}}), encoding="utf-8")
    assert cli.main(["segmentacao-importar", "--arquivo", str(arq), "--login", "admin"], engine=engine) == 0
    pub = tmp_path / "pub.json"
    assert cli.main(["segmentacao-exportar", "--arquivo", str(pub)], engine=engine) == 0
    j = json.loads(pub.read_text(encoding="utf-8"))
    assert j["total"] == 1 and j["correcoes"] == {RAIZ: {"s": "CEASA"}}
    texto = pub.read_text(encoding="utf-8")
    assert "admin" not in texto and "fonte interna" not in texto


def test_versao_estatica_le_copia_publica_das_correcoes():
    from pathlib import Path
    torre = (Path(__file__).resolve().parents[1] / "Analitycmbb.html").read_text(encoding="utf-8")
    assert "fetch('Analityc share/segmentacao/correcoes_publicadas.json'" in torre
