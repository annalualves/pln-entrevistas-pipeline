# -*- coding: utf-8 -*-
"""ETAPA 3 — Categorias: comunidade_tradicional, percebeu_trabalhadores_fora, sobrecarga_saude, percepcao_violencia,
conhece_mineradora e sentimento_geral_empresa.

Entrada: pares roteados [{'pergunta','resposta','rota'}...].  Saída: {campo: valor} (True/False ou um rótulo).
Cada campo olha a resposta da(s) pergunta(s) indicada(s) em config.CAMPOS_CATEGORIA (a 1ª de cada tipo).

Método A (regras)   : listas de palavras-gatilho e de negações ("nunca vi", "não conheço", "piorou", "igual").
Método B (treinado) : Naive Bayes sobre palavras e pares de palavras da resposta, treinado com a matriz gabarito.
"""
import re

from . import config
from .modelos import NaiveBayes, feats_ngramas
from .texto import normalizar

SEM_FONTE = {"comunidade_tradicional": "Não abordado"}      # pergunta não feita -> valor próprio; nos outros campos fica vazio


def texto_fonte(pares, campo):
    partes = []
    for rota in config.CAMPOS_CATEGORIA[campo]:
        p = next((p for p in pares if p.get("rota") == rota), None)
        if p:
            partes.append(p["resposta"])
    return " ".join(partes) if partes else None


# ======================================================================= Método A
NEG = r"(?:nunca|nao|num)"
LEX_TRAD = [("Geraizeiro", r"geraizeir"), ("Quilombola", r"quilombol"), ("Ribeirinho", r"ribeirin|ribeirim"),
            ("Indígena", r"indigen|aldeia")]


def a_trad(t):
    n = normalizar(t)
    for rotulo, rx in LEX_TRAD:
        m = re.search(rx, n)
        if m and not re.search(NEG + r"\s+(?:\w+\s+){0,2}$", n[:m.start()]):      # "não sou quilombola" não conta
            return rotulo
    return "Não"


def a_percebeu(t):
    n = normalizar(t)
    return not re.search(NEG + r"\s+(?:vi|percebi|notei|reparei|teve|tem|houve|chegou|veio)\b|\bninguem de fora|nenhum (?:trabalhador|gente)", n)


def a_saude(t):
    n = normalizar(t)
    falso = (NEG + r"\s+(?:vi|percebi|notei|tive|precisei|houve|ha)\b|" + NEG + r"\s+(?:tem|teve)\s+(?:nenhuma?\s+)?(?:sobrecarga|fila|problema|espera)|"
             r"nao tenho o que falar|atende bem|sem (?:fila|sobrecarga)|nenhuma sobrecarga")
    return not re.search(falso, n)


def a_conhece(t):
    n = normalizar(t)
    return not re.search(NEG + r"\s+(?:conheco|conhecia|sei quem|ouvi)\b|nunca ouvi falar", n)


PIOR = r"pior(?:ou|a|ando)?\b|aument(?:ou|aram|o de)|mais perigos|mais tens|mais inseguro|diminuiu|despencou|perdeu a paz|perdemos a paz|nao temos mais|nao da mais|nao dorme"
MELHOR = r"melhor(?:ou|a)?\b|diminuiu a violencia|caiu a violencia"
IGUAL = r"\bigual\b|nao mudou|num mudou|sempre foi|sempre teve|como sempre|nada mudou|mesma coisa|nem melhorou nem piorou"


def a_violencia(t):
    n = normalizar(t)
    n = re.sub(r"nem melhorou nem piorou", " igual ", n)
    pior, melhor, igual = (len(re.findall(rx, n)) for rx in (PIOR, MELHOR, IGUAL))
    if igual and not pior and not melhor:
        return "Sem mudança"
    if pior == melhor == igual == 0:
        return "Sem mudança"
    if melhor > pior:
        return "Melhorou"
    return "Piorou" if pior else "Sem mudança"


POS = (r"emprego|vaga|oportunidade|imposto|arrecad|movimento|economia|dinheiro|renda|curso|qualifica|capacita|asfalto|ponte|obras|"
       r"patrocin|ajud|reform|de bom|de bao|positiv|beneficio|progresso|desenvolviment")
NEGAT = (r"poeira|poera|barulho|explosao|explosoes|sirene|destrui|poluicao|poluid|escassez|nascente|sobrecarga|prejudic|doenca|"
         r"risco|ruim|problema|insuport|perigo|acabou|fim do sossego|lama|barro|quebrad|esburacad|descaso|nao tem|de negativo")


def a_sentimento(t):
    n = normalizar(t)
    if re.search(r"nao (?:conheco|sei dizer|tenho opiniao)|num (?:conheco|sei dizer)|sem opiniao", n):
        return "Neutro"
    pos, neg = len(re.findall(POS, n)), len(re.findall(NEGAT, n))
    if pos + neg == 0:
        return "Neutro"
    if re.search(r"muito positivo|mais (?:coisa )?bo[am] do que ruim|so (?:coisa )?bo[am]|so de bom", n):
        return "Positivo"
    r = pos / (pos + neg)
    return "Positivo" if r >= config.LIMIAR_POSITIVO else ("Negativo" if r <= config.LIMIAR_NEGATIVO else "Misto")


REGRAS = {"comunidade_tradicional": a_trad, "percebeu_trabalhadores_fora": a_percebeu, "sobrecarga_saude": a_saude,
          "percepcao_violencia": a_violencia, "conhece_mineradora": a_conhece, "sentimento_geral_empresa": a_sentimento}


def extrair_a(pares, modelos=None):
    out = {}
    for campo, fn in REGRAS.items():
        t = texto_fonte(pares, campo)
        out[campo] = fn(t) if t is not None else SEM_FONTE.get(campo)
    return out


# ======================================================================= Método B
def treinar_b(entrevistas):
    """entrevistas: [(pares_roteados, valores_gold)] -> um Naive Bayes por campo."""
    exemplos = {c: [] for c in config.CAMPOS_CATEGORIA}
    for pares, val in entrevistas:
        for campo in exemplos:
            t = texto_fonte(pares, campo)
            if t is not None and val.get(campo) is not None:
                exemplos[campo].append((feats_ngramas(t), val[campo]))
    return {c: NaiveBayes(alfa=0.1, prior_uniforme=True, multinomial=True).treinar(ex) for c, ex in exemplos.items()}


def extrair_b(pares, modelos):
    out = {}
    for campo in config.CAMPOS_CATEGORIA:
        t = texto_fonte(pares, campo)
        out[campo] = modelos[campo].prever(feats_ngramas(t)) if t is not None else SEM_FONTE.get(campo)
    return out


METODOS = {"A_regras": extrair_a, "B_treinado": extrair_b}
