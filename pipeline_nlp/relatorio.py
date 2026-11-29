# -*- coding: utf-8 -*-
"""ETAPA 6 — Relatório final narrativo a partir da MATRIZ.

    python -m pipeline_nlp.relatorio --matriz Gabarito/matriz_pipeline.xlsx --saida Gabarito/relatorio_final.docx --metodo llm
    python -m pipeline_nlp.relatorio --matriz Gabarito/matriz_pipeline.xlsx --metodo frases      # sem LLM (não precisa do Ollama)

Fluxo: matriz (25 colunas) -> AGREGAR (contagens, percentuais, citações representativas) -> FATOS por seção -> texto.
Os dois métodos recebem exatamente os mesmos fatos:
  A "frases"  : cada fato vira uma frase por modelos escritos à mão (sem LLM). É o plano B e a linha de base.
  B "llm"     : o Ollama (padrão llama3) redige a seção em prosa a partir dos fatos; o prompt proíbe inventar números.
Os números do texto do LLM são conferidos contra os fatos (`verificar_numeros`); seção que falhar no Ollama cai para o método A.
A estrutura segue o relatório gabarito (introdução/perfil, dinâmica populacional, serviços e infraestrutura, segurança e meio ambiente,
percepção sobre a mineradora e demandas).
"""
import argparse
import hashlib
import json
import re
import time
from collections import Counter
from datetime import date
from pathlib import Path

import openpyxl

from . import config, listas
from .texto import palavras

LISTAS_POR_SECAO = {2: ["impactos_migracao"], 3: ["sobrecarga_outros_servicos"], 4: ["delitos_mais_comuns", "impactos_ambientais_saude"],
                    5: ["efeitos_positivos_mineradora", "efeitos_negativos_mineradora", "demandas_comunidade"]}
TITULOS = {1: "1. Contexto e Perfil da Amostra", 2: "2. Dinâmica Populacional e Impactos Sociais",
           3: "3. Serviços Públicos e Infraestrutura", 4: "4. Segurança, Meio Ambiente e Saúde Ambiental",
           5: "5. Percepção sobre a Mineradora e Demandas da Comunidade"}
POSITIVOS_MIGRACAO = {"M1", "M2"}                      # os demais códigos de impactos_migracao são ônus
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]


# ------------------------------------------------------------------------------------------------ leitura da matriz
def _bool(v):
    if isinstance(v, str):
        return v.strip().lower() in ("true", "verdadeiro", "sim", "1")
    return bool(v) if v is not None else None


def linhas_de_planilha(ws, taxonomia):
    """Lê uma aba de matriz (cabeçalho na 1ª linha) -> lista de dicts; listas viram listas de (código, rótulo)."""
    cab, *linhas = list(ws.iter_rows(values_only=True))
    saida = []
    for r in linhas:
        d = dict(zip(cab, r))
        if not d.get("codigo_entrevista"):
            continue
        for c in config.CAMPOS_LISTA:
            rot2cod = {rot: cod for cod, (rot, _) in taxonomia[c].items()}
            d[c] = [(rot2cod[x.strip()], x.strip()) for x in str(d.get(c) or "").split(";") if x.strip() in rot2cod]
        for c in ("percebeu_trabalhadores_fora", "sobrecarga_saude", "conhece_mineradora"):
            d[c] = _bool(d.get(c))
        try:
            d["idade"] = int(d["idade"])
        except (TypeError, ValueError):
            d["idade"] = None
        saida.append(d)
    return saida


def carregar_matriz(caminho, taxonomia=None, abas=("Matriz",)):
    taxonomia = taxonomia or listas.carregar_taxonomia()
    wb = openpyxl.load_workbook(str(caminho), read_only=True, data_only=True)
    linhas = []
    for aba in abas:
        linhas += linhas_de_planilha(wb[aba], taxonomia)
    return sorted(linhas, key=lambda d: str(d["codigo_entrevista"]))


# ------------------------------------------------------------------------------------------------ agregação
def _central(textos, k=1):
    """Os k textos mais 'centrais' (mais parecidos, em média, com os demais) = os relatos mais representativos."""
    vs = [Counter(palavras(t, stop=True)) for t in textos]

    def cos(a, b):
        num = sum(a[w] * b[w] for w in a if w in b)
        den = (sum(x * x for x in a.values()) * sum(x * x for x in b.values())) ** 0.5
        return num / den if den else 0.0
    pont = [sum(cos(v, w) for j, w in enumerate(vs) if j != i) for i, v in enumerate(vs)]
    ordem = sorted(range(len(textos)), key=lambda i: -pont[i])
    return [textos[i] for i in ordem[:k]]


