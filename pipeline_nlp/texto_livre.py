# -*- coding: utf-8 -*-
"""ETAPA 5 — Campos de texto livre: mudanca_praticas_culturais, impacto_oportunidades_trabalho e qualidade_agua_esgoto.

O gabarito desses campos é a resposta da pergunta principal (a 1ª fala com a rota certa, sem os acompanhamentos) SEM as
hesitações e frases de enchimento ("Hum, deixa eu pensar.", "Uai.", "É...", "uai, gente ah ah ..."). Então a tarefa é
recortar o trecho que responde: escolher o par certo (etapa 1) e limpar o texto.

Método A (regras)    : lista escrita à mão de interjeições/muletas; tira as do começo de cada frase e descarta a frase se sobrar
                       menos de 2 palavras ou se for só "deixa eu pensar / deixa eu te contar".
Método B (treinado)  : (1) um Naive Bayes decide, frase a frase, se ela entra ou sai (palavras, posição, tamanho);
                       (2) as muletas do começo são APRENDIDAS dos exemplos: palavras que o gabarito costuma cortar no início.
"""
import re

from .modelos import NaiveBayes
from .texto import normalizar, palavras

CAMPOS_TEXTO = {"mudanca_praticas_culturais": "cult", "impacto_oportunidades_trabalho": "trab", "qualidade_agua_esgoto": "infra"}


def resposta_principal(pares, rota):
    """Resposta da primeira fala com essa rota (a pergunta principal; os acompanhamentos vêm depois e ficam de fora)."""
    p = next((p for p in pares if p.get("rota") == rota), None)
    return p["resposta"].strip() if p else None


def frases(texto):
    return [s.strip() for s in re.split(r"(?<=[.!?…])\s+", texto.strip()) if s.strip()]


def _toks(s):
    return palavras(s)


# ------------------------------------------------------------------------------------------------ Método A: regras
FORTES = {"hum", "humm", "uai", "ahn", "ô", "nó", "gente", "ne", "né", "oxe", "ué", "ue", "ora", "pois"}     # sempre são muleta no começo ('ah' fica de fora: o gabarito o mantém quando abre a resposta)
FRACAS = {"e", "é", "eh", "olha", "bom", "bem", "entao", "então", "assim", "sô", "fia", "filho", "viu", "sabe", "tipo"}      # só se vierem seguidas de vírgula/ponto
ENCHIMENTO_A = re.compile(r"deixa eu (?:pensar|te contar|ver|te falar)|vou te (?:falar|contar|dizer)|como e que (?:eu )?falo|nao sei nem por onde comecar")


def _limpar_frase_a(frase):
    toks = frase.split()
    i = 0
    while i < len(toks):
        t = re.sub(r"[^\wÀ-ÿ]", "", toks[i]).lower()
        pontuado = bool(re.search(r"[,.!…?]$", toks[i]))
        if t == "nossa" and i + 1 < len(toks) and re.sub(r"[^\wÀ-ÿ]", "", toks[i + 1]).lower() == "senhora":
            i += 2
        elif t in FORTES or (t in FRACAS and pontuado):
            i += 1
        else:
            break
    return " ".join(toks[i:])


def extrair_a(pares, modelos=None):
    saida = {}
    for campo, rota in CAMPOS_TEXTO.items():
        r = resposta_principal(pares, rota)
        if r is None:
            saida[campo] = None
            continue
        mantidas = []
        for f in frases(r):
            if ENCHIMENTO_A.search(normalizar(f)):
                continue
            f = _limpar_frase_a(f)
            if len(_toks(f)) >= 2:
                mantidas.append(f)
        saida[campo] = " ".join(mantidas) or r
    return saida


# ------------------------------------------------------------------------------------------------ Método B: aprendido
def _feats_frase(frase, i, n):
    toks = _toks(frase)
    f = ["w=" + t for t in toks] + ["b=" + a + "_" + b for a, b in zip(toks, toks[1:])]
    f.append("pos=" + ("so" if n == 1 else "primeira" if i == 0 else "ultima" if i == n - 1 else "meio"))
    f.append("tam=" + ("1-3" if len(toks) <= 3 else "4-7" if len(toks) <= 7 else "8+"))
    if i == 0:
        f += ["p1=" + t for t in toks[:2]]
    return f


def _alinhar(tokens_frase, tokens_gold):
    """Quantas palavras do COMEÇO da frase o gabarito cortou? (menor k em que o resto da frase aparece seguido no gabarito) ou None."""
    g = " " + " ".join(tokens_gold) + " "
    for k in range(len(tokens_frase)):
        resto = tokens_frase[k:k + 3]
        if len(resto) >= 2 and " " + " ".join(resto) + " " in g:
            return k
    return None


def treinar_b(exemplos):
    """exemplos: [(pares_roteados, valores_gold)] -> {'clf': NaiveBayes, 'muletas': conjunto de palavras}."""
    amostras, cortadas, mantidas = [], {}, {}
    for pares, val in exemplos:
        for campo, rota in CAMPOS_TEXTO.items():
            r, gold = resposta_principal(pares, rota), val.get(campo)
            if not r or not gold:
                continue
            tg = _toks(gold)
            fr = frases(r)
            for i, f in enumerate(fr):
                tf = _toks(f)
                k = _alinhar(tf, tg)
                entra = k is not None
                amostras.append((_feats_frase(f, i, len(fr)), "entra" if entra else "sai"))
                if entra:
                    for t in tf[:k]:
                        cortadas[t] = cortadas.get(t, 0) + 1
                    for t in tf[k:k + 2]:
                        mantidas[t] = mantidas.get(t, 0) + 1
                elif len(tf) <= 4:                                  # frase curta que saiu inteira = só muleta
                    for t in tf:
                        cortadas[t] = cortadas.get(t, 0) + 1
    muletas = {t for t, n in cortadas.items() if n > mantidas.get(t, 0)}
    return {"clf": NaiveBayes(alfa=0.5, prior_uniforme=True, multinomial=True).treinar(amostras), "muletas": muletas}


def extrair_b(pares, modelos):
    saida = {}
    for campo, rota in CAMPOS_TEXTO.items():
        r = resposta_principal(pares, rota)
        if r is None:
            saida[campo] = None
            continue
        fr = frases(r)
        mantidas = []
        for i, f in enumerate(fr):
            toks = f.split()
            j = 0
            while j < len(toks) and _toks(toks[j]) and all(t in modelos["muletas"] for t in _toks(toks[j])):
                j += 1
            f2 = " ".join(toks[j:])
            if len(_toks(f2)) < 2:                              # sobrou só muleta ("Uai.", "Nó!", "É...") -> a frase sai
                continue
            if modelos["clf"].prever(_feats_frase(f, i, len(fr))) != "entra":
                continue
            mantidas.append(f2)
        saida[campo] = " ".join(mantidas) or r
    return saida


METODOS = {"A_regras": extrair_a, "B_treinado": extrair_b}
