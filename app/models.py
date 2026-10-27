# Modelos: as tabelas do banco descritas como classes Python.
# 1) DINHEIRO EM CENTAVOS (inteiro), nunca float.
# 2) TABELAS SEPARADAS, ligadas por CHAVE ESTRANGEIRA.


from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import(  # type: ignore[reportMissingImports]
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint
)

from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship  # type: ignore[reportMissingImports]

# Momento atual em UTC, com fuso explicito
def utc_atual() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    #Classe mãe. SQLALCHEMY usa ela pra registrar todas as tabelas
    pass
    
class Usuario(Base):
    __tablename__ = "usuarios"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    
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
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), index=True)  
    
    descricao: Mapped[str] = mapped_column(String(200))
    valor_centavos: Mapped[int] = mapped_column(Integer)
    categoria: Mapped[str] = mapped_column(String(45), index=True)  
    
    
    data: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_atual, index=True)
    # data do gasto separado da data de registro, um gasto de ontem pode ser lançado hoje 
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_atual)
    usuario: Mapped[Usuario] = relationship(back_populates="gastos")
    
    @property # transforma método em atributo 
    def valor_reais(self) -> float:
        return self.valor_centavos / 100
    
    def __repr__(self) -> str:
        return f"<Gasto {self.descricao!r} {self.valor_centavos}c {self.categoria}>"
    
    #produto que o usuario vai monitorar
class Produto(Base):
    __tablename__ = "produtos"
    
    #um mesmo usuário nao consegue cadastrar a mesma URL 2 vezes
    
    __table_args__ = (UniqueConstraint("usuario_id", "url", name="uq_produto_usuario_url"),)
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), index=True)
    
    url: Mapped[str] = mapped_column(Text)
    titulo: Mapped[str | None] = mapped_column(String(150))
    
    # menor preço ja visto, é com ele que comparamos para decidir se houve queda do preço ou nõa
    # isso evita um falso alerta de queda de preço
    menor_preco_centavos: Mapped[int | None] = mapped_column(Integer)
    ultimo_preco_centavos: Mapped[int | None] = mapped_column(Integer)
    
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    
    #armazenar o erro da ultima tentativa de chegagem
    ultima_chegagem: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=utc_atual)
    ultimo_erro: Mapped[str | None] = mapped_column(Text)
    
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_atual)
    
    usuario: Mapped[Usuario] = relationship(back_populates="produtos")
    historico: Mapped[list[HistoricoProduto]] = relationship(
        back_populates="produto", cascade="all, delete-orphan")
    # O cascade="all, delete-orphan" define o que acontece com os filhos:
      # all: salvar, atualizar ou deletar o produto propaga a operação para o histórico dele.
      # delete-orphan: se um registro de histórico for removido da lista produto.historico, ele é apagado do banco. Ele não fica órfão, sem produto.
    
    def __repr__(self) -> str:
        return f"<Produto id={self.id} titulo={self.titulo!r}>"


# Cada checagem de preco vira uma linha aqui, para montar o historico do produto
class HistoricoProduto(Base):
    __tablename__ = "historico_produtos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    produto_id: Mapped[int] = mapped_column(ForeignKey("produtos.id"), index=True)

    preco_centavos: Mapped[int] = mapped_column(Integer)
    verificado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_atual)

    produto: Mapped[Produto] = relationship(back_populates="historico")

    def __repr__(self) -> str:
        return f"<HistoricoProduto produto_id={self.produto_id} {self.preco_centavos}c>"
