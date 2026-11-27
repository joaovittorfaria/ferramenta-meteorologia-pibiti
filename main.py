"""
Projeto de Pesquisa : PI05691-2022 - Ferramentas estatísticas, inteligência
                      computacional e técnicas de otimização aplicados em
                      investimentos, engenharia e sustentabilidade
Plano de Trabalho   : Ferramenta computacional para análise estatística de
                      dados meteorológicos
Modalidade / Cota   : PIBITI - Iniciação Tecnológica (IT) | PROIP-2026-2027
                      (01/09/2026 a 31/08/2027)

Discente            : João Vittor de Faria Pereira (Matrícula: 202301291)
Orientador          : Prof. Dr. Rafael de Ávila Rodrigues
Coorientador        : Prof. Dr. Antover Panazzolo Sarmento

Descrição           :
    Ferramenta computacional para análise estatística de dados meteorológicos
    de superfície, integrando rotinas de pré-processamento, cálculo de índices
    (como o SPI) e visualização de séries históricas públicas (INMET/BDMEP).

Data de Criação     : Novembro/2026
Versão              : 0.1.0
===============================================================================
"""

import importlib
import importlib.util
import subprocess
import sys
from pathlib import Path

# Mapeamento {nome_para_importar: nome_do_pacote_no_pip}
DEPENDENCIAS = {
    "requests": "requests",
    "numpy": "numpy",
    "pandas": "pandas",
    "scipy": "scipy",
    "matplotlib": "matplotlib",
}


def garantir_dependencias() -> None:
    """Verifica se todas as dependências estão instaladas e instala as faltantes via pip."""
    faltantes = [
        pacote_pip
        for modulo_import, pacote_pip in DEPENDENCIAS.items()
        if importlib.util.find_spec(modulo_import) is None
    ]

    if not faltantes:
        return

    print(f"Instalando dependências necessárias: {', '.join(faltantes)}...")
    try:
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "--quiet", *faltantes]
        )
        importlib.invalidate_caches()
        print("Dependências instaladas com sucesso!\n")
    except subprocess.CalledProcessError as exc:
        print(
            "\nErro ao instalar dependências automaticamente. "
            "Verifique sua conexão com a internet ou execute manualmente:\n"
            f"    {sys.executable} -m pip install -r requirements.txt"
        )
        raise SystemExit(1) from exc


def garantir_estrutura_pastas() -> None:
    """Garante que os diretórios de entrada e saída existam na primeira execução."""
    for pasta in ("data/raw", "data/processed", "outputs"):
        Path(pasta).mkdir(parents=True, exist_ok=True)


def main() -> None:
    garantir_dependencias()
    garantir_estrutura_pastas()

    # Importação feita somente após garantir que as bibliotecas estão instaladas
    from src.leitura import obter_arquivos_entrada

    arquivos_csv = obter_arquivos_entrada()

    if not arquivos_csv:
        print("\nNenhum arquivo CSV disponível para processamento.")
        return

    print(f"\nTotal de arquivos prontos para leitura: {len(arquivos_csv)}")
    for arq in arquivos_csv[:5]:
        print(f" - {arq}")


if __name__ == "__main__":
    main()