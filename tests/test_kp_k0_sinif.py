# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Kod partisi K0 (2026-12-09), V-5c4d-9 kullanıcı kararı «Evet, yalnız kaplama»: sayısal sipariş
kararının anahtarında kaplama sınıfı YALNIZ kaplama kriterlerinde yer alır; API 5L boru kriterinde
anahtar (D, t, kalite) + sinif None. Aynı boru çakışması A ve B sınıflı kalemler için tek kez sorulur."""
import dataclasses

import pytest

from app.itp import sartname as S, sayisal as SY
from app.itp.dokuman import Baslik, Kalem
from app.itp.karar import SAYISAL_SUTUN, sinif_anahtarli, sinif_gocu
from app.itp.olustur import olustur
from app.itp.uygula import UygulamaHatasi, uygula

FIRMA = "ÖRNEK FİRMA"
BASLIK = Baslik("KP-1", "0", "B", "09.12.2026", "M", "P", "S", "QE", "QM", "GM")


def pe(no, sinif):
    return Kalem(no=no, psl="PSL 2", grade="X52M", D=323.9, t=7.9, boy_m=12, miktar_m=100,
                 amac="doğalgaz", dis_kaplama="3LPE", kaplama_sinifi=sinif, kaplama_kalinligi=2.5)


def _kayit(i, madde):
    v = dict(S.kayit_kur("K", f"Ş{i}", "genel"), rev="1", durum=S.YURURLUKTE, maddeler=[madde])
    S.tutarlilik_kontrol(v, katalog=True)
    return v


def _boru(i, eksi):
    return _kayit(i, {"id": f"m{i}", "kontrol": "et_kalinligi", "grup": "", "kaynak": "5",
                      "tur": "sayisal", "kriter": "et", "birim": "mm", "eksi": eksi})


def _kaplama(i, alt):
    return _kayit(i, {"id": f"m{i}", "kontrol": "kaplama_darbe", "grup": "", "kaynak": "5",
                      "tur": "sayisal", "kriter": "k1_darbe", "birim": "J/mm", "alt": alt})


SECIM = [{"id": 1, "gruplar": []}, {"id": 2, "gruplar": []}]
AB = [pe(1, "A"), pe(2, "B")]


def _uret(kayitlar, ozel, sablon="itp_en"):
    secim = SECIM if kayitlar else []
    d = olustur(sablon, BASLIK, AB, firma=FIRMA, sayisal=SY.hazirla(secim, kayitlar, ozel))
    return uygula(d, secim, kayitlar, ozel)


def _sd(d, i, kriter):
    return next((x for x in d.sonuclar[i].sartname_degerleri if x.kriter == kriter), None)


def test_sinif_anahtarli_katalogdan():
    assert sinif_anahtarli("k1_darbe") and sinif_anahtarli("k1_toplam_kalinlik")
    assert sinif_anahtarli("d1_darbe") and sinif_anahtarli("k2_kalinlik")
    assert not sinif_anahtarli("et") and not sinif_anahtarli("p_tavan")
    assert not sinif_anahtarli("mandrel")


def test_boru_cakismasi_A_B_icin_tek_soru_tek_karar():
    kayitlar = {1: _boru(1, 0.3), 2: _boru(2, 0.5)}
    with pytest.raises(SY.SayisalCakismaSorusu) as e:
        _uret(kayitlar, [])
    assert e.value.kalem == {"D": 323.9, "t": 7.9, "grade": "X52M", "sinif": None}
    ozel = SY.karar_yaz([], e.value, 0)
    assert len(ozel) == 1 and ozel[0]["kalem"]["sinif"] is None
    d = _uret(kayitlar, ozel)                                  # B kalemi için ikinci soru yok
    assert _sd(d, 0, "et").uygulanan[0] == _sd(d, 1, "et").uygulanan[0] == 0.3


def test_kaplama_cakismasi_sinif_basina_karar():
    kayitlar = {1: _kaplama(1, 8), 2: _kaplama(2, 10)}
    with pytest.raises(SY.SayisalCakismaSorusu) as e:
        _uret(kayitlar, [], "kp_kaplama")
    assert e.value.kalem["sinif"] == "A"
    ozel = SY.karar_yaz([], e.value, 0)
    with pytest.raises(SY.SayisalCakismaSorusu) as e2:
        _uret(kayitlar, ozel, "kp_kaplama")
    assert e2.value.kalem["sinif"] == "B"


def test_sinifli_boru_karari_anlamli_hata():
    """Karar (kp-k0): G ile K0 arasında geliştirme dalında yazılmış sınıflı boru kararı sessizce
    normalize edilmez (A ve B farklı değer taşıyabilir): anlamlı hata, temizleyip yeniden cevaplayın."""
    ozel = [{"kontrol": "et_kalinligi", "sutun": SAYISAL_SUTUN, "kriter": "et",
             "kalem": {"D": 323.9, "t": 7.9, "grade": "X52M", "sinif": "A"},
             "deger": {"eksi": 0.3, "birim": "mm"}, "kaynak": "siparis", "madde": None}]
    with pytest.raises(UygulamaHatasi, match="temizle"):
        _uret({}, ozel)


def test_soru_kapsami_metni():
    kayitlar = {1: _boru(1, 0.3), 2: _boru(2, 0.5)}
    with pytest.raises(SY.SayisalCakismaSorusu) as e:
        _uret(kayitlar, [])
    assert "sınıfından bağımsız" in SY.karar_kapsami(e.value)
    kayitlar = {1: _kaplama(1, 8), 2: _kaplama(2, 10)}
    with pytest.raises(SY.SayisalCakismaSorusu) as e:
        _uret(kayitlar, [], "kp_kaplama")
    assert "A kaplama sınıfı" in SY.karar_kapsami(e.value)


# ── şema 12 göçü (11→12 düzeltildi; yeni sürüm yok) ────────────────────────────────────────
def _karar(kriter, kontrol, deger):
    return {"kontrol": kontrol, "sutun": SAYISAL_SUTUN, "kriter": kriter,
            "kalem": {"D": 323.9, "t": 7.9, "grade": "X52M"}, "deger": deger,
            "kaynak": "siparis", "madde": None}


def test_goc_boru_sinifsiz_kaplama_siniflara():
    kalemler = [dataclasses.asdict(k) for k in AB]
    boru = _karar("et", "et_kalinligi", {"eksi": 0.3, "birim": "mm"})
    kap = _karar("k1_darbe", "kaplama_darbe", {"alt": 9.0, "birim": "J/mm"})
    yeni = sinif_gocu([boru, kap], kalemler)
    assert [(o["kriter"], o["kalem"]["sinif"]) for o in yeni] == [
        ("et", None), ("k1_darbe", "A"), ("k1_darbe", "B")]
    assert sinif_gocu(yeni, kalemler) == yeni                  # tekrar: değişiklik yok
    d = _uret({}, yeni)
    assert _sd(d, 0, "et").uygulanan[0] == _sd(d, 1, "et").uygulanan[0] == 0.3


def test_goc_bilinmeyen_kriter_dokunulmaz():
    bozuk = _karar("yok_boyle", "et_kalinligi", {"eksi": 0.3, "birim": "mm"})
    assert sinif_gocu([bozuk], [dataclasses.asdict(AB[0])]) == [bozuk]


def test_db_kayit_gocu_boru_sinifsiz_kaplama_siniflara():
    from app.database import _itp_kaydi_gocu
    veri = {"kalemler": [dataclasses.asdict(k) for k in AB],
            "siparis_ozel": [_karar("et", "et_kalinligi", {"eksi": 0.3, "birim": "mm"}),
                             _karar("k1_darbe", "kaplama_darbe", {"alt": 9.0, "birim": "J/mm"})]}
    yeni = _itp_kaydi_gocu(veri)
    assert [(o["kriter"], o["kalem"]["sinif"]) for o in yeni["siparis_ozel"]] == [
        ("et", None), ("k1_darbe", "A"), ("k1_darbe", "B")]
    assert _itp_kaydi_gocu(yeni) == yeni                       # tekrar: değişiklik yok


# ── arayüz: kapsam metni masaüstü penceresinde ve tablet sorusunda ────────────────────────────
def _boru_sorusu():
    with pytest.raises(SY.SayisalCakismaSorusu) as e:
        _uret({1: _boru(1, 0.3), 2: _boru(2, 0.5)}, [])
    return e.value


def test_masaustu_penceresi_kapsami_gosterir():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from app.sayisal_dialog import SayisalCakismaDialog
    QApplication.instance() or QApplication([])
    d = SayisalCakismaDialog(_boru_sorusu())
    assert "sınıfından bağımsız" in d.lbl_kapsam.text()


def test_tablet_sorusu_kapsami_gosterir():
    from app.itp import duzenleme as DZ
    s = DZ._sayisal_kur(_boru_sorusu(), "tr")
    assert "sınıfından bağımsız" in s.metin


def test_y4_masaustu_penceresi_cok_buyuk_kendi_degeri_reddeder():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from app.sayisal_dialog import SayisalCakismaDialog
    QApplication.instance() or QApplication([])
    d = SayisalCakismaDialog(_boru_sorusu())
    d.rad_kendi.setChecked(True)
    d.ed_eksi.setText("1" + "0" * 22)
    d._tamam()
    assert d.sonuc is None and "çok büyük" in d.lbl_hata.text()


def test_y4_sayi_siniri_tek_kaynak():
    from app.itp import hesap, sartname as S
    assert S._sayi_ya_da_bos(9.9e21) and S._sayi_ya_da_bos(-9.9e21)
    for x in (1e22, -1e22, 10 ** 22):
        with pytest.raises(S.SartnameHatasi, match="çok büyük"):
            S._sayi_ya_da_bos(x)
    assert hesap.YUVARLAMA_SINIRI == 1e22
