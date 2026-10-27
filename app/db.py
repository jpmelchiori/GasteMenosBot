# Conexao com o banco e a sessao usada pelos handlers.

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine  # type: ignore[reportMissingImports]
from sqlalchemy.orm import Session, sessionmaker  # type: ignore[reportMissingImports]

from app.config import DATABASE_URL
from app.models import Base

engine = create_engine(DATABASE_URL)

# expire_on_commit=False: os objetos continuam legiveis depois do commit
SessaoLocal = sessionmaker(bind=engine, expire_on_commit=False)


def criar_tabelas() -> None:
    # Cria as tabelas que ainda nao existem no banco
    Base.metadata.create_all(engine)


@contextmanager
def sessao() -> Iterator[Session]:
    # Abre uma sessao, faz commit se deu tudo certo e rollback se deu erro
    s = SessaoLocal()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()
