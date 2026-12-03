"""Pipeline de processamento de um lote de notas fiscais.

Orquestra a leitura do documento, o OCR e a extracao, collectando erros por
arquivo para que **um documento problematico nunca impeca o processamento dos
demais**.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Iterable, Iterator

from .config import Configuracao, obter_configuracao
from .documentos import ErroDocumento, nome_seguro, paginas_do_documento
from .extracao import extrair_dados
from .ocr import ErroOCR, texto_da_imagem
from .validacao import ResultadoExtracao


@dataclass
class ResultadoArquivo:
    """Resultado do processamento de um unico arquivo enviado."""

    #: Nome original do arquivo (exibido ao usuario, nunca usado como caminho).
    nome_arquivo: str
    #: Pagina em que o campo foi encontrado (1-based), quando aplicavel.
    pagina: int | None = None
    #: Dados extraidos.
    dados: ResultadoExtracao | None = None
    #: Mensagem de erro, quando o processamento falhou.
    erro: str | None = None
    #: Tempo de processamento, em segundos.
    duracao: float = 0.0
    #: Paginas renderizadas do documento.
    total_paginas: int = 0

    @property
    def sucesso(self) -> bool:
        """Indica se o arquivo foi processado sem erro."""
        return self.erro is None and self.dados is not None

    def como_linha(self) -> dict[str, str | None]:
        """Linha da tabela exibida na interface."""
        base = {
            "Arquivo": self.nome_arquivo,
            "Pagina": self.pagina,
        }
        if self.dados:
            base.update(self.dados.como_linha())
        else:
            base.update({campo: None for campo in
                         ("numero_nf", "data_emissao", "cnpj_empresa", "empenho", "processo")})
            base["Erro"] = self.erro
        return base


@dataclass
class ResultadoLote:
    """Resultado do processamento de um lote de arquivos."""

    resultados: list[ResultadoArquivo] = field(default_factory=list)
    #: Tempo total de processamento.
    duracao: float = 0.0

    @property
    def processados(self) -> int:
        """Quantidade de arquivos processados com sucesso."""
        return sum(1 for r in self.resultados if r.sucesso)

    @property
    def com_erro(self) -> int:
        """Quantidade de arquivos que falharam."""
        return sum(1 for r in self.resultados if not r.sucesso)


def processar_arquivo(
    conteudo: bytes,
    nome_arquivo: str,
    *,
    configuracao: Configuracao | None = None,
    idiomas: str | None = None,
    extrator_ocr: Callable[[object, str | None], str] | None = None,
) -> ResultadoArquivo:
    """Processa um unico arquivo e devolve o resultado.

    ``extrator_ocr`` permite injetar uma implementacao de OCR (usada nos
    testes); por padrao usa o Tesseract real.
    """
    configuracao = configuracao or obter_configuracao()
    inicio = time.perf_counter()

    # O nome enviado pelo cliente e sanitizeado: ele nunca e usado para
    # construir caminhos e nao deve aparecer cru na interface.
    resultado = ResultadoArquivo(nome_arquivo=nome_seguro(nome_arquivo))

    try:
        paginas = paginas_do_documento(
            conteudo,
            resultado.nome_arquivo,
            dpi=configuracao.dpi,
            max_paginas=configuracao.max_paginas,
        )
    except ErroDocumento as exc:
        resultado.erro = exc.mensagem
        resultado.duracao = time.perf_counter() - inicio
        return resultado

    resultado.total_paginas = len(paginas)
    extrair_texto = extrator_ocr or texto_da_imagem

    melhor: tuple[int, ResultadoExtracao] | None = None
    texto_completo = ""

    for indice, imagem in enumerate(paginas, start=1):
        try:
            if extrator_ocr is not None:
                texto = extrair_texto(imagem, idiomas)
            else:
                texto = extrair_texto(imagem, configuracao=configuracao, idiomas=idiomas)
        except ErroOCR as exc:
            resultado.erro = str(exc)
            resultado.duracao = time.perf_counter() - inicio
            return resultado
        except Exception as exc:
            resultado.erro = f"Falha inesperada durante o OCR: {exc}"
            resultado.duracao = time.perf_counter() - inicio
            return resultado
        finally:
            imagem.close()

        texto_completo += "\n" + texto
        dados = extrair_dados(texto)

        # Mantem a pagina com mais campos preenchidos.
        preenchidos = sum(1 for v in dados.como_linha().values() if v)
        if melhor is None:
            melhor = (indice, dados)
        else:
            melhores_preenchidos = sum(1 for v in melhor[1].como_linha().values() if v)
            if preenchidos > melhores_preenchidos:
                melhor = (indice, dados)

    # Se nenhuma pagina isolada rendeu todos os campos, tenta o texto
    # combinado (o rodape de algumas DANFEs traz o numero do processo).
    if melhor is not None:
        _, dados_pagina = melhor
        combinados = extrair_dados(texto_completo)
        preenchidos_pagina = sum(1 for v in dados_pagina.como_linha().values() if v)
        preenchidos_combinado = sum(1 for v in combinados.como_linha().values() if v)
        if preenchidos_combinado > preenchidos_pagina:
            melhor = (melhor[0], combinados)

    if melhor is None:
        resultado.erro = "Nao foi possivel extrair texto do documento."
    else:
        resultado.pagina, resultado.dados = melhor

    resultado.duracao = time.perf_counter() - inicio
    return resultado


def processar_lote(
    arquivos: Iterable[tuple[str, bytes]],
    *,
    configuracao: Configuracao | None = None,
    idiomas: str | None = None,
    extrator_ocr: Callable[[object, str | None], str] | None = None,
    ao_processar: Callable[[int, int, str], None] | None = None,
) -> ResultadoLote:
    """Processa varios arquivos, isolando falhas entre eles.

    ``ao_processar`` recebe ``(indice, total, nome)`` e permite atualizar a
    barra de progresso na interface.
    """
    configuracao = configuracao or obter_configuracao()
    itens = list(arquivos)
    total = len(itens)
    inicio = time.perf_counter()

    resultados: list[ResultadoArquivo] = []
    for indice, (nome, conteudo) in enumerate(itens, start=1):
        if ao_processar:
            ao_processar(indice, total, nome)
        resultados.append(
            processar_arquivo(
                conteudo,
                nome,
                configuracao=configuracao,
                idiomas=idiomas,
                extrator_ocr=extrator_ocr,
            )
        )

    return ResultadoLote(resultados=resultados, duracao=time.perf_counter() - inicio)
