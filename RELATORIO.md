# Relatório

## Identificação

- **Nome**: Eric Peracchi Pisoni
- **Cartão UFRGS:** 00318500

## Dados utilizados

1. **Dataset Acidentes de Trânsito - EPTC**: https://dadosabertos.poa.br/dataset/acidentes-de-transito-acidentes
    * **Descrição curta**: Registro de acidentes no município de Porto Alegre, tipificados de acordo com existência ou não de pessoas feridas e vítimas fatais decorrentes do acidente de trânsito.
2. **Malha municipal - IBGE**: https://servicodados.ibge.gov.br/api/v3/malhas/municipios/4314902
    * **Descrição curta**: Contorno oficial de Porto Alegre.

## Código-fonte da visualização

- **Arquivo principal**: src/mapa_hexagonos_poa.py
- **Arquivos complementares (se houver)**: dataset/porto_alegre_ibge.geojson

## Imagem da visualização gerada

![Visualização resultante](vis_mapa_hexagonos_poa.svg)

## Descrição da visualização

### Legenda (*caption*)

**Mapas de hexágonos**:
- **Painel A**: Volume de acidentes por região geográfica.
    O tom da cor azul dos hexágonos representa o total de ocorrências naquela região (hexágono de ~1.1 km de largura).
    Quanto mais forte a cor, maior o número de acidentes.
- **Painel B**: Taxa de gravidade por região geográfica. O tom da cor do hexágono representa
    a proporção de acidentes com feridos graves ou fatalidades. Quanto mais vermelho, maior a proporção,
    ou seja, mais acidentes tiveram feridos graves ou óbitos em relação às regiões com hexágonos mais claros.

Apenas ocorrências georreferenciadas foram inclusas (cerca de 7000 registros não têm coordenadas associadas).

**Gráficos de barras**:
- **Painel C**: Três gráficos de barras que mostram o número total de acidentes, a taxa de gravidade e a letalidade das quatro regiões de Porto Alegre, ordenados da maior para a menor taxa de gravidade.

### Conclusão demonstrada pela visualização

Os mapas de hexágonos mostram que a região do Centro e arredores concentram a maior densidade
de ocorrências por hexágono, mas a maior letalidade em acidentes encontra-se nas vias arteriais.
Apesar da baixa densidade de acidentes por hexágono, a zona Sul apresenta mais que o dobro da taxa de mortalidade do Centro.

Isso indica que apesar do Centro concentrar um maior número de acidentes em uma região menor, a maioria são ocorrências levels, sem vítimas com ferimentos graves ou fatalidades.
Como o Centro é uma região altamente povoada, com muitos pedestres e ruas estreitas, o trânsito de veículos costuma ser feito em velocidade reduzida, o que resulta em ocorrências mais leves.

Já na zona Sul, o trânsito se encontra majoritariamente em avenidas com velocidade mais elevada. Apesar de apresentar mais acidentes no total quando comparado com o Centro,
os acidentes não se concentram em uma região pequena, mas sim nas avenidas principais que ligam ao resto da cidade.
Por conta da velocidade maior, a chance de um acidente resultar em vítimas gravemente feridas ou fatalidades aumenta drasticamente.
