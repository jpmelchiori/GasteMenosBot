# EXTRAI TITULO E PRECO DO HTML DE UMA PAGINA DE PRODUTO
#
# Nao tem regra por loja. Usamos os dados estruturados que as lojas publicam
# para o Google (aparecer com preco na busca), entao funciona em muitas lojas:
# 1) JSON-LD: <script type="application/ld+json"> com um "Product" e "offers"
# 2) meta tags: product:price:amount, og:price:amount, itemprop="price"
# 3) Amazon, que nao usa nenhum dos dois
# Loja que monta o preco so com JavaScript precisa do navegador (services/produtos.py).

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from bs4 import BeautifulSoup

from app.parsers.gasto import para_centavos


@dataclass(frozen=True)
class DadosPagina:
    titulo: str | None
    preco_centavos: int | None


def _preco_de(valor: object) -> int | None:
    # Preco pode vir como numero (1299.9) ou texto ("1299.90", "1.299,90", "R$ 49,90")
    if valor is None or isinstance(valor, bool):
        return None
    texto = str(valor).replace("R$", "").replace("\xa0", " ").strip()
    return para_centavos(texto)


def _objetos_json_ld(soup: BeautifulSoup) -> list[dict]:
    # Um script pode ter um objeto, uma lista, ou um "@graph" com varios
    encontrados: list[dict] = []
    pendentes: list[object] = []

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            pendentes.append(json.loads(script.string or ""))
        except (json.JSONDecodeError, TypeError):
            continue  # JSON quebrado e comum, so ignora esse bloco

    while pendentes:
        item = pendentes.pop()
        if isinstance(item, list):
            pendentes.extend(item)
        elif isinstance(item, dict):
            encontrados.append(item)
            if "@graph" in item:
                pendentes.append(item["@graph"])
    return encontrados


def _eh_produto(objeto: dict) -> bool:
    tipo = objeto.get("@type")
    tipos = tipo if isinstance(tipo, list) else [tipo]
    return "Product" in tipos


def _preco_das_ofertas(ofertas: object) -> int | None:
    # "offers" pode ser uma oferta, uma lista delas ou um AggregateOffer (com lowPrice)
    lista = ofertas if isinstance(ofertas, list) else [ofertas]
    precos = []
    for oferta in lista:
        if not isinstance(oferta, dict):
            continue
        for campo in ("price", "lowPrice"):
            preco = _preco_de(oferta.get(campo))
            if preco:
                precos.append(preco)
                break
    # Com varias ofertas (varios vendedores), o que interessa e a mais barata
    return min(precos) if precos else None


def _meta(soup: BeautifulSoup, **atributos: str) -> str | None:
    tag = soup.find("meta", attrs=atributos)
    if tag is None:
        return None
    conteudo = tag.get("content")
    return conteudo.strip() if isinstance(conteudo, str) and conteudo.strip() else None


def _preco_das_metas(soup: BeautifulSoup) -> int | None:
    candidatos = [
        _meta(soup, property="product:price:amount"),
        _meta(soup, property="og:price:amount"),
        _meta(soup, itemprop="price"),
    ]
    # itemprop="price" tambem aparece fora de <meta>, com o preco no texto
    tag = soup.find(attrs={"itemprop": "price"})
    if tag is not None and tag.name != "meta":
        candidatos.append(tag.get("content") or tag.get_text(" ", strip=True))

    for candidato in candidatos:
        preco = _preco_de(candidato)
        if preco:
            return preco
    return None


# A Amazon nao publica JSON-LD nem meta de preco. O preco fica nesses lugares.
# Sao ids da Amazon: em outros sites simplesmente nao existem.
SELETORES_AMAZON = (
    "#corePrice_feature_div .a-offscreen",
    "#corePriceDisplay_desktop_feature_div .priceToPay .a-offscreen",
    "#apex_desktop .priceToPay .a-offscreen",
    "#twister-plus-price-data-price",
)
PRICE_AMOUNT = re.compile(r'"priceAmount"\s*:\s*([\d.]+)')


def _preco_da_amazon(soup: BeautifulSoup, html: str) -> int | None:
    for seletor in SELETORES_AMAZON:
        tag = soup.select_one(seletor)
        if tag is None:
            continue
        preco = _preco_de(tag.get("value") or tag.get_text(strip=True))
        if preco:
            return preco
    achado = PRICE_AMOUNT.search(html)
    return _preco_de(achado.group(1)) if achado else None


def extrair_dados(html: str) -> DadosPagina:
    soup = BeautifulSoup(html, "lxml")

    titulo = None
    preco = None

    for objeto in _objetos_json_ld(soup):
        if not _eh_produto(objeto):
            continue
        titulo = titulo or (objeto.get("name") if isinstance(objeto.get("name"), str) else None)
        preco = _preco_das_ofertas(objeto.get("offers"))
        if preco:
            break

    if not preco:
        preco = _preco_das_metas(soup)

    if not preco:
        preco = _preco_da_amazon(soup, html)

    if not titulo:
        titulo = _meta(soup, property="og:title")
    if not titulo:
        tag = soup.select_one("#productTitle")  # Amazon
        titulo = tag.get_text(" ", strip=True) if tag else None
    if not titulo and soup.title and soup.title.string:
        titulo = soup.title.string

    if titulo:
        titulo = " ".join(titulo.split())[:150]  # cabe na coluna do banco

    return DadosPagina(titulo=titulo or None, preco_centavos=preco)
