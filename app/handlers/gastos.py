from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes
from telegram.helpers import escape_markdown

from app.db import sessao
from app.handlers.basico import primeiro_nome, saudacao
from app.parsers.gasto import CATEGORIA_PADRAO, ErroDeParsing, formatar_centavos, parse_gasto, sem_acento
from app.services import gastos as servico_gastos
from app.services import usuarios

logger = logging.getLogger(__name__)

NOMES_MESES = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)

# O banco guarda o nome curto. Para a pessoa, mostramos este
NOMES_CATEGORIAS = {
    "alimentacao": "🍽️ Alimentação",
    "mercado": "🛒 Mercado",
    "transporte": "🚗 Transporte",
    "moradia": "🏠 Moradia",
    "saude": "💊 Saúde",
    "educacao": "📚 Educação",
    "lazer": "🎉 Lazer",
    "vestuario": "👕 Vestuário",
    "tecnologia": "💻 Tecnologia",
    "outros": "📦 Outros",
}

EXEMPLOS = "Mande o que comprou e o valor, assim:\n`almoço 32,50`\n`uber 18`"

# Um link colado sem comando tem numeros no meio (ids de produto) e viraria
# um gasto absurdo. Melhor perguntar.
LINK = re.compile(r"(https?://\S+|www\.\S+)", re.IGNORECASE)

# Conversa que nao e gasto. Comparamos sem acento e em minusculas
CUMPRIMENTOS = re.compile(
    r"^(oi+|ola|opa|eai|e ai|eae|salve|hey|hello|hi|bom dia|boa tarde|boa noite|tudo bem|blz)\b"
)
AGRADECIMENTOS = re.compile(r"^(obrigad[oa]|obg|valeu|vlw|brigad[oa]|thanks|ok|beleza)\b")


def nome_categoria(categoria: str) -> str:
    return NOMES_CATEGORIAS.get(categoria, categoria)


def _md(texto: str) -> str:
    # Texto do usuario dentro de Markdown: um "_" solto quebraria a mensagem inteira
    return escape_markdown(texto, version=1)


def _normalizar(texto: str) -> str:
    sem_pontuacao = re.sub(r"[^\w\s]", " ", sem_acento(texto.lower()))
    return " ".join(sem_pontuacao.split())


async def _responder_conversa(update: Update, texto: str) -> bool:
    # Responde mensagens sem numero que claramente nao sao gasto.
    # Devolve True se respondeu
    assert update.message is not None
    normal = _normalizar(texto)

    if CUMPRIMENTOS.match(normal):
        await update.message.reply_text(
            f"{saudacao(primeiro_nome(update))}\n\n"
            f"Quer anotar um gasto? {EXEMPLOS}\n\n"
            f"Para ver tudo o que eu faço, toque em /ajuda",
            parse_mode=ParseMode.MARKDOWN,
        )
        return True

    if AGRADECIMENTOS.match(normal):
        await update.message.reply_text("De nada! 😊 Estou por aqui quando precisar.")
        return True

    return False


