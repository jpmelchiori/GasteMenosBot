# Modelos: as tabelas do banco descritas como classes Python.
# 1) DINHEIRO EM CENTAVOS (inteiro), nunca float.
# 2) TABELAS SEPARADAS, ligadas por CHAVE ESTRANGEIRA.


from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import(
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint
)

from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# Momento atual em UTC, com fuso explicito
def utc_atual() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    #Classe mãe. SQLALCHEMY usa ela pra registrar todas as tabelas
    pass
    
class Usuario(Base):
    __tablename__ = "usuarios"
    
    id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    
    # O id do Telegram e um numero grande, por isso BigInteger
    # unique=True: um registro por pessoa
    # index=True: toda mensagem recebida busca por este campo, e sem indice o banco varreria a tabela inteira a cada busca
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    
    nome: Mapped[str | None] = mapped_column(String(120))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_atual)
    
    gastos: Mapped[list[Gasto]] = relationship(
        back_populates="usuario", cascade="all, delete-orphan"
    )
    produtos: Mapped[list[Produto]] = relationship(
        back_populates="usuario", cascade="all, delete-orphan"
    )
    
    def __repr__(self) -> str:
        return f"<Usuario id={self.id} telegram_id={self.telegram_id}>"
    
    
class Gasto(Base):
    __tablename__ = "gastos" 
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), index=True)      
    
    
    
    
    