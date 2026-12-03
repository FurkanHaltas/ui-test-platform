"""Kaydedici (B4): tarayıcıda yapılan işlemleri YAML teste çevirir.

İki parça:
  1. record(): Playwright'ın kendi kaydedicisini (`playwright codegen`) açar. Kullanıcı siteyi
     gezer; codegen her tıklamayı Python koduna yazar. Pencere kapanınca kodu döndürürüz.
  2. convert_codegen(): Bu Python kodunu METİN olarak değil, Python'un `ast` modülüyle
     SÖZDİZİM AĞACI olarak okur ve bildiğimiz kalıpları DSL adımlarına çevirir:

        page.get_by_role("button", name="Giriş yap").click()
        └─ Call(func=Attribute(value=Call(get_by_role, args), attr="click"))
        ─▶  - click: { role: "button", name: "Giriş yap" }

     Çevrilemeyen satırlar kaybolmaz; YAML'a "# ÇEVRİLEMEDİ" yorumu olarak eklenir.

Neden düzenli ifade (regex) değil de ast? Kod satırları iç içe çağrılar, tırnak içinde virgül
ya da parantez içerebilir; regex bunları kırılgan biçimde parçalar. ast, Python'un kendi
ayrıştırıcısıdır: argümanları, anahtar kelimeleri ve zincirleri kesin olarak ayırır.
"""

import ast
import json
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from engine.dsl import parse_test

# Codegen'in her betiğe koyduğu kurulum/kapanış satırları: adım değil, sessizce atlanır.
BOILERPLATE_CALLS = {"launch", "new_context", "new_page", "close"}


class RecorderError(Exception):
    """Kayıt ya da dönüştürme yapılamadığında (Türkçe mesajla) fırlatılır."""


class Unsupported(Exception):
    """Bu satır DSL'e çevrilemiyor; mesaj nedenini söyler."""


@dataclass
class ConversionResult:
    yaml: str
    step_count: int
    skipped: list[str] = field(default_factory=list)  # çevrilemeyen satırlar


# ---------------------------------------------------------------------------
# Kayıt: playwright codegen'i çalıştır
# ---------------------------------------------------------------------------

def record(url: str, channel: Optional[str] = None, test_id_attribute: str = "data-testid",
           timeout_s: int = 1800) -> str:
    """Kaydediciyi açar; kullanıcı tarayıcıyı kapatınca üretilen Python kodunu döndürür."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "kayit.py"
        cmd = [sys.executable, "-m", "playwright", "codegen", "--target", "python",
               "--test-id-attribute", test_id_attribute, "-o", str(out)]
        if channel:
            cmd += ["--channel", channel]
        cmd.append(url)
        try:
            subprocess.run(cmd, timeout=timeout_s, check=False)
        except subprocess.TimeoutExpired:
            raise RecorderError(f"Kayıt {timeout_s // 60} dakikada bitmedi; tarayıcı kapatılmadı mı?")
        if not out.exists() or not out.read_text(encoding="utf-8").strip():
            raise RecorderError("Kayıt alınamadı: tarayıcı açılamadı ya da hiçbir işlem yapılmadan kapatıldı.")
        return out.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Dönüştürme: Python (codegen) -> YAML
# ---------------------------------------------------------------------------

def convert_codegen(source: str, base_url: str, name: str = "Kaydedilen test",
                    test_id_attribute: str = "data-testid") -> ConversionResult:
    """Codegen'in ürettiği Python kodunu doğrulanmış bir YAML teste çevirir."""
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        raise RecorderError(f"Kaydedici çıktısı okunamadı (satır {e.lineno}): {e.msg}")

    base_url = base_url.rstrip("/")
    steps: list[tuple[str, object]] = []  # (adım tipi, değer) ya da ("#", yorum)
    skipped: list[str] = []

    for stmt in _statements(tree):
        code = ast.get_source_segment(source, stmt) or ""
        try:
            step = _convert_statement(stmt, base_url)
        except Unsupported as reason:
            skipped.append(code)
            steps.append(("#", f"ÇEVRİLEMEDİ ({reason}): {code}"))
            continue
        if step is not None:
            steps.append(step)

    steps = _drop_click_before_fill(steps)
    real_steps = [s for s in steps if s[0] != "#"]
    if not real_steps:
        raise RecorderError("Kayıtta DSL'e çevrilebilen hiçbir adım yok.")

    text = _to_yaml(name, base_url, test_id_attribute, steps)
    parse_test(text, source="kaydedici")  # güvence: üretilen YAML her zaman geçerli olmalı
    return ConversionResult(yaml=text, step_count=len(real_steps), skipped=skipped)


def _statements(tree: ast.Module) -> list[ast.stmt]:
    """Codegen kodu adımları `def run(playwright)` içine yazar; yoksa modülün kendisine bakarız."""
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "run":
            return node.body
    return [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]


def _convert_statement(stmt: ast.stmt, base_url: str) -> Optional[tuple[str, object]]:
    """Tek bir Python satırını (kind, değer) adımına çevirir. Kurulum satırları için None."""
    # browser = ...launch(...), context = browser.new_context(), page = context.new_page()
    if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call):
        if _method_name(stmt.value) in BOILERPLATE_CALLS:
            return None
        raise Unsupported("atama")
    if not (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call)):
        raise Unsupported("desteklenmeyen kod yapısı")

    call = stmt.value
    method = _method_name(call)

    # context.close() / browser.close()
    if method == "close" and not call.args:
        return None

    # expect(...).to_xxx(...)
    if isinstance(call.func, ast.Attribute) and _is_expect_call(call.func.value):
        return _convert_expect(call.func.value.args[0], method, call.args, base_url)

    # page.goto("...")
    if method == "goto" and _is_page(call.func.value):
        return "goto", _relative(_string_arg(call, 0), base_url)

    # <locator>.click() / <locator>.fill("...")
    target = call.func.value if isinstance(call.func, ast.Attribute) else None
    if method == "click" and not call.args:
        return "click", _locator(target)
    if method == "fill" and len(call.args) == 1:
        return "fill", {**_locator(target), "value": _string_arg(call, 0)}
    raise Unsupported(f"'{method}' işlemi DSL'de yok")


