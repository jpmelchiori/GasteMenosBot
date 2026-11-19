import pytest

from app.parsers.gasto import ErroDeParsing, formatar_centavos, parse_gasto


@pytest.mark.parametrize(
    "mensagem, descricao, centavos, categoria",
    [
        ("almoco 32,50", "almoco", 3250, "alimentacao"),
        ("32,50 almoco", "almoco", 3250, "alimentacao"),
        ("uber 18", "uber", 1800, "transporte"),
        ("mercado 1.250,90", "mercado", 125090, "mercado"),
        ("aluguel R$ 1.500", "aluguel", 150000, "moradia"),
        ("Almoço 12,5", "Almoço", 1250, "alimentacao"),
        ("presente mae 80", "presente mae", 8000, "outros"),
    ],
)
def test_entende_gastos(mensagem, descricao, centavos, categoria):
    gasto = parse_gasto(mensagem)
    assert gasto.descricao == descricao
    assert gasto.valor_centavos == centavos
    assert gasto.categoria == categoria


@pytest.mark.parametrize(
    "mensagem",
    ["", "   ", "oi tudo bem", "32,50", "a 10 b 20", "carro 2000000"],
)
def test_recusa_o_que_nao_da_para_interpretar(mensagem):
    with pytest.raises(ErroDeParsing):
        parse_gasto(mensagem)


def test_formata_em_reais():
    assert formatar_centavos(125090) == "R$ 1.250,90"
    assert formatar_centavos(5) == "R$ 0,05"
    assert parse_gasto("cafe 5").valor_formato == "R$ 5,00"
