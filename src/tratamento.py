import re
import unicodedata
import numpy as np
import pandas as pd


def _normalizar_chave_coluna(nome: str) -> str:
    texto = unicodedata.normalize("NFKD", str(nome))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = texto.upper()
    texto = re.sub(r"[^A-Z0-9]+", " ", texto).strip()
    return texto


def padronizar_colunas(df: pd.DataFrame) -> pd.DataFrame:
    regras = [
        ("DATA", "data"),
        ("HORA", "hora_utc"),
        ("PRECIPITACAO", "precipitacao_mm"),
        ("PRESSAO ATMOSFERICA MAX", "pressao_max_hpa"),
        ("PRESSAO ATMOSFERICA MIN", "pressao_min_hpa"),
        ("PRESSAO ATMOSFERICA AO NIVEL", "pressao_hpa"),
        ("RADIACAO GLOBAL", "radiacao_kj_m2"),
        ("TEMPERATURA MAXIMA", "temp_max_c"),
        ("TEMPERATURA MINIMA", "temp_min_c"),
        ("TEMPERATURA ORVALHO MAX", "orvalho_max_c"),
        ("TEMPERATURA ORVALHO MIN", "orvalho_min_c"),
        ("TEMPERATURA DO PONTO DE ORVALHO", "orvalho_c"),
        ("TEMPERATURA DO AR", "temp_ar_c"),
        ("UMIDADE REL MAX", "umidade_max_pct"),
        ("UMIDADE REL MIN", "umidade_min_pct"),
        ("UMIDADE RELATIVA DO AR", "umidade_pct"),
        ("VENTO DIRECAO", "vento_dir_graus"),
        ("VENTO RAJADA", "vento_rajada_ms"),
        ("VENTO VELOCIDADE", "vento_vel_ms"),
    ]

    novo_mapa: dict[str, str] = {}
    usados: set[str] = set()

    for col in df.columns:
        if col == "arquivo_origem":
            novo_mapa[col] = col
            continue

        chave = _normalizar_chave_coluna(col)
        destino = None
        for padrao, nome_padrao in regras:
            if padrao in chave and nome_padrao not in usados:
                destino = nome_padrao
                break

        if destino is None:
            destino = re.sub(r"_+", "_", chave.lower().replace(" ", "_")).strip("_")

        novo_mapa[col] = destino
        usados.add(destino)

    return df.rename(columns=novo_mapa).copy()


def _formatar_hora_utc(serie_hora: pd.Series) -> pd.Series:
    limpa = (
        serie_hora.astype(str)
        .str.upper()
        .str.replace("UTC", "", regex=False)
        .str.replace(":", "", regex=False)
        .str.strip()
        .str.zfill(4)
    )
    return limpa.str[:2] + ":" + limpa.str[2:4]


def padronizar_data_hora_utc(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if "data" not in df.columns or "hora_utc" not in df.columns:
        return df

    data_str = df["data"].astype(str).str.strip().str.replace("/", "-", regex=False)
    hora_str = _formatar_hora_utc(df["hora_utc"])

    df["data_hora_utc"] = pd.to_datetime(
        data_str + " " + hora_str,
        errors="coerce",
        utc=True,
    )

    df = df.dropna(subset=["data_hora_utc"])
    df = df.sort_values("data_hora_utc").drop_duplicates(subset=["data_hora_utc"], keep="first")
    return df.reset_index(drop=True)


def tratar_valores_ausentes(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    colunas_ignorar = {"data", "hora_utc", "data_hora_utc", "arquivo_origem"}
    colunas_numericas = [c for c in df.columns if c not in colunas_ignorar]

    for col in colunas_numericas:
        if df[col].dtype == object:
            serie = (
                df[col]
                .astype(str)
                .str.strip()
                .str.replace(",", ".", regex=False)
                .replace({"": np.nan, "nan": np.nan, "None": np.nan, "-9999": np.nan})
            )
            df[col] = pd.to_numeric(serie, errors="coerce")
        else:
            df[col] = pd.to_numeric(df[col], errors="coerce")

        # Substitui sentinelas de falha do INMET (ex.: -9999)
        df.loc[df[col] <= -9990, col] = np.nan

    return df


def tratar_inconsistencias_simples(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    df = df.copy()
    log_inconsistencias: dict[str, int] = {}

    def _aplicar_regra(nome_regra: str, mascara: pd.Series, col_alvo: str) -> None:
        qtd = int(mascara.fillna(False).sum())
        log_inconsistencias[nome_regra] = qtd
        if qtd > 0:
            df.loc[mascara, col_alvo] = np.nan

    if "precipitacao_mm" in df.columns:
        _aplicar_regra("precipitacao_negativa", df["precipitacao_mm"] < 0, "precipitacao_mm")

    for col_u in ("umidade_pct", "umidade_max_pct", "umidade_min_pct"):
        if col_u in df.columns:
            _aplicar_regra(
                f"{col_u}_fora_0_100",
                (df[col_u] < 0) | (df[col_u] > 100),
                col_u,
            )

    if "vento_dir_graus" in df.columns:
        _aplicar_regra(
            "vento_dir_fora_0_360",
            (df["vento_dir_graus"] < 0) | (df["vento_dir_graus"] > 360),
            "vento_dir_graus",
        )

    for col_v in ("vento_vel_ms", "vento_rajada_ms"):
        if col_v in df.columns:
            _aplicar_regra(f"{col_v}_negativa", df[col_v] < 0, col_v)

    if "radiacao_kj_m2" in df.columns:
        _aplicar_regra("radiacao_negativa", df["radiacao_kj_m2"] < 0, "radiacao_kj_m2")

    if "temp_min_c" in df.columns and "temp_max_c" in df.columns:
        mask_temp = df["temp_min_c"] > df["temp_max_c"]
        qtd = int(mask_temp.fillna(False).sum())
        log_inconsistencias["temp_min_maior_que_max"] = qtd
        if qtd > 0:
            df.loc[mask_temp, ["temp_min_c", "temp_max_c"]] = np.nan

    return df, log_inconsistencias


def resumir_falhas(df: pd.DataFrame) -> pd.DataFrame:
    total = len(df)
    resumo = pd.DataFrame(
        {
            "coluna": df.columns,
            "ausentes": [int(df[c].isna().sum()) for c in df.columns],
            "pct_ausentes": [
                round((df[c].isna().sum() / total) * 100, 2) if total > 0 else 0.0
                for c in df.columns
            ],
        }
    )
    return resumo.sort_values("pct_ausentes", ascending=False).reset_index(drop=True)


def preprocessar_dataframes(dfs: list[pd.DataFrame]) -> tuple[pd.DataFrame, dict[str, int], pd.DataFrame]:
    if not dfs:
        raise ValueError("A lista de DataFrames está vazia.")

    dfs_padronizados = [padronizar_colunas(df) for df in dfs]
    df_unico = pd.concat(dfs_padronizados, ignore_index=True)

    df_unico = padronizar_data_hora_utc(df_unico)
    df_unico = tratar_valores_ausentes(df_unico)
    df_tratado, log_inconsistencias = tratar_inconsistencias_simples(df_unico)
    tabela_falhas = resumir_falhas(df_tratado)

    return df_tratado, log_inconsistencias, tabela_falhas