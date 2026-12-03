"""Interface Streamlit do Extrator de Notas Fiscais.

Este modulo contem **apenas** a camada de apresentacao. Toda a logica de
negocio vive no pacote :mod:`notas_fiscais`, o que permite testar a extracao
sem subir o Streamlit.
"""

from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import streamlit as st
from PIL import Image

from notas_fiscais.config import TesseractNaoEncontrado, obter_configuracao
from notas_fiscais.documentos import nome_seguro
from notas_fiscais.ocr import ErroOCR, versao_tesseract
from notas_fiscais.pipeline import processar_lote

#: Logo da instituicao, exibida na barra lateral.
LOGO = Path(__file__).resolve().parent / "notas_fiscais" / "assets" / "logo.png"

#: Rotulos exibidos na tabela de resultados.
COLUNAS = {
    "Arquivo": "Arquivo",
    "Pagina": "Pag.",
    "numero_nf": "N\u00ba da NF",
    "data_emissao": "Data de emiss\u00e3o",
    "cnpj_empresa": "CNPJ",
    "empenho": "Empenho",
    "processo": "Processo",
}

#: Ordem das colunas exibidas.
ORDEM_COLUNAS = list(COLUNAS.keys())


def _configurar_pagina() -> None:
    """Define o layout da pagina."""
    st.set_page_config(
        page_title="Extrator de Notas Fiscais",
        page_icon="\U0001F4C4",
        layout="wide",
    )


def _barra_lateral() -> None:
    """Exibe o logo e o estado do ambiente na barra lateral."""
    with st.sidebar:
        if LOGO.is_file():
            st.image(str(LOGO), width=90)
        st.markdown("### Extrator de Notas Fiscais")
        st.caption("Tesseract OCR + Streamlit")


@st.cache_data(show_spinner=False)
def _ocr_por_bytes(png_bytes: bytes, idiomas: str) -> str:
    """Memoiza o texto OCR de uma pagina.

    Evita reprocessar o mesmo documento a cada interacao do Streamlit.
    """
    from notas_fiscais.ocr import texto_da_imagem

    with Image.open(io.BytesIO(png_bytes)) as imagem:
        imagem = imagem.convert("RGB")
        return texto_da_imagem(imagem, idiomas=idiomas)


def _ocr_com_cache(imagem, idiomas: str | None) -> str:
    """Extractor de OCR que reaproveita resultados anteriores."""
    buffer = io.BytesIO()
    imagem.save(buffer, format="PNG")
    return _ocr_por_bytes(buffer.getvalue(), idiomas or obter_configuracao().idiomas)


def _mostrar_status_ambiente() -> None:
    """Exibe o estado do Tesseract e dos idiomas instalados."""
    configuracao = obter_configuracao()

    if not configuracao.tesseract_disponivel:
        st.error(
            "**Tesseract OCR n\u00e3o encontrado.**\n\n"
            "Instale o Tesseract e reinicie a aplica\u00e7\u00e3o. "
            "No Windows, o instalador oficial est\u00e1 em "
            "github.com/UB-Mannheim/tesseract/wiki. "
            "Alternativamente, defina a vari\u00e1vel de ambiente "
            "`TESSERACT_CMD` com o caminho completo do execut\u00e1vel."
        )
        return

    detalhes = [
        f"**Execut\u00e1vel:** `{configuracao.caminho_tesseract}`",
        f"**Idiomas OCR:** `{configuracao.idiomas}`",
    ]
    versao = versao_tesseract(configuracao)
    if versao:
        detalhes.append(f"**Vers\u00e3o:** {versao}")

    with st.expander("Ambiente de OCR", expanded=not configuracao.usando_portugues):
        for linha in detalhes:
            st.markdown(linha)

        if not configuracao.usando_portugues:
            st.warning(
                "O modelo de idioma **portugu\u00eas** (`por.traineddata`) n\u00e3o "
                "est\u00e1 instalado. O OCR est\u00e1 usando apenas "
                f"`{configuracao.idiomas_disponiveis or 'nenhum'}`, o que reduz a "
                "precis\u00e3o em notas fiscais brasileiras.\n\n"
                "No Windows, baixe `por.traineddata` em "
                "github.com/tesseract-ocr/tessdata e coloque-o na pasta "
                "`tessdata` do Tesseract."
            )


def _tabela_resultados(lote) -> pd.DataFrame:
    """Monta o DataFrame exibido ao usuario."""
    if not lote.resultados:
        return pd.DataFrame(columns=ORDEM_COLUNAS)

    linhas = [r.como_linha() for r in lote.resultados]
    quadro = pd.DataFrame(linhas)
    for coluna in ORDEM_COLUNAS:
        if coluna not in quadro.columns:
            quadro[coluna] = None
    quadro = quadro[ORDEM_COLUNAS]
    quadro = quadro.rename(columns=COLUNAS)
    return quadro


