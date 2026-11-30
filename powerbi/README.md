# Relatório em Power BI (formato PBIP)

Esta pasta guarda o relatório da Fase 7 no formato **PBIP** (Power BI Project): o relatório e o modelo
ficam em pastas de **arquivos de texto**, que o Git consegue versionar e comparar.

O guia completo do modelo está em [`docs/powerbi_modelo.md`](../docs/powerbi_modelo.md): como conectar,
as tabelas a importar, os relacionamentos, as medidas e as páginas.

## Como salvar aqui

1. No Power BI Desktop: **Arquivo → Opções e configurações → Opções → Recursos de visualização**.
   Se aparecerem, marque "Salvar como projeto do Power BI (.pbip)" e "Armazenar o modelo semântico
   usando o formato TMDL". Em versões recentes, os dois já vêm ativos.
2. Monte o modelo seguindo o guia.
3. **Arquivo → Salvar como**, tipo **Projeto do Power BI (\*.pbip)**, nesta pasta. O projeto está salvo como
   `Power_Bi_Emprego_Rs-Enchente.pbip`: para abrir o relatório, abra esse arquivo.

O Power BI cria a estrutura abaixo:

```
powerbi/
  Power_Bi_Emprego_Rs-Enchente.pbip            vai para o Git
  Power_Bi_Emprego_Rs-Enchente.Report/         vai para o Git (páginas e visuais)
  Power_Bi_Emprego_Rs-Enchente.SemanticModel/  vai para o Git (tabelas, relacionamentos e medidas, em TMDL)
    .pbi/editorSettings.json                   vai para o Git (opções do editor, sem dados)
    .pbi/cache.abf                             FICA FORA (dados importados)
    .pbi/localSettings.json                    FICA FORA (configuração da máquina)
```

O `.gitignore` desta pasta já cuida do que fica de fora. **A senha do banco não é gravada** nos
arquivos do projeto: o Power BI guarda as credenciais no perfil do Windows, não no PBIP.

## Atualizar os dados

1. No terminal, na raiz do projeto: `uv run python scripts/atualizar_relatorio.py`.
2. No Power BI Desktop: **Página Inicial → Atualizar**.
