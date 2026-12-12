import io
import unicodedata
import zipfile
from pathlib import Path
import pandas as pd
import requests

HEADERS_HTTP = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}


def _normalizar_texto(texto: str) -> str:
    """Remove acentos e converte para maiúsculas (ex: 'Catalão' -> 'CATALAO')."""
    nfkd = unicodedata.normalize("NFKD", texto.strip())
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return sem_acento.upper()


def _pedir_intervalo_anos() -> tuple[int, int]:
    """Solicita e valida o intervalo de anos para download no INMET."""
    while True:
        try:
            ano_ini = int(input("Ano inicial (ex: 2007): ").strip())
            ano_fim = int(input("Ano final (ex: 2026): ").strip())
            if 2000 <= ano_ini <= ano_fim <= 2026:
                return ano_ini, ano_fim
            print("Intervalo inválido. Informe anos entre 2000 e 2026 (inicial <= final).")
        except ValueError:
            print("Digite apenas números inteiros para os anos.")


def carregar_csv_proprio() -> list[Path]:
    """Carrega um arquivo CSV único ou todos os CSVs de uma pasta informada pelo usuário."""
    entrada = input("Informe o caminho do arquivo .csv (ou da pasta com CSVs): ").strip()
    caminho = Path(entrada.strip('"').strip("'"))

    if not caminho.exists():
        raise FileNotFoundError(f"Caminho não encontrado: {caminho}")

    if caminho.is_file():
        if caminho.suffix.lower() != ".csv":
            raise ValueError("O arquivo informado não possui extensão .csv.")
        return [caminho]

    arquivos = sorted(
        p for p in caminho.iterdir() if p.is_file() and p.suffix.lower() == ".csv"
    )
    if not arquivos:
        raise FileNotFoundError(f"Nenhum arquivo .csv encontrado em: {caminho}")

    print(f"{len(arquivos)} arquivo(s) CSV localizado(s) em '{caminho}'.")
    return arquivos


def extrair_inmet_automaticas() -> list[Path]:
    """
    Extrai dados históricos das estações automáticas do INMET (.zip anuais),
    permitindo baixar a base global ou filtrar por uma cidade/estação específica.
    """
    print("\n--- Extração INMET (Estações Automáticas) ---")
    print("[1] Cidade ou código de estação específica (ex: Catalão ou A034)")
    print("[2] Dados globais (todas as estações automáticas do INMET)")

    escopo = input("Escolha uma opção (1 ou 2): ").strip()
    while escopo not in {"1", "2"}:
        escopo = input("Opção inválida. Digite 1 (cidade específica) ou 2 (global): ").strip()

    modo_global = escopo == "2"
    filtro_norm = ""

    if modo_global:
        pasta_destino = Path("data/raw/inmet_global")
        print("Aviso: o pacote global extrai centenas de estações por ano.")
    else:
        cidade = input("Digite o nome da cidade ou código da estação (ex: Catalão, A034): ").strip()
        while not cidade:
            cidade = input("Campo obrigatório. Digite a cidade ou código: ").strip()
        filtro_norm = _normalizar_texto(cidade)
        pasta_destino = Path(f"data/raw/inmet_{filtro_norm.replace(' ', '_').lower()}")

    ano_ini, ano_fim = _pedir_intervalo_anos()
    pasta_destino.mkdir(parents=True, exist_ok=True)
    arquivos_extraidos: list[Path] = []

    for ano in range(ano_ini, ano_fim + 1):
        url = f"https://portal.inmet.gov.br/uploads/dadoshistoricos/{ano}.zip"
        print(f"[{ano}] Consultando pacote anual do INMET...")

        try:
            resp = requests.get(url, headers=HEADERS_HTTP, timeout=180)
            if resp.status_code != 200:
                print(f"[{ano}] Indisponível no servidor (HTTP {resp.status_code}).")
                continue

            with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
                todos_csvs = [n for n in zf.namelist() if n.upper().endswith(".CSV")]

                if modo_global:
                    selecionados = todos_csvs
                    destino_ano = pasta_destino / str(ano)
                    destino_ano.mkdir(parents=True, exist_ok=True)
                else:
                    termo_busca = filtro_norm.replace(" ", "_")
                    selecionados = [
                        n for n in todos_csvs
                        if f"_{termo_busca}_" in _normalizar_texto(Path(n).name)
                        or termo_busca in _normalizar_texto(Path(n).name)
                    ]
                    destino_ano = pasta_destino

                if not selecionados:
                    print(f"[{ano}] Nenhuma estação encontrada para '{filtro_norm}'.")
                    continue

                for nome_interno in selecionados:
                    caminho_final = destino_ano / Path(nome_interno).name
                    with zf.open(nome_interno) as origem, open(caminho_final, "wb") as saida:
                        saida.write(origem.read())
                    arquivos_extraidos.append(caminho_final)

                print(f"[{ano}] {len(selecionados)} arquivo(s) salvo(s) em '{destino_ano}'.")

        except requests.RequestException as exc:
            print(f"[{ano}] Erro de conexão: {exc}")

    return arquivos_extraidos


def obter_arquivos_entrada() -> list[Path]:
    """Menu interativo para selecionar CSV local ou extrair do INMET."""
    print("\n=== CARREGAMENTO DE DADOS METEOROLÓGICOS ===")
    print("[1] Usar meu próprio arquivo CSV (ou pasta local)")
    print("[2] Extrair automaticamente do INMET (Estações Automáticas)")

    opcao = input("Escolha uma opção (1 ou 2): ").strip()
    while opcao not in {"1", "2"}:
        opcao = input("Opção inválida. Digite 1 ou 2: ").strip()

    if opcao == "1":
        return carregar_csv_proprio()
    return extrair_inmet_automaticas()


def _detectar_linha_cabecalho(caminho_csv: Path, encoding: str, max_linhas: int = 20) -> int:
    """Localiza o índice da linha que contém o cabeçalho tabular do INMET."""
    with open(caminho_csv, "r", encoding=encoding, errors="replace") as f:
        for idx in range(max_linhas):
            linha = f.readline()
            if not linha:
                break
            linha_upper = linha.upper()
            if "DATA" in linha_upper and (";" in linha or "," in linha):
                return idx
    return 0


def ler_csv_para_colunas(caminho_csv: Path) -> pd.DataFrame:
    """Lê um CSV do INMET e retorna um DataFrame estruturado em colunas."""
    for encoding in ("utf-8-sig", "latin1", "cp1252"):
        try:
            skip = _detectar_linha_cabecalho(caminho_csv, encoding)
            df = pd.read_csv(
                caminho_csv,
                sep=";",
                decimal=",",
                encoding=encoding,
                skiprows=skip,
            )
            df = df.dropna(axis=1, how="all")
            df.columns = [str(col).strip() for col in df.columns]
            return df
        except UnicodeDecodeError:
            continue

    raise ValueError(f"Não foi possível decodificar o arquivo: {caminho_csv}")


def carregar_dataframes_entrada(caminhos_csv: list[Path]) -> list[pd.DataFrame]:
    """Recebe a lista de Path de obter_arquivos_entrada() e devolve DataFrames em colunas."""
    dfs: list[pd.DataFrame] = []
    for arq in caminhos_csv:
        df = ler_csv_para_colunas(arq)
        df["arquivo_origem"] = arq.name
        dfs.append(df)
    return dfs