"""Catálogo único dos segmentos de mercado. Mudou a lista? Mude só aqui."""
NAO_IDENTIFICADO = "Não identificado"
PESSOA_FISICA = "Pessoa física"          # fora das 18 categorias: CPF não é segmento de mercado (rótulo técnico da tela)

SEGMENTOS = (
    "Construção civil", "Mineração", "Canavieiro", "Órgãos públicos", "Carga geral", "Carga frigorificada",
    "Combustíveis", "Locadoras", "Implementadoras", "Revendas de caminhões", "Concessionárias",
    "Grãos e insumos agrícolas", "Transporte de animais", "Distribuição urbana", "Florestal e madeira",
    "Cargas especiais e indivisíveis", "Coleta de resíduos e saneamento", "CEASA", "Líquidos", NAO_IDENTIFICADO,
)
# Intermediários: não são o operador final do veículo. A tela permite ver o mercado com e sem eles.
INTERMEDIARIOS = ("Concessionárias", "Revendas de caminhões", "Locadoras", "Implementadoras")
