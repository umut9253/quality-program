# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""dil.istek_dili: istek (iş parçacığı) başına dil; masaüstü `ayarla` davranışı değişmez
(spec 2026-11-25 §3.1)."""
import threading

import pytest

from app import dil


@pytest.fixture(autouse=True)
def _tr_basla():
    dil.ayarla("tr")
    yield
    dil.ayarla("tr")


def test_baglam_icinde_ingilizce_disinda_surec_dili():
    assert dil._("Kaydet") == "Kaydet"
    with dil.istek_dili("en"):
        assert dil.etkin() == "en"
        assert dil._("Kaydet") == "Save"
        assert dil.deger("Aktif") == "Active"
    assert dil.etkin() == "tr" and dil._("Kaydet") == "Kaydet"


def test_baglam_surec_dilinden_oncelikli_tr_de_olabilir():
    dil.ayarla("en")
    with dil.istek_dili("tr"):
        assert dil.etkin() == "tr" and dil._("Kaydet") == "Kaydet"
    assert dil.etkin() == "en" and dil._("Kaydet") == "Save"


def test_ic_ice_baglam_geri_alinir():
    with dil.istek_dili("en"):
        with dil.istek_dili("tr"):
            assert dil.etkin() == "tr"
        assert dil.etkin() == "en"
    assert dil.etkin() == "tr"


def test_hata_sonrasi_geri_alinir():
    with pytest.raises(RuntimeError):
        with dil.istek_dili("en"):
            raise RuntimeError("x")
    assert dil.etkin() == "tr"


def test_gecersiz_dil_valueerror_ve_baglam_degismez():
    with pytest.raises(ValueError):
        with dil.istek_dili("de"):
            pass
    assert dil.etkin() == "tr"


def test_ayarla_masaustu_davranisi_ayni():
    dil.ayarla("en")
    assert dil.etkin() == "en" and dil._("Kaydet") == "Save"
    with pytest.raises(ValueError):
        dil.ayarla("de")


def test_iki_is_parcacigi_birbirinin_dilini_gormez():
    bariyer = threading.Barrier(2, timeout=5)
    sonuc = {}

    def calis(ad, d):
        with dil.istek_dili(d):
            bariyer.wait()                      # ikisi de bağlamın içinde, aynı anda
            sonuc[ad] = [dil._("Kaydet") for _ in range(200)]
            bariyer.wait()

    ts = [threading.Thread(target=calis, args=a) for a in (("a", "en"), ("b", "tr"))]
    for t in ts:
        t.start()
    for t in ts:
        t.join(10)
    assert set(sonuc["a"]) == {"Save"} and set(sonuc["b"]) == {"Kaydet"}
    assert dil.etkin() == "tr"      # ana iş parçacığı etkilenmez