async def registrar_gasto(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    #Qualquer texto que nao seja comando e tratado como gasto

    if update.message is None or update.effective_user is None:
        return

    texto = update.message.text or ""

    link = LINK.search(texto)
    if link:
        await update.message.reply_text(
            "Isso é um link 🔗\n\n"
            "Quer que eu avise quando o preço desse produto baixar? Toque e envie:\n"
            f"/monitorar {link.group(1)}",
            disable_web_page_preview=True,
        )
        return

    if not any(c.isdigit() for c in texto) and await _responder_conversa(update, texto):
        return

    try:
        parseado = parse_gasto(texto)
    except ErroDeParsing as erro: #Erro de entrada do usuario: responder com orientacao, nao logar como falha do sistema
        await update.message.reply_text(
            f"🤔 {erro}\n\n{EXEMPLOS}\n\nPara ver tudo o que eu faço: /ajuda",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    with sessao() as s:
        usuario = usuarios.obter_ou_criar(
            s, update.effective_user.id, update.effective_user.first_name
        )
        servico_gastos.registrar_gasto(s, usuario, parseado)

    linhas = [
        "✅ Anotado!",
        "",
        f"*{_md(parseado.descricao)}* - {parseado.valor_formato}",
        f"Categoria: {nome_categoria(parseado.categoria)}",
    ]
    if parseado.categoria == CATEGORIA_PADRAO:
        linhas.append("_(não reconheci a categoria pela descrição)_")
    linhas += ["", "Errou? Toque em /desfazer"]

    await update.message.reply_text("\n".join(linhas), parse_mode=ParseMode.MARKDOWN)


async def resumo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    #total do mes gasto por categoria

    if update.message is None or update.effective_user is None:
        return

    agora = datetime.now(timezone.utc)

    with sessao() as s:
        usuario = usuarios.obter_ou_criar(
            s, update.effective_user.id, update.effective_user.first_name
        )
        dados = servico_gastos.resumo_mensal(s, usuario, agora)

    media = servico_gastos.media_diaria_centavos(dados, agora)
    mes = NOMES_MESES[dados.inicio.month - 1]

    if not dados.linhas:
        await update.message.reply_text(
            f"Você ainda não anotou nenhum gasto em {mes}.\n\n{EXEMPLOS}",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    linhas = [f"📊 *Seus gastos em {mes} de {dados.inicio.year}*", ""]
    for linha in dados.linhas:
        fatia = (linha.total_centavos / dados.total_centavos) * 100
        vezes = "vez" if linha.quantidade == 1 else "vezes"
        linhas.append(
            f"{nome_categoria(linha.categoria)}: *{formatar_centavos(linha.total_centavos)}*"
            f" ({fatia:.0f}%, {linha.quantidade} {vezes})"
        )

    lancamentos = "lançamento" if dados.quantidade == 1 else "lançamentos"
    linhas += [
        "",
        f"💰 *Total:* {formatar_centavos(dados.total_centavos)} em {dados.quantidade} {lancamentos}",
        f"📅 *Média por dia:* {formatar_centavos(media)}",
        "",
        "Para ver cada lançamento: /ultimos",
    ]

    await update.message.reply_text("\n".join(linhas), parse_mode=ParseMode.MARKDOWN)


async def ultimos(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None or update.effective_user is None:
        return

    with sessao() as s:
        usuario = usuarios.obter_ou_criar(s, update.effective_user.id)
        registros = servico_gastos.ultimos(s, usuario, limite=10)

        itens = [
            (
                servico_gastos.para_local(g.data).strftime("%d/%m"),
                g.descricao,
                formatar_centavos(g.valor_centavos),
            )
            for g in registros
        ]

    if not itens:
        await update.message.reply_text(
            f"Você ainda não anotou nenhum gasto.\n\n{EXEMPLOS}",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    linhas = ["🧾 *Seus últimos lançamentos*", ""]
    linhas += [f"`{data}`  {_md(desc)} - {valor}" for data, desc, valor in itens]
    linhas += ["", "Para apagar o mais recente: /desfazer"]
    await update.message.reply_text("\n".join(linhas), parse_mode=ParseMode.MARKDOWN)


async def desfazer(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None or update.effective_user is None:
        return

    with sessao() as s:
        usuario = usuarios.obter_ou_criar(s, update.effective_user.id)
        gasto = servico_gastos.apagar_ultimo_lancamento(s, usuario)
        resposta = (
            f"🗑️ Apaguei: {gasto.descricao} - {formatar_centavos(gasto.valor_centavos)}\n\n"
            f"Se quiser, mande o gasto de novo do jeito certo."
            if gasto
            else "Você não tem nenhum gasto anotado, então não há nada para desfazer."
        )

    await update.message.reply_text(resposta)
