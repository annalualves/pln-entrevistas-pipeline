# -*- coding: utf-8 -*-
"""Avaliador do pipeline.  Uso (a partir da pasta Trab_NLP):

    python -m pipeline_nlp.avaliar                    # etapas 0 e 1, conjunto dev
    python -m pipeline_nlp.avaliar --etapa 1          # ou 0, 2, 3, 4, 5, 6
    python -m pipeline_nlp.avaliar --conjunto teste   # SÓ no final: o conjunto de teste não deve guiar nenhum ajuste
    python -m pipeline_nlp.avaliar --varrer-limiar    # mostra como o limiar do método B muda o resultado (dev)

Cada etapa é avaliada isoladamente (recebe a entrada CERTA do gabarito), para saber de qual etapa vem cada erro.
"""
import argparse
import csv
import json
import re
from pathlib import Path

import openpyxl

from . import categorias, config, graficos, leitura, listas, perfil, pipeline, relatorio, roteamento, texto_livre
from .metricas import acuracia, confusoes, intervalo_bootstrap, por_classe, prf, rouge_l, rouge_n
from .texto import normalizar, palavras


def carregar_gold(conjunto):
    gold = {}
    for arq in ("pares_com_relatorio.json", "pares_planejadas.json"):
        gold.update(json.load(open(config.GOLD / arq, encoding="utf-8")))
    if conjunto != "todos":
        gold = {k: v for k, v in gold.items() if v["conjunto"] == conjunto}
    return dict(sorted(gold.items(), key=lambda kv: kv[1]["codigo"]))