def _curto(texto, limite=230):
    frases = re.split(r"(?<=[.!?…])\s+", str(texto).strip())
    saida = ""
    for f in frases:
        if saida and len(saida) + len(f) > limite:
            break
        saida = (saida + " " + f).strip()
    return saida[:limite + 40].rstrip(" ,;")


def agregar(linhas, taxonomia):
    n = len(linhas)
    F = {"n": n, "listas": {}, "citacoes": {}}
    idades = [d["idade"] for d in linhas if d["idade"]]
    F["idade"] = (round(sum(idades) / len(idades)), min(idades), max(idades)) if idades else None
    for c in ("genero", "cor_raca", "comunidade", "municipio", "empresa_alvo", "comunidade_tradicional", "percepcao_violencia", "sentimento_geral_empresa"):
        F[c] = Counter(d[c] for d in linhas if d.get(c))
    for c in ("percebeu_trabalhadores_fora", "sobrecarga_saude", "conhece_mineradora"):
        F[c] = sum(1 for d in linhas if d.get(c))
    for c in config.CAMPOS_LISTA:
        cont = Counter(x for d in linhas for x in d[c])
        F["listas"][c] = sorted(((cod, rot, k) for (cod, rot), k in cont.items()), key=lambda t: (-t[2], t[0]))
    for c in ("mudanca_praticas_culturais", "impacto_oportunidades_trabalho", "qualidade_agua_esgoto"):
        textos = [str(d[c]).strip() for d in linhas if d.get(c) and len(palavras(str(d[c]))) >= 8]
        F["citacoes"][c] = [_curto(t) for t in _central(textos, 2)] if textos else []
    return F


# ------------------------------------------------------------------------------------------------ fatos por seção (método A = estas frases)
def _pc(k, n):
    return f"{round(100 * k / n)}%"


def _ents(k):
    return f"{k} entrevistado" + ("" if k == 1 else "s")


