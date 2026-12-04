"""Administração de usuários pela linha de comando (no contêiner da API).

  python -m server.app.cli criar --login matheus --perfil admin --nome "Matheus"
  python -m server.app.cli senha --login matheus
  python -m server.app.cli desativar --login giselle
  python -m server.app.cli listar
  python -m server.app.cli oauth-clientes               (conectores OAuth registrados, ex.: ChatGPT)
  python -m server.app.cli oauth-revogar --login giselle   (derruba o acesso do ChatGPT desse usuário)
  python -m server.app.cli oauth-revogar --todos           (derruba o acesso OAuth de todo mundo)
  python -m server.app.cli segmentacao-importar --arquivo correcoes.json --login matheus [--simular]
  python -m server.app.cli segmentacao-exportar --arquivo correcoes_publicadas.json
        (gera a cópia pública das correções para o GitHub Pages: só CNPJ raiz → segmento, sem autor nem observação)
        (grava correções de Segmentação de Mercado já validadas; o arquivo fica fora do git. Aceita
         {"itens": {"<raiz8>": {"segmento_correto": "...", "observacao": "..."}}} ou {"<raiz8>": "Segmento"})

A senha é pedida no terminal (ou lida da entrada com --senha-stdin) e nunca aparece no histórico do shell.
"""
from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import delete, select

from .auth import encerra_sessoes_do_usuario, hash_senha
from .config import PERFIS, load_settings
from .db import make_engine, make_sessionmaker
from .models import OAuthCliente, OAuthCodigo, OAuthRefresh, SegmentacaoCorrecao, SegmentacaoHistorico, Usuario, agora


def _senha(a) -> str:
    if a.senha_stdin:
        return sys.stdin.readline().rstrip("\n")
    s1 = getpass.getpass("Senha (mín. 10 caracteres): ")
    if s1 != getpass.getpass("Repita a senha: "):
        raise SystemExit("As senhas não conferem.")
    return s1


def _segmentacao_importar(db, a, u) -> int:
    """Importa correções manuais validadas (mesma regra da API: grava e registra no histórico). Idempotente."""
    import json
    import re
    from pathlib import Path

    from segmentacao.catalogo import SEGMENTOS

    if u is None:
        raise SystemExit("Informe --login de um usuário existente: ele aparece como autor no histórico.")
    bruto = json.loads(Path(a.arquivo).read_text(encoding="utf-8"))
    itens = bruto.get("itens", bruto) if isinstance(bruto, dict) else {}
    novos = alterados = iguais = 0
    for raiz, v in itens.items():
        seg = (v.get("segmento_correto") or v.get("segmento") or "") if isinstance(v, dict) else str(v)
        obs = (v.get("observacao", "") if isinstance(v, dict) else "")[:500]
        if not re.fullmatch(r"\d{8}", str(raiz)) or seg not in SEGMENTOS:
            raise SystemExit(f"Item inválido: raiz={raiz!r} segmento={seg!r}")
        atual = db.get(SegmentacaoCorrecao, raiz, with_for_update=True)
        if atual is not None and atual.segmento == seg:
            iguais += 1
            continue
        anterior = atual.segmento if atual is not None else None
        if atual is None:
            atual = SegmentacaoCorrecao(raiz=raiz, segmento=seg, observacao=obs, por=u.login, em=agora(), versao=1)
            db.add(atual)
            acao, novos = "definir", novos + 1
        else:
            atual.segmento, atual.observacao, atual.por, atual.em = seg, obs, u.login, agora()
            atual.versao = (atual.versao or 1) + 1
            acao, alterados = "alterar", alterados + 1
        db.add(SegmentacaoHistorico(raiz=raiz, acao=acao, segmento_anterior=anterior, segmento_novo=seg,
                                    observacao=obs, usuario=u.login, em=atual.em))
    if a.simular:
        db.rollback()
    else:
        db.commit()
    print(f"{'SIMULAÇÃO (nada gravado): ' if a.simular else ''}{novos} novas, {alterados} alteradas, {iguais} já iguais")
    return 0


