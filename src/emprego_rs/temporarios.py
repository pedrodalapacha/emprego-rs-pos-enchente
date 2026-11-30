"""Pastas temporárias para descompactar arquivos grandes (CAGED, RAIS).

Tudo fica em data/interim/tmp/, uma pasta SÓ de temporários. Assim a limpeza
nunca corre o risco de apagar dados de verdade (ex.: data/interim/caged_rs).

Duas proteções:
1. `pasta_temporaria()` apaga a pasta ao sair do bloco `with`: fim normal,
   erro ou Ctrl+C.
2. `limpar_temporarios()` apaga sobras de execuções mortas à força (processo
   encerrado pelo Gerenciador de Tarefas, terminal fechado, queda de energia),
   casos em que o `finally` não chega a rodar. Os scripts de carga a chamam
   logo no início.

Limitação: rode uma carga de cada vez. Uma segunda carga em paralelo
apagaria, no início, a pasta temporária da primeira.
"""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from emprego_rs import PASTA_DADOS

PASTA_TMP = PASTA_DADOS / "interim" / "tmp"


def limpar_temporarios(pasta: Path = PASTA_TMP) -> list[Path]:
    """Apaga tudo o que sobrou em `pasta` e devolve o que foi apagado."""
    if not pasta.exists():
        return []
    removidos = []
    for item in sorted(pasta.iterdir()):
        if item.is_dir():
            shutil.rmtree(item)
        else:
            item.unlink()
        removidos.append(item)
    return removidos


@contextmanager
def pasta_temporaria(prefixo: str, pasta: Path = PASTA_TMP) -> Iterator[Path]:
    """Cria uma pasta temporária dentro de `pasta` e a apaga ao sair do `with`."""
    pasta.mkdir(parents=True, exist_ok=True)
    caminho = Path(tempfile.mkdtemp(prefix=prefixo, dir=pasta))
    try:
        yield caminho
    finally:
        # Se falhar (ex.: arquivo ainda aberto no Windows), a próxima
        # execução apaga em limpar_temporarios().
        shutil.rmtree(caminho, ignore_errors=True)
