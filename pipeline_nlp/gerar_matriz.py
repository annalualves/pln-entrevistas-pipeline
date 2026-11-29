# -*- coding: utf-8 -*-
"""Gera a MATRIZ (as 25 colunas do Dicionario_de_Extratores) a partir de uma pasta de transcrições .docx.

    python -m pipeline_nlp.gerar_matriz --entrada Transcricoes_formato_novo --saida Gabarito/matriz_pipeline.xlsx
    python -m pipeline_nlp.gerar_matriz --entrada outra_pasta --saida minha_matriz.xlsx --config modelos

Usa as etapas 0 a 5 (`pipeline.CONFIGS`; padrão = "melhor", o melhor método de cada etapa no desenvolvimento).
Funciona com qualquer entrevista no formato [hh:mm:ss] Falante X: texto. Saída: aba "Matriz" (uma linha por entrevista; listas
separadas por "; ", como na matriz gabarito), aba "Pares" (pergunta, resposta e campo de cada par) e aba "Revisar" com
sinais de baixa confiança (campo vazio, pergunta sem campo, idade ausente), para a pessoa conferir à mão.
"""
import argparse
import sys
from pathlib import Path

import openpyxl

from . import config, listas, pipeline

COLUNAS = ["codigo_entrevista", "entrevistador", "empresa_alvo", "nome_entrevistado", "idade", "genero", "municipio", "comunidade",
           "cor_raca", "comunidade_tradicional", "mudanca_praticas_culturais", "percebeu_trabalhadores_fora", "impactos_migracao",
           "impacto_oportunidades_trabalho", "sobrecarga_saude", "sobrecarga_outros_servicos", "percepcao_violencia", "delitos_mais_comuns",
           "qualidade_agua_esgoto", "impactos_ambientais_saude", "conhece_mineradora", "sentimento_geral_empresa",
           "efeitos_positivos_mineradora", "efeitos_negativos_mineradora", "demandas_comunidade"]


def _modelos_treinados(cfg):
    """Os métodos B treinados aprendem com as 30 entrevistas da matriz gabarito. Só treina se `cfg` pedir algum deles
    (o padrão "melhor" não pede: roda em entrevistas novas sem precisar dos gabaritos, só da taxonomia)."""
    tx = listas.carregar_taxonomia()
    if not any(cfg[e] in ("B_treinado", "B_parecenca") for e in ("perfil", "categorias", "listas", "textos")):
        return {"perfil": None, "categorias": None, "listas": None, "textos": None}, tx
    from . import avaliar
    ev = listas.carregar_evidencias(tx)
    valores = avaliar.carregar_valores()
    exemplos = []
    for g in avaliar.carregar_gold("todos").values():
        pares = [{"pergunta": p["pergunta"], "resposta": p["resposta"], "rota": p["rota"]} for p in g["pares"]]
        val = dict(valores[g["codigo"]])
        val.update({c: avaliar.valor_gold(val[c]) for c in config.CAMPOS_CATEGORIA})
        exemplos.append((g["codigo"], pares, val))
    return pipeline.treinar(tx, ev, exemplos), tx


def _empresas_conhecidas():
    try:
        wb = openpyxl.load_workbook(str(config.MATRIZ_GABARITO), read_only=True, data_only=True)
        return {str(r[2]).strip() for r in wb["Gabarito"].iter_rows(min_row=2, values_only=True) if r[2]}
    except Exception:
        return set()


def _formatar(linha, tx, empresas):
    saida = {}
    for c in COLUNAS:
        v = linha.get(c)
        if c in config.CAMPOS_LISTA:
            ordem = list(tx[c])
            v = "; ".join(tx[c][k][0] for k in sorted(v or [], key=lambda k: ordem.index(k)))
        elif c == "empresa_alvo" and v:
            v = next((e for e in sorted(empresas) if e.lower().startswith(str(v).lower())), v)     # volta o "S.A."/"Ltda." quando a empresa é conhecida
        saida[c] = v
    return saida


def gerar(entrada, saida, nome_config="melhor"):
    cfg = pipeline.CONFIGS[nome_config]
    modelos, tx = _modelos_treinados(cfg)
    empresas = _empresas_conhecidas()
    arquivos = sorted(p for p in Path(entrada).glob("*.docx") if not p.name.startswith("~$"))
    if not arquivos:
        sys.exit(f"Nenhum .docx em {entrada}")
    linhas, pares_out, revisar = [], [], []
    for arq in arquivos:
        r = pipeline.processar(arq, cfg, modelos)
        pares = r.pop("_pares")
        linha = _formatar(r, tx, empresas)
        linhas.append(linha)
        cod = linha["codigo_entrevista"]
        for p in pares:
            pares_out.append([cod, p["pergunta"], p["resposta"], p["rota"] or "(sem campo)"])
        for c in COLUNAS[1:]:
            if linha[c] in (None, "") and c not in ("cor_raca", "comunidade_tradicional"):
                revisar.append([cod, c, "campo vazio", arq.name])
        if not any(p["rota"] for p in pares):
            revisar.append([cod, "(todos)", "nenhuma pergunta casou com o roteiro", arq.name])
    linhas.sort(key=lambda l: str(l["codigo_entrevista"]))
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Matriz"
    ws.append(COLUNAS)
    for l in linhas:
        ws.append([l[c] for c in COLUNAS])
    for nome, cab, dados in (("Pares", ["codigo_entrevista", "pergunta", "resposta", "campo_do_roteiro"], pares_out),
                             ("Revisar", ["codigo_entrevista", "campo", "motivo", "arquivo"], revisar)):
        w = wb.create_sheet(nome)
        w.append(cab)
        for d in dados:
            w.append(d)
    for w in wb:
        w.freeze_panes = "B2"
        for col in w.columns:
            w.column_dimensions[col[0].column_letter].width = 22
    Path(saida).parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(saida))
    print(f"{len(linhas)} entrevistas -> {saida}  ({len(revisar)} itens para revisar na aba 'Revisar')")
    return linhas


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--entrada", default=str(config.TRANSCRICOES))
    ap.add_argument("--saida", default=str(config.BASE / "Gabarito" / "matriz_pipeline.xlsx"))
    ap.add_argument("--config", choices=list(pipeline.CONFIGS), default="melhor")
    a = ap.parse_args()
    gerar(a.entrada, a.saida, a.config)
