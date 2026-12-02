# Referências de TCO de caminhões na Torre Tecar

> Levantamento de tudo que existe no repositório sobre TCO (custo total de propriedade) de caminhões: fontes, premissas, catálogo de veículos, metodologia, resultado com premissas padrão e inconsistências encontradas.
> Data do levantamento: 02/12/2026 · Base: branch `claude/gallant-cray-wiyjqw`.

---

## 1) TL;DR

- A Torre tem **3 motores de TCO** com a mesma lógica (mês a mês, financiamento por veículo, depreciação composta): `tco-simulador.html` (interno, completo), `simule.html` (público, via QR Code) e `trucktest-engine.js` (Truck Test 2.0, com 3 cenários).
- O catálogo de referência tem **27 veículos** (6 Mercedes-Benz e 21 concorrentes) e uma **matriz de 37 pares** de competição.
- Os números estão marcados no código como **"DADOS-BASE (DEMONSTRAÇÃO)"**. O consumo (km/L) foi parametrizado em **08/10/2026** com o comparativo mensal informado pela gestão. Preço, manutenção, disponibilidade e depreciação **não têm fonte citada**.
- Rodando o motor com as premissas padrão: **MB vence 21 pares, perde 13 e empata 3**. Os pontos fracos estão no 6x4 (Actros 2651 perde para FH 540 e R560) e no 6x2 contra Scania R460 e Volvo FH.
- Há **divergências entre os três simuladores** (taxa de juros, diesel, potência do Actros 2651, componentes incluídos). O mesmo par pode dar resultado diferente em cada ferramenta.

---

## 2) Mapa de fontes

| Arquivo | Papel | Acesso | O que contém de TCO |
|---|---|---|---|
| `tco-simulador.html` | TCO Engine interno (motor de referência) | Somente com sessão (`server/app/site.py`) | Catálogo `VEHICLES`, matriz `MATRIX`, `GLOBAL_DEFAULTS`, 13 componentes, financiamento com carência, liquidez na revenda, importação XLSX |
| `simule.html` | Simulador público para clientes (QR Code) | Público | Catálogo `MB` (6 modelos com ficha técnica), wizard de 5 passos, captura de lead (`/api/leads`) |
| `trucktest-engine.js` | Truck Test 2.0: teste comparativo + TCO | Somente com sessão | Motor portado do simulador, 3 cenários (conservador, realista, otimista), sensibilidade, R$/km por componente, valor de 0,1 km/L |
| `trucktest.html`, `trucktest-report.js` | Coleta e relatório do Truck Test | Somente com sessão | Formulários de baseline, TCO e saída |
| `trucktest-exemplo.json`, `trucktest-testes.json`, `trucktest-modelo.xlsx` | Exemplo e testes do Truck Test | Interno | Casos de teste com premissas preenchidas |
| `BASE_CONHECIMENTO_SENIOR_..._DOSSIE_TECNICO_INTEGRAL.md` (seção 10) | Metodologia conceitual | Interno | Fórmulas de TCO, ROI, payback, regras de modelagem, KPIs do teste |
| `QR - Simulador TCO Tecar.png/.svg` | QR Code impresso | Público | Aponta para o `simule.html` |
| `docs/superpowers/plans/2026-11-05-torre-backend-vps.md` | Plano do backend | Interno | Rotas protegidas, tabela `tecar-tco-leads` → `leads` |
| `instaladores/codex/skills/torre-relatorios/SKILL.md` | Skill de relatórios | Interno | TCO como tipo de relatório no padrão visual da Torre |

> Não foram encontrados dados de TCO no `mcp_torre` nem no `Analityc share` (que tratam de emplacamentos, share e licitações).

---

## 3) Metodologia (fórmulas)

### 3.1 Dossiê técnico (conceito)

```text
TCO do ciclo = aquisição líquida + custo financeiro + combustível + ARLA 32
             + manutenção + pneus + seguros + tributos/licenças
             + motoristas/treinamento + indisponibilidade
             - valor de revenda líquido

Economia anual = TCO anual da alternativa atual - TCO anual da proposta
ROI            = ganho líquido acumulado / investimento incremental
Payback        = investimento incremental / economia mensal média
```

