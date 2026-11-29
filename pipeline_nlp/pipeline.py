# -*- coding: utf-8 -*-
"""Pipeline completo: .docx -> campos da matriz (etapas 0 a 5).

    from pipeline_nlp import pipeline
    linha = pipeline.processar("Transcricoes_formato_novo/entrevista.docx", pipeline.CONFIGS["melhor"], modelos)

`cfg` diz qual método usar em cada etapa; `modelos` traz o que os métodos B treinados precisam (ver `treinar`).
Funciona para qualquer entrevista no mesmo formato ([hh:mm:ss] Falante X: texto).
"""
from . import categorias, leitura, listas, perfil, roteamento, texto_livre

CONFIGS = {
    "regras": {"leitura": "A_fixo", "roteamento": "A_regex", "perfil": "A_regras", "categorias": "A_regras", "listas": "A_regras", "textos": "A_regras"},
    "modelos": {"leitura": "B_conteudo", "roteamento": "B_tfidf", "perfil": "B_treinado", "categorias": "B_treinado", "listas": "B_parecenca", "textos": "B_treinado"},
    # o melhor método de cada etapa segundo o desenvolvimento (etapa 1: B; etapas 0, 2, 3 e 4: ver resultados/resumo_dev.json)
    "melhor": {"leitura": "B_conteudo", "roteamento": "B_tfidf", "perfil": "A_regras", "categorias": "A_regras", "listas": "A_regras", "textos": "A_regras"},
}
NOME_CONFIG = {"regras": "Só regras (A em tudo)", "modelos": "Só modelos (B em tudo)", "melhor": "Melhor de cada etapa"}


def treinar(taxonomia, evidencias, exemplos):
    """exemplos: [(codigo_entrevista, pares_com_rota_certa, valores_gold)] -> modelos dos métodos B treinados."""
    return {
        "perfil": perfil.treinar_b([(p, v) for _, p, v in exemplos]),
        "categorias": categorias.treinar_b([(p, v) for _, p, v in exemplos]),
        "listas": listas.treinar_b(taxonomia, [evidencias[c] for c, _, _ in exemplos]),
        "textos": texto_livre.treinar_b([(p, v) for _, p, v in exemplos]),
    }


def processar(caminho, cfg, modelos):
    """Lê a transcrição e devolve {campo: valor} dos campos das etapas 2 a 5 + os pares roteados."""
    turnos = leitura.ler_turnos(caminho)
    pares = leitura.METODOS[cfg["leitura"]](turnos)["pares"]
    rotas = roteamento.rotear(pares, cfg["roteamento"])
    for p, r in zip(pares, rotas):
        p["rota"] = r
    saida = {}
    saida.update(perfil.METODOS[cfg["perfil"]](pares, modelos["perfil"]))
    saida.update(categorias.METODOS[cfg["categorias"]](pares, modelos["categorias"]))
    saida.update(listas.METODOS[cfg["listas"]](pares, modelos["listas"]))
    saida.update(texto_livre.METODOS[cfg["textos"]](pares, modelos["textos"]))
    saida["_pares"] = pares
    return saida
