# -*- coding: utf-8 -*-
"""Configuração central do pipeline: caminhos, classes e limiares.

Tudo é relativo à pasta Trab_NLP (a pasta que contém 'pipeline_nlp'), então o projeto roda em qualquer computador.
"""
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = AQUI.parent
TRANSCRICOES = BASE / "Transcricoes_formato_novo"      # .docx no formato [hh:mm:ss] Falante X: texto
ROTEIRO = AQUI / "roteiro.xlsx"                       # roteiro por PERGUNTA (25 linhas); não é o roteiro por blocos do seu script original
GOLD = AQUI / "gold"                                   # gabaritos de segmentação/roteamento
RESULTADOS = AQUI / "resultados"                       # tabelas geradas pelo avaliador
MATRIZ_GABARITO = BASE / "Gabarito" / "matriz_gabarito.xlsx"   # abas Gabarito (10 com relatório humano) e Planejadas (20)
ANO_PROJETO = 2026                                     # o ano não é dito na entrevista; compõe o código ENT-AAAA-NNN

# Cada linha do roteiro (na ordem do arquivo) -> identificador da PERGUNTA a que ela pertence.
# Vários campos compartilham a mesma pergunta (nome/idade; município/comunidade; positivos/negativos/sentimento).
ROTA_QID = ["nome", "nome", "gen", "mun", "mun", "cor", "trad", "cult", "perc", "mig", "dem1", "trab", "saude", "srv",
            "seg", "dlt", "dem2", "infra", "infra2", "amb", "conh", "emp", "emp", "emp", "dem3"]

# Perguntas -> campos do dicionário que devem ser preenchidos com a resposta dela (usado nas etapas seguintes)
QID_CAMPOS = {
    "nome": ["nome_entrevistado", "idade"], "gen": ["genero"], "mun": ["municipio", "comunidade"],
    "cor": ["cor_raca"], "trad": ["comunidade_tradicional"], "cult": ["mudanca_praticas_culturais"],
    "perc": ["percebeu_trabalhadores_fora"], "mig": ["impactos_migracao"], "dem1": ["demandas_comunidade"],
    "trab": ["impacto_oportunidades_trabalho"], "saude": ["sobrecarga_saude"], "srv": ["sobrecarga_outros_servicos"],
    "seg": ["percepcao_violencia"], "dlt": ["delitos_mais_comuns"], "dem2": ["demandas_comunidade"],
    "infra": ["qualidade_agua_esgoto"], "infra2": [], "amb": ["impactos_ambientais_saude"],
    "conh": ["conhece_mineradora"], "emp": ["efeitos_positivos_mineradora", "efeitos_negativos_mineradora", "sentimento_geral_empresa"],
    "dem3": ["demandas_comunidade"], "sem_campo": [],
}
CLASSES = ["nome", "gen", "mun", "cor", "trad", "cult", "perc", "mig", "dem1", "trab", "saude", "srv", "seg", "dlt",
           "dem2", "infra", "infra2", "amb", "conh", "emp", "dem3", "sem_campo"]

