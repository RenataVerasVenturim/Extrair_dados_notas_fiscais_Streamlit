"""Testes do pipeline de processamento.

O OCR e **sempre simulado**, de modo que a suite roda em qualquer maquina,
com ou sem Tesseract instalado.
"""

from __future__ import annotations

import io

import pytest
from PIL import Image

from notas_fiscais import documentos, pipeline
from notas_fiscais.config import Configuracao

#: Texto OCR simulado, com todos os campos presentes.
TEXTO_SIMULADO = (
    "PROCESSO 23069.123456/2024-12\n"
    "N\u00b0 000003670 fl. 1/1\n"
    "DATA DA EMISSAO 05/07/2024\n"
    "CNPJ 27.120.416/0001-08\n"
    "Empenho 2024 NE 79\n"
)

#: Texto OCR simulado, sem nenhum campo.
TEXTO_VAZIO = "documento sem informacoes uteis\n"


def _png(cor=(200, 50, 50)) -> bytes:
    """Gera um PNG minimo valido."""
    buffer = io.BytesIO()
    Image.new("RGB", (30, 30), cor).save(buffer, format="PNG")
    return buffer.getvalue()


def _ocr_falso(texto: str):
    """Cria um extractor de OCR simulado."""
    def extrair(imagem, idiomas=None):
        return texto

    return extrair


@pytest.fixture
def config_sem_ocr() -> Configuracao:
    """Configuracao que nao depende do ambiente."""
    return Configuracao(
        caminho_tesseract=None,
        idiomas="por+eng",
        dpi=72,
        max_paginas=10,
        max_arquivo_mb=1,
        idiomas_disponiveis=(),
    )


class TestProcessarArquivo:
    """Processamento de um unico arquivo."""

    def test_extrai_campos_com_ocr_simulado(self, config_sem_ocr):
        resultado = pipeline.processar_arquivo(
            _png(),
            "nota.png",
            configuracao=config_sem_ocr,
            extrator_ocr=_ocr_falso(TEXTO_SIMULADO),
        )
        assert resultado.sucesso
        assert resultado.erro is None
        assert resultado.dados is not None
        assert resultado.dados.numero_nf == "000003670"
        assert resultado.dados.data_emissao == "05/07/2024"
        assert resultado.dados.cnpj_empresa == "27.120.416/0001-08"
        assert resultado.dados.processo is not None

    def test_registra_nome_do_arquivo(self, config_sem_ocr):
        resultado = pipeline.processar_arquivo(
            _png(), "minha_nota.png",
            configuracao=config_sem_ocr,
            extrator_ocr=_ocr_falso(TEXTO_SIMULADO),
        )
        assert resultado.nome_arquivo == "minha_nota.png"

    def test_sanitiza_nome_malicioso(self, config_sem_ocr):
        """O nome exibido nunca deve conter componentes de diretorio."""
        resultado = pipeline.processar_arquivo(
            _png(), "../../../etc/passwd",
            configuracao=config_sem_ocr,
            extrator_ocr=_ocr_falso(TEXTO_SIMULADO),
        )
        assert "/" not in resultado.nome_arquivo
        assert "\\" not in resultado.nome_arquivo
        assert ".." not in resultado.nome_arquivo
        assert resultado.nome_arquivo == "passwd"

    def test_documento_invalido_gera_erro_sem_excecao(self, config_sem_ocr):
        resultado = pipeline.processar_arquivo(
            b"conteudo invalido", "nota.pdf",
            configuracao=config_sem_ocr,
            extrator_ocr=_ocr_falso(TEXTO_SIMULADO),
        )
        assert not resultado.sucesso
        assert resultado.erro is not None
        assert resultado.dados is None

    def test_falha_de_ocr_e_isolada(self, config_sem_ocr):
        def ocr_quebrado(imagem, idiomas=None):
            raise RuntimeError("falha simulada")

        resultado = pipeline.processar_arquivo(
            _png(), "nota.png",
            configuracao=config_sem_ocr,
            extrator_ocr=ocr_quebrado,
        )
        assert not resultado.sucesso
        assert "falha simulada" in resultado.erro

    def test_ocr_sem_resultado_ainda_produz_resultado(self, config_sem_ocr):
        resultado = pipeline.processar_arquivo(
            _png(), "nota.png",
            configuracao=config_sem_ocr,
            extrator_ocr=_ocr_falso(TEXTO_VAZIO),
        )
        assert resultado.sucesso
        assert resultado.dados.numero_nf is None
        assert resultado.dados.avisos

    def test_erro_do_ocr_tratado_pelo_modulo_ocr(self, config_sem_ocr):
        """O ErroOCR e convertido em erro do arquivo, nao excecao escapando."""
        from notas_fiscais.ocr import ErroOCR

        def ocr_erro(imagem, idiomas=None):
            raise ErroOCR("Tesseract falhou")

        resultado = pipeline.processar_arquivo(
            _png(), "nota.png",
            configuracao=config_sem_ocr,
            extrator_ocr=ocr_erro,
        )
        assert not resultado.sucesso
        assert "Tesseract falhou" in resultado.erro

    def test_como_linha_contem_erro_quando_falha(self, config_sem_ocr):
        resultado = pipeline.processar_arquivo(
            b"invalido", "nota.pdf",
            configuracao=config_sem_ocr,
            extrator_ocr=_ocr_falso(TEXTO_SIMULADO),
        )
        linha = resultado.como_linha()
        assert linha["Arquivo"] == "nota.pdf"
        assert linha["Erro"]


