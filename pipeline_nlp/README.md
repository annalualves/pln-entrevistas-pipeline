# pipeline_nlp — avaliador e etapas 0–6

Pasta que deve ficar dentro de `Trab_NLP`, ao lado de `Transcricoes_formato_novo/` e `Gabarito/`. O roteiro usado é `pipeline_nlp/roteiro.xlsx` (uma linha por pergunta; o `roteiro_entrevista.xlsx` da pasta principal é o antigo, por blocos, e não é usado aqui).
Precisa de Python 3.9+ com `python-docx`, `openpyxl` e `matplotlib` (para os gráficos; sem ele o avaliador roda, mas não desenha: `pip install matplotlib`).

## Como rodar (a partir da pasta `Trab_NLP`)

    python -m pipeline_nlp.avaliar                    # etapas 0 a 6, conjunto dev (20 entrevistas)
    python -m pipeline_nlp.avaliar --etapa 2          # só uma etapa (0, 1, 2, 3, 4 ou 5)
    python -m pipeline_nlp.avaliar --varrer-limiar    # como o limiar do método B muda o resultado
    python -m pipeline_nlp.avaliar --conjunto teste   # SÓ na avaliação final (10 entrevistas trancadas)
    python -m pipeline_nlp.avaliar --ponta-a-ponta    # roda o pipeline inteiro sobre os .docx (nenhuma etapa recebe a entrada certa); use também com --conjunto teste
    python -m pipeline_nlp.avaliar --painel           # gráfico-resumo juntando dev e teste (rode antes as duas linhas acima)

**Gerar a matriz e o relatório de verdade (sem gabarito):**

    python -m pipeline_nlp.gerar_matriz --entrada Transcricoes_formato_novo --saida Gabarito/matriz_pipeline.xlsx     # matriz de 25 colunas (+ abas Pares e Revisar)
    python -m pipeline_nlp.relatorio --matriz Gabarito/matriz_pipeline.xlsx --saida Gabarito/relatorio_final.docx --metodo llm              # Ollama (llama3)
    python -m pipeline_nlp.relatorio --matriz Gabarito/matriz_pipeline.xlsx --metodo frases --empresa "Serras do Sul"                      # sem LLM, só uma empresa
    python -m pipeline_nlp.avaliar --etapa 6 --llm llama3,mistral                                                                           # compara A (frases) com 1 ou 2 modelos do Ollama

Os resultados saem como **imagens PNG (16:9, prontas para slides)** em `pipeline_nlp/resultados/`:
`etapa0_leitura_*.png`, `etapa1_geral_*.png`, `etapa1_por_pergunta_*.png`, `etapa1_confusao_*.png`, `etapa2_perfil_*.png`, `etapa3_categorias_*.png`, `etapa3_confusao_*.png`, `etapa4_campos_*.png`, `etapa4_codigos_*.png`, `etapa5_texto_*.png`, `etapa6_relatorio_*.png`, `ponta_a_ponta_*.png` e `painel_resumo.png`
(sufixo `_dev` ou `_teste`). As tabelas em CSV ficam só para consulta em `resultados/detalhes/` (lista de erros, por entrevista).

## O que cada etapa faz

| Etapa | O que faz | Método A | Método B |
|---|---|---|---|
| 0 Leitura | Descobre quem é o entrevistador e separa a transcrição em pares pergunta/resposta | Falante A = entrevistador; pergunta = fala com `?` ou > 8 palavras | Entrevistador = quem fala mais parecido com o roteiro; pergunta = `?` ou parecida com o roteiro |
| 1 Roteamento | Diz a qual pergunta do roteiro cada par corresponde (= em quais campos procurar a resposta) | Regex da coluna `palavras_chave_regex` | TF-IDF + cosseno contra as `pergunta_guia` (+ `REFORMULACOES` em `config.py`) |

| 2 Perfil | Extrai código, entrevistador, empresa, nome, idade, gênero, município, comunidade e cor/raça | Regex e listas de palavras | Naive Bayes que escolhe entre candidatos (nomes/lugares) e classifica gênero/cor; idade com número por extenso |
| 3 Categorias | comunidade_tradicional, percebeu_trabalhadores_fora, sobrecarga_saude, percepcao_violencia, conhece_mineradora, sentimento_geral_empresa | Regras com listas de palavras (negação, piorou/melhorou, léxico positivo/negativo com limiares `LIMIAR_POSITIVO`/`LIMIAR_NEGATIVO`) | Naive Bayes multinomial (uni+bigramas) por campo, treinado na matriz gabarito |
| 4 Listas | impactos_migracao, sobrecarga_outros_servicos, delitos_mais_comuns, impactos_ambientais_saude, efeitos_positivos, efeitos_negativos, demandas_comunidade (vários códigos da taxonomia por campo) | Uma regex por código (palavras-gatilho, falas regionais, negação curta) | Parecença TF-IDF entre cada trecho da resposta e os trechos-evidência do gabarito de cada código (+ rótulo e definição); entra o código se passar de `LIMIAR_LISTA_B` |
| 5 Texto livre | mudanca_praticas_culturais, impacto_oportunidades_trabalho, qualidade_agua_esgoto: recorta o trecho da resposta principal (pergunta certa) sem hesitações nem frases de enchimento | Lista escrita à mão de interjeições/muletas tiradas do começo de cada frase + frases do tipo "deixa eu pensar" descartadas | Naive Bayes decide por frase (entra/sai: palavras, posição, tamanho) e as muletas do começo são aprendidas do gabarito |