# Formas alternativas de fazer cada pergunta (só o método B usa). É a "memória" de como entrevistadores diferentes
# costumam reformular o roteiro; pode ser ampliada a qualquer momento sem mexer no código.
REFORMULACOES = {
    "nome": "qual seu nome completo e quantos anos tem idade",
    "gen": "como você se identifica gênero homem mulher",
    "mun": "onde mora reside município cidade localidade comunidade povoado",
    "cor": "cor ou raça autodeclara",
    "trad": "comunidade tradicional quilombola indígena geraizeiro ribeirinho pertence",
    "cult": "práticas culturais costumes festas tradições mudança modo de vida cotidiano",
    "perc": "notou percebeu chegada de pessoas trabalhadores de fora da região",
    "mig": "quais foram as mudanças impactos que percebeu com a chegada desse pessoal",
    "dem1": "o que poderia ser feito medidas ações para diminuir amenizar esses impactos dos trabalhadores de fora",
    "trab": "oportunidades de trabalho emprego vagas renda na região mudou",
    "saude": "posto de saúde hospital atendimento sobrecarga serviços de saúde pública",
    "srv": "outros serviços públicos escola creche coleta de lixo transporte estradas sobrecarga",
    "seg": "segurança violência criminalidade como avalia situação aqui hoje",
    "dlt": "tipos de crimes delitos ocorrências mais comuns melhorou ou piorou",
    "dem2": "o que poderia ser feito ações medidas para diminuir combater a violência melhorar a segurança",
    "infra": "infraestrutura qualidade da água esgoto saneamento ruas pavimentação estradas",
    "infra2": "a presença operações das empresas mineradora afetam esses recursos infraestrutura",
    "amb": "meio ambiente natural qualidade do ar rios matas vegetação animais fauna",
    "conh": "conhece a mineradora a empresa ramo de atuação conhecimento percepção geral sobre ela",
    "emp": "efeitos impactos positivos e negativos que atribui trouxe a atuação da mineradora",
    "dem3": "mais alguma preocupação recomendação sugestão pedido gostaria de registrar deixar para a mineradora empresa",
}

# Parâmetros (ajustados SOMENTE no conjunto dev; o conjunto de teste fica trancado)
MAX_PALAVRAS_FOLLOWUP = 12     # pergunta curta sem correspondência no roteiro = continuação do assunto anterior
LIMIAR_B = 0.30                # similaridade mínima (TF-IDF) para aceitar uma pergunta do roteiro
LIMIAR_FRACO = 0.12            # roteamento B, 2ª chance: parecença mínima para aceitar a pergunta SEGUINTE do roteiro (ver roteamento._candidato_fraco)
LIMIAR_AVANCO = 2              # ... e quantas posições à frente da pergunta anterior ela pode estar
LIMIAR_SEG_B = 0.30            # similaridade mínima para considerar uma fala sem '?' como pergunta (método B da etapa 0)

# Etapa 2 — campos do perfil e de onde cada um é extraído
CAMPOS_PERFIL = ["codigo_entrevista", "entrevistador", "empresa_alvo", "nome_entrevistado", "idade",
                 "genero", "municipio", "comunidade", "cor_raca"]

# Etapa 3 — campos de categoria (verdadeiro/falso ou rótulo) e de qual(is) pergunta(s) cada um vem
CAMPOS_CATEGORIA = {
    "comunidade_tradicional": ("trad",), "percebeu_trabalhadores_fora": ("perc",), "sobrecarga_saude": ("saude",),
    "percepcao_violencia": ("seg", "dlt"), "conhece_mineradora": ("conh",), "sentimento_geral_empresa": ("emp",),
}
LIMIAR_POSITIVO = 0.70         # sentimento: fração de palavras "boas" a partir da qual a resposta é Positiva
LIMIAR_NEGATIVO = 0.50         # ... e até a qual é Negativa (entre os dois = Misto); ajustado só no dev (varredura 0.0-0.5)

# Etapa 4 — campos de lista: campo -> (prefixo dos códigos na taxonomia, perguntas de onde se lê a resposta)
CAMPOS_LISTA = {
    "impactos_migracao": ("M", ("mig",)),
    "sobrecarga_outros_servicos": ("S", ("srv",)),
    "delitos_mais_comuns": ("D", ("dlt",)),
    "impactos_ambientais_saude": ("A", ("amb",)),
    "efeitos_positivos_mineradora": ("P", ("emp",)),
    "efeitos_negativos_mineradora": ("N", ("emp",)),
    "demandas_comunidade": ("R", ("dem1", "dem2", "dem3")),
}
LIMIAR_LISTA_B = 0.40          # parecença mínima (cosseno TF-IDF) entre um trecho da resposta e um trecho-evidência do código

# Etapa 5 — campos de texto livre: campo -> pergunta (rota) cuja resposta principal o preenche (ver texto_livre.CAMPOS_TEXTO)
