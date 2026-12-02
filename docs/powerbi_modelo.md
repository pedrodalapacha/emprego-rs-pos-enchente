# Modelo do relatório em Power BI

> **Aviso (02/12/2026):** este guia registra o **plano inicial** do modelo e das páginas (6 páginas, com "Contexto" e "CLT × estatutários"). O modelo em estrela, as tabelas e as medidas continuam válidos. As **páginas finais** são 8 (Visão geral, O choque, Exposição, Efeito, Setores, Recuperação, Metodologia e Conclusões) e estão descritas em [`powerbi/design/README.md`](../powerbi/design/README.md).

Guia para montar o relatório da Fase 7 a partir do esquema `relatorio` do PostgreSQL (migração 014).

**Princípio:** todo cálculo de negócio já vem pronto do SQL e do Python: índices, taxas, coeficientes, intervalos, pior caso e textos. No Power BI só entram **agregações simples** (somar, pegar o valor de uma linha) e a visualização.

---

## 1. Conexão (passo a passo)

1. Suba o banco: `docker compose up -d`, na raiz do projeto.
2. Power BI Desktop: **Página Inicial → Obter dados → Mais… → Banco de dados PostgreSQL → Conectar**.
3. **Servidor:** `127.0.0.1:5432`. **Banco de dados:** `emprego_rs`. **Modo de Conectividade de Dados:** **Importar**. Clique em OK.
4. Credenciais: aba **Banco de dados**.
   - **Nome de usuário:** `powerbi_leitor`.
   - **Senha:** está no arquivo **`.env`** da raiz do projeto, na linha **`POWERBI_PASSWORD=`**. Copie só o que vem depois do `=`.
   - O `.env` não vai para o Git. Se a linha não existir, rode `uv run python scripts/criar_usuario_leitura.py`, que gera a senha e grava a linha.
5. **Criptografia:** o PostgreSQL local não usa SSL. Se aparecer a mensagem de que não foi possível conectar com criptografia, clique em **OK** para conectar sem criptografar. Isso é seguro aqui, porque o banco só aceita conexões do próprio PC (`127.0.0.1`).
6. No **Navegador**, abra o esquema `relatorio` e marque **só** as views das seções 2.1 a 2.3 (prefixos `d_`, `f_`, `t_`). Clique em **Carregar**.

O usuário `powerbi_leitor` só tem permissão de **leitura** no esquema `relatorio`. Ele não vê as tabelas de carga nem consegue alterar nada.

**Antes de montar o modelo**, em **Arquivo → Opções → Arquivo atual → Carregamento de dados**:
- desmarque **"Detectar automaticamente novas relações"**: os relacionamentos da seção 3 são criados à mão;
- desmarque **"Data/hora automática"**: o calendário é o `d_calendario`.

Em **Configurações regionais**, use **Português (Brasil)**.

---

## 2. Tabelas a importar

### 2.1 Dimensões (`d_`)

| Tabela | Chave | Uso |
|---|---|---|
| `d_calendario` | `competencia` | Meses de jan/2022 até o último mês do CAGED. Os dados anuais da RAIS usam o mês de **dezembro** |
| `d_municipio` | `cod_municipio` | Os 497 municípios (sem "Ignorado (RS)"), com sede, região e exposição |
| `d_grupo_exposicao` | `grupo_exposicao` | Grupo do município pela **definição principal** (≥ 10%), mais a linha "Todos" |
| `d_grupo_estimacao` | `chave_grupo_estimacao` | **Grupo tratado de cada especificação**, com rótulo próprio |
| `d_especificacao` | `especificacao` | Versões do modelo (principal, ajustada à RAIS e testes de robustez) |
| `d_secao` | `secao` | Seções da CNAE (A–U), com rótulo curto |
| `d_categoria_vinculo` | `categoria` | Tipo CLT, estatutários, outros públicos, demais |

### 2.2 Fatos (`f_`)

