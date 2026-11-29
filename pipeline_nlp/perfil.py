# -*- coding: utf-8 -*-
"""ETAPA 2 — Perfil: codigo_entrevista, entrevistador, empresa_alvo, nome_entrevistado, idade, genero, municipio,
comunidade e cor_raca.

Entrada: pares já roteados  [{'pergunta', 'resposta', 'rota'}...]  (rota = saída da etapa 1).
Saída:   {'codigo_entrevista': ..., 'idade': 62, ...}  (None quando não encontra)

Onde cada informação aparece:
  - Abertura gravada (pergunta do 1º par): código, entrevistador, empresa, município e comunidade.
  - Resposta de 'nome': nome completo e idade.   'gen' -> gênero.   'cor' -> cor/raça.   'mun' -> município/comunidade.

Método A (regras)    : expressões regulares e listas de palavras escritas à mão.
Método B (treinado)  : nomes/lugares/empresa  -> Naive Bayes que escolhe, entre os "candidatos" (sequências de palavras
                       com inicial maiúscula), o que tem o contexto mais parecido com os exemplos de treino;
                       gênero e cor        -> Naive Bayes sobre palavras e trigramas de letras da resposta;
                       idade               -> regras ampliadas (aceita número por extenso: "setenta e oito").
                       codigo              -> mesma regra nos dois métodos (a abertura tem formato fixo).
"""
import re

from . import config
from .modelos import NaiveBayes, feats_texto
from .texto import normalizar

CAMPOS = config.CAMPOS_PERFIL
CAP = r"[A-ZÀ-Ý][\wÀ-ÿ]*(?:[-'][\wÀ-ÿ]+)*"
CONECT = {"de", "da", "do", "das", "dos"}
TRATAMENTO = {"seu", "dona", "senhor", "senhora", "sr", "sra", "dr", "dra", "professor", "professora", "tio", "tia"}


def chave(s):
    """Forma de comparação: minúsculas, sem acento/pontuação e sem 'S.A.'/'Ltda.' no fim (que a abertura não costuma falar)."""
    if s is None:
        return None
    s = re.sub(r"[\s,]*\b(?:s\.\s?a\.?|ltda\.?)\s*$", "", str(s).strip(), flags=re.I)
    return re.sub(r"[^a-z0-9]+", " ", normalizar(s)).strip()


def par_da_rota(pares, rota):
    return next((p for p in pares if p.get("rota") == rota), None)


def abertura(pares):
    return pares[0]["pergunta"] if pares else ""


# ======================================================================= Método A
def _seq_capitalizada(texto, inicio=0):
    """Primeira sequência 'Nome Sobrenome de Tal' (palavras com maiúscula + de/da/do) a partir de 'inicio'."""
    m = re.compile(rf"{CAP}(?:\s+(?:(?:d[aeo]s?)\s+)?{CAP})*").search(texto, inicio)
    return m.group(0) if m else None


def a_codigo(pares):
    m = re.search(r"entrevista\s+(?:n[úu]mero\s+)?(\d{1,3})", abertura(pares), re.I)
    return f"ENT-{config.ANO_PROJETO}-{int(m.group(1)):03d}" if m else None


def a_entrevistador(pares):
    m = re.search(r"(?:eu sou|aqui [ée]|meu nome [ée]|me chamo)\s+(?:(?:o|a)\s+)?(?=[A-ZÀ-Ý])", abertura(pares), re.I)
    return _seq_capitalizada(abertura(pares), m.end()) if m else None


def a_empresa(pares):
    for texto in (abertura(pares), " ".join(p["pergunta"] for p in pares)):
        m = re.search(rf"\b(?:Mineradora|Minera[çc][ãa]o|Companhia|Empresa)\s+(?=[A-ZÀ-Ý])", texto)
        if m:
            nome = _seq_capitalizada(texto, m.end())
            if nome:
                return texto[m.start():m.end()] + nome
    return None


def a_municipio(pares):
    p = par_da_rota(pares, "mun")
    for texto in (abertura(pares), p["resposta"] if p else ""):
        m = re.search(r"munic[íi]pio\s+d[eao]s?\s+(?=[A-ZÀ-Ý])", texto)
        if m:
            return _seq_capitalizada(texto, m.end())
    return None


def a_comunidade(pares):
    m = re.search(r"(?:aqui em|t[áa] em|estamos em|localidade:)\s+([^,.]+?)\s*,\s*(?:(?:no|do)\s+)?munic[íi]pio", abertura(pares), re.I)
    if m:
        return m.group(1).strip()
    p = par_da_rota(pares, "mun")
    if p:
        m = re.search(rf"(?:moro|resido|vivo|sou)\s+(?:e\s+\w+\s+)?(?:aqui\s+)?(?:n[oa]s?|em)\s+((?:[Pp]ovoado|[Vv]ila|[Ss][íi]tio|[Aa]ldeia|[Qq]uilombo|[Bb]airro)\s+(?:d[aeo]s?\s+)?{CAP}(?:\s+{CAP})*|{CAP}(?:\s+{CAP})*)", p["resposta"])
        if m:
            return re.sub(r"^(?:[Pp]ovoado|[Dd]istrito)\s+d[aeo]\s+", "", m.group(1))
    return None


