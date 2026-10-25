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

from app.db import sessao
from app.services import usuarios

TEXTO_AJUDA = """\
*Assistente pessoal*

*Gastos*
Mande o gasto direto, sem comando:
`almoco 32,50`
`uber 18`
`mercado 1.250,90`

A categoria e descoberta pela descricao.

/resumo - total do mês por categoria
/ultimos - últimos 10 lançamentos
/desfazer - apaga o último lançamento

*Monitor de precos*
/monitorar <link> - passa a acompanhar o preço
/monitores - lista o que esta sendo acompanhado
/parar <numero> - para de acompanhar um item

Eu aviso quando o preco ficar abaixo do menor valor que ja vi.

/ajuda - mostra esta mensagem
"""

# Primeira interação, cria o nome do usuário no banco e se apresenta
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user is None or update.message is None:
        return

    # effective_user.first_name pode ser None em contas sem nome
    nome = update.effective_user.first_name or update.effective_user.username
    
    with sessao() as s:
        usuarios.obter_ou_criar(s, update.effective_user.id, nome)
        
    saudacao = f"Olá, {nome}!" if nome else "Olá"
    
    await update.message.reply_text(
        f"{saudacao}\n\n{TEXTO_AJUDA}",
        parse_mode=ParseMode.MARKDOWN,
        disable_web_page_preview=True,
    )
    
async def ajuda(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None:
        return
    await update.message.reply_text(
        TEXTO_AJUDA, parse_mode=ParseMode.MARKDOWN, disable_web_page_preview = True
    )
