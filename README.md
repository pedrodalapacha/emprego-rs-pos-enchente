# Emprego no RS depois da enchente de 2024

> Projeto de portfólio em Python + SQL (PostgreSQL). **Em construção:** Fase 3 de 7.

## Pergunta

Qual foi o impacto da enchente de maio de 2024 no emprego formal do Rio Grande do Sul, por setor e por município? Quanto tempo cada setor levou para se recuperar? Houve uma onda de fechamento de empresas?

**Método principal:** diferença em diferenças. A análise compara os municípios atingidos com os não atingidos, antes e depois de maio de 2024, para separar o efeito da enchente do ciclo econômico nacional.

## Fases do projeto

| Fase | Entrega |
|---|---|
| 0 | Estrutura do repositório e banco PostgreSQL 18 (Docker) |
| 1 | RAIS do portal RS (estoque 2022–2023, hoje só referência) |
| 2 | Novo CAGED mensal (validado contra o número oficial) e RAIS Vínculos do PDET 2023–2025 |
| 3 | Exposição de cada município à enchente (% dos empregos na mancha de inundação, Ipea) + nomes e sedes do IBGE |
| 4 | **Views analíticas no PostgreSQL, pensadas para alimentar o relatório:** índice de emprego, setores, atingidos × não atingidos, CLT × estatutários |
| 5 | Aberturas e baixas de empresas (dados abertos do CNPJ) |
| 6 | Desempenho do banco (índices, `EXPLAIN ANALYZE`) |
| 7 | **Relatório em Power BI** + README final |

**Mudança de plano (30/11/2026):** a Fase 7 passou a ser um relatório em **Power BI**, no lugar do Streamlit. O Power BI lê diretamente as views analíticas do PostgreSQL. Por isso, **os cálculos ficam no SQL (Fase 4), não em DAX**: índices, taxas e comparações chegam prontos ao relatório, que só cuida da visualização. Assim, a mesma regra vale para quem consultar o banco por qualquer outra ferramenta, e cada número do relatório pode ser conferido com uma consulta SQL.

## Fontes de dados (planejadas)

| Fonte | Uso | Fase |
|---|---|---|
| RAIS agregada, portal dados.rs.gov.br | estoque anual de vínculos, 2022–2023 (**só referência**) | 1 |
| RAIS Vínculos, microdados (MTE/PDET) | estoque anual por município, setor e tipo de vínculo, 2023–2025 (**série principal**) | 2 |
| Novo CAGED, microdados (MTE/PDET) | admissões e desligamentos mensais | 2 |
| Ipea, Nota Técnica nº 01 (2024) | % dos empregos formais dentro da mancha de inundação (**definição principal**) | 3 |
| IBGE, mancha de inundação `mancha_v3` (INPE/ANA) | população dentro da mancha | 3 |
| Decretos RS 57.626/2024 e 57.197/2023 | calamidade/emergência em 2024; calamidade na enchente de set/2023 | 3 |
| IBGE, Localidades 2022 e API de localidades | nomes oficiais, sedes municipais, regiões geográficas | 3 |
| Dados abertos do CNPJ (Receita Federal) | aberturas e baixas de empresas | 5 |
| CNAE 2.x (IBGE/CONCLA) | hierarquia de setores | 2 |

## Como rodar (até a Fase 3)