Regras do dossiê: mesmo horizonte, km, carga e rota para todas as alternativas; três cenários; sensibilidade para diesel, km/mês, revenda e dias parados; não comparar preço de chassi sem equalizar implemento e serviços.

### 3.2 Motor implementado (`tco-simulador.html`, função `simulate`)

| Componente | Chave | Cálculo mensal |
|---|---|---|
| Aquisição | `aq` | Entrada no mês 0 + amortização do financiamento (Price) |
| Juros | `ju` | Saldo × taxa mensal; carência capitalizada ou paga só juros (até 36 meses) |
| Diesel | `di` | (km efetivo ÷ km/L) × diesel × (1 + inflação)^mês |
| ARLA 32 | `ar` | Litros de diesel × % ARLA × preço ARLA (corrigido pela inflação do diesel) |
| Manutenção | `ma` | km efetivo × R$/km |
| Pneus | `pn` | Troca de jogo quando o km acumulado cruza a vida útil; alterna recapagens |
| Administrativo | `ad` | R$/mês fixo |
| Telemetria | `te` | R$/mês fixo |
| IPVA | `ip` | % a.a. sobre valor de mercado do ano (ou aquisição) ÷ 12 |
| Seguro | `se` | % a.a. sobre valor de mercado do ano ou valor fixo ÷ 12 |
| Custo de parada | `pa` | Dias operacionais × (1 − disponibilidade) × receita/dia × margem |
| Valor residual | `re` | Preço × depreciação composta, menos deságio e custo de venda (abate o TCO) |
| Liquidez e aplicação | `li` | Ganho financeiro dos dias a menos para vender o usado e da diferença de preço aplicada (só à vista) |

```text
km efetivo   = km planejado × disponibilidade mecânica
TCO          = preço + juros + opex − residual − liquidez − aplicação
TCO/km       = TCO ÷ (km efetivo × horizonte)
Empate       = diferença dentro de ±1% (parâmetro "empate")
```

### 3.3 Truck Test 2.0 (cenários)

| Cenário | Ajustes sobre o realista |
|---|---|
| Conservador | km/L MB = mínimo medido nos trechos carregados (ou −5%); residual −5 p.p.; depreciação +1 p.p.; disponibilidade MB igualada à do concorrente; km/L do concorrente +3%; diesel +10% |
| Realista | km/L MB ponderado pelo mix carregado/vazio (Fleetboard) ou medido na bomba |
| Otimista | km/L MB = máximo medido nos trechos carregados (ou +5%) |

---

## 4) Premissas globais padrão

| Premissa | `tco-simulador.html` | `simule.html` | `trucktest-engine.js` |
|---|---:|---:|---:|
| Km por mês | 10.000 | 10.000 | informado no teste |
| Horizonte | 60 meses | escolha do cliente | 60 meses |
| Dias operacionais/mês | 25 | não usa | 25 |
| Diesel | **R$ 6,20/L** | **R$ 6,45/L** | informado |
| Inflação do diesel | 5% a.a. | 5% a.a. | 5% a.a. |
| ARLA 32 | R$ 3,50/L | R$ 3,50/L | R$ 3,50/L |
| Custo de oportunidade | 10,5% a.a. | não usa | 10,5% a.a. |
| Receita potencial/mês | R$ 85.000 | não usa | informada |
| Margem de contribuição | 35% | não usa | 35% |
| Deságio na revenda | 5% | não usa | 5% |
| Custo de venda | 3% | não usa | 3% |
| Financiamento padrão | Entrada 20%, 60 meses, **14% a.a.** (MB **12,5% a.a.**) | Entrada 0%, 60 meses, **1,35% a.m.** | Entrada 0%, 60 meses, **1,35% a.m.**, carência 3 meses |
| IPVA / Seguro | 1,5% / 3,0 a 3,4% | 1,5% / 3,2% | 1,5% / 3,2% MB e 3,3% concorrente |

---

## 5) Catálogo de veículos (`VEHICLES` em `tco-simulador.html`)

