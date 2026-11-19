"""
Handlers basicos: /start e /ajuda.

Os dois parametros:
- update: o que chegou (mensagem, quem mandou, quando).
- context: o que voce pode fazer (bot para enviar mensagem, job_queue para
  agendar, bot_data/user_data para guardar estado em memoria).

"""
from __future__ import annotations

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes
from telegram.helpers import escape_markdown

from app.db import sessao
from app.services import usuarios

TEXTO_AJUDA = """\
💸 *Anotar um gasto*
É só me mandar o que você comprou e quanto custou, sem comando nenhum:
`almoço 32,50`
`uber 18`
`mercado 1.250,90`
Eu descubro a categoria sozinho.

📊 *Ver seus gastos*
/resumo - quanto você gastou no mês, por categoria
/ultimos - seus 10 últimos lançamentos
/desfazer - apaga o último lançamento (se errou)

🔔 *Avisar quando um preço baixar*
/monitorar <link> - começo a acompanhar um produto
/monitores - o que estou acompanhando
/parar <número> - paro de acompanhar um produto

Eu confiro o preço de tempos em tempos e te aviso quando ficar mais barato do que eu já vi.
Funciona bem em Kabum, Pichau, Terabyte, Amazon e Americanas. Mercado Livre e Magazine Luiza bloqueiam robôs.

💡 Toque no botão *Menu* (ou digite /) para ver todos os comandos."""


def primeiro_nome(update: Update) -> str | None:
    usuario = update.effective_user
    if usuario is None:
        return None
    # first_name pode ser None em contas sem nome
    return usuario.first_name or usuario.username


def saudacao(nome: str | None) -> str:
    # Nome dentro de Markdown: "joao_pedro" quebraria a mensagem inteira
    return f"Olá, {escape_markdown(nome, version=1)}! 👋" if nome else "Olá! 👋"


# Primeira interação, cria o nome do usuário no banco e se apresenta
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user is None or update.message is None:
        return

    nome = primeiro_nome(update)

    with sessao() as s:
        usuarios.obter_ou_criar(s, update.effective_user.id, nome)

    await update.message.reply_text(
        f"{saudacao(nome)} Eu cuido dos seus gastos e fico de olho em preços para você.\n\n"
        f"{TEXTO_AJUDA}",
        parse_mode=ParseMode.MARKDOWN,
        disable_web_page_preview=True,
    )

async def ajuda(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None:
        return
    await update.message.reply_text(
        TEXTO_AJUDA, parse_mode=ParseMode.MARKDOWN, disable_web_page_preview = True
    )
