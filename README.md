# gestor-marketplace

Skill do Claude para quem vende em marketplaces brasileiros (Mercado Livre, Shopee, Amazon, Magalu e outros). Pergunte em português e o Claude responde com as contas feitas por um script, não de cabeça:

- **Quanto sobra numa venda:** tarifa (com faixas de preço), frete, imposto, anúncios e custo do produto.
- **Preço mínimo** para a margem que você quer, ou só para não ter prejuízo.
- **Qual canal compensa** para o mesmo produto.
- **Análise do relatório de vendas:** lucro e margem por canal e por produto, e quais produtos dão prejuízo. Lê CSV com `;` ou `,` e números como `R$ 1.234,56`.

Sem dependências: só Python 3.10+. A skill não acessa sua conta nem nenhuma API; só faz contas com o que você informa.

## Instalar no Claude Code

Copie a pasta `gestor-marketplace` para a pasta de skills pessoais:

```bash
cp -R gestor-marketplace ~/.claude/skills/
```

Depois é só perguntar, por exemplo:

- "Vendo um fone a R$ 129,90 que me custa R$ 52. A tarifa é 12% e pago R$ 18 de frete, com 6% de imposto. Quanto sobra?"
- "Qual o preço mínimo para 20% de margem se a tarifa é 14% + R$ 20 por venda?"
- "Analisa esse relatório de vendas e me diz quais produtos dão prejuízo." (anexe o CSV)

## Suas taxas

As tarifas mudam por categoria, tipo de anúncio e perfil do vendedor, então a skill não traz taxas "oficiais": você informa as suas na pergunta ou num arquivo JSON. O formato está em [`gestor-marketplace/modelos/taxas.exemplo.json`](gestor-marketplace/modelos/taxas.exemplo.json), com valores só ilustrativos.

## Usar o script direto

```bash
cd gestor-marketplace
python3 scripts/gestor.py margem --preco 129.90 --custo 52 --percentual 12 --frete 18 --imposto 6
python3 scripts/gestor.py preco-minimo --custo 52 --percentual 14 --custo-fixo 20 --margem 20
python3 scripts/gestor.py vendas modelos/vendas_exemplo.csv --taxas modelos/taxas.exemplo.json --imposto 6
```

## Testes

```bash
python3 -m unittest discover -s tests -v
```

## Contribuir

Issues e pull requests são bem-vindos, principalmente:

- conversores para os relatórios exportados por cada marketplace (com um arquivo de exemplo anonimizado);
- modelos de taxas com fonte oficial e data de verificação;
- correções de cálculo, com teste.

## English

Claude skill for sellers on Brazilian marketplaces: per-sale margin with tiered fees, minimum price for a target margin, channel comparison, and sales-report analysis (profit by channel and product, loss-making SKUs). Zero-dependency Python; fees are always supplied by the seller.

## Licença

MIT
