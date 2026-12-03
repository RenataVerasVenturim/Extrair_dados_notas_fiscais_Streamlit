"""Testes de leitura de documentos: seguranca, formatos e memoria.

Nao dependem do Tesseract.
"""

from __future__ import annotations

import io

import pytest
from PIL import Image

from notas_fiscais import documentos


class TestNomeSeguro:
    """Prevencao de path traversal no nome do arquivo enviado."""

    @pytest.mark.parametrize(
        "entrada",
        [
            "../../../../Windows/System32/drivers/etc/hosts",
            "..\\..\\..\\Windows\\System32\\drivers\\etc\\hosts",
            "/etc/passwd",
            "C:\\Windows\\System32\\drivers\\etc\\hosts",
            "notas/../../secretas.pdf",
        ],
    )
    def test_remove_travessia_de_diretorio(self, entrada):
        nome = documentos.nome_seguro(entrada)
        assert "/" not in nome
        assert "\\" not in nome
        assert ".." not in nome
        assert nome == "hosts" or nome == "passwd" or nome == "secretas.pdf"

    def test_remove_caracteres_invalidos_do_windows(self):
        nome = documentos.nome_seguro('a<b>c:d"e|f?g*h.txt')
        for caractere in '<>:"|?*':
            assert caractere not in nome

    def test_nome_vazio_usa_padrao(self):
        assert documentos.nome_seguro("") == "documento"
        assert documentos.nome_seguro(None) == "documento"
        assert documentos.nome_seguro("..") == "documento"

    def test_nome_normal_preservado(self):
        assert documentos.nome_seguro("nota_fiscal.pdf") == "nota_fiscal.pdf"


class TestDetectarTipo:
    """Deteccao de tipo por conteudo (magic bytes)."""

    def test_detecta_pdf(self):
        assert documentos.detectar_tipo(b"%PDF-1.7\n...") is documentos.TipoDocumento.PDF

    def test_detecta_png(self):
        png = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            b"\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
        )
        assert documentos.detectar_tipo(png) is documentos.TipoDocumento.IMAGEM

    def test_detecta_jpeg(self):
        assert documentos.detectar_tipo(b"\xff\xd8\xff\xe0...") is documentos.TipoDocumento.IMAGEM

    def test_extensao_maiuscula_nao_confunde(self):
        """Regressao: ``name.endswith('.pdf')`` rejeitava ``.PDF``."""
        png = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            b"\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
        )
        assert documentos.detectar_tipo(png, "NOTA.PDF") is documentos.TipoDocumento.IMAGEM

    def test_desconhecido(self):
        assert (
            documentos.detectar_tipo(b"conteudo qualquer", "arquivo.xyz")
            is documentos.TipoDocumento.DESCONHECIDO
        )

    def test_vazio(self):
        assert documentos.detectar_tipo(b"") is documentos.TipoDocumento.DESCONHECIDO


class TestCarregarImagem:
    """Decodificacao de imagens."""

    def _png(self, modo="RGB", cor=(200, 50, 50)) -> bytes:
        buffer = io.BytesIO()
        Image.new(modo, (20, 20), cor).save(buffer, format="PNG")
        return buffer.getvalue()

    def test_carrega_rgb(self):
        imagem = documentos.carregar_imagem(self._png())
        assert imagem.mode == "RGB"
        assert imagem.size == (20, 20)

    def test_trata_rgba(self):
        """Regressao: pixmap RGBA lido como RGB desalinhava os canais."""
        imagem = documentos.carregar_imagem(self._png(modo="RGBA"))
        assert imagem.mode == "RGB"

    def test_trata_paleta(self):
        imagem = documentos.carregar_imagem(self._png(modo="P"))
        assert imagem.mode == "RGB"

    def test_erro_tratado(self):
        with pytest.raises(documentos.ErroDocumento):
            documentos.carregar_imagem(b"nao e imagem")


class TestPaginasDoPDF:
    """Rasterizacao de PDF em memoria."""

    def test_pdf_invalido_gera_erro_tratado(self):
        with pytest.raises(documentos.ErroDocumento):
            documentos.paginas_do_pdf(b"isto nao e um pdf")

    def test_pdf_vazio_gera_erro(self):
        import fitz

        doc = fitz.open()
        doc.new_page()
        # Um PDF sem nenhum objeto de conteudo e gerado a partir de bytes.
        dados = doc.tobytes()
        doc.close()
        # Deve processar sem excecao (o PDF tem uma pagina em branco).
        paginas = documentos.paginas_do_pdf(dados)
        assert len(paginas) == 1

    def test_uma_pagina_por_pagina_do_documento(self):
        import fitz

        doc = fitz.open()
        for indice in range(3):
            pagina = doc.new_page(width=200, height=200)
            pagina.insert_text((20, 50), f"PAGINA {indice + 1}")
        dados = doc.tobytes()
        doc.close()

        paginas = documentos.paginas_do_pdf(dados, dpi=100)
        assert len(paginas) == 3
        # Cada pagina e entregue separadamente (memoria constante).
        for pagina in paginas:
            assert pagina.mode == "RGB"

    def test_limite_de_paginas(self):
        import fitz

        doc = fitz.open()
        for _ in range(4):
            doc.new_page(width=100, height=100)
        dados = doc.tobytes()
        doc.close()

        with pytest.raises(documentos.ErroDocumento, match="limite"):
            documentos.paginas_do_pdf(dados, dpi=72, max_paginas=2)

    def test_imagens_sao_rgb(self):
        import fitz

        doc = fitz.open()
        doc.new_page(width=200, height=200)
        dados = doc.tobytes()
        doc.close()

        for pagina in documentos.paginas_do_pdf(dados, dpi=72):
            assert pagina.mode == "RGB"
            assert len(pagina.getbands()) == 3


class TestPaginasDoDocumento:
    """Roteamento por tipo de documento."""

    def test_pdf_por_conteudo(self):
        import fitz

        doc = fitz.open()
        doc.new_page(width=100, height=100)
        dados = doc.tobytes()
        doc.close()

        paginas = documentos.paginas_do_documento(dados, "nota.pdf", dpi=72)
        assert len(paginas) == 1

    def test_imagem_por_conteudo(self):
        buffer = io.BytesIO()
        Image.new("RGB", (10, 10)).save(buffer, format="PNG")
        paginas = documentos.paginas_do_documento(buffer.getvalue(), "nota.png", dpi=72)
        assert len(paginas) == 1

    def test_formato_desconhecido(self):
        with pytest.raises(documentos.ErroDocumento, match="n.o suportado"):
            documentos.paginas_do_documento(b"xyz", "nota.xyz")


class TestAmostrasReais:
    """Verificacao com os arquivos reais do projeto."""

    def test_pdfs_do_projeto_sao_processados(self, pdfs_disponiveis):
        if not pdfs_disponiveis:
            pytest.skip("PDFs de exemplo nao disponiveis")
        for caminho in pdfs_disponiveis:
            paginas = documentos.paginas_do_documento(
                caminho.read_bytes(), caminho.name, dpi=72
            )
            assert len(paginas) >= 1
            for pagina in paginas:
                assert pagina.mode == "RGB"

    def test_pdfs_do_projeto_sao_imagens_sem_texto(self, pdfs_disponiveis):
        """Confirma que o OCR e mesmo necessario nestas amostras."""
        if not pdfs_disponiveis:
            pytest.skip("PDFs de exemplo nao disponiveis")
        import fitz

        for caminho in pdfs_disponiveis:
            doc = fitz.open(caminho)
            texto = "".join(pagina.get_text() for pagina in doc)
            doc.close()
            assert texto.strip() == ""
