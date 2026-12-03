"""Kaydedici gidiş-dönüş testi (B4): codegen çıktısı -> YAML -> gerçek Chromium'da koşu.

Codegen etkileşimli olduğu (birinin tarayıcıda tıklaması gerektiği) için otomatik testte
çalıştırılamaz. Onun yerine demo sitesinde yapılmış bir alışverişin codegen çıktısını
kullanıp, dönüştürülen testin gerçekten çalıştığını doğruluyoruz.
"""

from engine.dsl import parse_test
from engine.recorder import convert_codegen
from engine.runner import run_tests
from tests.integration.test_demo_site import site  # noqa: F401  (yerel demo sunucusu)

DEMO_CODEGEN = """from playwright.sync_api import Playwright, sync_playwright, expect


def run(playwright: Playwright) -> None:
    browser = playwright.chromium.launch(headless=False)
    context = browser.new_context()
    page = context.new_page()
    page.goto("{base}/")
    page.get_by_label("Kullanıcı adı").click()
    page.get_by_label("Kullanıcı adı").fill("demo")
    page.get_by_label("Kullanıcı adı").press("Tab")
    page.get_by_label("Şifre").fill("demo123")
    page.get_by_role("button", name="Giriş yap").click()
    expect(page.get_by_role("heading", name="Ürünler")).to_be_visible()
    page.get_by_test_id("sepete-ekle-klavye").click()
    page.get_by_test_id("sepet-linki").click()
    expect(page).to_have_url("{base}/sepet.html")
    expect(page.get_by_test_id("sepet-toplami")).to_have_text("2.400 TL")

    # ---------------------
    context.close()
    browser.close()
"""


def test_recorded_session_runs_as_a_test(site, tmp_path):  # noqa: F811
    base = f"{site}/demo"
    result = convert_codegen(DEMO_CODEGEN.replace("{base}", base), base, name="Kayıttan alışveriş")
    assert len(result.skipped) == 1  # press("Tab") DSL'de yok -> yorum

    [run] = run_tests([parse_test(result.yaml)], artifacts_dir=tmp_path)
    assert run.status == "passed", run.error
    assert [s.kind for s in run.steps] == ["goto", "fill", "fill", "click", "expectVisible",
                                           "click", "click", "expectUrl", "expectText"]