Regra comum do roteamento: pergunta sem correspondência e curta (≤ 12 palavras) = acompanhamento, herda o assunto anterior;
longa = fora do roteiro (`sem_campo`).

Etapa 2: o método B é treinado com a própria matriz gabarito (`Gabarito/matriz_gabarito.xlsx`). No dev usa-se
"deixa-uma-entrevista-de-fora" (treina nas outras 19 e testa na restante); no teste treina-se nas 20 do dev.
A comparação ignora acento, maiúsculas e o sufixo "S.A."/"Ltda." da empresa (a abertura gravada não o fala).
Etapa 3: a entrada é a resposta (pares da pergunta certa) de cada campo. `comunidade_tradicional` vale "Não abordado" quando a pergunta não foi feita.
O limiar de sentimento foi ajustado só no dev (varredura); o método B usa a mesma regra de treino/avaliação da etapa 2.
Cuidados: (1) `sentimento_geral_empresa` é um julgamento geral, sem trecho-evidência no gabarito, e a fronteira Negativo/Misto é subjetiva — o teto de acerto é baixo
e o ideal é uma segunda anotação cega (kappa); (2) as regras da etapa 3 foram escritas depois de ler os 30 textos, então o teste da etapa 3 NÃO é independente para o método A;
(3) a etapa 4 foi escrita depois de ler os 30 textos (as regras do método A) e perfil/listas do A chegam a 100%/99% por isso; em entrevistas reais novas espere bem menos;
(4) campos booleanos têm quase só "verdadeiro" no gabarito, então o método B treinado tende a sempre responder verdadeiro.
Etapa 4: a taxonomia (códigos M1.., S1.., D1.., A1.., P1.., N1.., R1..) e os trechos-evidência vêm das abas `Taxonomia` e `Evidencias` da matriz gabarito.
Efeitos positivos e negativos saem da mesma resposta ("de bom ... de ruim ..."): os dois métodos cortam o texto nos marcadores de polaridade antes de procurar os códigos.
Métricas: precisão/revocação/F1 sobre os códigos (um código previsto que não está no gabarito é erro; um código do gabarito que faltou também), F1 global com IC95% por bootstrap de entrevistas,
F1 por código (`etapa4_por_codigo.csv`, gráfico dos 12 mais difíceis). Os trechos de gabarito de outras perguntas (≈10%) ficam fora do alcance de ambos os métodos.

Etapa 5: gabarito = resposta da 1ª fala com a rota certa (acompanhamentos ficam de fora) menos hesitações ("Hum, deixa eu pensar.", "Uai.", "É...", "Nó!"). Métricas: ROUGE-1 e ROUGE-L F1 (palavras sem acento/pontuação, `metricas.rouge_n/rouge_l`), % de textos idênticos
ao gabarito e IC95% por bootstrap de entrevistas; a linha de base "resposta inteira, sem limpar" mostra quanto a limpeza realmente acrescenta.
Cuidados: (1) a linha de base já chega a ~98–99%, porque o gabarito é quase a resposta inteira — esta etapa discrimina pouco; a dificuldade real está em escolher o par certo (etapa 1; veja "Só regras" no ponta a ponta);
(2) o gabarito mantém "Ah," quando abre a resposta mas tira "Uai.", "Hum," e "É..." — convenção ajustada no dev; (3) o que sobra de erro são respostas com relato longo antes da resposta (ENT-060), que nenhum dos dois métodos recorta;
(4) o ROUGE mede sobreposição de palavras, não se o recorte "faz sentido" (um recorte que perde uma frase inteira ainda pontua alto se a frase era curta).

