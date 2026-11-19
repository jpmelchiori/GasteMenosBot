# PROCESSO DE TRANSFORMAR TEXTO LIVRE EM DADOS ESTRUTURAIS

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

#VALOR MAXIMO 1 MILHÃO
VALOR_MAXIMO_CENTAVOS = 100_000_000

#Erro de entrada do usuário. diferenciar de quando o programa realmente quebra
class ErroDeParsing(ValueError):
    pass


@dataclass(frozen=True) # froze=True deixa o objeto imutavel: depois de criado, ninguem altera por acidente.
class GastoParse:
    descricao: str
    valor_centavos: int
    categoria: str

    @property
    def valor_formato(self) -> str:
        reais, centavos = divmod(self.valor_centavos, 100)
        return f"R$ {reais:,}".replace(",", ".") + f",{centavos:02d}"


# Categorizacao
# Simples e, para uso pessoal.nao entende contexto nem erro de digitacao.

CATEGORIAS: dict[str, tuple[str, ...]] = {
    "alimentacao": (
        "almoco", "janta", "jantar", "cafe", "lanche", "comida", "restaurante",
        "padaria", "pizza", "hamburguer", "burger", "sorvete", "ifood",
        "marmita", "açai", "acai", "sushi", "bar", "cerveja",
    ),
    "mercado": ("mercado", "supermercado", "feira", "hortifruti", "acougue", "atacadao"),
    "transporte": (
        "uber", "99", "taxi", "onibus", "metro", "trem", "gasolina", "alcool",
        "etanol", "combustivel", "estacionamento", "pedagio", "passagem",
    ),
    "moradia": ("aluguel", "condominio", "luz", "energia", "agua", "gas", "iptu", "internet"),
    "saude": ("farmacia", "remedio", "medico", "dentista", "exame", "plano"),
    "educacao": ("faculdade", "curso", "livro", "material", "mensalidade", "apostila"),
    "lazer": (
        "cinema", "jogo", "game", "netflix", "spotify", "show",
        "viagem", "hotel", "assinatura", "streaming",
    ),
    "vestuario": ("roupa", "camiseta", "calca", "tenis", "sapato", "meia", "jaqueta"),
    "tecnologia": (
        "celular", "notebook", "mouse", "teclado", "monitor", "fone",
        "cabo", "hd", "ssd", "pendrive",
    ),
}

CATEGORIA_PADRAO = "outros"


def sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in decomposto if unicodedata.category(c) != "Mn")

# encontra a categoria pela primeira palavra chave reconhecida
def categorizar(descricao: str) -> str:
    palavras = set(re.findall(r"[a-z0-9]+", sem_acento(descricao.lower())))
    for categoria, chaves in CATEGORIAS.items():
        for chave in chaves:
            if sem_acento(chave) in palavras:
                return categoria
    return CATEGORIA_PADRAO


#CAPTURA QUALQUER VALOR QUE COMECE COM DIGITO . OU ,
CANDIDATO_VALOR = re.compile(r"(?:r\$\s*)?(\d[\d.,]*)", re.IGNORECASE)


# Retorna None se o formato nao fizer sentido
# tem os dois sinais  -> "." e milhar, "," e decimal (padrao BR)
#tem so um sinal e sobram 3 digitos depois dele -> milhar (1.250)
#tem so um sinal e sobram 1 ou 2 digitos        -> decimal (32,5)
def para_centavos(bruto:str) -> int | None:
    texto = bruto.strip()
    if not texto:
        return None

    tem_ponto = "." in texto
    tem_virgula = "," in texto

    if tem_ponto and tem_virgula:

        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace("." , "").replace(",", ".")
        else:
            texto = texto.replace(",","")
    elif tem_virgula:
        depois = texto.rsplit(",", 1)[1]
        texto = texto.replace(",", "") if len(depois) == 3 else texto.replace(",",".")

    elif tem_ponto:
        depois = texto.rsplit(".", 1)[1]
        if len(depois) == 3:
            texto = texto.replace(".", "")

    if texto.count(".") > 1 or "," in texto:
        return None #qualquer sinal sobrando returna none

    try:
        valor = Decimal(texto)
    except InvalidOperation:
        return None

    if valor <= 0:
        return None

    # Multiplica em Decimal e so depois vira int
    centavos = int((valor * 100).to_integral_value())
    return centavos or None



def parse_gasto(mensagem: str) -> GastoParse:
    """
    Interpreta uma mensagem como "almoco 32,50"

    Aceita o valor em qualquer posicao ("32,50 almoco" funciona igual).
    Levanta ErroDeParsing quando nao da para interpretar com seguranca.
    """

    texto = (mensagem or "").strip()
    if not texto:
        raise ErroDeParsing("A mensagem veio vazia.")


    achados = [
        (m.start(), m.end(), m.group(1))
        for m in CANDIDATO_VALOR.finditer(texto)
    ]

    validos = [(ini, fim, c) for ini, fim, c in achados if para_centavos(c) is not None]

    if not validos:
        raise ErroDeParsing(
            "Não encontrei o valor do gasto nessa mensagem."
        )


    # tratamento de ambiguidade, fazer recusa de valores ambiguos
    if len(validos) > 1:
        encontrados = ", ".join(c for _, _, c in validos)
        raise ErroDeParsing(
            f"Encontrei mais de um número ({encontrados}) e não sei qual deles é o valor. "
            "Use só um número por mensagem."
        )

    inicio, fim, bruto = validos[0]
    centavos = para_centavos(bruto)
    assert centavos is not None #garantido pelo filtro

    if centavos > VALOR_MAXIMO_CENTAVOS:
        raise ErroDeParsing(
            "Esse valor passa de R$ 1.000.000. Confere se digitou certo?"
        )


    descricao = (texto[:inicio] + " " + texto[fim:])
    descricao = re.sub(r"(?i)\br\$\b", " ", descricao) # retira $ solto
    descricao = re.sub(r"[^\w\sÁ-ÿ-]", " ", descricao) # tira pontuacao
    descricao = re.sub(r"\s+", " ", descricao).strip()    # retira espaços duplicados

    if not descricao:
        raise ErroDeParsing(
            "Faltou dizer com o que foi o gasto."
        )

    descricao = descricao[:200] #limita tamanho da coluna no banco. evito erro em producao

    return GastoParse(
        descricao=descricao,
        valor_centavos=centavos,
        categoria=categorizar(descricao),
    )


def valor_para_centavos(bruto: str) -> int | None:
    return para_centavos(bruto)



def formatar_centavos(centavos: int) -> str:
# Formata centavos no padrao br

    negativo = centavos < 0
    reais, resto = divmod(abs(centavos), 100)
    inteiro = f"{reais:,}".replace(",", ".")
    return f"{'-' if negativo else ''}R$ {inteiro},{resto:02d}"