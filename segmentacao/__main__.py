"""python -m segmentacao <comando>

  atualizar [--max-consultas N]   consulta até N CNPJs pendentes (por impacto) e reclassifica (padrão N=600)
  cadastro  [--max-consultas N]   só consulta o cadastro (sem reclassificar)
  classificar                     só reclassifica com o cache atual (sem rede)
  status                          mostra a cobertura gravada
"""
import argparse
import json
import sys

from . import pipeline


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="segmentacao")
    sub = p.add_subparsers(dest="cmd", required=True)
    for nome in ("atualizar", "cadastro"):
        s = sub.add_parser(nome)
        s.add_argument("--max-consultas", type=int, default=600)
    sub.add_parser("classificar")
    sub.add_parser("status")
    a = p.parse_args(argv)
    if a.cmd == "status":
        print(pipeline.STATUS.read_text(encoding="utf-8") if pipeline.STATUS.is_file() else "{}")
        return 0
    if a.cmd == "classificar":
        pipeline.executar(0)
        return 0
    if a.cmd == "cadastro":
        c = pipeline.Cadastro(pipeline.CADASTRO)
        alvo = [x for t in pipeline.ranking(pipeline.le_matriz()) for x in t["cnpjs"]]
        print(f"{len(c.pendentes(alvo))} CNPJs pendentes; consultando até {a.max_consultas}")
        c.atualizar(alvo, a.max_consultas)
        print(json.dumps(c.stats))
        return 0
    pipeline.executar(a.max_consultas)
    return 0


if __name__ == "__main__":
    sys.exit(main())
