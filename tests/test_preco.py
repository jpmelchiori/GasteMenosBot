from app.parsers.preco import extrair_dados


def _pagina(cabeca: str, corpo: str = "") -> str:
    return f"<html><head>{cabeca}</head><body>{corpo}</body></html>"


def test_json_ld_com_produto():
    html = _pagina("""
        <title>Loja X</title>
        <script type="application/ld+json">
        {"@context": "https://schema.org", "@type": "Product",
         "name": "Fone Bluetooth",
         "offers": {"@type": "Offer", "price": "199.90", "priceCurrency": "BRL"}}
        </script>
    """)
    dados = extrair_dados(html)
    assert dados.titulo == "Fone Bluetooth"
    assert dados.preco_centavos == 19990


def test_json_ld_em_graph_com_varias_ofertas_pega_a_menor():
    html = _pagina("""
        <script type="application/ld+json">
        {"@graph": [
            {"@type": "WebSite", "name": "Loja"},
            {"@type": ["Product"], "name": "Notebook",
             "offers": [{"price": 3999}, {"price": 3799.5}]}
        ]}
        </script>
    """)
    dados = extrair_dados(html)
    assert dados.titulo == "Notebook"
    assert dados.preco_centavos == 379950


def test_aggregate_offer_usa_low_price():
    html = _pagina("""
        <script type="application/ld+json">
        {"@type": "Product", "name": "Tênis",
         "offers": {"@type": "AggregateOffer", "lowPrice": "1.299,00"}}
        </script>
    """)
    assert extrair_dados(html).preco_centavos == 129900


def test_json_quebrado_cai_para_meta_tags():
    html = _pagina("""
        <script type="application/ld+json">{ isso nao e json </script>
        <meta property="og:title" content="Cadeira Gamer">
        <meta property="product:price:amount" content="849.00">
    """)
    dados = extrair_dados(html)
    assert dados.titulo == "Cadeira Gamer"
    assert dados.preco_centavos == 84900


def test_itemprop_no_texto():
    html = _pagina("<title>Mouse</title>", '<span itemprop="price">R$ 89,90</span>')
    dados = extrair_dados(html)
    assert dados.titulo == "Mouse"
    assert dados.preco_centavos == 8990


def test_pagina_sem_preco():
    dados = extrair_dados(_pagina("<title>Página qualquer</title>"))
    assert dados.titulo == "Página qualquer"
    assert dados.preco_centavos is None


def test_amazon_sem_json_ld():
    html = _pagina(
        "<title>Mouse: Amazon.com.br</title>",
        """
        <span id="productTitle">  Mouse Gamer Logitech G203  </span>
        <div id="corePrice_feature_div">
          <span class="a-price"><span class="a-offscreen">R$85,40</span></span>
        </div>
        """,
    )
    dados = extrair_dados(html)
    assert dados.titulo == "Mouse Gamer Logitech G203"
    assert dados.preco_centavos == 8540


def test_amazon_preco_so_no_json_da_pagina():
    html = _pagina("", '<script>var x = {"priceAmount":1299.9,"currencySymbol":"R$"};</script>')
    assert extrair_dados(html).preco_centavos == 129990
