"""Fixtures compartilhadas pela suite de testes.

Os testes **nao** dependem de o Tesseract estar instalado: o OCR e sempre
simulado. As amostras reais do projeto sao usadas apenas para os testes de
documentos (rasterizacao) e de regressao de extracao, com o texto OCR
capturado previamente armazenado em ``tests/fixtures/``.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

#: Diretorio com as amostras reais fornecidas com o projeto.
DIR_NOTAS = RAIZ / "Notas"
DIR_NOTAS_PDF = RAIZ / "Notas_pdf"
DIR_FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="session")
def raiz() -> Path:
    """Raiz do projeto."""
    return RAIZ


@pytest.fixture(scope="session")
def notas_disponiveis() -> list[Path]:
    """PNGs de exemplo disponiveis no repositorio."""
    if not DIR_NOTAS.exists():
        return []
    return sorted(DIR_NOTAS.glob("*.png"))


@pytest.fixture(scope="session")
def pdfs_disponiveis() -> list[Path]:
    """PDFs de exemplo disponiveis no repositorio."""
    if not DIR_NOTAS_PDF.exists():
        return []
    return sorted(DIR_NOTAS_PDF.glob("*.pdf"))


@pytest.fixture(scope="session")
def ocr_nota_6() -> str:
    """Texto OCR capturado da NF MILHO SOJA E SAL 6."""
    return (DIR_FIXTURES / "ocr_nf_6.txt").read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def ocr_nota_7() -> str:
    """Texto OCR capturado da NF MILHO SOJA E SAL 7."""
    return (DIR_FIXTURES / "ocr_nf_7.txt").read_text(encoding="utf-8")


@pytest.fixture
def config_sem_tesseract(monkeypatch):
    """Configuracao com o Tesseract marcado como indisponivel."""
    from notas_fiscais import config as modulo_config

    monkeypatch.setenv(modulo_config.ENV_TESSERACT_CMD, "")
    monkeypatch.delenv(modulo_config.ENV_TESSERACT_CMD, raising=False)
    monkeypatch.setattr(modulo_config, "localizar_tesseract", lambda *a, **k: None)
    modulo_config.reiniciar_cache_configuracao()
    yield modulo_config.obter_configuracao(recarregar=True)
    modulo_config.reiniciar_cache_configuracao()


@pytest.fixture
def reset_cache_config():
    """Garante que o cache de configuracao seja limpo ao fim do teste."""
    from notas_fiscais import config as modulo_config

    modulo_config.reiniciar_cache_configuracao()
    yield
    modulo_config.reiniciar_cache_configuracao()
