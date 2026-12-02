# Design do relatório

O relatório segue um estilo de **storytelling de dados**: cada página prova **uma** conclusão, escrita no título. O leitor entende a página em poucos segundos lendo só o título e o que está em laranja; o resto é a prova.

- **Cores:** cinza para tudo e um único destaque em laranja (`#F47230`; texto em `#D2581A`). Fundo `#FAF8F5`.
- **Rótulos diretos** no lugar de legendas; linhas de referência com nome.
- **Um número grande + até 3 fatos** na coluna da esquerda; **um gráfico** à direita.
- **Fundo + visuais:** título, números, notas, abas e rodapé estão desenhados no fundo da página (imagem). Os gráficos são visuais do Power BI, posicionados por cima na área livre.

![Exemplo: página Visão geral](previas/tela_00_visao_geral.png)

## Pastas

```
design/
  fundos/      fundos das 8 páginas (PNG 1920×1080) — o que o Power BI usa
  previas/     as telas completas, como referência do desenho
  scripts/
    gerar_telas.py               gera previas/ e fundos/ (Python + Pillow + rsvg-convert, fonte Inter)
    atualizar_fundos_e_abas.py   troca os fundos no PBIP e refaz os botões das abas (Power BI fechado)
    rs_mun.json, municipios.json, exposicao.txt   dados do mapa usados nas prévias
  abas.json                  posição de cada aba (para os botões de navegação)
  tema_emprego_rs_v2.json    tema do Power BI (cores, sem títulos, bordas e legendas nos visuais)
  mapa_rs_municipios.topojson  contorno dos 496 municípios do RS para o Mapa de formas
```

## Páginas e visuais

Posições em pixels da página de 1920×1080 (Formatar → Geral → Propriedades → Tamanho e posição).

| Página | Conclusão (título) | Visual no Power BI | Campos principais |
|---|---|---|---|
| Visão geral | A enchente derrubou o emprego no estado inteiro; nos mais atingidos, a perda a mais durou dois meses. | Mapa de formas | Local `d_municipio[cod_ibge_mapa]`, Legenda `faixa_exposicao` |
| O choque | Em mai–jun/2024, o RS perdeu 30,6 mil empregos com carteira. | Gráfico de linhas e colunas | `Saldo` (cor por `Cor do saldo`), `Saldo esperado`; eixo `d_calendario[competencia]` contínuo, jan/2023–dez/2025 |
| Exposição | Um em cada três empregos com carteira estava nos 43 municípios mais atingidos. | Mapa de formas + segmentação | igual à Visão geral; segmentação `regiao_intermediaria` |
| Efeito | Nos mais atingidos, a perda a mais durou dois meses. | Gráfico de linhas | `Coeficiente (pontos)` e `Coeficiente — destaque`; barras de erro (faixa) com `IC 95% inferior/superior`; filtro `principal\|alto` |
| Setores | Alojamento e alimentação ainda não se recuperou. | Barras | `Queda — mais atingidos` (regra de cor: alojamento em laranja); barras de erro com `Queda — sem exposição` como traço |
| Recuperação | No fim de 2025, os mais atingidos tinham crescido tanto quanto os demais. | Gráfico de linhas | `Índice (2023 = 100)`; eixo `ano`; legenda `grupo_rotulo`; filtro `tipo_clt` |
| Metodologia | Mudar o jeito de medir não muda a conclusão, e uma enchente falsa não produz efeito. | — (régua desenhada no fundo) | valores de `t_robustez` |
| Conclusões | A enchente causou um choque forte, mas curto. | — | — |

### Detalhes que deram trabalho

- **Cor de uma barra só (Setores):** com duas séries no gráfico, o Power BI não oferece cor condicional por barra. Solução: uma série só (`Queda — mais atingidos`) com regra de cor, e o grupo de comparação como **barra de erro** com limite superior = inferior (`Queda — sem exposição`), que desenha um traço.
- **Faixa de confiança (Efeito):** Formatar → Barras de erros → Por campo, limites `IC 95% superior` e `IC 95% inferior`, só a faixa (sem barra nem marcadores).
- **Mapa de formas:** Formatar → Configurações do mapa → Mapa personalizado → `mapa_rs_municipios.topojson` (chave `cod_ibge`). A legenda do visual lista as faixas fora de ordem, por isso ela está desenhada no fundo, com a chave "os 43 mais atingidos".
- **Escala única no gráfico de linhas e colunas:** desligar o eixo Y secundário, para a linha do "normal" ficar na mesma escala das colunas.
- **Botões das abas:** botão "Em branco", sem preenchimento (transparência 100%) e sem contorno, ação Navegação de página.

## Fonte do mapa

Contorno dos municípios: [geodata-br](https://github.com/tbrugz/geodata-br) (dados do IBGE), licença CC0 1.0 (domínio público). Simplificado com [mapshaper](https://mapshaper.org/).
