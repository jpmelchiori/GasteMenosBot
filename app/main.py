import logging

from telegram import Update  # pyright: ignore[reportMissingImports]
from telegram.ext import Application, CommandHandler  # pyright: ignore[reportMissingImports]

from app.config import TELEGRAM_TOKEN
from app.db import criar_tabelas
from app.handlers import basico

logging.basicConfig(
    format="%(asctime)s %(levelname)-8s %(name)s - %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


async def pos_inicializacao(application: Application) -> None:
    await application.bot.delete_webhook(drop_pending_updates=True)
    eu = await application.bot.get_me()
    logger.info("Bot conectado como @%s", eu.username)


def montar_aplicacao() -> Application:
    application = (
        Application.builder()
        .token(TELEGRAM_TOKEN)
        .post_init(pos_inicializacao)
        .build()
    )

    application.add_handler(CommandHandler("start", basico.start))
    application.add_handler(CommandHandler(["ajuda", "help"], basico.ajuda))

    return application


def main() -> None:
    criar_tabelas()
    application = montar_aplicacao()
    logger.info("Iniciando polling (Ctrl+C para parar)")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()