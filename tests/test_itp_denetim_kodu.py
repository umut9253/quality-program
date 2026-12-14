# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""3rd Party / müşteri denetim kodları (spec 2026-12-01 §4)."""
import pytest

from app.itp import denetim_kodu as DK
from app.itp.excel import LEJANT_KODLAR


@pytest.mark.parametrize("giris, beklenen", [
    ("W", "W"), (" h ", "H"), ("w, r", "W/R"), ("R/W", "W/R"), ("r;w", "W/R"),
    ("H;W;SW;R;C;I", "H/W/SW/R/C/I"), ("I, C, R, SW, W, H", "H/W/SW/R/C/I"),
    ("ı", "I"), ("İ", "I"), ("i x 5%", "I x 5%"), ("İ × %5", "I x 5%"),
    ("H\nW", "H/W"), ("W\r\nR", "W/R"), ("W, R,", "W/R"),
    ("w x 10%", "W x 10%"), ("W x %10", "W x 10%"), ("wx10%", "W x 10%"),
    ("I × 5 %", "I x 5%"), ("I x %5; h", "H/I x 5%"), ("W x 100%", "W x 100%"),
])
def test_normalle(giris, beklenen):
    assert DK.normalle(giris) == beklenen


@pytest.mark.parametrize("giris", [
    "", "  ", ",", "M", "X", "WR", "W, W", "W/W x 10%", "W x 0%", "W x 101%",
    "H x 10%", "SW x 10%", "W x 10", "W 10%",
])
def test_normalle_gecersiz(giris):
    with pytest.raises(DK.KodHatasi) as e:
        DK.normalle(giris)
    assert str(e.value)


def test_gecerli_yalniz_normal_bicim():
    assert DK.gecerli("W/R") and DK.gecerli("H/I x 5%")
    assert not DK.gecerli("R/W") and not DK.gecerli("w") and not DK.gecerli("")
    assert not DK.gecerli(None) and not DK.gecerli(3) and not DK.gecerli("M")


def test_lejantla_tutarli():
    yuzdesiz = {k for k, __ in LEJANT_KODLAR if "%" not in k}
    yuzdeli = {k.split()[0] for k, __ in LEJANT_KODLAR if "%" in k}
    assert set(DK.KODLAR) == yuzdesiz and set(DK.YUZDELI) == yuzdeli


def test_sutun_adlari():
    assert DK.DENETIM_SUTUNLARI == ("denetim_ucuncu", "denetim_musteri")
    assert DK.ALANLAR == {"denetim_ucuncu": "ucuncu_taraf", "denetim_musteri": "musteri"}


def test_ipucu_kodlari_sayar():
    assert all(k in DK.ipucu() for k in DK.KODLAR) and "W x 10%" in DK.ipucu()


def test_eski_virgullu_yazim_kayitli_kayitta_gecerli_kalir():
    # kod partisi H (V-3P-4): yazım "W, R" iken kaydedilmiş değer okunabilir; olduğu gibi basılır
    assert DK.gecerli("W, R") and DK.gecerli("H, I x 5%")
    assert not DK.gecerli("R, W") and not DK.gecerli("W,R")


def test_ayar_yaz_oku_gidis_donus():
    oz = DK.ayar_yaz([{"x": 1}], "r/w", "h", True)
    assert oz[0] == {"x": 1}
    assert DK.ayar_oku(oz) == ("W/R", "H", True)
    assert DK.ayar_yaz(oz, "", "", False) == [{"x": 1}]        # hepsi boşsa kayıt yazılmaz
    assert DK.ayar_oku([{"x": 1}]) is None


def test_ayar_yaz_gecersiz_kodu_reddeder():
    with pytest.raises(DK.KodHatasi):
        DK.ayar_yaz([], "M", "", False)


@pytest.mark.parametrize("o, gecerli", [
    ({"sutun": "denetim_ayar", "kaynak": "siparis", "madde": None, "ucuncu": "W/R",
      "musteri": "", "kp_sutunlar": False}, True),
    ({"sutun": "denetim_ayar", "kaynak": "siparis", "madde": None, "ucuncu": "R/W",
      "musteri": "", "kp_sutunlar": False}, False),
    ({"sutun": "denetim_ayar", "kaynak": "siparis", "madde": None, "ucuncu": "",
      "musteri": "", "kp_sutunlar": 1}, False),
    ({"sutun": "denetim_ayar", "kaynak": "siparis", "madde": None, "ucuncu": "",
      "musteri": ""}, False),
    ({"sutun": "denetim_ayar", "kaynak": "siparis", "madde": None, "ucuncu": "",
      "musteri": "", "kp_sutunlar": False, "kontrol": "et_kalinligi"}, False),
])
def test_ayar_gecerli(o, gecerli):
    assert DK.ayar_gecerli(o) is gecerli