Consumo parametrizado em 08/10/2026 pelas médias do comparativo mensal da gestão: 6x2 (Scania Super 460 2,67 · Volvo FH 500 2,56 · FH 460 2,53 · Actros 2553 2,44) e 6x4 (Scania Super 560 2,48 · FH 540 2,39 · Actros 2653 2,25 · S-Way 540 2,22 · XF 530 2,17 · Meteor 29.530 2,12).

| ID | Marca | Modelo | Tração | cv | Aplicação | Preço | km/L | ARLA % | Manut. R$/km | Deprec. % a.a. | Disp. % | Dias p/ vender | Seguro % | IPVA % | Taxa % a.a. |
|---|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| a2651 | M.BENZ | ACTROS 2651S | 6x4 | 510 | Rodotrem/Bitrem | R$ 1.150.000 | 2,05 | 6,0 | 0,28 | 9,0 | 96 | 35 | 3,2 | 1,5 | 12,5 |
| a2653 | M.BENZ | ACTROS 2653S | 6x4 | 530 | Rodotrem/Bitrem | R$ 1.190.000 | 2,25 | 6,0 | 0,28 | 9,0 | 96 | 35 | 3,2 | 1,5 | 12,5 |
| a2548 | M.BENZ | ACTROS 2548S | 6x2 | 480 | Carreta LS | R$ 1.020.000 | 2,30 | 5,5 | 0,25 | 9,0 | 96 | 40 | 3,1 | 1,5 | 12,5 |
| a2553 | M.BENZ | ACTROS 2553S | 6x2 | 530 | Carreta LS | R$ 1.080.000 | 2,44 | 5,5 | 0,25 | 9,0 | 96 | 40 | 3,1 | 1,5 | 12,5 |
| ax2545 | M.BENZ | AXOR 2545 S | 6x2 | 450 | Carreta LS | R$ 890.000 | 2,25 | 5,5 | 0,26 | 10,0 | 95 | 45 | 3,1 | 1,5 | 12,5 |
| at3033 | M.BENZ | ATEGO 3033CE | 8x2 | 330 | Rígido 8x2 | R$ 640.000 | 2,90 | 5,0 | 0,21 | 10,0 | 95 | 45 | 3,0 | 1,5 | 12,5 |
| fh540 | VOLVO | FH 540 6X4T | 6x4 | 540 | Rodotrem/Bitrem | R$ 1.180.000 | 2,39 | 6,0 | 0,30 | 9,0 | 95 | 45 | 3,3 | 1,5 | 14,0 |
| fh460 | VOLVO | FH 460 6X2T | 6x2 | 460 | Carreta LS | R$ 1.040.000 | 2,53 | 5,5 | 0,27 | 9,0 | 95 | 50 | 3,2 | 1,5 | 14,0 |
| fh500 | VOLVO | FH 500 6X2T | 6x2 | 500 | Carreta LS | R$ 1.090.000 | 2,56 | 5,5 | 0,27 | 9,0 | 95 | 50 | 3,2 | 1,5 | 14,0 |
| r560 | SCANIA | R560 A6X4 | 6x4 | 560 | Rodotrem/Bitrem | R$ 1.230.000 | 2,48 | 6,5 | 0,30 | 9,0 | 96 | 30 | 3,3 | 1,5 | 14,0 |
| r540 | SCANIA | R540 A6X4 | 6x4 | 540 | Rodotrem/Bitrem | R$ 1.180.000 | 2,00 | 6,5 | 0,30 | 9,0 | 95 | 40 | 3,3 | 1,5 | 14,0 |
| r500 | SCANIA | R500 A6X4 | 6x4 | 500 | Rodotrem/Bitrem | R$ 1.130.000 | 2,05 | 6,5 | 0,30 | 9,0 | 95 | 45 | 3,3 | 1,5 | 14,0 |
| r450 | SCANIA | R450 A6X2 | 6x2 | 450 | Carreta LS | R$ 1.050.000 | 2,20 | 6,0 | 0,28 | 9,0 | 95 | 45 | 3,2 | 1,5 | 14,0 |
| r460 | SCANIA | R460 A6X2 | 6x2 | 460 | Carreta LS | R$ 1.080.000 | 2,67 | 6,0 | 0,28 | 9,0 | 95 | 45 | 3,2 | 1,5 | 14,0 |
| g370 | SCANIA | G370 A6X2 | 6x2 | 370 | Carreta LS | R$ 920.000 | 2,35 | 5,5 | 0,26 | 10,0 | 94 | 55 | 3,2 | 1,5 | 14,0 |
| xf530 | DAF | XF FTT 530 | 6x4 | 530 | Rodotrem/Bitrem | R$ 1.120.000 | 2,17 | 6,0 | 0,30 | 10,0 | 94 | 60 | 3,3 | 1,5 | 14,0 |
| xf480 | DAF | XF FTS 480 | 6x2 | 480 | Carreta LS | R$ 1.010.000 | 2,22 | 6,0 | 0,28 | 10,0 | 94 | 65 | 3,3 | 1,5 | 14,0 |
| vw29530 | VW | 29.530 MTM 6X4 | 6x4 | 530 | Rodotrem/Bitrem | R$ 980.000 | 2,12 | 6,5 | 0,32 | 11,0 | 93 | 70 | 3,4 | 1,5 | 14,0 |
| vw28480 | VW | 28.480 MTM 6X2 | 6x2 | 480 | Carreta LS | R$ 900.000 | 2,15 | 6,0 | 0,30 | 11,0 | 93 | 70 | 3,4 | 1,5 | 14,0 |
| vw25480 | VW | 25.480 CTM 6X2 | 6x2 | 480 | Carreta LS | R$ 870.000 | 2,18 | 6,0 | 0,30 | 11,0 | 93 | 70 | 3,4 | 1,5 | 14,0 |
| sw540 | IVECO | S-WAY 540-6X4 | 6x4 | 540 | Rodotrem/Bitrem | R$ 1.060.000 | 2,22 | 6,5 | 0,30 | 11,0 | 93 | 75 | 3,4 | 1,5 | 14,0 |
| sw480 | IVECO | S-WAY 480-6X2 | 6x2 | 480 | Carreta LS | R$ 970.000 | 2,18 | 6,0 | 0,28 | 11,0 | 93 | 75 | 3,4 | 1,5 | 14,0 |
| vw30320 | VW | 30.320 CRM 8X2 | 8x2 | 320 | Rígido 8x2 | R$ 620.000 | 2,80 | 5,0 | 0,23 | 11,0 | 93 | 60 | 3,1 | 1,5 | 14,0 |
| p320 | SCANIA | P320 B8X2 | 8x2 | 320 | Rígido 8x2 | R$ 660.000 | 2,75 | 5,0 | 0,23 | 10,0 | 94 | 55 | 3,1 | 1,5 | 14,0 |
| vm360 | VOLVO | VM 360 8X2 R | 8x2 | 360 | Rígido 8x2 | R$ 650.000 | 2,85 | 5,0 | 0,23 | 10,0 | 94 | 55 | 3,1 | 1,5 | 14,0 |
| cf310 | DAF | CF FAC 310 | 8x2 | 310 | Rígido 8x2 | R$ 630.000 | 2,82 | 5,0 | 0,23 | 10,0 | 93 | 65 | 3,1 | 1,5 | 14,0 |

