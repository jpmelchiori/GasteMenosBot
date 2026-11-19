# Simula mensagens chegando nos handlers, sem falar com o Telegram de verdade.
# Pega erro de digitacao, atributo errado e Markdown/HTML quebrado.

import asyncio
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from telegram.constants import ParseMode

from app.handlers import basico, gastos, monitor
from app.parsers.preco import DadosPagina
from app.services.produtos import ErroDeChecagem


@pytest.fixture(autouse=True)
def banco_de_teste(sessao, monkeypatch):
    # Os handlers abrem "with sessao() as s". Aqui todos usam o banco em memoria
    @contextmanager
    def sessao_fake():
        yield sessao
        sessao.flush()

    for modulo in (basico, gastos, monitor):
        monkeypatch.setattr(modulo, "sessao", sessao_fake)


class Conversa:
    """Guarda o que o bot respondeu."""

    def __init__(self, nome: str = "Ana"):
        self.nome = nome
        self.respostas: list[tuple[str, dict]] = []

    def _registrar(self, texto, **kwargs):
        self.respostas.append((texto, kwargs))
        return SimpleNamespace(edit_text=AsyncMock(side_effect=self._registrar))

    def update(self, texto: str):
        mensagem = SimpleNamespace(text=texto, reply_text=AsyncMock(side_effect=self._registrar))
        return SimpleNamespace(
            message=mensagem,
            effective_message=mensagem,
            effective_user=SimpleNamespace(id=111, first_name=self.nome, username="ana"),
        )

    def mandar(self, handler, texto: str, args=None) -> str:
        context = SimpleNamespace(args=args if args is not None else texto.split()[1:])
        asyncio.run(handler(self.update(texto), context))
        return self.respostas[-1][0]


def _sem_markdown_quebrado(texto: str, opcoes: dict):
    # Markdown v1: * _ ` precisam vir em pares, senao o Telegram recusa a mensagem
    if opcoes.get("parse_mode") == ParseMode.MARKDOWN:
        limpo = texto.replace("\\_", "").replace("\\*", "").replace("\\`", "")
        for simbolo in "*_`":
            assert limpo.count(simbolo) % 2 == 0, f"{simbolo!r} sem par em: {texto!r}"


def test_fluxo_de_gastos():
    c = Conversa()
    assert "Olá, Ana" in c.mandar(basico.start, "/start")

    assert "Anotado" in c.mandar(gastos.registrar_gasto, "almoco 32,50")
    assert "Anotado" in c.mandar(gastos.registrar_gasto, "pao_de_queijo 8")
    assert "Anotado" in c.mandar(gastos.registrar_gasto, "uber 18")
    assert "Quer anotar um gasto" in c.mandar(gastos.registrar_gasto, "oi tudo bem")
    assert "/monitorar" in c.mandar(gastos.registrar_gasto, "https://loja.com/MLB-123456")

    resumo = c.mandar(gastos.resumo, "/resumo")
    assert "Alimentação" in resumo and "R$ 58,50" in resumo

    ultimos = c.mandar(gastos.ultimos, "/ultimos")
    assert "uber" in ultimos and "almoco" in ultimos

    assert "uber" in c.mandar(gastos.desfazer, "/desfazer")
    assert "R$ 40,50" in c.mandar(gastos.resumo, "/resumo")

    for texto, opcoes in c.respostas:
        _sem_markdown_quebrado(texto, opcoes)


def test_listas_vazias():
    c = Conversa()
    assert "não anotou nenhum gasto" in c.mandar(gastos.resumo, "/resumo")
    assert "não anotou nenhum gasto" in c.mandar(gastos.ultimos, "/ultimos")
    assert "nada para desfazer" in c.mandar(gastos.desfazer, "/desfazer")
    assert "nenhum produto" in c.mandar(monitor.monitores, "/monitores")


def test_fluxo_do_monitor(monkeypatch):
    precos = iter([19990, 19990, 15990])
    monkeypatch.setattr(
        monitor.servico_produtos,
        "baixar_dados",
        lambda url: DadosPagina("Fone <JBL> & cia", next(precos)),
    )
    c = Conversa()

    assert "junto com o link" in c.mandar(monitor.monitorar, "/monitorar")
    assert "não parece um link" in c.mandar(monitor.monitorar, "/monitorar loja.com")

    resposta = c.mandar(monitor.monitorar, "/monitorar https://loja.com/fone")
    assert "R$ 199,90" in resposta and "&lt;JBL&gt;" in resposta  # HTML escapado

    lista = c.mandar(monitor.monitores, "/monitores")
    assert "#1" in lista and "R$ 199,90" in lista

    # Checagem periodica: mesmo preco nao avisa, queda avisa
    bot = SimpleNamespace(send_message=AsyncMock())
    contexto_job = SimpleNamespace(bot=bot)
    asyncio.run(monitor.checar_precos(contexto_job))
    bot.send_message.assert_not_called()

    asyncio.run(monitor.checar_precos(contexto_job))
    bot.send_message.assert_called_once()
    destino, texto = bot.send_message.call_args.args
    assert destino == 111
    assert "R$ 199,90" in texto and "R$ 159,90" in texto

    assert "Não achei" in c.mandar(monitor.parar, "/parar 99")
    assert "Me diga o número" in c.mandar(monitor.parar, "/parar abc")
    assert "parei de acompanhar" in c.mandar(monitor.parar, "/parar #1")
    assert "nenhum produto" in c.mandar(monitor.monitores, "/monitores")


def test_site_que_falha(monkeypatch):
    def falha(url):
        raise ErroDeChecagem("o site bloqueou a consulta (HTTP 403)", tentar_navegador=True)

    monkeypatch.setattr(monitor.servico_produtos, "baixar_dados", falha)
    c = Conversa()
    resposta = c.mandar(monitor.monitorar, "/monitorar https://loja.com/x")
    assert "bloqueou" in resposta and "Kabum" in resposta  # sugere lojas que funcionam
    assert "nenhum produto" in c.mandar(monitor.monitores, "/monitores")


@pytest.mark.parametrize("mensagem", ["Olá", "oi", "oii!", "Bom dia", "boa noite, tudo bem?", "e aí"])
def test_cumprimento_nao_vira_erro(mensagem):
    c = Conversa()
    resposta = c.mandar(gastos.registrar_gasto, mensagem)
    assert "Olá, Ana" in resposta and "Quer anotar um gasto" in resposta
    assert "Não encontrei" not in resposta


@pytest.mark.parametrize("mensagem", ["obrigado", "Valeu!", "vlw"])
def test_agradecimento(mensagem):
    assert "De nada" in Conversa().mandar(gastos.registrar_gasto, mensagem)


def test_texto_sem_valor_explica_o_formato():
    resposta = Conversa().mandar(gastos.registrar_gasto, "cinema")
    assert "Não encontrei o valor" in resposta and "almoço 32,50" in resposta


def test_categoria_desconhecida_avisa():
    c = Conversa()
    resposta = c.mandar(gastos.registrar_gasto, "presente 50")
    assert "Outros" in resposta and "não reconheci" in resposta
    _sem_markdown_quebrado(*c.respostas[-1])


def test_nome_com_underline_nao_quebra_o_markdown():
    c = Conversa(nome="joao_pedro")
    c.mandar(basico.start, "/start")
    c.mandar(gastos.registrar_gasto, "oi")
    for texto, opcoes in c.respostas:
        _sem_markdown_quebrado(texto, opcoes)


def test_ajuda_tem_markdown_valido():
    c = Conversa()
    c.mandar(basico.ajuda, "/ajuda")
    _sem_markdown_quebrado(*c.respostas[-1])
