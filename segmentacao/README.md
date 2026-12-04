# Segmentação de Mercado

Troca o antigo "Perfil" visível por **Segmentação de Mercado** (20 categorias, a última é "Não identificado"; CEASA e Líquidos entraram em 04/12/2026).
Porte comercial (Varejo/Regional/Frotista), score, quadrantes e Classe MBB continuam calculados como antes.

## Como o segmento de um cliente é definido

```
segmento efetivo = correção manual (PostgreSQL)  ??  classificação automática (segmentos_auto.json)  ??  Não identificado
```

- A chave é o **CNPJ raiz** (8 dígitos). A correção manual vale mesmo que o cliente emplaque de novo.
- Automático: regras determinísticas em Python (`regras.py`), sem IA e sem API paga. Evidências por família:
  natureza jurídica, CNAE (conferido contra IBGE/CONCLA), razão social, CRM (só como indício) e vendedor na matriz.
  A classificação sai por estabelecimento (CNPJ de 14 dígitos) e é consolidada por raiz ponderando pelo volume.
- Transportadora genérica (CNAE 4930-2/01, 4930-2/02, 5250-8/04...) **não** vira "Carga geral" sozinha: fica
  "Não identificado" com o motivo e a fila de revisão manual.
- Confiança: Alta, Média ou Não identificado. Cada item guarda origem (CNAE, razão social...) e motivo.
- Versão da regra em `REGRA_VERSAO` (`regras.py`); aparece na tela e em `segmentos_auto.json`.

## Arquivos

| Arquivo | O que é | Vai para o GitHub | Servido na web |
|---|---|---|---|
| `Analityc share/segmentacao/cadastro_cnpj.json` | cache do cadastro público por CNPJ14 | sim | não |
| `Analityc share/segmentacao/segmentos_auto.json` | resultado automático por raiz | sim | sim |
| `Analityc share/segmentacao/status.json` | cobertura (clientes e volume) | sim | sim |
| tabela `segmentacao_correcoes` | correção manual vigente | **não** | via `/api/segmentacao/correcoes` |
| tabela `segmentacao_historico` | trilha de auditoria (quem, quando, de, para) | **não** | via `/api/segmentacao/historico/{raiz}` |

## Rotina (custo zero)

```
python -m segmentacao atualizar --max-consultas 600   # consulta pendentes por impacto e reclassifica
python -m segmentacao classificar                     # só reclassifica com o cache atual (sem rede)
python -m segmentacao status
```

- Fonte: BrasilAPI (gratuita, sem chave), 1 consulta por segundo, só dados da empresa.
- Incremental: CNPJ novo primeiro, ordenado por volume; renova após 365 dias; "não encontrado" tenta de novo após 30.
- `segmentos_auto.json` só é regravado quando o conteúdo muda (sem commit à toa).
- GitHub Actions: `.github/workflows/segmentacao-sync.yml` (ligar com a variável `SEGMENTACAO_SCHEDULER_ENABLED=true`).

## Correções na tela

- Onde: **somente no Customer 360** (editor do cliente). A página **Clientes** só exibe o segmento na carteira (somente leitura) e a subpágina **Segmentação de mercado** lista quem corrigir primeiro, com o botão que abre o Customer 360.
- Quem edita: `admin` e `gestor`. `vendedor` consulta. `simulacao` não acessa.
- "Voltar ao automático" remove a correção; o histórico é mantido (append-only).
- Importar correções já validadas, sem passar pelo GitHub:

```
python -m server.app.cli segmentacao-importar --arquivo correcoes.json --login <usuario> [--simular]
```

Formato: `{"itens": {"<raiz8>": {"segmento_correto": "Mineração", "observacao": "..."}}}` ou `{"<raiz8>": "Mineração"}`.
É idempotente. Mantenha o arquivo fora do repositório.

## Tabela "Comportamento por segmento de mercado" (Clientes › Segmentação de mercado)

Clientes, % clientes, emplacamentos, % do mercado (com e sem intermediários), veículos por cliente, MB e share MB,
clientes MB, marca líder, subsegmento predominante, % recorrentes, ciclo mediano e evolução anual dos últimos anos
completos (histórico inteiro, ignora o período do filtro). Concessionárias, Revendas, Locadoras e Implementadoras
são marcadas como **intermediários** e ficam fora do "% mercado final".

## Reverter

- Regra: voltar `regras.py` ao commit anterior e rodar `python -m segmentacao classificar`.
- Migração: `alembic -c server/alembic.ini downgrade 0003` remove só as duas tabelas de segmentação.
- Tela: na página Clientes só a coluna Perfil da carteira foi trocada por Segmento de mercado; o restante (filtros, Mekko, quadrantes) segue como antes. Reverter = desfazer as alterações de `Analitycmbb.html`.
