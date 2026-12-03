"""Testes de validacao e normalizacao dos dados extraidos."""

from __future__ import annotations

import pytest

from notas_fiscais import validacao


class TestDataValida:
    """Validacao de calendario."""

    @pytest.mark.parametrize(
        "data",
        ["01/01/2024", "29/02/2024", "31/12/2023", "05/07/2024"],
    )
    def test_aceita_datas_existentes(self, data):
        assert validacao.data_valida(data)

    @pytest.mark.parametrize(
        "data",
        ["31/02/2024", "29/02/2023", "00/01/2024", "01/00/2024", "01/13/2024"],
    )
    def test_rejeita_datas_inexistentes(self, data):
        assert not validacao.data_valida(data)

    def test_data_iso(self):
        assert validacao.data_iso("05/07/2024") == "2024-07-05"

    def test_data_iso_invalida(self):
        assert validacao.data_iso("31/02/2024") is None


class TestCNPJ:
    """Validacao de CNPJ."""

    def test_aceita_cnpj_com_dv_correto(self):
        assert validacao.cnpj_valido("27.120.416/0001-08")

    def test_rejeita_cnpj_com_dv_errado(self):
        assert not validacao.cnpj_valido("27.120.416/0001-99")

    def test_rejeita_cnpj_com_tamanho_errado(self):
        assert not validacao.cnpj_valido("27.120.416/0001")

    def test_rejeita_cnpj_zerado(self):
        assert not validacao.cnpj_valido("00.000.000/0000-00")

    def test_normaliza(self):
        assert validacao.normalizar_cnpj("27120416000108") == "27.120.416/0001-08"


class TestCPF:
    """Validacao de CPF."""

    def test_aceita_cpf_com_dv_correto(self):
        assert validacao.cpf_valido("111.444.777-35")

    def test_rejeita_cpf_com_dv_errado(self):
        assert not validacao.cpf_valido("123.456.789-00")

    def test_normaliza(self):
        assert validacao.normalizar_cpf("11144477735") == "111.444.777-35"


class TestNormalizacao:
    """Normalizacao de texto e numero da NF."""

    def test_normaliza_texto_remove_caracteres_de_controle(self):
        """O byte invalido do OCR (U+FFFD) e removido."""
        assert validacao.normalizar_texto("N\u00b0\ufffd 000003670") == "N\u00b0 000003670"
        assert "\ufffd" not in (validacao.normalizar_texto("a\ufffdb") or "")

    def test_normaliza_texto_vazio(self):
        assert validacao.normalizar_texto("   ") is None
        assert validacao.normalizar_texto(None) is None

    @pytest.mark.parametrize(
        "entrada,esperado",
        [
            ("N\u00b0 000003670", "000003670"),
            ("N 000.000.123", "000.000.123"),
            ("123", "123"),
            ("N 000.123", "000.123"),
        ],
    )
    def test_normaliza_numero_nf(self, entrada, esperado):
        assert validacao.normalizar_numero_nf(entrada) == esperado

    def test_parece_cpf(self):
        assert validacao.parece_cpf("123.456.789-00")
        assert validacao.parece_cpf("12345678900")
        assert not validacao.parece_cpf("000003670")
