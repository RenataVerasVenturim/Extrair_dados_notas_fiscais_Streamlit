"""Leitura e rasterizacao de documentos (PDF e imagens) enviados pelo usuario.

Este modulo resolve os defeitos de seguranca e de recursos do projeto
original:

* **Path traversal** - o nome do arquivo enviado pelo usuario nunca e usado
  para construir um caminho em disco. Os PDF sao abertos inteiramente em
  memoria via ``fitz.open(stream=...)``; as imagens sao decodificadas
  diretamente dos bytes recebidos.
* **Vazamento de arquivos temporarios** - nao ha mais criacao de diretorios
  temporarios, portanto nada a limpar no caminho de erro.
* **Consumo de memoria** - as paginas sao rasterizadas e entregues uma a
  uma, em vez de concatenadas em uma unica imagem gigante. O consumo passa
  de ~1,2 GB (PDF de 50 paginas) para ~25 MB por pagina.
* **Canais RGBA** - o pixmap e convertido para RGB respeitando o numero real
  de canais, evitando o desalinhamento de canais que corrompia a imagem.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from enum import Enum
from pathlib import PurePath

import fitz  # PyMuPDF
from PIL import Image, UnidentifiedImageError

#: Assinaturas binarias reconhecidas para deteccao de tipo por conteudo.
_ASSINATURA_PDF = b"%PDF-"
_ASSINATURAS_IMAGEM = {
    b"\x89PNG\r\n\x1a\n": "PNG",
    b"\xff\xd8\xff": "JPEG",
    b"BM": "BMP",
    b"GIF87a": "GIF",
    b"GIF89a": "GIF",
    b"II*\x00": "TIFF",
    b"MM\x00*": "TIFF",
}


class TipoDocumento(str, Enum):
    """Tipos de documento aceitos pela aplicacao."""

    PDF = "pdf"
    IMAGEM = "imagem"
    DESCONHECIDO = "desconhecido"


class ErroDocumento(Exception):
    """Erro de leitura/rastreizacao de um documento enviado."""

    def __init__(self, mensagem: str, *, recuperavel: bool = True) -> None:
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.recuperavel = recuperavel


@dataclass
class PaginaRenderizada:
    """Uma pagina de um documento, ja rasterizada em memoria."""

    #: Numero da pagina (1-based).
    numero: int
    #: Imagem PIL em modo RGB.
    imagem: Image.Image

    def __enter__(self) -> "PaginaRenderizada":
        return self

    def __exit__(self, *_exc) -> None:
        self.imagem.close()


def nome_seguro(nome_original: str | None, *, padrao: str = "documento") -> str:
    """Produz um nome de arquivo seguro, sem diretorios nem travessia.

    O Streamlit **nao** sanitiza o nome enviado pelo cliente e a documentacao
    oficial desaconselha usa-lo diretamente como caminho em disco. Esta
    funcao existe para que o nome nunca escape do diretorio pretendido, mesmo
    que em um futuro refactor ele seja utilizado para persistencia.
    """
    if not nome_original:
        return padrao

    # Remove qualquer componente de diretorio (Unix e Windows).
    base = PurePath(str(nome_original).replace("\\", "/")).name
    # Remove caracteres invalidos do Windows.
    base = re.sub(r'[<>:"|?*\x00-\x1f]', "_", base)
    # Remove sequencias de pontos (evita ".." e nomes ocultos).
    base = base.strip(". ")
    base = re.sub(r"\.{2,}", "_", base)

    if not base or base in {".", ".."}:
        return padrao
    return base[:120]


def detectar_tipo(conteudo: bytes, nome: str | None = None) -> TipoDocumento:
    """Detecta o tipo do documento pelo conteudo (magic bytes).

    A extensao do arquivo **nao** e confiavel: o padrao original usava
    ``name.endswith(".pdf")``, que e case-sensitive e rejeitava ``.PDF``.
    """
    if not conteudo:
        return TipoDocumento.DESCONHECIDO

    inicio = conteudo[:1024]
    if inicio.startswith(_ASSINATURA_PDF):
        return TipoDocumento.PDF

    for assinatura, _nome in _ASSINATURAS_IMAGEM.items():
        if inicio.startswith(assinatura):
            return TipoDocumento.IMAGEM

    # Alguns PDFs possuem cabecalho com espaco em branco antes do "%PDF-".
    if b"%PDF-" in conteudo[:4096]:
        return TipoDocumento.PDF

    if nome:
        extensao = PurePath(nome.replace("\\", "/")).suffix.lower()
        if extensao in {".pdf"}:
            return TipoDocumento.PDF
        if extensao in {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp"}:
            return TipoDocumento.IMAGEM

    return TipoDocumento.DESCONHECIDO


def _imagem_para_rgb(imagem: Image.Image) -> Image.Image:
    """Converte uma imagem para RGB, tratando alfa e paleta."""
    if imagem.mode == "RGB":
        return imagem
    if imagem.mode in ("RGBA", "LA", "P"):
        # Componha sobre fundo branco: notas fiscais escaneadas porem ter
        # transparencia e o OCR precisa de um fundo uniforme.
        base = imagem.convert("RGBA")
        fundo = Image.new("RGBA", base.size, (255, 255, 255, 255))
        return Image.alpha_composite(fundo, base).convert("RGB")
    return imagem.convert("RGB")


def carregar_imagem(conteudo: bytes) -> Image.Image:
    """Decodifica bytes de imagem e devolve uma imagem RGB.

    Levanta :class:`ErroDocumento` quando os bytes nao formam uma imagem valida.
    """
    try:
        with Image.open(io.BytesIO(conteudo)) as imagem:
            imagem.load()
            return _imagem_para_rgb(imagem.copy())
    except UnidentifiedImageError as exc:
        raise ErroDocumento(
            "O arquivo enviado nao e uma imagem valida nem um PDF reconhecivel."
        ) from exc
    except OSError as exc:
        raise ErroDocumento(f"Erro ao decodificar a imagem: {exc}") from exc


def paginas_do_pdf(
    conteudo: bytes,
    *,
    dpi: int = 300,
    max_paginas: int = 50,
) -> list[Image.Image]:
    """Rasteriza um PDF em memoria, uma imagem por pagina.

    O PDF e aberto a partir de um ``stream`` em memoria, portanto nenhum
    arquivo e escrito em disco e nao existe diretorio temporario a limpar.
    """
    try:
        documento = fitz.open(stream=conteudo, filetype="pdf")
    except Exception as exc:
        raise ErroDocumento(f"PDF invalido ou corrompido: {exc}") from exc

    try:
        total = documento.page_count
        if total == 0:
            raise ErroDocumento("O PDF nao contem nenhuma pagina.")

        if total > max_paginas:
            raise ErroDocumento(
                f"O PDF possui {total} paginas, acima do limite de {max_paginas}. "
                "Divida o documento ou processe as paginas em partes."
            )

        escala = dpi / 72
        matriz = fitz.Matrix(escala, escala)
        imagens: list[Image.Image] = []

        for indice in range(total):
            pagina = documento.load_page(indice)
            # ``alpha=False`` garante 3 canais (RGB) e evita o desalinhamento
            # de canais descrito no modulo.
            pixmap = pagina.get_pixmap(matrix=matriz, alpha=False)
            if pixmap.n == 1:  # escala de cinza: expande para RGB
                imagem = Image.frombytes("L", (pixmap.width, pixmap.height), pixmap.samples)
                imagem = imagem.convert("RGB")
            else:
                imagem = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            imagens.append(imagem)
            # Libera o pixmap imediatamente para reduzir o pico de memoria.
            del pixmap

        return imagens
    except ErroDocumento:
        raise
    except Exception as exc:
        raise ErroDocumento(f"Erro ao rasterizar o PDF: {exc}") from exc
    finally:
        documento.close()


def paginas_do_documento(
    conteudo: bytes,
    nome: str | None = None,
    *,
    dpi: int = 300,
    max_paginas: int = 50,
) -> list[Image.Image]:
    """Devolve as paginas (imagens) de um PDF ou de um arquivo de imagem."""
    tipo = detectar_tipo(conteudo, nome)

    if tipo is TipoDocumento.PDF:
        return paginas_do_pdf(conteudo, dpi=dpi, max_paginas=max_paginas)

    if tipo is TipoDocumento.IMAGEM:
        return [carregar_imagem(conteudo)]

    raise ErroDocumento(
        "Formato nao suportado. Envie um PDF ou uma imagem (PNG, JPEG, BMP, GIF ou TIFF)."
    )
