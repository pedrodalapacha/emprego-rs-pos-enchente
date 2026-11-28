# Emprego no RS depois da enchente de 2024

> Projeto de portfólio em Python + SQL (PostgreSQL). **Em construção:** Fase 0 de 7.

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

## Como rodar (até a Fase 0)

Pré-requisitos: [Docker Desktop](https://www.docker.com/products/docker-desktop/) e [uv](https://docs.astral.sh/uv/).

```powershell
copy .env.example .env                       # depois edite a senha no .env
docker compose up -d                         # sobe o PostgreSQL 18
docker compose ps                            # espere STATUS "healthy"
uv sync                                      # cria o ambiente Python
uv run python scripts/aplicar_sql.py         # cria as tabelas
uv run python scripts/testar_conexao.py      # confere a conexão
uv run pytest                                # roda os testes
```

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
- *(lista atualizada a cada fase)*
