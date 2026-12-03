"""CLI'ın çıkış kodlarının testleri (US-5). `validate` komutu tarayıcı açmaz."""

from engine.cli import main


def test_validate_valid_folder_returns_0(capsys):
    assert main(["validate", "examples/"]) == 0
    assert "test dosyası geçerli" in capsys.readouterr().out


def test_validate_invalid_file_returns_2_and_lists_errors(capsys):
    assert main(["validate", "examples/gecersiz/hatali-format.yaml"]) == 2
    out = capsys.readouterr().out
    assert "bilinmeyen adım tipi 'tikla'" in out
    assert "Test koşturulmadı" in out


def test_run_with_invalid_file_does_not_start_browser(capsys):
    # Geçerli ve geçersiz dosya birlikte verilirse hiçbiri koşmaz, çıkış kodu 2 olur.
    assert main(["run", "examples/login.yaml", "examples/gecersiz/hatali-format.yaml"]) == 2
    assert "geçti" not in capsys.readouterr().out


def test_empty_folder_returns_2(tmp_path, capsys):
    assert main(["validate", str(tmp_path)]) == 2
    assert "bulunamadı" in capsys.readouterr().out


def test_convert_command_writes_yaml(tmp_path, capsys):
    from tests.unit.test_recorder import CODEGEN
    from engine.dsl import load_test

    source = tmp_path / "kayit.py"
    source.write_text(CODEGEN, encoding="utf-8")
    out = tmp_path / "kayit.yaml"
    code = main(["convert", str(source), "--base-url", "http://127.0.0.1:8000/demo", "--name", "K", "-o", str(out)])
    assert code == 0
    assert "11 adım yazıldı" in capsys.readouterr().out
    assert load_test(out).name == "K"


def test_convert_command_missing_file(tmp_path, capsys):
    assert main(["convert", str(tmp_path / "yok.py"), "--base-url", "http://x"]) == 2
    assert "Dosya bulunamadı" in capsys.readouterr().out
