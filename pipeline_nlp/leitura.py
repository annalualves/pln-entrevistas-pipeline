# -*- coding: utf-8 -*-
"""ETAPA 0 — Leitura da transcrição e separação em pares pergunta/resposta.

Entrada: .docx no formato "[hh:mm:ss] Falante X: texto" (um parágrafo por fala, sem cabeçalho).
Saída:   {'entrevistador': 'A', 'pares': [{'turno_idx', 'pergunta', 'resposta'}...]}

Dois métodos (comparados em avaliar.py):
  A) 'fixo'      : Falante A é o entrevistador; nova pergunta = fala do entrevistador com '?' ou mais de 8 palavras.
  B) 'conteudo'  : o entrevistador é o falante cujas falas mais se parecem com as perguntas do roteiro;
                   nova pergunta = fala dele com '?' ou muito parecida com o roteiro.
"""
import re
from docx import Document

from . import config
from .texto import Tfidf, normalizar, palavras

RE_TURNO = re.compile(r"^\[(\d{1,2}):(\d{2}):(\d{2})\]\s*Falante\s+([A-Za-z0-9])\s*:\s*(.*)$")


def ler_turnos(caminho):
    """Lê o .docx e devolve [{'idx','t','spk','texto'}]. Parágrafos sem marcação são colados na fala anterior."""
    turnos = []
    for par in Document(str(caminho)).paragraphs:
        txt = par.text.strip()
        if not txt:
            continue
        m = RE_TURNO.match(txt)
        if m:
            h, mi, s, spk, fala = m.groups()
            turnos.append({"idx": len(turnos), "t": int(h) * 3600 + int(mi) * 60 + int(s), "spk": spk.upper(), "texto": fala.strip()})
        elif turnos:
            turnos[-1]["texto"] += " " + txt
    return turnos


# ---------- Método A ----------
def _segmentar(turnos, entrevistador, eh_pergunta):
    pares, atual = [], None
    for t in turnos:
        if t["spk"] == entrevistador:
            if atual is None or (atual["resposta"] and eh_pergunta(t["texto"])):
                atual = {"turno_idx": t["idx"], "pergunta": t["texto"], "resposta": ""}
                pares.append(atual)
            elif not atual["resposta"]:
                atual["pergunta"] += " " + t["texto"]       # entrevistador falou duas vezes seguidas
            # fala curta no meio da resposta ("Ahã.") é ignorada
        elif atual is not None:
            atual["resposta"] = (atual["resposta"] + " " + t["texto"]).strip()
    return [p for p in pares if p["resposta"]]


def metodo_a(turnos):
    eh_perg = lambda x: "?" in x or len(x.split()) > 8
    ent = "A"
    return {"entrevistador": ent, "pares": _segmentar(turnos, ent, eh_perg)}


# ---------- Método B ----------
_REF = {}


def _modelo_roteiro():
    if "m" not in _REF:
        from .roteamento import carregar_roteiro
        perguntas = [p for _, p in carregar_roteiro()["perguntas"]]
        _REF["m"] = Tfidf(perguntas)
    return _REF["m"]


def identificar_entrevistador(turnos):
    """Entrevistador = falante cujas falas (>= 6 palavras) mais se parecem com as perguntas do roteiro."""
    modelo = _modelo_roteiro()
    pont = {}
    for t in turnos:
        if len(palavras(t["texto"])) >= 6:
            pont[t["spk"]] = pont.get(t["spk"], 0.0) + max(modelo.similaridades(t["texto"]))
    return max(pont, key=pont.get) if pont else "A"


def metodo_b(turnos):
    modelo = _modelo_roteiro()
    ent = identificar_entrevistador(turnos)

    def eh_perg(x):
        encerramento = re.search(r"obrigad[oa].*(?:tempo|atencao|colabora|contribui|informac|participa|conversa)", normalizar(x))
        return ("?" in x) or bool(encerramento) or (max(modelo.similaridades(x)) >= config.LIMIAR_SEG_B)

    return {"entrevistador": ent, "pares": _segmentar(turnos, ent, eh_perg)}


METODOS = {"A_fixo": metodo_a, "B_conteudo": metodo_b}