### 5.1 Ficha técnica dos Mercedes-Benz (`simule.html`)

| Modelo | Tração | Motor | Câmbio | Aplicação |
|---|---|---|---|---|
| Actros 2653 S | 6x4 | OM 471 · 530 cv · 2.600 Nm | PowerShift 3 Advanced | Bitrem, rodotrem e composições pesadas |
| Actros 2651 S | 6x4 | OM 460 · 495 cv · 2.400 Nm | PowerShift 3 Advanced | Bitrem e rodotrem |
| Actros 2553 S | 6x2 | OM 471 · 530 cv · 2.600 Nm | PowerShift 3 Advanced | Carreta LS e rodoviário longo |
| Actros 2548 S | 6x2 | OM 460 · 476 cv · 2.300 Nm | PowerShift 3 Advanced | Carreta LS |
| Axor 2545 S | 6x2 | OM 460 · 449 cv · 2.200 Nm | PowerShift 3 Advanced | Carreta LS e graneleiro |
| Atego 3033 CE | 8x2 | OM 926 · 321 cv · 1.250 Nm | PowerShift 3 Advanced | Rígido 8x2, distribuição e construção |

---

## 6) Matriz de competição (`MATRIX`)

Pares definidos como "clientes reais que compraram os dois modelos".

| Mercedes-Benz | Concorrentes habilitados |
|---|---|
| Actros 2651S / 2653S (6x4) | Volvo FH 540 · Scania R560, R540, R500 · DAF XF FTT 530 · VW 29.530 · Iveco S-Way 540 |
| Actros 2548S / 2553S (6x2) | Volvo FH 460, FH 500 · Scania R450, R460 · Iveco S-Way 480 · DAF XF FTS 480 · VW 28.480 |
| Axor 2545 S (6x2) | Volvo FH 460 · Scania R450, G370 · VW 28.480, 25.480 |
| Atego 3033CE (8x2) | VW 30.320 · Scania P320 · Volvo VM 360 · DAF CF FAC 310 |

