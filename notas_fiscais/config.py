"""Configuração centralizada e portável do Extrator de Notas Fiscais.

Este módulo isola toda a dependência de ambiente externo (executável do
Tesseract, modelos de idioma, limites de processamento) do restante da
aplicação, de forma que a lógica de negócio possa ser testada sem que o
Tesseract esteja instalado na máquina.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

# --- Nome das variáveis de ambiente reconhecidas --------------------------
ENV_TESSERACT_CMD = "TESSERACT_CMD"
ENV_TESSERACT_IDIOMA = "TESSERACT_IDIOMA"
ENV_OCR_DPI = "OCR_DPI"
ENV_MAX_PAGINAS = "OCR_MAX_PAGINAS"
ENV_MAX_ARQUIVO_MB = "OCR_MAX_ARQUIVO_MB"

# --- Caminhos candidatos do Tesseract por plataforma ----------------------
# A ordem reflete a convenção de instalação de cada sistema operacional.
# Windows: instalador oficial do UB Mannheim (https://github.com/UB-Mannheim/tesseract/wiki)
# Linux:   pacote da distribuicao (apt/dnf/pacman) ou build manual.
# macOS:   Homebrew.
_CANDIDATOS_TESSERACT: dict[str, tuple[str, ...]] = {
    "Windows": (
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        r"C:\Tesseract-OCR\tesseract.exe",
    ),
    "Linux": (
        "/usr/bin/tesseract",
        "/usr/local/bin/tesseract",
        "/snap/bin/tesseract",
    ),
    "Darwin": (
        "/opt/homebrew/bin/tesseract",
        "/usr/local/bin/tesseract",
        "/opt/local/bin/tesseract",
    ),
}

#: Idiomas tentados pelo OCR, em ordem de preferência. O português é
#: obrigatório para notas fiscais brasileiras; o inglês permanece como
#: complemento para sequências alfanuméricas (chaves de acesso, séries).
IDIOMAS_PADRAO = "por+eng"

#: Idioma usado quando nenhum dos preferidos estiver instalado.
IDIOMA_RESERVA = "eng"

#: Resolução usada na rasterização dos PDF. 300 DPI é o padrão histórico do
#: projeto e o equilíbrio entre legibilidade do OCR e consumo de memória.
DPI_PADRAO = 300

#: Teto de páginas processadas por documento (proteção contra PDF gigante).
MAX_PAGINAS_PADRAO = 50

#: Teto de tamanho por arquivo enviado, em megabytes.
MAX_ARQUIVO_MB_PADRAO = 50


class TesseractNaoEncontrado(RuntimeError):
    """Raised quando o executável do Tesseract não pode ser localizado."""

    def __init__(self, tentativas: list[str]) -> None:
        self.tentativas = tentativas
        super().__init__(
            "Tesseract OCR não encontrado.\n"
            "Locais verificados:\n"
            + "\n".join(f"  - {t}" for t in tentativas)
            + "\n\nInstale o Tesseract ou defina a variável de ambiente "
            f"{ENV_TESSERACT_CMD} com o caminho completo do executável."
        )


def _normalizar_caminho(caminho: str) -> Path:
    """Normaliza um caminho informado pelo usuário (inclusive via env var)."""
    return Path(os.path.expandvars(os.path.expanduser(caminho.strip())))


def _candidatos_plataforma() -> tuple[str, ...]:
    """Caminhos candidatos do Tesseract para o sistema operacional atual."""
    import sys

    return _CANDIDATOS_TESSERACT.get(sys.platform, ())


def localizar_tesseract(
    caminho_explicito: str | None = None,
    *,
    buscar_no_path: bool = True,
) -> str | None:
    """Localiza o executável do Tesseract.

    A busca segue a ordem: caminho explícito, variável de ambiente
    ``TESSERACT_CMD``, PATH do sistema e, por fim, os caminhos convencionais
    de cada plataforma.

    Retorna o caminho absoluto do executável ou ``None`` se não encontrado.
    """
    if caminho_explicito:
        alvo = _normalizar_caminho(caminho_explicito)
        if alvo.is_file():
            return str(alvo)
        # Um valor da env var pode apontar para o diretório de instalação.
        if alvo.is_dir():
            for sufixo in ("tesseract.exe", "tesseract"):
                candidato = alvo / sufixo
                if candidato.is_file():
                    return str(candidato)

    da_variavel = os.environ.get(ENV_TESSERACT_CMD)
    if da_variavel:
        alvo = _normalizar_caminho(da_variavel)
        if alvo.is_file():
            return str(alvo)
        if alvo.is_dir():
            for sufixo in ("tesseract.exe", "tesseract"):
                candidato = alvo / sufixo
                if candidato.is_file():
                    return str(candidato)

    if buscar_no_path:
        encontrado = shutil.which("tesseract")
        if encontrado:
            return encontrado

    for candidato in _candidatos_plataforma():
        if Path(candidato).is_file():
            return candidato

    return None


def _int_do_ambiente(nome: str, padrao: int) -> int:
    """Le um inteiro do ambiente, ignorando valores inválidos."""
    bruto = os.environ.get(nome)
    if not bruto:
        return padrao
    try:
        valor = int(bruto.strip())
    except (TypeError, ValueError):
        return padrao
    return valor if valor > 0 else padrao


@dataclass(frozen=True)
class Configuracao:
    """Configuração efetiva da extração."""

    #: Caminho absoluto do executável do Tesseract.
    caminho_tesseract: str | None = None
    #: Idiomas passados ao Tesseract via ``-l``.
    idiomas: str = IDIOMAS_PADRAO
    #: DPI da rasterização de PDF.
    dpi: int = DPI_PADRAO
    #: Máximo de páginas por documento.
    max_paginas: int = MAX_PAGINAS_PADRAO
    #: Máximo de tamanho de arquivo, em megabytes.
    max_arquivo_mb: int = MAX_ARQUIVO_MB_PADRAO
    #: Idiomas realmente disponíveis na instalação do Tesseract.
    idiomas_disponiveis: tuple[str, ...] = field(default_factory=tuple)

    @property
    def tesseract_disponivel(self) -> bool:
        """Indica se o executável do Tesseract foi localizado."""
        return bool(self.caminho_tesseract)

    @property
    def max_arquivo_bytes(self) -> int:
        """Teto de tamanho de arquivo em bytes."""
        return self.max_arquivo_mb * 1024 * 1024

    @property
    def usando_portugues(self) -> bool:
        """Indica se o modelo de idioma português está disponível."""
        return "por" in self.idiomas_disponiveis


def _idiomas_instalados(caminho: str | None) -> tuple[str, ...]:
    """Lista os idiomas instalados, tolerando ausência do Tesseract."""
    if not caminho:
        return ()
    try:
        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = caminho
        return tuple(pytesseract.get_languages(config=""))
    except Exception:
        # Falha ao listar idiomas não deve impedir a configuração; a
        # validação real acontece no momento do OCR.
        return ()


@lru_cache(maxsize=1)
def obter_configuracao(recarregar: bool = False) -> Configuracao:
    """Obtém a configuração efetiva do ambiente.

    O resultado é cacheado porque involves chamada ao sistema operacional.
    Use ``recarregar=True`` após alterar variáveis de ambiente.
    """
    if recarregar:
        obter_configuracao.cache_clear()

    caminho = localizar_tesseract()
    disponiveis = _idiomas_instalados(caminho)

    idiomas = os.environ.get(ENV_TESSERACT_IDIOMA, "").strip() or IDIOMAS_PADRAO
    if disponiveis:
        # Mantem apenas os idiomas realmente instalados, preservando a ordem
        # de preferencia; o ingles e sempre garantido como ultimo recurso.
        solicitados = [i.strip() for i in idiomas.split("+") if i.strip()]
        validos = [i for i in solicitados if i in disponiveis]
        if not validos and IDIOMA_RESERVA in disponiveis:
            validos = [IDIOMA_RESERVA]
        idiomas = "+".join(validos) if validos else idiomas

    return Configuracao(
        caminho_tesseract=caminho,
        idiomas=idiomas,
        dpi=_int_do_ambiente(ENV_OCR_DPI, DPI_PADRAO),
        max_paginas=_int_do_ambiente(ENV_MAX_PAGINAS, MAX_PAGINAS_PADRAO),
        max_arquivo_mb=_int_do_ambiente(ENV_MAX_ARQUIVO_MB, MAX_ARQUIVO_MB_PADRAO),
        idiomas_disponiveis=disponiveis,
    )


def reiniciar_cache_configuracao() -> None:
    """Limpa o cache da configuracao (utilizado pelos testes)."""
    obter_configuracao.cache_clear()
