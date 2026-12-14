# Emprego no RS depois da enchente de 2024

> Projeto de portfólio em Python + SQL (PostgreSQL) + Power BI. **Fases 0 a 4, 6 e o relatório Power BI concluídos**; a Fase 5 aguarda a resposta do pedido via LAI (prazo 21/12/2026).

## Conclusões

**Em uma frase:** a enchente de maio de 2024 causou um choque forte, mas curto, no emprego com carteira do RS. Nos municípios mais atingidos, a perda a mais durou dois meses; no fim de 2025, eles tinham crescido tanto quanto os demais. A exceção é alojamento e alimentação.

### O que os dados mostram

1. **O choque foi grande e imediato.** Em maio e junho de 2024, o RS perdeu **30,6 mil empregos com carteira** (−22,0 mil em maio, −8,6 mil em junho). Para esses meses, o normal seria ganhar 4,4 mil: ficou **35 mil abaixo do normal**. Em julho/2024, o saldo mensal já voltou a ficar acima do normal.
2. **A exposição se concentrou em poucos municípios.** Os **43 municípios mais atingidos** (10% ou mais dos empregos formais na área alagada, segundo o Ipea) têm **35% dos empregos com carteira do RS** (950 mil de 2,7 milhões); 55% deles em Porto Alegre.
3. **Nos mais atingidos, a perda a mais durou dois meses.** Em relação aos 385 municípios sem exposição direta, o emprego caiu **0,64 ponto a mais em maio e 0,83 em junho de 2024**, com intervalo de confiança que exclui o zero. A diferença some em **outubro/2024** e não volta.
4. **Na média, o efeito é pequeno e não significativo:** −0,40 ponto em mai–dez/2024 (p = 0,61), perto de zero em 2025 e 2026. O resultado se repete em 6 versões da análise, e uma **enchente falsa** em mai/2023 dá +0,06 (p = 0,92): o método não inventa efeito.
5. **No ano, a recuperação foi completa.** Na RAIS, o emprego com carteira cresceu **+4,3% nos mais atingidos e +4,2% nos sem exposição** de dez/2023 a dez/2025 (diferença de −0,6 p.p. em 2024 e +0,2 p.p. em 2025).
6. **A exceção setorial** (comparação descritiva, não causal). Nos mais atingidos, **alojamento e alimentação caiu 6,9 pontos e não voltou** ao nível de abr/2024 (−4,1 e 13 meses nos sem exposição). **Indústria e comércio caíram cerca de 5 vezes mais** que nos sem exposição e levaram 9 meses para voltar.

Os pontos são de um índice de emprego CLT (abr/2024 = 100), sempre em relação aos municípios sem exposição direta.

### O que os dados não permitem afirmar

- **Que o efeito foi zero.** Não dá para descartar perdas médias de até **2,8 pontos (≈ 27 mil empregos)** em mai–dez/2024. É o limite do intervalo de confiança, não uma estimativa.
- **Nada sobre o emprego informal:** CAGED e RAIS cobrem só o emprego com carteira.
- **Que o efeito real é do tamanho estimado.** O grupo de comparação também sentiu a enchente (estradas, logística) e a exposição do Ipea é um piso; as duas coisas puxam a estimativa para zero.
- **Causa por setor:** a comparação setorial é descritiva.

### Hipóteses em aberto

1. **O apoio federal segurou os empregos.** O Apoio Financeiro (MP 1.230/2024) pagou duas parcelas de R$ 1.412 a cerca de 100 mil trabalhadores em jul–ago/2024, com manutenção do vínculo por pelo menos quatro meses (TCU). O fim da perda a mais coincide com o período. O teste depende dos dados por município, pedidos ao MTE via LAI (resposta até 21/12/2026).
2. **A demora de alojamento e alimentação está em Porto Alegre.** Sem a capital, o setor volta para perto do nível anterior a partir de dez/2024; Porto Alegre sozinha ainda está em −5,1 pontos em set/2026.
3. **A reconstrução gerou contratação temporária.** Os CLT por prazo determinado subiram +25,6 mil em 2024 e caíram em 2025, mas o grupo de comparação também teve alta.

