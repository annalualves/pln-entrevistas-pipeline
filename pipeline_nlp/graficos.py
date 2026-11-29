# -*- coding: utf-8 -*-
"""Gráficos prontos para slides (PNG, 16:9, fundo branco, fonte grande). Requer matplotlib: pip install matplotlib

Todos os gráficos usam as mesmas cores: método A em azul, método B em laranja.
"""
import json

from . import config

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    DISPONIVEL = True
except ImportError:                                     # sem matplotlib o avaliador continua funcionando, só não desenha
    DISPONIVEL = False

COR = {"A": "#3B6FB6", "B": "#E8820C"}
CINZA, TEXTO = "#6B7280", "#1F2937"
NOME_CONJUNTO = {"dev": "desenvolvimento", "teste": "teste", "todos": "todas as entrevistas"}
NOME_PERGUNTA = {
    "nome": "Nome e idade", "gen": "Gênero", "mun": "Município / comunidade", "cor": "Cor / raça", "trad": "Comunidade tradicional",
    "cult": "Práticas culturais", "perc": "Trabalhadores de fora", "mig": "Impactos da migração", "dem1": "Medidas (migração)",
    "trab": "Oportunidades de trabalho", "saude": "Saúde", "srv": "Outros serviços", "seg": "Segurança / violência",
    "dlt": "Delitos mais comuns", "dem2": "Ações (violência)", "infra": "Água, esgoto e ruas", "infra2": "Empresa x infraestrutura",
    "amb": "Meio ambiente", "conh": "Conhece a mineradora", "emp": "Efeitos positivos e negativos", "dem3": "Recomendações finais",
    "sem_campo": "Fora do roteiro"}
NOME_CAMPO = {
    "codigo_entrevista": "Código", "entrevistador": "Entrevistador", "empresa_alvo": "Empresa", "nome_entrevistado": "Nome",
    "idade": "Idade", "genero": "Gênero", "municipio": "Município", "comunidade": "Comunidade", "cor_raca": "Cor / raça",
    "comunidade_tradicional": "Comunidade tradicional", "percebeu_trabalhadores_fora": "Percebeu trabalhadores de fora",
    "sobrecarga_saude": "Sobrecarga na saúde", "percepcao_violencia": "Percepção de violência",
    "conhece_mineradora": "Conhece a mineradora", "sentimento_geral_empresa": "Sentimento sobre a empresa",
    "impactos_migracao": "Impactos da migração", "sobrecarga_outros_servicos": "Outros serviços sobrecarregados",
    "delitos_mais_comuns": "Delitos mais comuns", "impactos_ambientais_saude": "Impactos ambientais e na saúde",
    "efeitos_positivos_mineradora": "Efeitos positivos da mineradora", "efeitos_negativos_mineradora": "Efeitos negativos da mineradora",
    "demandas_comunidade": "Demandas da comunidade",
    "mudanca_praticas_culturais": "Mudança nas práticas culturais", "impacto_oportunidades_trabalho": "Oportunidades de trabalho",
    "qualidade_agua_esgoto": "Água, esgoto e infraestrutura"}


def pct(v, casas=0):
    return f"{v * 100:.{casas}f}".replace(".", ",") + "%"


def _preparar():
    plt.rcParams.update({"font.size": 15, "axes.edgecolor": "#D1D5DB", "axes.labelcolor": TEXTO, "text.color": TEXTO,
                         "xtick.color": TEXTO, "ytick.color": TEXTO, "axes.spines.top": False, "axes.spines.right": False,
                         "figure.facecolor": "white", "axes.facecolor": "white", "font.family": "DejaVu Sans"})


