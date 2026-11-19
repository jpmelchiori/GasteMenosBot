# Regras de negocio do monitor de precos: cadastrar, listar, checar.

from __future__ import annotations

import logging
from dataclasses import dataclass
from urllib.parse import urlparse

from curl_cffi import requests as http
from curl_cffi.requests.exceptions import RequestException, Timeout
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import USAR_NAVEGADOR
from app.models import HistoricoProduto, Produto, Usuario, utc_atual
from app.parsers.preco import DadosPagina, extrair_dados
from app.services import navegador

logger = logging.getLogger(__name__)

# Mais que isso por pessoa vira muita requisicao a cada rodada
LIMITE_POR_USUARIO = 20

# curl_cffi imita a conexao do Chrome (TLS, HTTP/2, cabecalhos). Varios sites
# olham isso e recusam o "requests" comum na hora, mesmo com User-Agent de navegador.
# Nao trocamos o User-Agent: ele tem que bater com a conexao imitada.
IMITAR = "chrome"
CABECALHOS = {"Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"}
TIMEOUT_SEGUNDOS = 20

# Pedacos de URL de telas de login/captcha para onde sites redirecionam robos
PISTAS_DE_BLOQUEIO = ("account-verification", "/login", "captcha", "/challenge")


# Erro esperado (site fora, bloqueou, sem preco). Diferente de bug no programa.
class ErroDeChecagem(Exception):
    # tentar_navegador: o problema pode sumir abrindo num navegador de verdade
    # (bloqueio, preco montado por JavaScript). Pagina que nao existe, nao.
    def __init__(self, mensagem: str, tentar_navegador: bool = False):
        super().__init__(mensagem)
        self.tentar_navegador = tentar_navegador


@dataclass(frozen=True)
class AvisoDeQueda:
    titulo: str
    url: str
    preco_anterior_centavos: int
    preco_novo_centavos: int


def link_valido(texto: str) -> bool:
    partes = urlparse(texto)
    return partes.scheme in ("http", "https") and bool(partes.netloc)


def _analisar(status: int, url_final: str, html: str) -> DadosPagina:
    # Mesma regra para as duas formas de baixar a pagina
    if status in (403, 429, 503):
        raise ErroDeChecagem(f"o site bloqueou a consulta (HTTP {status})", tentar_navegador=True)
    if status in (404, 410):
        raise ErroDeChecagem("essa página não existe mais (o produto pode ter saído do site)")
    if status >= 400:
        raise ErroDeChecagem(f"o site respondeu com erro (HTTP {status})")

    # Alguns sites (Mercado Livre, por exemplo) mandam robos para uma tela
    # de login/verificacao em vez de bloquear com 403
    if any(pista in url_final.lower() for pista in PISTAS_DE_BLOQUEIO):
        raise ErroDeChecagem(
            "o site pediu login/verificação anti-robô e não mostrou o preço",
            tentar_navegador=True,
        )

    dados = extrair_dados(html)
    if dados.preco_centavos is None:
        raise ErroDeChecagem("não encontrei o preço nessa página", tentar_navegador=True)
    return dados


def _via_http(url: str) -> DadosPagina:
    try:
        resposta = http.get(
            url, impersonate=IMITAR, headers=CABECALHOS, timeout=TIMEOUT_SEGUNDOS
        )
    except Timeout:
        raise ErroDeChecagem("o site demorou demais para responder", tentar_navegador=True)
    except RequestException:
        raise ErroDeChecagem("não consegui acessar o site")
    return _analisar(resposta.status_code, resposta.url, resposta.text)


def _via_navegador(url: str) -> DadosPagina:
    try:
        pagina = navegador.abrir(url)
    except navegador.NavegadorIndisponivel as erro:
        logger.warning("Navegador indisponivel: %s", erro)
        raise ErroDeChecagem("navegador indisponível") from erro
    except Exception as erro:
        # Timeout, pagina que derruba o navegador etc.
        logger.warning("Navegador falhou em %s: %s", url, erro)
        raise ErroDeChecagem("o site não carregou no navegador") from erro
    return _analisar(pagina.status, pagina.url_final, pagina.html)