## Relatório Power BI

O relatório conta a história em 8 páginas, cada uma com a conclusão no título. Projeto em [`powerbi/`](powerbi/) (formato PBIP); desenho, fundos e scripts em [`powerbi/design/`](powerbi/design/).

| | |
|---|---|
| ![Visão geral](powerbi/design/previas/tela_00_visao_geral.png) | ![O choque](powerbi/design/previas/tela_01_choque.png) |
| ![Exposição](powerbi/design/previas/tela_02_exposicao.png) | ![Efeito](powerbi/design/previas/tela_03_efeito.png) |
| ![Setores](powerbi/design/previas/tela_04_setores.png) | ![Recuperação](powerbi/design/previas/tela_05_recuperacao.png) |
| ![Metodologia](powerbi/design/previas/tela_06_metodologia.png) | ![Conclusões](powerbi/design/previas/tela_07_conclusoes.png) |

As imagens são o desenho de referência de cada página; no Power BI, os gráficos são visuais interativos ligados ao modelo (dicas de ferramenta, filtro por região no mapa, navegação pelas abas).

## Arquitetura e ferramentas

![Arquitetura do projeto: fontes públicas, cargas em Python, PostgreSQL 18 em Docker e relatório em Power BI](docs/img/arquitetura.svg)

- **Fontes públicas:** microdados do MTE/PDET (Novo CAGED e RAIS), IBGE, Ipea e decretos do RS. A série oficial do MTE serve só para validar a carga.
- **Python 3.12 com uv:** download com retomada (py7zr), cargas com polars, fastexcel e pypdf, e gravação no banco com psycopg 3. A estimação usa numpy e scipy.
- **PostgreSQL 18 em Docker**, acessível só pelo próprio PC: as migrações `sql/001`–`016` criam os fatos, as views do esquema `relatorio` e o modelo em estrela que o Power BI importa.
- **Power BI Desktop** (formato PBIP) conecta com um usuário só de leitura. Todo cálculo fica no SQL e no Python.
- **pytest** testa o código e o banco. `scripts/atualizar_relatorio.py` valida o CAGED e refaz a estimação em um comando.

