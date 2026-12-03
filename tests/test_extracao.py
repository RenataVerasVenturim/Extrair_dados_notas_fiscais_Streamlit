"""Testes do motor de extracao.

O OCR e simulado: os testes operam sobre textos sinteticos e sobre o texto
OCR capturado das duas notas reais do projeto (em ``tests/fixtures/``).
"""

from __future__ import annotations

import pytest

from notas_fiscais.extracao import extrair_dados, extrair_empenho, extrair_processo
from notas_fiscais.extracao import extrair_cnpj, extrair_data_emissao, extrair_numero_nf


class TestNumeroNF:
    """Extracao do numero da NF."""

    def test_extrai_com_prefixo(self):
        valor, confianca = extrair_numero_nf("N\u00b0 000003670 fl. 1/1")
        assert valor == "000003670"
        assert confianca > 0

    def test_extrai_por_rotulo(self):
        valor, _ = extrair_numero_nf("NUMERO DA NOTA FISCAL: 000003670")
        assert valor == "000003670"

    def test_nao_extrai_cpf(self):
        """Regressao: o padrao original extraia "123.456.789" de um CPF."""
        valor, _ = extrair_numero_nf("CPF 123.456.789-00 do responsavel")
        assert valor != "123.456.789"
        assert valor is None or "456" not in valor

    def test_nao_extrai_cnpj(self):
        valor, _ = extrair_numero_nf("CNPJ 27.120.416/0001-08")
        assert valor is None or len("".join(c for c in valor if c.isdigit())) < 14

    def test_sem_numero(self):
        valor, confianca = extrair_numero_nf("documento sem numero")
        assert valor is None
        assert confianca == 0.0


class TestDataEmissao:
    """Extracao da data de emissao."""

    def test_extrai_por_rotulo_emissao(self):
        valor, _ = extrair_data_emissao("DATA DA EMISSAO 05/07/2024")
        assert valor == "05/07/2024"

    def test_prefere_emissao_sobre_vencimento(self):
        """Regressao: o padrao original devolvia a data de vencimento.

        No documento real a data de vencimento precede a de emissao; com a
        busca por rotulo, a emissao deve ser a escolhida.
        """
        texto = (
            "DATA DE VENCIMENTO 10/07/2024\n"
            "DATA DA EMISSAO 05/07/2024\n"
        )
        valor, _ = extrair_data_emissao(texto)
        assert valor == "05/07/2024"

    def test_rejeita_data_inexistente(self):
        valor, _ = extrair_data_emissao("DATA DA EMISSAO 31/02/2024")
        assert valor is None

    def test_aceita_29_fevereiro_bissexto(self):
        valor, _ = extrair_data_emissao("DATA DA EMISSAO 29/02/2024")
        assert valor == "29/02/2024"


class TestCNPJ:
    """Extracao do CNPJ."""

    def test_extrai_com_mascara(self):
        valor, _ = extrair_cnpj("CNPJ 27.120.416/0001-08")
        assert valor == "27.120.416/0001-08"

    def test_extrai_sem_mascara(self):
        valor, _ = extrair_cnpj("CNPJ 27120416000108")
        assert valor == "27.120.416/0001-08"

    def test_cnpj_invalido_mantem_valor_com_confianca_baixa(self):
        valor, confianca = extrair_cnpj("CNPJ 27.120.416/0001-99")
        assert valor == "27.120.416/0001-99"
        assert confianca <= 0.2


class TestEmpenho:
    """Extracao do empenho."""

    def test_extrai_formato_ne(self):
        valor, _ = extrair_empenho("Empenho 2024 NE 79")
        assert valor is not None
        assert "2024" in valor

    def test_rejeita_par_de_letras_invalido(self):
        """Regressao: ``[NEne]{2}`` aceitava "2024NN123456"."""
        valor, _ = extrair_empenho("Empenho 2024 NN 123456")
        assert valor is None or "NN" not in valor.replace(" ", "")


class TestProcesso:
    """Extracao do processo."""

    @pytest.mark.parametrize(
        "texto",
        [
            "PROCESSO 23069.123456/2024-12",
            "PROCESSO 23069 123456/2024-12",
            "PROCESSO 23069,123456/2024-12",
            "PROCESSO 23069-123456/2024-12",
        ],
    )
    def test_extrai_formatos(self, texto):
        valor, _ = extrair_processo(texto)
        assert valor is not None
        assert "23069" in valor

    def test_remove_espacos_internos(self):
        valor, _ = extrair_processo("PROCESSO 23069 . 123456 / 2024 - 12")
        assert valor == "23069.123456/2024-12"


class TestExtrairDados:
    """Funcao agregadora."""

    def test_extrai_todos_os_campos(self):
        texto = (
            "PROCESSO 23069.123456/2024-12\n"
            "N\u00b0 000003670\n"
            "DATA DA EMISSAO 05/07/2024\n"
            "CNPJ 27.120.416/0001-08\n"
            "Empenho 2024 NE 79\n"
        )
        resultado = extrair_dados(texto)
        assert resultado.numero_nf == "000003670"
        assert resultado.data_emissao == "05/07/2024"
        assert resultado.cnpj_empresa == "27.120.416/0001-08"
        assert resultado.empenho is not None
        assert resultado.processo is not None

    def test_texto_vazio_gera_avisos(self):
        resultado = extrair_dados("")
        assert resultado.numero_nf is None
        assert len(resultado.avisos) == 5

    def test_confianca_registrada(self):
        resultado = extrair_dados("N\u00b0 000003670")
        assert resultado.confianca is not None
        assert "numero_nf" in resultado.confianca


class TestRegressaoAmostrasReais:
    """Regressao sobre o texto OCR real das duas notas do projeto."""

    def test_nota_6(self, ocr_nota_6):
        resultado = extrair_dados(ocr_nota_6)
        assert resultado.numero_nf == "000003670"
        assert resultado.data_emissao == "05/07/2024"
        assert resultado.cnpj_empresa == "27.120.416/0001-08"

    def test_nota_7(self, ocr_nota_7):
        resultado = extrair_dados(ocr_nota_7)
        assert resultado.numero_nf == "000003671"
        assert resultado.data_emissao == "05/07/2024"
        assert resultado.cnpj_empresa == "27.120.416/0001-08"

    def test_numero_das_notas_diferem(self, ocr_nota_6, ocr_nota_7):
        """Garante que nao houve swap entre as duas amostras."""
        assert extrair_dados(ocr_nota_6).numero_nf != extrair_dados(ocr_nota_7).numero_nf
