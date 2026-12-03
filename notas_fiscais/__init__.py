"""Extrator de dados de notas fiscais.

Pacote com a logica de negocio da aplicacao, independente da interface
Streamlit, do Tesseract e dos arquivos do usuario.

Modulos:

* :mod:`notas_fiscais.config`    - configuracao e descoberta do Tesseract.
* :mod:`notas_fiscais.padroes`   - padroes regex dos campos extraidos.
* :mod:`notas_fiscais.validacao` - validacao e normalizacao dos dados.
* :mod:`notas_fiscais.documentos`- leitura segura de PDF e imagens.
* :mod:`notas_fiscais.ocr`        - integracao com o Tesseract.
* :mod:`notas_fiscais.extracao`   - motor de extracao dos campos.
* :mod:`notas_fiscais.pipeline`   - processamento de lotes.
"""

from __future__ import annotations

__version__ = "2.0.0"

__all__ = [
    "__version__",
    "config",
    "documentos",
    "extracao",
    "ocr",
    "padroes",
    "pipeline",
    "validacao",
]
