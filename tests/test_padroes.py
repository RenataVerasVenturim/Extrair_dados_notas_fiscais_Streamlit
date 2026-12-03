"""Testes dos padroes regex de extracao.

Estes testes nao dependem do Tesseract: operam sobre texto sintetico.
"""

from __future__ import annotations

import pytest

from notas_fiscais import padroes


class TestNumeroNF:
    """Padrao do numero da nota fiscal."""

    @pytest.mark.parametrize(
        "texto,esperado",
        [
            ("N 000003670", "000003670"),
            ("N\u00b0 000003670", "000003670"),
            ("N\u00ba 000003670", "000003670"),
            ("N 000.000.123", "000.000.123"),
            ("N 000.123", "000.123"),
            ("N 123", "123"),
            ("N\u00ba 123 DATA 05/03/2024", "123"),
        ],
    )
    def test_captura_formatos_validos(self, texto, esperado):
        encontrado = padroes.NUMERO_NF.search(texto)
        assert encontrado is not None
        # O prefixo "N" e rotulo, nao faz parte do numero.
        assert encontrado.group(0).endswith(esperado)

    def test_rotulo_sem_prefixo_usa_padrao_rotulado(self):
        """Sem prefixo "N", so a busca assistida por rotulo consegue extrair."""
        assert padroes.NUMERO_NF.search("NUMERO DA NOTA FISCAL 000003670") is None
        assert padroes.NUMERO_NF_ROTULADO.search("NUMERO DA NOTA FISCAL 000003670") is not None

    @pytest.mark.parametrize(
        "texto",
        [
            "CPF 123.456.789-00",
            "valor 1.234.567.890",
            "sem numero aqui",
        ],
    )
    def test_nao_captura_falsos_positivos(self, texto):
        """Regressao do padrao original.

        Ele capturava "234.567.890" de "1.234.567.890" e "123.456.789"
        de um CPF. Nenhum dos dois deve ocurrir agora.
        """
        encontrado = padroes.NUMERO_NF.search(texto)
        if encontrado is not None:
            capturado = encontrado.group(0)
            assert capturado != "234.567.890"
            assert capturado != "123.456.789"

    def test_nao_captura_cnpj_como_nf(self):
        texto = "CNPJ 27.120.416/0001-08"
        encontrado = padroes.NUMERO_NF.search(texto)
        # O padrao pode casar, mas nao deve capturar os 14 digitos do CNPJ.
        if encontrado is not None:
            digitos = "".join(c for c in encontrado.group(0) if c.isdigit())
            assert len(digitos) < 14


class TestData:
    """Padrao de data brasileira."""

    @pytest.mark.parametrize(
        "data",
        ["01/01/2024", "05/03/2024", "31/12/2023", "29/02/2024"],
    )
    def test_formato_valido(self, data):
        assert padroes.DATA_BR.search(data) is not None

    @pytest.mark.parametrize(
        "data",
        ["00/05/2024", "32/01/2024", "15/13/2024", "15/00/2024"],
    )
    def test_formato_invalido_rejeitado(self, data):
        assert padroes.DATA_BR.search(data) is None


class TestCNPJ:
    """Padrao de CNPJ."""

    @pytest.mark.parametrize(
        "cnpj",
        [
            "27.120.416/0001-08",
            "27.120.416/000108",
            "27120416000108",
        ],
    )
    def test_aceita_mascara_e_sem_mascara(self, cnpj):
        assert padroes.CNPJ.search(cnpj) is not None

    def test_mascarado_aceita_apenas_com_mascara(self):
        assert padroes.CNPJ_MASKADO.search("27.120.416/0001-08") is not None
        assert padroes.CNPJ_MASKADO.search("27120416000108") is None

    def test_sem_mascara_aceita_apenas_14_digitos(self):
        assert padroes.CNPJ_SEM_MASCARA.search("27120416000108") is not None
        assert padroes.CNPJ_SEM_MASCARA.search("2712041600010") is None


class TestEmpenho:
    """Padrao de empenho."""

    @pytest.mark.parametrize(
        "texto",
        [
            "2024NE123456",
            "2024 NE 123456",
            "2024NE1234",
            "123/2024",
            "2024Ne123456",
            "2024ne123456",
            "2024nE123456",
            "2024NE1234567",
        ],
    )
    def test_captura_formatos_validos(self, texto):
        assert padroes.EMPENHO.search(texto) is not None

    @pytest.mark.parametrize(
        "texto",
        ["2024NN123456", "2024ee123456", "2024EN123456", "2024EN1234"],
    )
    def test_rejeita_par_de_letras_invalido(self, texto):
        """A classe original ``[NEne]{2}`` aceitava qualquer par de letras.

        A forma correta e "N" seguida de "E"; as varias combinacoes de
        caixa sao aceitas porque o OCR alterna maiusculas e minusculas.
        """
        assert padroes.EMPENHO.search(texto) is None

    def test_aceita_7_digitos(self):
        assert padroes.EMPENHO.search("2024NE1234567") is not None


class TestProcesso:
    """Padrao de processo administrativo."""

    @pytest.mark.parametrize(
        "texto",
        [
            "23069.123456/2024-12",
            "23069 123456/2024-12",
            "23069,123456/2024-12",
            "23069-123456/2024-12",
        ],
    )
    def test_captura_separadores(self, texto):
        assert padroes.PROCESSO.search(texto) is not None

    def test_tem_cinco_digitos_de_prefixo(self):
        encontrado = padroes.PROCESSO.search("23069.123456/2024-12")
        assert encontrado is not None
        assert encontrado.group(1) == "23069"

    def test_ignora_prefixo_com_outro_tamanho(self):
        """Um prefixo de 5 digitos e obrigatorio (categoria do processo)."""
        assert padroes.PROCESSO.search("1234.123456/2024-12") is None


class TestRotulos:
    """Rotulos usados para ancorar a extracao."""

    def test_rotulo_data_emissao(self):
        assert padroes.ROTULO_DATA_EMISSAO.search("DATA DA EMISSAO") is not None
        assert padroes.ROTULO_DATA_EMISSAO.search("DATA DE EMISSAO") is not None

    def test_rotulo_cnpj(self):
        assert padroes.ROTULO_CNPJ.search("CNPJ") is not None
        assert padroes.ROTULO_CNPJ.search("CNPJ/CPF") is not None

    def test_rotulo_processo(self):
        assert padroes.ROTULO_PROCESSO.search("PROCESSO") is not None
