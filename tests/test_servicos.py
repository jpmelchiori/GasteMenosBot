from datetime import datetime, timezone

import pytest

from app.models import Gasto, Usuario
from app.parsers.gasto import parse_gasto
from app.parsers.preco import DadosPagina
from app.services import gastos, produtos
from app.services.produtos import ErroDeChecagem


def _gasto(sessao, usuario, texto, quando):
    g = gastos.registrar_gasto(sessao, usuario, parse_gasto(texto))
    g.data = quando
    sessao.flush()
    return g


# ---------- gastos ----------

def test_resumo_soma_por_categoria(sessao, usuario):
    nov = datetime(2026, 11, 10, 15, tzinfo=timezone.utc)
    _gasto(sessao, usuario, "almoco 30", nov)
    _gasto(sessao, usuario, "jantar 20", nov)
    _gasto(sessao, usuario, "uber 15", nov)

    resumo = gastos.resumo_mensal(sessao, usuario, nov)

    assert resumo.total_centavos == 6500
    assert resumo.quantidade == 3
    assert resumo.linhas[0].categoria == "alimentacao"
    assert resumo.linhas[0].total_centavos == 5000


def test_mes_segue_o_horario_de_brasilia(sessao, usuario):
    # 01/11 01:00 UTC ainda e 31/10 22:00 em Brasilia: conta em outubro
    _gasto(sessao, usuario, "pizza 50", datetime(2026, 11, 1, 1, tzinfo=timezone.utc))

    outubro = gastos.resumo_mensal(sessao, usuario, datetime(2026, 10, 20, tzinfo=timezone.utc))
    novembro = gastos.resumo_mensal(sessao, usuario, datetime(2026, 11, 20, tzinfo=timezone.utc))

    assert outubro.total_centavos == 5000
    assert novembro.total_centavos == 0


def test_resumo_nao_mistura_usuarios(sessao, usuario):
    outro = Usuario(telegram_id=222)
    sessao.add(outro)
    sessao.flush()
    agora = datetime.now(timezone.utc)
    _gasto(sessao, outro, "cinema 40", agora)

    assert gastos.resumo_mensal(sessao, usuario, agora).linhas == ()


def test_desfazer_apaga_o_ultimo(sessao, usuario):
    gastos.registrar_gasto(sessao, usuario, parse_gasto("cafe 5"))
    gastos.registrar_gasto(sessao, usuario, parse_gasto("lanche 12"))
    sessao.flush()

    apagado = gastos.apagar_ultimo_lancamento(sessao, usuario)
    sessao.flush()

    assert apagado.descricao == "lanche"
    assert [g.descricao for g in gastos.ultimos(sessao, usuario)] == ["cafe"]
    assert gastos.apagar_ultimo_lancamento(sessao, usuario).descricao == "cafe"
    sessao.flush()
    assert gastos.apagar_ultimo_lancamento(sessao, usuario) is None


# ---------- produtos ----------

def _produto(sessao, usuario, preco=10000, url="https://loja.com/p/1"):
    return produtos.adicionar(sessao, usuario, url, DadosPagina("Fone", preco))


def test_primeiro_preco_vira_referencia(sessao, usuario):
    p = _produto(sessao, usuario, 10000)
    assert p.menor_preco_centavos == 10000
    assert p.ultimo_preco_centavos == 10000
    assert len(p.historico) == 1


def test_avisa_so_quando_fica_abaixo_do_menor(sessao, usuario):
    p = _produto(sessao, usuario, 10000)

    assert produtos.registrar_preco(sessao, p, 10000) is None  # igual
    assert produtos.registrar_preco(sessao, p, 12000) is None  # subiu

    aviso = produtos.registrar_preco(sessao, p, 9000)  # caiu
    assert aviso is not None
    assert (aviso.preco_anterior_centavos, aviso.preco_novo_centavos) == (10000, 9000)

    # Voltou a subir e desceu de novo para 9000: ja avisamos esse valor
    assert produtos.registrar_preco(sessao, p, 11000) is None
    assert produtos.registrar_preco(sessao, p, 9000) is None
    assert p.menor_preco_centavos == 9000


def test_erro_fica_registrado_e_some_no_proximo_sucesso(sessao, usuario):
    p = _produto(sessao, usuario)
    produtos.registrar_erro(sessao, p, "o site bloqueou")
    assert p.ultimo_erro == "o site bloqueou"
    produtos.registrar_preco(sessao, p, 10000)
    assert p.ultimo_erro is None


def test_nao_cadastra_o_mesmo_link_duas_vezes(sessao, usuario):
    _produto(sessao, usuario)
    with pytest.raises(ErroDeChecagem):
        _produto(sessao, usuario)


def test_parar_so_remove_o_proprio_produto(sessao, usuario):
    outro = Usuario(telegram_id=222)
    sessao.add(outro)
    sessao.flush()
    p = _produto(sessao, usuario)

    assert produtos.remover(sessao, outro, p.id) is None
    assert produtos.remover(sessao, usuario, p.id) is not None
    sessao.flush()
    assert produtos.listar(sessao, usuario) == []


def test_para_checar_traz_o_telegram_do_dono(sessao, usuario):
    p = _produto(sessao, usuario)
    assert produtos.para_checar(sessao) == [(p.id, p.url, 111)]


@pytest.mark.parametrize(
    "texto, valido",
    [
        ("https://www.kabum.com.br/produto/123", True),
        ("http://loja.com", True),
        ("loja.com/produto", False),
        ("ftp://loja.com", False),
        ("almoco 30", False),
    ],
)
def test_link_valido(texto, valido):
    assert produtos.link_valido(texto) is valido
