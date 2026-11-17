# regras de negocio dos gastos - registrar, resumir, deletar

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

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
    
    def registrar(sessao: Session, usuario: Usuario, parseado: GastoParse) -> Gasto:
        #Grava um gasto já interpretado pelo parser
        
        gasto = Gasto(
                usuario_id=usuario.id,
                descricao=parseado.descricao,
                valor_centavos=parseado.valor_centavos,
                categoria=parseado.categoria,
        )
        sessao.add(gasto)
        sessao.flush()
        return gasto
    
def _inicio_do_mes(referencia: datetime) -> datetime:
            return referencia.replace(day=1, hour=0, minuto=0, second=0, microsecond=0)
    
    
def _inicio_do_mes_seguinte(referencia:datetime) -> datetime:
        # calcular o ultimo dia exige saber se o mes tem 28, 29, 30 ou 31 dias. por isso usamos o inicio do mes seguinte
        
        inicio = _inicio_do_mes(referencia)
        if inicio.month == 12:
            return inicio.replace(year=inicio.year + 1, month=1)      
        return inicio.replace(month=inicio.month + 1)
    
     
            