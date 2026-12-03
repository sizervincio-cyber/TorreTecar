"""Segmentação de Mercado da Torre Tecar: regras determinísticas, custo zero.

  catalogo.py  os 18 segmentos (fonte única, usada pelo motor, pela API e pela tela)
  regras.py    motor de regras (CNAE, natureza jurídica, razão social, CRM como indício, vendedor da matriz)
  cadastro.py  cache persistente do cadastro por CNPJ de 14 dígitos (BrasilAPI, gratuita, incremental)
  pipeline.py  matriz + CRM + cadastro -> Analityc share/segmentacao/segmentos_auto.json

Correções manuais NÃO passam por aqui: ficam no PostgreSQL (server/app/segmentacao.py) e vencem o automático.
Uso: python -m segmentacao atualizar | cadastro | classificar | status
"""