class TestProcessarLote:
    """Processamento de varios arquivos."""

    def test_isola_falhas_entre_arquivos(self, config_sem_ocr):
        """Um arquivo corrompido nao impede o processamento dos demais."""
        lote = pipeline.processar_lote(
            [
                ("bom_1.png", _png()),
                ("ruim.pdf", b"invalido"),
                ("bom_2.png", _png((10, 200, 10))),
            ],
            configuracao=config_sem_ocr,
            extrator_ocr=_ocr_falso(TEXTO_SIMULADO),
        )
        assert len(lote.resultados) == 3
        assert lote.processados == 2
        assert lote.com_erro == 1
        assert lote.resultados[1].erro is not None

    def test_callback_de_progresso(self, config_sem_ocr):
        chamadas = []
        pipeline.processar_lote(
            [("a.png", _png()), ("b.png", _png())],
            configuracao=config_sem_ocr,
            extrator_ocr=_ocr_falso(TEXTO_SIMULADO),
            ao_processar=lambda i, t, n: chamadas.append((i, t, n)),
        )
        assert chamadas == [(1, 2, "a.png"), (2, 2, "b.png")]

    def test_lote_vazio(self, config_sem_ocr):
        lote = pipeline.processar_lote(
            [], configuracao=config_sem_ocr, extrator_ocr=_ocr_falso("")
        )
        assert lote.resultados == []
        assert lote.processados == 0


class TestMultipagina:
    """Processamento de PDF com varias paginas."""

    def _pdf(self, paginas: int) -> bytes:
        import fitz

        doc = fitz.open()
        for _ in range(paginas):
            doc.new_page(width=200, height=200)
        dados = doc.tobytes()
        doc.close()
        return dados

    def test_processa_cada_pagina(self, config_sem_ocr):
        resultado = pipeline.processar_arquivo(
            self._pdf(3), "nota.pdf",
            configuracao=config_sem_ocr,
            extrator_ocr=_ocr_falso(TEXTO_SIMULADO),
        )
        assert resultado.sucesso
        assert resultado.total_paginas == 3

    def test_paginas_sao_processadas_individualmente(self, config_sem_ocr):
        """Cada pagina e rasterizada e entregue separadamente.

        Garante o uso de memoria constante, sem concatenar as paginas.
        """
        chamadas = []

        def ocr_que_conta(imagem, idiomas=None):
            chamadas.append(imagem.size)
            return TEXTO_SIMULADO

        pipeline.processar_arquivo(
            self._pdf(3), "nota.pdf",
            configuracao=config_sem_ocr,
            extrator_ocr=ocr_que_conta,
        )
        assert len(chamadas) == 3
        # Todas as paginas tem a mesma altura (nao foram empilhadas).
        assert len({altura for _, altura in chamadas}) == 1

    def test_limite_de_paginas_respeitado(self, config_sem_ocr):
        resultado = pipeline.processar_arquivo(
            self._pdf(15), "nota.pdf",
            configuracao=config_sem_ocr,
            extrator_ocr=_ocr_falso(TEXTO_SIMULADO),
        )
        assert not resultado.sucesso
        assert "limite" in resultado.erro
