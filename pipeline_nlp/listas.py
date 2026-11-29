# -*- coding: utf-8 -*-
"""ETAPA 4 — Campos de lista (vários códigos por campo): impactos da migração, outros serviços, delitos, impactos
ambientais, efeitos positivos, efeitos negativos e demandas da comunidade.

Entrada: pares roteados.  Saída: {campo: conjunto de códigos da taxonomia}, p.ex. {"delitos_mais_comuns": {"D1", "D4"}}.
Os códigos e rótulos vêm da aba 'Taxonomia' da matriz gabarito. Cada campo lê só as respostas das perguntas indicadas em
config.CAMPOS_LISTA.

Pré-processamento COMUM aos dois métodos (como a regra de acompanhamento da etapa 1):
  - 'efeitos positivos' e 'efeitos negativos' vêm da MESMA resposta ("de bom ... de ruim ..."); por isso o texto é cortado
    nos marcadores de polaridade e cada campo só vê os trechos do seu lado (trecho sem marcador conta para os dois).

Método A (regras)    : uma expressão regular por código (palavras-gatilho, variações de fala, negação curta).
Método B (treinado)  : parecença (TF-IDF + cosseno) entre cada trecho da resposta e os trechos-evidência do gabarito de cada
                       código (mais o rótulo e a definição do código); o código entra se a parecença passa de um limiar.
"""
import re
from collections import defaultdict

import openpyxl

from . import config
from .texto import Tfidf, normalizar

# ------------------------------------------------------------------------------------------------ taxonomia / gabarito


def carregar_taxonomia():
    """{campo: {codigo: (rotulo, definicao)}} lido da aba Taxonomia da matriz gabarito."""
    wb = openpyxl.load_workbook(str(config.MATRIZ_GABARITO), read_only=True)
    tx = defaultdict(dict)
    for r in list(wb["Taxonomia"].iter_rows(values_only=True))[1:]:
        if r[0]:
            tx[r[0]][r[1]] = (r[2], r[3])
    return dict(tx)


def carregar_evidencias(taxonomia):
    """{codigo_entrevista: {campo: [(codigo_taxonomia, trecho)]}} lido da aba Evidencias."""
    wb = openpyxl.load_workbook(str(config.MATRIZ_GABARITO), read_only=True)
    rot2cod = {c: {rot: cod for cod, (rot, _) in d.items()} for c, d in taxonomia.items()}
    ev = defaultdict(lambda: defaultdict(list))
    for ent, campo, rotulo, trecho in list(wb["Evidencias"].iter_rows(values_only=True))[1:]:
        if campo in config.CAMPOS_LISTA and rotulo in rot2cod.get(campo, {}) and trecho:
            ev[ent][campo].append((rot2cod[campo][rotulo], trecho))
    return ev


def valores_gold(valores_entrevista, taxonomia):
    """Converte o texto 'rótulo; rótulo' da matriz em conjuntos de códigos."""
    saida = {}
    for campo in config.CAMPOS_LISTA:
        rot2cod = {rot: cod for cod, (rot, _) in taxonomia[campo].items()}
        bruto = valores_entrevista.get(campo) or ""
        saida[campo] = {rot2cod[x.strip()] for x in str(bruto).split(";") if x.strip() in rot2cod}
    return saida


# ------------------------------------------------------------------------------------------------ pré-processamento comum
def texto_fonte(pares, campo):
    """Resposta(s) das perguntas-fonte do campo, em ordem de entrevista (inclui os acompanhamentos, que herdam a rota)."""
    rotas = config.CAMPOS_LISTA[campo][1]
    return " ".join(p["resposta"] for p in pares if p.get("rota") in rotas)


_MARC = re.compile(r"\b(?:de|do lado|como(?: aspectos?)?|aspectos?|pontos?|lado|o resto e|so)\s+(positivos?|negativos?|bom|bao|boa|ruim|ruins|ruim)\b")
_POS = {"positivo", "positivos", "bom", "bao", "boa"}


