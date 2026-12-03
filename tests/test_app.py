"""Testes de integracao da interface Streamlit.

Usam ``streamlit.testing.v1.AppTest``, que executa o script do app sem
servidor web e **sem** depender do Tesseract instalado.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image

from notas_fiscais import config as modulo_config


@pytest.fixture
def app_teste(monkeypatch):
    """Prepara um AppTest com o ambiente sem Tesseract."""
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(modulo_config, "localizar_tesseract", lambda *a, **k: None)
    modulo_config.reiniciar_cache_configuracao()
    # O AppTest resolve caminhos relativos ao arquivo de teste; o caminho
    # absoluto e necessario para que o app.py da raiz seja encontrado.
    caminho_app = Path(__file__).resolve().parent.parent / "app.py"
    teste = AppTest.from_file(str(caminho_app), default_timeout=30)
    yield teste
    modulo_config.reiniciar_cache_configuracao()


class TestInterface:
    """Comportamento basico da interface."""

    def test_app_carrega(self, app_teste):
        app_teste.run()
        assert not app_teste.exception

    def test_titulo_presente(self, app_teste):
        app_teste.run()
        titulos = [t.value for t in app_teste.title]
        assert any("Extrator" in t for t in titulos)

    def test_avisa_sobre_tesseract_ausente(self, app_teste):
        app_teste.run()
        erros = [e.value for e in app_teste.error]
        assert any("Tesseract" in e for e in erros)

    def test_uploader_presente(self, app_teste):
        app_teste.run()
        assert len(app_teste.file_uploader) == 1

    def test_informa_para_enviar_arquivos(self, app_teste):
        app_teste.run()
        mensagens = [i.value for i in app_teste.info]
        assert any("Selecione" in m for m in mensagens)


class TestImportacao:
    """O modulo ``app`` deve ser importavel (sem executar a UI)."""

    def test_app_e_importavel(self):
        """Regressao: a UI rodava no import, impedindo os testes.

        Este e o principal obstaculo para uma suite de testes; a interface
        foi movida para dentro de ``main()``.
        """
        import importlib
        import sys

        sys.modules.pop("app", None)
        modulo = importlib.import_module("app")
        assert hasattr(modulo, "main")
        assert callable(modulo.main)

    def test_pacote_importavel(self):
        import notas_fiscais

        assert notas_fiscais.__version__
        assert notas_fiscais.extracao is not None
        assert notas_fiscais.pipeline is not None
