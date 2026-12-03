"""Padroes de extracao dos campos de notas fiscais.

Os padroes foram reescritos a partir dos padroes originais do projeto para
corrigir os defeitos identificados:

* o padrao do numero da NF tinha uma alternancia de topo sem agrupamento,
  o que fazia o Python aplicar o ramo ``[0-9]{3}\\.[0-9]{3}\\.[0-9]{3}`` em
  qualquer posicao do texto, capturando parcialmente numeros e produzindo
  falsos positivos a partir de CPFs;
* o padrao de data validava apenas a forma, aceitando 31/02 e 29/02 de anos
  nao bissextos;
* o padrao de CNPJ exigia a mascara exata e nao validava os digitos
  verificadores;
* o padrao de empenho usava a classe ``[NEne]{2}``, que aceita qualquer par
  de letras do conjunto em vez de "N seguido de E";
* o padrao de processo nao aceitava hifen como separador e exigia
  obrigatoriamente dois digitos finais.

A extracao e feita por rotulo (o campo e procurado na janela de texto que
segue a palavra-chave), com o padrao posicional original como reserva. Isso
evita que, por exemplo, a data de vencimento seja capturada no lugar da data
de emissao.
"""

from __future__ import annotations

import re

# --------------------------------------------------------------------------
# Padroes base (por campo)
# --------------------------------------------------------------------------

#: Numero da nota fiscal. Aceita o prefixo "N"/"NF" seguido de simbolo
#: opcional e de 1 a 3 grupos numericos separados por ponto.
#: Ex.: "N 000003670", "N 000.000.123", "N 123".
NUMERO_NF = re.compile(
    r"""
    (?<![\w.])                 # nao iniciar no meio de um token
    (?:
        N\s?[°ºo]?\s?\.?\s?    # prefixo "N", "Nº", "N°", "No"
        (\d{1,3}(?:\.\d{3})*|\d{1,10})   # grupos de 3 ou sequencia simples
        |
        (\d{1,3}\.\d{3}\.\d{3})(?!\s*-\d{2})   # 000.000.123, mas nao um CPF
    )
    (?![\d.])                  # nao terminar no meio de um numero
    """,
    re.VERBOSE | re.IGNORECASE,
)

#: Numero da nota fiscal usado na busca **assistida por rotulo**.
#: Quando existe um rotulo explicito ("NUMERO DA NOTA FISCAL: 000003670"),
#: basta uma sequencia de digitos; nesse contexto o risco de falso positivo
#: e muito menor do que na busca livre.
NUMERO_NF_ROTULADO = re.compile(
    r"""
    (?<![\w.])
    (\d{1,10}(?:\.\d{3}){0,2})
    (?![\d.])
    """,
    re.VERBOSE,
)

#: Data no formato brasileiro dd/mm/aaaa. A validacao de calendario
#: (dias 31/02, 29/02 em ano nao bissexto) e feita em ``validacao.py``.
DATA_BR = re.compile(r"\b(0[1-9]|[12]\d|3[01])/(0[1-9]|1[0-2])/(\d{4})\b")

#: CNPJ com mascara (formato usual da DANFE).
CNPJ_MASKADO = re.compile(r"\b(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})\b")

#: CNPJ sem mascara, como sequencia de exatamente 14 digitos.
CNPJ_SEM_MASCARA = re.compile(r"\b(\d{14})\b")

#: CNPJ com ou sem mascara.
CNPJ = re.compile(r"\b(\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2})\b")

#: CPF com ou sem mascara, usado para descartar falsos positivos do numero
#: da NF (o padrao original extraia "123.456.789" de um CPF).
CPF = re.compile(r"\b(\d{3}\.?\d{3}\.?\d{3}-?\d{2})\b")

#: Empenho. Formatos aceitos:
#: "2024NE123456", "2024 NE 123456", "123/2024", "2024NE12".
#:
#: A classe ``[Nn][eE]`` substitui a original ``[NEne]{2}``, que aceitava
#: qualquer par de letras do conjunto (inclusive "NN" e "ee"). A ordem das
#: letras e preservada - "N" (numero) seguida de "E" (empenho) -, mas o
#: caixa de cada letra pode variar, como ocorre no OCR.
EMPENHO = re.compile(
    r"""
    (?<![\w/])
    (?:
        (?:[12]\d{3})\s*[Nn][eE]\s*\d{1,7}   # 2024 NE 123456
        |
        \d{1,6}\s*\/\s*[12]\d{3}          # 123 / 2024
    )
    (?![\w/])
    """,
    re.VERBOSE,
)

