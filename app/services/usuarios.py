# Regras de negocio dos usuarios.

from __future__ import annotations

from sqlalchemy import select  # type: ignore[reportMissingImports]
from sqlalchemy.orm import Session  # type: ignore[reportMissingImports]

from app.models import Usuario


def obter_ou_criar(s: Session, telegram_id: int, nome: str | None) -> Usuario:
    # Busca o usuario pelo id do Telegram, ou cria se for a primeira vez
    usuario = s.scalar(select(Usuario).where(Usuario.telegram_id == telegram_id))
    if usuario is None:
        usuario = Usuario(telegram_id=telegram_id, nome=nome)
        s.add(usuario)
        s.flush()
    elif nome and usuario.nome != nome:
        usuario.nome = nome
    return usuario