Etapa 6 (`relatorio.py`): a matriz é agregada em fatos (contagens e % por tema, distribuição de sentimento e de percepção de violência, idade média, relato mais representativo de cada campo de texto livre)
e cada seção do relatório (mesma estrutura do relatório gabarito: perfil, dinâmica populacional, serviços e infraestrutura, segurança e meio ambiente, percepção e demandas) é escrita a partir desses fatos.
Método A = cada fato vira frase por modelos escritos à mão (sem LLM; plano B e linha de base). Método B = o Ollama redige a seção em prosa com os mesmos fatos; o prompt proíbe números e nomes novos
e `verificar_numeros` avisa se aparecer número sem base. O professor liberou o LLM nesta etapa: a matriz é o produto principal, o relatório é o complemento.
Métricas: cobertura de temas (dos temas citados por >= 30% dos entrevistados, quantos o texto menciona), fidelidade numérica (números do texto que existem nos fatos), ROUGE-1/L contra o relatório gabarito
(só no grupo das 10 com relatório humano, que são as únicas com relatório gabarito) e o erro, em pontos percentuais, que a matriz prevista causa nos percentuais do relatório. Cada grupo gera UM relatório; por isso não há IC95%.
Cuidados: (1) para o método A cobertura e fidelidade são 100% por construção (ele lista os temas >= 30% e só escreve números dos fatos) — as métricas só discriminam quando o Ollama entra (`--llm`);
(2) o ROUGE contra um relatório escrito por uma pessoa é baixo para qualquer método (o gabarito tem contexto e interpretação que não estão na matriz); serve para comparar A com B, não como nota absoluta;
(3) o relatório com o llama3 já foi gerado na máquina da autora (5 seções, todos os números conferidos contra a matriz), mas a avaliação `--etapa 6 --llm llama3` ainda não foi rodada: sem ela o método B não aparece nas métricas nem no painel.
O llama3 acrescenta frases de interpretação (causa e efeito) que não estão nos fatos — a fidelidade numérica não detecta isso, então o texto precisa de leitura humana. Em CPU cada seção leva minutos: o progresso aparece na tela, `--limite-seg` ajusta o tempo máximo e as respostas ficam em `resultados/cache_llm.json`;
(4) um relatório mistura todas as entrevistas da matriz: para um relatório por empresa ou comunidade use `--empresa` / `--comunidade`; (5) a aba `Revisar` da matriz lista campos vazios e entrevistas sem pergunta casada — é onde os erros de roteamento aparecem quando não há gabarito.

Ponta a ponta (`pipeline.py`): lê o .docx, separa os pares (etapa 0), roteia (etapa 1) e extrai perfil, categorias, listas e os 3 textos livres, usando em cada etapa o método de `pipeline.CONFIGS`
("regras", "modelos" ou "melhor"). Mede quanto o erro de uma etapa contamina as seguintes.

Roteamento B, segunda chance (`roteamento._candidato_fraco`): pergunta curta e coloquial que não passa de `LIMIAR_B` é aceita se a pergunta mais parecida estiver nas próximas `LIMIAR_AVANCO` do roteiro
(as entrevistas seguem a ordem do roteiro) e a parecença passar de `LIMIAR_FRACO`. Foi criada depois de ver o teste; o dev não tem perguntas assim, então não serve para calibrar os dois limiares.

O ano do código (ENT-**2026**-NNN) não aparece na entrevista; vem de `ANO_PROJETO` em `config.py`.

## Arquivos

- `config.py` — caminhos, classes, limiares e `REFORMULACOES` (formas alternativas de fazer cada pergunta; pode editar).
- `leitura.py` — etapa 0. `roteamento.py` — etapa 1. `perfil.py` — etapa 2. `categorias.py` — etapa 3. `listas.py` — etapa 4. `texto_livre.py` — etapa 5. `relatorio.py` — etapa 6. `gerar_matriz.py` — pasta de .docx -> matriz em Excel. `pipeline.py` — tudo junto. `texto.py` — normalização e TF-IDF; `modelos.py` — Naive Bayes (ambos em Python puro).
- `metricas.py` — precisão, revocação, F1, ROUGE, acurácia e intervalo de confiança por bootstrap (reamostra entrevistas).
- `avaliar.py` — roda as etapas contra o gabarito, desenha os gráficos e grava os detalhes. `graficos.py` — todos os gráficos (cores: método A azul, B laranja).
- `gold/` — gabarito de segmentação e roteamento das 30 entrevistas (`pares_com_relatorio.json`, `pares_planejadas.json`).

## Regras do jogo

- **dev** = 10 com relatório humano + planejadas 052–061 (pode olhar os erros e ajustar). **teste** = planejadas 062–071 (só no fim).
- Cada etapa é avaliada recebendo a entrada CERTA do gabarito, para saber de qual etapa vem cada erro.
- Atenção: as perguntas das planejadas vêm de modelos comuns a dev e teste; o teste é, portanto, otimista. Uma entrevista real
  nova tende a ser mais difícil.
