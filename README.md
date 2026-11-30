# Emprego no RS depois da enchente de 2024

> Projeto de portfólio em Python + SQL (PostgreSQL). **Em construção:** Fase 2 de 7.

## Pergunta

Qual foi o impacto da enchente de maio de 2024 no emprego formal do Rio Grande do Sul, por setor e por município? Quanto tempo cada setor levou para se recuperar? Houve uma onda de fechamento de empresas?

**Método principal:** diferença em diferenças. A análise compara os municípios atingidos com os não atingidos, antes e depois de maio de 2024, para separar o efeito da enchente do ciclo econômico nacional.

## Fontes de dados (planejadas)

| Fonte | Uso | Fase |
|---|---|---|
| RAIS agregada, portal dados.rs.gov.br | estoque anual de vínculos | 1 |
| Novo CAGED, microdados (MTE/PDET) | admissões e desligamentos mensais | 2 |
| Portaria MIDR nº 1.802/2024 + Nota Técnica IPEA | municípios atingidos e intensidade | 3 |
| Dados abertos do CNPJ (Receita Federal) | aberturas e baixas de empresas | 5 |
| CNAE 2.x (IBGE/CONCLA) | hierarquia de setores | 2 |

## Como rodar (até a Fase 2)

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
- **A RAIS do portal RS (dee-5474) só tem 2022 e 2023** (conferido em 27/11/2026). Por isso a comparação entre o saldo do CAGED e a variação do estoque da RAIS só é possível, por enquanto, para 2023.
- **A RAIS inclui servidores estatutários** (a seção O, Administração Pública, tem cerca de 472 mil vínculos em 2023), e o CAGED não inclui. Na validação da Fase 2, a comparação precisa levar isso em conta.
- **Coordenada errada na fonte:** Pinto Bandeira (4314548) vem no dee-5474 com latitude -54,45 e longitude -29,10, um ponto fora do RS. Trocar as duas também não resolve. A coordenada foi gravada como nula e será preenchida com a lista do IBGE na Fase 3.
- *(lista atualizada a cada fase)*

## Próximos passos

- **RAIS 2024 e 2025:** o Ministério do Trabalho já publicou a RAIS 2025. Na Fase 2, verificar no PDET se dá para obter o estoque de 2024 e 2025 por município e seção CNAE no RS, de preferência um arquivo agregado ou os microdados de estabelecimentos, que são menores, e informar o tamanho antes de baixar.
- **Pinto Bandeira:** preencher a coordenada com a lista oficial do IBGE (Fase 3).
