#!/usr/bin/env python3
"""Gestor de marketplace: margem, preço mínimo, comparação de canais e análise de vendas.

Sem dependências. Saída em JSON para o Claude (ou você) ler.

Exemplos:
  python3 gestor.py margem --preco 129.90 --custo 52 --percentual 12 --frete 18 --imposto 6
  python3 gestor.py preco-minimo --custo 52 --taxas taxas.json --canal shopee --margem 20
  python3 gestor.py comparar --preco 129.90 --custo 52 --taxas taxas.json --canais ml_classico shopee
  python3 gestor.py vendas vendas.csv --taxas taxas.json --imposto 6
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import margem  # noqa: E402  (módulo de cálculo, na mesma pasta)


# ---------------------------------------------------------------- entrada

def numero_br(texto: str | None, campo: str, linha: int) -> float:
    """Aceita 1234.56, 1234,56, 1.234,56 e R$ 1.234,56."""
    if texto is None or str(texto).strip() == "":
        return 0.0
    s = str(texto).replace("R$", "").replace(" ", "").replace(" ", "").replace("%", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError as exc:
        raise margem.ErroEntrada(f"Linha {linha}: '{campo}' com valor inválido: {texto!r}") from exc


def canal_da_linha(args: argparse.Namespace, canais: dict[str, margem.Canal]) -> margem.Canal:
    if getattr(args, "canal", None):
        return margem.resolver_canal(args.canal, canais)
    if args.percentual is None and not args.faixas:
        raise margem.ErroEntrada("Informe --canal (com --taxas) ou --percentual/--faixas.")
    dados: dict = {"nome": "informado"}
    if args.faixas:
        dados["faixas"] = json.loads(args.faixas)
    else:
        dados.update(percentual=args.percentual, custo_fixo=args.custo_fixo)
    return margem.resolver_canal(dados, canais)


def custos(args: argparse.Namespace) -> margem.Custos:
    return margem.Custos(
        custo_produto=args.custo,
        frete_vendedor=args.frete,
        imposto_percentual=args.imposto,
        outros_percentuais=args.outros_pct,
        outros_custos=args.outros_custos,
    )


# ---------------------------------------------------------------- vendas

COLUNAS_OBRIGATORIAS = {"canal", "sku", "quantidade", "preco_unitario", "custo_unitario"}


def ler_vendas(caminho: str) -> list[dict]:
    with open(caminho, encoding="utf-8-sig", newline="") as arq:
        amostra = arq.read(4096)
        arq.seek(0)
        delimitador = ";" if amostra.count(";") > amostra.count(",") else ","
        leitor = csv.DictReader(arq, delimiter=delimitador)
        colunas = {c.strip().lower() for c in (leitor.fieldnames or [])}
        faltam = COLUNAS_OBRIGATORIAS - colunas
        if faltam:
            raise margem.ErroEntrada(
                "Faltam colunas no CSV: " + ", ".join(sorted(faltam))
                + ". Colunas aceitas: canal, sku, produto, quantidade, preco_unitario, custo_unitario, "
                "tarifa, frete_vendedor (veja modelos/vendas_exemplo.csv)."
            )
        return [{(k or "").strip().lower(): v for k, v in linha.items()} for linha in leitor]


def analisar_vendas(linhas: list[dict], canais: dict[str, margem.Canal], imposto: float) -> dict:
    zero = lambda: {"pedidos": 0, "unidades": 0.0, "receita": 0.0, "tarifas": 0.0, "frete": 0.0,  # noqa: E731
                    "imposto": 0.0, "custo": 0.0, "lucro": 0.0}
    por_canal: dict[str, dict] = defaultdict(zero)
    por_sku: dict[str, dict] = defaultdict(zero)
    nomes: dict[str, str] = {}
    avisos: list[str] = []
    for i, l in enumerate(linhas, start=2):  # linha 1 é o cabeçalho
        canal = (l.get("canal") or "").strip()
        sku = (l.get("sku") or "").strip()
        if not canal or not sku:
            avisos.append(f"Linha {i} ignorada: sem canal ou sku.")
            continue
        qtd = numero_br(l.get("quantidade"), "quantidade", i)
        preco = numero_br(l.get("preco_unitario"), "preco_unitario", i)
        custo = numero_br(l.get("custo_unitario"), "custo_unitario", i)
        receita = qtd * preco
        if (l.get("tarifa") or "").strip():
            tarifa = numero_br(l.get("tarifa"), "tarifa", i)  # valor real cobrado, do relatório
        elif canal in canais and preco > 0:
            faixa = canais[canal].faixa_para(preco)
            tarifa = qtd * (preco * faixa.percentual / 100 + faixa.custo_fixo)
        else:
            tarifa = 0.0
            avisos.append(f"Linha {i}: sem coluna 'tarifa' e canal '{canal}' fora do arquivo de taxas; tarifa = 0.")
        frete = numero_br(l.get("frete_vendedor"), "frete_vendedor", i)
        imp = receita * imposto / 100
        lucro = receita - tarifa - frete - imp - qtd * custo
        for grupo in (por_canal[canal], por_sku[sku]):
            grupo["pedidos"] += 1
            grupo["unidades"] += qtd
            grupo["receita"] += receita
            grupo["tarifas"] += tarifa
            grupo["frete"] += frete
            grupo["imposto"] += imp
            grupo["custo"] += qtd * custo
            grupo["lucro"] += lucro
        if l.get("produto"):
            nomes[sku] = l["produto"].strip()

    def fechar(g: dict) -> dict:
        out = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in g.items()}
        out["margem_percentual"] = round(g["lucro"] / g["receita"] * 100, 2) if g["receita"] else None
        return out

    canais_out = sorted(({"canal": c, **fechar(g)} for c, g in por_canal.items()), key=lambda x: -x["lucro"])
    skus_out = sorted(
        ({"sku": s, "produto": nomes.get(s, ""), **fechar(g)} for s, g in por_sku.items()), key=lambda x: -x["lucro"]
    )
    total = zero()
    for g in por_canal.values():
        for k in total:
            total[k] += g[k]
    return {
        "total": fechar(total),
        "por_canal": canais_out,
        "produtos": skus_out,  # do mais para o menos lucrativo
        "com_prejuizo": [s for s in skus_out if s["lucro"] < 0],
        "avisos": avisos,
    }


# ---------------------------------------------------------------- CLI

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Gestor de marketplace (margem e vendas).")
    sub = p.add_subparsers(dest="comando", required=True)

    def custos_args(sp: argparse.ArgumentParser, com_preco: bool) -> None:
        if com_preco:
            sp.add_argument("--preco", type=float, required=True, help="Preço de venda (R$).")
        sp.add_argument("--custo", type=float, required=True, help="Custo do produto por unidade (R$).")
        sp.add_argument("--frete", type=float, default=0.0, help="Frete pago pelo vendedor (R$).")
        sp.add_argument("--imposto", type=float, default=0.0, help="Imposto sobre a venda (%%).")
        sp.add_argument("--outros-pct", type=float, default=0.0, help="Outros custos em %% do preço.")
        sp.add_argument("--outros-custos", type=float, default=0.0, help="Outros custos fixos por venda (R$).")
        sp.add_argument("--taxas", help="Arquivo de taxas (mesmo formato de taxas.exemplo.json).")

    def canal_args(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--canal", help="Nome do canal no arquivo de taxas.")
        sp.add_argument("--percentual", type=float, help="Tarifa do marketplace (%%).")
        sp.add_argument("--custo-fixo", type=float, default=0.0, help="Valor fixo por venda (R$).")
        sp.add_argument("--faixas", help='Faixas em JSON: [{"ate": 79.99, "percentual": 20, "custo_fixo": 4}, ...]')

    sp = sub.add_parser("margem", help="Margem de uma venda.")
    custos_args(sp, True)
    canal_args(sp)
    sp = sub.add_parser("preco-minimo", help="Preço mínimo para uma margem.")
    custos_args(sp, False)
    canal_args(sp)
    sp.add_argument("--margem", type=float, default=0.0, help="Margem desejada (%%). Padrão 0.")
    sp = sub.add_parser("comparar", help="Mesmo produto em vários canais.")
    custos_args(sp, True)
    sp.add_argument("--canais", nargs="+", required=True, help="Nomes dos canais no arquivo de taxas.")
    sp = sub.add_parser("vendas", help="Analisa um relatório de vendas em CSV.")
    sp.add_argument("arquivo", help="CSV no formato de modelos/vendas_exemplo.csv.")
    sp.add_argument("--taxas", help="Arquivo de taxas, para estimar a tarifa quando o CSV não traz a coluna 'tarifa'.")
    sp.add_argument("--imposto", type=float, default=0.0, help="Imposto sobre a venda (%%).")

    args = p.parse_args(argv)
    try:
        canais = margem.carregar_canais(args.taxas) if args.taxas else {}
        if args.comando == "margem":
            resultado = margem.calcular_margem(args.preco, canal_da_linha(args, canais), custos(args))
        elif args.comando == "preco-minimo":
            resultado = margem.preco_minimo(canal_da_linha(args, canais), custos(args), args.margem)
        elif args.comando == "comparar":
            resultado = margem.comparar_canais(
                args.preco, [margem.resolver_canal(c, canais) for c in args.canais], custos(args)
            )
        else:
            resultado = analisar_vendas(ler_vendas(args.arquivo), canais, args.imposto)
    except (margem.ErroEntrada, json.JSONDecodeError, FileNotFoundError) as exc:
        print(json.dumps({"erro": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
