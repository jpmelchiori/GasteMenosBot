# regras de negocio dos gastos - registrar, resumir, deletar

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import FUSO
from app.models import Gasto, Usuario
from app.parsers.gasto import GastoParse

@dataclass(frozen=True)
class LinhaResumo:
    categoria: str
    total_centavos: int
    quantidade: int
    
    
@dataclass(frozen=True)
class Resumo:
    inicio: datetime
    fim: datetime
    linhas: tuple[LinhaResumo, ...]

    @property
    def total_centavos(self) -> int:
        return sum(linha.total_centavos for linha in self.linhas)

    @property
    def quantidade(self) -> int:
        return sum(linha.quantidade for linha in self.linhas)


def registrar_gasto(sessao: Session, usuario: Usuario, parseado: GastoParse) -> Gasto:
    # Grava um gasto já interpretado pelo parser

    gasto = Gasto(
        usuario_id=usuario.id,
        descricao=parseado.descricao,
        valor_centavos=parseado.valor_centavos,
        categoria=parseado.categoria,
    )
    sessao.add(gasto)
    sessao.flush()
    return gasto


def para_local(momento: datetime) -> datetime:
    # O SQLite devolve datas sem fuso. Elas foram gravadas em UTC.
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento.astimezone(FUSO)


def _inicio_do_mes(referencia: datetime) -> datetime:
    # O mes vira a meia-noite do horario local, nao do UTC
    local = para_local(referencia)
    return local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _inicio_do_mes_seguinte(referencia: datetime) -> datetime:
    # Calcular o último dia exige saber se o mês tem 28, 29, 30 ou 31 dias.
    # Por isso usamos o início do mês seguinte.

    inicio = _inicio_do_mes(referencia)
    if inicio.month == 12:
        return inicio.replace(year=inicio.year + 1, month=1)
    return inicio.replace(month=inicio.month + 1)


def resumo_mensal(
    sessao: Session, usuario: Usuario, referencia: datetime | None = None
) -> Resumo:
    # Soma os gastos do mês agrupados por categoria

    referencia = referencia or datetime.now(timezone.utc)
    inicio = _inicio_do_mes(referencia)
    fim = _inicio_do_mes_seguinte(referencia)

    consulta = (
        select(
            Gasto.categoria,
            func.sum(Gasto.valor_centavos),
            func.count(Gasto.id),
        )
        .where(
            Gasto.usuario_id == usuario.id,
            # O banco guarda UTC, entao a comparacao tambem precisa ser em UTC
            Gasto.data >= inicio.astimezone(timezone.utc),
            Gasto.data < fim.astimezone(timezone.utc),
        )
        .group_by(Gasto.categoria)
        .order_by(func.sum(Gasto.valor_centavos).desc())
    )

    linhas = tuple(
        LinhaResumo(categoria=cat, total_centavos=int(total or 0), quantidade=int(qtd))
        for cat, total, qtd in sessao.execute(consulta).all()
    )
    return Resumo(inicio=inicio, fim=fim, linhas=linhas)

def ultimos(sessao: Session, usuario: Usuario, limite: int = 10) -> list[Gasto]:
    #ultimos gastos lançados do mais recente ao mais antigo

    consulta = (
        select(Gasto)
        .where(Gasto.usuario_id == usuario.id)
        .order_by(Gasto.criado_em.desc(), Gasto.id.desc())  # id desempata lancamentos no mesmo instante
        .limit(limite)
    )
    return list(sessao.scalars(consulta))


def apagar_ultimo_lancamento(sessao: Session, usuario:Usuario) -> Gasto | None:
    
    consulta = (
        select(Gasto)
        .where(Gasto.usuario_id == usuario.id)
        .order_by(Gasto.criado_em.desc(), Gasto.id.desc())  # id desempata lancamentos no mesmo instante
        .limit(1)
    )
    gasto = sessao.scalar(consulta)
    if gasto is None:
        return None
    sessao.delete(gasto)
    return gasto


def apagar_todos_gastos(sessao:Session, usuario:Usuario) -> int:
    resultado = sessao.execute(delete(Gasto).where(Gasto.usuario_id == usuario.id))
    return int(resultado.rowcount or 0)



def media_diaria_centavos(resumo: Resumo, hoje: datetime | None = None) -> int:
    hoje = hoje or datetime.now(timezone.utc)
    dias = max((hoje - resumo.inicio) / timedelta(days = 1), 1.0)
    return int(resumo.total_centavos / dias)


    