# Extrator de Dados de Notas Fiscais

Aplicacao **Streamlit** que extrai automaticamente os dados principais de
notas fiscais (DANFE/NF-e) a partir de arquivos **PDF** ou **imagens**,
usando **Tesseract OCR**.
![InShot_20240724_162829677-ezgif com-video-to-gif-converter (2)](https://github.com/user-attachments/assets/3736fe43-9d0f-45a6-adf6-6efe63a0429d)

## Campos extraidos

| Campo            | Exemplo              |
| ---------------- | -------------------- |
| Numero da NF     | `000003670`          |
| Data de emissao  | `05/07/2024`         |
| CNPJ             | `27.120.416/0001-08` |
| Empenho          | `2024 NE 79`         |
| Processo         | `23069.123456/2024-12` |

Os resultados sao exibidos em tabela e podem ser exportados em **CSV** e
**Excel**.

---

## 1. Requisitos

- **Python 3.10 ou superior** (testado com 3.13)
- **Tesseract OCR 5.x** - e um executavel externo, instalado separadamente
  (veja a secao 2)

## 2. Instalacao do Tesseract OCR

O Tesseract **nao** e instalado pelo `pip`. Ele precisa ser instalado no
sistema operacional.

### Windows 10 / 11

1. Baixe o instalador em
   <https://github.com/UB-Mannheim/tesseract/wiki>
   (versao 64-bit recomendada).
2. Durante a instalacao, **mantenha marcada** a opcao de adicionar o
   Tesseract ao `PATH`. Se voce desmarcou, marque a opcao *"Add to PATH
   for all users"* na tela final ou defina a variavel de ambiente
   manualmente.
3. A instalacao padrao cria a pasta
   `C:\Program Files\Tesseract-OCR\`.

A aplicacao procura o executavel automaticamente, nesta ordem:

1. valor da variavel de ambiente `TESSERACT_CMD`;
2. `PATH` do sistema;
3. caminhos convencionais
   (`C:\Program Files\Tesseract-OCR\tesseract.exe`,
   `C:\Program Files (x86)\Tesseract-OCR\tesseract.exe`,
   `C:\Tesseract-OCR\tesseract.exe`).

Se o Tesseract estiver em outro local, defina a variavel:

```bat
setx TESSERACT_CMD "D:\Ferramentas\Tesseract-OCR\tesseract.exe"
```

### Idioma portugues (recomendado)

O modelo de idioma portugues **nao vem** na instalacao padrao do Windows
(que traz apenas `eng` e `osd`). Sem ele, o OCR erra caracteres em documentos
brasileiros.

1. Baixe `por.traineddata` em
   <https://github.com/tesseract-ocr/tessdata>
2. Copie o arquivo para a pasta `tessdata` do Tesseract:
   `C:\Program Files\Tesseract-OCR\tessdata\`
   (pode exigir permissao de administrador).
3. Reinicie a aplicacao.

A interface exibe um aviso quando o modelo portugues nao esta instalado.

### Linux

```bash
sudo apt install tesseract-ocr tesseract-ocr-por
```

### macOS

```bash
brew install tesseract tesseract-lang
```

---

## 3. Instalacao do projeto

```bat
git clone <url-do-repositorio>
cd Extrair_dados_notas_fiscais_Streamlit-main

python -m venv .venv
.venv\Scripts\activate

pip install -r requirements.txt
```

Para instalar tambem as ferramentas de teste:

```bat
pip install -r requirements-dev.txt
```

---

## 4. Execucao

```bat
.venv\Scripts\activate
streamlit run app.py
```

A aplicacao abre em `http://localhost:8501`.

Use `Ctrl+C` para encerrar.

---

## 5. Testes

```bat
pytest -q
```

A suite **nao exige o Tesseract instalado**: o OCR e sempre simulado. Os
testes cobrem os padroes de extracao, a validacao dos dados, a leitura
segura de documentos, o pipeline de processamento e a interface Streamlit.

Para ver a cobertura:

```bat
pytest --cov=notas_fiscais --cov-report=term-missing
```

---

## 6. Configuracao

Todas as opcoes sao controladas por variaveis de ambiente:

| Variavel          | Padrao | Descricao                                      |
| ----------------- | ------ | ---------------------------------------------- |
| `TESSERACT_CMD`   | -      | Caminho do executavel do Tesseract             |
| `TESSERACT_IDIOMA`| `por+eng` | Idiomas do OCR (ordem de preferencia)        |
| `OCR_DPI`         | `300`  | Resolucao da rasterizacao de PDF               |
| `OCR_MAX_PAGINAS` | `50`   | Maximo de paginas por documento                 |
| `OCR_MAX_ARQUIVO_MB` | `50` | Tamanho maximo de arquivo enviado (MB)      |

Exemplo (PowerShell):

```powershell
$env:TESSERACT_CMD = "D:\Ferramentas\Tesseract-OCR\tesseract.exe"
$env:OCR_MAX_PAGINAS = "20"
streamlit run app.py
```

---

## 7. Estrutura do projeto

```
.
├── app.py                      # Interface Streamlit (apenas apresentacao)
├── notas_fiscais/              # Logica de negocio (independente da UI)
│   ├── config.py               # Configuracao e descoberta do Tesseract
│   ├── padroes.py              # Padroes regex dos campos extraidos
│   ├── validacao.py            # Validacao e normalizacao dos dados
│   ├── documentos.py           # Leitura segura de PDF e imagens
│   ├── ocr.py                  # Integracao com o Tesseract
│   ├── extracao.py             # Motor de extracao dos campos
│   └── pipeline.py             # Processamento de lotes
├── tests/                      # Suite de testes (pytest)
│   └── fixtures/               # Texto OCR capturado das notas de exemplo
├── Notas/                      # Imagens de exemplo
├── Notas_pdf/                  # PDFs de exemplo
├── requirements.txt
└── requirements-dev.txt
```

A logica de negocio nao importa `streamlit`: isso permite testar a extracao
sem subir a interface e reutilizar o nucleo em outrosfrontends.

---

## 8. Notas sobre o funcionamento

- **Deteccao por conteudo**: o tipo do arquivo (PDF ou imagem) e definido
  pelos *magic bytes*, nao pela extensao. Um arquivo `.PDF` em maiusculas
  funciona normalmente.
- **Processamento pagina a pagina**: as paginas sao rasterizadas e tratadas
  individualmente, o que mantem o consumo de memoria constante mesmo em
  documentos longos.
- **Sem arquivos temporarios**: os PDF sao abertos inteiramente em memoria.
  O nome do arquivo enviado nunca e usado para construir um caminho em disco.
- **Isolamento de falhas**: um arquivo invalido ou corrompido gera um aviso
  naquela linha da tabela e **nao** interrompe o processamento dos demais.
- **Cache de OCR**: o resultado do reconhecimento e memorizado por sessao,
  evitando reprocessar o mesmo documento a cada interacao.

---

## 9. Docker (opcional)

O `devcontainer.json` incluido ja esta configurado para o Streamlit. Para
construir a imagem manualmente:

```dockerfile
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-por libgl1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0"]
```

---

## Licenca

Ver o arquivo `LICENSE`.
