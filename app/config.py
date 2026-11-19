import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv 

BASE_DIR = Path(__file__).resolve().parent.parent

"""
Carrega o .env para dentro de os.environ 
"""
load_dotenv(BASE_DIR / ".env")


def _obrigatorio(nome: str) -> str:
    # Lê uma variável que o programa nao consegue ficar sem
    
    valor = os.getenv(nome)
    if not valor or valor.startswith("coloque_"):
        raise RuntimeError(
            f"A variável {nome} não está definida. "
            f"Copie o .env.exemplo para .env e preenche corretamente os valores."
        )
    return valor



def _inteiro(nome: str, padrao: int) -> int:
    # Lê uma variável númerica, com valor padrão se não existir.
    
    bruto = os.getenv(nome)
    if not bruto:
        return padrao
    try:
        return int(bruto)
    except ValueError:
        raise RuntimeError(f"A variável {nome} deveria ser um número inteiro, não {bruto!r}")
    
    
TELEGRAM_TOKEN  = _obrigatorio("TELEGRAM_TOKEN")    


# Por padrao o banco fica na raiz do projeto, nao na pasta onde voce  executou o comando.

DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite:///{BASE_DIR / 'assistente.db'}"

INTERVALO_CHECAGEM_MINUTOS = _inteiro("INTERVALO_CHECAGEM_MINUTOS", 60)

# Quando a requisicao simples e bloqueada, tenta abrir a pagina num navegador
# (Playwright). Ponha 0 no .env se nao quiser instalar o Chromium.
USAR_NAVEGADOR = _inteiro("USAR_NAVEGADOR", 1) == 1

# Fuso usado para decidir "que mes e hoje" e para mostrar datas.
# O banco continua guardando tudo em UTC.
FUSO = ZoneInfo(os.getenv("FUSO_HORARIO") or "America/Sao_Paulo")