| Página | Tabelas |
|---|---|
| 1. Contexto | `f_contexto_mensal`, `f_rais_vinculos` |
| 2. Choque | `f_saldo_rs`, `f_saldo_grupo` |
| 3. Setores | `f_setor_mensal`, `f_setor_recuperacao`, `f_setor_alto_vs_controle`, `f_setor_gap_comparacao` |
| 4. Atingidos × sem exposição | `f_estudo_evento`, `f_did`, `f_did_principal_vs_ajustado`, `f_pretendencias` |
| 5. CLT × estatutários | `f_rais_tipo_vinculo`, `f_rais_did_anual` |
| 6. Metodologia e qualidade | `f_placebo`, `f_placebo_evento`, `f_validacao_caged`, `f_conferencia_estoque` |

### 2.3 Textos e referência (`t_`, sem relacionamentos)

`t_conclusoes`, `t_resumo_qualidade`, `t_fontes`, `t_execucao`.

Não importe as views `vw_*` nem as tabelas `res_*`/`tb_*`: elas são a base da camada `d_`/`f_`/`t_`.

---

## 3. Relacionamentos

Todos são **muitos para um (`*:1`)**, com a dimensão do lado "1" e **direção de filtro única**, da dimensão para o fato. Nenhum é bidirecional.

| De (dimensão, lado 1) | Para (lado *) | Coluna |
|---|---|---|
| `d_calendario` | `f_contexto_mensal`, `f_rais_vinculos`, `f_saldo_rs`, `f_saldo_grupo`, `f_setor_mensal`, `f_setor_gap_comparacao`, `f_estudo_evento`, `f_placebo_evento`, `f_rais_tipo_vinculo`, `f_rais_did_anual`, `f_validacao_caged`, `f_conferencia_estoque` | `competencia` |
| `d_municipio` | `f_rais_vinculos` | `cod_municipio` |
| `d_grupo_exposicao` | `d_municipio` | `grupo_exposicao` (floco: grupo → município → fatos por município) |
| `d_grupo_exposicao` | `f_saldo_grupo`, `f_setor_mensal`, `f_setor_recuperacao`, `f_rais_tipo_vinculo`, `f_rais_did_anual` | `grupo_exposicao` |
| `d_secao` | `f_rais_vinculos`, `f_setor_mensal`, `f_setor_recuperacao`, `f_setor_alto_vs_controle`, `f_setor_gap_comparacao` | `secao` |
| `d_categoria_vinculo` | `f_rais_vinculos`, `f_rais_tipo_vinculo`, `f_rais_did_anual` | `categoria` |
| `d_especificacao` | `f_setor_mensal`, `f_setor_recuperacao`, `f_setor_alto_vs_controle`, `f_setor_gap_comparacao`, `f_estudo_evento`, `f_did`, `f_pretendencias`, `f_placebo`, `f_placebo_evento` | `especificacao` |
| `d_grupo_estimacao` | `f_estudo_evento`, `f_did`, `f_did_principal_vs_ajustado`, `f_pretendencias`, `f_placebo`, `f_placebo_evento` | `chave_grupo_estimacao` |

**Não crie relacionamento entre `d_grupo_estimacao` e `d_especificacao`.** As duas filtram os fatos diretamente. Uma ligação entre elas criaria dois caminhos de filtro e o Power BI acusaria ambiguidade.

**Importante:** cada chave usada num fato existe na dimensão. Isso é testado no banco (`tests/test_relatorio_modelo.py`), então não devem aparecer linhas "(Em branco)".

### Qual dimensão de grupo cada fato usa

Há **duas** dimensões de grupo de propósito. Com uma só, "Alto" significaria ≥ 10% num visual e ≥ 5% em outro, na mesma página, sem o leitor perceber.