O diagrama foi gerado com [Archify](https://github.com/tt-a1i/archify) a partir de [`docs/img/arquitetura.archify.json`](docs/img/arquitetura.archify.json).

## Pergunta

Qual foi o impacto da enchente de maio de 2024 no emprego formal do Rio Grande do Sul, por setor e por município? Quanto tempo cada setor levou para se recuperar? Houve uma onda de fechamento de empresas?

**Método principal:** diferença em diferenças. A análise compara os municípios atingidos com os não atingidos, antes e depois de maio de 2024, para separar o efeito da enchente do ciclo econômico nacional.

## Fases do projeto

| Fase | Entrega | Situação |
|---|---|---|
| 0 | Estrutura do repositório e banco PostgreSQL 18 (Docker) | concluída |
| 1 | RAIS do portal RS (estoque 2022–2023, hoje só referência) | concluída |
| 2 | Novo CAGED mensal (validado contra o número oficial) e RAIS Vínculos do PDET 2023–2025 | concluída |
| 3 | Exposição de cada município à enchente (% dos empregos na mancha de inundação, Ipea) + nomes e sedes do IBGE | concluída |
| 4 | **Views analíticas no PostgreSQL, pensadas para alimentar o relatório:** índice de emprego, setores, atingidos × não atingidos, CLT × estatutários; estimação em Python com resultados no banco | concluída |
| 5 | Aberturas e baixas de empresas (dados abertos do CNPJ) | a fazer |
| 6 | Desempenho do banco (índices, `EXPLAIN ANALYZE`) | concluída |
| 7 | **Relatório em Power BI** (8 páginas, storytelling) + README final | concluída |

**Mudança de plano (30/11/2026):** a Fase 7 passou a ser um relatório em **Power BI**, no lugar do Streamlit. O Power BI lê diretamente as views analíticas do PostgreSQL. Por isso, **os cálculos ficam no SQL (Fase 4), não em DAX**: índices, taxas e comparações chegam prontos ao relatório, que só cuida da visualização. Assim, a mesma regra vale para quem consultar o banco por qualquer outra ferramenta, e cada número do relatório pode ser conferido com uma consulta SQL.

## Fontes de dados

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
| Malha municipal do RS, [geodata-br](https://github.com/tbrugz/geodata-br) (IBGE, licença CC0) | contorno dos municípios no mapa do relatório | 7 |

## Como rodar (até a Fase 4)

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
uv run python scripts/atualizar_relatorio.py # Fase 4: validação + estimação, na ordem (~6 min); rode depois de recarregar dados
uv run python scripts/criar_usuario_leitura.py  # Fase 4: usuário só de leitura do Power BI (senha no .env)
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
- **Resultado:** 1.468.619 células em `fato_emprego_mensal`. Saldo do RS no período: +290.494 empregos formais. Só em maio e junho de 2024: **−30.573**.
- **Setores sem código válido:** só `9999999` ("Não identificado", 8 células) vai para `qualidade_emprego_sem_subclasse`. Ele entra nos totais do estado (`vw_emprego_rs_mensal`), mas não nas análises por setor. Fica fora da `dim_cnae` porque a regra de hierarquia o colocaria na divisão 99 (Organismos Internacionais), um setor real.
- **Subclasse extinta 8630505:** aparece nos microdados (134 células do CAGED, de jun/2022 a set/2026, e 229 vínculos da RAIS em 2023–2025). Não está na API do IBGE nem no layout do CAGED, mas existe na **estrutura original da CNAE 2.0** (CONCLA, nov/2006) como "Atividade odontológica sem recursos para realização de procedimentos cirúrgicos". Depois ela foi unida à 8630504 "Atividade odontológica", e daí vem o buraco no 05 da classe 86305. Entra na `dim_cnae` com `vigente = false`, origem `CNAE20_ORIGINAL` (migração 007) e a hierarquia da classe 86305 (seção Q). A validação continua em 57/57.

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

Fica na tabela de qualidade só a subclasse 9999999 (2 vínculos). A 8630505, extinta, entra na `dim_cnae` (ver Fase 2, Novo CAGED).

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

## Fase 4: resultados e views do relatório

### Conclusões

Estas são as conclusões, na ordem em que devem ser lidas. Os números vêm da view `relatorio.vw_conclusoes`, que monta os textos a partir dos resultados.

1. **Choque estadual.** Em maio e junho de 2024, o RS fechou **30.573** empregos formais a mais do que abriu (saldo oficial do CAGED).
2. **Perda relativa adicional nos municípios mais expostos.** No grupo alto (10% ou mais dos empregos na mancha), o emprego CLT caiu **0,6 a 0,8 ponto a mais** do que no grupo sem exposição direta em maio e junho de 2024. O intervalo de 95% não inclui o zero. A diferença se dissipou até outubro de 2024 e não voltou a aparecer até setembro de 2026.
3. **Na média das janelas, o efeito é pequeno e não significativo:**
   - mai–dez/2024: −0,40 ponto (p = 0,61);
   - 2025: +0,02 ponto (p = 0,99);
   - jan–set/2026: +0,42 ponto (p = 0,74).
4. **Incerteza.** Os dados **não permitem descartar** perdas relativas de até cerca de **2,8 pontos (≈ 27 mil empregos)** entre maio e dezembro de 2024. Esse é o limite do intervalo de confiança, **não uma estimativa** do efeito.

O efeito é medido em pontos do índice de emprego CLT (abr/2024 = 100), sempre em relação ao grupo sem exposição direta.

**Estoque ajustado à RAIS (versão B).** O estoque reconstruído (A) tende a subestimar a perda do grupo alto em 2024: ele fica 0,60% acima da RAIS no grupo alto e 0,08% no controle. Por isso, a versão B, ajustada à RAIS de cada dezembro, aparece **lado a lado** com a principal na página 4. As duas **chegam às mesmas conclusões** em todas as janelas. Na B, as perdas de 2024 são um pouco maiores: −0,74 ponto em mai–dez/2024, com pior caso de −3,0 pontos.

**Especificações que não sustentam conclusões.** As versões com efeitos grandes **falham no teste de pré-tendências**: sem ponderação (−6,7 pontos), intensidade contínua, decreto e controle só com os 79 municípios sem decreto. Nelas, os grupos já evoluíam de forma diferente antes da enchente. A versão sem remover a sazonalidade de cada município também falha, por causa da diferença de sazonalidade entre os grupos. As demais versões passam e confirmam o resultado principal: corte de 5%, população na mancha, sem Porto Alegre, sem os municípios da enchente de set/2023 e estoque B.

**Grupo de exposição baixa: só descritivo.** Ele falha no teste de pré-tendências **inclusive no placebo** de maio/2023 (p = 0,041). A queda que aparece em 2025–2026 continua uma tendência anterior à enchente.

**Hipótese para a recuperação rápida.** Uma explicação compatível com o momento da recuperação é o **Apoio Financeiro** federal (MP 1.230/2024). Ele pagou duas parcelas de R$ 1.412, em julho e agosto de 2024, a trabalhadores de estabelecimentos na mancha de inundação. Exigia adesão do empregador e a manutenção dos vínculos por pelo menos quatro meses (dois de benefício e dois seguintes), segundo o TCU. Cerca de 100 mil trabalhadores receberam. **Não há dados por município para testar essa hipótese**, então ela não entra no modelo.

### Setores (página 3)

Cada seção é comparada com a **própria sazonalidade**, estimada antes da enchente com o crescimento médio removido. O gap é o índice observado menos o índice esperado só pela sazonalidade.

**Regra do episódio de queda:**
- o episódio começa no **primeiro mês com gap negativo entre mai/2024 e dez/2024**; sem gap negativo nessa janela, a seção fica como **"sem queda no choque"**, mesmo que caia depois;
- a **queda máxima** e o mês do mínimo são medidos **só dentro do episódio**, do início até a recuperação, ou até set/2026 se não houver recuperação;
- a **recuperação** é o primeiro mês com gap ≥ 0 por 3 meses seguidos, contado a partir de abr/2024 (mai/2024 = 1).

**Grupo alto × sem exposição direta** (`vw_setor_alto_vs_controle`). É uma **comparação descritiva, não causal**: a diferença entre os grupos não isola o efeito da enchente. Isso fica para a página 4. Os destaques:

| Seção | Grupo alto | Sem exposição direta |
|---|---|---|
| Alojamento e alimentação | −6,9 pontos, sem recuperação até set/2026 | −4,1 pontos, 13 meses |
| Indústria de transformação | −3,2 pontos, 9 meses | −0,6, 6 meses |
| Comércio | −2,4, 9 meses | −0,5, 5 meses |
| Transporte e armazenagem | −1,6, 10 meses | −0,1, 2 meses |

As seções com estoque abaixo de 1.000 em abr/2024 (B, U, T) vêm marcadas como amostra pequena.

**Pistas, não conclusões:**
- **Alojamento e alimentação sem Porto Alegre.** Sem a capital, o grupo alto cai −4,9 pontos (jun/2024) e volta para perto de zero a partir de dez/2024: gap de −0,1 a −1,0 até set/2026. Pela regra estrita (gap ≥ 0 por 3 meses) ainda conta como "não recuperado". Porto Alegre sozinha chega a −9,6 pontos (dez/2024) e continua em −5,1 em set/2026. A falta de recuperação do setor parece concentrada na capital.
- **Construção.** A recuperação rápida (3 meses) coincide com a alta dos CLT por prazo determinado na RAIS 2024: +18,9% no grupo alto (4.959 → 5.895), com destaque para obras de infraestrutura (+44%, 751 → 1.082). Esses contratos recuam em 2025 (606). Mas o controle também teve alta dos determinados (+15,6%). Os dados não separam a reconstrução de um movimento geral do setor.

### Método

- **Estoque CLT mensal por município e seção.** Âncora na RAIS tipo CLT de 31/12/2023, somada ao saldo acumulado do CAGED (`mv_estoque_clt_mensal`). A conferência com a RAIS de 2024 e 2025, que não entram na conta, dá +0,31% e +0,18% no RS.
- **Índice dessazonalizado.** Cada município tem o índice com abr/2024 = 100 e a **sua própria sazonalidade removida**. O perfil sazonal é fixo, estimado só de jan/2022 a abr/2024, com o mesmo método do gap sazonal da página 3. Sem esse ajuste, os grupos têm sazonalidades diferentes: o grupo alto é dominado pelos serviços de Porto Alegre. Isso fazia o teste de pré-tendências rejeitar mesmo sem tendência alguma.
- **Estudo de evento e diferença em diferenças.** Efeitos fixos de município e de mês, com peso pelo emprego de abr/2024. Os efeitos fixos de município são removidos pela média de cada município (Frisch-Waugh-Lovell).
- **Testes e intervalos:**
  - Com poucos municípios tratados, e Porto Alegre pesando muito, o erro-padrão agrupado analítico **rejeita demais**: num painel sintético sem efeito, o teste F dos 27 coeficientes pré rejeitou 80% das vezes a 5%.
  - Por isso, os **p-valores** vêm do bootstrap *wild cluster* restrito (pesos de Webb), que rejeitou 2% das vezes nesse mesmo teste.
  - Os **intervalos** vêm do bootstrap por município: 999 reamostragens, com todos os coeficientes de uma vez.
- **Placebo fora da amostra.** Uma enchente falsa em mai/2023, com a sazonalidade estimada só até abr/2023. No grupo alto, o "efeito" foi +0,06 ponto (p = 0,92), e o teste conjunto dos meses seguintes deu p = 0,38. O desenho não inventa efeito onde não houve enchente.
- **Testes do código.** Todo o método foi testado antes num painel sintético com efeito conhecido. A estimação recupera o efeito plantado, detecta uma pré-tendência plantada, e o bootstrap rápido dá o mesmo p-valor da versão direta.

### Páginas do relatório (Power BI) e de onde vêm os dados

| Página | Views / tabelas (esquema `relatorio`) |
|---|---|
| Visão geral, Exposição | `vw_mapa_municipios` (mapa por faixa de exposição), `vw_contexto_mensal` |
| O choque | `vw_saldo_mensal_rs` (mai e jun/2024 em destaque) |
| Efeito | **`vw_estudo_evento_principal`** (estudo de evento mensal com intervalo de confiança) |
| Setores | `vw_setor_alto_vs_controle`, `res_setor_recuperacao` (descritivas, não causais) |
| Recuperação | `vw_rais_tipo_vinculo` (índice 2023 = 100, tipo CLT) |
| Metodologia | `vw_pretendencias_resumo`, `res_placebo`, `tb_validacao_caged` |
| Conclusões | `vw_conclusoes` |

O Power BI conecta com o usuário `powerbi_leitor`. Ele só tem leitura no esquema `relatorio`; a senha fica no `.env`.

O Power BI importa uma **camada em estrela** criada pela migração 014: dimensões `d_`, fatos `f_` e textos `t_`, montadas sobre as views acima. O passo a passo da conexão, as tabelas, os relacionamentos, as colunas a ocultar, as medidas DAX mínimas e o plano das 6 páginas estão em [`docs/powerbi_modelo.md`](docs/powerbi_modelo.md). O projeto do Power BI (formato PBIP) fica em [`powerbi/`](powerbi/).

## Fase 5 (planejada): fontes candidatas sobre apoio a empresas e dano

O Apoio Financeiro (MP 1.230/2024) não tem dados públicos por município; o pedido via Lei de Acesso à Informação segue como único caminho para o dado exato. Ele foi **enviado ao MTE em 30/11/2026 pelo Informa.BR** (https://informabr.cgu.gov.br), com o **protocolo 19955.056812/2026-04** e **prazo de resposta até 21/12/2026**. O texto enviado está em `docs/pedido_lai_apoio_financeiro.md`. Para testar o **apoio a empresas** como mecanismo alternativo da recuperação rápida, e ter outra medida de **intensidade do dano**, estas são as fontes possíveis.

O levantamento foi feito em 30/11/2026, **sem carregar nada**: só catálogos, cabeçalhos e pequenos trechos lidos por requisições de intervalo (HTTP `Range`).

| Fonte | Formato e acesso | Granularidade | Período | Tamanho | Liga com nossas tabelas? |
|---|---|---|---|---|---|
| **BNDES: operações indiretas automáticas** (dadosabertos.bndes.gov.br) | CSV com `;`, Windows-1252; atualizado em 11/11/2026 | Uma linha por operação: **código IBGE do município (7 dígitos)**, data, valor, produto, **instrumento "BNDES EMERGENCIAL – RIO GRANDE DO SUL"**, setor CNAE, porte; nome do cliente e **CNPJ parcialmente mascarado** | 2002 a set/2026, **ordenado por data** | 1,21 GB (dá para baixar só o trecho de mai/2024 a 2025) | **Sim, direto pelo código IBGE.** CNPJ só por aproximação. **Melhor candidata.** |
| BNDES: operações não automáticas (mesmo portal) | CSV | Operações diretas, por cliente | idem | 20 MB | A conferir (dicionário de dados disponível) |
| **Auxílio Reconstrução** (Portal da Transparência / CGU) | ZIP com um CSV; um único arquivo consolidado de 10/07/2025 | Uma linha **por família beneficiária**: mês, **código SIAFI do município** (não é o IBGE), nº de pessoas, valor (R$ 5.100) e dados pessoais | mai/2024 em diante | 7,6 MB zipado, 48 MB aberto | **Sim, agregando por município e mês.** Precisa da tabela SIAFI → IBGE ou do casamento por nome. Os dados pessoais nunca seriam guardados. Medida alternativa de dano às famílias. |
| Pronampe Gaúcho (transparencia.rs.gov.br, Calamidade Pública 2024) | **Painel de Power BI embutido, sem arquivo para baixar**; ausente em dados.rs.gov.br | Lista de empresas (colunas não verificadas) | jul–dez/2024 (encerrado) | Meta de ~14 mil empresas, R$ 250 milhões em crédito | Só por pedido de acesso à informação (SEFAZ/CAGE ou Banrisul). Com CNPJ, ligaria pela base do CNPJ (Fase 5). |
| MEI RS Calamidades (mesmo portal) | Painel de Power BI embutido, sem arquivo | Beneficiários MEI, que são pessoas físicas (LGPD) | 2024–2025 | 31.261 MEIs em 95 municípios, R$ 92 milhões | Só agregado por município, via pedido de acesso à informação |
| "Brasil Unido pelo RS" (Portal da Transparência, ações RS) | Páginas bloqueadas por CAPTCHA para acesso automático; **não verificado** | Os créditos extraordinários para o RS usam o localizador "No Estado do Rio Grande do Sul", ou seja, nível estadual | 2024–2025 | — | Não há indício de quebra por município do Apoio Financeiro. Conferir manualmente no navegador. |

**Ordem sugerida:**
1. **BNDES Emergencial RS** por município e mês. É aberto, tem código IBGE e é recortável sem baixar o arquivo todo.
2. **Auxílio Reconstrução** agregado por município, como intensidade do dano às famílias, para comparar com a medida do Ipea.
3. Pronampe Gaúcho e MEI RS Calamidades, só se os pedidos de acesso à informação forem atendidos.

**Ressalva: o crédito não é aleatório.** As empresas escolhem pedir o crédito e os bancos escolhem aprovar, então quem recebe já difere de quem não recebe: em dano, porte, setor e saúde financeira. Por isso, a relação entre o crédito do BNDES (ou do Pronampe) e a recuperação do emprego por município será **descritiva, não causal**. Ela mostra onde o apoio chegou e como esses municípios evoluíram, mas não quanto do emprego o apoio preservou.

**Relatório do TCU (TC 008.813/2024-8, acompanhamento dos impactos no RS, sessão de 13/8/2025).** Foi lido em busca de dados do Apoio Financeiro por município ou região, e **não tem essa quebra**. As tabelas são por medida provisória, ação orçamentária e modalidade de aplicação, então ele não serve como fonte parcial por município. O relatório confirma detalhes úteis do programa:
- **ação orçamentária 00WI**, "Apoio Financeiro a Trabalhadores e Pescadores Artesanais Residentes em Áreas em Situação de Calamidade Pública no Rio Grande do Sul";
- impacto estimado de cerca de **R$ 1,2 bilhão**;
- pagamento pela Caixa em **8/7 e 5/8/2024**;
- contrapartida de **manter o empregado por pelo menos quatro meses** (os dois do benefício e os dois seguintes).

O código 00WI ajuda a localizar a despesa no Portal da Transparência, mas lá ela aparece em nível estadual.

## Fase 6: desempenho do banco

Medimos as 8 consultas mais pesadas do projeto: 6 views que o Power BI importa e 2 consultas do `atualizar_relatorio.py`. **Dois índices pequenos trouxeram ganho e ficaram; os outros nove testados saíram.**

| Consulta | Antes | Depois | Variação | O que mudou no plano |
|---|---|---|---|---|
| `t_resumo_qualidade` | 1.613 ms | 1.351 ms | **−16%** | Seq Scan no CAGED → Index Scan; 2 Seq Scans no estoque mensal → Index Only Scan |
| `f_conferencia_estoque` | 345 ms | 277 ms | **−20%** | Parallel Seq Scan no estoque mensal → Index Only Scan |
| Atualização do estoque mensal (`REFRESH`) | 4.509 ms | 4.212 ms | −7% (ruído) | nada |
| `f_rais_did_anual` | 463 ms | 420 ms | −9% (ruído) | nada |
| `f_rais_vinculos` | 251 ms | 248 ms | −1% (ruído) | nada |
| `f_contexto_mensal` | 247 ms | 253 ms | +2% (ruído) | nada |
| Estoque por setor e grupo (estimação) | 207 ms | 205 ms | −1% (ruído) | nada |
| `f_saldo_rs` | 180 ms | 178 ms | −1% (ruído) | nada |

As seis últimas não usam os índices novos e servem de controle: mostram que diferenças de até 9% são só oscilação da máquina. As duas primeiras melhoraram em todas as 4 rodadas.

**Os índices** (migração `sql/016`) são parciais, ou seja, guardam só as linhas que a consulta procura:

| Índice | O que faz | Espaço (`pg_relation_size`) |
|---|---|---|
| `ix_fato_emprego_mensal_negativos` | Acha as 2 células negativas do CAGED sem ler 1,47 milhão de linhas (essa etapa cai de ~158 ms para menos de 1 ms) | 16 kB |
| `ix_mv_estoque_clt_mensal_dezembro` | Guarda só os meses de dezembro do estoque mensal (7% das linhas), usados na conferência com a RAIS | 960 kB |

**Por que tão poucos.** Quase todas as consultas somam a tabela inteira, e nesse caso ler tudo em sequência já é o melhor plano. Índice só ajuda quem busca uma fração pequena das linhas. Testados e descartados:
- **CAGED:** município + competência (10 MB; o plano usa o índice, mas o `REFRESH` não fica mais rápido), subclasse e duas versões de cobertura (44 e 69 MB).
- **RAIS:** subclasse e cobertura.
- **Estoque mensal:** município + seção, cobertura por competência e estoque negativo.

**View materializada:** não compensa. As consultas do Power BI levam menos de 1,5 s e só rodam na importação; mais uma cópia dos dados teria de ser atualizada a cada carga.

**O que ainda pesa, e não se resolve com índice:**
- No `REFRESH`, mais da metade do tempo é compilação JIT do PostgreSQL, não leitura. Num teste exploratório com `jit = off`, caiu de ~4,1 s para ~3,4 s.
- Em `t_resumo_qualidade`, contar as células município × seção ordena 18 MB em disco (~0,5 s). Trocar o `count(DISTINCT (...))` por um `SELECT DISTINCT` em subconsulta dá o mesmo número em ~0,1 s.

**Os números não mudaram:** a contagem de linhas e o hash do conteúdo das 52 views e da view materializada são idênticos com e sem os índices.

**Como reproduzir:**

```powershell
uv run python scripts/aplicar_sql.py              # cria os índices (migração 016)
uv run python scripts/medir_desempenho.py         # mede sem e com os índices (~5 min)
uv run python scripts/medir_desempenho.py comparar  # mostra de novo a última tabela
```

O script roda `VACUUM ANALYZE` e depois `EXPLAIN (ANALYZE, BUFFERS)` em 4 rodadas. Em cada uma, a consulta roda 5 vezes sem os índices e 5 vezes com eles; a primeira de cada 5 é descartada (cache frio) e o tempo é a mediana das 16 restantes. "Sem os índices" é um `DROP INDEX` numa transação desfeita. Alternar os dois lados foi necessário: medindo tudo "antes" e depois tudo "depois", a oscilação da máquina chegava a 34%. Os planos estão em [`docs/desempenho/`](docs/desempenho/). Os tempos são de um notebook com 16 GB e com outros programas abertos; em outra máquina, compare a variação, não os milissegundos.

## Estrutura

```
sql/            migrações versionadas (001_ a 016_); o esquema "relatorio" começa na 008
src/emprego_rs/ código Python reutilizável (configuração, conexão, cargas, estimação)
scripts/        comandos executáveis (cargas, validação, estimação, atualizar_relatorio.py)
tests/          testes (pytest), incluindo a estimação em painel sintético com efeito conhecido
docs/           documentos de apoio (guia do modelo do Power BI, pedido via Lei de Acesso à Informação)
  desempenho/   planos e tempos da Fase 6, antes e depois dos índices
powerbi/        projeto do relatório em Power BI (formato PBIP, sem dados nem senha)
  design/       fundos das páginas, tema, mapa (TopoJSON), prévias e scripts que geram o desenho
notebooks/      análise
data/           dados baixados (fora do Git)
```

O **dicionário de dados** do relatório está no próprio banco: `SELECT * FROM relatorio.vw_dicionario`. Ele lista cada view e tabela, as colunas, os tipos e as descrições.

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
- **Enchente anterior no período de comparação:** 20 municípios estavam em calamidade em set/2023 (10 deles no grupo alto), dentro do período pré-enchente. Isso afeta o teste de tendências paralelas e é tratado como teste de robustez. No placebo de mai/2023, o resultado do grupo alto não muda sem esses municípios.
- **Poucos municípios tratados e um peso dominante.** Porto Alegre responde por cerca de 60% do emprego do grupo alto. Os intervalos são largos, e por isso o relatório apresenta o pior caso como incerteza, não como estimativa.
- **Estatutários e o ciclo eleitoral (página 5).** No grupo sem exposição direta, os estatutários caem 3,1% em 2024 e sobem 5,6% em 2025, com as eleições municipais de out/2024 e os novos mandatos em 2025. A diferença em diferenças anual dos estatutários (3 pontos no tempo) é frágil e só descritiva.
- **O CAGED mede o vínculo formal, não o trabalho efetivo.** Programas que mantêm o vínculo, como o Apoio Financeiro, podem segurar o estoque CLT mesmo com a atividade parada. Sem dados por município, isso não pôde ser separado do efeito da enchente.
- *(lista atualizada a cada fase)*

## Próximos passos

- **Fase 5 – empresas:** aberturas e baixas de empresas a partir dos dados abertos do CNPJ, com a tabela de conversão dos códigos de município da Receita Federal para o IBGE.
- **Fase 7 – Power BI:** concluída (8 páginas no estilo storytelling; telas na seção "Relatório Power BI"). Possível extra: exportar o relatório em PDF para quem não tem o Power BI Desktop.
- **Apoio Financeiro por município:** pedido via Lei de Acesso à Informação ao MTE, enviado em 30/11/2026 pelo Informa.BR (protocolo 19955.056812/2026-04, prazo até 21/12/2026; texto em `docs/pedido_lai_apoio_financeiro.md`). Se a resposta trouxer os dados, a hipótese da recuperação poderá ser testada.

## Licença

Código sob licença [MIT](LICENSE). Os dados são públicos e pertencem às fontes citadas (MTE, IBGE, Ipea, Governo do RS).
