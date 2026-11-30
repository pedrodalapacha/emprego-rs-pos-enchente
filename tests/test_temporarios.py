"""Testes das pastas temporárias (sem tocar em data/)."""

import pytest

from emprego_rs.temporarios import limpar_temporarios, pasta_temporaria


def test_pasta_some_ao_sair_normalmente(tmp_path):
    with pasta_temporaria("caged_", tmp_path) as pasta:
        (pasta / "nacional.txt").write_text("x")
        assert pasta.exists()
    assert not pasta.exists()


def test_pasta_some_mesmo_com_erro(tmp_path):
    with pytest.raises(RuntimeError), pasta_temporaria("caged_", tmp_path) as pasta:
        (pasta / "nacional.txt").write_text("x")
        raise RuntimeError("queda no meio da extração")
    assert not pasta.exists()


def test_pasta_some_com_ctrl_c(tmp_path):
    with pytest.raises(KeyboardInterrupt), pasta_temporaria("rais_", tmp_path) as pasta:
        raise KeyboardInterrupt
    assert not pasta.exists()


def test_limpar_apaga_sobras_de_execucao_morta(tmp_path):
    # Simula o que fica quando o processo é morto e o finally não roda.
    sobra = tmp_path / "caged_ts7itl3_"
    sobra.mkdir()
    (sobra / "CAGEDMOV202402.txt").write_text("x")
    (tmp_path / "solto.part").write_text("x")

    removidos = limpar_temporarios(tmp_path)

    assert {p.name for p in removidos} == {"caged_ts7itl3_", "solto.part"}
    assert list(tmp_path.iterdir()) == []


def test_limpar_pasta_inexistente_nao_falha(tmp_path):
    assert limpar_temporarios(tmp_path / "nao_existe") == []