| Dimensão | Significado | Fatos |
|---|---|---|
| **`d_grupo_exposicao`** | Classificação do **município** pela definição principal: alto ≥ 10% dos empregos na mancha, baixo, sem exposição direta, e "Todos" | `d_municipio` (e, por ele, `f_rais_vinculos`), `f_saldo_grupo`, `f_setor_mensal`, `f_setor_recuperacao`, `f_rais_tipo_vinculo`, `f_rais_did_anual` |
| **`d_grupo_estimacao`** | **Grupo tratado de uma especificação**. O rótulo muda com a especificação: na principal, "Alto (≥ 10% dos empregos na mancha)"; no corte de 5%, "Alto (≥ 5% dos empregos na mancha)"; na população, "Alto (≥ 5% da população na mancha)"; no decreto, "Calamidade"; na intensidade, "+10 p.p." | `f_estudo_evento`, `f_did`, `f_did_principal_vs_ajustado`, `f_pretendencias`, `f_placebo`, `f_placebo_evento` (sempre junto com `d_especificacao`) |

`f_setor_alto_vs_controle` e `f_setor_gap_comparacao` já comparam alto × sem exposição direta nas colunas, então não usam dimensão de grupo.

---

## 4. Colunas a ocultar e ordenação

**Ocultar** (Modo de exibição de modelo → clique direito → Ocultar na exibição de relatório):
- nos **fatos**, todas as chaves: `competencia`, `cod_municipio`, `secao`, `categoria`, `grupo_exposicao`, `especificacao`, `chave_grupo_estimacao`, `ordem_janela`. Os visuais usam as colunas das dimensões;
- `f_estudo_evento[ic95_inf_analitico]` e `[ic95_sup_analitico]`: ficam só para comparação, o relatório usa os `_boot`;
- nas **dimensões**, as colunas `ordem` e `ordem_periodo`, e `d_grupo_estimacao[especificacao]` e `[grupo]`, que são códigos.

**Classificar por coluna** (selecione a coluna → Ferramentas de coluna → Classificar por coluna):

| Coluna | Classificar por |
|---|---|
| `d_calendario[rotulo_mes]` | `d_calendario[ordem]` |
| `d_calendario[periodo]` | `d_calendario[ordem_periodo]` |
| `d_grupo_exposicao[rotulo]` e `[rotulo_curto]` | `d_grupo_exposicao[ordem]` |
| `d_grupo_estimacao[rotulo]` e `[rotulo_curto]` | `d_grupo_estimacao[ordem]` |
| `d_especificacao[rotulo_curto]` | `d_especificacao[ordem]` |
| `d_secao[rotulo_curto]` e `[desc_secao]` | `d_secao[ordem]` |
| `d_categoria_vinculo[rotulo]` | `d_categoria_vinculo[ordem]` |
| `f_did[janela]`, `f_did_principal_vs_ajustado[janela]` | `ordem_janela` da mesma tabela |

**Categoria de dados:** `d_municipio[latitude]` → Latitude; `d_municipio[longitude]` → Longitude; `d_municipio[nome]` → Cidade.

---

## 5. Medidas DAX mínimas

Só agregações simples. Use **`SUM`** para quantidades que se somam (vínculos, saldo, empregos). Use **`SELECTEDVALUE`** para valores já calculados no SQL (taxas, índices, coeficientes, intervalos): ele devolve o valor quando há uma única linha no contexto e fica **em branco** quando há várias. Assim o Power BI nunca soma taxas ou coeficientes por engano.

Crie uma tabela de medidas (Página Inicial → Inserir dados → tabela vazia `_Medidas`) e coloque nela:

```DAX
-- Página 1
Estoque CLT            = SUM ( f_contexto_mensal[estoque_clt] )
Variação 12 meses (%)  = SELECTEDVALUE ( f_contexto_mensal[var_12m_pct] )
Vínculos RAIS          = SUM ( f_rais_vinculos[vinculos] )
Vínculos abandonados   = SUM ( f_rais_vinculos[vinculos_abandonados] )

-- Página 2
Saldo                  = SUM ( f_saldo_rs[saldo] )
Saldo esperado         = SUM ( f_saldo_rs[saldo_esperado] )
Desvio acumulado       = SELECTEDVALUE ( f_saldo_rs[desvio_acumulado] )
Taxa de saldo (%)      = SELECTEDVALUE ( f_saldo_grupo[taxa_saldo_pct] )
Taxa de admissão (%)   = SELECTEDVALUE ( f_saldo_grupo[taxa_adm_pct] )
Taxa de desligamento (%) = SELECTEDVALUE ( f_saldo_grupo[taxa_desl_pct] )

-- Página 3
Gap sazonal (pontos)   = SELECTEDVALUE ( f_setor_mensal[gap_sazonal] )
Queda máxima (pontos)  = SELECTEDVALUE ( f_setor_recuperacao[queda_max_pts] )
Meses até recuperar    = SELECTEDVALUE ( f_setor_recuperacao[meses_ate_recuperar] )

-- Página 4
Coeficiente (pontos)   = SELECTEDVALUE ( f_estudo_evento[coef] )
IC 95% inferior        = SELECTEDVALUE ( f_estudo_evento[ic95_inf_boot] )
IC 95% superior        = SELECTEDVALUE ( f_estudo_evento[ic95_sup_boot] )
Efeito na janela (pontos) = SELECTEDVALUE ( f_did[coef] )
p-valor (WCR)          = SELECTEDVALUE ( f_did[p_valor_wcr] )
Pior caso (pontos)     = SELECTEDVALUE ( f_did[pior_caso_pts] )
Pior caso (empregos)   = SELECTEDVALUE ( f_did[pior_caso_empregos] )

-- Página 5
Índice (2023 = 100)    = SELECTEDVALUE ( f_rais_tipo_vinculo[indice_2023] )
Diferença (p.p.)       = SELECTEDVALUE ( f_rais_did_anual[diferenca_pp] )
```

Formatos: pontos e taxas com 1 ou 2 casas decimais; empregos e vínculos com separador de milhar e sem casas.

---

## 6. Páginas e visuais sugeridos

Nas páginas 3, 4 e 6, deixe um **filtro de página** em `d_especificacao[principal] = Verdadeiro`, ou use uma segmentação de especificação começando na principal.

### Página 1. Contexto: emprego no RS antes da enchente
- **Cartões:** estoque CLT em abr/2024 (`Estoque CLT` filtrado em abr/2024); saldo de 2022, de 2023 e de jan–abr/2024 (`Saldo` por período).
- **Linhas:** `Estoque CLT` e `Variação 12 meses (%)` por `d_calendario[rotulo_mes]`, com linha vertical em abr/2024.
- **Barras horizontais:** `Vínculos RAIS` de 2023, categoria Tipo CLT, por `d_secao[rotulo_curto]`.
- **Mapa:** latitude/longitude de `d_municipio`, cor por `d_grupo_exposicao[rotulo_curto]`, tamanho por `Vínculos RAIS` de 2023.

### Página 2. O choque: saldo mensal
- **Colunas:** `Saldo` por mês, com **formatação condicional** destacando mai e jun/2024 (`f_saldo_rs[destaque]`), e `Saldo esperado` como linha.
- **Cartão:** "−30.573 em mai–jun/2024", com o texto da conclusão 1 de `t_conclusoes`.
- **Linhas:** `Taxa de saldo (%)` por mês e por `d_grupo_exposicao[rotulo_curto]` (sem "Todos").
- **Nota de texto:** o desvio acumulado longo mistura a enchente com o ciclo econômico; a comparação causal está na página 4.

### Página 3. Setores: queda e tempo de recuperação
- **Matriz:** `f_setor_alto_vs_controle` por `d_secao[rotulo_curto]`, com queda alto, queda controle, diferença, meses alto e meses controle. Formatação condicional na diferença e marca nas linhas com `amostra_pequena`.
- **Múltiplos pequenos (linhas):** `Gap sazonal (pontos)` por mês, um painel por seção, legenda por `d_grupo_exposicao`.
- **Segmentação:** `d_especificacao[rotulo_curto]`, só principal e "Sem a enchente de set/2023".
- **Caixa de texto fixa:** "Comparação descritiva, não causal", e as duas pistas do README (alojamento sem Porto Alegre; construção e CLT por prazo determinado).

