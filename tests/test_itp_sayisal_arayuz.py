# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Plan 5c-4c: sayısal madde arayüzünün Qt'siz yardımcıları (app/itp/sayisal_arayuz.py) ve
yürürlüğe almada aynı şartnamenin aralık çakışması denetimi (spec §3.2-5 / §4.1). Standart
değeri istemeyen testler: standart değerli olanlar test_itp_sayisal_arayuz_standart.py'de."""
import pytest

from app.itp import kriter_katalog as KK
from app.itp import sartname as S
from app.itp import sayisal as SY
from app.itp import sayisal_arayuz as SA


def madde(id_, **k):
    m = {"id": id_, "kontrol": "et_kalinligi", "grup": "", "kaynak": id_, "tur": "sayisal",
         "kriter": "et", "birim": "mm", "eksi": 0.1}
    m.update(k)
    return m


def kayit(*maddeler):
    return dict(S.kayit_kur("K", "Ş", "genel"), rev="1", maddeler=list(maddeler))


# ── alan etkinliği (kriter türüne göre) ──
@pytest.mark.parametrize("kriter, beklenen", [
    ("et", ("eksi", "arti")), ("p_test", ("alt",)), ("ovallik_govde", ("ust",)),
    ("k1_fbe_kalinlik", ("alt", "ust")), ("p_tavan", ("alt", "ust"))])
def test_deger_alanlari_turden_gelir(kriter, beklenen):
    assert SA.deger_alanlari(kriter) == beklenen


def test_her_kriterin_tur_adi_var():
    assert set(SA.TUR_ADI) == set(KK.TURLER)


# ── sayı gösterimi (§3.6) ──
def test_sayi_goster_dile_gore_ayrac():
    assert SA.sayi_goster(-1.6, "tr") == "-1,6" and SA.sayi_goster(-1.6, "en") == "-1.6"
    assert SA.sayi_goster(1234.5678, "tr") == "1234,5678"      # 4 basamağa kadar, binlik yok


def test_okunan_degerler_kullanici_yazimi_okunan():
    assert SA.sayi_oku_goster("1,5", "mm", "tr") == "= 1,5 mm"
    assert SA.sayi_oku_goster("1.5", "mm", "en") == "= 1.5 mm"
    assert SA.sayi_oku_goster("", "mm", "tr") == ""
    assert SA.sayi_oku_goster("1.500", "mm", "tr") == "= 1500 mm"          # V-5c4-25: nokta binlik
    assert SA.sayi_oku_goster("2,500", "mm", "tr") == "= 2,5 mm"
    assert SA.sayi_oku_goster("1,500", "mm", "en") == "= 1500 mm"


def test_okunan_deger_cok_buyuk_sayida_sartname_hatasi():
    """YENİ-ORTA-1: gösterim yuvarlaması 1e22'de ValueError veriyordu; tüm çağıranlar için normal hata."""
    with pytest.raises(S.SartnameHatasi, match="çok büyük"):
        SA.sayi_oku_goster("1" + "0" * 22, "mm", "tr")


def test_okunan_deger_belirsiz_yazimda_hata_verir():
    with pytest.raises(S.SartnameHatasi, match="okunamadı"):
        SA.sayi_oku_goster("1.5", "mm", "tr")
    with pytest.raises(S.SartnameHatasi, match="okunamadı"):
        SA.sayi_oku_goster("abc", "mm", "tr")


# ── siparişe "kendi değerim" cevabı ──
class _Soru:
    def __init__(self, kriter="et", kontrol="et_kalinligi"):
        self.kontrol, self.kriter, self.no = kontrol, kriter, 2
        self.kalem = {"D": 219.1, "t": 8.0, "grade": "X65M", "sinif": None}
        self.adaylar = ({"madde": [1, "a"]}, {"madde": [2, "b"]})