Pré-requisitos: [Docker Desktop](https://www.docker.com/products/docker-desktop/) e [uv](https://docs.astral.sh/uv/).

```powershell
copy .env.example .env                       # depois edite a senha no .env
docker compose up -d                         # sobe o PostgreSQL 18
docker compose ps                            # espere STATUS "healthy"
uv sync                                      # cria o ambiente Python
uv run python scripts/aplicar_sql.py         # cria as tabelas
uv run python scripts/testar_conexao.py      # confere a conexão
uv run python scripts/carregar_rais.py       # Fase 1: baixa (~780 KB) e carrega a RAIS do portal RS
uv run python scripts/carregar_cnae.py       # Fase 2: dimensão de setores (CNAE)
uv run python scripts/carregar_caged.py      # Fase 2: baixa (~2,9 GB, ~20 min) e carrega o Novo CAGED do RS
uv run python scripts/validar_caged.py       # Fase 2: compara com a série oficial do MTE
uv run python scripts/carregar_rais_pdet.py  # Fase 2: baixa (~2 GB) e carrega a RAIS Vínculos 2023-2025
uv run python scripts/carregar_atingidos.py  # Fase 3: exposição à enchente, nomes e sedes do IBGE (~15 MB)
uv run pytest                                # roda os testes
```

## Fase 1: RAIS do portal RS (dee-5474)

- São 21 CSVs (um por seção CNAE, A a U) com os 497 municípios e os anos de **2022 e 2023**.
- Formato real: Latin-1, uma linha de lixo antes do cabeçalho, ponto de milhar nos números, vírgula decimal nas coordenadas e um ano por coluna (formato largo, convertido para longo).
- Carga: `COPY` para uma tabela temporária, seguido de `INSERT ... ON CONFLICT DO UPDATE`. Rodar duas vezes não duplica nada.
- Resultado: 20.874 linhas (497 × 21 × 2). Estoque no RS: **3.146.981 vínculos em 2022** e **3.220.568 em 2023** (+2,3%).

## Fase 2: Novo CAGED (jan/2022 a set/2026)

- **Coleta:** 171 arquivos `.7z` do FTP do PDET (57 meses × MOV, FOR e EXC, ~2,9 GB). Cada arquivo é recortado para o RS (UF 43) e guardado em Parquet. O download continua de onde parou se a conexão cair.
- **Valores líquidos:** para cada competência × município × subclasse, soma `MOV + FOR − EXC`. FOR são declarações entregues fora do prazo, e EXC são exclusões de declarações já enviadas. Cada uma é atribuída à competência a que se refere, não ao mês do arquivo.
- **Resultado:** 1.468.485 células em `fato_emprego_mensal`. Saldo do RS no período: +290.494 empregos formais. Só em maio e junho de 2024: **−30.573**.
- **Setores sem código válido:** 142 células vão para `qualidade_emprego_sem_subclasse`. Elas entram nos totais do estado (`vw_emprego_rs_mensal`), mas não nas análises por setor:
  - `9999999` ("Não identificado"): fica fora da `dim_cnae` porque a regra de hierarquia o colocaria na divisão 99 (Organismos Internacionais), um setor real (8 células).
  - `8630505`: aparece nos microdados de jun/2022 a set/2026, mas não existe na CNAE do IBGE nem no layout do CAGED (134 células).

### Validação contra o número oficial

Comparação com a série **"com ajustes"** do MTE (planilha `3-tabelas`, edição de setembro de 2026, aba "Tabela 7.1", linha Rio Grande do Sul), que é a mesma edição dos microdados baixados:

| | Meses idênticos | Maior diferença |
|---|---|---|
| Admissões | 57 de 57 | 0 |
| Desligamentos | 57 de 57 | 0 |
| Saldo | 57 de 57 | 0 |

Para reproduzir: `uv run python scripts/validar_caged.py` (tabela mês a mês em `data/interim/validacao_caged_rs.csv`).

### Exclusões repetidas e valores negativos

Duas células ficam com **−1 desligamento**: 11/2025 em São Sebastião do Caí (4319505, subclasse 6920601) e 07/2026 em Uruguaiana (4322400, 6622300). Nos dois casos, a mesma exclusão aparece nos arquivos `CAGEDEXC202608` e `CAGEDEXC202609`, com o mesmo município, subclasse, competência e salário, e é subtraída duas vezes.

Testamos as duas leituras contra a série oficial:

- **Subtrair todas as exclusões**, como a carga faz: 57 de 57 meses idênticos.
- **Remover as repetições:** 15 meses deixam de bater, com 37 empregos de diferença no total.

Conclusão: o próprio MTE subtrai as duas vezes. Mantivemos o valor líquido, mesmo negativo, para reproduzir o número oficial:

- a migração `sql/004` retira as restrições `>= 0` das colunas e explica o motivo nos `COMMENT`;
- a view **`vw_qualidade_caged_negativos`** lista as células negativas (hoje, só essas duas);
- a carga avisa quando encontra valores negativos, em vez de parar.

O arquivo `CAGEDEXC202609` é atípico: tem 69 registros (o normal é de 200 a 350), e 39 deles repetem o arquivo de agosto. Nos outros meses, a repetição entre arquivos consecutivos é de 0 a 5 registros. Isso é compatível com coincidência, porque os microdados não identificam o trabalhador.

## Fase 2: RAIS Vínculos do PDET (estoque 2023–2025)

**Por que a série principal começa em 2023.** Em 2025–2026, o MTE passou a gerar os microdados da RAIS com uma nova ferramenta, a partir dos dados do eSocial (comunicado de 30/12/2025). Os arquivos de 2023, 2024 e 2025 estão nesse **formato novo**. O de 2022 existe só no formato antigo, de dez/2025, sem versão reprocessada (conferido no FTP do PDET em 30/11/2026). Juntar 2022 antigo com 2023+ novo criaria uma quebra de processamento dentro da série. Um exemplo: o formato antigo não marca os vínculos abandonados. Por isso, a série principal de estoque é **2023–2025, toda do PDET no formato novo**.
- 2022 fica só como referência, na RAIS do portal RS.
- A evolução mensal antes da enchente vem do **CAGED**, que cobre jan/2022 em diante e bate com o número oficial.
- 2023 é o ano completo anterior à enchente de maio de 2024.

**Formato real** (arquivo `RAIS_VINC_PUB_SUL.7z`, que cobre PR, SC e RS):
- um `.COMT` de ~4 GB por ano, em Latin-1, separado por vírgula;
- 62 colunas, no padrão "<Variável> - Código".

O MTE anunciou uma tabela "de-para" com os nomes novos, mas ela não veio no `.7z` nem está no FTP. O leitor usa 6 colunas, mapeadas a partir do cabeçalho real, e para com erro se algum nome ou código mudar.

**Leitura com pouca memória.** O `.COMT` é aberto numa pasta temporária. O Polars lê em modo *lazy*/*streaming*, só com as colunas necessárias, e filtra o RS e os ativos em 31/12 antes de materializar. Depois o `.COMT` é apagado. Medido em 2023:

| Etapa | Tempo | Pico de memória |
|---|---|---|
| Download (654 MB, guardado em cache) | 4 min 34 s | – |
| Descompactar | ~2 min | – |
| Ler e filtrar 14,9 milhões de linhas | 9 s | **1,6 GB** |

**Vínculos abandonados.** O formato novo traz o indicador "Vínculo Abandonado": são vínculos que continuam abertos no registro administrativo, mas que o MTE recomenda excluir. No RS, em 2023, eram 29.425. Eles ficam em coluna própria e as views os **excluem por padrão**.

**Grupos de tipo de vínculo** (dicionário oficial da RAIS). O grupo **"tipo CLT"** é o comparável ao Novo CAGED: CLT por prazo indeterminado ou determinado, aprendiz e temporário (códigos 10–25, 50, 55 e 60–75). Ficam fora dele:
- avulso (40) e diretor (80), que não são vínculo CLT;
- estatutários (30, 31, 35) e contratos de órgãos públicos (90–97).

O código 999 aparece nos dados (24 vínculos em 2023), mas não está no dicionário; vai para "ignorado".

**Resultado da carga** (`vw_estoque_rais_pdet_rs`, vínculos ativos em 31/12, sem abandonados):

| Ano | Total | Tipo CLT | Estatutários | Abandonados (fora) |
|---|---|---|---|---|
| 2023 | 3.198.145 | 2.696.056 | 414.771 | 29.425 |
| 2024 | 3.250.905 | 2.751.028 | 409.599 | 36.620 |
| 2025 | 3.326.988 | 2.799.666 | 426.377 | 39.486 |

Conferência com o CAGED: a variação do estoque "tipo CLT" foi de +54.972 em 2024 e +48.638 em 2025. O saldo do CAGED no mesmo período foi de +63.588 e +45.090. As duas fontes medem coisas diferentes (fluxo declarado no mês × estoque declarado no fim do ano), então a diferença é esperada. A comparação detalhada fica para a Fase 4.

Ficam na tabela de qualidade as subclasses 8630505 (229 vínculos em 3 anos) e 9999999 (2 vínculos).

**Diferença com o portal RS em 2023** (estoque do RS em 31/12/2023):

| Fonte | Vínculos | Diferença com o portal |
|---|---|---|
| Portal RS (dee-5474) | 3.220.568 | – |
| PDET, com abandonados | 3.227.570 | **+7.002 (+0,22%)** |
| PDET, sem abandonados (padrão do projeto) | 3.198.145 | **−22.423 (−0,70%)** |

Por município × seção, 8.123 das 10.437 células são idênticas. A maior diferença está em Porto Alegre, seção O (Administração Pública): +9.591 no PDET. A explicação mais provável é o reprocessamento: o portal foi montado com a versão anterior da RAIS 2023, e o arquivo atual do PDET foi regerado em maio de 2026. Como nenhuma das duas regras (com ou sem abandonados) reproduz o portal, as duas séries **não devem ser misturadas**.

## Fase 3: exposição dos municípios à enchente

**O problema de desenho.** Se "atingido" fosse ter decreto, sobrariam 79 municípios de controle, com só 6,5% dos empregos CLT do RS e concentrados no extremo sul e na fronteira oeste. Antes da enchente, esse grupo já tinha uma sazonalidade diferente. Por isso a exposição é medida pela **intensidade**.

**Definição principal: % dos empregos formais dentro da mancha de inundação** (Ipea, Nota Técnica nº 01, a partir do eSocial de abril de 2024 e da mancha de inundação do INPE/ANA). Os grupos são calculados pelo próprio banco, em colunas geradas da `dim_municipio`:

| Grupo (`grupo_exposicao`) | Regra | Municípios | Empregos CLT 2023 | % do RS |
|---|---|---|---|---|
| alto | ≥ 10% dos empregos na mancha | 43 | 950.208 | 35,2% |
| baixo | > 0 e < 10% | 69 | 578.063 | 21,4% |
| sem exposição direta | 0%, ou sem decreto (não avaliado pelo Ipea) | 385 | 1.167.707 | 43,3% |

**Por que esta definição.** Comparamos três definições com o CAGED de jan/2022 a abr/2024: decreto, % da população na mancha e % dos empregos na mancha. Medimos a diferença de tendência do grupo mais atingido em relação ao controle, em pontos do índice de emprego CLT por ano, com efeitos fixos de município e de mês:

| Definição | Grupo mais atingido × controle | p |
|---|---|---|
| Decreto (calamidade × sem decreto) | +0,62 | 0,29 |
| % da população na mancha (≥ 5%) | +0,38 | 0,48 |
| **% dos empregos na mancha (≥ 10%)** | **−0,06** | **0,89** |

A definição pelos empregos mede a exposição no mesmo resultado que estudamos, tem as tendências pré-enchente mais parecidas e um grupo de controle grande.

**Testes de robustez previstos (Fase 4):** corte de 5% (`grupo_exposicao_corte5`: 56 / 56 / 385); intensidade contínua (`pct_vinc_mancha`); grupos pela população na mancha; grupos pelo decreto; sem Porto Alegre (cerca de 60% dos empregos do grupo alto); sem os 20 municípios da enchente de set/2023 (`calamidade_set2023`; 10 deles estão no grupo alto); controle só com os 79 sem decreto; e sem ponderação por emprego.

**Fontes e escolhas:**
- **Decreto de referência:** Decreto RS 57.626, de 21/05/2024, com 78 municípios em calamidade e 340 em emergência. **A lista federal (Portaria MIDR nº 1.802/2024) não pôde ser obtida automaticamente.** O registro do IBGE fica atrás de uma verificação anti-robô, e o texto não foi localizado no DOU.
- **Ipea:** a tabela vem de um PDF. A extração às vezes perde um dígito dos totais, então usamos só os **percentuais**, que vêm íntegros. Conferência: a soma dos empregos atingidos dá 334.571, contra 334,6 mil publicados.
- **Nomes e coordenadas:** vêm agora do IBGE, com um critério único para os 497 municípios: a **sede municipal** (Localidades 2022). As coordenadas do portal RS também eram sedes (mediana de 0,4 km da sede do IBGE), não centroides (mediana de 3,8 km). Isso corrigiu Pinto Bandeira e três nomes: Entre-Ijuís, Sant'Ana do Livramento e Vespasiano Corrêa.
- **Regiões geográficas imediatas e intermediárias do IBGE** (2017): substituem as mesorregiões, que estavam vazias.

## Estrutura

```
sql/            schema e consultas versionadas (001_, 002_, ...)
src/emprego_rs/ código Python reutilizável (configuração, conexão, cargas)
scripts/        comandos executáveis
tests/          testes (pytest)
notebooks/      análise
data/           dados baixados (fora do Git)
```

## Limitações conhecidas

- O **Novo CAGED** cobre só o emprego formal celetista (CLT). Ficam de fora servidores estatutários, informais, autônomos e MEIs sem empregados.
- O CAGED registra **fluxos** (admissões e desligamentos), não estoque. O estoque vem da RAIS, que é anual.
- As declarações entregues fora do prazo e as exclusões mudam os números de meses passados. A carga trata os arquivos FOR e EXC (Fase 2). Mas a série é revisada todo mês, e os meses mais recentes ainda vão mudar. Os números deste projeto correspondem à edição de setembro de 2026.
- Em casos raros, uma célula do CAGED tem valor negativo, por causa de exclusões repetidas nos arquivos do MTE (ver Fase 2). Análises célula a célula devem consultar `vw_qualidade_caged_negativos`.
- Os códigos de município da Receita Federal são diferentes dos do IBGE e precisam de uma tabela de conversão (Fase 5).
- **O estoque anual (RAIS) começa em 2023.** A série principal vem do PDET no formato novo, e 2022 existe só no formato antigo (ver Fase 2). Para 2022 há apenas a referência do portal RS, que não deve ser misturada com o PDET.
- **A RAIS inclui servidores estatutários** (414.771 vínculos no RS em 2023), e o CAGED não inclui. A RAIS do PDET separa o tipo de vínculo: as comparações com o CAGED usam só o grupo "tipo CLT".
- **A exposição pelo Ipea é um piso.** O Ipea não localizou o endereço de parte dos empregos, em alguns municípios pequenos mais de 60% (coluna `pct_vinc_nao_localizados`). Um município pode estar no grupo "baixo" ou "sem exposição direta" só porque os endereços não foram encontrados.
- **"Sem exposição direta" não quer dizer "não afetado".** Esse grupo inclui municípios com decreto que sofreram efeitos indiretos (estradas, cadeias de fornecimento), o que puxa a estimativa do efeito para zero. Por isso há o teste com controle só dos 79 sem decreto. Mesmo nesses 79, 20 têm alguma população dentro da mancha, no máximo 1,3%.
- **Enchente anterior no período de comparação:** 20 municípios estavam em calamidade em set/2023 (10 deles no grupo alto), dentro do período pré-enchente. Isso afeta o teste de tendências paralelas e é tratado como teste de robustez.
- *(lista atualizada a cada fase)*

## Próximos passos

- **Fase 4 – regressões em Python, resultados no PostgreSQL:** estimar o efeito (diferença em diferenças / event-study mensal) em Python, mas **gravar coeficientes, intervalos e séries em tabelas e views do PostgreSQL**, que o Power BI lê. Os testes de robustez da Fase 3 entram todos.
- **Antes da Fase 4 – subclasse 8630505:** aparece de forma consistente no CAGED (134 células, jun/2022 a set/2026) e na RAIS (78 vínculos em 2023). A API do IBGE lista a classe 86305 com as subclasses 01, 02, 03, 04, 06, 07 e 99. O buraco no 05 indica um **código extinto**, o mesmo caso das 24 subclasses antigas já tratadas. Plano:
  1. Procurar a descrição na CONCLA.
  2. Incluir 8630505 na `dim_cnae` com `vigente = false`, a hierarquia da classe 86305 (seção Q) e a descrição da CONCLA, ou "Subclasse extinta (descrição não localizada)" se ela não for encontrada.
  3. Mover as linhas dele de `qualidade_emprego_sem_subclasse` e `qualidade_estoque_rais_sem_subclasse` para as tabelas fato.
  4. Confirmar que a validação do CAGED continua em 57/57.