### Página 4. Atingidos × sem exposição direta
- **Visual principal, em destaque:** o **estudo de evento mensal**. Linha de `Coeficiente (pontos)` por `d_calendario[rotulo_mes]`, com faixa entre `IC 95% inferior` e `IC 95% superior` (linha com área ou faixa de erro), linha zero e marca em abr/2024. Use **múltiplos pequenos por `d_especificacao[rotulo_curto]`** com `d_especificacao[lado_a_lado] = Verdadeiro`, para mostrar a principal e a ajustada à RAIS **lado a lado**. Grupo: `d_grupo_estimacao[rotulo]` = alto.
- **Tabela:** `f_did_principal_vs_ajustado` por janela: efeito, p-valor, **pior caso** (pontos e empregos) e `mesma_conclusao`.
- **Cartões, na ordem das conclusões:** perda adicional em mai–jun/2024 (0,6 a 0,8 ponto); efeito médio não significativo; "os dados não permitem descartar perdas de até ~2,8 pontos". Use `t_conclusoes` (ordens 2, 3 e 4).
- **Tabela de robustez:** `f_pretendencias` por `d_especificacao[rotulo_curto]` e `d_grupo_estimacao[rotulo]`, com o efeito de mai–dez/2024, o IC e um ícone de `d_especificacao[sustenta_conclusoes]`.
- **Grupo baixo:** só em visual separado, com o aviso "só descritivo: falha nas pré-tendências, inclusive no placebo".

### Página 5. CLT × estatutários (RAIS 2023–2025)
- **Linhas ou colunas:** `Índice (2023 = 100)` por ano e por `d_categoria_vinculo[rotulo]`, segmentado por `d_grupo_exposicao[rotulo_curto]`.
- **Tabela:** `f_rais_did_anual`, com a diferença em p.p. por categoria e ano.
- **Nota:** os estatutários seguem o ciclo eleitoral municipal (eleições em out/2024, novos mandatos em 2025). São só 3 pontos no tempo, então a leitura é descritiva.

### Página 6. Metodologia e qualidade dos dados
- **Texto:** `t_conclusoes`, as 8 frases em ordem.
- **Tabela:** `t_resumo_qualidade`.
- **Placebo:** linha de `f_placebo_evento[coef]` com o IC, filtrada em especificação principal e grupo alto, mais um cartão com `f_placebo[coef]` e `p_valor_wcr`.
- **Validação:** `f_validacao_caged`, saldo do projeto × oficial por mês (as linhas se sobrepõem), com um cartão "57 de 57".
- **Conferência do estoque:** `f_conferencia_estoque` filtrada em `nivel = 'RS'` e `'grupo_exposicao'`.
- **Pré-tendências:** `f_pretendencias` por especificação, com `passa_pretendencias`.
- **Fontes:** tabela `t_fontes`. **Rodapé:** `t_execucao` (data da estimação e repetições do bootstrap).

---

## 7. Atualização

1. Depois de recarregar dados: `uv run python scripts/atualizar_relatorio.py`, que valida o CAGED e refaz a estimação.
2. No Power BI: **Página Inicial → Atualizar**. Os textos de `t_conclusoes` acompanham os números novos.

## 8. Fase 5 (depois)

As dimensões já comportam a Fase 5 sem mudanças. Os fatos novos entram como novas views `f_`:
- `f_bndes_mensal` (município × mês × seção × porte), ligado a `d_municipio`, `d_calendario`, `d_secao` e a uma dimensão nova `d_porte`;
- `f_auxilio_reconstrucao_mensal` (município × mês).

Cada fato novo precisa entrar em `tests/test_relatorio_modelo.py`. O teste de cobertura falha até que isso seja feito.
