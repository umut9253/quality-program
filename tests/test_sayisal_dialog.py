# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Plan 5c-4c: sayısal çakışma penceresi (app/sayisal_dialog.py; spec §4.2). Veritabanı yok."""
import os
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import dil  # noqa: E402
from app.itp import sartname as S  # noqa: E402
from app.itp.sayisal import SayisalCakismaSorusu  # noqa: E402
from app.sayisal_dialog import SayisalCakismaDialog  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


KALEM = types.SimpleNamespace(no=2, D=219.1, t=8.0, grade="X65M", kaplama_sinifi=None)


def soru(kontrol="et_kalinligi", kriter="et", varsayilan=1):
    adaylar = [{"etiket": "Ş.4", "kaynak": "Md. 5.2", "madde": [1, "a"],
                "metin": "-0,1 / +0,87 mm", "kiyas": "gevsek"},
               {"etiket": "Ş.5", "kaynak": "Md. 3", "madde": [2, "b"],
                "metin": "-0,04 / +0,87 mm", "kiyas": "siki"}]
    return SayisalCakismaSorusu(kontrol, kriter, KALEM, adaylar, varsayilan)


def test_adaylar_isaretli_ve_siki_varsayilan_secili(app):
    d = SayisalCakismaDialog(soru())
    metinler = [r.text() for r in d.radyolar]
    assert len(metinler) == 2
    assert "⚠" in metinler[0] and "Ş.4 Md. 5.2" in metinler[0] and "-0,1 / +0,87 mm" in metinler[0]
    assert "✔" in metinler[1]
    assert d.radyolar[1].isChecked() and not d.rad_kendi.isChecked()
    d._tamam()
    assert d.sonuc == 1 and d.result() == 1


def test_baska_aday_secilir(app):
    d = SayisalCakismaDialog(soru())
    d.radyolar[0].setChecked(True)
    d._tamam()
    assert d.sonuc == 0


def test_vazgec_sonuc_yok(app):
    d = SayisalCakismaDialog(soru())
    d.reject()
    assert d.sonuc is None and d.result() == 0


def test_kendi_degerim_tolerans(app):
    d = SayisalCakismaDialog(soru())
    assert not d.ed_eksi.isEnabled()                     # kendi değerim seçilmedikçe alanlar kapalı
    d.rad_kendi.setChecked(True)
    assert d.ed_eksi.isEnabled() and d.ed_arti.isEnabled()
    assert not d.ed_alt.isEnabled() and not d.ed_ust.isEnabled()
    assert [d.cmb_birim.itemData(i) for i in range(d.cmb_birim.count())] == ["mm", "%t"]
    d.ed_eksi.setText("0,05")
    d._tamam()
    assert d.sonuc == {"eksi": 0.05, "birim": "mm"} and d.result() == 1


def test_kendi_degerim_iki_taraf_ve_yuzde_t(app):
    d = SayisalCakismaDialog(soru())
    d.rad_kendi.setChecked(True)
    d.ed_eksi.setText("5"); d.ed_arti.setText("6,5")
    d.cmb_birim.setCurrentIndex(d.cmb_birim.findData("%t"))
    d._tamam()
    assert d.sonuc == {"eksi": 5.0, "arti": 6.5, "birim": "%t"}


def test_kendi_degerim_min_kriterinde_yalniz_alt(app):
    d = SayisalCakismaDialog(soru("hidrostatik", "p_test"))
    d.rad_kendi.setChecked(True)
    assert d.ed_alt.isEnabled() and not d.ed_ust.isEnabled() and not d.ed_eksi.isEnabled()
    d.ed_alt.setText("70")
    d.cmb_birim.setCurrentIndex(d.cmb_birim.findData("bar"))
    d._tamam()
    assert d.sonuc == {"alt": 70.0, "birim": "bar"}


@pytest.mark.parametrize("hazirla, eslesme", [
    (lambda d: None, "eksi ya da artı"),                              # değer girilmedi
    (lambda d: d.ed_eksi.setText("abc"), "okunamadı"),
    (lambda d: d.ed_eksi.setText("1.5"), "okunamadı"),
    (lambda d: d.ed_eksi.setText("-0,1"), "işaretsiz"),
])
def test_kendi_degerim_gecersizse_pencere_kapanmaz(app, hazirla, eslesme):
    d = SayisalCakismaDialog(soru())
    d.rad_kendi.setChecked(True)
    hazirla(d)
    d._tamam()
    assert eslesme in d.lbl_hata.text() and d.sonuc is None and d.result() == 0