def test_kendi_degerim_siparis_ozel_a_yazilir_ve_eskisi_atilir():
    soru = _Soru()
    ilk = SY.karar_yaz([], soru, 1)
    liste = SA.ozel_deger_yaz(ilk, soru, {"eksi": 0.05, "birim": "mm"})
    assert len(liste) == 1
    assert liste[0] == {"kontrol": "et_kalinligi", "sutun": "sayisal", "kriter": "et",
                        "kalem": {"D": 219.1, "t": 8.0, "grade": "X65M", "sinif": None},
                        "deger": {"eksi": 0.05, "birim": "mm"}, "kaynak": "siparis", "madde": None}


def test_kendi_degerim_gecersizse_anlasilir_hata():
    with pytest.raises(S.SartnameHatasi, match="birim"):
        SA.ozel_deger_yaz([], _Soru(), {"eksi": 0.05, "birim": "inç"})
    with pytest.raises(S.SartnameHatasi, match="eksi"):
        SA.ozel_deger_yaz([], _Soru(), {"birim": "mm"})


def test_kendi_degerim_birimi_kanonik_yazilir():
    liste = SA.ozel_deger_yaz([], _Soru("k2_tuz", "kaplama_cozunur_tuz"),
                              {"ust": 2.0, "birim": "mg/m2"})
    assert liste[0]["deger"]["birim"] == "mg/m²"


# ── aynı şartnamede aralık çakışması (yürürlüğe al) ──
def test_cakisma_iki_madde_aralik_yok_cakisir():
    with pytest.raises(S.SartnameHatasi, match="çakış"):
        S.tutarlilik_kontrol(dict(kayit(madde("a"), madde("b", eksi=0.2)), durum=S.YURURLUKTE),
                             katalog=True)


def test_cakisma_ortak_uc_iki_tarafta_dahilse_cakisir():
    v = kayit(madde("a", et_aralik=[0.5, 10.0]), madde("b", et_aralik=[10.0, 20.0], eksi=0.2))
    with pytest.raises(S.SartnameHatasi, match="çakış"):
        S.tutarlilik_kontrol(dict(v, durum=S.YURURLUKTE), katalog=True)
    ayrik = kayit(madde("a", et_aralik=[0.5, 9.0]), madde("b", et_aralik=[10.0, 20.0], eksi=0.2))
    S.tutarlilik_kontrol(dict(ayrik, durum=S.YURURLUKTE), katalog=True)


def test_cakisma_dahil_bayragi_ucu_ayirir():
    v = kayit(madde("a", et_aralik=[0.5, 10.0], et_dahil=[True, False]),
              madde("b", et_aralik=[10.0, 20.0], eksi=0.2))
    S.tutarlilik_kontrol(dict(v, durum=S.YURURLUKTE), katalog=True)


def test_cakisma_acik_uc_ve_kalite():
    v = kayit(madde("a", et_aralik=[None, 10.0], et_dahil=[True, False]),
              madde("b", et_aralik=[10.0, None], eksi=0.2))
    S.tutarlilik_kontrol(dict(v, durum=S.YURURLUKTE), katalog=True)
    kalite = kayit(madde("a", kalite=["X60M"]), madde("b", kalite=["x70m"], eksi=0.2))
    S.tutarlilik_kontrol(dict(kalite, durum=S.YURURLUKTE), katalog=True)
    ayni = kayit(madde("a", kalite=["X60M"]), madde("b", kalite=["x60m", "X70M"], eksi=0.2))
    with pytest.raises(S.SartnameHatasi, match="çakış"):
        S.tutarlilik_kontrol(dict(ayni, durum=S.YURURLUKTE), katalog=True)


def test_cakisma_farkli_kriter_ya_da_katalog_disi_denetlenmez():
    v = kayit(madde("a"), madde("b", kriter="ovallik_govde", kontrol="ovalite", ust=1.0,
                                eksi=None))
    S.tutarlilik_kontrol(dict(v, durum=S.YURURLUKTE), katalog=True)
    # katalog=False (taslak, kilitli kaydın gerekçeyle düzeltmesi): denetlenmez
    S.tutarlilik_kontrol(dict(kayit(madde("a"), madde("b", eksi=0.2)), durum=S.YURURLUKTE))
