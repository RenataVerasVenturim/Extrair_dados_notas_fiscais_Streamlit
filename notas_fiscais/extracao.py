"""Motor de extracao dos campos de notas fiscais.

Opera sobre o **texto** obtido por OCR: nao conhece o Tesseract nem o
Streamlit, o que permite testá-lo de forma isolada.
"""

from __future__ import annotations

import re

from . import padroes
from .validacao import (
    ResultadoExtracao,
    cnpj_valido,
    cpf_valido,
    data_iso,
    data_valida,
    normalizar_cnpj,
    normalizar_numero_nf,
    normalizar_texto,
    parece_cpf,
)

#: Campos extraidos, na ordem em que aparecem na tabela da interface.
CAMPOS = ("numero_nf", "data_emissao", "cnpj_empresa", "empenho", "processo")


# --------------------------------------------------------------------------
# Busca assistida por rotulo
# --------------------------------------------------------------------------

def _janela(texto: str, posicao: int, tamanho: int) -> str:
    """Recorta a janela de busca a frente de uma posicao."""
    return texto[posicao : posicao + tamanho]


def _buscar_por_rotulo(
    texto: str,
    rotulo: re.Pattern[str],
    padrao: re.Pattern[str],
    *,
    tamanho_janela: int = padroes.JANELA_BUSCA,
) -> tuple[str | None, float]:
    """Procura um padrao na janela que segue cada ocorrencia de um rotulo.

    Devolve o valor encontrado e uma confianca: 1,0 quando o padrao aparece
    na primeira janela (rotulo explicito), decrescendo a cada ocorrencia
    seguinte, e 0,0 quando nada e encontrado.
    """
    melhor_valor: str | None = None
    melhor_confianca = 0.0

    for indice, correspondencia in enumerate(rotulo.finditer(texto)):
        if indice >= 5:  # limita a busca aos primeiros rotulos relevantes
            break
        janela = _janela(texto, correspondencia.end(), tamanho_janela)
        encontrado = padrao.search(janela)
        if encontrado:
            confianca = max(0.5, 1.0 - indice * 0.15)
            if melhor_valor is None or confianca > melhor_confianca:
                melhor_valor = encontrado.group(0)
                melhor_confianca = confianca

    return melhor_valor, melhor_confianca


def _primeira_correspondencia(
    texto: str, padrao: re.Pattern[str]
) -> tuple[str | None, float]:
    """Retorna a primeira correspondencia do padrao, com confianca baixa."""
    encontrado = padrao.search(texto)
    if not encontrado:
        return None, 0.0
    return encontrado.group(0), 0.3


# --------------------------------------------------------------------------
# Extracao por campo
# --------------------------------------------------------------------------

def extrair_numero_nf(texto: str) -> tuple[str | None, float]:
    """Extrai o numero da nota fiscal.

    Descarta valores que na verdade sao CPFs, evitando o falso positivo
    observado no padrao original (``123.456.789-00`` era lido como NF).
    """
    # 1) Busca assistida por rotulo: contexto explicito, aceita digitos
    #    simples ("NUMERO DA NOTA FISCAL: 000003670").
    valor, confianca = _buscar_por_rotulo(
        texto, padroes.ROTULO_NUMERO_NF, padroes.NUMERO_NF_ROTULADO
    )
    if valor:
        normalizado = normalizar_numero_nf(valor)
        if normalizado:
            return normalizado, confianca

    # 2) Busca livre: exige prefixo "N" ou tres grupos de digitos.
    valor, confianca = _primeira_correspondencia(texto, padroes.NUMERO_NF)
    if not valor:
        return None, 0.0

    limpo = valor.strip()
    if parece_cpf(limpo):
        return None, 0.0

    # Um CNPJ tambem tem forma numerica pontuada: descarta.
    digitos = re.sub(r"\D", "", limpo)
    if len(digitos) == 14:
        return None, 0.0

    normalizado = normalizar_numero_nf(limpo)
    if normalizado:
        return normalizado, confianca * 0.8
    return None, 0.0


def extrair_data_emissao(texto: str) -> tuple[str | None, float]:
    """Extrai a data de emissao, rejeitando datas inexistentes.

    A busca por rotulo evita que a data de **vencimento** (que normalmente
    aparece antes no documento) seja capturada no lugar da emissao.
    """
    candidatos: list[tuple[str, float]] = []

    valor, confianca = _buscar_por_rotulo(
        texto, padroes.ROTULO_DATA_EMISSAO, padroes.DATA_BR
    )
    if valor:
        candidatos.append((valor, confianca))

    if not candidatos:
        valor, confianca = _primeira_correspondencia(texto, padroes.DATA_BR)
        if valor:
            candidatos.append((valor, confianca * 0.8))

    for valor, confianca in candidatos:
        if data_valida(valor):
            return valor, confianca
    return None, 0.0


def _cnpjs_validos(texto: str) -> list[tuple[str, int]]:
    """Lista os CNPJ com digitos verificadores validos e sua posicao.

    A posicao e usada para preferir o CNPJ do **emitente**, que e o primeiro
    da DANFE (o destinatario e o transportador vem depois).
    """
    encontrados: list[tuple[str, int]] = []
    vistos: set[str] = set()

    for padrao in (padroes.CNPJ_MASKADO, padroes.CNPJ_SEM_MASCARA):
        for correspondencia in padrao.finditer(texto):
            normalizado = normalizar_cnpj(correspondencia.group(1))
            if not normalizado or not cnpj_valido(normalizado):
                continue
            if normalizado in vistos:
                continue
            vistos.add(normalizado)
            encontrados.append((normalizado, correspondencia.start()))

    encontrados.sort(key=lambda par: par[1])
    return encontrados


