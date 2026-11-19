"""
Handlers do monitor de precos: /monitorar, /monitores, /parar
e a checagem periodica que roda sozinha pelo job_queue.

Aqui usamos HTML em vez de Markdown: titulo de produto vem cheio de
simbolos (*, _, [) que quebrariam o Markdown. Com HTML basta escapar.
"""
from __future__ import annotations

import asyncio
import logging
from html import escape

from telegram import Update
from telegram.constants import ParseMode
from telegram.error import Forbidden
from telegram.ext import ContextTypes

from app.config import INTERVALO_CHECAGEM_MINUTOS
from app.db import sessao
from app.models import Produto
from app.parsers.gasto import formatar_centavos
from app.services import produtos as servico_produtos
from app.services import usuarios
from app.services.produtos import AvisoDeQueda, ErroDeChecagem

logger = logging.getLogger(__name__)

# Pausa entre um site e outro na checagem: nao martelar as lojas
PAUSA_ENTRE_CHECAGENS_SEGUNDOS = 3

EXEMPLO_MONITORAR = "/monitorar https://www.kabum.com.br/produto/112948"

LOJAS_QUE_FUNCIONAM = (
    "Lojas que funcionam bem: Kabum, Pichau, Terabyte, Amazon e Americanas.\n"
    "Mercado Livre e Magazine Luiza bloqueiam robôs, então não consigo acompanhar."
)


def intervalo_por_extenso(minutos: int) -> str:
    if minutos % 60 == 0:
        horas = minutos // 60
        return "1 hora" if horas == 1 else f"{horas} horas"
    return "1 minuto" if minutos == 1 else f"{minutos} minutos"