def salvar_csv(nome, cabecalho, linhas):
    (config.RESULTADOS / "detalhes").mkdir(parents=True, exist_ok=True)
    with open(config.RESULTADOS / "detalhes" / nome, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(cabecalho)
        w.writerows(linhas)


RESUMO = {}      # números principais de cada etapa; vai para resultados/resumo_<conjunto>.json (usado no painel)


def f2(x):
    return f"{x:.3f}".replace(".", ",")


# ------------------------------------------------------------------ etapa 0
def etapa0(gold, conjunto):
    print("\n=== ETAPA 0 — Leitura: entrevistador + separação em pares pergunta/resposta ===")
    linhas, resumo = [], []
    for nome_metodo, metodo in leitura.METODOS.items():
        ent_ok, tp, fp, fn, exatos, total = 0, 0, 0, 0, 0, 0
        por_ent = []
        for arq, g in gold.items():
            turnos = leitura.ler_turnos(config.TRANSCRICOES / arq)
            r = metodo(turnos)
            acertou = r["entrevistador"] == g["entrevistador_label"]
            ent_ok += acertou
            gi = {p["turno_idx"]: p for p in g["pares"]}
            pi = {p["turno_idx"]: p for p in r["pares"]}
            a, b, c = len(gi.keys() & pi.keys()), len(pi.keys() - gi.keys()), len(gi.keys() - pi.keys())
            tp, fp, fn = tp + a, fp + b, fn + c
            ex = sum(1 for k in gi.keys() & pi.keys() if normalizar(gi[k]["resposta"]) == normalizar(pi[k]["resposta"]))
            exatos, total = exatos + ex, total + len(gi)
            por_ent.append([(1, 1)] * a + [(1, 0)] * c + [(0, 1)] * b)
            linhas.append([nome_metodo, g["codigo"], arq, g["conjunto"], int(acertou), r["entrevistador"], len(gi), len(pi), a, b, c, ex])
        p, rv, f = prf(tp, fp, fn)
        n = len(gold)
        resumo.append((nome_metodo, ent_ok / n, p, rv, f, exatos / total))
    print(f"  {len(gold)} entrevistas | {sum(len(g['pares']) for g in gold.values())} pares no gabarito")
    print(f"  {'método':<12}{'acertou entrevistador':>24}{'precisão':>10}{'revocação':>11}{'F1 limites':>12}{'pares exatos':>14}")
    for m, e, p, r, f, ex in resumo:
        print(f"  {m:<12}{e:>24.1%}{f2(p):>10}{f2(r):>11}{f2(f):>12}{ex:>14.1%}")
    RESUMO["etapa0"] = {"A": resumo[0][4], "B": resumo[1][4]}
    graficos.etapa0({"A_fixo": {"entrevistador": resumo[0][1], "f1": resumo[0][4], "exatos": resumo[0][5]},
                     "B_conteudo": {"entrevistador": resumo[1][1], "f1": resumo[1][4], "exatos": resumo[1][5]}},
                    len(gold), sum(len(g["pares"]) for g in gold.values()), conjunto)
    salvar_csv("etapa0_por_entrevista.csv", ["metodo", "codigo", "arquivo", "conjunto", "entrevistador_certo", "entrevistador_previsto",
               "pares_gold", "pares_previstos", "limites_certos", "limites_a_mais", "limites_faltando", "pares_exatos"], linhas)
    salvar_csv("etapa0_resumo.csv", ["metodo", "acerto_entrevistador", "precisao_limites", "revocacao_limites", "f1_limites", "pares_exatos"],
               [[m, f2(e), f2(p), f2(r), f2(f), f2(ex)] for m, e, p, r, f, ex in resumo])
    erros = [x for x in linhas if x[4] == 0 or x[9] or x[10] or x[11] < x[6]]
    if erros:
        print("  Entrevistas com algum problema (detalhes em resultados/detalhes/etapa0_por_entrevista.csv):")
        for x in erros[:12]:
            print(f"    {x[0]:<11}{x[1]}  entrevistador={x[5]}{'' if x[4] else ' (ERRADO)'}  limites a mais={x[9]} faltando={x[10]}  pares exatos={x[11]}/{x[6]}")


# ------------------------------------------------------------------ etapa 1
def etapa1(gold, conjunto="dev", limiar=None, silencioso=False):
    if limiar is not None:
        config.LIMIAR_B = limiar
    if not silencioso:
        print("\n=== ETAPA 1 — Roteamento: a que pergunta do roteiro cada par corresponde? (entrada = pares do gabarito) ===")
    resultados, erros = {}, []
    for metodo in roteamento.ESCOLHEDORES:
        todos_g, todos_p, por_ent, follow_g, follow_p = [], [], [], [], []
        for arq, g in gold.items():
            pares = g["pares"]
            prev = roteamento.rotear(pares, metodo)
            gs = [p["rota"] for p in pares]
            todos_g += gs
            todos_p += prev
            por_ent.append(list(zip(gs, prev)))
            for p, gg, pp in zip(pares, gs, prev):
                if p["followup"]:
                    follow_g.append(gg)
                    follow_p.append(pp)
                if gg != pp:
                    erros.append([metodo, g["codigo"], gg, pp, p["pergunta"][:140]])
        linhas, macro = por_classe(todos_g, todos_p, config.CLASSES)
        ic = intervalo_bootstrap(por_ent, lambda xs: acuracia([a for a, _ in xs], [b for _, b in xs]))
        resultados[metodo] = {"acc": acuracia(todos_g, todos_p), "macro": macro, "ic": ic, "linhas": linhas,
                              "follow": acuracia(follow_g, follow_p), "n_follow": len(follow_g), "n": len(todos_g),
                              "conf": confusoes(todos_g, todos_p), "gold": todos_g, "pred": todos_p}
    if silencioso:
        return resultados
    n = next(iter(resultados.values()))["n"]
    print(f"  {len(gold)} entrevistas | {n} pares | limiar do método B = {config.LIMIAR_B}")
    print(f"  {'método':<10}{'acurácia':>10}{'IC 95%':>20}{'F1 macro':>10}{'acerto nos acompanhamentos':>30}")
    for m, r in resultados.items():
        print(f"  {m:<10}{r['acc']:>10.1%}{'[' + format(r['ic'][0], '.1%') + ' ; ' + format(r['ic'][1], '.1%') + ']':>20}{f2(r['macro']):>10}"
              f"{r['follow']:>22.1%} (n={r['n_follow']})")
    print("\n  F1 por pergunta (A_regex | B_tfidf):")
    for c in config.CLASSES:
        a, b = resultados["A_regex"]["linhas"][c], resultados["B_tfidf"]["linhas"][c]
        print(f"    {c:<10} n={a[3]:<4} {f2(a[2])} | {f2(b[2])}")
    for m, r in resultados.items():
        print(f"\n  Confusões mais frequentes do método {m} (certo -> previsto: vezes):")
        for (gg, pp), k in r["conf"]:
            print(f"    {gg} -> {pp}: {k}")
    RESUMO["etapa1"] = {"A": resultados["A_regex"]["acc"], "B": resultados["B_tfidf"]["acc"]}
    graficos.etapa1(resultados, len(gold), conjunto)
    salvar_csv("etapa1_resumo.csv", ["metodo", "acuracia", "ic95_inf", "ic95_sup", "f1_macro", "acuracia_acompanhamentos", "n_pares"],
               [[m, f2(r["acc"]), f2(r["ic"][0]), f2(r["ic"][1]), f2(r["macro"]), f2(r["follow"]), r["n"]] for m, r in resultados.items()])
    salvar_csv("etapa1_por_pergunta.csv", ["metodo", "pergunta", "precisao", "revocacao", "f1", "n"],
               [[m, c, *map(f2, r["linhas"][c][:3]), r["linhas"][c][3]] for m, r in resultados.items() for c in config.CLASSES])
    salvar_csv("etapa1_erros.csv", ["metodo", "codigo", "certo", "previsto", "pergunta"], erros)
    print("\n  Lista completa dos erros: resultados/detalhes/etapa1_erros.csv")


# ------------------------------------------------------------------ etapa 2
def carregar_valores():
    """Valores certos da matriz gabarito: {codigo: {campo: valor}} (abas Gabarito e Planejadas)."""
    wb = openpyxl.load_workbook(str(config.MATRIZ_GABARITO), read_only=True)
    valores = {}
    for aba in ("Gabarito", "Planejadas"):
        linhas = list(wb[aba].iter_rows(values_only=True))
        for r in linhas[1:]:
            if r[0]:
                valores[r[0]] = dict(zip(linhas[0], r))
    return valores


def token_f1(a, b):
    ta, tb = (a or "").split(), (b or "").split()
    comuns = sum((Counter_(ta) & Counter_(tb)).values())
    if not ta or not tb:
        return float(ta == tb)
    p, r = comuns / len(ta), comuns / len(tb)
    return 2 * p * r / (p + r) if p + r else 0.0


def Counter_(x):
    from collections import Counter
    return Counter(x)


def _entrevista(g, valores):
    pares = [{"pergunta": p["pergunta"], "resposta": p["resposta"], "rota": p["rota"]} for p in g["pares"]]
    return pares, valores[g["codigo"]]


def etapa2(gold, conjunto):
    print("\n=== ETAPA 2 — Perfil (entrada = pares com a pergunta certa do gabarito) ===")
    valores = carregar_valores()
    ents = {arq: _entrevista(g, valores) for arq, g in gold.items()}
    if conjunto == "teste":
        modelo_unico = perfil.treinar_b([_entrevista(g, valores) for g in carregar_gold("dev").values()])
        print("  Método B treinado nas 20 entrevistas dev; avaliado nas de teste.")
    else:
        print("  Método B avaliado por 'deixa-uma-entrevista-de-fora': treina nas outras e testa nela.")
    res = {m: {c: [] for c in config.CAMPOS_PERFIL} for m in perfil.METODOS}
    por_ent = {m: [] for m in perfil.METODOS}
    linhas, erros = [], []
    for arq, (pares, val) in ents.items():
        modelos = modelo_unico if conjunto == "teste" else perfil.treinar_b([e for a, e in ents.items() if a != arq])
        for m, fn in perfil.METODOS.items():
            pred = fn(pares, modelos)
            acertos = []
            for c in config.CAMPOS_PERFIL:
                g, p = val[c], pred[c]
                ok = (int(g) == p) if c == "idade" and p is not None else (perfil.chave(g) == perfil.chave(p))
                tf = 1.0 if ok else (token_f1(perfil.chave(g), perfil.chave(p)) if c != "idade" else 0.0)
                res[m][c].append((ok, tf))
                acertos.append((1, int(ok)))
                linhas.append([m, gold[arq]["codigo"], c, g, p, int(ok), f2(tf)])
                if not ok:
                    erros.append([m, gold[arq]["codigo"], c, g, p])
            por_ent[m].append(acertos)
    print(f"  {len(ents)} entrevistas | acerto exato por campo (e F1 por palavras, que dá crédito parcial a nomes quase certos)")
    print(f"  {'campo':<20}{'A exato':>9}{'B exato':>9}{'A F1':>8}{'B F1':>8}")
    for c in config.CAMPOS_PERFIL:
        a, b = res["A_regras"][c], res["B_treinado"][c]
        mean = lambda xs, i: sum(x[i] for x in xs) / len(xs)
        print(f"  {c:<20}{mean(a, 0):>9.1%}{mean(b, 0):>9.1%}{mean(a, 1):>8.2f}{mean(b, 1):>8.2f}".replace(".", ",", 0))
    for m in perfil.METODOS:
        ic = intervalo_bootstrap(por_ent[m], lambda xs: sum(b for _, b in xs) / len(xs))
        tot = sum(b for ent in por_ent[m] for _, b in ent) / sum(len(ent) for ent in por_ent[m])
        print(f"  Média dos 9 campos — {m}: {tot:.1%}  IC95% [{ic[0]:.1%} ; {ic[1]:.1%}]")
    medias, por_campo = {}, {}
    for m in perfil.METODOS:
        ic = intervalo_bootstrap(por_ent[m], lambda xs: sum(b for _, b in xs) / len(xs))
        tot = sum(b for ent in por_ent[m] for _, b in ent) / sum(len(ent) for ent in por_ent[m])
        medias[m] = (tot, ic[0], ic[1])
        por_campo[m] = {c: sum(x[0] for x in res[m][c]) / len(ents) for c in config.CAMPOS_PERFIL}
    RESUMO["etapa2"] = {"A": medias["A_regras"][0], "B": medias["B_treinado"][0]}
    graficos.etapa2(por_campo, medias, len(ents), conjunto)
    salvar_csv("etapa2_resumo.csv", ["campo", "A_exato", "A_f1", "B_exato", "B_f1"],
               [[c, f2(sum(x[0] for x in res['A_regras'][c]) / len(ents)), f2(sum(x[1] for x in res['A_regras'][c]) / len(ents)),
                 f2(sum(x[0] for x in res['B_treinado'][c]) / len(ents)), f2(sum(x[1] for x in res['B_treinado'][c]) / len(ents))]
                for c in config.CAMPOS_PERFIL])
    salvar_csv("etapa2_por_campo.csv", ["metodo", "codigo", "campo", "certo", "previsto", "acertou", "f1_palavras"], linhas)
    salvar_csv("etapa2_erros.csv", ["metodo", "codigo", "campo", "certo", "previsto"], erros)
    print(f"  Erros do método A: {sum(1 for e in erros if e[0] == 'A_regras')} | do método B: {sum(1 for e in erros if e[0] == 'B_treinado')} (lista em resultados/detalhes/etapa2_erros.csv)")


# ------------------------------------------------------------------ etapa 3
def valor_gold(x):
    """A matriz guarda os verdadeiro/falso como fórmula '=TRUE()'; aqui viram True/False."""
    t = str(x).strip().upper()
    return True if t in ("=TRUE()", "TRUE") else False if t in ("=FALSE()", "FALSE") else x


def etapa3(gold, conjunto):
    print("\n=== ETAPA 3 — Categorias (entrada = pares com a pergunta certa do gabarito) ===")
    valores = carregar_valores()
    campos = list(config.CAMPOS_CATEGORIA)
    ents = {}
    for arq, g in gold.items():
        pares, val = _entrevista(g, valores)
        ents[arq] = (pares, {c: valor_gold(val[c]) for c in campos})
    if conjunto == "teste":
        dev = carregar_gold("dev")
        modelo_unico = categorias.treinar_b([(_entrevista(g, valores)[0], {c: valor_gold(valores[g["codigo"]][c]) for c in campos}) for g in dev.values()])
        print("  Método B treinado nas 20 entrevistas dev; avaliado nas de teste.")
    else:
        print("  Método B avaliado por 'deixa-uma-entrevista-de-fora'.")
    res = {m: {c: [] for c in campos} for m in categorias.METODOS}
    por_ent = {m: [] for m in categorias.METODOS}
    pares_gp = {m: {c: ([], []) for c in campos} for m in categorias.METODOS}
    erros = []
    for arq, (pares, val) in ents.items():
        modelos = modelo_unico if conjunto == "teste" else categorias.treinar_b([e for a, e in ents.items() if a != arq])
        for m, fn in categorias.METODOS.items():
            pred = fn(pares, modelos)
            ac = []
            for c in campos:
                ok = pred[c] == val[c]
                res[m][c].append(int(ok))
                ac.append((1, int(ok)))
                pares_gp[m][c][0].append(val[c])
                pares_gp[m][c][1].append(pred[c])
                if not ok:
                    erros.append([m, gold[arq]["codigo"], c, val[c], pred[c]])
            por_ent[m].append(ac)
    print(f"  {len(ents)} entrevistas | acerto por campo")
    print(f"  {'campo':<30}{'A':>8}{'B':>8}")
    for c in campos:
        print(f"  {c:<30}{sum(res['A_regras'][c]) / len(ents):>8.1%}{sum(res['B_treinado'][c]) / len(ents):>8.1%}")
    medias, por_campo = {}, {}
    for m in categorias.METODOS:
        ic = intervalo_bootstrap(por_ent[m], lambda xs: sum(b for _, b in xs) / len(xs))
        tot = sum(b for ent in por_ent[m] for _, b in ent) / sum(len(ent) for ent in por_ent[m])
        medias[m] = (tot, ic[0], ic[1])
        por_campo[m] = {c: sum(res[m][c]) / len(ents) for c in campos}
        print(f"  Média dos {len(campos)} campos — {m}: {tot:.1%}  IC95% [{ic[0]:.1%} ; {ic[1]:.1%}]")
    RESUMO["etapa3"] = {"A": medias["A_regras"][0], "B": medias["B_treinado"][0]}
    graficos.etapa2(por_campo, medias, len(ents), conjunto, campos=campos, titulo="Etapa 3 — Categorias e verdadeiro/falso",
                    nome_arquivo="etapa3_categorias", left=0.30)
    graficos.confusao_categorias({
        "percepcao_violencia": {"classes": ["Piorou", "Sem mudança", "Melhorou"], "A": pares_gp["A_regras"]["percepcao_violencia"], "B": pares_gp["B_treinado"]["percepcao_violencia"]},
        "sentimento_geral_empresa": {"classes": ["Negativo", "Misto", "Positivo", "Neutro"], "A": pares_gp["A_regras"]["sentimento_geral_empresa"], "B": pares_gp["B_treinado"]["sentimento_geral_empresa"]}},
        conjunto)
    salvar_csv("etapa3_erros.csv", ["metodo", "codigo", "campo", "certo", "previsto"], erros)
    print(f"  Erros do método A: {sum(1 for e in erros if e[0] == 'A_regras')} | do método B: {sum(1 for e in erros if e[0] == 'B_treinado')} (lista em resultados/detalhes/etapa3_erros.csv)")


def _f1_triplas(ts):
    tp, fp, fn = (sum(t[i] for t in ts) for i in range(3))
    return prf(tp, fp, fn)[2]


def etapa4(gold, conjunto):
    print("\n=== ETAPA 4 — Campos de lista (entrada = pares com a pergunta certa do gabarito) ===")
    valores = carregar_valores()
    tx = listas.carregar_taxonomia()
    ev = listas.carregar_evidencias(tx)
    campos = list(config.CAMPOS_LISTA)
    ents = {}
    for arq, g in gold.items():
        pares = [{"pergunta": p["pergunta"], "resposta": p["resposta"], "rota": p["rota"]} for p in g["pares"]]
        ents[arq] = (g["codigo"], pares, listas.valores_gold(valores[g["codigo"]], tx))
    if conjunto == "teste":
        dev = carregar_gold("dev")
        modelo_unico = listas.treinar_b(tx, [ev[g["codigo"]] for g in dev.values()])
        print(f"  Método B (parecença) usa os trechos-evidência das {len(dev)} entrevistas dev; avaliado nas de teste.")
    else:
        print("  Método B avaliado por 'deixa-uma-entrevista-de-fora'.")
    metodos = list(listas.METODOS)
    tot = {m: {c: [0, 0, 0] for c in campos} for m in metodos}              # tp, fp, fn por campo
    por_cod = {m: {c: {} for c in campos} for m in metodos}                 # tp, fp, fn por código
    exato = {m: {c: 0 for c in campos} for m in metodos}
    por_ent = {m: [] for m in metodos}
    erros = []
    for arq, (cod_ent, pares, gold_e) in ents.items():
        modelo = modelo_unico if conjunto == "teste" else listas.treinar_b(tx, [ev[c] for c, _, _ in
                                                                                  [v for a, v in ents.items() if a != arq]])
        for m in metodos:
            pred = listas.METODOS[m](pares, modelo)
            triplas = []
            for c in campos:
                g, p = gold_e[c], pred[c]
                tp, fp, fn = len(g & p), len(p - g), len(g - p)
                for i, v in enumerate((tp, fp, fn)):
                    tot[m][c][i] += v
                exato[m][c] += int(g == p)
                for k in g | p:
                    d = por_cod[m][c].setdefault(k, [0, 0, 0])
                    d[0] += int(k in g and k in p)
                    d[1] += int(k in p and k not in g)
                    d[2] += int(k in g and k not in p)
                triplas.append((tp, fp, fn))
                for k in sorted(p - g):
                    erros.append([m, cod_ent, c, "a_mais", k, tx[c][k][0]])
                for k in sorted(g - p):
                    erros.append([m, cod_ent, c, "faltou", k, tx[c][k][0]])
            por_ent[m].append(triplas)
    print(f"  {len(ents)} entrevistas | F1 por campo (precisão e revocação sobre os códigos de cada campo)")
    print(f"  {'campo':<32}{'A F1':>7}{'B F1':>7}   {'A exata':>8}{'B exata':>8}")
    f1c = {m: {c: prf(*tot[m][c])[2] for c in campos} for m in metodos}
    for c in campos:
        print(f"  {c:<32}{f1c[metodos[0]][c]:>7.2f}{f1c[metodos[1]][c]:>7.2f}   {exato[metodos[0]][c] / len(ents):>8.0%}{exato[metodos[1]][c] / len(ents):>8.0%}")
    resumo = {}
    for m in metodos:
        t = [sum(tot[m][c][i] for c in campos) for i in range(3)]
        p, r, f = prf(*t)
        ic = intervalo_bootstrap(por_ent[m], _f1_triplas)
        resumo[m] = (f, ic[0], ic[1], p, r)
        print(f"  {m}: F1 global {f:.3f}  IC95% [{ic[0]:.3f} ; {ic[1]:.3f}]  precisão {p:.3f}  revocação {r:.3f}")
    RESUMO["etapa4"] = {"A": resumo[metodos[0]][0], "B": resumo[metodos[1]][0]}
    ma, mb = (resumo[m] for m in metodos)
    graficos.etapa2({"A_regras": f1c[metodos[0]], "B_treinado": f1c[metodos[1]]},
                    {"A_regras": ma[:3], "B_treinado": mb[:3]}, len(ents), conjunto, campos=campos,
                    titulo="Etapa 4 — Campos de lista (vários códigos por campo)", nome_arquivo="etapa4_campos", left=0.31,
                    rotulos=("A: regras", "B: parecença com exemplos"), metrica="F1 (precisão × revocação) por campo; média = F1 global")
    # F1 por código: quais códigos da taxonomia cada método mais erra
    linhas_cod = []
    for m in metodos:
        for c in campos:
            for k, (a, b, d) in por_cod[m][c].items():
                linhas_cod.append([m, c, k, tx[c][k][0], a + d, a, b, d, f"{prf(a, b, d)[2]:.3f}".replace(".", ",")])
    salvar_csv("etapa4_por_codigo.csv", ["metodo", "campo", "codigo", "rotulo", "n_gabarito", "acertos", "a_mais", "faltaram", "f1"], linhas_cod)
    graficos.etapa4_codigos({m: {(c, k): prf(*v)[2] for c in campos for k, v in por_cod[m][c].items() if v[0] + v[2] > 0} for m in metodos},
                            {(c, k): tx[c][k][0] for c in campos for k in tx[c]}, conjunto, metodos)
    salvar_csv("etapa4_erros.csv", ["metodo", "codigo_entrevista", "campo", "tipo", "codigo", "rotulo"], erros)
    print(f"  Erros do método A: {sum(1 for e in erros if e[0] == metodos[0])} | do método B: {sum(1 for e in erros if e[0] == metodos[1])} "
          f"(lista em resultados/detalhes/etapa4_erros.csv)")


def etapa5(gold, conjunto):
    print("\n=== ETAPA 5 — Campos de texto livre (entrada = pares com a pergunta certa do gabarito) ===")
    valores = carregar_valores()
    campos = list(texto_livre.CAMPOS_TEXTO)
    ents = {}
    for arq, g in gold.items():
        pares = [{"pergunta": p["pergunta"], "resposta": p["resposta"], "rota": p["rota"]} for p in g["pares"]]
        ents[arq] = (pares, valores[g["codigo"]])
    if conjunto == "teste":
        modelo_unico = texto_livre.treinar_b([(_entrevista(g, valores)[0], valores[g["codigo"]]) for g in carregar_gold("dev").values()])
        print("  Método B treinado nas 20 entrevistas dev; avaliado nas de teste.")
    else:
        print("  Método B avaliado por 'deixa-uma-entrevista-de-fora'.")
    nomes = ["A_regras", "B_treinado", "sem_limpeza"]
    rl = {m: {c: [] for c in campos} for m in nomes}
    r1 = {m: {c: [] for c in campos} for m in nomes}
    exato = {m: {c: [] for c in campos} for m in nomes}
    por_ent = {m: [] for m in nomes}
    linhas = []
    for arq, (pares, val) in ents.items():
        modelos = modelo_unico if conjunto == "teste" else texto_livre.treinar_b([e for a, e in ents.items() if a != arq])
        pred = {"A_regras": texto_livre.extrair_a(pares), "B_treinado": texto_livre.extrair_b(pares, modelos),
                "sem_limpeza": {c: texto_livre.resposta_principal(pares, texto_livre.CAMPOS_TEXTO[c]) for c in campos}}
        for m in nomes:
            ac = []
            for c in campos:
                g, p = val[c] or "", pred[m][c] or ""
                tg, tp_ = texto_livre._toks(g), texto_livre._toks(p)
                a, b, e = rouge_l(tg, tp_), rouge_n(tg, tp_, 1), int(normalizar(g) == normalizar(p))
                rl[m][c].append(a)
                r1[m][c].append(b)
                exato[m][c].append(e)
                ac.append((1, a))
                if m != "sem_limpeza":
                    linhas.append([m, gold[arq]["codigo"], c, f2(a), f2(b), e, g, p])
            por_ent[m].append(ac)
    n = len(ents)
    mean = lambda xs: sum(xs) / len(xs)
    print(f"  {n} entrevistas | ROUGE-L F1 por campo (e % de textos idênticos ao gabarito)")
    print(f"  {'campo':<34}{'A':>8}{'B':>8}{'sem limpeza':>14}   {'A idêntico':>11}{'B idêntico':>11}")
    for c in campos:
        print(f"  {c:<34}{mean(rl['A_regras'][c]):>8.3f}{mean(rl['B_treinado'][c]):>8.3f}{mean(rl['sem_limpeza'][c]):>14.3f}   "
              f"{mean(exato['A_regras'][c]):>11.0%}{mean(exato['B_treinado'][c]):>11.0%}")
    medias, por_campo = {}, {}
    for m in nomes:
        ic = intervalo_bootstrap(por_ent[m], lambda xs: sum(b for _, b in xs) / len(xs))
        tot = mean([x for c in campos for x in rl[m][c]])
        medias[m] = (tot, ic[0], ic[1])
        por_campo[m] = {c: mean(rl[m][c]) for c in campos}
        print(f"  Média dos {len(campos)} campos — {m}: ROUGE-L {tot:.3f}  IC95% [{ic[0]:.3f} ; {ic[1]:.3f}]  | ROUGE-1 {mean([x for c in campos for x in r1[m][c]]):.3f}"
              f"  | idêntico {mean([x for c in campos for x in exato[m][c]]):.0%}")
    RESUMO["etapa5"] = {"A": medias["A_regras"][0], "B": medias["B_treinado"][0], "base": medias["sem_limpeza"][0]}
    graficos.etapa2(por_campo, medias, n, conjunto, campos=campos, titulo="Etapa 5 — Campos de texto livre",
                    nome_arquivo="etapa5_texto", left=0.34, rotulos=("A: regras", "B: treinado"),
                    metrica=f"ROUGE-L F1 por campo (sem limpar, a resposta inteira dá {medias['sem_limpeza'][0] * 100:.0f}%)")
    salvar_csv("etapa5_por_campo.csv", ["metodo", "codigo", "campo", "rouge_l", "rouge_1", "identico", "gabarito", "extraido"], linhas)
    print("  Textos campo a campo em resultados/detalhes/etapa5_por_campo.csv")


# ------------------------------------------------------------------------------------------------ etapa 6 — relatório
def _tokens_prefixo(texto):
    return {t[:5] for t in palavras(texto, stop=True)}


def _menciona(rotulo, texto_prefixos):
    """O tema (rótulo da taxonomia) aparece no texto? Basta 60% dos radicais (5 letras) das palavras do rótulo."""
    rad = [t[:5] for t in palavras(rotulo, stop=True)]
    return bool(rad) and sum(r in texto_prefixos for r in rad) / len(rad) >= 0.6


def _gabarito_relatorio():
    """Seções 2 a 5 do relatório gabarito (Gabarito/Gabarito - Trab NLP.docx), ou {} se o arquivo não estiver lá."""
    f = config.BASE / "Gabarito" / "Gabarito - Trab NLP.docx"
    if not f.exists():
        return {}
    from docx import Document
    secs, atual = {}, None
    for p in Document(str(f)).paragraphs:
        m = re.match(r"^(\d)\.", p.text.strip()) if p.style.name.startswith("Heading") else None
        if m:
            atual = int(m.group(1))
            secs[atual] = []
        elif atual and p.text.strip():
            secs[atual].append(p.text.strip())
    return {k: " ".join(v) for k, v in secs.items()}


def _erro_agregados(Fg, Fp):
    """Quanto a matriz prevista distorce os percentuais do relatório: erro médio absoluto, em pontos percentuais."""
    erros = []
    for c in config.CAMPOS_LISTA:
        g = {cod: k for cod, _, k in Fg["listas"][c]}
        p = {cod: k for cod, _, k in Fp["listas"][c]}
        erros += [abs(g.get(cod, 0) - p.get(cod, 0)) / Fg["n"] * 100 for cod in set(g) | set(p)]
    for c in ("sentimento_geral_empresa", "percepcao_violencia"):
        erros += [abs(Fg[c].get(k, 0) - Fp[c].get(k, 0)) / Fg["n"] * 100 for k in set(Fg[c]) | set(Fp[c])]
    for c in ("conhece_mineradora", "sobrecarga_saude", "percebeu_trabalhadores_fora"):
        erros.append(abs(Fg[c] - Fp[c]) / Fg["n"] * 100)
    return sum(erros) / len(erros)


def etapa6(gold, conjunto, modelos_llm=(), llm_pipeline=False):
    print("\n=== ETAPA 6 — Relatório final a partir da matriz ===")
    import tempfile
    from . import gerar_matriz
    tx = listas.carregar_taxonomia()
    mg = relatorio.carregar_matriz(config.MATRIZ_GABARITO, tx, abas=("Gabarito", "Planejadas"))
    caminho = Path(tempfile.gettempdir()) / "matriz_pipeline_avaliacao.xlsx"
    gerar_matriz.gerar(config.TRANSCRICOES, caminho, "melhor")
    mp = relatorio.carregar_matriz(caminho, tx)
    cods = {g["codigo"] for g in gold.values()}
    num = lambda c: int(c[-3:])
    grupos = ([("10 com relatório humano (ENT-042 a 051)", {c for c in cods if num(c) <= 51})] if conjunto != "teste" else []) + [(f"{len(cods)} entrevistas de {conjunto}", cods)]
    metodos = [("A: frases", "frases", None)] + [(f"B: Ollama {m}", "llm", m) for m in modelos_llm]
    ref = _gabarito_relatorio()
    resultados, linhas = {}, []
    for nome_g, cs in grupos:
        G = relatorio.agregar([d for d in mg if d["codigo_entrevista"] in cs], tx)
        P = relatorio.agregar([d for d in mp if d["codigo_entrevista"] in cs], tx)
        exigidos = {s: [(cod, rot) for c in cps for cod, rot, k in G["listas"][c] if k / G["n"] >= 0.30] for s, cps in relatorio.LISTAS_POR_SECAO.items()}
        n_exig = sum(len(v) for v in exigidos.values())
        erro = _erro_agregados(G, P)
        print(f"\n  Grupo: {nome_g}   | {n_exig} temas citados por >= 30% dos entrevistados (gabarito) | erro dos percentuais da matriz prevista: {erro:.1f} pontos percentuais")
        print(f"  {'método':<22}{'entrada':<12}{'cobertura':>10}{'fidelidade':>12}{'ROUGE-1':>9}{'ROUGE-L':>9}")
        for rot_m, met, mod in metodos:
            for entrada, F in (("gabarito", G), ("pipeline", P)):
                if met == "llm" and entrada == "pipeline" and not llm_pipeline:
                    continue                                   # o LLM é lento: por padrão só roda com a matriz do gabarito (--llm-ponta-a-ponta liga a outra)
                textos, _ = relatorio.gerar_secoes(F, met, mod or "llama3") if met == "llm" else relatorio.gerar_secoes(F, "frases")
                if met == "llm" and all(o == "frases" for o in _.values()):
                    print(f"  {rot_m:<22}Ollama indisponível — método B não avaliado")
                    break
                ok = tot = det = 0
                for s, lista in exigidos.items():
                    pref = _tokens_prefixo(textos[s])
                    det += sum(_menciona(rot, pref) for _, rot in lista)
                for s in textos:
                    a, b, _r = relatorio.verificar_numeros(textos[s], s, F)
                    ok, tot = ok + a, tot + b
                cob, fid = det / n_exig if n_exig else 1.0, ok / tot if tot else 1.0
                r1 = rl = None
                if ref and nome_g.startswith("10 com relatório"):
                    tg = palavras(" ".join(ref[s] for s in (2, 3, 4, 5) if s in ref))
                    th = palavras(" ".join(textos[s] for s in (2, 3, 4, 5)))
                    r1, rl = rouge_n(tg, th, 1), rouge_l(tg, th)
                resultados[(nome_g, rot_m, entrada)] = {"cobertura": cob, "fidelidade": fid, "rouge1": r1, "rougeL": rl}
                linhas.append([nome_g, rot_m, entrada, f2(cob), f2(fid), f2(r1) if r1 is not None else "", f2(rl) if rl is not None else ""])
                print(f"  {rot_m:<22}{entrada:<12}{cob:>10.3f}{fid:>12.3f}" + (f"{r1:>9.3f}{rl:>9.3f}" if r1 is not None else f"{'—':>9}{'—':>9}"))
        resultados[(nome_g, "erro_pp")] = erro
    graficos.etapa6(resultados, [m[0] for m in metodos], [g[0] for g in grupos], conjunto)
    salvar_csv("etapa6_relatorio.csv", ["grupo", "metodo", "entrada", "cobertura", "fidelidade", "rouge1", "rougeL"], linhas)
    cob = lambda m: [v["cobertura"] for k, v in resultados.items() if len(k) == 3 and k[1] == m and k[2] == "gabarito"]
    if len(metodos) > 1 and cob(metodos[1][0]):                       # o painel só ganha a etapa 6 quando o método B (Ollama) rodou
        RESUMO["etapa6"] = {"A": cob(metodos[0][0])[-1], "B": cob(metodos[1][0])[-1]}


def ponta_a_ponta(gold, conjunto):
    """Roda o pipeline inteiro sobre os .docx (sem usar o gabarito de segmentação/roteamento como entrada) e compara os
    campos das etapas 2 a 5 com a matriz gabarito. Mostra quanto os erros de uma etapa se propagam para as seguintes."""
    print("\n=== PONTA A PONTA — do .docx aos campos (nenhuma etapa recebe a entrada certa) ===")
    valores = carregar_valores()
    tx = listas.carregar_taxonomia()
    ev = listas.carregar_evidencias(tx)

    def exemplo(g):
        pares = [{"pergunta": p["pergunta"], "resposta": p["resposta"], "rota": p["rota"]} for p in g["pares"]]
        val = dict(valores[g["codigo"]])
        val.update({c: valor_gold(val[c]) for c in config.CAMPOS_CATEGORIA})
        return g["codigo"], pares, val

    base = {arq: exemplo(g) for arq, g in (carregar_gold("dev") if conjunto == "teste" else gold).items()}
    if conjunto == "teste":
        modelos_unico = pipeline.treinar(tx, ev, list(base.values()))
        print("  Métodos B treinados nas 20 entrevistas dev; avaliados nas de teste.")
    else:
        print("  Métodos B treinados em 'deixa-uma-entrevista-de-fora'.")
    cfgs = list(pipeline.CONFIGS)
    placar = {c: {"perfil": [], "categorias": [], "listas": [0, 0, 0], "textos": []} for c in cfgs}
    por_ent = {c: [] for c in cfgs}
    erros = []
    for arq, g in gold.items():
        cod = g["codigo"]
        val = valores[cod]
        gold_listas = listas.valores_gold(val, tx)
        modelos = modelos_unico if conjunto == "teste" else pipeline.treinar(tx, ev, [e for a, e in base.items() if a != arq])
        for c in cfgs:
            r = pipeline.processar(config.TRANSCRICOES / arq, pipeline.CONFIGS[c], modelos)
            tr = []
            for campo in config.CAMPOS_PERFIL:
                gv, pv = val[campo], r[campo]
                ok = (int(gv) == pv) if campo == "idade" and pv is not None else (perfil.chave(gv) == perfil.chave(pv))
                placar[c]["perfil"].append(int(ok))
                if not ok:
                    erros.append([c, cod, campo, gv, pv])
            for campo in config.CAMPOS_CATEGORIA:
                gv, pv = valor_gold(val[campo]), r[campo]
                placar[c]["categorias"].append(int(gv == pv))
                if gv != pv:
                    erros.append([c, cod, campo, gv, pv])
            for campo in config.CAMPOS_LISTA:
                gs, ps = gold_listas[campo], r[campo]
                t = (len(gs & ps), len(ps - gs), len(gs - ps))
                for i in range(3):
                    placar[c]["listas"][i] += t[i]
                tr.append(t)
                if gs != ps:
                    erros.append([c, cod, campo, ";".join(sorted(gs)), ";".join(sorted(ps))])
            por_ent[c].append(tr)
            for campo in texto_livre.CAMPOS_TEXTO:
                gv, pv = val[campo] or "", r[campo] or ""
                sc = rouge_l(texto_livre._toks(gv), texto_livre._toks(pv))
                placar[c]["textos"].append(sc)
                if normalizar(gv) != normalizar(pv):
                    erros.append([c, cod, campo, gv[:120], pv[:120]])
    n = len(gold)
    resumo = {}
    print(f"  {n} entrevistas | acerto exato (perfil: 9 campos; categorias: 6 campos), F1 global (listas: 7 campos), ROUGE-L (textos: 3 campos)")
    print(f"  {'configuração':<26}{'perfil':>9}{'categorias':>12}{'listas F1':>11}{'textos':>9}")
    for c in cfgs:
        pf = sum(placar[c]["perfil"]) / len(placar[c]["perfil"])
        ct = sum(placar[c]["categorias"]) / len(placar[c]["categorias"])
        lf = prf(*placar[c]["listas"])[2]
        ic = intervalo_bootstrap(por_ent[c], _f1_triplas)
        tx5 = sum(placar[c]["textos"]) / len(placar[c]["textos"])
        resumo[c] = (pf, ct, lf, tx5, ic[0], ic[1])
        print(f"  {pipeline.NOME_CONFIG[c]:<26}{pf:>9.1%}{ct:>12.1%}{lf:>11.3f}{tx5:>9.3f}   (IC95% listas {ic[0]:.3f}–{ic[1]:.3f})")
    RESUMO["ponta_a_ponta"] = {c: list(v[:4]) for c, v in resumo.items()}
    graficos.ponta_a_ponta({c: resumo[c][:4] for c in cfgs}, pipeline.NOME_CONFIG, n, conjunto)
    salvar_csv("ponta_a_ponta_erros.csv", ["configuracao", "codigo", "campo", "certo", "previsto"], erros)
    print("  Erros campo a campo em resultados/detalhes/ponta_a_ponta_erros.csv")


def varrer_limiar(gold):
    print("\n=== Varredura do limiar do método B (dev) ===")
    print(f"  {'limiar':>7}{'acurácia B':>12}{'F1 macro B':>12}")
    for lim in (0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.50):
        r = etapa1(gold, limiar=lim, silencioso=True)["B_tfidf"]
        print(f"  {lim:>7.2f}{r['acc']:>12.1%}{f2(r['macro']):>12}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--etapa", default="todas", choices=["0", "1", "2", "3", "4", "5", "6", "todas"])
    ap.add_argument("--conjunto", default="dev", choices=["dev", "teste", "todos"])
    ap.add_argument("--llm", default="", help="etapa 6: modelos do Ollama a comparar com o método A, separados por vírgula (ex.: llama3,mistral)")
    ap.add_argument("--llm-ponta-a-ponta", action="store_true", help="etapa 6: também gera o texto do LLM a partir da matriz do pipeline (dobra o tempo)")
    ap.add_argument("--varrer-limiar", action="store_true")
    ap.add_argument("--ponta-a-ponta", action="store_true", help="roda o pipeline inteiro sobre os .docx e compara com a matriz gabarito")
    ap.add_argument("--painel", action="store_true", help="gráfico-resumo juntando dev e teste (rode antes as duas avaliações)")
    a = ap.parse_args()
    if a.conjunto != "dev":
        print("ATENÇÃO: o conjunto de teste só deve ser usado na avaliação final, depois de congelar os parâmetros.")
    if a.painel:
        return graficos.painel()
    if not graficos.DISPONIVEL:
        print("AVISO: matplotlib não está instalado, então os gráficos não serão gerados (pip install matplotlib).")
    gold = carregar_gold(a.conjunto)
    if a.varrer_limiar:
        return varrer_limiar(gold)
    if a.ponta_a_ponta:
        ponta_a_ponta(gold, a.conjunto)
        return _gravar_resumo(a.conjunto)
    if a.etapa in ("0", "todas"):
        etapa0(gold, a.conjunto)
    if a.etapa in ("1", "todas"):
        etapa1(gold, a.conjunto)
    if a.etapa in ("2", "todas"):
        etapa2(gold, a.conjunto)
    if a.etapa in ("3", "todas"):
        etapa3(gold, a.conjunto)
    if a.etapa in ("4", "todas"):
        etapa4(gold, a.conjunto)
    if a.etapa in ("5", "todas"):
        etapa5(gold, a.conjunto)
    if a.etapa in ("6", "todas"):
        etapa6(gold, a.conjunto, [m for m in a.llm.split(",") if m], a.llm_ponta_a_ponta)
    _gravar_resumo(a.conjunto)


def _gravar_resumo(conjunto):
    arq = config.RESULTADOS / f"resumo_{conjunto}.json"
    antigo = json.load(open(arq, encoding="utf-8")) if arq.exists() else {}
    antigo.update(RESUMO)
    json.dump(antigo, open(arq, "w", encoding="utf-8"))


if __name__ == "__main__":
    main()