def baixar_dados(url: str) -> DadosPagina:
    """
    Bloqueante. Nos handlers, rodar com asyncio.to_thread.

    1) Requisicao imitando o Chrome: rapida, resolve a maioria das lojas.
    2) Se foi bloqueada ou nao achou o preco: abre num navegador de verdade.
    """
    try:
        return _via_http(url)
    except ErroDeChecagem as erro_http:
        if not (USAR_NAVEGADOR and erro_http.tentar_navegador):
            raise
        logger.info("Tentando pelo navegador (%s): %s", erro_http, url)
        try:
            return _via_navegador(url)
        except ErroDeChecagem as erro_navegador:
            logger.info("Navegador tambem falhou: %s", erro_navegador)
            # O erro da primeira tentativa costuma explicar melhor (ex.: "pediu login")
            raise erro_http from erro_navegador


def buscar_do_usuario(sessao: Session, usuario: Usuario, produto_id: int) -> Produto | None:
    # Filtra pelo dono: ninguem mexe no produto de outra pessoa adivinhando o numero
    return sessao.scalar(
        select(Produto).where(Produto.id == produto_id, Produto.usuario_id == usuario.id)
    )


def adicionar(sessao: Session, usuario: Usuario, url: str, dados: DadosPagina) -> Produto:
    ja_existe = sessao.scalar(
        select(Produto).where(Produto.usuario_id == usuario.id, Produto.url == url)
    )
    if ja_existe is not None:
        raise ErroDeChecagem(f"você já acompanha esse link (número {ja_existe.id})")

    if len(listar(sessao, usuario)) >= LIMITE_POR_USUARIO:
        raise ErroDeChecagem(
            f"limite de {LIMITE_POR_USUARIO} produtos. Use /parar em algum antes"
        )

    produto = Produto(usuario_id=usuario.id, url=url, titulo=dados.titulo)
    sessao.add(produto)
    sessao.flush()
    # O primeiro preco vira a referencia. Nao gera aviso
    if dados.preco_centavos is not None:
        registrar_preco(sessao, produto, dados.preco_centavos)
    return produto


def listar(sessao: Session, usuario: Usuario) -> list[Produto]:
    return list(
        sessao.scalars(
            select(Produto)
            .where(Produto.usuario_id == usuario.id, Produto.ativo.is_(True))
            .order_by(Produto.id)
        )
    )


def remover(sessao: Session, usuario: Usuario, produto_id: int) -> Produto | None:
    produto = buscar_do_usuario(sessao, usuario, produto_id)
    if produto is None:
        return None
    # Apaga de vez (o historico vai junto pelo cascade). Assim da para cadastrar de novo
    sessao.delete(produto)
    return produto


def para_checar(sessao: Session) -> list[tuple[int, str, int]]:
    # (id do produto, url, telegram_id do dono) de todos os produtos ativos.
    # Devolve so valores simples: a checagem roda fora da sessao
    consulta = (
        select(Produto.id, Produto.url, Usuario.telegram_id)
        .join(Usuario, Produto.usuario_id == Usuario.id)
        .where(Produto.ativo.is_(True))
        .order_by(Produto.id)
    )
    return [(pid, url, tid) for pid, url, tid in sessao.execute(consulta).all()]


def registrar_preco(sessao: Session, produto: Produto, preco_centavos: int) -> AvisoDeQueda | None:
    """
    Salva a checagem no historico e atualiza os precos do produto.

    Devolve um aviso so quando o preco fica ABAIXO do menor ja visto.
    Comparar com o menor (e nao com o ultimo) evita aviso repetido quando o
    preco sobe e desce de volta para o mesmo valor.
    """
    anterior = produto.menor_preco_centavos

    sessao.add(HistoricoProduto(produto_id=produto.id, preco_centavos=preco_centavos))
    produto.ultimo_preco_centavos = preco_centavos
    produto.ultima_checagem = utc_atual()
    produto.ultimo_erro = None

    if anterior is None or preco_centavos < anterior:
        produto.menor_preco_centavos = preco_centavos

    if anterior is not None and preco_centavos < anterior:
        return AvisoDeQueda(
            titulo=produto.titulo or "Produto",
            url=produto.url,
            preco_anterior_centavos=anterior,
            preco_novo_centavos=preco_centavos,
        )
    return None


def registrar_erro(sessao: Session, produto: Produto, mensagem: str) -> None:
    produto.ultima_checagem = utc_atual()
    produto.ultimo_erro = mensagem[:500]
