import hashlib
import os
import stat

import pytest

from superbalanca import card


def _tree(root):
    (root / "pasta").mkdir(parents=True)
    (root / "a.bin").write_bytes(bytes(range(256)) * 40)
    (root / "pasta" / "b.txt").write_text("linha 1\nlinha 2\n", encoding="utf-8")
    (root / "vazio.dat").write_bytes(b"")
    return root


def test_sha256(tmp_path):
    data = b"superbalanca" * 1000
    target = tmp_path / "x.bin"
    target.write_bytes(data)
    assert card.sha256_file(target) == hashlib.sha256(data).hexdigest()


def test_assinaturas_de_arquivo():
    assert card.sniff(b"", 0)[0] == "vazio"
    assert card.sniff(b"\xff\xd8\xff\xe0" + b"\x00" * 60, 64)[0] == "jpeg"
    assert card.sniff(b"\x89PNG\r\n\x1a\n" + b"\x00" * 60, 68)[0] == "png"
    assert card.sniff(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 60, 72)[0] == "mp4"
    assert card.sniff(b"RIFF\x00\x00\x00\x00AVI LIST", 16)[0] == "avi"
    assert card.sniff(b"apenas texto simples\n" * 10, 210)[0] == "texto"
    assert card.sniff(bytes([0x80, 0x81, 0x82, 0x9F] * 200), 800)[0] == "desconhecido"


def test_codigos_de_inicio_e_codec():
    stream = b"\x00\x00\x00\x01\x67aa\x00\x00\x00\x01\x68bb\x00\x00\x01\x65cc\x00\x00\x01\x41dd"
    counts = card.count_start_codes(stream)
    assert counts == {"67": 1, "68": 1, "65": 1, "41": 1}
    assert card.sniff(stream, len(stream)) == ("fluxo-anexo-b", dict(counts.most_common()))
    assert card.guess_codec({"67": 1, "68": 1, "65": 3}) == "h264"
    assert card.guess_codec({"40": 1, "42": 1, "44": 1, "26": 2}) == "hevc"
    assert card.guess_codec({"41": 5}) == "indefinido"


def test_inspecao_sem_ffprobe(tmp_path):
    result = card.inspect_card(_tree(tmp_path / "cartao"), run_probe=False)
    assert result["total_de_arquivos"] == 3
    assert result["por_tipo"] == {"desconhecido": 1, "texto": 1, "vazio": 1}
    assert result["por_extensao"][".bin"] == {"arquivos": 1, "bytes": 10240}
    assert [f["caminho"] for f in result["arquivos"]] == ["a.bin", "pasta/b.txt", "vazio.dat"]
    assert result["nao_decodificaveis"] == [] and result["decodificaveis"] == 0


def test_importacao_confere_e_protege(tmp_path):
    source = _tree(tmp_path / "cartao")
    data = tmp_path / "dados"
    session_dir = card.import_card(source, data, "Teste 01 / manhã")
    assert session_dir == data / "sessoes" / "Teste-01-manh"
    raw = session_dir / "bruto"
    assert (raw / "pasta" / "b.txt").read_text(encoding="utf-8") == "linha 1\nlinha 2\n"
    assert not os.access(raw / "a.bin", os.W_OK)
    assert (session_dir / "manifesto.json").is_file() and (session_dir / "manifesto.csv").is_file()
    assert card.verify_session(session_dir) == []
    with pytest.raises(SystemExit):
        card.import_card(source, data, "Teste 01 / manhã")


def test_conferencia_aponta_divergencias(tmp_path):
    session_dir = card.import_card(_tree(tmp_path / "cartao"), tmp_path / "dados", "s1")
    raw = session_dir / "bruto"
    os.chmod(raw / "a.bin", stat.S_IWRITE | stat.S_IREAD)
    (raw / "a.bin").write_bytes(b"alterado")
    os.chmod(raw / "vazio.dat", stat.S_IWRITE | stat.S_IREAD)
    (raw / "vazio.dat").unlink()
    (raw / "intruso.txt").write_text("x", encoding="utf-8")
    assert sorted(card.verify_session(session_dir)) == [
        "alterado: a.bin",
        "faltando: vazio.dat",
        "fora do manifesto: intruso.txt",
    ]


def test_nome_de_sessao():
    assert card.session_name("coleta_2026-12-03") == "coleta_2026-12-03"
    assert card.session_name(r"  a/b\c  ") == "a-b-c"
    with pytest.raises(SystemExit):
        card.session_name("///")
    assert len(card.session_name()) == len("2026-12-01_1107")
