"""Testes de configuracao e descoberta portavel do Tesseract.

Nao exigem o Tesseract instalado.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from notas_fiscais import config as modulo_config


class TestLocalizarTesseract:
    """Descoberta do executavel do Tesseract."""

    def test_usa_caminho_explicito(self, tmp_path, monkeypatch):
        executavel = tmp_path / "tesseract.exe"
        executavel.write_bytes(b"fake")
        monkeypatch.setattr(sys, "platform", "Windows")
        assert modulo_config.localizar_tesseract(str(executavel)) == str(executavel)

    def test_usa_variavel_de_ambiente(self, tmp_path, monkeypatch):
        executavel = tmp_path / "tesseract.exe"
        executavel.write_bytes(b"fake")
        monkeypatch.setenv(modulo_config.ENV_TESSERACT_CMD, str(executavel))
        monkeypatch.setattr(modulo_config.shutil, "which", lambda _nome: None)
        monkeypatch.setattr(sys, "platform", "Linux")
        assert modulo_config.localizar_tesseract() == str(executavel)

    def test_variavel_de_ambiente_aceita_diretorio(self, tmp_path, monkeypatch):
        executavel = tmp_path / "tesseract.exe"
        executavel.write_bytes(b"fake")
        monkeypatch.setenv(modulo_config.ENV_TESSERACT_CMD, str(tmp_path))
        monkeypatch.setattr(modulo_config.shutil, "which", lambda _nome: None)
        monkeypatch.setattr(sys, "platform", "Linux")
        assert modulo_config.localizar_tesseract() == str(executavel)

    def test_usa_path_do_sistema(self, monkeypatch):
        monkeypatch.delenv(modulo_config.ENV_TESSERACT_CMD, raising=False)
        monkeypatch.setattr(
            modulo_config.shutil, "which", lambda _nome: r"C:\Tesseract\tesseract.exe"
        )
        monkeypatch.setattr(sys, "platform", "Windows")
        assert modulo_config.localizar_tesseract() == r"C:\Tesseract\tesseract.exe"

    def test_caminhos_convencionais_por_plataforma(self, monkeypatch):
        """Garante que cada S.O. tem candidatos proprios."""
        monkeypatch.delenv(modulo_config.ENV_TESSERACT_CMD, raising=False)
        monkeypatch.setattr(modulo_config.shutil, "which", lambda _nome: None)

        monkeypatch.setattr(sys, "platform", "Windows")
        candidatos = modulo_config._candidatos_plataforma()
        assert any("Tesseract-OCR" in c for c in candidatos)

        monkeypatch.setattr(sys, "platform", "Linux")
        candidatos = modulo_config._candidatos_plataforma()
        assert "/usr/bin/tesseract" in candidatos

        monkeypatch.setattr(sys, "platform", "Darwin")
        candidatos = modulo_config._candidatos_plataforma()
        assert any("homebrew" in c for c in candidatos)

    def test_retorna_none_quando_ausente(self, monkeypatch):
        monkeypatch.delenv(modulo_config.ENV_TESSERACT_CMD, raising=False)
        monkeypatch.setattr(modulo_config.shutil, "which", lambda _nome: None)
        monkeypatch.setattr(
            modulo_config, "_candidatos_plataforma", lambda: ()
        )
        assert modulo_config.localizar_tesseract() is None


class TestConfiguracao:
    """Configuracao efetiva."""

    def test_sem_tesseract(self, monkeypatch, reset_cache_config):
        monkeypatch.setattr(modulo_config, "localizar_tesseract", lambda *a, **k: None)
        configuracao = modulo_config.obter_configuracao(recarregar=True)
        assert not configuracao.tesseract_disponivel
        assert configuracao.caminho_tesseract is None

    def test_max_arquivo_bytes(self, reset_cache_config):
        configuracao = modulo_config.Configuracao(max_arquivo_mb=10)
        assert configuracao.max_arquivo_bytes == 10 * 1024 * 1024

    def test_usando_portugues(self):
        configuracao = modulo_config.Configuracao(idiomas_disponiveis=("por", "eng"))
        assert configuracao.usando_portugues

    def test_sem_portugues(self):
        configuracao = modulo_config.Configuracao(idiomas_disponiveis=("eng",))
        assert not configuracao.usando_portugues

    def test_dpi_do_ambiente(self, monkeypatch, reset_cache_config):
        monkeypatch.setenv(modulo_config.ENV_OCR_DPI, "150")
        monkeypatch.setattr(modulo_config, "localizar_tesseract", lambda *a, **k: None)
        configuracao = modulo_config.obter_configuracao(recarregar=True)
        assert configuracao.dpi == 150

    def test_dpi_invalido_usa_padrao(self, monkeypatch, reset_cache_config):
        monkeypatch.setenv(modulo_config.ENV_OCR_DPI, "abc")
        monkeypatch.setattr(modulo_config, "localizar_tesseract", lambda *a, **k: None)
        configuracao = modulo_config.obter_configuracao(recarregar=True)
        assert configuracao.dpi == modulo_config.DPI_PADRAO

    def test_max_paginas_do_ambiente(self, monkeypatch, reset_cache_config):
        monkeypatch.setenv(modulo_config.ENV_MAX_PAGINAS, "10")
        monkeypatch.setattr(modulo_config, "localizar_tesseract", lambda *a, **k: None)
        configuracao = modulo_config.obter_configuracao(recarregar=True)
        assert configuracao.max_paginas == 10

    def test_idioma_do_ambiente(self, monkeypatch, reset_cache_config):
        monkeypatch.setenv(modulo_config.ENV_TESSERACT_IDIOMA, "eng")
        monkeypatch.setattr(modulo_config, "localizar_tesseract", lambda *a, **k: None)
        configuracao = modulo_config.obter_configuracao(recarregar=True)
        assert configuracao.idiomas == "eng"

    def test_filtra_idiomas_nao_instalados(self, monkeypatch, reset_cache_config):
        """Se so 'eng' esta instalado, o portugues nao e solicitado."""
        monkeypatch.setattr(modulo_config, "localizar_tesseract", lambda *a, **k: "fake")
        monkeypatch.setattr(modulo_config, "_idiomas_instalados", lambda _c: ("eng", "osd"))
        configuracao = modulo_config.obter_configuracao(recarregar=True)
        assert configuracao.idiomas == "eng"


class TestErroTesseract:
    """Mensagem de erro helpful."""

    def test_mensagem_lista_caminhos(self):
        erro = modulo_config.TesseractNaoEncontrado(["/usr/bin/tesseract", "C:\\x"])
        assert "/usr/bin/tesseract" in str(erro)
        assert "C:\\x" in str(erro)
        assert modulo_config.ENV_TESSERACT_CMD in str(erro)