def _jn(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " e " + xs[-1] if xs else ""


def _min(s):
    return s[0].lower() + s[1:] if s and not s[:2].isupper() else s


LIMIAR_TEMA = 0.30      # um tema entra no texto se foi citado por pelo menos 30% dos entrevistados (mínimo 3 temas, máximo 8 por parágrafo)


def _itens(lista, F, k=None, codigos=None):
    n = F["n"]
    base = [t for t in lista if codigos is None or t[0] in codigos]
    its = [t for t in base if t[2] / n >= LIMIAR_TEMA]
    if len(its) < 3:
        its = base[:3]
    return [f"{_min(rot)} ({q} de {n}; {_pc(q, n)})" for _, rot, q in its[:8]]


def fatos(secao, F):
    """Lista de parágrafos; cada parágrafo é uma lista de frases-fato (texto pronto, com números)."""
    n, L, C = F["n"], F["listas"], F["citacoes"]
    P = []
    if secao == 1:
        loc = _jn(f"{c}" for c, _ in F["comunidade"].most_common())
        mun = _jn(m for m, _ in F["municipio"].most_common())
        emp = _jn(e for e, _ in F["empresa_alvo"].most_common())
        P.append([f"Este diagnóstico reúne {n} entrevistas qualitativas realizadas em {loc} ({mun}), sobre a percepção dos moradores em relação {'à' if len(F['empresa_alvo']) == 1 else 'às empresas'} {emp}."])
        fr = []
        if F["idade"]:
            fr.append(f"Os entrevistados têm idade média de {F['idade'][0]} anos, variando de {F['idade'][1]} a {F['idade'][2]} anos.")
        nome = {"Feminino": "mulheres", "Masculino": "homens", "Não informado": "pessoas sem gênero informado"}
        nome1 = {"Feminino": "mulher", "Masculino": "homem", "Não informado": "pessoa sem gênero informado"}
        fr.append("A amostra é composta por " + _jn(f"{k} " + (nome1.get(g, g.lower()) if k == 1 else nome.get(g, g.lower())) for g, k in F["genero"].most_common()) + ".")
        trad = {g: k for g, k in F["comunidade_tradicional"].items() if g not in ("Não", "Não abordado")}
        if trad:
            fr.append(f"{_ents(sum(trad.values()))} {'se identifica' if sum(trad.values()) == 1 else 'se identificam'} como {'pertencente' if sum(trad.values()) == 1 else 'pertencentes'} a comunidades tradicionais ({_jn(f'{g.lower()}: {k}' for g, k in trad.items())}).")
        P.append(fr)
        P.append([f"{_pc(F['conhece_mineradora'], n)} dos entrevistados conhecem a mineradora e {_pc(F['percebeu_trabalhadores_fora'], n)} perceberam a chegada de trabalhadores de fora.",
                  "O sentimento geral em relação à empresa é " + _jn(f"{s.lower()} para {_ents(k)} ({_pc(k, n)})" for s, k in F["sentimento_geral_empresa"].most_common()) + "."])
    elif secao == 2:
        pos = _itens(L["impactos_migracao"], F, 3, POSITIVOS_MIGRACAO)
        neg = _itens([t for t in L["impactos_migracao"] if t[0] not in POSITIVOS_MIGRACAO], F, 6)
        fr = []
        if neg:
            fr.append("Entre os impactos associados à chegada de trabalhadores de fora, os mais citados como ônus foram " + _jn(neg) + ".")
        if pos:
            fr.append("No campo econômico, os efeitos positivos apontados foram " + _jn(pos) + ".")
        P.append(fr)
        for campo, abertura in (("mudanca_praticas_culturais", "Sobre as práticas culturais, o relato mais representativo foi"),
                                ("impacto_oportunidades_trabalho", "Sobre as oportunidades de trabalho, o relato mais representativo foi")):
            if C[campo]:
                P.append([f"{abertura}: “{C[campo][0]}”"])
    elif secao == 3:
        P.append([f"{_pc(F['sobrecarga_saude'], n)} dos entrevistados ({F['sobrecarga_saude']} de {n}) afirmam que o atendimento de saúde ficou sobrecarregado."])
        it = _itens(L["sobrecarga_outros_servicos"], F, 6)
        if it:
            P.append(["Outros serviços públicos apontados como sobrecarregados foram " + _jn(it) + "."])
        if C["qualidade_agua_esgoto"]:
            P.append([f"Sobre água, esgoto e infraestrutura, o relato mais representativo foi: “{C['qualidade_agua_esgoto'][0]}”"])
    elif secao == 4:
        v = F["percepcao_violencia"]
        P.append(["Sobre a segurança desde a chegada da empresa, " + _jn(f"{_ents(k)} ({_pc(k, n)}) {'disse' if k == 1 else 'disseram'} \"{s.lower()}\"" for s, k in v.most_common()) + "."])
        it = _itens(L["delitos_mais_comuns"], F, 6)
        if it:
            P.append(["Os delitos mais citados foram " + _jn(it) + "."])
        it = _itens(L["impactos_ambientais_saude"], F, 6)
        if it:
            P.append(["Quanto ao meio ambiente e à saúde, os impactos mais citados foram " + _jn(it) + "."])
    elif secao == 5:
        it = _itens(L["efeitos_positivos_mineradora"], F, 5)
        if it:
            P.append(["Como efeitos positivos da mineradora, os entrevistados citaram " + _jn(it) + "."])
        it = _itens(L["efeitos_negativos_mineradora"], F, 6)
        if it:
            P.append(["Como efeitos negativos, citaram " + _jn(it) + "."])
        it = _itens(L["demandas_comunidade"], F, 6)
        if it:
            P.append(["As demandas da comunidade para a empresa foram " + _jn(it) + "."])
    return [p for p in P if p]


def texto_a(secao, F):
    return "\n\n".join(" ".join(p) for p in fatos(secao, F)).replace("S.A..", "S.A.").replace("Ltda..", "Ltda.")


# ------------------------------------------------------------------------------------------------ método B: Ollama
def prompt_b(secao, F):
    fatos_txt = "\n".join("- " + s for p in fatos(secao, F) for s in p)
    return (
        "Você é um cientista social sênior redigindo um relatório executivo de diagnóstico socioambiental para a diretoria de uma mineradora. "
        "Escreva em português do Brasil, em tom analítico, objetivo e fluido.\n"
        "REGRAS: (1) escreva de 1 a 3 parágrafos em texto corrido, SEM tópicos, listas, títulos ou marcadores; "
        "(2) use SOMENTE os fatos abaixo — não invente números, nomes, lugares nem causas; "
        "(3) mantenha todos os números e percentuais exatamente como estão; (4) agrupe temas parecidos e mostre relações de causa e efeito apenas quando os fatos permitirem; "
        "(5) não escreva introdução do tipo \"Aqui está\" nem conclusão genérica; devolva apenas o texto da seção.\n\n"
        f"SEÇÃO: {TITULOS[secao][3:]}\nFATOS:\n{fatos_txt}\n"
    )


def _cache():
    f = config.RESULTADOS / "cache_llm.json"
    try:
        return f, json.load(open(f, encoding="utf-8"))
    except (OSError, ValueError):
        return f, {}


LIMITE_SEG = 900        # tempo máximo por seção (CPU lenta: aumente com --limite-seg)


def chamar_ollama(prompt, modelo="llama3", temperatura=0.2, rotulo="", max_tokens=450, limite_seg=None):
    """Devolve o texto ou None se o Ollama não estiver disponível ou passar do limite (a seção então cai para o método A).
    A resposta vem em fluxo (stream): o tempo só estoura se a geração passar de `limite_seg` no total, e não mais por 'silêncio' do servidor.
    Mostra o progresso, limita o tamanho e guarda cada resposta em resultados/cache_llm.json (mesmo prompt + modelo = nunca chama de novo)."""
    limite_seg = limite_seg or LIMITE_SEG
    chave = hashlib.sha1((modelo + "|" + prompt).encode("utf-8")).hexdigest()
    arq, cache = _cache()
    if chave in cache:
        print(f"  [Ollama {modelo}] {rotulo} — resposta já guardada (cache)", flush=True)
        return cache[chave]
    print(f"  [Ollama {modelo}] {rotulo} — gerando... (limite {limite_seg}s; em CPU pode levar vários minutos)", flush=True)
    t0, pedacos = time.time(), []
    try:
        import ollama
        cliente = ollama.Client(timeout=limite_seg)
        for k, parte in enumerate(cliente.chat(model=modelo, messages=[{"role": "user", "content": prompt}], stream=True,
                                               options={"temperature": temperatura, "num_predict": max_tokens})):
            pedacos.append(parte["message"]["content"])
            if k and k % 60 == 0:
                print(f"    ... {k} trechos, {time.time() - t0:.0f}s", flush=True)
            if time.time() - t0 > limite_seg:
                raise TimeoutError(f"passou de {limite_seg}s")
        texto = re.sub(r"^\s*[-*•]\s+", "", "".join(pedacos).strip(), flags=re.M) or None
    except Exception as e:                                          # noqa: BLE001 — Ollama fora do ar, modelo ausente, tempo esgotado etc.
        print(f"  [Ollama indisponível ou lento demais: {type(e).__name__}: {str(e)[:80]}]", flush=True)
        return None
    print(f"    pronto em {time.time() - t0:.0f}s", flush=True)
    if texto:
        cache[chave] = texto
        arq.parent.mkdir(parents=True, exist_ok=True)
        json.dump(cache, open(arq, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return texto


def texto_b(secao, F, modelo="llama3"):
    return chamar_ollama(prompt_b(secao, F), modelo, rotulo=f"seção {secao} de {len(TITULOS)}")


# ------------------------------------------------------------------------------------------------ verificação dos números
_NUM = re.compile(r"\d+")


def numeros(texto):
    return [int(x) for x in _NUM.findall(texto)]


def verificar_numeros(texto, secao, F):
    """Cada número do texto gerado precisa existir nos fatos da seção. Devolve (números ok, total, lista dos que não existem)."""
    permitidos = set(numeros(" ".join(s for p in fatos(secao, F) for s in p)))
    usados = numeros(texto)
    sem_base = [x for x in usados if x not in permitidos]
    return len(usados) - len(sem_base), len(usados), sorted(set(sem_base))


# ------------------------------------------------------------------------------------------------ montagem do documento
METODOS = {"frases": texto_a, "llm": texto_b}


def gerar_secoes(F, metodo="frases", modelo="llama3"):
    saida, origem = {}, {}
    for s in TITULOS:
        t = None
        if metodo == "llm" and not (origem and all(o == "frases" for o in origem.values())):      # se as seções anteriores falharam, não insiste
            t = texto_b(s, F, modelo)
            if t:
                ok, tot, ruins = verificar_numeros(t, s, F)
                if ruins:
                    print(f"  [seção {s}: números sem base nos fatos: {ruins} — revise o texto]")
        saida[s] = t or texto_a(s, F)
        origem[s] = "llm" if t else "frases"
    return saida, origem


def escrever_docx(F, secoes, origem, caminho, modelo="llama3"):
    from docx import Document
    doc = Document()
    doc.add_heading("RELATÓRIO EXECUTIVO: DIAGNÓSTICO SOCIOECONÔMICO E PERCEPÇÃO COMUNITÁRIA", 1)
    hoje = date.today()
    for rot, v in (("Localidade", _jn(c for c, _ in F["comunidade"].most_common()) + " (" + _jn(m for m, _ in F["municipio"].most_common()) + ")"),
                   ("Empreendimento alvo", _jn(e for e, _ in F["empresa_alvo"].most_common())),
                   ("Amostra", f"{F['n']} entrevistas qualitativas"), ("Data de referência", f"{MESES[hoje.month - 1].capitalize()} de {hoje.year}")):
        p = doc.add_paragraph()
        p.add_run(rot + ": ").bold = True
        p.add_run(v)
    for s, t in secoes.items():
        doc.add_heading(TITULOS[s], 2)
        for par in re.split(r"\n\s*\n", t):
            if par.strip():
                doc.add_paragraph(par.strip())
    doc.add_heading("Nota metodológica", 2)
    llm = [str(s) for s, o in origem.items() if o == "llm"]
    doc.add_paragraph(
        "As informações foram extraídas das transcrições por técnicas de Processamento de Linguagem Natural (leitura e segmentação das falas, roteamento pergunta-campo, "
        "extratores de perfil, categorias, listas de temas e trechos de texto livre) e consolidadas em uma matriz de perguntas e respostas. Os números deste relatório "
        "são contagens simples dessa matriz. "
        + (f"{'Todas as seções foram redigidas' if len(llm) == len(origem) else 'As seções ' + ', '.join(llm) + ' foram redigidas'} pelo modelo {modelo} (Ollama, execução local) "
           f"a partir de fatos agregados da matriz{'; as demais foram montadas por modelos de frase, sem LLM' if len(llm) < len(origem) else ''}. "
           "O modelo reescreve apenas os fatos fornecidos; interpretações de causa e efeito no texto são do redator automático e devem ser revisadas. " if llm
           else "O texto foi montado por modelos de frase, sem uso de LLM. ")
        + "Por ser uma amostra qualitativa pequena, os percentuais descrevem os entrevistados e não devem ser lidos como estatística da população.")
    Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(caminho))


def main():
    global LIMITE_SEG
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--matriz", default=str(config.BASE / "Gabarito" / "matriz_pipeline.xlsx"))
    ap.add_argument("--saida", default=str(config.BASE / "Gabarito" / "relatorio_final.docx"))
    ap.add_argument("--metodo", choices=list(METODOS), default="llm")
    ap.add_argument("--empresa", help="só entrevistas cuja empresa contenha este texto (um relatório por empresa/localidade)")
    ap.add_argument("--comunidade", help="só entrevistas cuja comunidade ou município contenha este texto")
    ap.add_argument("--limite-seg", type=int, default=LIMITE_SEG, help="tempo máximo, em segundos, por seção no Ollama (padrão 900)")
    ap.add_argument("--modelo", default="llama3", help="modelo do Ollama (padrão llama3)")
    a = ap.parse_args()
    LIMITE_SEG = a.limite_seg
    tx = listas.carregar_taxonomia()
    linhas = carregar_matriz(a.matriz, tx)
    if a.empresa:
        linhas = [d for d in linhas if a.empresa.lower() in str(d.get("empresa_alvo", "")).lower()]
    if a.comunidade:
        linhas = [d for d in linhas if a.comunidade.lower() in (str(d.get("comunidade", "")) + " " + str(d.get("municipio", ""))).lower()]
    if not linhas:
        raise SystemExit("Nenhuma entrevista passou pelos filtros.")
    F = agregar(linhas, tx)
    secoes, origem = gerar_secoes(F, a.metodo, a.modelo)
    escrever_docx(F, secoes, origem, a.saida, a.modelo)
    print(f"Relatório com {F['n']} entrevistas -> {a.saida}  (seções: {origem})")


if __name__ == "__main__":
    main()