SAUDACAO = {"pois", "e", "eh", "boa", "bom", "tarde", "dia", "noite", "tudo", "bem", "oi", "ola", "ne", "uai", "entao", "olha", "sim", "certo", "claro"}
STOP_NOME = {"e", "eu", "tenho", "tem", "anos", "ano", "mas", "que", "ne", "uai", "sou", "moro", "fiz", "to", "ta", "pois", "so", "porem", "então", "entao"}


def a_nome(pares):
    p = par_da_rota(pares, "nome")
    if not p:
        return None
    r = p["resposta"]
    # 1) depois de um gatilho ("meu nome é", "me chamo"): pega palavras até um sinal de pontuação ou palavra de parada (funciona até sem maiúsculas)
    m = re.search(r"(?:meu nome (?:completo )?[ée]|nome completo [ée]|me chamo|aqui [ée] (?:o|a))\s+((?:[\wÀ-ÿ'-]+\s+){0,6}[\wÀ-ÿ'-]+)", r, re.I)
    if m:
        toks = []
        for t in m.group(1).split():
            if normalizar(t) in STOP_NOME:
                break
            toks.append(t)
        toks = [t for t in toks if normalizar(t) not in TRATAMENTO]
        if toks:
            return " ".join(toks)
    # 2) senão: a maior sequência de palavras com maiúscula (tirando tratamentos como 'Seu'/'Dona')
    melhor = ""
    for m in re.finditer(rf"{CAP}(?:\s+(?:(?:d[aeo]s?)\s+)?{CAP})*", r):
        seq = " ".join(t for t in m.group(0).split() if normalizar(t) not in TRATAMENTO)
        if len(seq) > len(melhor):
            melhor = seq
    if melhor:
        return melhor
    # 3) texto todo em minúsculas (transcrição automática sem maiúsculas): tira a saudação do começo e pega as palavras até 'eu/tenho/sou...'
    toks, ini = normalizar(r).split(), 0
    while ini < len(toks) and toks[ini] in SAUDACAO:
        ini += 1
    nome = []
    for t in toks[ini:]:
        if t in STOP_NOME:
            break
        nome.append(t)
    if 2 <= len(nome) <= 6:
        return " ".join(nome).title()
    return None


def a_idade(pares):
    return b_idade(pares)           # o analisador de idade (dígitos + número por extenso) é por regras e serve aos dois métodos


NAO_INFORMA = r"prefiro n[aã]o|prefiro num|n[aã]o quero|num quero|n[aã]o vou (?:dizer|falar)|n[aã]o informar|n[aã]o precisa"
LEX_GENERO = [("Feminino", r"mulhe|feminin|moca|menina"), ("Masculino", r"homem|homi\b|masculin|rapaz|moco|menino")]
LEX_COR = [("Parda", r"pard[oa]|moren[oa]"), ("Preta", r"pret[oa]|negr[oa]"), ("Branca", r"branc[oa]"),
           ("Amarela", r"amarel[oa]"), ("Indígena", r"indigena|indio")]


def _lexico(resposta, lex):
    t = normalizar(resposta)
    if re.search(normalizar(NAO_INFORMA), t):
        return "Não informado"
    achados = [(m.start(), nome) for nome, rx in lex if (m := re.search(rx, t))]
    return min(achados)[1] if achados else "Não informado"


def a_genero(pares):
    p = par_da_rota(pares, "gen")
    return _lexico(p["resposta"], LEX_GENERO) if p else None


def a_cor(pares):
    p = par_da_rota(pares, "cor")
    return _lexico(p["resposta"], LEX_COR) if p else None


def extrair_a(pares, modelos=None):
    f = {"codigo_entrevista": a_codigo, "entrevistador": a_entrevistador, "empresa_alvo": a_empresa,
         "nome_entrevistado": a_nome, "idade": a_idade, "genero": a_genero, "municipio": a_municipio,
         "comunidade": a_comunidade, "cor_raca": a_cor}
    return {c: fn(pares) for c, fn in f.items()}


# ======================================================================= Método B
UNI = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8, "nove": 9}
TEEN = {"dez": 10, "onze": 11, "doze": 12, "treze": 13, "catorze": 14, "quatorze": 14, "quinze": 15, "dezesseis": 16,
        "dezessete": 17, "dezoito": 18, "dezenove": 19}
