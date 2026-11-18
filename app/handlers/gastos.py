from __future__ import annotations

import logging
from datetime import datetime, timezone

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from app.db import sessao
from app.parsers.gasto import ErroDeParsing, formatar_centavos, parse_gasto
from app.services import gastos as servico_gastos
from app.services import usuarios

logger = logging.getLogger(__name__)

NOMES_MESES = (
    "janeiro", "fevereiro", "marco", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)

async def registrar_gasto(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    #Qualquer texto que nao seja comando e tratado como gasto

    if update.message is None or update.effective_user is None:
        return
    
    texto = update.message.text or ""
    
    try:
        parseado = parse_gasto(texto)
    except ErroDeParsing as erro: #Erro de entrada do usuario: responder com orientacao, nao logar como falha do sistema
        await update.message.reply_text(str(erro), parse_mode=ParseMode.MARKDOWN)    
        return
    
    with sessao() as s:
        usuario = usuarios.obter_ou_criar(
            s, update.effective_user.id, update.effective_user.first_name
        )
        servico_gastos.registrar(s, usuario, parseado)
        
    await update.message.reply_text(
        f"Anotado: *{parseado.categoria}* - {parseado.valor_formatado}\n"
        f"Categoria: _{parseado.categoria}_",
        parse_mode=ParseMode.MARKDOWN
    )    
    
    
    
async def resumo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    #total do mes gasto por categoria
    
    if update.message is None or update.effective_user is None:
        return
    
    agora = datetime.now(timezone.utc)
    
    with sessao as s:
        usuario = usuarios.obter_ou_criar(
            s, update.effective_user.id, update.effective_user.first_name
        )    
        dados = servico_gastos.resumo_mensal(s, usuario, agora)
        media = servico_gastos.media_diaria_centavos(dados , agora)
        
        mes = NOMES_MESES[dados.inicio.month - 1]
        
        if not dados.linhas:
            await update.message.reply_text(
                f"Nenhum gasto registrado em {mes}. Mande algo como 'almoço 32,40'",
                parse_mode=ParseMode.MARKDOWN            
            )
            return
        
        linhas = [f"Resumo de {mes} de {dados.inicio.year}*", ""]
        for linha in linhas:
            
            fatia = (linhas.total_centavos / dados.total_centavos) * 100
            linhas.append(
                f"`{formatar_centavos(linhas.total_centavos):>14}` "
                f"`{linha.categoria} ({linha.quantidade}x, {fatia:.0f}%)"
            )
            
        linhas += [
        "",
        f"*Total:* {formatar_centavos(dados.total_centavos)} em {dados.quantidade} lancamentos",
        f"*Media por dia:* {formatar_centavos(media)}",
    ]

    await update.message.reply_text("\n".join(linhas), parse_mode=ParseMode.MARKDOWN)    
            
            