---

## 7) Resultado com as premissas padrão (motor `tco-simulador.html`)

Premissas: seção 4 (coluna do simulador interno), 60 meses, todos os componentes ligados, pneus/administrativo/telemetria zerados (padrão do catálogo). Diferença positiva = MB mais caro. Empate = ±1%.

**Placar: MB vence 21 · perde 13 · empata 3 (de 37 pares).**

| Mercedes-Benz | Concorrente | TCO MB (60m) | TCO concorrente | MB R$/km | Conc. R$/km | Diferença MB vs conc. | Leitura |
|---|---|---:|---:|---:|---:|---:|---|
| ACTROS 2651S | VOLVO FH 540 6X4T | R$ 3.285.370 | R$ 3.077.044 | 5,70 | 5,40 | +6,8% | MB perde |
| ACTROS 2651S | SCANIA R560 A6X4 | R$ 3.287.179 | R$ 3.065.588 | 5,71 | 5,32 | +7,2% | MB perde |
| ACTROS 2651S | SCANIA R540 A6X4 | R$ 3.286.275 | R$ 3.419.608 | 5,71 | 6,00 | -3,9% | MB vence |
| ACTROS 2651S | SCANIA R500 A6X4 | R$ 3.285.370 | R$ 3.322.968 | 5,70 | 5,83 | -1,1% | MB vence |
| ACTROS 2651S | DAF XF FTT 530 | R$ 3.282.648 | R$ 3.223.000 | 5,70 | 5,71 | +1,9% | MB perde |
| ACTROS 2651S | VW 29.530 MTM 6X4 | R$ 3.280.827 | R$ 3.175.425 | 5,70 | 5,69 | +3,3% | MB perde |
| ACTROS 2651S | IVECO S-WAY 540-6X4 | R$ 3.279.915 | R$ 3.156.488 | 5,69 | 5,66 | +3,9% | MB perde |
| ACTROS 2653S | VOLVO FH 540 6X4T | R$ 3.139.805 | R$ 3.077.044 | 5,45 | 5,40 | +2,0% | MB perde |
| ACTROS 2653S | SCANIA R560 A6X4 | R$ 3.141.676 | R$ 3.065.588 | 5,45 | 5,32 | +2,5% | MB perde |
| ACTROS 2653S | SCANIA R540 A6X4 | R$ 3.140.741 | R$ 3.419.608 | 5,45 | 6,00 | -8,2% | MB vence |
| ACTROS 2653S | SCANIA R500 A6X4 | R$ 3.139.805 | R$ 3.322.968 | 5,45 | 5,83 | -5,5% | MB vence |
| ACTROS 2653S | DAF XF FTT 530 | R$ 3.136.988 | R$ 3.223.000 | 5,45 | 5,71 | -2,7% | MB vence |
| ACTROS 2653S | VW 29.530 MTM 6X4 | R$ 3.135.104 | R$ 3.175.425 | 5,44 | 5,69 | -1,3% | MB vence |
| ACTROS 2653S | IVECO S-WAY 540-6X4 | R$ 3.134.159 | R$ 3.156.488 | 5,44 | 5,66 | -0,7% | Empate técnico |
| ACTROS 2548S | VOLVO FH 460 6X2T | R$ 2.922.639 | R$ 2.826.333 | 5,07 | 4,96 | +3,4% | MB perde |
| ACTROS 2548S | VOLVO FH 500 6X2T | R$ 2.922.639 | R$ 2.853.192 | 5,07 | 5,01 | +2,4% | MB perde |
| ACTROS 2548S | SCANIA R450 A6X2 | R$ 2.923.442 | R$ 3.090.509 | 5,08 | 5,42 | -5,4% | MB vence |
| ACTROS 2548S | SCANIA R460 A6X2 | R$ 2.923.442 | R$ 2.787.652 | 5,08 | 4,89 | +4,9% | MB perde |
| ACTROS 2548S | IVECO S-WAY 480-6X2 | R$ 2.918.610 | R$ 3.085.622 | 5,07 | 5,53 | -5,4% | MB vence |
| ACTROS 2548S | DAF XF FTS 480 | R$ 2.920.225 | R$ 3.064.837 | 5,07 | 5,43 | -4,7% | MB vence |
| ACTROS 2548S | VW 28.480 MTM 6X2 | R$ 2.919.418 | R$ 3.054.098 | 5,07 | 5,47 | -4,4% | MB vence |
| ACTROS 2553S | VOLVO FH 460 6X2T | R$ 2.871.637 | R$ 2.826.333 | 4,99 | 4,96 | +1,6% | MB perde |
| ACTROS 2553S | VOLVO FH 500 6X2T | R$ 2.871.637 | R$ 2.853.192 | 4,99 | 5,01 | +0,6% | Empate técnico |
| ACTROS 2553S | SCANIA R450 A6X2 | R$ 2.872.487 | R$ 3.090.509 | 4,99 | 5,42 | -7,1% | MB vence |
| ACTROS 2553S | SCANIA R460 A6X2 | R$ 2.872.487 | R$ 2.787.652 | 4,99 | 4,89 | +3,0% | MB perde |
| ACTROS 2553S | IVECO S-WAY 480-6X2 | R$ 2.867.370 | R$ 3.085.622 | 4,98 | 5,53 | -7,1% | MB vence |
| ACTROS 2553S | DAF XF FTS 480 | R$ 2.869.081 | R$ 3.064.837 | 4,98 | 5,43 | -6,4% | MB vence |
| ACTROS 2553S | VW 28.480 MTM 6X2 | R$ 2.868.226 | R$ 3.054.098 | 4,98 | 5,47 | -6,1% | MB vence |
| AXOR 2545 S | VOLVO FH 460 6X2T | R$ 2.876.031 | R$ 2.826.333 | 5,05 | 4,96 | +1,8% | MB perde |
| AXOR 2545 S | SCANIA R450 A6X2 | R$ 2.876.693 | R$ 3.090.509 | 5,05 | 5,42 | -6,9% | MB vence |
| AXOR 2545 S | VW 28.480 MTM 6X2 | R$ 2.873.375 | R$ 3.054.098 | 5,04 | 5,47 | -5,9% | MB vence |
| AXOR 2545 S | SCANIA G370 A6X2 | R$ 2.875.369 | R$ 2.857.746 | 5,04 | 5,07 | +0,6% | Empate técnico |
| AXOR 2545 S | VW 25.480 CTM 6X2 | R$ 2.873.375 | R$ 2.998.840 | 5,04 | 5,37 | -4,2% | MB vence |
| ATEGO 3033CE | VW 30.320 CRM 8X2 | R$ 2.202.786 | R$ 2.288.959 | 3,86 | 4,10 | -3,8% | MB vence |
| ATEGO 3033CE | SCANIA P320 B8X2 | R$ 2.203.263 | R$ 2.335.977 | 3,87 | 4,14 | -5,7% | MB vence |
| ATEGO 3033CE | VOLVO VM 360 8X2 R | R$ 2.203.263 | R$ 2.274.712 | 3,87 | 4,03 | -3,1% | MB vence |
| ATEGO 3033CE | DAF CF FAC 310 | R$ 2.202.308 | R$ 2.272.189 | 3,86 | 4,07 | -3,1% | MB vence |

