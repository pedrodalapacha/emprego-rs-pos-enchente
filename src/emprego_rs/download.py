"""Downloads com cache e retomada (HTTP e FTP)."""

from __future__ import annotations

import ftplib
import time
import urllib.parse
import urllib.request
from pathlib import Path

AGENTE = "emprego-rs-portfolio/0.1"
BLOCO = 1024 * 1024  # 1 MB


def baixar_arquivo(url: str, destino: Path, tentativas: int = 3) -> Path:
    """Baixa `url` para `destino`, pulando se já existir (cache).

    O download vai primeiro para "<destino>.part"; só quando termina (e, no FTP,
    quando o tamanho confere com o do servidor) é renomeado. Se a conexão cair,
    a próxima execução continua do ponto onde parou (FTP) ou recomeça (HTTP).
    """
    if destino.exists() and destino.stat().st_size > 0:
        return destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_name(destino.name + ".part")

    for tentativa in range(1, tentativas + 1):
        try:
            if url.startswith("ftp://"):
                _baixar_ftp(url, parcial)
            else:
                _baixar_http(url, parcial)
            parcial.replace(destino)
            return destino
        except (OSError, ftplib.Error) as erro:
            if tentativa == tentativas:
                raise
            espera = 5 * tentativa
            print(f"    falhou ({erro}); tentando de novo em {espera}s...")
            time.sleep(espera)
    return destino


def _baixar_http(url: str, parcial: Path) -> None:
    pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    with urllib.request.urlopen(pedido, timeout=120) as resposta, parcial.open("wb") as saida:
        while bloco := resposta.read(BLOCO):
            saida.write(bloco)


def _baixar_ftp(url: str, parcial: Path) -> None:
    partes = urllib.parse.urlparse(url)
    # Nomes no FTP do PDET têm acentos em Latin-1 (ex.: "N%E3o-identificado").
    caminho = urllib.parse.unquote(partes.path, encoding="latin-1")
    with ftplib.FTP(partes.hostname, timeout=120, encoding="latin-1") as ftp:
        ftp.login()
        ftp.voidcmd("TYPE I")  # modo binário (necessário para SIZE)
        tamanho_remoto = ftp.size(caminho)
        ja_baixado = parcial.stat().st_size if parcial.exists() else 0
        if ja_baixado > (tamanho_remoto or 0):
            parcial.unlink()  # parcial maior que o original: arquivo mudou no servidor
            ja_baixado = 0
        if ja_baixado:
            print(f"    retomando a partir de {ja_baixado / 1e6:.1f} MB")
        with parcial.open("ab") as saida:
            ftp.retrbinary(f"RETR {caminho}", saida.write, blocksize=BLOCO, rest=ja_baixado or None)
    if tamanho_remoto is not None and parcial.stat().st_size != tamanho_remoto:
        raise OSError(f"tamanho final {parcial.stat().st_size} diferente do servidor ({tamanho_remoto})")
