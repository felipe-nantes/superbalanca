from superbalanca.cli_platform import dump_content


def test_copia_do_banco_ignora_a_chave_sorteada_pelo_pg_dump():
    first = b"-- PostgreSQL database dump\n\\restrict AAA111\nSET x = 1;\nCREATE TABLE meal ();\n\\unrestrict AAA111\n"
    second = first.replace(b"AAA111", b"BBB222")
    assert dump_content(first) == dump_content(second)
    assert b"restrict" not in dump_content(first)
    assert dump_content(first) != dump_content(first.replace(b"meal", b"image"))
