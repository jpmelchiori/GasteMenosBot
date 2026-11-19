# Regras de negocio dos usuarios.

from __future__ import annotations

from sqlalchemy import select  # type: ignore[reportMissingImports]
from sqlalchemy.orm import Session  # type: ignore[reportMissingImports]

from app.models import Usuario


def obter_ou_criar(sessao: Session, telegram_id: int, nome: str | None = None) -> Usuario:
    # Busca o usuario pelo id do Telegram, ou cria se for a primeira vez
    usuario = sessao.scalar(select(Usuario).where(Usuario.telegram_id == telegram_id))
    if usuario is not None:
        
        if nome and usuario.nome != nome:
            usuario.nome = nome
        return usuario
    
    
    
    usuario = Usuario(telegram_id=telegram_id, nome=nome)
    sessao.add(usuario)
    # flush envia o INSERT agora para o banco gerar o id, mas ainda dentro
    # da transacao. Precisamos do id para ligar gastos/produtos a ele.
    sessao.flush()
    return usuario

