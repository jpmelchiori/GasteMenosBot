# Ordem das tentativas: requisicao imitando o Chrome primeiro, navegador so se precisar.
# Nada aqui acessa a internet.

from types import SimpleNamespace

import pytest

from app.services import navegador, produtos
from app.services.produtos import ErroDeChecagem

PAGINA_COM_PRECO = (
    '<html><head><meta property="og:title" content="Fone">'
    '<meta property="product:price:amount" content="99.90"></head></html>'
)
PAGINA_SEM_PRECO = "<html><head><title>Loja</title></head></html>"


@pytest.fixture
def rede(monkeypatch):
    """Troca a internet por respostas prontas e conta quem foi chamado."""
    chamadas = {"http": 0, "navegador": 0}
    respostas = {}

    def http_get(url, **kwargs):
        chamadas["http"] += 1
        status, final, html = respostas["http"]
        return SimpleNamespace(status_code=status, url=final or url, text=html)

    def abrir(url):
        chamadas["navegador"] += 1
        resposta = respostas["navegador"]
        if isinstance(resposta, Exception):
            raise resposta
        status, final, html = resposta
        return navegador.PaginaAberta(status, final or url, html)

    monkeypatch.setattr(produtos.http, "get", http_get)
    monkeypatch.setattr(navegador, "abrir", abrir)
    monkeypatch.setattr(produtos, "USAR_NAVEGADOR", True)
    return SimpleNamespace(chamadas=chamadas, respostas=respostas)


def test_quando_a_requisicao_resolve_nao_abre_navegador(rede):
    rede.respostas["http"] = (200, None, PAGINA_COM_PRECO)
    assert produtos.baixar_dados("https://loja.com/p").preco_centavos == 9990
    assert rede.chamadas == {"http": 1, "navegador": 0}


@pytest.mark.parametrize(
    "resposta_http",
    [
        (403, None, "bloqueado"),
        (200, None, PAGINA_SEM_PRECO),  # preco montado por JavaScript
        (200, "https://loja.com/gz/account-verification?go=x", ""),
    ],
)
def test_bloqueio_ou_sem_preco_tenta_o_navegador(rede, resposta_http):
    rede.respostas["http"] = resposta_http
    rede.respostas["navegador"] = (200, None, PAGINA_COM_PRECO)
    assert produtos.baixar_dados("https://loja.com/p").preco_centavos == 9990
    assert rede.chamadas == {"http": 1, "navegador": 1}


def test_pagina_inexistente_nao_perde_tempo_com_navegador(rede):
    rede.respostas["http"] = (404, None, "")
    with pytest.raises(ErroDeChecagem, match="não existe mais"):
        produtos.baixar_dados("https://loja.com/p")
    assert rede.chamadas["navegador"] == 0


def test_se_os_dois_falham_mostra_o_erro_da_primeira_tentativa(rede):
    rede.respostas["http"] = (200, "https://loja.com/gz/account-verification", "")
    rede.respostas["navegador"] = (403, None, "")
    with pytest.raises(ErroDeChecagem, match="login/verificação"):
        produtos.baixar_dados("https://loja.com/p")


def test_navegador_quebrado_vira_erro_de_checagem(rede):
    rede.respostas["http"] = (403, None, "")
    rede.respostas["navegador"] = RuntimeError("Chromium caiu")
    with pytest.raises(ErroDeChecagem, match="bloqueou"):
        produtos.baixar_dados("https://loja.com/p")


def test_navegador_desligado_no_env(rede, monkeypatch):
    monkeypatch.setattr(produtos, "USAR_NAVEGADOR", False)
    rede.respostas["http"] = (403, None, "")
    with pytest.raises(ErroDeChecagem):
        produtos.baixar_dados("https://loja.com/p")
    assert rede.chamadas["navegador"] == 0