def test_baslik_ve_standart_ornegi(app):
    d = SayisalCakismaDialog(soru())
    assert "Kalem 2" in d.lbl_soru.text() and "219,1" in d.lbl_soru.text()
    assert "API 5L 47 Table 11" in d.lbl_standart.text()


def test_ingilizce_kipte_metinler_ingilizce(app):
    dil.ayarla("en")
    try:
        d = SayisalCakismaDialog(soru())
        assert d.windowTitle() == "Numerical value conflict"
        assert "Item 2" in d.lbl_soru.text() and "Kalem" not in d.lbl_soru.text()
        assert "219.1" in d.lbl_soru.text()
    finally:
        dil.ayarla("tr")


def test_kendi_degerim_dogrulamasi_motorla_ayni_kural(app):
    d = SayisalCakismaDialog(soru())
    d.rad_kendi.setChecked(True)
    d.ed_arti.setText("0,5")
    d._tamam()
    assert d.sonuc == {"arti": 0.5, "birim": "mm"}       # tek taraf yeter (boş taraf standart kalır)
    S.sayisal_deger_dogrula("et_kalinligi", "et", d.sonuc)


def test_kendi_degerim_sayi_kurali_arayuz_diline_uyar(app):
    """V-5c4-25 / V-KP-1: TR nokta binlik ("1.500" = 1500), EN virgül binlik ("1,500" = 1500)."""
    d = SayisalCakismaDialog(soru())
    d.rad_kendi.setChecked(True)
    d.ed_arti.setText("1.500")
    d._tamam()
    assert d.sonuc == {"arti": 1500.0, "birim": "mm"}
    dil.ayarla("en")
    try:
        d = SayisalCakismaDialog(soru())
        d.rad_kendi.setChecked(True)
        d.ed_arti.setText("1,500")
        d._tamam()
        assert d.sonuc == {"arti": 1500.0, "birim": "mm"}
        d = SayisalCakismaDialog(soru())
        d.rad_kendi.setChecked(True)
        d.ed_arti.setText("1,5")
        d._tamam()
        assert d.sonuc is None and "could not be read" in d.lbl_hata.text()
    finally:
        dil.ayarla("tr")

def test_kendi_degerim_cok_buyuk_sayi_kirmizi_hata_istisna_yok(app):
    """Yeniden inceleme YENİ-ORTA-1: 1e22 gösterimde yuvarlanamaz (ValueError); slotta istisna
    uygulamayı kapatıyordu. Kırmızı hata olarak gösterilir."""
    d = SayisalCakismaDialog(soru())
    d.rad_kendi.setChecked(True)
    d.ed_eksi.blockSignals(True)
    d.ed_eksi.setText("1" + "0" * 22)
    d.ed_eksi.blockSignals(False)
    d._okunan_guncelle()
    assert "çok büyük" in d.lbl_okunan.text() and "Eksi tolerans" in d.lbl_okunan.text()
    d.ed_eksi.setText("2" + "0" * 22)                # sinyal yolu da
    assert "çok büyük" in d.lbl_okunan.text()


def test_kendi_degerim_okunan_deger_canli_gosterilir(app):
    """Bağımsız inceleme ORTA-1 (V-5c4c-5): yazılan sayının okunan hâli canlı ("Eksi tolerans = 1500 mm");
    okunamayan yazım kırmızı hata; birim değişince satır güncellenir."""
    d = SayisalCakismaDialog(soru())
    d.rad_kendi.setChecked(True)
    assert d.lbl_okunan.text() == ""
    d.ed_eksi.setText("1.500")
    assert d.lbl_okunan.text() == "Eksi tolerans (işaretsiz) = 1500 mm"
    d.ed_arti.setText("0,04")
    assert d.lbl_okunan.text() == "Eksi tolerans (işaretsiz) = 1500 mm · Artı tolerans (işaretsiz) = 0,04 mm"
    if d.cmb_birim.count() > 1:
        d.cmb_birim.setCurrentIndex(1)
        assert d.cmb_birim.currentData() in d.lbl_okunan.text()
    d.ed_eksi.setText("1.5")
    assert "sayı olarak okunamadı" in d.lbl_okunan.text() and "Eksi tolerans" in d.lbl_okunan.text()
    d.ed_eksi.setText(""); d.ed_arti.setText("")
    assert d.lbl_okunan.text() == ""