def segmentos_polaridade(n):
    """Corta o texto normalizado nos marcadores 'de bom / de ruim / positivo / negativo'.  -> [(polaridade, trecho)],
    polaridade '+', '-' ou '0' (sem marcador antes)."""
    partes, ultimo, pol = [], 0, "0"
    for m in _MARC.finditer(n):
        if n[ultimo:m.start()].strip():
            partes.append((pol, n[ultimo:m.start()]))
        pol = "+" if m.group(1) in _POS else "-"
        ultimo = m.end()
    if n[ultimo:].strip():
        partes.append((pol, n[ultimo:]))
    return partes


def trechos_do_campo(pares, campo):
    """Texto normalizado visto por este campo (já filtrado pela polaridade quando for o caso)."""
    n = normalizar(texto_fonte(pares, campo))
    prefixo = config.CAMPOS_LISTA[campo][0]
    if prefixo not in ("P", "N"):
        return n
    lado = "+" if prefixo == "P" else "-"
    return " . ".join(t for pol, t in segmentos_polaridade(n) if pol in (lado, "0"))


def unidades(n):
    """Frases, orações (vírgula/;/:) e pedaços entre ' e ' / ' mas ' de um texto normalizado."""
    saida = []
    for frase in re.split(r"[.!?\n]+", n):
        frase = frase.strip()
        if not frase:
            continue
        saida.append(frase)
        for ora in re.split(r"[,;:]+", frase):
            ora = ora.strip()
            if ora and ora != frase:
                saida.append(ora)
            for peda in re.split(r"\s+(?:e|mas|alem disso|tambem)\s+", ora):
                peda = peda.strip()
                if peda and peda != ora and len(peda.split()) >= 2:
                    saida.append(peda)
    return saida


