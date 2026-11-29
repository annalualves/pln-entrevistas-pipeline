# -*- coding: utf-8 -*-
"""Métricas simples e transparentes (sem sklearn)."""
import random
from collections import Counter


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def acuracia(gold, pred):
    return sum(g == p for g, p in zip(gold, pred)) / len(gold) if gold else 0.0


def por_classe(gold, pred, classes):
    """Precisão/revocação/F1 de cada classe + F1 macro (média simples) e F1 micro (= acurácia em classificação única)."""
    tp, fp, fn = Counter(), Counter(), Counter()
    for g, p in zip(gold, pred):
        if g == p:
            tp[g] += 1
        else:
            fp[p] += 1
            fn[g] += 1
    linhas = {c: prf(tp[c], fp[c], fn[c]) + (sum(1 for g in gold if g == c),) for c in classes}
    presentes = [c for c in classes if linhas[c][3] > 0]
    macro = sum(linhas[c][2] for c in presentes) / len(presentes) if presentes else 0.0
    return linhas, macro


def confusoes(gold, pred, n=8):
    return Counter((g, p) for g, p in zip(gold, pred) if g != p).most_common(n)


def intervalo_bootstrap(valores_por_entrevista, funcao, n=1000, semente=7):
    """IC 95% por bootstrap: reamostra ENTREVISTAS (não linhas), porque as linhas de uma mesma entrevista não são independentes.
    valores_por_entrevista: lista de listas [(gold, pred), ...]; funcao(lista_de_pares) -> número."""
    rnd = random.Random(semente)
    k = len(valores_por_entrevista)
    if k < 2:
        return (float("nan"), float("nan"))
    amostras = []
    for _ in range(n):
        escolha = [valores_por_entrevista[rnd.randrange(k)] for _ in range(k)]
        amostras.append(funcao([x for ent in escolha for x in ent]))
    amostras.sort()
    return amostras[int(0.025 * n)], amostras[int(0.975 * n) - 1]


# ---- sobreposição de texto (ROUGE) para os campos de texto livre; tokens = palavras sem acento e sem pontuação
def _ngramas(toks, n):
    return Counter(tuple(toks[i:i + n]) for i in range(len(toks) - n + 1))


def rouge_n(ref, hip, n=1):
    """F1 de n-gramas em comum entre o texto de referência (gabarito) e o extraído. Listas de tokens."""
    r, h = _ngramas(ref, n), _ngramas(hip, n)
    if not r or not h:
        return float(not r and not h)
    comum = sum((r & h).values())
    p, rv = comum / sum(h.values()), comum / sum(r.values())
    return 2 * p * rv / (p + rv) if p + rv else 0.0


def rouge_l(ref, hip):
    """F1 da maior subsequência comum (respeita a ordem das palavras)."""
    if not ref or not hip:
        return float(not ref and not hip)
    ant = [0] * (len(hip) + 1)
    for a in ref:
        atual = [0]
        for j, b in enumerate(hip):
            atual.append(ant[j] + 1 if a == b else max(ant[j + 1], atual[j]))
        ant = atual
    lcs = ant[-1]
    p, rv = lcs / len(hip), lcs / len(ref)
    return 2 * p * rv / (p + rv) if p + rv else 0.0