def _segmentacao_exportar(db, a) -> int:
    """Cópia pública e estática das correções vigentes (GitHub Pages não acessa o banco). Sem autor, e-mail ou observação."""
    import json
    from datetime import date
    from pathlib import Path

    rows = db.scalars(select(SegmentacaoCorrecao).order_by(SegmentacaoCorrecao.raiz)).all()
    corpo = {"gerado_em": date.today().isoformat(), "total": len(rows),
             "fonte": "correções manuais da Torre (servidor), publicadas para a versão estática",
             "correcoes": {r.raiz: {"s": r.segmento} for r in rows}}
    Path(a.arquivo).write_text(json.dumps(corpo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(rows)} correções exportadas para {a.arquivo}")
    return 0


def main(argv=None, engine=None) -> int:
    p = argparse.ArgumentParser(prog="torre-usuarios")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("criar")
    c.add_argument("--login", required=True)
    c.add_argument("--perfil", required=True, choices=PERFIS)
    c.add_argument("--nome", default="")
    c.add_argument("--senha-stdin", action="store_true")
    s = sub.add_parser("senha")
    s.add_argument("--login", required=True)
    s.add_argument("--senha-stdin", action="store_true")
    d = sub.add_parser("desativar")
    d.add_argument("--login", required=True)
    pf = sub.add_parser("perfil")
    pf.add_argument("--login", required=True)
    pf.add_argument("--perfil", required=True, choices=PERFIS)
    sub.add_parser("listar")
    sub.add_parser("oauth-clientes")
    si = sub.add_parser("segmentacao-importar")
    si.add_argument("--arquivo", required=True)
    si.add_argument("--login", required=True)
    si.add_argument("--simular", action="store_true")
    se = sub.add_parser("segmentacao-exportar")
    se.add_argument("--arquivo", required=True)
    rv = sub.add_parser("oauth-revogar")
    g = rv.add_mutually_exclusive_group(required=True)
    g.add_argument("--login")
    g.add_argument("--todos", action="store_true")
    a = p.parse_args(argv)

    Sessions = make_sessionmaker(engine or make_engine(load_settings().database_url))
    with Sessions() as db:
        login = (getattr(a, "login", "") or "").strip().lower()
        u = db.scalar(select(Usuario).where(Usuario.login == login)) if login else None
        if a.cmd == "listar":
            for x in db.scalars(select(Usuario).order_by(Usuario.login)):
                print(f"{x.login:32} {x.perfil:10} {'ativo' if x.ativo else 'inativo':8} {x.nome}")
            return 0
        if a.cmd == "segmentacao-importar":
            return _segmentacao_importar(db, a, u)
        if a.cmd == "segmentacao-exportar":
            return _segmentacao_exportar(db, a)
        if a.cmd == "oauth-clientes":
            from sqlalchemy import func
            for x in db.scalars(select(OAuthCliente).order_by(OAuthCliente.criado_em)):
                ativos = db.scalar(select(func.count()).select_from(OAuthRefresh).join(
                    Usuario, Usuario.id == OAuthRefresh.usuario_id).where(
                    OAuthRefresh.client_id == x.client_id, OAuthRefresh.usado.is_(False),
                    OAuthRefresh.expira_em > agora(), Usuario.ativo.is_(True)))
                print(f"{x.client_id:36} {x.criado_em:%Y-%m-%d} {ativos:3} acesso(s) {x.nome}")
            return 0
        if a.cmd == "oauth-revogar" and a.todos:
            db.execute(select(Usuario.id).with_for_update())     # serializa com refresh em andamento
            db.execute(delete(OAuthRefresh))
            db.execute(delete(OAuthCodigo))
            db.commit()
            print("ok (access tokens já emitidos vencem em até TORRE_OAUTH_ACCESS_MIN minutos)")
            return 0
        if a.cmd == "criar":
            if u is not None:
                raise SystemExit(f"O usuário {login} já existe.")
            db.add(Usuario(login=login, nome=a.nome, perfil=a.perfil, senha_hash=hash_senha(_senha(a))))
        elif u is None:
            raise SystemExit(f"Usuário {login} não encontrado.")
        elif a.cmd == "senha":
            u.senha_hash, u.ativo = hash_senha(_senha(a)), True
            encerra_sessoes_do_usuario(db, u.id)
        elif a.cmd == "desativar":
            u.ativo = False
            encerra_sessoes_do_usuario(db, u.id)
        elif a.cmd == "oauth-revogar":
            db.execute(select(Usuario.id).where(Usuario.id == u.id).with_for_update())
            db.execute(delete(OAuthRefresh).where(OAuthRefresh.usuario_id == u.id))
            db.execute(delete(OAuthCodigo).where(OAuthCodigo.usuario_id == u.id))
        elif a.cmd == "perfil":
            u.perfil = a.perfil
            encerra_sessoes_do_usuario(db, u.id)
        db.commit()
    print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
