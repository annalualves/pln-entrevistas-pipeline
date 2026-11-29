# Da transcrição ao relatório: extração de campos de entrevistas com PLN

Pipeline em **Python puro** (sem LLM na extração) que lê transcrições de entrevistas (`[hh:mm:ss] Falante X: texto`) e gera:

1. a **matriz de 25 campos** (uma linha por entrevista);
2. a **seção narrativa do relatório** (.docx), escrita a partir da matriz.

Projeto final de Processamento de Linguagem Natural — PUC Minas, Ciência de Dados e Inteligência Artificial.

> **Dados 100% sintéticos.** Todas as entrevistas deste repositório foram geradas artificialmente; não há dado pessoal real (LGPD). Entrevistas reais ficam para trabalhos futuros.

## Vídeo, slides e relatório

- 🎥 **Vídeo de apresentação:** [youtu.be/j6cwZG-OZW0](https://youtu.be/j6cwZG-OZW0) (YouTube, não listado)
- 📊 **Slides:** [Slides da apresentação.pptx](Slides%20da%20apresenta%C3%A7%C3%A3o.pptx)
- 📄 **Relatório final:** [Relatório_Final_PLN__Anna_Luiza.pdf](Relat%C3%B3rio_Final_PLN__Anna_Luiza.pdf)

## O que o projeto faz

Cada etapa tem **dois métodos** (A = regras escritas à mão; B = técnica treinada/diferente) e métricas próprias.

| Etapa | Tarefa | Método A | Método B |
|---|---|---|---|
| 0 Leitura | quem é o entrevistador; pares pergunta/resposta | Falante A é o entrevistador | TF-IDF: quem fala como o roteiro |
| 1 Roteamento | a qual pergunta do roteiro cada par corresponde | regex do roteiro | TF-IDF + cosseno |
| 2 Perfil | nome, idade, gênero, município, cor/raça... | regex e listas de palavras | Naive Bayes |
| 3 Categorias | sentimento, violência, saúde, etc. | palavras-gatilho e negações | Naive Bayes (palavras e pares) |
| 4 Listas | códigos da taxonomia por campo | uma regex por código | TF-IDF + cosseno com evidências |
| 5 Texto livre | recortar a resposta sem hesitações | lista de muletas | Naive Bayes por frase |
| 6 Relatório | texto a partir da matriz | frases-modelo | LLM local (llama3, via Ollama) |

Detalhes de cada etapa, limiares e cuidados de interpretação: [`pipeline_nlp/README.md`](pipeline_nlp/README.md).

## Estrutura

```
.
├── pipeline_nlp/               código (etapas 0–6, métricas, gráficos)
│   ├── roteiro.xlsx            roteiro por pergunta (25 linhas)
│   ├── gold/                   gabaritos de segmentação e roteamento
│   └── resultados/             gráficos (PNG) e tabelas de erro (CSV) já gerados
├── Transcricoes_formato_novo/  30 transcrições sintéticas (.docx)
├── Gabarito/                   matriz gabarito, dicionário de extratores, matriz e relatório gerados
├── requirements.txt
└── README.md
```

Divisão dos dados: **20 entrevistas de desenvolvimento** (ajuste de regras e limiares; o método B é avaliado com *leave-one-interview-out*) e **10 de teste** (rodadas uma única vez por etapa). Intervalos de 95% por *bootstrap* reamostrando entrevistas, não frases.

## Como executar

Pré-requisito: **Python 3.9+** e Git. Todos os comandos são executados **na raiz do repositório** (a pasta que contém `pipeline_nlp/`).

### 1. Clonar e instalar

```bash
git clone https://github.com/annalualves/pln-entrevistas-pipeline.git
cd pln-entrevistas-pipeline

python -m venv .venv
# Windows (PowerShell):   .venv\Scripts\Activate.ps1
# Windows (cmd):          .venv\Scripts\activate.bat
# Linux / macOS:          source .venv/bin/activate

pip install -r requirements.txt
```

No PowerShell, se a ativação for bloqueada: `Set-ExecutionPolicy -Scope Process Bypass` e tente de novo.

### 2. Gerar a matriz e o relatório (uso real, sem gabarito)

```bash
# matriz de 25 campos (+ abas Pares e Revisar) — ~10 s
python -m pipeline_nlp.gerar_matriz --entrada Transcricoes_formato_novo --saida Gabarito/matriz_pipeline.xlsx

# relatório sem LLM (frases-modelo) — ~2 s
python -m pipeline_nlp.relatorio --matriz Gabarito/matriz_pipeline.xlsx --saida Gabarito/relatorio_final.docx --metodo frases
```

A aba **Revisar** da matriz lista os campos em que o pipeline ficou em dúvida, para conferência humana.

### 3. Reproduzir a avaliação

```bash
python -m pipeline_nlp.avaliar                    # etapas 0 a 6 no conjunto de desenvolvimento (~30 s)
python -m pipeline_nlp.avaliar --etapa 3          # só uma etapa (0, 1, 2, 3, 4 ou 5)
python -m pipeline_nlp.avaliar --conjunto teste   # conjunto de teste: use só na avaliação final
python -m pipeline_nlp.avaliar --ponta-a-ponta --conjunto teste   # pipeline inteiro, do .docx aos campos
python -m pipeline_nlp.avaliar --painel           # gráfico-resumo (rode antes dev e teste)
```

Saídas: gráficos em `pipeline_nlp/resultados/*.png` e tabelas de erro em `pipeline_nlp/resultados/detalhes/*.csv`.

### 4. (Opcional) Relatório com LLM local

Só a etapa 6 usa LLM, e apenas para redigir o texto a partir da matriz; a extração dos campos nunca usa LLM.

```bash
# 1) instale o Ollama (https://ollama.com) e baixe o modelo
ollama pull llama3
# 2) deixe o Ollama rodando (ollama serve) e instale o cliente Python
pip install ollama
# 3) gere o relatório
python -m pipeline_nlp.relatorio --matriz Gabarito/matriz_pipeline.xlsx --saida Gabarito/relatorio_final.docx --metodo llm
```

As respostas do modelo ficam em `pipeline_nlp/resultados/cache_llm.json` (mesmo prompt + modelo não chama o LLM de novo). O prompt proíbe números novos e o código confere se algum número do texto não existe na matriz.

## Resultados principais

Acerto/F1 por etapa (método **A** = regras, **B** = treinado). Desenvolvimento: B por *leave-one-interview-out*. Teste: B treinado nas 20 de desenvolvimento.

| Etapa | Métrica | A (dev) | B (dev) | A (teste) | B (teste) |
|---|---|---|---|---|---|
| 0 Leitura | F1 dos limites pergunta/resposta | 100% | 99,9% | 92,2% | 100% |
| 1 Roteamento | acurácia | 60,2% | 98,8% | 40,9% | 97,3% |
| 2 Perfil | acurácia | 100% | 94,4% | 100% | 96,7% |
| 3 Categorias | acurácia | 95,0% | 88,3% | 95,0% | 86,7% |
| 4 Listas | F1 | 0,997 | 0,899 | 0,961 | 0,891 |
| 5 Texto livre | ROUGE-L | 0,991 | 0,987 | 0,998 | 0,998 |

Ponta a ponta no teste (nenhuma etapa recebe a entrada certa): categorias 28,3% só com regras, 83,3% só com modelos e **91,7%** escolhendo o melhor método por etapa; listas F1 0,211 / 0,870 / **0,944**. Relatório: cobertura de temas 100% com a matriz correta e **89%** com a matriz gerada pelo pipeline.

## Limitações

- Todas as entrevistas são sintéticas e partilham modelos de texto; os números não garantem o mesmo desempenho com entrevistas reais ou com ruído de transcrição automática.
- As regras do método A foram escritas depois de ler os textos; o método B, avaliado em validação cruzada, é a medida mais honesta.
- O ROUGE mede semelhança de palavras com o relatório humano, não a qualidade do texto. A fidelidade numérica confere só números, não afirmações causais escritas pelo LLM.