def _baixar(quadro: pd.DataFrame, formato: str, rotulo: str, mime: str) -> None:
    """Prepara um arquivo para download."""
    buffer = io.BytesIO()
    if formato == "csv":
        # ``utf-8-sig`` garante acentuacao correta ao abrir no Excel.
        quadro.to_csv(buffer, index=False, sep=";", encoding="utf-8-sig")
    else:
        quadro.to_excel(buffer, index=False)
    buffer.seek(0)
    st.download_button(
        rotulo,
        data=buffer.getvalue(),
        file_name=f"notas_fiscais_extraidas.{formato}",
        mime=mime,
    )


def main() -> None:
    """Ponto de entrada da aplicacao Streamlit."""
    _configurar_pagina()
    _barra_lateral()

    st.title("Extrator de dados de Notas Fiscais")
    st.caption(
        "Envie arquivos PDF ou imagens para extrair automaticamente n\u00famero da NF, "
        "data de emiss\u00e3o, CNPJ, empenho e processo."
    )

    _mostrar_status_ambiente()

    uploaded_files = st.file_uploader(
        "Envie os arquivos (PDF ou Imagem)",
        type=["pdf", "png", "jpg", "jpeg", "bmp", "gif", "tif", "tiff"],
        accept_multiple_files=True,
    )

    if not uploaded_files:
        st.info("Selecione um ou mais arquivos para iniciar a extra\u00e7\u00e3o.")
        return

    configuracao = obter_configuracao()
    if not configuracao.tesseract_disponivel:
        return

    # Le os arquivos com limite de tamanho. O conteudo fica em memoria e o
    # nome original nunca e usado para construir caminhos em disco.
    arquivos: list[tuple[str, bytes]] = []
    excedidos: list[str] = []

    for arquivo in uploaded_files:
        if arquivo.size > configuracao.max_arquivo_bytes:
            excedidos.append(
                f"{nome_seguro(arquivo.name)} "
                f"({arquivo.size / 1024 / 1024:.1f} MB, limite "
                f"{configuracao.max_arquivo_mb} MB)"
            )
            continue
        arquivos.append((nome_seguro(arquivo.name), arquivo.getvalue()))

    for descricao in excedidos:
        st.error(f"Arquivo ignorado por exceder o limite de tamanho: {descricao}")

    if not arquivos:
        return

    if st.button(f"Processar {len(arquivos)} arquivo(s)", type="primary"):
        barra = st.progress(0.0, text="Preparando...")

        def atualizar(indice: int, total: int, nome: str) -> None:
            barra.progress(
                (indice - 1) / total,
                text=f"Processando {indice}/{total}: {nome}",
            )

        try:
            with st.spinner("Executando o reconhecimento optico..."):
                lote = processar_lote(
                    arquivos,
                    configuracao=configuracao,
                    extrator_ocr=_ocr_com_cache,
                    ao_processar=atualizar,
                )
        except TesseractNaoEncontrado as exc:
            barra.empty()
            st.error(str(exc))
            return
        except ErroOCR as exc:
            barra.empty()
            st.error(f"Falha no OCR: {exc}")
            return

        barra.progress(1.0, text="Concluido")
        barra.empty()

        st.session_state["lote"] = lote

    lote = st.session_state.get("lote")
    if lote is None:
        return

    quadro = _tabela_resultados(lote)

    coluna_resumo, _ = st.columns([3, 1])
    with coluna_resumo:
        st.success(
            f"Processamento conclu\u00eddo em {lote.duracao:.1f}s \u2014 "
            f"{lote.processados} processado(s), {lote.com_erro} com erro."
        )

    st.dataframe(quadro, use_container_width=True, hide_index=True)

    if not quadro.empty:
        coluna_csv, coluna_xlsx = st.columns(2)
        with coluna_csv:
            _baixar(
                quadro,
                "csv",
                "\U0001F4E5 Baixar CSV",
                "text/csv",
            )
        with coluna_xlsx:
            _baixar(
                quadro,
                "xlsx",
                "\U0001F4E6 Baixar Excel",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

    with st.expander("Detalhes e avisos"):
        for resultado in lote.resultados:
            cabecalho = f"{resultado.nome_arquivo} \u2014 {resultado.duracao:.1f}s"
            if resultado.erro:
                st.error(f"{cabecalho}: {resultado.erro}", icon="\u26A0\uFE0F")
                continue
            st.markdown(f"**{cabecalho}**")
            if resultado.dados and resultado.dados.avisos:
                for aviso in resultado.dados.avisos:
                    st.warning(aviso, icon="\u26A0\uFE0F")
            if resultado.dados and resultado.dados.confianca:
                st.caption(
                    "Confianca: "
                    + ", ".join(
                        f"{campo} {nota:.0%}"
                        for campo, nota in resultado.dados.confianca.items()
                        if nota
                    )
                )


if __name__ == "__main__":
    main()
