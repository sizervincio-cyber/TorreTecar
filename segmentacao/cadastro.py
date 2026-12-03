"""Cache persistente do cadastro por ESTABELECIMENTO (CNPJ de 14 dígitos), consultado na BrasilAPI (gratuita).

- Só dados da empresa: sem sócios, telefones, e-mails ou logradouro.
- Incremental: nunca consulta de novo o que já está no cache (renova só após `RENOVAR_DIAS`, e só se sobrar orçamento).
- Ordem por impacto (mais emplacamentos primeiro) e orçamento por execução (`max_consultas`): cada rodada avança.
- Ritmo conservador de 1 consulta por segundo, com recuo em 429/erro. Custo zero, sem chave de API.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

URL = "https://brasilapi.com.br/api/cnpj/v1/{}"
UA = "torre-segmentacao/1.0"
RENOVAR_DIAS = 365           # CNAE muda raramente
RETENTAR_SEM_DADOS_DIAS = 30  # CNPJ não encontrado: tenta de novo depois
PASSO_S = 1.0


def recorte(o: dict) -> dict:
    return {
        "razao_social": o.get("razao_social"), "nome_fantasia": o.get("nome_fantasia"),
        "situacao": o.get("descricao_situacao_cadastral"), "matriz": o.get("identificador_matriz_filial") == 1,
        "cnae": o.get("cnae_fiscal"), "cnae_desc": o.get("cnae_fiscal_descricao"),
        "cnaes_sec": [c.get("codigo") for c in (o.get("cnaes_secundarios") or []) if c.get("codigo")],
        "natureza_id": o.get("codigo_natureza_juridica"), "natureza": o.get("natureza_juridica"),
    }


class Cadastro:
    def __init__(self, caminho: Path):
        self.caminho = Path(caminho)
        self.dados: dict[str, dict] = {}
        if self.caminho.is_file():
            self.dados = json.loads(self.caminho.read_text(encoding="utf-8")).get("cnpjs", {})
        self.stats = {"consultas": 0, "erros": 0, "nao_encontrado": 0, "http_429": 0, "bytes": 0, "cache": 0}

    def salvar(self) -> None:
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.caminho.with_suffix(".tmp")
        tmp.write_text(json.dumps({"versao": 1, "atualizado_em": date.today().isoformat(), "cnpjs": self.dados},
                                  ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")
        tmp.replace(self.caminho)

    def vigente(self, cnpj: str, hoje: date | None = None) -> bool:
        e = self.dados.get(cnpj)
        if not e:
            return False
        hoje = hoje or date.today()
        dias = RETENTAR_SEM_DADOS_DIAS if e.get("sem_dados") else RENOVAR_DIAS
        try:
            return date.fromisoformat(e.get("consultado_em", "1970-01-01")) + timedelta(days=dias) > hoje
        except ValueError:
            return False

    def pendentes(self, cnpjs_por_impacto: list[str]) -> list[str]:
        """Primeiro quem nunca foi consultado (por impacto), depois quem venceu a validade."""
        novos = [c for c in cnpjs_por_impacto if c not in self.dados]
        vencidos = [c for c in cnpjs_por_impacto if c in self.dados and not self.vigente(c)]
        return novos + vencidos

    def consulta(self, cnpj: str, passo_s: float = PASSO_S) -> dict | None:
        for tent in range(4):
            time.sleep(passo_s)
            req = urllib.request.Request(URL.format(cnpj), headers={"User-Agent": UA, "Accept": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=40) as r:
                    raw = r.read()
                self.stats["consultas"] += 1
                self.stats["bytes"] += len(raw)
                self.dados[cnpj] = {**recorte(json.loads(raw)), "consultado_em": date.today().isoformat()}
                return self.dados[cnpj]
            except urllib.error.HTTPError as e:
                self.stats["consultas"] += 1
                if e.code == 404:
                    self.stats["nao_encontrado"] += 1
                    self.dados[cnpj] = {"sem_dados": True, "consultado_em": date.today().isoformat()}
                    return self.dados[cnpj]
                if e.code == 429:
                    self.stats["http_429"] += 1
                    time.sleep(20 * (tent + 1))
                    continue
                self.stats["erros"] += 1
                time.sleep(5)
            except Exception:  # rede instável: recua e tenta de novo
                self.stats["erros"] += 1
                time.sleep(5)
        return None

    def atualizar(self, cnpjs_por_impacto: list[str], max_consultas: int, salvar_a_cada: int = 25, log=print) -> int:
        alvo = self.pendentes(cnpjs_por_impacto)[:max_consultas]
        feitos = 0
        for i, c in enumerate(alvo, 1):
            if self.consulta(c) is not None:
                feitos += 1
            if i % salvar_a_cada == 0:
                self.salvar()
                log(f"  {i}/{len(alvo)} {self.stats}")
        self.salvar()
        return feitos
