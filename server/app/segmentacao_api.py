"""Segmentação de Mercado: correções manuais por cliente, gravadas no PostgreSQL (nunca no GitHub).

  GET    /api/segmentacao/correcoes            todas as correções vigentes + permissão de edição do usuário
  PUT    /api/segmentacao/correcoes/{raiz}     define/altera a correção  {"segmento": "...", "observacao": "..."}
  DELETE /api/segmentacao/correcoes/{raiz}     remove a correção (o cliente volta ao segmento automático)
  GET    /api/segmentacao/historico/{raiz}     trilha de auditoria do cliente (mais recente primeiro)

A chave é o CNPJ raiz: a correção vale mesmo que o cliente emplaque de novo, e sempre vence o automático.
Leitura: admin, gestor, vendedor. Escrita: admin e gestor, só pelo próprio painel (cabeçalho X-Torre-Acao + Origin).
"""
from __future__ import annotations

import json
import re

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from segmentacao.catalogo import NAO_IDENTIFICADO, SEGMENTOS

from .models import SegmentacaoCorrecao, SegmentacaoHistorico, agora

PERFIS_LEITURA = ("admin", "gestor", "vendedor")
PERFIS_EDICAO = ("admin", "gestor")
RE_RAIZ = re.compile(r"^\d{8}$")
MAX_OBS = 500


def _iso(d):
    return d.isoformat() if d is not None else None


def registrar(app, cfg, db, usuario, host_publico) -> None:
    def quem(req: Request, edicao: bool = False):
        if host_publico(req):
            return None, JSONResponse({"erro": "indisponível"}, status_code=404)
        u = usuario(req)
        if u is None:
            return None, JSONResponse({"erro": "não autenticado"}, status_code=401)
        if u.perfil not in (PERFIS_EDICAO if edicao else PERFIS_LEITURA):
            return None, JSONResponse({"erro": "sem permissão"}, status_code=403)
        return u, None

    def mesma_origem(req: Request) -> bool:
        if req.headers.get("x-torre-acao") != "1":
            return False
        origem = req.headers.get("origin")
        if origem:
            return origem.split("://", 1)[-1].split("/", 1)[0].lower() == req.headers.get("host", "").lower()
        return True

    def item(c: SegmentacaoCorrecao) -> dict:
        return {"s": c.segmento, "o": c.observacao or "", "por": c.por, "em": _iso(c.em), "v": c.versao}

    @app.get("/api/segmentacao/correcoes")
    def lista(req: Request):
        u, erro = quem(req)
        if erro:
            return erro
        with db() as s:
            rows = s.scalars(select(SegmentacaoCorrecao)).all()
            corpo = {"correcoes": {r.raiz: item(r) for r in rows}, "total": len(rows),
                     "pode_editar": u.perfil in PERFIS_EDICAO, "segmentos": list(SEGMENTOS)}
        return JSONResponse(corpo, headers={"Cache-Control": "no-store"})

    @app.put("/api/segmentacao/correcoes/{raiz}")
    async def define(req: Request, raiz: str):
        u, erro = quem(req, edicao=True)
        if erro:
            return erro
        if not mesma_origem(req):
            return JSONResponse({"erro": "origem não permitida"}, status_code=403)
        if not RE_RAIZ.match(raiz):
            return JSONResponse({"erro": "CNPJ raiz deve ter 8 dígitos"}, status_code=422)
        try:
            corpo = json.loads((await req.body())[:4000] or b"{}")
        except ValueError:
            return JSONResponse({"erro": "json inválido"}, status_code=400)
        seg = str(corpo.get("segmento", "")).strip()
        obs = str(corpo.get("observacao", "") or "").strip()[:MAX_OBS]
        if seg not in SEGMENTOS:
            return JSONResponse({"erro": "segmento inválido", "segmentos": list(SEGMENTOS)}, status_code=422)
        try:
            with db() as s:
                atual = s.get(SegmentacaoCorrecao, raiz, with_for_update=True)
                if atual is not None and atual.segmento == seg and (atual.observacao or "") == obs:
                    return {"ok": True, "alterado": False, "correcao": item(atual)}
                anterior = atual.segmento if atual is not None else None
                if atual is None:
                    atual = SegmentacaoCorrecao(raiz=raiz, segmento=seg, observacao=obs, por=u.login, em=agora(), versao=1)
                    s.add(atual)
                    acao = "definir"
                else:
                    atual.segmento, atual.observacao, atual.por, atual.em = seg, obs, u.login, agora()
                    atual.versao = (atual.versao or 1) + 1
                    acao = "alterar"
                s.add(SegmentacaoHistorico(raiz=raiz, acao=acao, segmento_anterior=anterior, segmento_novo=seg,
                                           observacao=obs, usuario=u.login, em=atual.em))
                s.flush()
                resp = item(atual)
        except IntegrityError:
            return JSONResponse({"erro": "outra alteração simultânea neste cliente; tente de novo"}, status_code=409)
        return {"ok": True, "alterado": True, "correcao": resp}

    @app.delete("/api/segmentacao/correcoes/{raiz}")
    def remove(req: Request, raiz: str):
        u, erro = quem(req, edicao=True)
        if erro:
            return erro
        if not mesma_origem(req):
            return JSONResponse({"erro": "origem não permitida"}, status_code=403)
        if not RE_RAIZ.match(raiz):
            return JSONResponse({"erro": "CNPJ raiz deve ter 8 dígitos"}, status_code=422)
        with db() as s:
            atual = s.get(SegmentacaoCorrecao, raiz, with_for_update=True)
            if atual is None:
                return {"ok": True, "removida": False}
            s.add(SegmentacaoHistorico(raiz=raiz, acao="remover", segmento_anterior=atual.segmento, segmento_novo=None,
                                       observacao="", usuario=u.login, em=agora()))
            s.delete(atual)
        return {"ok": True, "removida": True}

    @app.get("/api/segmentacao/historico/{raiz}")
    def historico(req: Request, raiz: str):
        u, erro = quem(req)
        if erro:
            return erro
        if not RE_RAIZ.match(raiz):
            return JSONResponse({"erro": "CNPJ raiz deve ter 8 dígitos"}, status_code=422)
        with db() as s:
            rows = s.scalars(select(SegmentacaoHistorico).where(SegmentacaoHistorico.raiz == raiz)
                             .order_by(SegmentacaoHistorico.id.desc()).limit(50)).all()
            corpo = {"raiz": raiz, "historico": [{"id": r.id, "acao": r.acao, "de": r.segmento_anterior, "para": r.segmento_novo,
                                                  "obs": r.observacao or "", "por": r.usuario, "em": _iso(r.em)} for r in rows]}
        return JSONResponse(corpo, headers={"Cache-Control": "no-store"})