**Leitura executiva**

- **Atego 3033CE** vence os 4 pares (3% a 6%), puxado por consumo (2,90 km/L) e manutenção (R$ 0,21/km).
- **Actros 2553S** perde para Scania R460 (+3,0%) e Volvo FH 460 (+1,6%); empata com FH 500. Vence com folga Iveco, DAF, VW e Scania R450.
- **Actros 2651S** é o ponto mais fraco: perde para FH 540 (+6,8%), R560 (+7,2%), S-Way 540 (+3,9%), VW 29.530 (+3,3%) e XF 530 (+1,9%). Na prática, o 2653S é o modelo a defender no 6x4.
- **Atenção:** parte das vitórias contra Scania R540/R500/R450 vem de km/L de concorrente muito baixo (2,00 a 2,20), que **não aparece no comparativo da gestão** (ver seção 8).

---

## 8) Red team: inconsistências e riscos encontrados

| # | Problema | Onde | Impacto | Correção sugerida |
|---|---|---|---|---|
| 1 | Taxa de juros diverge: 12,5%/14% a.a. no interno e 1,35% a.m. (≈17,5% a.a.) no público e no Truck Test | `tco-simulador.html` × `simule.html` × `trucktest-engine.js` | Juros e TCO diferentes para o mesmo par | Centralizar a taxa em um único arquivo de premissas |
| 2 | Diesel diverge: R$ 6,20 × R$ 6,45 | interno × público | Cliente e vendedor veem números diferentes | Mesma fonte e data de referência |
| 3 | Actros 2651S com 510 cv no catálogo e 495 cv (OM 460) na ficha | interno × público | Erro de ficha técnica em material de venda | Validar com a ficha oficial MB |
| 4 | Scania R540 (2,00), R500 (2,05) e R450 (2,20) km/L sem fonte e muito abaixo do R560 (2,48) e R460 (2,67) | `VEHICLES` | Vitórias da MB podem ser artificiais; concorrente contesta | Atualizar com dado medido ou retirar da matriz |
| 5 | Preço, manutenção, disponibilidade, depreciação e dias para vender sem fonte; concorrentes sempre com manutenção e disponibilidade piores | `VEHICLES` | Viés pró-MB que derruba a credibilidade do estudo | Documentar fonte por campo (tabela de preços, plano de manutenção, histórico de oficina, FIPE) |
| 6 | Simulador público ignora disponibilidade, custo de parada, pneus, deságio e custo de venda | `simule.html` | TCO do cliente diferente do TCO do consultor | Mostrar a ressalva no resultado ou alinhar o motor |
| 7 | Sinal da diferença invertido: interno usa MB − concorrente; público usa concorrente − MB | `compare()` × `calcular()` | Erro de leitura ao copiar números entre ferramentas | Padronizar sinal e rótulo |
| 8 | Dados marcados como "DEMONSTRAÇÃO" e salvos só no `localStorage` do navegador | `tco-simulador.html` | Ajustes de um consultor não chegam aos outros | Mover premissas para o backend da Torre |

---

## 9) Checklist para usar estas referências em um estudo real

- [ ] Substituir km/L pelo consumo medido do cliente (extrato de abastecimento ou Truck Test).
- [ ] Usar preço da proposta real (MB e concorrente), com implemento equalizado.
- [ ] Confirmar taxa e condição de financiamento de cada banco de marca.
- [ ] Preencher pneus (quantidade, preço, vida, recapagens) para não zerar o componente.
- [ ] Rodar os três cenários e a sensibilidade de diesel, km/mês e residual.
- [ ] Anexar a tabela de premissas ao estudo (regra do dossiê: "premissas rastreáveis").

## 10) Próximos passos recomendados

1. Criar um arquivo único de premissas (`premissas_tco.json`) consumido pelos três simuladores.
2. Registrar fonte e data em cada campo do catálogo.
3. Revisar os km/L da Scania R540/R500/R450 e a potência do Actros 2651.
4. Publicar este placar mensalmente para o time comercial, com os pares em que a MB perde e o argumento de defesa de cada um.
