# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Tablet sayfa önizlemesi (kod partisi I, 2026-12-09): Dokuman → Excel sayfalarının hücre modeli.

Model, Excel yazıcısının kurduğu çalışma kitabından (excel.kitap) okunur; dosyaya yazılanla aynı
hücreler, birleşimler, kalın / dolgu ve sütun genişlikleri gelir (V-ON-1: önizleme = çıktı; parite
testi dosyayla karşılaştırır). Görünüm yaklaşıktır (V-ON-2): satır yüksekliği, yazı boyutu ve baskı
ayarı yok; logo resmi gösterilir (V-ON-2 b). Qt ve openpyxl dışı bağımlılık yok.

Sayfa: {"ad", "genislikler": [px, ...], "satirlar": [[hücre, ...], ...], "logo": None | {"r", "c",
"src" (data URL), "g", "y" (px)}, "hedefler": [[ilk, son, bölüm, satır], ...]}. hedefler: aktivite
satırının Excel satır aralığı → önizleme satırı (Dokuman indeksi; uygulanmaz satır Excel'e girmez,
hedefte de yok); tablette satıra dokununca «Hücreyi düzelt» (2026-12-15). Hücre: {"c": sütun (1'den), "m": metin, "a": satır birleşimi,
"s": sütun birleşimi, "k": kalın, "d": dolgu RRGGBB, "h": "center" | "right"}; varsayılan değerli
anahtarlar yazılmaz. Birleşimin örttüğü hücreler gelmez (HTML tablo rowSpan / colSpan gibi).
"""
import base64

from openpyxl.utils import get_column_letter
from openpyxl.utils.cell import coordinate_to_tuple

from app.dil import _
from app.itp import excel as ex

VARSAYILAN_GENISLIK = 8.43     # Excel'in varsayılan sütun genişliği (birim)
_HIZA = {"center": "center", "centerContinuous": "center", "right": "right"}


def sayfa_modeli(d, firma):
    """Dokuman → sayfa listesi (Excel sayfa sırasıyla). firma: app.firma.Firma (ad, logo). Excel
    üretilemezse (görünmez karakter, firma adı, bozuk logo) excel ile aynı ValueError."""
    yerler = [(bi, si) for bi, b in enumerate(d.bolumler) for si, s in enumerate(b.satirlar)
              if not s.uygulanmaz]          # excel_icin aynı sırayla yalnız bunları yazar
    out = []
    for ws in ex.kitap(d, firma).worksheets:
        sayfa = _sayfa(ws, firma.logo)
        araliklar = getattr(ws, "itp_araliklari", [])
        if araliklar:
            if len(araliklar) != len(yerler):   # eşleşmezse yanlış satıra düzeltme yazılırdı
                raise ValueError(_("önizleme satırları Excel satırlarıyla eşleşmedi"))
            sayfa["hedefler"] = [[ilk, son, bi, si] for (ilk, son), (bi, si) in zip(araliklar, yerler)]
        out.append(sayfa)
    return out


def _sayfa(ws, logo):
    bas, ortu = {}, set()
    for m in ws.merged_cells.ranges:
        bas[(m.min_row, m.min_col)] = (m.max_row - m.min_row + 1, m.max_col - m.min_col + 1)
        ortu.update((r, c) for r in range(m.min_row, m.max_row + 1)
                    for c in range(m.min_col, m.max_col + 1))
    ortu -= set(bas)
    satirlar = []
    for r in range(1, ws.max_row + 1):
        satir = []
        for c in range(1, ws.max_column + 1):
            if (r, c) not in ortu:
                satir.append(_hucre(ws.cell(r, c), c, bas.get((r, c), (1, 1))))
        satirlar.append(satir)
    genislikler = [round((ws.column_dimensions[get_column_letter(c)].width or VARSAYILAN_GENISLIK)
                         * ex.PIKSEL_BIRIM) for c in range(1, ws.max_column + 1)]
    return {"ad": ws.title, "genislikler": genislikler, "satirlar": satirlar,
            "logo": _logo(ws, logo)}


def _hucre(h, c, birlesim):
    out = {"c": c}
    if h.value is not None:
        out["m"] = str(h.value)
    if birlesim[0] > 1:
        out["a"] = birlesim[0]
    if birlesim[1] > 1:
        out["s"] = birlesim[1]
    if h.font is not None and h.font.b:
        out["k"] = True
    if h.fill is not None and h.fill.fill_type == "solid":
        rgb = h.fill.fgColor.rgb
        if isinstance(rgb, str) and len(rgb) == 8:
            out["d"] = rgb[2:].upper()
    hiza = _HIZA.get(h.alignment.horizontal) if h.alignment is not None else None
    if hiza:
        out["h"] = hiza
    return out


def _logo(ws, logo):
    """Excel'e basılan logonun yeri ve ölçüsü; resim verisi ayardaki logodan (excel._logo ile aynı)."""
    if not logo or not ws._images:
        return None
    img = ws._images[0]
    r, c = coordinate_to_tuple(img.anchor)
    bicim = (img.format or "png").lower().replace("jpg", "jpeg")
    return {"r": r, "c": c, "g": img.width, "y": img.height,
            "src": f"data:image/{bicim};base64," + base64.b64encode(logo).decode("ascii")}
