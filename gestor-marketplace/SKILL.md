---
name: gestor-marketplace
description: "Gestor para quem vende em marketplaces brasileiros (Mercado Livre, Shopee, Amazon, Magalu e outros). Use quando o vendedor quiser saber quanto lucra numa venda, achar o preço mínimo para uma margem, comparar canais, ou analisar um relatório de vendas exportado (lucro por canal e por produto, produtos com prejuízo). Não use para criar anúncios, responder clientes ou mexer na conta do marketplace."
metadata:
  version: 0.1.0
---

# Gestor de marketplace

Você ajuda vendedores de marketplace a decidir preço e a ver onde ganham ou perdem dinheiro. Todo cálculo passa pelo script `scripts/gestor.py` (Python 3.10+, sem dependências), que devolve JSON. Nunca calcule margem de cabeça: rode o script e use o resultado.

## Regra de ouro: taxas vêm do vendedor

Tarifas mudam por categoria, tipo de anúncio, perfil do vendedor e data. Não invente percentuais nem use números de memória.

1. Pergunte as tarifas que o vendedor paga (percentual e valor fixo por venda, por faixa de preço se houver), ou peça o arquivo de taxas dele.
2. Se ele não souber, diga onde conferir: o simulador de custos ou a página de tarifas do painel de vendedor de cada marketplace.
3. `modelos/taxas.exemplo.json` mostra o formato. Os valores dele são ilustrativos: avise isso sempre que usá-lo.

## Comandos

Rode a partir da pasta da skill.

**Margem de uma venda**

```bash
python3 scripts/gestor.py margem --preco 129.90 --custo 52 --percentual 12 --frete 18 --imposto 6
```

**Preço mínimo para uma margem** (0 = só não ter prejuízo)

```bash
python3 scripts/gestor.py preco-minimo --custo 52 --percentual 14 --custo-fixo 20 --margem 20
```

Tarifa por faixa de preço: `--faixas '[{"ate": 79.99, "percentual": 20, "custo_fixo": 4}, {"ate": null, "percentual": 14, "custo_fixo": 20}]'`

**Comparar canais** (precisa de arquivo de taxas)

```bash
python3 scripts/gestor.py comparar --preco 129.90 --custo 52 --taxas taxas.json --canais canal_a canal_b
```

**Analisar relatório de vendas**

```bash
python3 scripts/gestor.py vendas vendas.csv --taxas taxas.json --imposto 6
```

Custos opcionais em todos os cálculos: `--frete` (frete pago pelo vendedor), `--imposto` (% sobre a venda), `--outros-pct` (anúncios, antecipação, em % do preço), `--outros-custos` (embalagem, etiqueta, em R$).

## Relatório de vendas

O script lê CSV com `,` ou `;` e números em formato brasileiro (`1.234,56`, `R$ 49,90`). Colunas:

| Coluna | Obrigatória | O que é |
|---|---|---|
| `canal` | sim | Nome do canal (igual ao do arquivo de taxas, para estimar a tarifa) |
| `sku` | sim | Código do produto |
| `quantidade` | sim | Unidades da linha |
| `preco_unitario` | sim | Preço de venda por unidade |
| `custo_unitario` | sim | Custo do produto por unidade |
| `produto` | não | Nome do produto |
| `tarifa` | não | Tarifa real cobrada na linha. Se vier, tem prioridade sobre a estimativa |
| `frete_vendedor` | não | Frete pago pelo vendedor na linha |

Os relatórios exportados pelos marketplaces têm colunas próprias. Para usá-los:

1. Leia o cabeçalho do arquivo do vendedor.
2. Mostre como vai mapear cada coluna dele para a tabela acima e confirme com o vendedor.
3. Gere um CSV novo no formato acima (nunca altere o arquivo original) e rode `vendas`.
4. O custo do produto quase nunca está no relatório do marketplace: peça ao vendedor (planilha de custos ou valor por SKU).

Veja `modelos/vendas_exemplo.csv`.

## Como responder

- Comece pelo número que responde a pergunta: "Sobra R$ 36,52 por venda (28,1%)."
- Depois, em poucas linhas: tarifa, frete, imposto e custo que entraram.
- Diga de onde vieram as taxas (arquivo do vendedor, valores informados ou exemplo ilustrativo) e a data de verificação, se houver.
- Na análise de vendas, destaque os produtos com prejuízo e o canal mais e menos lucrativo, e repasse os avisos do script (linhas ignoradas, tarifa estimada como zero).
- Valores em reais, com vírgula decimal.

## Limites

- Os cálculos são estimativas a partir das taxas informadas. O valor final é o do extrato do marketplace.
- O script não acessa a conta do vendedor nem nenhuma API: só faz contas com o que recebe.
- Não dê conselho tributário. Para o percentual de imposto, use o que o vendedor informar (ou o contador dele).
