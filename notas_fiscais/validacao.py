"""Validacao e normalizacao dos dados extraidos das notas fiscais.

Responsavel por garantir que apenas valores semanticamente validos sejam
apresentados ao usuario (datas reais, CNPJ com digitos verificadores
confereis, numero de NF consistente).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

# --------------------------------------------------------------------------
# Normalizacao
# --------------------------------------------------------------------------

_ESPACOS = re.compile(r"\s+")


def normalizar_texto(valor: str | None) -> str | None:
    """Normaliza espacos e remove caracteres de controle do OCR."""
    if valor is None:
        return None
    limpo = valor.replace("\ufffd", "").replace("\x00", "")
    limpo = _ESPACOS.sub(" ", limpo).strip()
    return limpo or None


def normalizar_cnpj(valor: str | None) -> str | None:
    """Formata um CNPJ como ``00.000.000/0000-00``."""
    if not valor:
        return None
    digitos = re.sub(r"\D", "", valor)
    if len(digitos) != 14:
        return None
    return f"{digitos[:2]}.{digitos[2:5]}.{digitos[5:8]}/{digitos[8:12]}-{digitos[12:]}"


def normalizar_cpf(valor: str | None) -> str | None:
    """Formata um CPF como ``000.000.000-00``."""
    if not valor:
        return None
    digitos = re.sub(r"\D", "", valor)
    if len(digitos) != 11:
        return None
    return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}"


def normalizar_numero_nf(valor: str | None) -> str | None:
    """Remove o prefixo "N"/"NF" e normaliza a pontuacao do numero da NF."""
    if not valor:
        return None
    limpo = valor.strip()
    # Remove prefixos como "N", "Nº", "NF", "NF-E", "NUM".
    limpo = re.sub(
        r"^\s*(?:num(?:ero)?\.?\s*)?(?:n\s?[°ºo]?\s*\.?\s*|nf\s*-?\s*e?\s*\.?\s*|n\s*\.?\s*)",
        "",
        limpo,
        flags=re.IGNORECASE,
    )
    limpo = limpo.strip()
    digitos = re.sub(r"\D", "", limpo)
    if not digitos:
        return None
    if len(digitos) <= 3:
        return digitos
    # Preserva os separadores de milhar quando presentes.
    grupos = limpo.split(".")
    if len(grupos) > 1 and all(g.isdigit() for g in grupos):
        return ".".join(grupos)
    return digitos


# --------------------------------------------------------------------------
# Validacoes
# --------------------------------------------------------------------------

def _digitos_verificador_cnpj(digitos: str) -> bool:
    """Confere os dois digitos verificadores de um CNPJ."""
    def _dv(base: str, pesos: list[int]) -> int:
        soma = sum(int(d) * p for d, p in zip(base, pesos))
        resto = soma % 11
        return 0 if resto < 2 else 11 - resto

    with1 = digitos[:12]
    dv1 = _dv(with1, [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    with2 = with1 + str(dv1)
    dv2 = _dv(with2, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return digitos[12:] == f"{dv1}{dv2}"


def cnpj_valido(valor: str | None) -> bool:
    """Indica se o CNPJ tem 14 digitos e digitos verificadores conferidos."""
    if not valor:
        return False
    digitos = re.sub(r"\D", "", valor)
    if len(digitos) != 14 or digitos == "0" * 14:
        return False
    return _digitos_verificador_cnpj(digitos)


def cpf_valido(valor: str | None) -> bool:
    """Indica se o CPF tem 11 digitos e digitos verificadores conferidos."""
    if not valor:
        return False
    digitos = re.sub(r"\D", "", valor)
    if len(digitos) != 11 or digitos == "0" * 11:
        return False
    for posicao in (9, 10):
        soma = sum(int(d) * (posicao + 1 - i) for i, d in enumerate(digitos[:posicao]))
        resto = (soma * 10) % 11
        esperado = 0 if resto == 10 else resto
        if int(digitos[posicao]) != esperado:
            return False
    return True


def data_valida(valor: str | None) -> bool:
    """Indica se a data existe no calendario.

    Rejeita, por exemplo, ``31/02/2024`` e ``29/02/2023``.
    """
    if not valor:
        return False
    partes = re.findall(r"\d+", valor)
    if len(partes) != 3:
        return False
    dia, mes, ano = (int(p) for p in partes)
    try:
        date(ano, mes, dia)
    except ValueError:
        return False
    return True


def data_iso(valor: str | None) -> str | None:
    """Converte ``dd/mm/aaaa`` em ``aaaa-mm-dd``."""
    if not valor or not data_valida(valor):
        return None
    dia, mes, ano = (int(p) for p in re.findall(r"\d+", valor))
    return f"{ano:04d}-{mes:02d}-{dia:02d}"


def parece_cpf(valor: str) -> bool:
    """Indica se o texto tem a forma de um CPF."""
    return bool(re.fullmatch(r"\d{3}\.?\d{3}\.?\d{3}-?\d{2}", valor.strip()))


# --------------------------------------------------------------------------
# Resultado de extracao
# --------------------------------------------------------------------------

@dataclass
class ResultadoExtracao:
    """Dados extraidos de uma nota fiscal, com metadados de origem."""

    numero_nf: str | None = None
    data_emissao: str | None = None
    cnpj_empresa: str | None = None
    empenho: str | None = None
    processo: str | None = None

    #: Confianca (0 a 1) de cada campo, calculada durante a extracao.
    confianca: dict[str, float] | None = None

    #: Observacoes sobre campos ausentes ou de baixa confianca.
    avisos: list[str] | None = None

    def como_linha(self) -> dict[str, str | None]:
        """Converte para o dicionario exibido na tabela da interface."""
        return {
            "numero_nf": self.numero_nf,
            "data_emissao": self.data_emissao,
            "cnpj_empresa": self.cnpj_empresa,
            "empenho": self.empenho,
            "processo": self.processo,
        }

    def para_dataframe(self):
        """Converte para um DataFrame do pandas (uma linha)."""
        import pandas as pd

        return pd.DataFrame([self.como_linha()])
