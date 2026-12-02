import os
import stat

import pytest

from superbalanca import backup


def _dados(root):
    bruto = root / "sessoes" / "s1" / "bruto"
    bruto.mkdir(parents=True)
    (bruto / "a.bin").write_bytes(bytes(range(256)) * 8)
    os.chmod(bruto / "a.bin", stat.S_IREAD)  # como fica depois da importação do cartão
    (root / "planilhas").mkdir()
    (root / "planilhas" / "b.csv").write_text("x;y\n1;2\n", encoding="utf-8")
    (root / "planilhas" / "~$b.xlsx").write_bytes(b"trava do Excel")
    return root


def _destino(tmp_path):
    destino = tmp_path / "disco"
    destino.mkdir()
    return destino


def _avanca_relogio(path, segundos=5):
    info = path.stat()
    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns + segundos * 10**9))


def test_primeiro_backup_copia_confere_e_protege(tmp_path):
    dados, destino = _dados(tmp_path / "dados"), _destino(tmp_path)
    result = backup.make_backup(dados, destino)
    assert sorted(result.new) == ["planilhas/b.csv", "sessoes/s1/bruto/a.bin"]
    assert result.ignored == ["planilhas/~$b.xlsx"] and result.errors == []
    assert result.copied_bytes == 2048 + (dados / "planilhas" / "b.csv").stat().st_size and result.same_disk
    atual = destino / backup.FOLDER / backup.CURRENT
    assert (atual / "planilhas" / "b.csv").read_text(encoding="utf-8") == "x;y\n1;2\n"
    assert not os.access(atual / "sessoes" / "s1" / "bruto" / "a.bin", os.W_OK)
    assert backup.verify_backup(destino) == (2, [])
    assert backup.verify_backup(destino / backup.FOLDER) == (2, [])


def test_segunda_execucao_so_copia_o_que_mudou_e_guarda_a_versao_anterior(tmp_path):
    dados, destino = _dados(tmp_path / "dados"), _destino(tmp_path)
    backup.make_backup(dados, destino)
    again = backup.make_backup(dados, destino)
    assert (again.new, again.changed, again.unchanged, again.copied_bytes) == ([], [], 2, 0)

    planilha = dados / "planilhas" / "b.csv"
    planilha.write_text("x;y\n1;3\n", encoding="utf-8")  # mesmo tamanho, conteúdo diferente
    _avanca_relogio(planilha)
    changed = backup.make_backup(dados, destino)
    assert changed.changed == ["planilhas/b.csv"] and changed.unchanged == 1
    raiz = destino / backup.FOLDER
    assert (raiz / "atual" / "planilhas" / "b.csv").read_text(encoding="utf-8") == "x;y\n1;3\n"
    [anterior] = list((raiz / "versoes").rglob("b.csv"))
    assert anterior.read_text(encoding="utf-8") == "x;y\n1;2\n"
    assert changed.versions_dir == anterior.parent.parent
    assert backup.verify_backup(destino) == (2, [])


def test_apagado_na_origem_continua_no_backup(tmp_path):
    dados, destino = _dados(tmp_path / "dados"), _destino(tmp_path)
    backup.make_backup(dados, destino)
    (dados / "planilhas" / "b.csv").unlink()
    result = backup.make_backup(dados, destino)
    assert result.only_in_backup == ["planilhas/b.csv"]
    assert (destino / backup.FOLDER / "atual" / "planilhas" / "b.csv").is_file()
    assert backup.verify_backup(destino) == (2, [])


def test_conferencia_aponta_divergencias_e_a_conferencia_completa_refaz(tmp_path):
    dados, destino = _dados(tmp_path / "dados"), _destino(tmp_path)
    backup.make_backup(dados, destino)
    atual = destino / backup.FOLDER / "atual"
    estragado = atual / "planilhas" / "b.csv"
    os.chmod(estragado, stat.S_IWRITE | stat.S_IREAD)
    estragado.write_text("estragado", encoding="utf-8")
    sumido = atual / "sessoes" / "s1" / "bruto" / "a.bin"
    os.chmod(sumido, stat.S_IWRITE | stat.S_IREAD)
    sumido.unlink()
    (atual / "intruso.txt").write_text("x", encoding="utf-8")
    (atual / "meio.bin.parcial").write_bytes(b"x")
    total, found = backup.verify_backup(destino)
    assert total == 2
    assert sorted(found) == [
        "alterado: planilhas/b.csv",
        "cópia interrompida: meio.bin.parcial",
        "faltando: sessoes/s1/bruto/a.bin",
        "fora do manifesto: intruso.txt",
    ]

    result = backup.make_backup(dados, destino, check_all=True)
    assert sorted(result.repaired) == ["planilhas/b.csv", "sessoes/s1/bruto/a.bin"]
    assert result.new == [] and result.changed == []
    assert sorted(backup.verify_backup(destino)[1]) == [
        "cópia interrompida: meio.bin.parcial",
        "fora do manifesto: intruso.txt",
    ]


def test_arquivos_interrompidos_da_plataforma_ficam_de_fora(tmp_path):
    dados, destino = _dados(tmp_path / "dados"), _destino(tmp_path)
    objetos = dados / "plataforma" / "objetos" / "imagens" / "ab"
    objetos.mkdir(parents=True)
    (objetos / "ab12.jpg.parcial").write_bytes(b"objeto pela metade")
    banco = dados / "plataforma" / "banco"
    banco.mkdir(parents=True)
    (banco / "superbalanca.sql").write_text("-- cópia do banco\n", encoding="utf-8")
    (banco / "superbalanca.sql.parcial").write_text("-- pela metade\n", encoding="utf-8")
    result = backup.make_backup(dados, destino)
    assert "plataforma/banco/superbalanca.sql" in result.new
    assert {"plataforma/objetos/imagens/ab/ab12.jpg.parcial", "plataforma/banco/superbalanca.sql.parcial"} <= set(
        result.ignored
    )
    assert backup.verify_backup(destino) == (3, [])


def test_recusa_destino_invalido(tmp_path):
    dados = _dados(tmp_path / "dados")
    with pytest.raises(SystemExit):
        backup.make_backup(dados, tmp_path / "nao-existe")
    with pytest.raises(SystemExit):
        backup.make_backup(dados, dados)
    with pytest.raises(SystemExit):
        backup.make_backup(dados, dados / "sessoes")
    assert backup.verify_backup(tmp_path) == (0, [f"manifesto de backup não encontrado em {tmp_path.resolve() / backup.FOLDER}"])
