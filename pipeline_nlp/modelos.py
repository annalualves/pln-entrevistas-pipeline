# -*- coding: utf-8 -*-
"""Naive Bayes multinomial mínimo (Python puro). Aprende, com exemplos rotulados, quais características
(palavras, contexto, trigramas de letras...) indicam cada classe. É o 'modelo treinado' dos métodos B."""
import math
from collections import Counter, defaultdict

from .texto import normalizar


class NaiveBayes:
    def __init__(self, alfa=0.5, prior_uniforme=False, multinomial=False):
        self.alfa = alfa
        self.multinomial = multinomial            # True = Naive Bayes multinomial clássico (texto longo); False = versão simples usada no perfil
        self.prior_uniforme = prior_uniforme      # True = todas as classes começam iguais (ajuda quando uma classe é rara)
        self.cont_classe = Counter()
        self.cont_feat = defaultdict(Counter)
        self.vocab = set()

    def treinar(self, exemplos):
        """exemplos: lista de (lista_de_características, classe)."""
        for feats, c in exemplos:
            self.cont_classe[c] += 1
            for f in (feats if self.multinomial else set(feats)):
                self.cont_feat[c][f] += 1
                self.vocab.add(f)
        return self

    def probabilidades(self, feats):
        """{classe: probabilidade} — se o modelo estiver vazio devolve {}."""
        if not self.cont_classe:
            return {}
        total = sum(self.cont_classe.values())
        logs = {}
        for c, n in self.cont_classe.items():
            lp = math.log(1 / len(self.cont_classe)) if self.prior_uniforme else math.log(n / total)
            if self.multinomial:
                total_c = sum(self.cont_feat[c].values()) + self.alfa * len(self.vocab)
                for f in feats:
                    if f in self.vocab:                    # palavras nunca vistas no treino são ignoradas
                        lp += math.log((self.cont_feat[c][f] + self.alfa) / total_c)
                logs[c] = lp
                continue
            for f in set(feats):
                lp += math.log((self.cont_feat[c][f] + self.alfa) / (n + 2 * self.alfa))
            logs[c] = lp
        m = max(logs.values())
        exps = {c: math.exp(v - m) for c, v in logs.items()}
        z = sum(exps.values())
        return {c: v / z for c, v in exps.items()}

    def prever(self, feats):
        p = self.probabilidades(feats)
        return max(p, key=p.get) if p else None


def feats_texto(texto):
    """Características de uma resposta curta: palavras + trigramas de letras (pegam 'mulhé' ~ 'mulher', 'pardo' ~ 'parda')."""
    palavras = normalizar(texto).replace("?", " ").split()
    feats = []
    for w in palavras:
        w = "".join(ch for ch in w if ch.isalnum())
        if not w:
            continue
        feats.append("w=" + w)
        w2 = f"#{w}#"
        feats += ["c=" + w2[i:i + 3] for i in range(len(w2) - 2)]
    return feats


def feats_ngramas(texto):
    """Palavras e pares de palavras seguidas ('nunca vi', 'num conheço'): os pares capturam negações."""
    palavras = ["".join(ch for ch in w if ch.isalnum()) for w in normalizar(texto).split()]
    palavras = [w for w in palavras if w]
    return ["w=" + w for w in palavras] + ["b=" + a + "_" + b for a, b in zip(palavras, palavras[1:])]
