# -*- coding: utf-8 -*-
"""Utilidades de texto em Python puro (sem dependências): normalização, tokens e TF-IDF com similaridade do cosseno."""
import math
import re
import unicodedata
from collections import Counter

STOP = set("""a o as os um uma uns umas de do da dos das em no na nos nas por para pra pro com sem sobre e ou mas que se
 como qual quais seu sua seus suas voce senhor senhora ao aos eh ta tá é foi sao são ser ter tem tinha mais muito
 aqui la lá nessa nesse essa esse isso esta este isto eu me meu minha te nos""".split())


def sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def normalizar(s):
    return re.sub(r"\s+", " ", sem_acento(s.lower())).strip()


def palavras(s, stop=False):
    toks = re.findall(r"[a-z0-9]+", normalizar(s))
    return [t for t in toks if t not in STOP] if stop else toks


def _termos(s):
    """Unigramas + bigramas das palavras de conteúdo + trigramas de caracteres (ajuda com variações de grafia)."""
    p = palavras(s, stop=True)
    termos = list(p) + [a + "_" + b for a, b in zip(p, p[1:])]
    for w in p:
        w2 = f"#{w}#"
        termos += [w2[i:i + 4] for i in range(len(w2) - 3)]
    return termos


class Tfidf:
    """TF-IDF mínimo: o vocabulário/IDF é aprendido nos textos de referência (as perguntas do roteiro)."""

    def __init__(self, referencias):
        docs = [Counter(_termos(r)) for r in referencias]
        n = len(docs)
        df = Counter(t for d in docs for t in d)
        self.idf = {t: math.log((1 + n) / (1 + c)) + 1 for t, c in df.items()}
        self.vetores = [self._vetor(d) for d in docs]

    def _vetor(self, contagem):
        v = {t: (1 + math.log(c)) * self.idf[t] for t, c in contagem.items() if t in self.idf}
        norma = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norma for t, x in v.items()}

    def similaridades(self, texto):
        q = self._vetor(Counter(_termos(texto)))
        return [sum(x * v.get(t, 0.0) for t, x in q.items()) for v in self.vetores]
