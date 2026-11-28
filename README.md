# Emprego no RS depois da enchente de 2024

> Projeto de portfólio em Python + SQL (PostgreSQL). **Em construção:** Fase 1 de 7.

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

## Como rodar (até a Fase 1)

Pré-requisitos: [Docker Desktop](https://www.docker.com/products/docker-desktop/) e [uv](https://docs.astral.sh/uv/).

```powershell
copy .env.example .env                       # depois edite a senha no .env
docker compose up -d                         # sobe o PostgreSQL 18
docker compose ps                            # espere STATUS "healthy"
uv sync                                      # cria o ambiente Python
uv run python scripts/aplicar_sql.py         # cria as tabelas
uv run python scripts/testar_conexao.py      # confere a conexão
uv run python scripts/carregar_rais.py       # Fase 1: baixa (~780 KB) e carrega a RAIS do portal RS
uv run pytest                                # roda os testes
```

## Fase 1: RAIS do portal RS (dee-5474)

- São 21 CSVs (um por seção CNAE, A a U) com os 497 municípios e os anos de **2022 e 2023**.
- Formato real: Latin-1, uma linha de lixo antes do cabeçalho, ponto de milhar nos números, vírgula decimal nas coordenadas e um ano por coluna (formato largo, convertido para longo).
- Carga: `COPY` para uma tabela temporária, seguido de `INSERT ... ON CONFLICT DO UPDATE`. Rodar duas vezes não duplica nada.
- Resultado: 20.874 linhas (497 × 21 × 2). Estoque no RS: **3.146.981 vínculos em 2022** e **3.220.568 em 2023** (+2,3%).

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
- As declarações entregues fora do prazo e as exclusões mudam os números de meses passados. A carga precisa tratar os arquivos FOR e EXC (Fase 2).
- Os códigos de município da Receita Federal são diferentes dos do IBGE e precisam de uma tabela de conversão (Fase 5).
- **A RAIS do portal RS (dee-5474) só tem 2022 e 2023** (conferido em 27/11/2026). Por isso a comparação entre o saldo do CAGED e a variação do estoque da RAIS só é possível, por enquanto, para 2023.
- **A RAIS inclui servidores estatutários** (a seção O, Administração Pública, tem cerca de 472 mil vínculos em 2023), e o CAGED não inclui. Na validação da Fase 2, a comparação precisa levar isso em conta.
- **Coordenada errada na fonte:** Pinto Bandeira (4314548) vem no dee-5474 com latitude -54,45 e longitude -29,10, um ponto fora do RS. Trocar as duas também não resolve. A coordenada foi gravada como nula e será preenchida com a lista do IBGE na Fase 3.
- *(lista atualizada a cada fase)*

## Próximos passos

- **RAIS 2024 e 2025:** o Ministério do Trabalho já publicou a RAIS 2025. Na Fase 2, verificar no PDET se dá para obter o estoque de 2024 e 2025 por município e seção CNAE no RS, de preferência um arquivo agregado ou os microdados de estabelecimentos, que são menores, e informar o tamanho antes de baixar.
- **Pinto Bandeira:** preencher a coordenada com a lista oficial do IBGE (Fase 3).