async def monitorar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None or update.effective_user is None:
        return

    if not context.args:
        await update.message.reply_text(
            "Para eu acompanhar um produto, mande o comando junto com o link dele:\n\n"
            f"{EXEMPLO_MONITORAR}\n\n"
            "💡 No app da loja, use \"Compartilhar\" → \"Copiar link\" e cole aqui.",
            disable_web_page_preview=True,
        )
        return

    url = context.args[0].strip()
    if not servico_produtos.link_valido(url):
        await update.message.reply_text(
            "Isso não parece um link 🤔\n\n"
            "Copie o endereço completo da página do produto (começa com https://) e mande assim:\n"
            f"{EXEMPLO_MONITORAR}",
            disable_web_page_preview=True,
        )
        return

    aguarde = await update.message.reply_text("🔎 Abrindo a página da loja… pode levar alguns segundos.")

    # A busca trava a thread. Rodando fora, o bot continua respondendo os outros
    try:
        dados = await asyncio.to_thread(servico_produtos.baixar_dados, url)
    except ErroDeChecagem as erro:
        texto = f"😕 Não consegui acompanhar esse produto: {erro}."
        if erro.tentar_navegador:  # bloqueio ou pagina sem preco: dica de loja
            texto += f"\n\n{LOJAS_QUE_FUNCIONAM}"
        await aguarde.edit_text(texto)
        return

    try:
        with sessao() as s:
            usuario = usuarios.obter_ou_criar(
                s, update.effective_user.id, update.effective_user.first_name
            )
            produto = servico_produtos.adicionar(s, usuario, url, dados)
            numero = produto.id
    except ErroDeChecagem as erro:
        await aguarde.edit_text(f"Não adicionei: {erro}.\n\nVeja sua lista em /monitores")
        return

    await aguarde.edit_text(
        f"✅ Pronto! Estou de olho em:\n"
        f"<b>{escape(dados.titulo or url)}</b>\n\n"
        f"💰 Preço agora: <b>{formatar_centavos(dados.preco_centavos or 0)}</b>\n\n"
        f"Vou conferir a cada {intervalo_por_extenso(INTERVALO_CHECAGEM_MINUTOS)} e te aviso "
        f"assim que ficar mais barato que isso.\n\n"
        f"O número desse produto é <b>#{numero}</b>. Para parar de acompanhar: /parar {numero}",
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


def _linha_produto(produto: Produto) -> str:
    titulo = escape(produto.titulo or produto.url)
    linha = f'<b>#{produto.id}</b>  <a href="{escape(produto.url, quote=True)}">{titulo}</a>'

    if produto.ultimo_preco_centavos is not None:
        linha += f"\n      Preço atual: {formatar_centavos(produto.ultimo_preco_centavos)}"
        menor = produto.menor_preco_centavos
        if menor is not None and menor < produto.ultimo_preco_centavos:
            linha += f"\n      Menor que já vi: {formatar_centavos(menor)}"
    if produto.ultimo_erro:
        linha += f"\n      ⚠️ Não consegui conferir da última vez: {escape(produto.ultimo_erro)}"
    return linha


async def monitores(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None or update.effective_user is None:
        return

    with sessao() as s:
        usuario = usuarios.obter_ou_criar(s, update.effective_user.id)
        lista = servico_produtos.listar(s, usuario)
        linhas = [_linha_produto(p) for p in lista]
        primeiro = lista[0].id if lista else None

    if not linhas:
        await update.message.reply_text(
            "Você ainda não está acompanhando nenhum produto.\n\n"
            "Para começar, mande o comando com o link do produto:\n"
            f"{EXEMPLO_MONITORAR}",
            disable_web_page_preview=True,
        )
        return

    texto = "🔔 <b>Produtos que estou acompanhando</b>\n\n" + "\n\n".join(linhas)
    texto += (
        f"\n\nConfiro os preços a cada {intervalo_por_extenso(INTERVALO_CHECAGEM_MINUTOS)}."
        f"\nPara parar de acompanhar um, use o número dele: /parar {primeiro}"
    )
    await update.message.reply_text(
        texto, parse_mode=ParseMode.HTML, disable_web_page_preview=True
    )


async def parar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None or update.effective_user is None:
        return

    # Aceita "/parar 3" e "/parar #3"
    bruto = context.args[0].lstrip("#") if context.args else ""
    if not bruto.isdigit():
        await update.message.reply_text(
            "Me diga o número do produto que quer parar de acompanhar, por exemplo:\n"
            "/parar 1\n\n"
            "Os números aparecem em /monitores"
        )
        return

    with sessao() as s:
        usuario = usuarios.obter_ou_criar(s, update.effective_user.id)
        produto = servico_produtos.remover(s, usuario, int(bruto))
        titulo = (produto.titulo or produto.url) if produto else None

    if titulo is None:
        await update.message.reply_text(
            f"Não achei o produto #{bruto} na sua lista.\n\nVeja os números em /monitores"
        )
        return
    await update.message.reply_text(
        f"👍 Pronto, parei de acompanhar:\n{titulo}", disable_web_page_preview=True
    )


def _texto_aviso(aviso: AvisoDeQueda) -> str:
    economia = aviso.preco_anterior_centavos - aviso.preco_novo_centavos
    return (
        f"📉 <b>Baixou o preço!</b>\n\n"
        f"{escape(aviso.titulo)}\n\n"
        f"Antes: {formatar_centavos(aviso.preco_anterior_centavos)}\n"
        f"Agora: <b>{formatar_centavos(aviso.preco_novo_centavos)}</b> "
        f"(você economiza {formatar_centavos(economia)})\n\n"
        f'<a href="{escape(aviso.url, quote=True)}">Abrir na loja</a>'
    )


async def checar_precos(context: ContextTypes.DEFAULT_TYPE) -> None:
    # Roda sozinho a cada INTERVALO_CHECAGEM_MINUTOS (ver main.py)

    with sessao() as s:
        pendentes = servico_produtos.para_checar(s)

    if not pendentes:
        return
    logger.info("Checando %d produto(s)", len(pendentes))

    for indice, (produto_id, url, telegram_id) in enumerate(pendentes):
        if indice:
            await asyncio.sleep(PAUSA_ENTRE_CHECAGENS_SEGUNDOS)

        try:
            dados = await asyncio.to_thread(servico_produtos.baixar_dados, url)
            erro = None
        except ErroDeChecagem as e:
            dados, erro = None, str(e)
        except Exception:
            # Um site estranho nao pode derrubar a rodada inteira
            logger.exception("Falha inesperada checando %s", url)
            dados, erro = None, "erro inesperado ao ler a página"

        aviso = None
        with sessao() as s:
            produto = s.get(Produto, produto_id)
            if produto is None:  # foi removido enquanto checavamos
                continue
            if dados is not None and dados.preco_centavos is not None:
                aviso = servico_produtos.registrar_preco(s, produto, dados.preco_centavos)
            else:
                servico_produtos.registrar_erro(s, produto, erro or "sem preço")

        if erro:
            logger.warning("Produto #%d: %s", produto_id, erro)

        if aviso is not None:
            try:
                await context.bot.send_message(
                    telegram_id, _texto_aviso(aviso), parse_mode=ParseMode.HTML
                )
            except Forbidden:
                # A pessoa bloqueou o bot. Nao ha o que fazer
                logger.info("Usuario %d bloqueou o bot", telegram_id)