def _convert_expect(subject: ast.expr, method: str, args: list, base_url: str) -> tuple[str, object]:
    if method == "to_have_url" and _is_page(subject):
        return "expectUrl", _relative(_constant(args[0]), base_url)
    if method == "to_be_visible" and not args:
        return "expectVisible", _locator(subject)
    # Kaydedicinin "Assert text" düğmesi to_contain_text üretir ama değer olarak öğenin TAM
    # metnini yazar; bu yüzden tam eşleşme (expectText) ile aynı sonucu verir. Kullanıcı metni
    # elle kısaltırsa test kalır ve rapor bunu açıkça gösterir.
    if method in ("to_have_text", "to_contain_text") and len(args) == 1:
        return "expectText", {**_locator(subject), "value": _constant(args[0])}
    raise Unsupported(f"'{method}' kontrolü DSL'de yok")


def _locator(node: Optional[ast.expr]) -> dict:
    """page.get_by_xxx(...) ifadesini DSL locator sözlüğüne çevirir."""
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and _is_page(node.func.value)):
        raise Unsupported("zincirleme ya da sıralı (nth/first) locator")
    kind = node.func.attr
    first = _string_arg(node, 0)
    if kind == "get_by_role":
        spec = {"role": first}
        name = _keyword(node, "name")
        if name is not None:
            spec["name"] = name
        return spec
    simple = {"get_by_label": "label", "get_by_test_id": "testId", "get_by_text": "text", "locator": "css"}
    if kind in simple:
        return {simple[kind]: first}
    # DSL'de ayrı türü olmayan locator'lar için eşdeğer CSS seçicisi
    attribute = {"get_by_placeholder": "placeholder", "get_by_alt_text": "alt", "get_by_title": "title"}
    if kind in attribute:
        return {"css": f'[{attribute[kind]}={json.dumps(first, ensure_ascii=False)}]'}
    raise Unsupported(f"'{kind}' locator'ı desteklenmiyor")


def _drop_click_before_fill(steps: list) -> list:
    """Codegen bir kutuya yazmadan önce ona tıklamayı da kaydeder; bu tıklama gereksizdir
    (fill zaten odaklanır). Aynı locator'a hemen ardından fill gelen click'i atarız."""
    result = []
    for i, (kind, value) in enumerate(steps):
        nxt = steps[i + 1] if i + 1 < len(steps) else None
        if kind == "click" and nxt and nxt[0] == "fill":
            locator_of_fill = {k: v for k, v in nxt[1].items() if k != "value"}
            if locator_of_fill == value:
                continue
        result.append((kind, value))
    return result


def _to_yaml(name: str, base_url: str, test_id_attribute: str, steps: list) -> str:
    """Bütün metin değerleri çift tırnaklı yazılır (json.dumps): virgül, süslü parantez,
    ${...} ya da Türkçe karakter içeren değerler YAML'ı bozamaz."""
    q = lambda s: json.dumps(s, ensure_ascii=False)  # noqa: E731  (YAML çift tırnaklı metin)
    lines = [
        f"# Kaydedici ile oluşturuldu ({datetime.now():%d.%m.%Y %H:%M}).",
        '# Çevrilemeyen satırlar "# ÇEVRİLEMEDİ" ile işaretlendi; gerekirse elle düzenleyin.',
        f"name: {q(name)}",
        f"baseUrl: {q(base_url)}",
    ]
    if test_id_attribute != "data-testid":
        lines.append(f"testIdAttribute: {q(test_id_attribute)}")
    lines.append("steps:")
    for kind, value in steps:
        if kind == "#":
            lines.append(f"  # {value}".replace("\n", " "))
        elif isinstance(value, str):
            lines.append(f"  - {kind}: {q(value)}")
        else:
            inner = ", ".join(f"{k}: {q(v)}" for k, v in value.items())
            lines.append(f"  - {kind}: {{ {inner} }}")
    return "\n".join(lines) + "\n"


# --- küçük ast yardımcıları ------------------------------------------------------

def _method_name(call: ast.Call) -> Optional[str]:
    return call.func.attr if isinstance(call.func, ast.Attribute) else None


def _is_page(node: ast.expr) -> bool:
    return isinstance(node, ast.Name) and node.id == "page"


def _is_expect_call(node: ast.expr) -> bool:
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "expect" and len(node.args) == 1)


def _constant(node: ast.expr) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    raise Unsupported("değer sabit bir metin değil (ör. düzenli ifade)")


def _string_arg(call: ast.Call, index: int) -> str:
    if len(call.args) <= index:
        raise Unsupported("eksik argüman")
    return _constant(call.args[index])


def _keyword(call: ast.Call, name: str) -> Optional[str]:
    for kw in call.keywords:
        if kw.arg == name:
            return _constant(kw.value)
    return None


def _relative(url: str, base_url: str) -> str:
    """baseUrl ile başlayan adresleri göreli yola çevirir: .../demo/sepet.html -> /sepet.html"""
    if url == base_url:
        return "/"
    if url.startswith(base_url + "/"):
        return url[len(base_url):]
    return url