def extrair_cnpj(texto: str) -> tuple[str | None, float]:
    """Extrai o CNPJ da empresa emitente.

    Estrategia, em ordem de preferencia:

    1. o CNPJ que aparece na secao "IDENTIFICACAO DO EMITENTE";
    2. o CNPJ associado ao rotulo "CNPJ" (ou "CNPI/ CPF", que e como o
       OCR costuma ler o rotulo da DANFE);
    3. o primeiro CNPJ valido do documento.

    Quando nenhum CNPJ tem digitos verificadores validos, devolve o
    primeiro encontrado com confianca reduzida, para nao perder a
    informacao.
    """
    validos = _cnpjs_validos(texto)

    # 1) Secao do emitente.
    secao = padroes.ROTULO_EMITENTE.search(texto)
    if secao:
        limite = padroes.SECOES_POS_EMITENTE.search(texto, secao.end())
        fim = limite.start() if limite else len(texto)
        for cnpj, posicao in validos:
            if secao.end() <= posicao < fim:
                return cnpj, 1.0

    # 2) Rotulo "CNPJ" (com tolerancia ao ruido de OCR "CNPI").
    valor, confianca = _buscar_por_rotulo(texto, padroes.ROTULO_CNPJ, padroes.CNPJ)
    if valor:
        normalizado = normalizar_cnpj(valor)
        if normalizado:
            if cnpj_valido(normalizado):
                return normalizado, confianca
            return normalizado, min(confianca, 0.2)

    # 3) Primeiro CNPJ valido do documento.
    if validos:
        return validos[0][0], 0.5

    # 4) Nenhum valido: devolve o primeiro encontrado, com confianca baixa.
    inconcreto = padroes.CNPJ.search(texto)
    if inconcreto:
        normalizado = normalizar_cnpj(inconcreto.group(1))
        if normalizado:
            return normalizado, 0.2

    return None, 0.0


def extrair_empenho(texto: str) -> tuple[str | None, float]:
    """Extrai o numero de empenho.

    O padrao original aceitava a classe ``[NEne]{2}``, que casava com
    qualquer par de letras do conjunto. Aqui exige-se "N" seguido de "E".
    """
    valor, confianca = _buscar_por_rotulo(texto, padroes.ROTULO_EMPENHO, padroes.EMPENHO)

    if not valor:
        valor, confianca = _primeira_correspondencia(texto, padroes.EMPENHO)

    if not valor:
        return None, 0.0

    normalizado = normalizar_texto(valor)
    return normalizado, confianca


def extrair_processo(texto: str) -> tuple[str | None, float]:
    """Extrai o numero do processo administrativo."""
    valor, confianca = _buscar_por_rotulo(texto, padroes.ROTULO_PROCESSO, padroes.PROCESSO)

    if not valor:
        valor, confianca = _primeira_correspondencia(texto, padroes.PROCESSO)

    if not valor:
        return None, 0.0

    normalizado = normalizar_texto(valor)
    if not normalizado:
        return None, 0.0

    # Remove espacos internosn preservando os separadores significativos.
    compacto = re.sub(r"\s*([.,\-/])\s*", r"\1", normalizado)
    return compacto, confianca


# --------------------------------------------------------------------------
# API principal
# --------------------------------------------------------------------------

_EXTRATORES = {
    "numero_nf": extrair_numero_nf,
    "data_emissao": extrair_data_emissao,
    "cnpj_empresa": extrair_cnpj,
    "empenho": extrair_empenho,
    "processo": extrair_processo,
}

#: Rotulos exibidos no aviso de campo ausente.
_NOMES_CAMPO = {
    "numero_nf": "Numero da NF",
    "data_emissao": "Data de emissao",
    "cnpj_empresa": "CNPJ",
    "empenho": "Empenho",
    "processo": "Processo",
}


def extrair_dados(texto: str) -> ResultadoExtracao:
    """Extrai os cinco campos da nota fiscal a partir do texto OCR."""
    valores: dict[str, str | None] = {}
    confianca: dict[str, float] = {}
    avisos: list[str] = []

    for campo, extrator in _EXTRATORES.items():
        valor, nota = extrator(texto or "")
        valores[campo] = valor
        confianca[campo] = nota
        if valor is None:
            avisos.append(f"{_NOMES_CAMPO[campo]}: nao encontrado no documento.")

    if valores["cnpj_empresa"] and not cnpj_valido(valores["cnpj_empresa"]):
        avisos.append(
            "CNPJ: digitos verificadores nao conferem; "
            "confirme o valor manualmente."
        )

    if valores["data_emissao"] and not data_valida(valores["data_emissao"]):
        avisos.append("Data de emissao: valor invalido no calendario.")

    return ResultadoExtracao(
        numero_nf=valores["numero_nf"],
        data_emissao=valores["data_emissao"],
        cnpj_empresa=valores["cnpj_empresa"],
        empenho=valores["empenho"],
        processo=valores["processo"],
        confianca=confianca,
        avisos=avisos,
    )


def extrair_dados_da_imagem(imagem, *, idiomas: str | None = None) -> ResultadoExtracao:
    """Extrai os dados de uma imagem (faz o OCR e aplica a extracao)."""
    from .ocr import texto_da_imagem

    texto = texto_da_imagem(imagem, idiomas=idiomas)
    return extrair_dados(texto)
