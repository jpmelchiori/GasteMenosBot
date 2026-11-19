# Abre a pagina num Chromium de verdade (sem janela) e devolve o HTML final.
#
# E a segunda tentativa: so roda quando a requisicao simples falhou, porque
# e bem mais lenta (~3-5 s) e pesada. Resolve sites que montam o preco por
# JavaScript e alguns que recusam qualquer coisa que nao seja navegador.
#
# Precisa do Chromium baixado uma vez:
#   .\.venv\Scripts\python.exe -m playwright install chromium

from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

TIMEOUT_MS = 30_000
# Depois do HTML chegar, espera os scripts da pagina buscarem o preco.
# "networkidle" nunca chega em site com rastreador rodando, entao tem teto.
ESPERA_REDE_MS = 8_000

# Imagem, video e fonte nao tem preco: nao baixar deixa tudo mais rapido
RECURSOS_IGNORADOS = {"image", "media", "font"}


@dataclass(frozen=True)
class PaginaAberta:
    status: int
    url_final: str
    html: str


class NavegadorIndisponivel(Exception):
    pass


def abrir(url: str) -> PaginaAberta:
    # Bloqueante. Nos handlers roda dentro de asyncio.to_thread, e a API sync
    # do Playwright funciona la porque aquela thread nao tem loop rodando
    try:
        from playwright.sync_api import Error as ErroPlaywright
        from playwright.sync_api import TimeoutError as TempoEsgotado
        from playwright.sync_api import sync_playwright
    except ImportError as erro:
        raise NavegadorIndisponivel("playwright não está instalado") from erro

    with sync_playwright() as p:
        try:
            navegador = p.chromium.launch(headless=True)
        except ErroPlaywright as erro:
            # Normalmente: esqueceram o "playwright install chromium"
            raise NavegadorIndisponivel(str(erro).splitlines()[0]) from erro

        try:
            contexto = navegador.new_context(locale="pt-BR", timezone_id="America/Sao_Paulo")
            pagina = contexto.new_page()
            pagina.route(
                "**/*",
                lambda rota: rota.abort()
                if rota.request.resource_type in RECURSOS_IGNORADOS
                else rota.continue_(),
            )

            resposta = pagina.goto(url, wait_until="domcontentloaded", timeout=TIMEOUT_MS)
            try:
                pagina.wait_for_load_state("networkidle", timeout=ESPERA_REDE_MS)
            except TempoEsgotado:
                pass  # segue com o que carregou

            return PaginaAberta(
                status=resposta.status if resposta else 200,
                url_final=pagina.url,
                html=pagina.content(),
            )
        finally:
            navegador.close()