#: Processo administrativo no formato 23069.nnnnnn/aaaa-nn.
PROCESSO = re.compile(
    r"""
    (?<![\w/])
    (\d{5})
    [\s.,\-]*                # separador entre o prefixo e o numero
    (\d{4,8})
    \s*\/\s*
    (\d{4})
    [\s\-]*
    (\d{1,2})?
    (?![\d/])
    """,
    re.VERBOSE,
)

# --------------------------------------------------------------------------
# Rotulos usados para ancorar a extracao
# --------------------------------------------------------------------------

#: Rotulos de "numero da nota fiscal", em ordem de especificidade.
ROTULOS_NUMERO_NF = (
    r"n[º°o]?\s*(?:da\s+|de\s+)?(?:nota\s*fiscal|nf|nf-e|nota)",
    r"(?:numero|n[º°o]|n)[\s\.]*(?:da\s+)?(?:nota\s*fiscal|nf|nf-e)",
    r"numero\s+da\s+nota",
    r"numero\s+nf",
)

#: Rotulos de "data de emissao".
ROTULOS_DATA_EMISSAO = (
    r"data\s+(?:de\s+|da\s+)?emiss[ãa]o",
    r"data\s+de\s+sa[íi]da",
    r"emiss[ãa]o",
)

#: Rotulos de "processo".
ROTULOS_PROCESSO = (
    r"processo",
    r"proc[.,]?\s*n[º°]?",
)

#: Rotulos de "empenho".
ROTULOS_EMPENHO = (
    r"empenho",
    r"emp[.,]?\s*n[º°]?",
)

#: Rotulos de "cnpj do emitente".
#:
#: O rotulo da DANFE costuma vir como "CNPJ/CPF" e o OCR frequentemente
#: troca o "J" por "I" ("CNPI/ CPF"), por isso o padrao tolera essa
#: confusao. A distincao emitente x destinatario x transportador e feita
#: pela posicao no documento (ver :mod:`notas_fiscais.extracao`).
ROTULOS_CNPJ = (
    r"cnpj",
    r"cnpj\s*/?\s*cpf",
    r"cnpj\s*/\s*cpf",
)

#: Secao da DANFE que contem o CNPJ do emitente (bloco "IDENTIFICACAO DO
#: EMITENTE"). O transporteador aparece bem depois, em outra secao.
ROTULO_EMITENTE = re.compile(
    r"identifica[çc][ãa]o\s+do\s+emitente|"
    r"identifica[çc][ãa]o\s+do\s+prestador",
    re.IGNORECASE,
)

#: Secoes que aparecem **depois** do emitente e que tambem contem CNPJ.
#: Quando um destes e encontrado, o CNPJ do emitente ja foi lido.
SECOES_POS_EMITENTE = re.compile(
    r"destinat[áa]rio\s*/\s*remetente|"
    r"transportador\s*/\s+volumes|"
    r"calculo\s+do\s+imposto",
    re.IGNORECASE,
)

# --------------------------------------------------------------------------
# Compilacao dos rotulos
# --------------------------------------------------------------------------

def _compilar_rotulos(rotulos: tuple[str, ...]) -> re.Pattern[str]:
    """Compila uma tupla de rotulos em uma alternancia unica."""
    return re.compile("|".join(f"(?:{r})" for r in rotulos), re.IGNORECASE)


ROTULO_NUMERO_NF = _compilar_rotulos(ROTULOS_NUMERO_NF)
ROTULO_DATA_EMISSAO = _compilar_rotulos(ROTULOS_DATA_EMISSAO)
ROTULO_PROCESSO = _compilar_rotulos(ROTULOS_PROCESSO)
ROTULO_EMPENHO = _compilar_rotulos(ROTULOS_EMPENHO)
ROTULO_CNPJ = _compilar_rotulos(ROTULOS_CNPJ)

#: Janela (em caracteres) percorrida a frente do rotulo durante a busca.
JANELA_BUSCA = 160
