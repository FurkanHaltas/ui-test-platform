"""Kaydedici dönüştürücüsünün (B4) birim testleri. Tarayıcı açmaz.

Örnekler, `playwright codegen --target python` çıktısının biçimindedir.
"""

import pytest

from engine.dsl import parse_test
from engine.recorder import RecorderError, convert_codegen

CODEGEN = '''import re
from playwright.sync_api import Playwright, sync_playwright, expect


def run(playwright: Playwright) -> None:
    browser = playwright.chromium.launch(headless=False)
    context = browser.new_context()
    page = context.new_page()
    page.goto("http://127.0.0.1:8000/demo/")
    page.get_by_label("Kullanıcı adı").click()
    page.get_by_label("Kullanıcı adı").fill("demo")
    page.get_by_label("Şifre").click()
    page.get_by_label("Şifre").fill("demo123")
    page.get_by_role("button", name="Giriş yap").click()
    expect(page.get_by_role("heading", name="Ürünler")).to_be_visible()
    page.get_by_test_id("sepete-ekle-kulaklik").click()
    page.get_by_test_id("sepet-linki").click()
    expect(page).to_have_url("http://127.0.0.1:8000/demo/sepet.html")
    expect(page.get_by_test_id("sepet-toplami")).to_have_text("1.250 TL")
    page.get_by_placeholder("Kupon kodu, varsa").fill("YILBASI, 2026")
    page.locator("#adres").fill("Atatürk Cad. No 1, {Blok A}")

    # ---------------------
    context.close()
    browser.close()


with sync_playwright() as playwright:
    run(playwright)
'''


def convert(source=CODEGEN, **kw):
    return convert_codegen(source, base_url="http://127.0.0.1:8000/demo", **kw)


def test_codegen_is_converted_to_valid_yaml():
    result = convert(name="Kayıt testi")
    test = parse_test(result.yaml)  # geçerli YAML
    assert test.name == "Kayıt testi"
    assert test.base_url == "http://127.0.0.1:8000/demo"
    kinds = [s.kind for s in test.steps]
    assert kinds == ["goto", "fill", "fill", "click", "expectVisible", "click", "click",
                     "expectUrl", "expectText", "fill", "fill"]
    assert result.step_count == 11 and result.skipped == []


def test_addresses_are_made_relative_to_base_url():
    test = parse_test(convert().yaml)
    assert test.steps[0].args == "/"
    assert test.steps[7].args == "/sepet.html"


def test_locators_are_mapped():
    steps = parse_test(convert().yaml).steps
    assert steps[1].args.label == "Kullanıcı adı" and steps[1].args.value == "demo"
    assert steps[3].args.role == "button" and steps[3].args.name == "Giriş yap"
    assert steps[5].args.testId == "sepete-ekle-kulaklik"
    assert steps[8].args.testId == "sepet-toplami" and steps[8].args.value == "1.250 TL"
    # DSL'de placeholder türü yok -> eşdeğer CSS seçicisi
    assert steps[9].args.css == '[placeholder="Kupon kodu, varsa"]'
    assert steps[10].args.css == "#adres"


def test_click_right_before_fill_on_same_field_is_dropped():
    steps = parse_test(convert().yaml).steps
    # Codegen'deki 2 gereksiz tıklama (Kullanıcı adı, Şifre) atıldı; Giriş yap tıklaması kaldı
    clicks = [s.args for s in steps if s.kind == "click"]
    assert [c.role or c.testId for c in clicks] == ["button", "sepete-ekle-kulaklik", "sepet-linki"]


def test_commas_braces_and_turkish_text_survive():
    # H-07 (virgül) ve B3 (süslü parantez) tuzakları: değerler tırnaklı yazıldığı için sorun yok
    steps = parse_test(convert().yaml).steps
    assert steps[9].kind == "fill" and steps[9].args.value == "YILBASI, 2026"
    assert steps[10].args.value == "Atatürk Cad. No 1, {Blok A}"


def test_unsupported_lines_are_kept_as_comments():
    source = CODEGEN.replace(
        '    page.get_by_test_id("sepet-linki").click()\n',
        '    page.get_by_test_id("sepet-linki").click()\n'
        '    page.get_by_role("row").nth(1).click()\n'
        '    page.get_by_label("Şifre").press("Enter")\n'
        '    with page.expect_popup() as popup_info:\n'
        '        page.get_by_role("link", name="Yardım").click()\n'
    )
    result = convert(source)
    assert len(result.skipped) == 3
    assert result.step_count == 11  # diğer adımlar etkilenmedi
    assert '# ÇEVRİLEMEDİ (zincirleme ya da sıralı (nth/first) locator): page.get_by_role("row").nth(1).click()' in result.yaml
    assert "'press' işlemi DSL'de yok" in result.yaml
    assert "desteklenmeyen kod yapısı" in result.yaml
    parse_test(result.yaml)  # yorumlar YAML'ı bozmaz


def test_assert_text_button_becomes_expect_text():
    # Kaydedicinin "Assert text" düğmesi to_contain_text üretir (öğenin tam metniyle)
    source = CODEGEN.replace('to_have_text("1.250 TL")', 'to_contain_text("1.250 TL")')
    step = parse_test(convert(source).yaml).steps[8]
    assert step.kind == "expectText" and step.args.value == "1.250 TL"


def test_test_id_attribute_is_written_when_not_default():
    result = convert(test_id_attribute="data-test")
    assert parse_test(result.yaml).test_id_attribute == "data-test"
    assert "testIdAttribute" not in convert().yaml


def test_address_outside_base_url_stays_absolute():
    source = CODEGEN.replace('page.goto("http://127.0.0.1:8000/demo/")',
                             'page.goto("https://baska-site.com/giris")')
    assert parse_test(convert(source).yaml).steps[0].args == "https://baska-site.com/giris"


def test_nothing_convertible_is_an_error():
    with pytest.raises(RecorderError, match="hiçbir adım yok"):
        convert("def run(playwright):\n    browser = playwright.chromium.launch()\n")


def test_broken_python_is_an_error():
    with pytest.raises(RecorderError, match="okunamadı"):
        convert("def run(:\n")
