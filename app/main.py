import logging
from datetime import timedelta

from telegram import BotCommand, Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from app.config import INTERVALO_CHECAGEM_MINUTOS, TELEGRAM_TOKEN
from app.db import criar_tabelas
from app.handlers import basico, gastos, monitor

logging.basicConfig(
    format="%(asctime)s %(levelname)-8s %(name)s - %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

# Aparecem no menu "/" do Telegram: da para tocar em vez de digitar
COMANDOS = [
    BotCommand("resumo", "Total do mês por categoria"),
    BotCommand("ultimos", "Últimos 10 gastos"),
    BotCommand("desfazer", "Apaga o último gasto"),
    BotCommand("monitorar", "Acompanhar o preço de um link"),
    BotCommand("monitores", "Produtos acompanhados"),
    BotCommand("parar", "Parar de acompanhar um produto"),
    BotCommand("ajuda", "Como usar"),
]


async def pos_inicializacao(application: Application) -> None:
    await application.bot.delete_webhook(drop_pending_updates=True)
    await application.bot.set_my_commands(COMANDOS)
    eu = await application.bot.get_me()
    logger.info("Bot conectado como @%s", eu.username)


async def ao_erro(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    # Sem isto, um erro num handler so aparece no terminal e a pessoa fica sem resposta
    logger.error("Erro tratando update", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message is not None:
        await update.effective_message.reply_text(
            "😕 Algo deu errado do meu lado, não foi culpa sua. Tenta de novo daqui a pouco."
        )


def montar_aplicacao() -> Application:
    application = (
        Application.builder()
        .token(TELEGRAM_TOKEN)
        .post_init(pos_inicializacao)
        .build()
    )

    application.add_handler(CommandHandler("start", basico.start))
    application.add_handler(CommandHandler(["ajuda", "help"], basico.ajuda))

    application.add_handler(CommandHandler("resumo", gastos.resumo))
    application.add_handler(CommandHandler("ultimos", gastos.ultimos))
    application.add_handler(CommandHandler("desfazer", gastos.desfazer))

    application.add_handler(CommandHandler("monitorar", monitor.monitorar))
    application.add_handler(CommandHandler("monitores", monitor.monitores))
    application.add_handler(CommandHandler("parar", monitor.parar))

    # Sempre por ultimo: se viesse antes, engoliria os comandos acima.
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, gastos.registrar_gasto)
    )

    application.add_error_handler(ao_erro)

    # Primeira rodada 1 minuto depois de ligar, depois a cada intervalo
    application.job_queue.run_repeating(
        monitor.checar_precos,
        interval=timedelta(minutes=INTERVALO_CHECAGEM_MINUTOS),
        first=timedelta(minutes=1),
        name="checar_precos",
    )

    return application


def main() -> None:
    criar_tabelas()
    application = montar_aplicacao()
    logger.info(
        "Iniciando polling, checando precos a cada %d min (Ctrl+C para parar)",
        INTERVALO_CHECAGEM_MINUTOS,
    )
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
