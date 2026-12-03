"""Camada de integracao com o Tesseract OCR.

Isola a dependencia externa: as demais camadas do projeto recebem texto ja
extraido e nao conhecem o Tesseract. O caminho do executavel e resolvido de
forma portavel (ver :mod:`notas_fiscais.config`).
"""

from __future__ import annotations

import pytesseract
from PIL import Image

from .config import Configuracao, TesseractNaoEncontrado, obter_configuracao


class ErroOCR(RuntimeError):
    """Erro durante a execucao do Tesseract."""


def configurar_pytesseract(configuracao: Configuracao) -> None:
    """Aplica o caminho do executavel do Tesseract no pytesseract."""
    if configuracao.caminho_tesseract:
        pytesseract.pytesseract.tesseract_cmd = configuracao.caminho_tesseract


def texto_da_imagem(
    imagem: Image.Image,
    *,
    configuracao: Configuracao | None = None,
    idiomas: str | None = None,
) -> str:
    """Extrai texto de uma imagem via Tesseract.

    Levanta :class:`TesseractNaoEncontrado` se o executavel nao estiver
    disponivel e :class:`ErroOCR` se o Tesseract falhar durante o
    reconhecimento.
    """
    configuracao = configuracao or obter_configuracao()

    if not configuracao.tesseract_disponivel:
        raise TesseractNaoEncontrado([])

    configurar_pytesseract(configuracao)
    langue = idiomas or configuracao.idiomas

    try:
        return pytesseract.image_to_string(imagem, lang=langue)
    except pytesseract.TesseractNotFoundError as exc:
        raise TesseractNaoEncontrado([]) from exc
    except pytesseract.TesseractError as exc:
        raise ErroOCR(f"Falha no reconhecimento optico: {exc}") from exc
    except Exception as exc:  # pragma: no cover - rede de seguranca
        raise ErroOCR(f"Erro inesperado durante o OCR: {exc}") from exc


def versao_tesseract(configuracao: Configuracao | None = None) -> str | None:
    """Devolve a versao do Tesseract instalado, ou ``None``."""
    configuracao = configuracao or obter_configuracao()
    if not configuracao.tesseract_disponivel:
        return None
    configurar_pytesseract(configuracao)
    try:
        return str(pytesseract.get_tesseract_version())
    except Exception:
        return None
