"""Proje raporunu (rapor/*.md) tek bir Word belgesinde birleştirir.

    python rapor/derle.py            # rapor/cikti/UI-Test-Platformu-Proje-Raporu.docx
    python rapor/derle.py --pdf      # + Word ile içindekiler güncellenir ve PDF üretilir (Windows + Word)

Adımlar:
  1. docs/uml/*.md içindeki Mermaid diyagramları headless Chromium'da çizilip PNG'ye kaydedilir.
  2. Bölüm dosyaları sırayla okunur; şekil satırları resimlerle, uzun tablolar Eklerle
     değiştirilir, çalışma notları ve yerel dosya bağlantıları temizlenir.
  3. Markdown, markdown-it-py ile ayrıştırılıp python-docx ile Word'e yazılır (kapak,
     içindekiler, bölüm başına yeni sayfa, sayfa numaraları, tablolar, kod blokları, resimler).
Gerekli paketler: requirements-rapor.txt
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parent.parent
RAPOR = ROOT / "rapor"
CIKTI = RAPOR / "cikti"
SEKILLER = CIKTI / "sekiller"
DOCX = CIKTI / "UI-Test-Platformu-Proje-Raporu.docx"

ACCENT = RGBColor(0x1F, 0x3A, 0x68)
GRAY = RGBColor(0x59, 0x59, 0x59)
USABLE_WIDTH_CM = 16.0  # A4 (21 cm) - 2 x 2,5 cm kenar boşluğu

# Kapak bilgileri
KAPAK = {
    "kurum": "Bilgisayar Mühendisliği Bölümü",
    "ders": "BİLS403 Yazılım Mühendisliği",
    "tur": "Dönem Projesi Raporu",
    "baslik": "Otomatik UI Test Platformu",
    "alt_baslik": "YAML ile tanımlanan uçtan uca web testlerinin gerçek tarayıcıda\nkoşturulması, raporlanması ve izlenmesi",
    "ogrenci": "Hazırlayan: Furkan Haltas",
    "tarih": "Aralık 2026",
    "depo": "Kaynak kod: github.com/FurkanHaltas/ui-test-platform",
}

# (diyagram dosyası, kaçıncı mermaid bloğu, çıktı adı)
DIYAGRAMLAR = [
    ("bilesen-diyagrami.md", 0, "sekil-3-1-bilesen.png"),
    ("use-case-diyagrami.md", 0, "sekil-3-2-use-case.png"),
    ("sinif-diyagrami.md", 1, "sekil-3-3a-sinif-dsl.png"),
    ("sinif-diyagrami.md", 2, "sekil-3-3b-sinif-kosturma.png"),
    ("sequence-test-kosturma.md", 0, "sekil-3-4-sequence-motor.png"),
    ("sequence-api-kosu.md", 0, "sekil-3-5-sequence-api.png"),
    ("er-diyagrami.md", 0, "sekil-3-6a-er.png"),
    ("er-diyagrami.md", 1, "sekil-3-6b-durum.png"),
]


# ---------------------------------------------------------------------------
# 1) Diyagramları çiz
# ---------------------------------------------------------------------------

def render_diagrams() -> None:
    from playwright.sync_api import sync_playwright

    SEKILLER.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(device_scale_factor=2, viewport={"width": 1400, "height": 1000})
        page.set_content('<body style="margin:0;background:#fff">'
                         '<div id="d" style="display:inline-block;padding:12px"></div>'
                         '<script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script></body>')
        page.wait_for_function("window.mermaid !== undefined")
        page.evaluate("mermaid.initialize({startOnLoad:false, theme:'neutral', "
                      "fontFamily:'Segoe UI, Arial', flowchart:{htmlLabels:true}})")
        for md_name, index, out in DIYAGRAMLAR:
            text = (ROOT / "docs" / "uml" / md_name).read_text(encoding="utf-8")
            code = re.findall(r"```mermaid\n(.*?)```", text, re.S)[index]
            if code.startswith("erDiagram"):
                code = code.replace("erDiagram\n", "erDiagram\n    direction LR\n", 1)  # yatay: sayfada daha az yer
            page.evaluate("""async c => {
                const { svg } = await mermaid.render('g' + Math.random().toString(36).slice(2), c);
                document.getElementById('d').innerHTML = svg;
                // Mermaid SVG'yi kapsayıcıya sığdırır; doğal boyutuna açıyoruz ki baskıda net çıksın.
                const el = document.querySelector('#d svg');
                const w = el.viewBox.baseVal.width, h = el.viewBox.baseVal.height;
                const k = Math.max(1, 1300 / w);
                el.style.maxWidth = 'none';
                el.setAttribute('width', w * k); el.setAttribute('height', h * k);
            }""", code)
            page.locator("#d").screenshot(path=str(SEKILLER / out))
            print("  çizildi:", out)
        browser.close()


# ---------------------------------------------------------------------------
# 2) Bölümleri hazırla
# ---------------------------------------------------------------------------

def fig(path: str, caption: str, width_cm: float = USABLE_WIDTH_CM, max_height_cm: float = 21) -> str:
    """Özel işaret: dönüştürücü bunu resim + şekil yazısına çevirir."""
    return f"\n@@SEKIL|{path}|{caption}|{width_cm}|{max_height_cm}\n"


def read(name: str) -> str:
    return (RAPOR / name).read_text(encoding="utf-8")


def section(text: str, start_heading: str, next_prefix: str = "## ") -> tuple[str, str]:
    """Metinden bir alt bölümü çıkarır: (kalan metin, çıkarılan bölüm)."""
    i = text.index(start_heading)
    j = text.find("\n" + next_prefix, i + len(start_heading))
    j = len(text) if j == -1 else j
    return text[:i] + text[j:], text[i:j]


def prepare() -> tuple[str, str]:
    """Gövde ve ekler için birleşik Markdown metinlerini üretir."""
    s1 = read("01-proje-tanitimi.md")

    s2 = read("02-gereksinim-analizi.md")
    s2, matris = section(s2, "## 2.5 İzlenebilirlik matrisi")
    i, j = s2.index("### US-4"), s2.index("## 2.4 Gereksinim önceliklendirmesi")
    ek_hikayeler = s2[i:j]
    s2 = s2[:i] + ("Diğer üç kullanıcı hikâyesi (US-4 koşu geçmişini izleme, US-5 komut satırından / CI'da "
                   "koşturma, US-6 takılan testin sonsuza kadar beklememesi) kabul kriterleriyle birlikte Ek F'dedir.\n\n") + s2[j:]
    s2 += ("\n## 2.5 İzlenebilirlik\n\nHer gereksinimin hangi kullanıcı hikâyesine ve hangi otomatik "
           "testlere bağlı olduğu Ek A'daki izlenebilirlik matrisinde verilmiştir.\n")

    s3 = read("03-yazilim-tasarimi.md")
    s3 = s3.replace("# 3. Yazılım Tasarımı\n", "# 3. Yazılım Tasarımı\n\n"
                    "*Not: Metindeki parantez içi K numaraları (ör. K14) proje deposundaki "
                    "`docs/kararlar.md` dosyasında gerekçeleriyle kayıtlı 36 tasarım kararına atıftır.*\n", 1)
    s3 = s3.replace(" (Şekil 3.1, [bileşen diyagramı](../docs/uml/bilesen-diyagrami.md))", " (Şekil 3.1)")
    figure_lines = {
        r"^\*Şekil 3\.1 —.*$": fig("sekil-3-1-bilesen.png", "Şekil 3.1 — Bileşen diyagramı", 16, 10),
        r"^\*Şekil 3\.2 —.*$": fig("sekil-3-2-use-case.png", "Şekil 3.2 — UML use case diyagramı", 15, 11),
        r"^\*Şekil 3\.3 —.*$": fig("sekil-3-3a-sinif-dsl.png", "Şekil 3.3a — UML sınıf diyagramı: test tanım dili ve adım komutları (Command deseni)", 16, 12)
        + fig("sekil-3-3b-sinif-kosturma.png", "Şekil 3.3b — UML sınıf diyagramı: koşturma, sonuç modeli ve yardımcı modüller", 16, 10),
        r"^\*Şekil 3\.4\*.*$": fig("sekil-3-5-sequence-api.png", "Şekil 3.4 — Sequence diyagramı: API üzerinden koşu "
                                    "(motorun tek başına koşturma akışı: Ek D, Şekil D.1)", 16, 15),
        r"^\*Şekil 3\.6 —.*$": fig("sekil-3-6a-er.png", "Şekil 3.5 — Veritabanı ER diyagramı", 16, 9)
        + fig("sekil-3-6b-durum.png", "Şekil 3.6 — Koşu durum makinesi", 8, 6),
    }
    s3 = s3.replace("- **Bir testin koşturulması (Şekil 3.4):**", "- **Bir testin koşturulması (Ek D, Şekil D.1):**")
    s3 = s3.replace("- **API üzerinden koşu (Şekil 3.5):**", "- **API üzerinden koşu (Şekil 3.4):**")
    s3 = s3.replace("**İlişkisel model (Şekil 3.6):**", "**İlişkisel model (Şekil 3.5, 3.6):**")
    for pattern, repl in figure_lines.items():
        s3, n = re.subn(pattern, lambda m: repl, s3, flags=re.M)
        assert n == 1, pattern

    s4 = read("04-uygulama-gelistirme.md")
    s4, _ = section(s4, "## 4.6 Uygulama ekran görüntüleri")
    shots = [
        ("03-editor-canli-dogrulama.png", "Şekil 4.1 — YAML editörü: yazarken Türkçe ve adım numaralı doğrulama", 9),
        ("06-rapor-kalan-test.png", "Şekil 4.2 — Kalan testin raporu: hata kutusu, kanıt ekran görüntüsü, atlanan adımlar", 13),
        ("10-gorsel-fark-yakin.png", "Şekil 4.3 — Görsel regresyon: referans / bu koşu / fark", 6),
        ("12-sayfa-hatalari.png", "Şekil 4.4 — Test yazılmadan yakalanan sayfa hataları", 5),
    ]
    s4 += ("\n## 4.6 Uygulama ekran görüntüleri\n\nUygulamanın temel ekranları aşağıda, diğerleri (testler "
           "sayfası, veri odaklı test, bildirimler, kaydedici) Ek D'de verilmiştir.\n")
    for name, caption, max_h in shots:
        s4 += fig(f"../../ekran-goruntuleri/{name}", caption, 16, max_h)

    s5 = read("05-yazilim-testleri.md")
    s5, birim = section(s5, "## 5.2 Birim testleri")
    s5, entegrasyon = section(s5, "## 5.3 Entegrasyon testleri")
    ozet = ("## 5.2 Birim ve entegrasyon testleri\n\n"
            "**Birim testleri (114)** tarayıcı açmadan DSL doğrulama kurallarını (19 hata senaryosu dahil), "
            "veritabanı ve kuyruk mantığını, şema göçünü, API uç noktalarını, web sayfalarını ve formları "
            "(XSS kaçışı, path traversal koruması dahil), CLI çıkış kodlarını, kaydedicinin kod dönüştürücüsünü, "
            "zamanlayıcıyı ve bildirim kararını sınar. **Entegrasyon testleri (25)** gerçek Chromium ile, internete "
            "çıkmadan testin kendi açtığı yerel sayfalara karşı çalışır: worker'ın uçtan uca koşturması, demo sitesi "
            "senaryoları, görsel regresyon, sayfa hatası yakalama, tekrar deneme, veri odaklı testler ve kaydedici "
            "gidiş-dönüşü. Test dosyalarının tek tek kapsamı Ek E'dedir.\n\n")
    s5 = s5.replace("## 5.4 Uçtan uca", ozet + "## 5.3 Uçtan uca", 1)
    for old, new in (("## 5.5 Fonksiyonel", "## 5.4 Fonksiyonel"), ("## 5.6 Test sonuçları", "## 5.5 Test sonuçları"),
                     ("## 5.7 Tespit edilen", "## 5.6 Tespit edilen")):
        s5 = s5.replace(old, new, 1)
    s5 = s5.replace("Ayrıntılı kayıt: [hata-kaydi.md](hata-kaydi.md) (belirti, kök neden, çözüm, doğrulama). Özet:",
                    "Her hatanın belirtisi, kök nedeni, çözümü ve doğrulaması Ek B'dedir. Özet:")
    s5 = s5.replace(" Ekran görüntüsü: [11-ci-github-actions.png](ekran-goruntuleri/11-ci-github-actions.png).", "")

    s6 = read("06-sonuc-ve-degerlendirme.md").replace("(`rapor/hata-kaydi.md`)", "(Ek B)")

    kaynak = read("kaynakca.md")
    kaynak = re.sub(r"^# Kaynakça\n.*?\n## ", "# 7. Kaynakça\n\n## ", kaynak, count=1, flags=re.S)

    hata = read("hata-kaydi.md")
    hata = hata[hata.index("## H-01"):]  # özet tablo ve çalışma notu gövdede (5.7) zaten var
    hata = hata.replace("## H-", "### H-")

    kurulum = (
        "## Ek C. Kurulum ve çalıştırma\n\n"
        "Gereksinim: Python 3.11+ (geliştirmede 3.12). Windows PowerShell için:\n\n"
        "```\npython -m venv .venv\n.venv\\Scripts\\Activate.ps1\npip install -r requirements.txt\n"
        "python -m playwright install chromium\n```\n\n"
        "Platformu çalıştırmak için iki ayrı terminalde (ikisinde de önce `.venv\\Scripts\\Activate.ps1`):\n\n"
        "```\nuvicorn api.main:app --reload      # web arayüzü: http://127.0.0.1:8000\npython -m worker                    # testleri koşturan süreç\n```\n\n"
        "İlk kullanımda örnek testleri yüklemek için `python -m api.seed`; platformun kendi testleri için "
        "`python -m pytest` (147 test, ~2,5 dk). Komut satırından tek bir test: "
        "`python -m engine run examples/demo/siparis.yaml`. Ayrıntılı kullanım kılavuzu depodaki README.md dosyasındadır.\n"
    )

    ek_d = ("## Ek D. Ek şekiller\n\n"
            + fig("sekil-3-4-sequence-motor.png", "Şekil D.1 — Sequence diyagramı: bir testin motor tarafından koşturulması", 16, 21)
            + fig("../../ekran-goruntuleri/01-test-listesi.png", "Şekil D.2 — Testler sayfası", 16, 12)
            + fig("../../ekran-goruntuleri/14-veri-odakli-test.png", "Şekil D.3 — Veri odaklı test: hatanın hangi ürün kombinasyonlarında çıktığı", 16, 21)
            + fig("../../ekran-goruntuleri/16-bildirimler.png", "Şekil D.4 — Bildirimler: bozuldu / düzeldi", 16, 10)
            + fig("../../ekran-goruntuleri/15-kaydedici.png", "Şekil D.5 — Kaydedici: tarayıcıda tıklayarak test oluşturma", 16, 5)
            + fig("../../ekran-goruntuleri/11-ci-github-actions.png", "Şekil D.6 — GitHub Actions: ilk CI koşusu", 16, 15))
    ek_e = ("## Ek E. Test dosyalarının kapsamı\n\n"
            + birim.replace("## 5.2 Birim testleri", "### E.1 Birim testleri")
            + "\n" + entegrasyon.replace("## 5.3 Entegrasyon testleri", "### E.2 Entegrasyon testleri"))
    ek_f = "## Ek F. Diğer kullanıcı hikâyeleri ve kabul kriterleri\n\n" + ek_hikayeler

    body = "\n\n".join([s1, s2, s3, s4, s5, s6, kaynak])
    ekler = ("# Ekler\n\n## Ek A. İzlenebilirlik matrisi (gereksinim → hikâye → test)\n\n"
             + matris.split("\n", 1)[1]
             + "\n\n## Ek B. Tespit edilen ve giderilen hataların ayrıntıları\n\n" + hata
             + "\n\n" + kurulum + "\n\n" + ek_d + "\n\n" + ek_e + "\n\n" + ek_f)
    return clean(body), clean(ekler)


def clean(text: str) -> str:
    # [metin](yerel-dosya) -> metin ; [metin](http...) -> metin (adres)
    text = re.sub(r"\[([^\]]+)\]\((?!http)[^)]+\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", lambda m: m.group(1) if m.group(1) in m.group(2) else f"{m.group(1)} ({m.group(2)})", text)
    return text


# ---------------------------------------------------------------------------
# 3) Markdown -> Word
# ---------------------------------------------------------------------------

class Writer:
    def __init__(self):
        self.doc = Document()
        self._setup()

    # --- belge ayarları ---------------------------------------------------
    def _setup(self):
        d = self.doc
        sec = d.sections[0]
        sec.page_width, sec.page_height = Cm(21), Cm(29.7)
        for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
            setattr(sec, side, Cm(2.5))
        sec.different_first_page_header_footer = True  # kapakta sayfa numarası yok

        styles = d.styles
        normal = styles["Normal"]
        normal.font.name = "Calibri"
        normal.font.size = Pt(11)
        normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
        normal.paragraph_format.space_after = Pt(6)
        normal.paragraph_format.line_spacing = 1.15

        for level, size, before in ((1, 18, 24), (2, 13.5, 14), (3, 11.5, 10)):
            st = styles[f"Heading {level}"]
            st.font.name = "Calibri"
            st.element.rPr.rFonts.set(qn("w:asciiTheme"), "")  # tema yazı tipini ez
            st.font.size = Pt(size)
            st.font.bold = True
            st.font.color.rgb = ACCENT
            pf = st.paragraph_format
            pf.space_before = Pt(before)
            pf.space_after = Pt(6)
            pf.keep_with_next = True
            pf.page_break_before = False  # sayfa sınırı için bölümler akar; Ekler yeni sayfada (aşağıda)

        for name in ("List Bullet", "List Bullet 2"):
            styles[name].paragraph_format.space_after = Pt(3)

        # Sayfa numarası (ortada)
        footer = sec.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        self._field(footer, "PAGE", "1")

    @staticmethod
    def _field(paragraph, instr: str, placeholder: str):
        run = paragraph.add_run()
        for tag, attrs in (("w:fldChar", {"w:fldCharType": "begin"}),
                           ("w:instrText", None),
                           ("w:fldChar", {"w:fldCharType": "separate"})):
            el = OxmlElement(tag)
            if attrs:
                for k, v in attrs.items():
                    el.set(qn(k), v)
            else:
                el.set(qn("xml:space"), "preserve")
                el.text = f" {instr} "
            run._r.append(el)
        paragraph.add_run(placeholder)
        end = OxmlElement("w:fldChar")
        end.set(qn("w:fldCharType"), "end")
        paragraph.add_run()._r.append(end)

    # --- kapak ve içindekiler ----------------------------------------------
    def cover(self):
        d = self.doc

        def line(text, size=12, bold=False, color=None, space_before=0, space_after=6):
            for part in text.split("\n"):
                p = d.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_before = Pt(space_before)
                p.paragraph_format.space_after = Pt(space_after)
                r = p.add_run(part)
                r.font.size = Pt(size)
                r.bold = bold
                if color:
                    r.font.color.rgb = color
                space_before = 0

        line(KAPAK["kurum"], 13, space_before=36)
        line(KAPAK["ders"], 13, bold=True, space_before=60)
        line(KAPAK["tur"], 12, color=GRAY)
        line(KAPAK["baslik"], 28, bold=True, color=ACCENT, space_before=70, space_after=10)
        line(KAPAK["alt_baslik"], 12.5, color=GRAY)
        line(KAPAK["ogrenci"], 12, space_before=110)
        line(KAPAK["depo"], 10.5, color=GRAY, space_before=24)
        line(KAPAK["tarih"], 12, space_before=60)

        p = d.add_paragraph()
        p.add_run().add_break(WD_BREAK.PAGE)
        h = d.add_paragraph()
        r = h.add_run("İçindekiler")
        r.bold, r.font.size, r.font.color.rgb = True, Pt(18), ACCENT
        toc = d.add_paragraph()
        self._field(toc, 'TOC \\o "1-2" \\h \\z \\u', "İçindekiler, Word'de alana sağ tıklayıp 'Alanı Güncelleştir' ile oluşur.")
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)  # 1. bölüm yeni sayfada

    # --- markdown --------------------------------------------------------------
    def markdown(self, text: str):
        md = MarkdownIt("commonmark").enable("table")
        tokens = md.parse(text)
        i = 0
        list_stack: list[dict] = []
        in_quote = False
        while i < len(tokens):
            t = tokens[i]
            if t.type == "heading_open":
                level = int(t.tag[1])
                self.heading(tokens[i + 1].content, level)
                i += 3
                continue
            if t.type in ("bullet_list_open", "ordered_list_open"):
                start = int(t.attrGet("start") or 1)
                list_stack.append({"ordered": t.type == "ordered_list_open", "n": start - 1})
            elif t.type in ("bullet_list_close", "ordered_list_close"):
                list_stack.pop()
            elif t.type == "list_item_open":
                list_stack[-1]["n"] += 1
                list_stack[-1]["fresh"] = True
            elif t.type == "blockquote_open":
                in_quote = True
            elif t.type == "blockquote_close":
                in_quote = False
            elif t.type == "inline" and tokens[i - 1].type == "paragraph_open":
                content = t.content.strip()
                if content.startswith("@@SEKIL|"):
                    _, path, caption, width, max_h = content.split("|")
                    self.figure(path, caption, float(width), float(max_h))
                elif list_stack:
                    self.list_paragraph(t, list_stack)
                else:
                    p = self.doc.add_paragraph()
                    if in_quote:
                        p.paragraph_format.left_indent = Cm(0.8)
                        self._left_border(p)
                    self.inline(p, t)
            elif t.type in ("fence", "code_block"):
                self.code(t.content)
            elif t.type == "table_open":
                j = i
                while tokens[j].type != "table_close":
                    j += 1
                self.table(tokens[i:j + 1])
                i = j
            i += 1

    def heading(self, text: str, level: int):
        h = self.doc.add_heading(level=min(level, 3))
        self._inline_text(h, text)

    def list_paragraph(self, token, stack):
        depth = len(stack)
        top = stack[-1]
        if top["ordered"]:
            p = self.doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.75 * depth)
            p.paragraph_format.first_line_indent = Cm(-0.6)
            p.paragraph_format.space_after = Pt(3)
            if top.get("fresh"):
                p.add_run(f"{top['n']}. ")
        else:
            p = self.doc.add_paragraph(style="List Bullet" if depth == 1 else "List Bullet 2")
        top["fresh"] = False
        self.inline(p, token)

    def inline(self, paragraph, token, size=None):
        bold = italic = False
        for child in token.children or []:
            kind = child.type
            if kind == "strong_open":
                bold = True
            elif kind == "strong_close":
                bold = False
            elif kind == "em_open":
                italic = True
            elif kind == "em_close":
                italic = False
            elif kind in ("softbreak",):
                paragraph.add_run(" ")
            elif kind == "hardbreak":
                paragraph.add_run().add_break()
            elif kind == "code_inline":
                r = paragraph.add_run(child.content)
                r.font.name = "Consolas"
                r.font.size = Pt((size or 11) - 1.5)
                r.bold, r.italic = bold, italic
                self._shade(r)
            elif kind == "text" or kind == "html_inline":
                if not child.content:
                    continue
                r = paragraph.add_run(child.content)
                r.bold, r.italic = bold, italic
                if size:
                    r.font.size = Pt(size)

    def _inline_text(self, paragraph, text):
        md = MarkdownIt("commonmark")
        tok = md.parseInline(text)[0]
        self.inline(paragraph, tok)

    def code(self, text: str):
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.left_indent = Cm(0.3)
        pf.space_before, pf.space_after = Pt(4), Pt(8)
        pf.line_spacing = 1.0
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), "F2F4F7")
        p._p.get_or_add_pPr().append(shd)
        lines = text.rstrip("\n").split("\n")
        for n, line in enumerate(lines):
            r = p.add_run(line)
            r.font.name = "Consolas"
            r.font.size = Pt(8.5)
            if n < len(lines) - 1:
                r.add_break()

    def table(self, tokens):
        rows, row, header_rows = [], None, 0
        in_head = False
        for t in tokens:
            if t.type == "thead_open":
                in_head = True
            elif t.type == "thead_close":
                in_head = False
            elif t.type == "tr_open":
                row = []
            elif t.type == "tr_close":
                rows.append(row)
                header_rows += 1 if in_head else 0
            elif t.type == "inline":
                row.append(t)
        cols = max(len(r) for r in rows)
        table = self.doc.add_table(rows=len(rows), cols=cols)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        # Sütun genişliği: içerik uzunluğuna göre orantılı (en az %8)
        lengths = [max(len(r[c].content) if c < len(r) else 0 for r in rows) for c in range(cols)]
        weights = [max(l, 6) ** 0.8 for l in lengths]
        total = sum(weights)
        widths = [Cm(max(USABLE_WIDTH_CM * w / total, 1.3)) for w in weights]
        for r_index, r in enumerate(rows):
            for c in range(cols):
                cell = table.cell(r_index, c)
                cell.width = widths[c]
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(1)
                p.paragraph_format.line_spacing = 1.0
                if c < len(r):
                    self.inline(p, r[c], size=9)
                for run in p.runs:
                    run.font.size = Pt(9) if run.font.name != "Consolas" else Pt(8)
                    if r_index < header_rows:
                        run.bold = True
                if r_index < header_rows:
                    self._cell_fill(cell, "DCE3EE")
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)

    def figure(self, path: str, caption: str, width_cm: float, max_height_cm: float = 21):
        full = (SEKILLER / path).resolve()
        from PIL import Image
        with Image.open(full) as im:
            w_px, h_px = im.size
        # Yüksekliği sınırla: hem sayfaya sığsın hem gereğinden büyük basılmasın
        width = min(width_cm, USABLE_WIDTH_CM, max_height_cm * w_px / h_px)
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.space_before = Pt(6)
        p.add_run().add_picture(str(full), width=Cm(width))
        c = self.doc.add_paragraph()
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = c.add_run(caption)
        r.italic, r.font.size, r.font.color.rgb = True, Pt(9.5), GRAY

    # --- küçük XML yardımcıları -------------------------------------------------
    @staticmethod
    def _shade(run):
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), "EEF0F3")
        run._r.get_or_add_rPr().append(shd)

    @staticmethod
    def _cell_fill(cell, color):
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), color)
        cell._tc.get_or_add_tcPr().append(shd)

    @staticmethod
    def _left_border(paragraph):
        pbdr = OxmlElement("w:pBdr")
        left = OxmlElement("w:left")
        for k, v in (("w:val", "single"), ("w:sz", "12"), ("w:space", "8"), ("w:color", "9AA7BB")):
            left.set(qn(k), v)
        pbdr.append(left)
        paragraph._p.get_or_add_pPr().append(pbdr)


# ---------------------------------------------------------------------------
# 4) Word ile içindekiler + PDF
# ---------------------------------------------------------------------------

def word_update_and_pdf(docx: Path) -> Path:
    pdf = docx.with_suffix(".pdf")
    ps = f"""