def _salvar(fig, nome):
    pasta = config.RESULTADOS
    pasta.mkdir(exist_ok=True)
    fig.savefig(pasta / nome, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  gráfico: resultados/{nome}")


def _titulo(fig, titulo, subtitulo, x=0.0, y=1.02, dy=0.035):
    fig.text(x, y, titulo, fontsize=21, fontweight="bold", ha="left", va="bottom")
    fig.text(x, y - 0.005, subtitulo, fontsize=13, color=CINZA, ha="left", va="top")


def _legenda(ax, nomes, **kw):
    ax.legend(handles=[Patch(color=COR["A"], label=nomes[0]), Patch(color=COR["B"], label=nomes[1])], frameon=False,
              fontsize=14, **kw)


def _barras_agrupadas(ax, rotulos, a, b, casas=0, erro_a=None, erro_b=None, horizontal=False):
    n = len(rotulos)
    larg = 0.38
    pos = list(range(n))
    for k, (vals, erro, cor) in enumerate(((a, erro_a, COR["A"]), (b, erro_b, COR["B"]))):
        desloc = [p + (k - 0.5) * larg for p in pos]
        if horizontal:
            bars = ax.barh(desloc, vals, larg, color=cor)
        else:
            bars = ax.bar(desloc, vals, larg, color=cor)
        for i, (rect, v) in enumerate(zip(bars, vals)):
            ic = erro[i] if erro else None            # barra de erro só onde existe intervalo de confiança
            topo = v
            if ic is not None and not horizontal:
                ax.errorbar(rect.get_x() + rect.get_width() / 2, v, yerr=[[max(0, v - ic[0])], [max(0, ic[1] - v)]], fmt="none",
                            ecolor="#374151", capsize=6, lw=1.8)
                topo = max(v, ic[1])
            if horizontal:
                ax.text(min(v, 1.0) + 0.012, rect.get_y() + rect.get_height() / 2, pct(v, casas), va="center", fontsize=11)
            else:
                ax.text(rect.get_x() + rect.get_width() / 2, topo + 0.015, pct(v, casas), ha="center", va="bottom", fontsize=13,
                        fontweight="bold")
    if horizontal:
        ax.set_yticks(pos)
        ax.set_yticklabels(rotulos)
        ax.invert_yaxis()
        ax.set_xlim(0, 1.12)
        ax.xaxis.set_major_formatter(lambda x, _: pct(x))
        ax.grid(axis="x", color="#E5E7EB")
    else:
        ax.set_xticks(pos)
        ax.set_xticklabels(rotulos)
        ax.set_ylim(0, 1.18)
        ax.yaxis.set_major_formatter(lambda y, _: pct(y))
        ax.grid(axis="y", color="#E5E7EB")
    ax.set_axisbelow(True)


# --------------------------------------------------------------------------- etapa 0
def etapa0(res, n_ent, n_pares, conjunto):
    """res: {'A_fixo': {'entrevistador', 'f1', 'exatos'}, 'B_conteudo': {...}}"""
    if not DISPONIVEL:
        return
    _preparar()
    fig, ax = plt.subplots(figsize=(11, 6))
    rot = ["Entrevistador\nidentificado certo", "Limites das perguntas\n(F1)", "Pares pergunta/resposta\nexatamente iguais"]
    a, b = res["A_fixo"], res["B_conteudo"]
    _barras_agrupadas(ax, rot, [a["entrevistador"], a["f1"], a["exatos"]], [b["entrevistador"], b["f1"], b["exatos"]])
    _legenda(ax, ("A: Falante A é o entrevistador", "B: entrevistador achado pelo conteúdo"), loc="lower center",
             bbox_to_anchor=(0.5, -0.28), ncol=2)
    _titulo(fig, "Etapa 0 — Leitura da transcrição",
            f"Conjunto de {NOME_CONJUNTO[conjunto]}: {n_ent} entrevistas, {n_pares} pares pergunta/resposta no gabarito")
    _salvar(fig, f"etapa0_leitura_{conjunto}.png")


# --------------------------------------------------------------------------- etapa 1
def etapa1(res, n_ent, conjunto):
    """res: {'A_regex': {'acc','macro','ic','follow','n','linhas','gold','pred'}, 'B_tfidf': {...}}"""
    if not DISPONIVEL:
        return
    _preparar()
    a, b = res["A_regex"], res["B_tfidf"]
    n = a["n"]
    # (1) visão geral
    fig, ax = plt.subplots(figsize=(11, 6))
    _barras_agrupadas(ax, ["Acurácia\n(com intervalo de confiança)", "F1 médio\nentre perguntas", "Acerto nas perguntas\nde acompanhamento"],
                      [a["acc"], a["macro"], a["follow"]], [b["acc"], b["macro"], b["follow"]],
                      erro_a=[a["ic"], None, None], erro_b=[b["ic"], None, None], casas=1)
    _legenda(ax, ("A: regex do roteiro", "B: TF-IDF (similaridade com o roteiro)"), loc="lower center", bbox_to_anchor=(0.5, -0.28), ncol=2)
    _titulo(fig, "Etapa 1 — Roteamento: qual pergunta do roteiro foi feita?",
            f"Conjunto de {NOME_CONJUNTO[conjunto]}: {n_ent} entrevistas, {n} pares; barra de erro = intervalo de confiança de 95% (por entrevista)")
    _salvar(fig, f"etapa1_geral_{conjunto}.png")
    # (2) F1 por pergunta
    fig, ax = plt.subplots(figsize=(12, 12.5))
    fig.subplots_adjust(left=0.27, right=0.97, top=0.88, bottom=0.07)
    rot = [NOME_PERGUNTA[c] for c in config.CLASSES]
    _barras_agrupadas(ax, rot, [a["linhas"][c][2] for c in config.CLASSES], [b["linhas"][c][2] for c in config.CLASSES], horizontal=True)
    ax.set_xlabel("F1 (1 = acertou todas as vezes, sem falsos alarmes)")
    _legenda(ax, ("A: regex do roteiro", "B: TF-IDF"), loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2)
    _titulo(fig, "Etapa 1 — Desempenho em cada pergunta do roteiro", f"Conjunto de {NOME_CONJUNTO[conjunto]} ({n} pares)",
            x=0.01, y=0.975)
    _salvar(fig, f"etapa1_por_pergunta_{conjunto}.png")
    # (3) matrizes de confusão
    fig, axes = plt.subplots(1, 2, figsize=(20, 9.5))
    cl = config.CLASSES
    for ax, (cod, r, tit) in zip(axes, (("A", a, "A: regex do roteiro"), ("B", b, "B: TF-IDF"))):
        m = [[0] * len(cl) for _ in cl]
        for g, p in zip(r["gold"], r["pred"]):
            m[cl.index(g)][cl.index(p)] += 1
        frac = [[v / (sum(l) or 1) for v in l] for l in m]
        im = ax.imshow(frac, cmap="Blues", vmin=0, vmax=1)
        for i in range(len(cl)):
            for j in range(len(cl)):
                if m[i][j]:
                    ax.text(j, i, m[i][j], ha="center", va="center", fontsize=9, color="white" if frac[i][j] > 0.55 else TEXTO)
        ax.set_xticks(range(len(cl)))
        ax.set_yticks(range(len(cl)))
        ax.set_xticklabels([NOME_PERGUNTA[c] for c in cl], rotation=60, ha="right", fontsize=10)
        ax.set_yticklabels([NOME_PERGUNTA[c] for c in cl], fontsize=10)
        ax.set_xlabel("Pergunta prevista pelo método", fontsize=13)
        ax.set_ylabel("Pergunta certa (gabarito)", fontsize=13)
        ax.set_title(tit, fontsize=16, fontweight="bold", color=COR[cod], loc="left")
        for s in ax.spines.values():
            s.set_visible(False)
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    _titulo(fig, "Etapa 1 — Onde cada método se confunde",
            "Diagonal = acertou. Números = quantidade de pares; cor = fração das respostas certas daquela linha.", x=0.01, y=0.985)
    _salvar(fig, f"etapa1_confusao_{conjunto}.png")


# --------------------------------------------------------------------------- etapa 2
def etapa2(res, medias, n_ent, conjunto, campos=None, titulo="Etapa 2 — Perfil do entrevistado", nome_arquivo="etapa2_perfil", left=0.18,
           rotulos=("A: regras", "B: treinado"), metrica="Acerto exato por campo"):
    """res: {'A_regras': {campo: acerto}, 'B_treinado': {...}}; medias: {'A_regras': (m, lo, hi), ...}"""
    if not DISPONIVEL:
        return
    _preparar()
    campos = campos or config.CAMPOS_PERFIL
    fig, ax = plt.subplots(figsize=(11, 8))
    fig.subplots_adjust(left=left, right=0.96, top=0.80, bottom=0.07)
    rot = [NOME_CAMPO.get(c, c) for c in campos]
    _barras_agrupadas(ax, rot, [res["A_regras"][c] for c in campos], [res["B_treinado"][c] for c in campos], horizontal=True)
    ma, mb = medias["A_regras"], medias["B_treinado"]
    ax.legend(handles=[Patch(color=COR["A"], label=f"{rotulos[0]} — média {pct(ma[0], 1)} (IC95% {pct(ma[1])}–{pct(ma[2])})"),
                       Patch(color=COR["B"], label=f"{rotulos[1]} — média {pct(mb[0], 1)} (IC95% {pct(mb[1])}–{pct(mb[2])})")],
              frameon=False, fontsize=14, loc="lower left", bbox_to_anchor=(-(left - 0.01) / (0.96 - left), 1.0), ncol=1)
    _titulo(fig, titulo, f"{metrica}; conjunto de {NOME_CONJUNTO[conjunto]}: {n_ent} entrevistas", x=0.01, y=0.975)
    _salvar(fig, f"{nome_arquivo}_{conjunto}.png")


# --------------------------------------------------------------------------- etapa 3
def confusao_categorias(dados, conjunto, titulo="Etapa 3 — Onde os métodos erram nos campos mais difíceis"):
    """dados: {campo: {'classes': [...], 'A': (gold, pred), 'B': (gold, pred)}} -> grade campo x método."""
    if not DISPONIVEL:
        return
    _preparar()
    campos = list(dados)
    fig, axes = plt.subplots(len(campos), 2, figsize=(11.5, 5.4 * len(campos)), squeeze=False)
    for i, campo in enumerate(campos):
        cl = dados[campo]["classes"]
        for j, cod in enumerate(("A", "B")):
            ax = axes[i][j]
            gold, pred = dados[campo][cod]
            m = [[0] * len(cl) for _ in cl]
            for g, p in zip(gold, pred):
                if g in cl and p in cl:
                    m[cl.index(g)][cl.index(p)] += 1
            frac = [[v / (sum(l) or 1) for v in l] for l in m]
            ax.imshow(frac, cmap="Blues", vmin=0, vmax=1)
            for a in range(len(cl)):
                for b in range(len(cl)):
                    if m[a][b]:
                        ax.text(b, a, m[a][b], ha="center", va="center", fontsize=15, fontweight="bold",
                                color="white" if frac[a][b] > 0.55 else TEXTO)
            ax.set_xticks(range(len(cl)))
            ax.set_yticks(range(len(cl)))
            ax.set_xticklabels(cl, fontsize=12)
            ax.set_yticklabels(cl, fontsize=12)
            ax.set_xlabel("Previsto", fontsize=12)
            ax.set_ylabel("Certo (gabarito)", fontsize=12)
            ax.set_title(f"{NOME_CAMPO.get(campo, campo)} — método {cod}", fontsize=14, fontweight="bold", color=COR[cod], loc="left")
            for s in ax.spines.values():
                s.set_visible(False)
    fig.tight_layout(rect=(0, 0, 1, 0.93 if len(campos) > 1 else 0.88))
    _titulo(fig, titulo, f"Conjunto de {NOME_CONJUNTO[conjunto]}. Diagonal = acertou; números = quantidade de entrevistas.", x=0.01, y=0.985)
    _salvar(fig, f"etapa3_confusao_{conjunto}.png")


# --------------------------------------------------------------------------- etapa 4
def etapa4_codigos(f1, rotulos, conjunto, metodos, n=12):
    """f1: {metodo: {(campo, codigo): F1}} só dos códigos presentes no gabarito; mostra os n códigos mais difíceis (média dos dois métodos)."""
    if not DISPONIVEL:
        return
    _preparar()
    chaves = sorted(f1[metodos[0]], key=lambda k: (f1[metodos[0]][k] + f1[metodos[1]].get(k, 0.0), k))[:n]
    fig, ax = plt.subplots(figsize=(11, 8))
    fig.subplots_adjust(left=0.40, right=0.96, top=0.80, bottom=0.07)
    rot = [f"{k[1]} — {rotulos[k]}" if len(rotulos[k]) < 38 else f"{k[1]} — {rotulos[k][:36]}…" for k in chaves]
    _barras_agrupadas(ax, rot, [f1[metodos[0]][k] for k in chaves], [f1[metodos[1]].get(k, 0.0) for k in chaves], horizontal=True)
    ax.legend(handles=[Patch(color=COR["A"], label="A: regras"), Patch(color=COR["B"], label="B: parecença com exemplos")], frameon=False,
              fontsize=14, loc="lower left", bbox_to_anchor=(-0.39 / 0.56, 1.0), ncol=2)
    _titulo(fig, f"Etapa 4 — Os {n} códigos mais difíceis", f"F1 por código; conjunto de {NOME_CONJUNTO[conjunto]}. Só códigos que aparecem no gabarito.", x=0.01, y=0.975)
    _salvar(fig, f"etapa4_codigos_{conjunto}.png")


# --------------------------------------------------------------------------- ponta a ponta
def ponta_a_ponta(res, nomes, n_ent, conjunto):
    """res: {config: (perfil, categorias, listas_F1, texto_ROUGE_L)}; nomes: {config: rótulo}. Uma cor por configuração."""
    if not DISPONIVEL:
        return
    _preparar()
    cores = {"regras": COR["A"], "modelos": COR["B"], "melhor": "#2F9E6F"}
    grupos = ["Perfil\n(9 campos, acerto)", "Categorias\n(6 campos, acerto)", "Listas\n(7 campos, F1)", "Texto livre\n(3 campos, ROUGE-L)"]
    cfgs = list(res)
    fig, ax = plt.subplots(figsize=(14, 6.6))
    larg = 0.26
    for j, c in enumerate(cfgs):
        for i in range(len(grupos)):
            x = i + (j - (len(cfgs) - 1) / 2) * larg
            ax.bar(x, res[c][i], larg * 0.92, color=cores.get(c, CINZA))
            ax.text(x, res[c][i] + 0.012, pct(res[c][i], 0), ha="center", va="bottom", fontsize=13, fontweight="bold")
    ax.set_xticks(range(len(grupos)))
    ax.set_xticklabels(grupos, fontsize=13)
    ax.set_ylim(0, 1.15)
    ax.yaxis.set_major_formatter(lambda y, _: pct(y))
    ax.grid(axis="y", color="#E5E7EB")
    ax.set_axisbelow(True)
    ax.legend(handles=[Patch(color=cores.get(c, CINZA), label=nomes[c]) for c in cfgs], frameon=False, fontsize=13,
              loc="lower center", bbox_to_anchor=(0.5, -0.28), ncol=3)
    _titulo(fig, "Ponta a ponta — do arquivo .docx aos campos da matriz",
            f"Nenhuma etapa recebe a entrada certa; conjunto de {NOME_CONJUNTO[conjunto]}: {n_ent} entrevistas")
    _salvar(fig, f"ponta_a_ponta_{conjunto}.png")


# --------------------------------------------------------------------------- etapa 6
def etapa6(res, metodos, grupos, conjunto):
    """res[(grupo, método, entrada)] = {cobertura, fidelidade, rouge1, rougeL}; res[(grupo, 'erro_pp')] = erro dos percentuais."""
    if not DISPONIVEL:
        return
    _preparar()
    cores = [COR["A"], COR["B"], "#7A8CA3", "#2F9E6F"]
    mets = [("cobertura", "Cobertura\nde temas"), ("fidelidade", "Fidelidade\nnumérica"), ("rouge1", "ROUGE-1\nvs. gabarito"), ("rougeL", "ROUGE-L\nvs. gabarito")]
    fig, axes = plt.subplots(len(grupos), 2, figsize=(14, 5.2 * len(grupos)), squeeze=False)
    for i, grupo in enumerate(grupos):
        for j, (entrada, tit) in enumerate((("gabarito", "Entrada: matriz gabarito (só a etapa 6)"), ("pipeline", "Entrada: matriz gerada pelo pipeline (ponta a ponta)"))):
            ax = axes[i][j]
            usados = [(k, r) for k, r in mets if any(res.get((grupo, m, entrada), {}).get(k) is not None for m in metodos)]
            larg = 0.8 / max(len(metodos), 1)
            for mi, m in enumerate(metodos):
                d = res.get((grupo, m, entrada))
                if not d:
                    continue
                for xi, (k, _) in enumerate(usados):
                    v = d.get(k)
                    if v is None:
                        continue
                    x = xi + (mi - (len(metodos) - 1) / 2) * larg
                    ax.bar(x, v, larg * 0.92, color=cores[mi % len(cores)])
                    ax.text(x, v + 0.012, pct(v, 0), ha="center", va="bottom", fontsize=12, fontweight="bold")
            ax.set_xticks(range(len(usados)))
            ax.set_xticklabels([r for _, r in usados], fontsize=12)
            ax.set_ylim(0, 1.15)
            ax.yaxis.set_major_formatter(lambda y, _: pct(y))
            ax.grid(axis="y", color="#E5E7EB")
            ax.set_axisbelow(True)
            ax.set_title(f"{grupo}\n{tit}", fontsize=12.5, loc="left")
    erros = [res[(g, "erro_pp")] for g in grupos if (g, "erro_pp") in res]
    fig.legend(handles=[Patch(color=cores[i % len(cores)], label=m) for i, m in enumerate(metodos)], frameon=False, fontsize=13, loc="lower center", ncol=len(metodos))
    _titulo(fig, "Etapa 6 — Relatório final a partir da matriz",
            "Cobertura = temas citados por >= 30% dos entrevistados que o texto menciona; fidelidade = números do texto que existem na matriz"
            + (f"; a matriz prevista erra os percentuais em {erros[-1]:.1f} p.p., em média" if erros else ""), y=1.0)
    fig.tight_layout(rect=(0, 0.04, 1, 0.93))
    _salvar(fig, f"etapa6_relatorio_{conjunto}.png")


# --------------------------------------------------------------------------- painel final
def painel():
    """Junta dev e teste num único gráfico (precisa ter rodado as duas avaliações)."""
    if not DISPONIVEL:
        return
    dados = {}
    for conj in ("dev", "teste"):
        f = config.RESULTADOS / f"resumo_{conj}.json"
        if f.exists():
            dados[conj] = json.load(open(f, encoding="utf-8"))
    if len(dados) < 2:
        print("  Para o painel, rode antes: avaliar (dev) e avaliar --conjunto teste.")
        return
    etapas = [("etapa0", "Etapa 0\nLeitura\n(F1 dos limites)"), ("etapa1", "Etapa 1\nRoteamento\n(acurácia)"), ("etapa2", "Etapa 2\nPerfil\n(média)"),
              ("etapa3", "Etapa 3\nCategorias\n(média)"), ("etapa4", "Etapa 4\nListas\n(F1 global)"),
              ("etapa5", "Etapa 5\nTexto livre\n(ROUGE-L)"), ("etapa6", "Etapa 6\nRelatório\n(cobertura)")]
    etapas = [(k, t) for k, t in etapas if all(k in d for d in dados.values())]
    _preparar()
    fig, ax = plt.subplots(figsize=(14, 6.6))
    larg = 0.19
    for i, (k, _) in enumerate(etapas):
        for j, (conj, metodo) in enumerate((("dev", "A"), ("dev", "B"), ("teste", "A"), ("teste", "B"))):
            v = dados[conj][k][metodo]
            x = i + (j - 1.5) * larg
            ax.bar(x, v, larg * 0.92, color=COR[metodo], alpha=1.0 if conj == "dev" else 0.55,
                   hatch="" if conj == "dev" else "//", edgecolor="white" if conj == "dev" else COR[metodo])
            ax.text(x, v + 0.012, pct(v, 0 if v >= 0.995 or v < 0.995 else 0), ha="center", va="bottom", fontsize=9, fontweight="bold")
    ax.set_xticks(range(len(etapas)))
    ax.set_xticklabels([t for _, t in etapas], fontsize=13)
    ax.set_ylim(0, 1.15)
    ax.yaxis.set_major_formatter(lambda y, _: pct(y))
    ax.grid(axis="y", color="#E5E7EB")
    ax.set_axisbelow(True)
    ax.legend(handles=[Patch(color=COR["A"], label="Método A (regras)"), Patch(color=COR["B"], label="Método B (modelo)"),
                       Patch(facecolor="#9CA3AF", label="Desenvolvimento"), Patch(facecolor="white", edgecolor="#9CA3AF", hatch="//", label="Teste")],
              frameon=False, fontsize=13, loc="lower center", bbox_to_anchor=(0.5, -0.30), ncol=4)
    _titulo(fig, "Resumo por etapa — dois métodos, dois conjuntos",
            "Desenvolvimento = entrevistas usadas para ajustar; teste = entrevistas separadas e só avaliadas no fim")
    _salvar(fig, "painel_resumo.png")
