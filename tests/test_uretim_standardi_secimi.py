# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""2026-12-15 (kullanıcı kararı): ITP/KP formunda «Üretim standardı» seçim kutusu (tablet + masaüstü).
Şimdilik tek veri: API 5L 47. baskı; seçim kayda yazılmaz (tek seçenek). Yeni üretim standardı verisi
gelince listeye eklenir, kayıt alanı ve göç o zaman (dokuman.URETIM_STANDARTLARI)."""
import os
import re
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.itp.dokuman import URETIM_STANDARTLARI  # noqa: E402

JS = (Path(__file__).resolve().parent.parent / "tablet" / "web" / "app.js").read_text(encoding="utf-8")


def test_tek_veri_api5l():
    assert URETIM_STANDARTLARI == ("API 5L",)


def test_sunucu_secenekleri_uretim_standardi():
    from app.sunucu import _itp_secenekler
    assert _itp_secenekler({}, {})["uretim_standartlari"] == [["API 5L", "API 5L (47. baskı)"]]


def test_tablet_formunda_secim_kutusu():
    assert re.search(r'itpSecim\(t\("Üretim standardı"\), URETIM_VARSAYILAN, s\.uretim_standartlari,', JS)


def test_masaustu_secim_kutusu():
    from app.itp_page import ITPPage
    from test_itp_page import firma_ayar
    QApplication.instance() or QApplication([])
    p = ITPPage(mesaj=lambda *a: None, firma=firma_ayar)
    assert [p.cmb_uretim.itemData(i) for i in range(p.cmb_uretim.count())] == ["API 5L"]
    assert p.cmb_uretim.itemText(0) == "API 5L (47. baskı)"


def test_masaustu_salt_okunurda_kapali():
    """Doğrulama DÜŞÜK-2: kilitli revizyon / Okuyucu'da şablon kutusuyla birlikte kapanır."""
    from app.itp_page import ITPPage
    from test_itp_page import firma_ayar
    QApplication.instance() or QApplication([])
    p = ITPPage(mesaj=lambda *a: None, firma=firma_ayar)
    p._kilitli_kayit = True
    p._dugmeleri_ayarla()
    assert p.salt_okunur and not p.cmb_uretim.isEnabled()
    p._kilitli_kayit = False
    p._dugmeleri_ayarla()
    assert p.cmb_uretim.isEnabled()
