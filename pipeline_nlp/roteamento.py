# -*- coding: utf-8 -*-
"""ETAPA 1 — Roteamento: a que PERGUNTA DO ROTEIRO cada par pergunta/resposta corresponde?

Saber a pergunta é o que diz em quais campos da matriz a resposta deve ser procurada.

Dois métodos (comparados em avaliar.py):
  A) 'regex'  : usa as palavras-chave (regex) da coluna 'palavras_chave_regex' do roteiro_entrevista.xlsx.
  B) 'tfidf'  : compara a pergunta feita com as 'pergunta_guia' do roteiro (TF-IDF + similaridade do cosseno).

Regra comum: se nenhuma pergunta do roteiro combina e a fala é curta (<= MAX_PALAVRAS_FOLLOWUP palavras),
é uma pergunta de acompanhamento ("E a senhora costuma ir?") e herda o assunto do par anterior;
se for longa, é um assunto fora do roteiro -> 'sem_campo'.
"""
import re
from functools import lru_cache

import openpyxl

from . import config
from .texto import Tfidf, palavras


@lru_cache(maxsize=1)
def carregar_roteiro(caminho=None):
    ws = openpyxl.load_workbook(str(caminho or config.ROTEIRO), read_only=True)["Roteiro"]
    linhas = [r for r in ws.iter_rows(min_row=2, values_only=True) if r[0]]
    assert len(linhas) == len(config.ROTA_QID), f"roteiro tem {len(linhas)} linhas; config.ROTA_QID espera {len(config.ROTA_QID)}"
    regras, perguntas, vistos = [], [], set()
    for (campo, pergunta, regex), qid in zip(linhas, config.ROTA_QID):
        alternativas = [a for a in str(regex).split("|") if a]
        regras.append((qid, [re.compile(a, re.I) for a in alternativas]))
        if qid not in vistos:
            vistos.add(qid)
            perguntas.append((qid, pergunta))
    return {"regras": regras, "perguntas": perguntas}


def limpar_pergunta(pergunta):
    """Tira o 'Entendi.', 'Certo, obrigada.' etc. do começo: frases curtas iniciais que não fazem parte da pergunta."""
    partes = re.split(r"(?<=[.!])\s+", pergunta.strip(), maxsplit=1)
    return partes[1] if len(partes) == 2 and len(palavras(partes[0])) <= 3 and "?" not in partes[0] else pergunta


def _escolher_regex(pergunta):
    """Pontua cada pergunta do roteiro: nº de palavras-chave encontradas, depois tamanho total do trecho encontrado."""
    melhor, melhor_pont = None, (0, 0)
    pont = {}
    for qid, alternativas in carregar_roteiro()["regras"]:
        achados = [m.group(0) for a in alternativas if (m := a.search(pergunta))]
        p = (len(achados), sum(len(x) for x in achados))
        if p > pont.get(qid, (0, 0)):
            pont[qid] = p
    for qid, p in pont.items():
        if p > melhor_pont:
            melhor, melhor_pont = qid, p
    return melhor


@lru_cache(maxsize=1)
def _modelo_b():
    perguntas = carregar_roteiro()["perguntas"]
    return [q for q, _ in perguntas], Tfidf([p + " " + config.REFORMULACOES.get(q, "") for q, p in perguntas])


def _escolher_tfidf(pergunta):
    qids, modelo = _modelo_b()
    sims = modelo.similaridades(pergunta)
    i = max(range(len(sims)), key=sims.__getitem__)
    return qids[i] if sims[i] >= config.LIMIAR_B else None


ESCOLHEDORES = {"A_regex": _escolher_regex, "B_tfidf": _escolher_tfidf}


def _candidato_fraco(pergunta, anterior):
    """Método B, segunda chance: pergunta coloquial que ficou abaixo de LIMIAR_B mas parece a PRÓXIMA do roteiro.
    Aceita se (a) é curta, (b) a pergunta mais parecida está nas próximas LIMIAR_AVANCO do roteiro em relação à anterior
    e (c) a parecença passa de LIMIAR_FRACO. A ordem do roteiro é a pista que falta quando as palavras mudam."""
    qids, modelo = _modelo_b()
    if len(palavras(pergunta)) > config.MAX_PALAVRAS_FOLLOWUP or anterior not in qids:
        return None
    sims = modelo.similaridades(pergunta)
    i = max(range(len(sims)), key=sims.__getitem__)
    salto = i - qids.index(anterior)
    return qids[i] if sims[i] >= config.LIMIAR_FRACO and 1 <= salto <= config.LIMIAR_AVANCO else None


def rotear(pares, metodo):
    """Devolve a lista de qids (um por par), aplicando a regra de acompanhamento descrita acima."""
    escolher = ESCOLHEDORES[metodo]
    saida, anterior = [], "sem_campo"
    for p in pares:
        pergunta = limpar_pergunta(p["pergunta"])
        qid = escolher(pergunta)
        if qid is None and metodo == "B_tfidf":
            qid = _candidato_fraco(pergunta, anterior)
        if qid is None:
            qid = anterior if len(palavras(pergunta)) <= config.MAX_PALAVRAS_FOLLOWUP else "sem_campo"
        saida.append(qid)
        anterior = qid
    return saida
