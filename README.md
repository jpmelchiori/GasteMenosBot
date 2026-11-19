# 💸 GasteMenos

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Telegram](https://img.shields.io/badge/python--telegram--bot-21-26A5E4?logo=telegram&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-D71F00)
![Playwright](https://img.shields.io/badge/Playwright-2EAD33?logo=playwright&logoColor=white)

Bot para Telegram desenvolvido em Python que registra despesas a partir de texto livre e monitora automaticamente o preço de produtos em lojas online.

Para registrar um gasto, basta mandar uma mensagem comum, sem formulário e sem comando. Você também pode acompanhar produtos e receber uma notificação quando o preço ficar abaixo do menor valor já registrado pelo sistema.

## Demonstração

```
Você: almoço 32,50

Bot:  ✅ Anotado!
      almoço - R$ 32,50
      Categoria: 🍽️ Alimentação

Você: /monitorar https://www.kabum.com.br/produto/112948

Bot:  ✅ Pronto! Estou de olho em:
      Mouse Gamer Logitech G203
      💰 Preço agora: R$ 99,99

      ... algumas horas depois ...

Bot:  📉 Baixou o preço!
      Mouse Gamer Logitech G203
      Antes: R$ 99,99
      Agora: R$ 85,40 (você economiza R$ 14,59)
```

## Funcionalidades

### 💰 Registro de despesas
- Registro de gastos por mensagens comuns, sem comandos
- Reconhece diferentes formatos: `uber 18`, `32,50 almoço` e `mercado 1.250,90`
- Identifica a categoria automaticamente pela descrição
- Armazena os registros em banco de dados SQLite

### 📊 Acompanhamento financeiro
- `/resumo`: total do mês, distribuição por categoria e média diária
- `/ultimos`: os 10 lançamentos mais recentes
- `/desfazer`: remove o último lançamento

### 📉 Monitoramento de preços
- `/monitorar <link>`: cadastra um produto pela URL
- `/monitores` e `/parar <número>`: lista e remove produtos acompanhados
- Extração automática do nome e do preço do produto
- Verificação periódica dos preços em segundo plano
- Histórico de preços de cada produto
- Notificação quando um novo menor preço é encontrado

Lojas testadas: Kabum, Pichau, Terabyte, Americanas e Amazon.

## Tecnologias utilizadas

| Tecnologia | Aplicação |
|---|---|
| Python 3.12 | Linguagem principal |
| python-telegram-bot 21 | Integração com a API do Telegram e agendamento das checagens |
| SQLAlchemy 2.0 | ORM e persistência de dados |
| SQLite | Banco de dados |
| curl_cffi | Requisições HTTP às lojas |
| Playwright | Abre a página num navegador quando a loja bloqueia a requisição simples |
| BeautifulSoup | Extração de informações do HTML |
| pytest | Testes automatizados |

## Estrutura do projeto

```
GasteMenos/
├── app/
│   ├── main.py          # inicializa o bot e a checagem periódica
│   ├── config.py        # leitura do .env
│   ├── db.py            # conexão com o banco
│   ├── models.py        # tabelas
│   ├── handlers/        # respostas às mensagens e comandos
│   ├── parsers/         # texto → gasto e HTML → preço
│   └── services/        # regras de negócio e acesso às lojas
├── tests/
├── requirements.txt
├── .env.exemplo
└── README.md
```

## Instalação e execução

**Pré-requisitos:**
- Python 3.12
- Git
- Um bot criado pelo [@BotFather](https://t.me/BotFather)

**1. Clone o repositório**
```bash
git clone https://github.com/jpmelchiori/GasteMenos.git
cd GasteMenos
```

**2. Crie e ative o ambiente virtual**
```bash
python -m venv .venv
.venv\Scripts\activate
```

**3. Instale as dependências**
```bash
pip install -r requirements.txt
```

**4. Instale o navegador usado pelo Playwright**
```bash
python -m playwright install chromium
```

**5. Configure as variáveis de ambiente**
```bash
copy .env.exemplo .env
```
Abra o `.env` e coloque o token que o BotFather te deu em `TELEGRAM_TOKEN`.

**6. Execute a aplicação**
```bash
python -m app.main
```