$ErrorActionPreference = 'Stop'
$w = New-Object -ComObject Word.Application
$w.Visible = $false
try {{
  $d = $w.Documents.Open('{docx}')
  foreach ($t in $d.TablesOfContents) {{ $t.Update() }}
  $d.Fields.Update() | Out-Null
  $d.Save()
  $d.ExportAsFixedFormat('{pdf}', 17)
  "sayfa: " + $d.ComputeStatistics(2)
  $d.Close()
}} finally {{ $w.Quit() }}
"""
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit("Word ile güncelleme başarısız:\n" + out.stderr)
    print(" ", out.stdout.strip())
    return pdf


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", action="store_true", help="Word ile içindekiler güncelle ve PDF üret")
    parser.add_argument("--diyagram-yok", action="store_true", help="diyagramları yeniden çizme")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    CIKTI.mkdir(parents=True, exist_ok=True)
    if not args.diyagram_yok:
        print("Diyagramlar çiziliyor...")
        render_diagrams()

    body, ekler = prepare()
    w = Writer()
    w.cover()
    w.markdown(body)
    w.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)  # Ekler yeni sayfada
    w.markdown(ekler)
    w.doc.save(DOCX)
    print("Word belgesi:", DOCX.relative_to(ROOT))
    if args.pdf:
        pdf = word_update_and_pdf(DOCX)
        print("PDF:", pdf.relative_to(ROOT))


if __name__ == "__main__":
    main()
