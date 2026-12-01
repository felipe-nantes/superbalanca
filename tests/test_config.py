import pytest

from superbalanca import config


def test_recusa_dados_dentro_do_repositorio():
    repo = config.repo_root()
    assert repo is not None
    with pytest.raises(SystemExit):
        config.ensure_outside_repo(repo / "dados")
    with pytest.raises(SystemExit):
        config.data_root(repo / "src" / "qualquer")


def test_pasta_explicita_e_variavel_de_ambiente(tmp_path, monkeypatch):
    assert config.data_root(tmp_path) == tmp_path.resolve()
    monkeypatch.setenv(config.ENV_VAR, str(tmp_path / "x"))
    assert config.data_root() == (tmp_path / "x").resolve()


def test_padrao_fica_ao_lado_do_repositorio(monkeypatch):
    monkeypatch.delenv(config.ENV_VAR, raising=False)
    repo = config.repo_root()
    assert config.data_root() == (repo.parent / "dados").resolve()