# ------------------------------------------------------------------------------------------------ Método A: regras
# Tudo em texto normalizado (minúsculo, sem acento).  \w+ completa a palavra (poeira, poeirada...).
LEX = {
    "impactos_migracao": {
        "M1": r"comercio|vend(?:eu|e|endo|a)\b.{0,25}\bmais|aumentou a venda|marmita|mototaxi|moto taxi|oficina|aquec\w+|movimentou a economia|ganho (?:financeiro|pontual)|pequeno ganho|aumentou a demanda|mais bar aberto|dobrei o movimento|artesanato",
        "M2": r"alugaram|alugando|(?:casa|imovel|imoveis)\w* (?:pra|para) alugar|renda extra|locacao de imoveis|quem tem casa pra alugar",
        "M3": r"alugue(?:l|is)\b.{0,45}(?:subiu|subiram|sobe|dispar|absurd|caro|alto|aument|cresc)|(?:subiu|subiram|aumentou|disparou).{0,30}alugue|valor d[oe]s? alugue|proprietarios pedem|pedem o olho da cara",
        "M4": r"custo de vida|(?:ficou|ficaram|esta|ta|tudo|mais|muito|demais) car[oa]s?\b|carissim\w*|precos? (?:subiram|aumentaram|disparou)|preco da alimentacao",
        "M5": r"expuls\w+|despej\w+|condicao de permanecer|nao conseguem? (?:mais )?permanecer|inviabiliz\w+ a permanencia|(?:familia|famílias|familias).{0,40}foi embora|foi embora",
        "M6": r"servicos? publicos?",
        "M7": r"embriaguez|alcool|bebad\w+|por causa de bebida|por bebida|bebem\b|\bbeber\b|motivad\w+ por bebida",
        "M8": r"\bbrig\w*|bate.?boca|confusoes?|bagunc\w*|desentendiment\w*|desordem|aglomerac\w+",
        "M9": r"barulh\w+|som alto|ruido\w*|musica alta",
        "M10": r"sossego|tranquilidade|desconfian\w+|desconfia\b|tensa\b|tensao|ressabiad\w+|gente estranha|desconhecidos|de olho nos",
        "M11": r"desrespeit\w+|assedi\w+|cantada\w*|importun\w+",
        "M12": r"mao de obra (?:da )?roca|mao de obra.{0,30}(?:sumiu|escassa|falta)|prefere ir pras? empreiteiras?|escassez de mao de obra",
        "M13": r"transito|\bracha\b|velocidade|imprudenc\w+|alta velocidade|sem capacete|perigos[oa]",
        "M14": r"superlotad\w+|alojamento\w* improvisad\w+|casa\w* (?:com|cheia de) (?:muit\w+ )?(?:gente|peao|peoes)",
    },
    "sobrecarga_outros_servicos": {
        "S1": r"\blixo\b|coleta|recolhimento|conteiner\w*|container\w*|residuos?|entulho",
        "S2": r"onibus|\bvans?\b|transporte (?:coletivo|escolar|publico|comunitario)|\blotad[oa]s?\b|superlotad\w+",
        "S3": r"creche\w*",
        "S4": r"sala\w* de aula|turma\w* de|alunos|escolas? (?:superlot|lotad|cheia)",
        "S5": r"iluminacao|postes? |poste\b|rua escura|buraco\w*|praca.{0,20}abandon",
        "S6": r"\bcras\b|assistencia social",
    },
    "delitos_mais_comuns": {
        "D1": r"furt\w+|roub\w+",
        "D2": r"assalt\w+|ameac\w+|\barma\b|a mao armada|\btiros?\b",
        "D3": r"arromb\w+|arrobaram",
        "D4": r"\bbrig\w*.{0,25}\bbar|\bbar\w*.{0,25}\bbrig|rixa\w*|confusao.{0,20}\bbar|bate.?boca.{0,20}bar",
        "D5": r"\bfaca\b|facada\w*|arma branca|esfaque\w+",
        "D6": r"assedi\w+|desrespeit\w+|cantada\w*|importun\w+",
        "D7": r"violencia domestica|dentro de casa|batem na mulher|apanha\w*",
        "D8": r"transito|velocidade|motoristas? alcoolizad\w+|sem capacete|correndo|\bcorreno\b|imprudenc\w+|\bracha\b",
        "D9": r"perturbacao|barulho|som alto|bagunca",
        "D10": r"\bdrogas?\b|trafic\w+|maconha|\bcrack\b|cocaina",
    },
    "impactos_ambientais_saude": {
        "A1": r"poeira\w*|poera\w*|poluid\w+|poluicao do ar|po de minerio|fumaca",
        "A2": r"bronquite|\basma\b|rinite|tosse\w*|tossem|respirat\w+|falta de ar|garganta|pneumonia",
        "A3": r"(?:corrego|rio)s?\b.{0,40}(?:barrent|lama|barro|assore|polui|turvo|suj|cheio de)|assoread\w*|assoreamento|lamacal|lama\b.{0,15}(?:corrego|rio)|rejeito",
        "A4": r"peixes?\b.{0,30}(?:sumiu|sumiram|sumindo|morr|acab|diminu|desapare)|(?:sumiram|sumiu|morreram|acabaram|diminuiu) .{0,20}peixe|fauna aquatica",
        "A5": r"(?:bicho|bichos|animais|animal)\b.{0,80}(?:fugiram|fugindo|sumiram|sumiu|sumindo|atropel|morr|desapare)|fauna silvestre|bichos do mato|(?:fugiram|sumiram).{0,30}explosoes",
        "A6": r"desmat\w+|derrubaram (?:a )?mata|supressao|perda de vegetacao|(?:mata|vegetacao).{0,40}(?:derrubad|destru|acab|reduz|degrad)",
        "A7": r"lavoura\w*|abelha\w*|apicultur\w+|plantac\w+|cultivo|hortalica\w*|serve (?:mais )?pra irrigar|nao serve.{0,15}irrig\w+",
        "A8": r"agua.{0,40}(?:contamin|suja|turva|barrenta|ferrugem|diarreia|dor de barriga|impropria|gosto)|(?:contamin\w+|diarreia|dor de barriga).{0,30}agua|poco.{0,30}(?:contamin|turv|gosto|barrento)",
        "A9": r"alergi\w+|coceir\w+|doenca de pele|dermat\w+|manchas? na pele|\bpele\b",
    },
    "efeitos_positivos_mineradora": {
        "P1": r"empreg\w+|contrat\w+|vagas?\b|postos? de trabalho|oportunidade\w* de trabalho|\btrabalho\b",
        "P2": r"comercio|movimento|economi\w+|dinheiro (?:que )?gira|financeiro|oficinas?|mercados?|entregas?|aquec\w+|renda|lojas?|vendas|padaria",
        "P3": r"impost\w+|arrecad\w+|tribut\w+",
        "P4": r"doac\w+|doaram|doou|reform\w+|projetos? sociais?|acoes? sociais?|quadra|patrocin\w+|ajudou a dar",
        "P5": r"\bcurso\w*|qualifica\w+|capacit\w+|formacao|treinamento",
        "P6": r"\bobras?\b|pavimenta\w+|calcament\w+|infraestrutura|asfalt\w+|iluminacao|melhorias?",
    },
    "efeitos_negativos_mineradora": {
        "N1": r"poeira\w*|poera\w*|po de minerio",
        "N2": r"posto de saude|sobrecarga.{0,30}saude|saude.{0,30}sobrecarreg|servicos? de saude|sistema de saude|hospital|colapso",
        "N3": r"(?:destru\w+|desgast\w+|quebrad\w+|arrebentad\w+|danific\w+|buraco\w*|afund\w+).{0,40}(?:estrada|rua|calcament|vias|viari|infraestrutura|pavimento|asfalto)|(?:estrada|rua|calcament|vias|viari|infraestrutura|pavimento)\w*.{0,40}(?:destru|desgast|quebrad|arrebent|danific|buraco|afund)",
        "N4": r"inseguran\w+|violencia|assalt\w+|furt\w+|roub\w+|criminal\w+",
        "N5": r"nascente\w*|escassez (?:de )?(?:agua|hidric\w+)|secar|secagem|secando|lencol|fontes? de agua|falta de agua|recursos hidricos|contaminacao d[ae] agua",
        "N6": r"corrego\w*.{0,30}(?:polu|assore|lama|barr|suj)|(?:polui\w+|assore\w+|lama|barro).{0,30}(?:corrego|rio)|poluicao d[oa]s? (?:rio|corrego|agua)",
        "N7": r"acesso a\w* areas? tradiciona\w+|areas? tradiciona\w+|extrativism\w+|cercou|cercaram|cercamento|perdemos o acesso|perdeu o acesso",
        "N8": r"ruido\w*|barulh\w+|sirene\w*|explosa\w+|explosoes|detona\w+|dinamite|estrondo",
        "N9": r"meio ambiente|degrada\w+|ambiental|impacto ambiental",
        "N10": r"sossego|tranquilidade|qualidade de vida|modo de vida",
        "N11": r"lavoura\w*|apicultur\w+|abelha\w*|agricultur\w+|plantac\w+|horta\w*",
        "N12": r"educacao|escola\w*|creche\w*|ensino",
        "N13": r"dialog\w+|transparencia|prestac\w+ de conta\w*|prestaram conta|nunca nos ouv\w+|nao nos ouv\w+|nao ouve|ninguem escuta",
        "N14": r"disputa\w*.{0,30}(?:terra|territorio|terreno)|conflito\w*.{0,30}(?:terra|territorio)|perda de territorio|grilagem|fundiari\w+",
    },
    "demandas_comunidade": {
        "R1": r"alojament\w+.{0,50}(?:fora|longe|propri)|(?:fora|longe).{0,30}alojament|alojar\w*.{0,30}(?:fora|propri|longe)|alojamento (?:proprio|fora)|fora d[oa] (?:area )?urbana|fora do povoado|longe do (?:centro|povoado)|fora do (?:centro|miolo|perimetro)",
        "R2": r"fiscaliz\w+|codigo de conduta|\bconduta\b|regras? (?:rigid\w+|de convivencia)|horarios?\b|regras? de horario|plano rigido",
        "R3": r"mao de obra local|contrat\w+.{0,30}(?:daqui|moradores|gente (?:d[aoe]|daqui)|local|locais|pessoal)|prioridade.{0,25}(?:morador|daqui|local|emprego)|empregar|(?:contratar|contrata\w*) mais gente daqui|a gente daqui|preferencia para contratar",
        "R4": r"policia\w*|\bpm\b|policial\w*|policiamento|\bronda\b|destacamento|modulo da pol",
        "R5": r"pavimen\w+|\bpaver\b|asfalt\w+|calcament\w+|(?:controle|conter|baixar|acabar com|eliminar|mitigar) (?:d[ae] |essa |a )?poeira|molh\w+ (?:as? )?(?:via|rua|estrada)",
        "R6": r"posto de saude|ambulancia|medicament\w+|remedio\w*|enfermeir\w+|medico\w*|profission\w+ de saude|convenio|(?:invest\w+|apoi\w+|ajud\w+|melhor\w+|reforc\w+|estrutur\w+).{0,40}saude",
        "R7": r"\bcultur\w+|artesan\w+|folia",
        "R8": r"indeniz\w+|indemniz\w+|compens\w+|repara\w+|ressarc\w+",
        "R9": r"dialog\w+|comite|forum|canal\b|reunio\w*|prestac\w+ de conta\w*|prestar conta|ouv\w+ (?:a |o |as |os )?(?:comunidade|gente|povo|nos|conselho|moradores)|\bouca\w*|escutar|ouvidoria|sentar com|cumprirem o que prometem",
        "R10": r"\bcurso\w*|qualifica\w+|capacit\w+",
        "R11": r"conscientiz\w+|educativ\w+|palestra\w*|integrac\w+|treinamento de convivencia|campanha\w*|projetos? educ\w+",
        "R12": r"escola\w*|creche\w*|infraestrutura escolar|sala\w* de aula",
        "R13": r"agricultur\w+|pequen\w+ produtor\w*|produtor\w+ rura\w+|apicultur\w+|assistencia tecnica|sementes?",
        "R14": r"monitor\w+|(?:cuidar|cuide\w*|proteger|proteg\w+).{0,25}(?:nascente|corrego|agua|rio)",
        "R15": r"territori\w+|regulariz\w+|demarc\w+|titula\w+|posse da terra|terra tradicional",
    },
}
_NEGADORES = re.compile(r"\b(?:nao|nunca|num (?:sei|tem|vi|ha|existe|aconteceu|acontece)|nenhum\w*|nem|sem(?! contar)|nada)\b[^.,;]{0,25}$")
_NEGA_DEPOIS = re.compile(r"^[^.,;]{0,30}\b(?:ainda )?nao (?:tem|existe|aconteceu|acontece|ha|houve)\b")