DEZ = {"vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60, "setenta": 70, "oitenta": 80, "noventa": 90}
RE_EXTENSO = re.compile(r"\b(?:(" + "|".join(DEZ) + r")(?:(?:\s+e)+\s+(" + "|".join(UNI) + r"))?|(" + "|".join(TEEN) + r")|(" + "|".join(UNI) + r"))\s+anos?\b")


def b_idade(pares):
    p = par_da_rota(pares, "nome")
    if not p:
        return None
    t = normalizar(p["resposta"])
    cand = []
    if m := (re.search(r"(\d{1,3})\s*anos", t) or re.search(r"tenho\s+(\d{1,3})", t)):
        cand.append((m.start(), int(m.group(1))))
    if m := RE_EXTENSO.search(t):
        d, u, teen, uni = m.groups()
        cand.append((m.start(), DEZ[d] + (UNI[u] if u else 0) if d else TEEN[teen] if teen else UNI[uni]))
    return min(cand)[1] if cand else None


def candidatos(texto):
    """Sequências de palavras com maiúscula (+ de/da/do), com o contexto ao redor (palavras antes/depois)."""
    toks = re.findall(r"S\.A\.|Ltda\.?|[A-Za-zÀ-ÿ][\wÀ-ÿ]*(?:[-'][\wÀ-ÿ]+)*|\d+|[^\w\s]", texto)
    eh_cap = lambda t: t[:1].isupper() and t not in ("S.A.", "Ltda", "Ltda.")
    saida, i = [], 0
    while i < len(toks):
        if eh_cap(toks[i]):
            j = i + 1
            while j < len(toks):
                if eh_cap(toks[j]):
                    j += 1
                elif toks[j].lower() in CONECT and j + 1 < len(toks) and eh_cap(toks[j + 1]):
                    j += 2
                else:
                    break
            ctx = lambda k: normalizar(toks[k]) if 0 <= k < len(toks) else "<fim>"
            pont = lambda k: "<p>" if (0 <= k < len(toks) and not re.match(r"\w", toks[k])) or k < 0 else ctx(k)
            saida.append({"texto": " ".join(toks[i:j]), "toks": toks[i:j], "p1": pont(i - 1), "p2": pont(i - 2),
                          "n1": pont(j), "n2": pont(j + 1), "ini": i == 0 or not re.match(r"\w", toks[i - 1])})
            i = j
        else:
            i += 1
    return saida


def feats_candidato(c, rota, papel, pos):
    t = [normalizar(x) for x in c["toks"]]
    f = [f"rota={rota}", f"papel={papel}", f"pos={min(pos, 3)}", f"n={min(len(t), 5)}", f"ini={c['ini']}", f"p1={c['p1']}",
         f"p2={c['p2']}", f"p12={c['p2']}_{c['p1']}", f"n1={c['n1']}", f"n2={c['n2']}", f"t1={t[0]}", f"tl={t[-1]}",
         f"trat={t[0] in TRATAMENTO}"]
    return f + [f"w={x}" for x in t if x not in CONECT]


def candidatos_do_perfil(pares):
    """Todos os candidatos das perguntas/respostas de 'nome' e 'mun' (+ abertura), já com suas características."""
    saida = []
    for pos, p in enumerate(pares):
        if p["rota"] not in ("nome", "mun"):
            continue
        for papel, texto in (("Q", p["pergunta"]), ("R", p["resposta"])):
            for c in candidatos(texto):
                saida.append((c, feats_candidato(c, p["rota"], papel, pos)))
    return saida


CLASSE_DE = {"entrevistador": "ENTR", "empresa_alvo": "EMP", "nome_entrevistado": "NOME", "municipio": "MUN", "comunidade": "COM"}


def treinar_b(entrevistas):
    """entrevistas: [(pares_roteados, valores_gold)]. Devolve os modelos do método B."""
    cand, gen, cor = [], [], []
    for pares, val in entrevistas:
        alvo = {chave(val[c]): cl for c, cl in CLASSE_DE.items() if val.get(c)}
        for c, feats in candidatos_do_perfil(pares):
            cand.append((feats, alvo.get(chave(c["texto"]), "OUTRO")))
        for rota, lista, campo in (("gen", gen, "genero"), ("cor", cor, "cor_raca")):
            p = par_da_rota(pares, rota)
            if p and val.get(campo):
                lista.append((feats_texto(p["resposta"]), val[campo]))
    return {"cand": NaiveBayes().treinar(cand), "genero": NaiveBayes().treinar(gen), "cor_raca": NaiveBayes().treinar(cor)}


def extrair_b(pares, modelos):
    out = {"codigo_entrevista": a_codigo(pares), "idade": b_idade(pares)}
    # campos de texto livre: escolhe o candidato com maior probabilidade de ser da classe
    cands = candidatos_do_perfil(pares)
    probs = [(c, modelos["cand"].probabilidades(f)) for c, f in cands]
    for campo, cl in CLASSE_DE.items():
        validos = [(pr.get(cl, 0.0), len(c["toks"]), c["texto"]) for c, pr in probs]
        out[campo] = max(validos)[2] if validos and max(validos)[0] > 0 else None
    for campo, rota in (("genero", "gen"), ("cor_raca", "cor")):
        p = par_da_rota(pares, rota)
        out[campo] = modelos[campo].prever(feats_texto(p["resposta"])) if p else None
    return out


METODOS = {"A_regras": extrair_a, "B_treinado": extrair_b}
