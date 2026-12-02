# Relatório em Power BI (formato PBIP)

O relatório da Fase 7 fica aqui no formato **PBIP** (Power BI Project): o relatório e o modelo são pastas de **arquivos de texto**, que o Git versiona e compara.

## Páginas

| Página | Conclusão |
|---|---|
| Visão geral | A enchente derrubou o emprego no estado inteiro; nos mais atingidos, a perda a mais durou dois meses. |
| O choque | Em mai–jun/2024, o RS perdeu 30,6 mil empregos com carteira (o normal seria ganhar 4,4 mil). |
| Exposição | Um em cada três empregos com carteira estava nos 43 municípios mais atingidos. |
| Efeito | Nos mais atingidos, a perda a mais durou dois meses (mai e jun/2024). |
| Setores | Alojamento e alimentação ainda não se recuperou. |
| Recuperação | No fim de 2025, os mais atingidos tinham crescido tanto quanto os demais. |
| Metodologia | Mudar o jeito de medir não muda a conclusão, e uma enchente falsa não produz efeito. |
| Conclusões | Três números e duas perguntas em aberto. |

O desenho (fundos, tema, mapa e scripts) e a receita de cada visual estão em [`design/`](design/).

## Como abrir

1. Suba o banco e carregue os dados (ver o README da raiz, "Como rodar").
2. Abra `Power_Bi_Emprego_Rs-Enchente.pbip` no Power BI Desktop.
3. Na primeira vez, o Power BI pede a credencial do PostgreSQL (`127.0.0.1:5432`, banco `emprego_rs`): use o usuário `powerbi_leitor`, com a senha do seu `.env`.
4. **Página Inicial → Atualizar.**

O Mapa de formas precisa estar ativo: **Arquivo → Opções → Recursos de visualização → Visual de mapa de formas**.

## O que vai para o Git

```
powerbi/
  Power_Bi_Emprego_Rs-Enchente.pbip            vai para o Git
  Power_Bi_Emprego_Rs-Enchente.Report/         vai para o Git (páginas, visuais, fundos, tema e mapa)
  Power_Bi_Emprego_Rs-Enchente.SemanticModel/  vai para o Git (tabelas, relacionamentos e medidas, em TMDL)
    .pbi/cache.abf                             FICA FORA (dados importados)
    .pbi/localSettings.json                    FICA FORA (configuração da máquina)
  design/                                      vai para o Git
```

**A senha do banco não é gravada** nos arquivos do projeto: o Power BI guarda as credenciais no perfil do Windows.

## Atualizar os dados

1. Na raiz do projeto: `uv run python scripts/atualizar_relatorio.py`.
2. No Power BI Desktop: **Página Inicial → Atualizar**.
