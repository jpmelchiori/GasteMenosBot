import os
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Deixa "import app..." funcionar rodando pytest da raiz
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# app.config exige o token. Nos testes nao falamos com o Telegram
os.environ.setdefault("TELEGRAM_TOKEN", "token-de-teste")

from app.models import Base, Usuario  # noqa: E402


@pytest.fixture
def sessao():
    # Banco em memoria: cada teste comeca vazio e nao toca no assistente.db
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    s = sessionmaker(bind=engine, expire_on_commit=False)()
    try:
        yield s
    finally:
        s.close()
        engine.dispose()


@pytest.fixture
def usuario(sessao):
    u = Usuario(telegram_id=111, nome="Teste")
    sessao.add(u)
    sessao.flush()
    return u
