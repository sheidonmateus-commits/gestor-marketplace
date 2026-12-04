"""Cálculo de margem por venda em marketplaces.

Sem dependências: só a biblioteca padrão do Python.
Valores em reais; percentuais como número (12 = 12%).
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field
from typing import Any


class ErroEntrada(ValueError):
    """Entrada inválida enviada pelo usuário ou pelo arquivo de taxas."""


@dataclass
class Faixa:
    """Tarifa válida até um preço (inclusive). `ate=None` vale para qualquer preço acima."""

    ate: float | None
    percentual: float
    custo_fixo: float = 0.0


@dataclass
class Canal:
    nome: str
    faixas: list[Faixa]
    fonte: str = ""
    verificado_em: str = ""
    observacao: str = ""

    def faixa_para(self, preco: float) -> Faixa:
        for faixa in self.faixas:
            if faixa.ate is None or preco <= faixa.ate:
                return faixa
        raise ErroEntrada(
            f"O canal '{self.nome}' não tem faixa para o preço R$ {preco:.2f}. "
            "Inclua uma última faixa com \"ate\": null."
        )


@dataclass
class Custos:
    custo_produto: float
    frete_vendedor: float = 0.0
    imposto_percentual: float = 0.0
    outros_percentuais: float = 0.0
    outros_custos: float = 0.0
    extras: dict[str, Any] = field(default_factory=dict)


def _numero(valor: Any, nome: str, minimo: float | None = 0.0) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ErroEntrada(f"'{nome}' precisa ser um número.")
    valor = float(valor)
    if minimo is not None and valor < minimo:
        raise ErroEntrada(f"'{nome}' não pode ser menor que {minimo:g}.")
    return valor


def _r(valor: float) -> float:
    return round(valor, 2) + 0.0  # + 0.0 evita "-0.0"


# ---------------------------------------------------------------- canais

def canal_de_dict(nome: str, dados: dict[str, Any]) -> Canal:
    if not isinstance(dados, dict):
        raise ErroEntrada(f"O canal '{nome}' precisa ser um objeto.")
    if "faixas" in dados:
        brutas = dados["faixas"]
        if not isinstance(brutas, list) or not brutas:
            raise ErroEntrada(f"'faixas' do canal '{nome}' precisa ser uma lista não vazia.")
        faixas = []
        for i, f in enumerate(brutas):
            if not isinstance(f, dict):
                raise ErroEntrada(f"Faixa {i + 1} do canal '{nome}' precisa ser um objeto.")
            ate = f.get("ate")
            faixas.append(
                Faixa(
                    ate=None if ate is None else _numero(ate, f"faixas[{i}].ate"),
                    percentual=_numero(f.get("percentual"), f"faixas[{i}].percentual"),
                    custo_fixo=_numero(f.get("custo_fixo", 0), f"faixas[{i}].custo_fixo"),
                )
            )
        limites = [f.ate for f in faixas if f.ate is not None]
        if limites != sorted(limites):
            raise ErroEntrada(f"As faixas do canal '{nome}' precisam estar em ordem crescente de 'ate'.")
        if any(f.ate is None for f in faixas[:-1]):
            raise ErroEntrada(f"No canal '{nome}', só a última faixa pode ter \"ate\": null.")
    else:
        faixas = [
            Faixa(
                ate=None,
                percentual=_numero(dados.get("percentual"), "percentual"),
                custo_fixo=_numero(dados.get("custo_fixo", 0), "custo_fixo"),
            )
        ]
    for f in faixas:
        if f.percentual >= 100:
            raise ErroEntrada(f"Percentual de {f.percentual:g}% no canal '{nome}' não faz sentido.")
    return Canal(
        nome=nome,
        faixas=faixas,
        fonte=str(dados.get("fonte", "")),
        verificado_em=str(dados.get("verificado_em", "")),
        observacao=str(dados.get("observacao", "")),
    )


def carregar_canais(caminho: str | None = None) -> dict[str, Canal]:
    """Lê o arquivo de taxas (variável MARGEM_TAXAS). Sem arquivo, devolve vazio."""
    caminho = caminho or os.environ.get("MARGEM_TAXAS")
    if not caminho:
        return {}
    try:
        with open(os.path.expanduser(caminho), encoding="utf-8") as arq:
            dados = json.load(arq)
    except FileNotFoundError as exc:
        raise ErroEntrada(f"Arquivo de taxas não encontrado: {caminho}") from exc
    except json.JSONDecodeError as exc:
        raise ErroEntrada(f"Arquivo de taxas com JSON inválido: {exc}") from exc
    canais = dados.get("canais") if isinstance(dados, dict) else None
    if not isinstance(canais, dict):
        raise ErroEntrada("O arquivo de taxas precisa ter um objeto 'canais'.")
    return {nome: canal_de_dict(nome, c) for nome, c in canais.items()}


def resolver_canal(entrada: Any, canais: dict[str, Canal]) -> Canal:
    """Aceita o nome de um canal do arquivo ou as taxas direto no pedido."""
    if isinstance(entrada, str):
        if entrada not in canais:
            conhecidos = ", ".join(sorted(canais)) or "nenhum (defina MARGEM_TAXAS)"
            raise ErroEntrada(f"Canal '{entrada}' não encontrado. Canais configurados: {conhecidos}.")
        return canais[entrada]
    if isinstance(entrada, dict):
        nome = str(entrada.get("nome", "canal informado"))
        return canal_de_dict(nome, entrada)
    raise ErroEntrada("'canal' precisa ser o nome de um canal configurado ou um objeto com as taxas.")


def custos_de_dict(dados: dict[str, Any]) -> Custos:
    return Custos(
        custo_produto=_numero(dados.get("custo_produto"), "custo_produto"),
        frete_vendedor=_numero(dados.get("frete_vendedor", 0), "frete_vendedor"),
        imposto_percentual=_numero(dados.get("imposto_percentual", 0), "imposto_percentual"),
        outros_percentuais=_numero(dados.get("outros_percentuais", 0), "outros_percentuais"),
        outros_custos=_numero(dados.get("outros_custos", 0), "outros_custos"),
    )


# ---------------------------------------------------------------- cálculos

def lucro_exato(preco: float, canal: Canal, custos: Custos) -> float:
    """Lucro sem arredondamento (útil para conferir limites de centavo)."""
    faixa = canal.faixa_para(preco)
    variavel = (faixa.percentual + custos.imposto_percentual + custos.outros_percentuais) / 100
    return preco * (1 - variavel) - faixa.custo_fixo - custos.custo_produto - custos.frete_vendedor - custos.outros_custos


def calcular_margem(preco: float, canal: Canal, custos: Custos) -> dict[str, Any]:
    preco = _numero(preco, "preco_venda")
    if preco <= 0:
        raise ErroEntrada("'preco_venda' precisa ser maior que zero.")
    faixa = canal.faixa_para(preco)
    tarifa_percentual = preco * faixa.percentual / 100
    tarifa = tarifa_percentual + faixa.custo_fixo
    imposto = preco * custos.imposto_percentual / 100
    outros_pct = preco * custos.outros_percentuais / 100
    custo_total = (
        custos.custo_produto + tarifa + imposto + outros_pct + custos.frete_vendedor + custos.outros_custos
    )
    lucro = preco - custo_total
    return {
        "canal": canal.nome,
        "preco_venda": _r(preco),
        "faixa_aplicada": {
            "ate": faixa.ate,
            "percentual": faixa.percentual,
            "custo_fixo": _r(faixa.custo_fixo),
        },
        "tarifa_marketplace": _r(tarifa),
        "imposto": _r(imposto),
        "outros_percentuais": _r(outros_pct),
        "frete_vendedor": _r(custos.frete_vendedor),
        "outros_custos": _r(custos.outros_custos),
        "custo_produto": _r(custos.custo_produto),
        "repasse_marketplace": _r(preco - tarifa - custos.frete_vendedor),
        "lucro": _r(lucro),
        "margem_percentual": _r(lucro / preco * 100),
        "retorno_sobre_custo_percentual": (
            _r(lucro / custos.custo_produto * 100) if custos.custo_produto > 0 else None
        ),
        "fonte_das_taxas": canal.fonte or "informada no pedido",
        "taxas_verificadas_em": canal.verificado_em or None,
    }


def preco_minimo(canal: Canal, custos: Custos, margem_alvo: float = 0.0) -> dict[str, Any]:
    """Menor preço que atinge a margem desejada (percentual sobre o preço de venda)."""
    margem_alvo = _numero(margem_alvo, "margem_alvo", minimo=None)
    fixos = custos.custo_produto + custos.frete_vendedor + custos.outros_custos
    candidatos: list[float] = []
    piso = 0.0  # preço máximo da faixa anterior (a faixa atual começa acima dele)
    for faixa in canal.faixas:
        variavel = (faixa.percentual + custos.imposto_percentual + custos.outros_percentuais + margem_alvo) / 100
        if variavel < 1:
            # Dentro de uma faixa o lucro cresce com o preço, então o mínimo é
            # o preço que zera a diferença, ou o início da faixa se for maior.
            preco = (fixos + faixa.custo_fixo) / (1 - variavel)
            if piso > 0:
                preco = max(preco, piso + 0.01)
            preco = math.ceil(round(preco * 100, 6)) / 100  # sobe para o centavo
            if preco > 0 and (faixa.ate is None or preco <= faixa.ate):
                candidatos.append(preco)
        if faixa.ate is not None:
            piso = faixa.ate
    if not candidatos:
        return {
            "canal": canal.nome,
            "possivel": False,
            "motivo": "Com essas tarifas, impostos e margem, nenhum preço cobre os custos.",
        }
    melhor = min(candidatos)
    return {
        "canal": canal.nome,
        "possivel": True,
        "margem_alvo_percentual": margem_alvo,
        "preco_minimo": _r(melhor),
        "conferencia": calcular_margem(melhor, canal, custos),
    }


def comparar_canais(preco: float, canais: list[Canal], custos: Custos) -> dict[str, Any]:
    resultados = [calcular_margem(preco, c, custos) for c in canais]
    resultados.sort(key=lambda r: r["lucro"], reverse=True)
    return {"preco_venda": _r(preco), "ranking": resultados, "melhor_canal": resultados[0]["canal"]}