def _achou(rx, texto, olhar_depois=False):
    """Há uma ocorrência que não venha logo depois de 'não/nunca/sem...' na mesma oração?"""
    for m in re.finditer(rx, texto):
        antes = texto[max(0, m.start() - 30):m.start()]
        antes = re.split(r"[.,;:!?]", antes)[-1]
        if not _NEGADORES.search(antes + " ") and not (olhar_depois and _NEGA_DEPOIS.search(texto[m.end():])):
            return True
    return False


def extrair_a(pares, modelos=None):
    saida = {}
    for campo, regras in LEX.items():
        n = trechos_do_campo(pares, campo)
        saida[campo] = {cod for cod, rx in regras.items() if _achou(rx, n, campo == "delitos_mais_comuns")}
    return saida


# ------------------------------------------------------------------------------------------------ Método B: parecença
class ModeloB:
    def __init__(self, taxonomia, entrevistas, limiar):
        """entrevistas: lista de {campo: [(codigo, trecho)]} (as de treino)."""
        self.limiar = limiar
        self.por_campo = {}
        for campo, codigos in taxonomia.items():
            if campo not in config.CAMPOS_LISTA:
                continue
            refs, dono = [], []
            for cod, (rotulo, definicao) in codigos.items():
                refs.append(f"{rotulo} {definicao}")
                dono.append(cod)
            for ev in entrevistas:
                for cod, trecho in ev.get(campo, []):
                    refs.append(trecho)
                    dono.append(cod)
            self.por_campo[campo] = (Tfidf(refs), dono)

    def pontuar(self, campo, n):
        tf, dono = self.por_campo[campo]
        melhor = {}
        for u in unidades(n):
            for sim, cod in zip(tf.similaridades(u), dono):
                if sim > melhor.get(cod, 0.0):
                    melhor[cod] = sim
        return melhor


def treinar_b(taxonomia, entrevistas, limiar=None):
    return ModeloB(taxonomia, entrevistas, config.LIMIAR_LISTA_B if limiar is None else limiar)


def extrair_b(pares, modelo):
    saida = {}
    for campo in config.CAMPOS_LISTA:
        n = trechos_do_campo(pares, campo)
        pont = modelo.pontuar(campo, n)
        saida[campo] = {cod for cod, s in pont.items() if s >= modelo.limiar}
    return saida


METODOS = {"A_regras": extrair_a, "B_parecenca": extrair_b}
