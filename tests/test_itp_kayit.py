# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""app/itp/kayit.py: ITP/KP sipariş kaydı kuralları (Plan 5a, K12/K15)."""
import dataclasses
import importlib.util
import json
from pathlib import Path

import pytest

from app import kimlik as K
from app.itp import goruntu
from app.itp import kayit as R

FIRMA = "ÖRNEK FİRMA"   # kurgusal firma adı (2026-11-02)

_YOL = Path(__file__).resolve().parent.parent / "tools" / "ornek_cikti.py"
_spec = importlib.util.spec_from_file_location("ornek_cikti", _YOL)
O = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(O)


def taslak(no="QP-1", rev="0"):
    b = dataclasses.replace(O.KURUM_AS_BASLIK, dokuman_no=no, rev=rev)
    return R.kayit_kur("kp_ciplak", b, O.KURUM_AS)


def test_kayit_kur_taslak_ve_alanlar():
    v = taslak()
    assert (v["no"], v["rev"], v["durum"], v["rev_sira"]) == ("QP-1", "0", R.TASLAK, 0)
    assert v["siparis_ozel"] == [] and v["son_aktarim"] is None and v["goruntu"] is None
    assert v["onay"] is None and v["onek_duzelt"] is False
    json.dumps(v, allow_nan=False)                       # veritabanına yazılabilir
    sablon, baslik, kalemler, onek = R.girdiler(v)
    assert (sablon, baslik, kalemler, onek) == ("kp_ciplak", dataclasses.replace(
        O.KURUM_AS_BASLIK, dokuman_no="QP-1", rev="0"), tuple(O.KURUM_AS), False)


def test_dokuman_no_zorunlu():
    with pytest.raises(R.KayitHatasi, match="Doküman No"):
        R.kaydet_kontrol([], taslak(no="  "))


def test_no_rev_benzersiz_turkce_harf_katlamali():
    var = taslak(no="KP-ÖRNEK-1")
    with pytest.raises(R.KayitHatasi, match="zaten var"):
        R.kaydet_kontrol([var], taslak(no="kp-örnek-1"))
    R.kaydet_kontrol([var], taslak(no="KP-ÖRNEK-2"))            # farklı no serbest
    R.kaydet_kontrol([var], var, haric=0)                        # kendisi sayılmaz


def test_kilitli_kayit_kaydedilemez_ve_girdisi_degismez():
    v = R.onayla(taslak(), "05.11.2026", "", "ali", firma=FIRMA)
    with pytest.raises(R.KayitHatasi, match="kilitli"):
        R.kaydet_kontrol([], v)
    with pytest.raises(R.KayitHatasi, match="kilitli"):
        R.girdileri_guncelle(v, *R.girdiler(v))


def test_kaydetme_ve_aktarim_kilitlemez():
    v = taslak()
    d = R.dokuman_uret(v, firma=FIRMA)
    v2 = R.aktarim_kaydi(v, d)
    assert v2["durum"] == R.TASLAK and goruntu.oku(v2["son_aktarim"]) == d
    v3 = R.girdileri_guncelle(v2, "kp_kaplama", R.girdiler(v2)[1], O.KURUM_AS_KAPLAMA, False)
    assert v3["durum"] == R.TASLAK and v3["son_aktarim"] == v2["son_aktarim"]


def test_onay_kilitler_goruntu_son_aktarim():
    v = taslak()
    d_gonderilen = R.dokuman_uret(v, firma=FIRMA)
    v = R.aktarim_kaydi(v, d_gonderilen)
    # aktarımdan sonra düzeltme: kilitli görüntü yine müşteriye giden (son aktarım)
    v = R.girdileri_guncelle(v, "kp_kaplama", R.girdiler(v)[1], O.KURUM_AS_KAPLAMA, False)
    o = R.onayla(v, "05.11.2026", "yazı 123", "ali", firma=FIRMA)
    assert o["durum"] == R.ONAYLI and R.kilitli(o)
    assert o["onay"] == {"tarih": "05.11.2026", "not": "yazı 123", "kaydeden": "ali"}
    assert R.dokuman_uret(o, firma=FIRMA) == d_gonderilen


def test_aktarimsiz_onay_goruntuyu_o_an_uretir():
    v = taslak()
    o = R.onayla(v, "05.11.2026", "", "ali", firma=FIRMA)
    assert R.dokuman_uret(o, firma=FIRMA) == R.dokuman_uret(v, firma=FIRMA)


def test_onay_tarihi_gecerli_olmali():
    with pytest.raises(R.KayitHatasi, match="tarih"):
        R.onayla(taslak(), "2026-13-45", "", "ali", firma=FIRMA)
    with pytest.raises(R.KayitHatasi, match="taslak"):
        R.onayla(R.onayla(taslak(), "05.11.2026", "", "ali", firma=FIRMA), "06.11.2026", "", "ali", firma=FIRMA)


def test_yeni_rev_taslaktan_revize_ve_artirim():
    v = taslak(rev="00")
    eski, yeni = R.yeni_rev([v], v, firma=FIRMA)
    assert eski["durum"] == R.REVIZE and eski["goruntu"] is not None
    assert (yeni["rev"], yeni["baslik"]["rev"], yeni["rev_sira"], yeni["durum"]) == \
           ("01", "01", 1, R.TASLAK)
    assert yeni["son_aktarim"] is None and yeni["onay"] is None and yeni["goruntu"] is None


def test_yeni_rev_onayli_kaynak_oldugu_gibi_kalir():
    o = R.onayla(taslak(), "05.11.2026", "", "ali", firma=FIRMA)
    eski, yeni = R.yeni_rev([o], o, firma=FIRMA)
    assert eski is None and yeni["rev"] == "1"


def test_yeni_rev_yalniz_en_yuksek_revizyondan():
    v = taslak()
    eski, yeni = R.yeni_rev([v], v, firma=FIRMA)
    with pytest.raises(R.KayitHatasi, match="en son revizyon"):
        R.yeni_rev([eski, yeni], eski, firma=FIRMA)
    assert R.en_yuksek_mi([eski, yeni], yeni) and not R.en_yuksek_mi([eski, yeni], eski)


def test_sayisal_olmayan_rev_sorulur():
    v = taslak(rev="A")
    with pytest.raises(R.KayitHatasi, match="sayısal değil"):
        R.yeni_rev([v], v, firma=FIRMA)
    _, yeni = R.yeni_rev([v], v, yeni_rev="B", firma=FIRMA)
    assert yeni["rev"] == "B"
    with pytest.raises(R.KayitHatasi, match="zaten var"):
        R.yeni_rev([v], v, yeni_rev="a", firma=FIRMA)                  # aynı no + rev (harf katlamalı)


def test_kopyala_yeni_no_rev0_taslak():
    o = R.onayla(taslak(rev="3"), "05.11.2026", "", "ali", firma=FIRMA)
    k = R.kopyala([o], o, "QP-2")
    assert (k["no"], k["rev"], k["rev_sira"], k["durum"]) == ("QP-2", "0", 0, R.TASLAK)
    assert k["baslik"]["dokuman_no"] == "QP-2" and k["kalemler"] == o["kalemler"]
    assert k["goruntu"] is None and k["son_aktarim"] is None and k["onay"] is None
    with pytest.raises(R.KayitHatasi, match="zaten var"):
        R.kopyala([o], o, "qp-1")              # aynı no (harf katlamalı): ikinci zincir yok
    with pytest.raises(R.KayitHatasi, match="Doküman No"):
        R.kopyala([o], o, " ")


@pytest.mark.parametrize("rol, durum, gerekce, izin", [
    (K.DUZENLEYICI, "taslak", "", True),
    (K.OKUYUCU, "taslak", "", False),
    (K.DUZENLEYICI, "onayli", "x", False),
    (K.YONETICI, "onayli", "", False),          # gerekçe zorunlu
    (K.YONETICI, "revize", "yanlış sipariş", True),
    (None, "onayli", "sistem", True),           # kullanıcısız (araç/test) = yönetici
])
def test_silme_yetkisi(rol, durum, gerekce, izin):
    v = dict(taslak(), durum=durum)
    if izin:
        R.sil_kontrol(v, rol, gerekce)
    else:
        with pytest.raises(R.KayitHatasi):
            R.sil_kontrol(v, rol, gerekce)


def test_durum_metni():
    v = taslak()
    assert R.durum_metni(v) == "Taslak"
    assert R.durum_metni(R.onayla(v, "05.11.2026", "", "a", firma=FIRMA)) == "🔒 Onaylı (05.11.2026)"
    assert R.durum_metni(R.yeni_rev([v], v, firma=FIRMA)[0]) == "🔒 Revize edildi"


# ── doğrulama ajanı bulguları (2026-11-01) ───────────────────────────
def test_en_yuksek_revize_ise_yeni_rev_acilir():
    """Rev.1 taslağı silinince Rev.0 (revize) en yüksek kalır: numara sıkışmamalı."""
    v = taslak()
    eski, _ = R.yeni_rev([v], v, firma=FIRMA)
    tekrar_eski, yeni = R.yeni_rev([eski], eski, firma=FIRMA)
    assert tekrar_eski is None and yeni["rev"] == "1" and yeni["rev_sira"] == 1


def test_var_olan_dokuman_no_yeni_kayitla_kullanilamaz():
    """Aynı no ile ayrı kayıt rev_sira zincirini bozar: yeni revizyon «Yeni rev» ile açılır."""
    var = taslak(no="QP-1", rev="0")
    with pytest.raises(R.KayitHatasi, match="Yeni rev"):
        R.kaydet_kontrol([var], taslak(no="qp-1", rev="5"))
    diger = taslak(no="QP-2")
    with pytest.raises(R.KayitHatasi, match="Yeni rev"):
        R.kaydet_kontrol([var, diger], dict(diger, no="QP-1", rev="7"), haric=1)
    R.kaydet_kontrol([var], dict(var, rev="00"), haric=0)       # kendi rev metnini düzeltebilir


@pytest.mark.parametrize("goruntu_degeri", [None, {"__sozluk": {}}, {"__tur": "Satir", "no": "1"}])
def test_kilitli_kaydin_bozuk_goruntusu_anlasilir_hata(goruntu_degeri):
    """Denetim BULGU-01/02: görüntü yoksa ya da Dokuman değilse Excel'de çökme yerine hata."""
    v = dict(taslak(), durum=R.ONAYLI, goruntu=goruntu_degeri)
    with pytest.raises(goruntu.GoruntuHatasi):
        R.dokuman_uret(v, firma=FIRMA)


def test_tutarlilik_kontrolu():
    v = R.onayla(taslak(), "05.11.2026", "", "ali", firma=FIRMA)
    R.tutarlilik_kontrol(v)                     # akıştan gelen kilitli kayıt geçer
    R.tutarlilik_kontrol(taslak())
    for bozuk in (dict(v, goruntu=None), dict(v, onay=None), dict(taslak(), durum="x"),
                  dict(taslak(), durum=R.REVIZE)):
        with pytest.raises(R.KayitHatasi):
            R.tutarlilik_kontrol(bozuk)


@pytest.mark.parametrize("bozuk", [None, [], "abc", {"durum": "taslak"},
                                   {k: v for k, v in taslak().items() if k != "rev"}])
def test_tutarlilik_eksik_alan_ve_sozluk_olmayan(bozuk):
    """Doğrulama notu: eksik alanlı ya da sözlük olmayan kayıt da KayitHatasi (5d: tablet girdisi)."""
    with pytest.raises(R.KayitHatasi):
        R.tutarlilik_kontrol(bozuk)


# ── Plan 5c-1: şartname seçimi ──
from app.itp import sartname as _S5  # noqa: E402
from app.itp.uygula import UygulamaHatasi as _UH5  # noqa: E402


def _sartname5():
    satir = {a: {"tr": "", "en": ""} for a in _S5.SATIR_ALANLARI}
    satir["karakteristik"] = {"tr": "Kar", "en": "Char"}
    satir["kabul"] = {"tr": "Şartname şartı", "en": "Spec requirement"}
    v = dict(_S5.kayit_kur("KURUM", "Şartname", "genel"), rev="1", durum=_S5.YURURLUKTE,
             maddeler=[{"id": "m1", "kontrol": "et_kalinligi", "grup": "", "kaynak": "5",
                        "tur": "ek_satir", "satir": satir, "yeni_bolum": None}])
    _S5.tutarlilik_kontrol(v)
    return v


def test_5c1_kayit_kur_secim_bos_ve_eski_kayit_gecerli():
    v = taslak()
    assert v["sartnameler"] == []
    eski = {a: x for a, x in v.items() if a != "sartnameler"}
    R.tutarlilik_kontrol(eski)
    assert R.dokuman_uret(eski, FIRMA) == R.dokuman_uret(v, FIRMA)


@pytest.mark.parametrize("bozuk", [
    {"sartnameler": "x"},
    {"sartnameler": [{"id": "1", "gruplar": []}]},
    {"sartnameler": [{"id": 1}]},
    {"sartnameler": [{"id": True, "gruplar": []}]},
    {"siparis_ozel": [{"kontrol": "yok"}]},
    {"siparis_ozel": [{"kontrol": "et_kalinligi", "sutun": "kabul", "metin": {"tr": "x"},
                       "kaynak": "siparis", "madde": None}]},
    {"siparis_ozel": [{"kontrol": "et_kalinligi", "sutun": "gerekce",
                       "metin": {"tr": "x", "en": "x"}, "kaynak": "siparis", "madde": None}]},
    {"siparis_ozel": [{"kontrol": "et_kalinligi", "sutun": "kabul",
                       "metin": {"tr": "x", "en": "x"}, "kaynak": "siparis", "madde": [1]}]},
    {"siparis_ozel": [{"kontrol": "et_kalinligi", "sutun": "kabul", "metin": {"tr": "x", "en": "x"},
                       "kaynak": "siparis", "madde": None, "tasinan": ["yok"]}]},
    {"siparis_ozel": [{"kontrol": "et_kalinligi", "sutun": "kabul", "metin": {"tr": "x", "en": "x"},
                       "kaynak": "siparis", "madde": None, "tasinan": "bobin_kabul"}]},
    {"siparis_ozel": [{"kontrol": "et_kalinligi", "sutun": "gerekce", "metin": {"tr": "", "en": "y"},
                       "kaynak": "siparis", "madde": [7, "m1"], "tasinan": ["bobin_kabul"]}]},
])
def test_5c1_tutarsiz_secim_reddedilir(bozuk):
    with pytest.raises(R.KayitHatasi):
        R.tutarlilik_kontrol(dict(taslak(), **bozuk))


def test_5c1_gecerli_siparis_ozel():
    R.tutarlilik_kontrol(dict(taslak(), siparis_ozel=[
        {"kontrol": "et_kalinligi", "sutun": "kabul", "metin": {"tr": "x", "en": "x"},
         "kaynak": "siparis", "madde": None},
        {"kontrol": "et_kalinligi", "sutun": "gerekce", "metin": {"tr": "", "en": "y"},
         "kaynak": "siparis", "madde": [7, "m1"]},
        {"kontrol": "et_kalinligi", "sutun": "frekans", "metin": {"tr": "x", "en": ""},
         "kaynak": "siparis", "madde": None, "tasinan": ["bobin_kabul"]}]))


def test_5c1_dokuman_uret_secimi_uygular():
    v = dict(taslak(), sartnameler=[{"id": 7, "gruplar": []}])
    R.tutarlilik_kontrol(v)
    d = R.dokuman_uret(v, FIRMA, {7: _sartname5()})
    assert d.sartnameler[-1].metin == "Şartname, Rev. 1"
    with pytest.raises(_UH5):
        R.dokuman_uret(v, FIRMA)


def test_5c1_girdileri_guncelle_secimi_korur():
    v = dict(taslak(), sartnameler=[{"id": 7, "gruplar": []}])
    sablon, baslik, kalemler, onek = R.girdiler(v)
    assert R.girdileri_guncelle(v, sablon, baslik, kalemler, onek)["sartnameler"] == \
        [{"id": 7, "gruplar": []}]


# ── doğrulama ORTA-3: onay / yeni rev şartname kayıtlarını alır ──
def test_5c1_onay_ve_yeni_rev_sartname_kayitlariyla():
    v = dict(taslak(), sartnameler=[{"id": 7, "gruplar": []}])
    kayitlar = {7: _sartname5()}
    onayli = R.onayla(v, "06.11.2026", "", "QE", FIRMA, kayitlar)
    d = goruntu.oku(onayli["goruntu"])
    assert d.sartnameler[-1].metin == "Şartname, Rev. 1"
    eski, yeni = R.yeni_rev([v], v, firma=FIRMA, sartname_kayitlari=kayitlar)
    assert goruntu.oku(eski["goruntu"]).sartnameler[-1].metin == "Şartname, Rev. 1"


def test_5c1_kayitlar_verilmezse_anlasilir_hata():
    v = dict(taslak(), sartnameler=[{"id": 7, "gruplar": []}])
    with pytest.raises(_UH5, match="verilmedi"):
        R.onayla(v, "06.11.2026", "", "QE", FIRMA)


# ── Plan 5c-2: kayıt parametreleri ──
_OZ = [{"kontrol": "et_kalinligi", "sutun": "kabul", "metin": {"tr": "x", "en": ""},
        "kaynak": "siparis", "madde": None}]


def test_5c2_kayit_kur_secim_ve_ozel():
    sablon, baslik, kalemler, onek = R.girdiler(taslak())
    v = R.kayit_kur(sablon, baslik, kalemler, onek, sartnameler=[{"id": 3, "gruplar": []}],
                    siparis_ozel=_OZ)
    assert v["sartnameler"] == [{"id": 3, "gruplar": []}] and v["siparis_ozel"] == _OZ
    R.tutarlilik_kontrol(v)


def test_5c2_girdileri_guncelle_none_eskisini_korur_deger_degistirir():
    v = dict(taslak(), sartnameler=[{"id": 3, "gruplar": []}], siparis_ozel=_OZ)
    g = R.girdiler(v)
    ayni = R.girdileri_guncelle(v, *g)
    assert ayni["sartnameler"] == v["sartnameler"] and ayni["siparis_ozel"] == _OZ
    yeni = R.girdileri_guncelle(v, *g, sartnameler=[], siparis_ozel=[])
    assert yeni["sartnameler"] == [] and yeni["siparis_ozel"] == []


# ── Plan 5c-3: satır hedefi biçimi ──
@pytest.mark.parametrize("ek, gecerli", [
    ({"satir": "Et kalınlığı", "sira": 0}, True),
    ({"satir": "Et kalınlığı", "sira": -1}, False),
    ({"satir": 3, "sira": 0}, False),
    ({"satir": "Et kalınlığı"}, False),
])
def test_5c3_hedef_bicimi(ek, gecerli):
    o = dict(_OZ[0], **ek)
    v = dict(taslak(), siparis_ozel=[o])
    if gecerli:
        R.tutarlilik_kontrol(v)
    else:
        with pytest.raises(R.KayitHatasi):
            R.tutarlilik_kontrol(v)


def test_5c3_ceviri_cevabinda_hedef_olamaz():
    o = dict(_OZ[0], madde=[1, "m1"], satir="Et kalınlığı", sira=0)
    with pytest.raises(R.KayitHatasi):
        R.tutarlilik_kontrol(dict(taslak(), siparis_ozel=[o]))


# ── aktarımdan sonra değişen kayıt (2026-11-10): onayda uyarı için ──
def test_aktarimdan_sonra_degisti():
    v = taslak()
    assert not R.aktarimdan_sonra_degisti(v, FIRMA)              # hiç aktarılmamış: kıyas yok
    v = R.aktarim_kaydi(v, R.dokuman_uret(v, firma=FIRMA))
    assert not R.aktarimdan_sonra_degisti(v, FIRMA)              # aktarılan = kayıtlı hal
    v = R.girdileri_guncelle(v, "kp_kaplama", R.girdiler(v)[1], O.KURUM_AS_KAPLAMA, False)
    assert R.aktarimdan_sonra_degisti(v, FIRMA)


def test_aktarimdan_sonra_degisti_dokuman_uretilemezse_degisti_sayilir():
    v = taslak()
    v = R.aktarim_kaydi(v, R.dokuman_uret(v, firma=FIRMA))
    v = dict(v, sartnameler=[{"id": 99, "gruplar": []}])         # seçili şartname silinmiş
    assert R.aktarimdan_sonra_degisti(v, FIRMA, {})


def test_aktarimdan_sonra_degisti_arayuz_dilinden_etkilenmez(monkeypatch):
    # doğrulama ajanı ORTA-1 (2026-11-11): notlar ve izler önizlemeye özgüdür, arayüz diline göre
    # yazılır; Excel'e girmez. TR kullanıcı aktarıp EN kullanıcı onaylayınca yanlış uyarı çıkıyordu.
    from app import dil
    from app.itp import sartname as S
    satir = {a: {"tr": "", "en": ""} for a in S.SATIR_ALANLARI}
    satir["karakteristik"] = {"tr": "Kar", "en": "Char"}
    satir["kabul"] = {"tr": "Ek şart", "en": "Extra"}
    sart = dict(S.kayit_kur("KURUM", "Test Şartnamesi"), rev="1", durum=S.YURURLUKTE, maddeler=[
        {"id": "m1", "kontrol": "dis_cap", "grup": "", "kaynak": "5.2", "tur": "ek_satir",
         "satir": satir, "yeni_bolum": None, "etki": "yerine"},
        {"id": "m2", "kontrol": "kaplama_hat_girisi", "grup": "", "kaynak": "7", "tur": "ek_satir",
         "satir": satir, "yeni_bolum": None}])
    kayitlar = {1: sart}
    v = dict(taslak(), sartnameler=[{"id": 1, "gruplar": []}])
    d = R.dokuman_uret(v, FIRMA, kayitlar)
    assert d.notlar and any(iz.standart for b in d.bolumler for s in b.satirlar for iz in s.izler)
    v = R.aktarim_kaydi(v, d)
    onceki = dil.etkin()
    dil.ayarla("en")
    try:
        assert R.dokuman_uret(v, FIRMA, kayitlar) != d          # önizleme metinleri dile bağlı
        assert not R.aktarimdan_sonra_degisti(v, FIRMA, kayitlar)
    finally:
        dil.ayarla(onceki)


def test_aktarimdan_sonra_degisti_program_hatasini_gizlemez(monkeypatch):
    # doğrulama ajanı DÜŞÜK-5: yalnız beklenen "üretilemedi" hataları "değişti" sayılır
    v = taslak()
    v = R.aktarim_kaydi(v, R.dokuman_uret(v, firma=FIRMA))

    def bozuk(*a, **k):
        raise AttributeError("program hatası")
    monkeypatch.setattr(R, "dokuman_uret", bozuk)
    with pytest.raises(AttributeError):
        R.aktarimdan_sonra_degisti(v, FIRMA)


# ── V-K-1: test basıncı yazımı (KURUM_AŞ iki ondalık, diğerleri tam sayı bar) ──
def _basinclar(d):
    for b in d.bolumler:
        for s in b.satirlar:
            for p in s.kabul:
                if getattr(p, "basliklar", ()) and p.basliklar[-1] == "P (bar)":
                    return [r[-1] for r in p.satirlar]
    raise AssertionError("test basıncı tablosu yok")


def _sartname_kurum(kurum):
    return dict(_sartname5(), kurum=kurum)


def test_vk1_varsayilan_tam_sayi_bar():
    d = R.dokuman_uret(taslak(), FIRMA)
    assert all("," not in p.split(" ")[0] and "." not in p.split(" ")[0] for p in _basinclar(d))


def test_vk1_kurum_as_sartnameli_taslak_iki_ondalik():
    v = dict(taslak(), sartnameler=[{"id": 7, "gruplar": []}])
    d = R.dokuman_uret(v, FIRMA, {7: _sartname_kurum("KURUM_AŞ")})
    assert any("," in p.split(" ")[0] for p in _basinclar(d))


def test_vk1_diger_kurum_tam_sayi():
    v = dict(taslak(), sartnameler=[{"id": 7, "gruplar": []}])
    d = R.dokuman_uret(v, FIRMA, {7: _sartname_kurum("KURUM_B")})
    assert all("," not in p.split(" ")[0] for p in _basinclar(d))


def test_vk1_musterisi_kurum_as_sartnamesiz_taslak_iki_ondalik():
    v = taslak()
    v["baslik"] = dict(v["baslik"], musteri="kurum_as")
    d = R.dokuman_uret(v, FIRMA)
    assert any("," in p.split(" ")[0] for p in _basinclar(d))


def test_vk1_kilitli_kayit_eski_metinle_kalir():
    v = dict(taslak(), sartnameler=[{"id": 7, "gruplar": []}])
    kilitli = R.onayla(v, "05.11.2026", "", "ali", firma=FIRMA,
                       sartname_kayitlari={7: _sartname_kurum("KURUM_B")})
    onceki = _basinclar(R.dokuman_uret(kilitli, FIRMA))
    assert all("," not in p.split(" ")[0] for p in onceki)
    # şartname kurumu sonradan KURUM_AŞ olsa da görüntü değişmez
    assert onceki == _basinclar(R.dokuman_uret(kilitli, FIRMA, {7: _sartname_kurum("KURUM_AŞ")}))


# ── V-K-2b: mandrel sorusu cevabı (siparis_ozel) ──
def _mandrel_ozel(karar="anlasma", deger=None, D=114.3, t=8.0, grade="X65M"):
    return {"kontrol": "kilavuzlu_bukme", "sutun": "mandrel", "kaynak": "siparis", "madde": None,
            "kalem": {"D": D, "t": t, "grade": grade}, "karar": karar, "deger": deger}


def _supheli_taslak(**kw):
    v = taslak()
    kalem = dataclasses.replace(O.KURUM_AS[0], D=114.3, t=8.0)
    return R.kayit_kur("kp_ciplak", dataclasses.replace(O.KURUM_AS_BASLIK, dokuman_no="QP-9"),
                       [kalem], **kw)


def _mandrel_agb(d):
    for b in d.bolumler:
        for s in b.satirlar:
            for p in s.kabul:
                if getattr(p, "basliklar", ()) and p.basliklar[0] in ("Kalem", "Item")                         and "Agb" in p.basliklar[4]:
                    return p.satirlar[0][4]
    raise AssertionError("mandrel tablosu yok")


@pytest.mark.parametrize("ozel", [
    _mandrel_ozel("anlasma"), _mandrel_ozel("hesap"), _mandrel_ozel("deger", 100),
    _mandrel_ozel("deger", 100, D=219, t=6),
])
def test_vk2b_gecerli_mandrel_karari(ozel):
    R.tutarlilik_kontrol(dict(taslak(), siparis_ozel=[ozel]))


@pytest.mark.parametrize("ozel", [
    _mandrel_ozel("belki"), _mandrel_ozel("deger", None), _mandrel_ozel("deger", 0),
    _mandrel_ozel("deger", -5), _mandrel_ozel("deger", 10.5), _mandrel_ozel("deger", True),
    _mandrel_ozel("anlasma", 100), _mandrel_ozel("hesap", 100),
    dict(_mandrel_ozel(), kalem={"D": 114.3, "t": 6.0}),
    dict(_mandrel_ozel(), kalem={"D": "114", "t": 6.0, "grade": "X65M"}),
    dict(_mandrel_ozel(), kalem={"D": 114.3, "t": 6.0, "grade": 5}),
    dict(_mandrel_ozel(), kalem="x"),
    dict(_mandrel_ozel(), kaynak="sartname"),
    dict(_mandrel_ozel(), madde=[1, "m"]),
    dict(_mandrel_ozel(), kontrol="yok"),
    dict(_mandrel_ozel(), kontrol="ebat"),   # geçerli kontrol ama kilavuzlu_bukme değil
    _mandrel_ozel(D=0), _mandrel_ozel(D=-114.3), _mandrel_ozel(t=0), _mandrel_ozel(t=-6),
    _mandrel_ozel(D=float("nan")), _mandrel_ozel(D=float("inf")),
    _mandrel_ozel(t=float("nan")), _mandrel_ozel(t=float("inf")),
    _mandrel_ozel(D=True), _mandrel_ozel(t=True), _mandrel_ozel(grade=""),
    {k: v for k, v in _mandrel_ozel().items() if k != "karar"},
])
def test_vk2b_bozuk_mandrel_karari_reddedilir(ozel):
    with pytest.raises(R.KayitHatasi):
        R.tutarlilik_kontrol(dict(taslak(), siparis_ozel=[ozel]))


def test_vk2b_dokuman_uret_cevapsizda_uygulama_hatasi():
    with pytest.raises(R.UygulamaHatasi, match="mandrel"):
        R.dokuman_uret(_supheli_taslak(), FIRMA)


def test_vk2b_dokuman_uret_cevapli_belge():
    v = _supheli_taslak(siparis_ozel=[_mandrel_ozel("anlasma")])
    d = R.dokuman_uret(v, FIRMA)
    assert _mandrel_agb(d) == "anlaşmaya bağlı"
    assert any(n.tur == "uyari" and "114,3" in n.metin for n in d.notlar)
    assert _mandrel_agb(R.dokuman_uret(_supheli_taslak(siparis_ozel=[_mandrel_ozel("deger", 100)]),
                                       FIRMA)) == "100"


def test_vk2b_mandrel_karari_uygula_dalini_bozmaz():
    # hücre kararı sayılmaz: "metin" yok, "karşılığı yok" notu üretmez
    v = _supheli_taslak(siparis_ozel=[_mandrel_ozel("hesap")])
    d = R.dokuman_uret(v, FIRMA)
    assert not any("karşılığı" in n.metin or "yok" == n.tur for n in d.notlar)


def test_vk2b_kopya_ve_yeni_rev_cevabi_tasir():
    v = _supheli_taslak(siparis_ozel=[_mandrel_ozel("anlasma")])
    k = R.kopyala([v], v, "QP-10")
    assert k["siparis_ozel"] == v["siparis_ozel"]
    R.dokuman_uret(k, FIRMA)
    kilitli = R.onayla(v, "05.11.2026", "", "ali", firma=FIRMA)
    __, y = R.yeni_rev([kilitli], kilitli, firma=FIRMA)
    assert y["siparis_ozel"] == v["siparis_ozel"]
    R.dokuman_uret(y, FIRMA)


# ── Müşteri listesi (2026-11-17): musteri_id + ad kopyası ───────────────────────────────
MUSTERI_AD = O.KURUM_AS_BASLIK.musteri


def musterili(no="QP-1", kid=7, **k):
    b = dataclasses.replace(O.KURUM_AS_BASLIK, dokuman_no=no, rev="0")
    return R.kayit_kur("kp_ciplak", b, O.KURUM_AS, musteri_id=kid, **k)


def kartlar(ad=MUSTERI_AD, durum="aktif", kid=7):
    return {kid: {"ad": ad, "durum": durum}}


def test_musteri_id_kayit_kur_ve_girdileri_guncelle():
    assert "musteri_id" not in taslak()                     # eski kayıt biçimi: alan yok
    v = musterili(kid=7)
    assert v["musteri_id"] == 7
    R.tutarlilik_kontrol(v)
    sablon, baslik, kalemler, onek = R.girdiler(v)
    assert R.girdileri_guncelle(v, sablon, baslik, kalemler, onek)["musteri_id"] == 7   # None: korunur
    assert R.girdileri_guncelle(v, sablon, baslik, kalemler, onek, musteri_id=9)["musteri_id"] == 9
    assert "musteri_id" not in R.girdileri_guncelle(taslak(), sablon, baslik, kalemler, onek)


@pytest.mark.parametrize("deger", ["7", 7.0, True, [7]])
def test_tutarlilik_musteri_id_tam_sayi_olmali(deger):
    with pytest.raises(R.KayitHatasi, match="Müşteri"):
        R.tutarlilik_kontrol(dict(musterili(), musteri_id=deger))


def test_tutarlilik_musteri_id_yok_ya_da_none_serbest():
    R.tutarlilik_kontrol(taslak())
    R.tutarlilik_kontrol(dict(taslak(), musteri_id=None))


def test_musteri_kontrol_dallari():
    R.musteri_kontrol(musterili(), kartlar())
    with pytest.raises(R.KayitHatasi, match="Müşteri seçilmedi"):
        R.musteri_kontrol(taslak(), kartlar())
    with pytest.raises(R.KayitHatasi, match="Müşteri seçilmedi"):
        R.musteri_kontrol(dict(taslak(), musteri_id=None), kartlar())
    with pytest.raises(R.KayitHatasi, match="listede yok"):
        R.musteri_kontrol(musterili(kid=8), kartlar())
    with pytest.raises(R.KayitHatasi, match="uyuşmuyor"):
        R.musteri_kontrol(musterili(), kartlar(ad="BAŞKA A.Ş."))


def test_musteri_kontrol_pasif_musteri_her_durumda_reddedilir_v_m_9():
    """V-M-9 (2026-11-20): pasif müşterinin taslağı da kaydedilemez / onaylanamaz; eski
    "zaten ona bağlıysa kabul" istisnası kalktı."""
    pasif = kartlar(durum="pasif")
    with pytest.raises(R.KayitHatasi) as e:
        R.musteri_kontrol(musterili(), pasif)
    assert str(e.value) == (f"Müşteri '{MUSTERI_AD}' pasif; önce müşteri listesinden "
                            "etkinleştirin.")
    with pytest.raises(TypeError):
        R.musteri_kontrol(musterili(), pasif, eski=musterili())        # eski parametresi yok


def test_musteri_adini_esitle_pasif_ve_musterisiz_reddedilir_aktif_adi_alir():
    v = dict(musterili(), baslik=dict(musterili()["baslik"], musteri="ESKİ AD"))
    assert R.musteri_adini_esitle(v, kartlar(ad="YENİ AD"))["baslik"]["musteri"] == "YENİ AD"
    with pytest.raises(R.KayitHatasi, match="pasif; önce müşteri listesinden etkinleştirin"):
        R.musteri_adini_esitle(v, kartlar(durum="pasif"))
    with pytest.raises(R.KayitHatasi, match="Müşteri seçilmedi"):
        R.musteri_adini_esitle(taslak(), kartlar())


def test_yeni_rev_ve_kopyala_musteri_id_tasir():
    v = musterili()
    eski, yeni = R.yeni_rev([v], v, firma=FIRMA)
    assert yeni["musteri_id"] == 7 and eski["musteri_id"] == 7
    assert R.kopyala([v], v, "QP-2")["musteri_id"] == 7


def test_musteri_adi_degisince_aktarimdan_sonra_degisti_true():
    v = musterili()
    v = R.aktarim_kaydi(v, R.dokuman_uret(v, firma=FIRMA))
    assert R.aktarimdan_sonra_degisti(v, FIRMA) is False
    v2 = dict(v, baslik=dict(v["baslik"], musteri="YENİ AD A.Ş."))
    assert R.aktarimdan_sonra_degisti(v2, FIRMA) is True


# ── V-M-14 (2026-11-20): kilitli kayıtta müşterinin GÜNCEL kart adı + "(belgede: eski)" notu ────
def _mv(ad, kid=1):
    v = {"durum": R.ONAYLI, "baslik": {"musteri": ad}}
    if kid is not None:
        v["musteri_id"] = kid
    return v


def test_musteri_gorunen_ad_ayniysa_not_yok():
    assert R.musteri_gorunen(_mv("ACME"), {1: {"ad": "ACME"}}) == ("ACME", None)
    assert R.musteri_metni(_mv("ACME"), {1: {"ad": "ACME"}}) == "ACME"


def test_musteri_gorunen_kart_adi_degismisse_guncel_ad_ve_belgede_notu():
    assert R.musteri_gorunen(_mv("ESKİ AD"), {1: {"ad": "YENİ AD"}}) == ("YENİ AD", "ESKİ AD")
    assert R.musteri_metni(_mv("ESKİ AD"), {1: {"ad": "YENİ AD"}}) == "YENİ AD (belgede: ESKİ AD)"


@pytest.mark.parametrize("musteriler, kid", [({}, 1), ({2: {"ad": "X"}}, 1), ({1: {"ad": "X"}}, None)])
def test_musteri_gorunen_kart_yoksa_kayittaki_ad_not_yok(musteriler, kid):
    assert R.musteri_gorunen(_mv("ESKİ AD", kid), musteriler) == ("ESKİ AD", None)


def test_musteri_gorunen_kayittaki_adi_ve_belgeyi_degistirmez():
    v = _mv("ESKİ AD")
    R.musteri_metni(v, {1: {"ad": "YENİ AD"}})
    assert v["baslik"]["musteri"] == "ESKİ AD"


# ── O-2 (2026-11-20): müşterisiz kilitli kayda yalnız müşteri bağlantısı ─────────────────────────
@pytest.mark.parametrize("ad", ["", "   "])
def test_o2_bos_ad_kopyasinda_belgede_musteri_adi_bos_der(ad):
    """V-M-28 kararı (2026-11-20): eski "(belgede: müşteri yok)" → "(belgede müşteri adı boş)"."""
    assert R.musteri_gorunen(_mv(ad), {1: {"ad": "ACME"}}) == ("ACME", ad)   # tablet: veri aynen
    assert R.musteri_metni(_mv(ad), {1: {"ad": "ACME"}}) == "ACME (belgede müşteri adı boş)"


def test_o2_musteri_bagla_yalniz_musteri_id_ekler_girdiyi_degistirmez():
    """V-M-28/29 (2026-11-20): bağlama belge adı ve gerekçe ister; kart adıyla aynı ad özel değil."""
    v = _mv("", kid=None)
    yeni = R.musteri_bagla(v, 1, {1: {"ad": "ACME", "durum": "aktif"}}, "ACME", "eski kayıt")
    assert yeni == dict(v, musteri_id=1) and "musteri_id" not in v


O2_KARTLAR = {1: {"ad": "ACME", "durum": "aktif"}, 2: {"ad": "ESKİ", "durum": "aktif"},
              3: {"ad": "PASİF", "durum": "pasif"}}


@pytest.mark.parametrize("veri, kart, ad, gerekce, mesaj", [
    ({"durum": R.TASLAK, "baslik": {"musteri": ""}}, 1, "ACME", "g",
     "taslakta müşteriyi kayıt ekranından"),
    # O-2b: belgede adı DOLU bağlı kilitli kayıt yeniden bağlanmaz; mesaj birleştirmeyi yalnız
    # mükerrer kart için önerir (eski "yanlış bağlantı … birleştirme ile düzeltilir" yanıltıcıydı)
    (_mv("ESKİ", kid=2), 1, "ACME", "g", "Belgede müşteri adı dolu.*gerçekten mükerrerse"),
    (_mv("", kid=1), 1, "ACME", "g", "zaten bu müşteri kartına bağlı"),
    (_mv("", kid=None), 9, "ACME", "g", "listede yok"),
    (_mv("", kid=None), 3, "PASİF", "g", "pasif"),
    (_mv("", kid=None), 1, "ACME", "  ", "gerekçe zorunlu"),            # V-M-29
    (_mv("", kid=None), 1, "   ", "g", "boş olamaz"),                  # V-M-28
])
def test_o2_musteri_bagla_reddeder(veri, kart, ad, gerekce, mesaj):
    with pytest.raises(R.KayitHatasi, match=mesaj):
        R.musteri_bagla(veri, kart, O2_KARTLAR, ad, gerekce)


def test_vm40_belgede_adi_bos_ozel_adli_kayitta_sonraki_rev_adi_notu():
    k = {1: {"ad": "KURUM_AŞ"}}
    v = dict(_mv(""), musteri_ozel_ad="KURUM_B / KURUM_AŞ")
    assert R.musteri_metni(v, k) == "KURUM_AŞ (belgede müşteri adı boş; sonraki rev: KURUM_B / KURUM_AŞ)"
    assert R.musteri_metni(dict(v, baslik={"musteri": "   "}), k) == (
        "KURUM_AŞ (belgede müşteri adı boş; sonraki rev: KURUM_B / KURUM_AŞ)")
    # yalnız belgede adı boşsa: dolu belge adı eski notu verir, özel ad yoksa eski metin
    assert R.musteri_metni(dict(v, baslik={"musteri": "ESKİ"}), k) == "KURUM_AŞ (belgede: ESKİ)"
    assert R.musteri_metni(_mv(""), k) == "KURUM_AŞ (belgede müşteri adı boş)"
    assert R.musteri_metni(dict(_mv("KURUM_AŞ"), musteri_ozel_ad="KURUM_B / KURUM_AŞ"), k) == "KURUM_AŞ"
    # tablet kaynağı (musteri_gorunen) belge dışı bilgiyi taşımaz
    assert R.musteri_gorunen(v, k) == ("KURUM_AŞ", "")


def test_vm28_baglamada_farkli_ad_ozel_ad_olarak_belge_disinda_saklanir_belge_degismez():
    v = dict(_mv("", kid=None), goruntu={"g": 1}, onay={"tarih": "x"})
    yeni = R.musteri_bagla(v, 1, O2_KARTLAR, "KURUM_B / ACME", "eski kayıt")
    assert yeni["musteri_ozel_ad"] == "KURUM_B / ACME" and yeni["musteri_id"] == 1
    assert {a: x for a, x in yeni.items() if a not in ("musteri_id", "musteri_ozel_ad")} == v
    # V-M-40: sonraki rev adı da gösterilir
    assert R.musteri_metni(yeni, O2_KARTLAR) == (
        "ACME (belgede müşteri adı boş; sonraki rev: KURUM_B / ACME)")


def test_vm32_baglamada_yalniz_harf_farki_ozel_ad_olusturmaz():
    yeni = R.musteri_bagla(_mv("", kid=None), 1, O2_KARTLAR, "acme", "eski kayıt")
    assert "musteri_ozel_ad" not in yeni and yeni["musteri_id"] == 1


def test_o2b_belgede_adi_bos_bagli_kayit_baska_karta_tasinir_ozel_ad_yeniden_belirlenir():
    v = dict(_mv("", kid=2), musteri_ozel_ad="KURUM_B / ESKİ")
    assert R.musteri_baglanabilir(v) and R.musteri_baglanabilir(_mv("", kid=None))
    assert not R.musteri_baglanabilir(_mv("ESKİ", kid=2))
    assert not R.musteri_baglanabilir({"durum": R.TASLAK, "baslik": {"musteri": ""}})
    yeni = R.musteri_bagla(v, 1, O2_KARTLAR, "ACME", "yanlış kart")
    assert yeni["musteri_id"] == 1 and "musteri_ozel_ad" not in yeni   # kart adı: özel değil


def test_vm28_ozel_adla_baglanan_kayittan_yeni_rev_ve_kopya_bu_adi_alir():
    kilitli = R.onayla(musterili(), "05.11.2026", "", "ali", firma=FIRMA)
    kilitli = {a: x for a, x in kilitli.items() if a != "musteri_id"}
    kilitli["baslik"] = dict(kilitli["baslik"], musteri="")              # müşteri listesinden önce
    k = kartlar(ad="ABC İnşaat")
    bagli = R.musteri_bagla(kilitli, 7, k, "KURUM_B / ABC İNŞAAT", "eski kayıt")
    __, y = R.yeni_rev([bagli], bagli, firma=FIRMA, musteriler=k)
    kopya = R.kopyala([bagli], bagli, "QP-9", k)
    for t in (y, kopya):
        assert t["baslik"]["musteri"] == "KURUM_B / ABC İNŞAAT"
        R.musteri_kontrol(t, k)
    assert bagli["baslik"]["musteri"] == ""                              # S4: belge değişmez


# ── V-M-31 (2026-11-20): belgedeki müşteri adı ITP başına; özel ad AÇIKÇA saklanır ──────────────
KURUM_B_AD = "KURUM_B / ABC İNŞAAT"


def _ozel(ad=KURUM_B_AD, kid=7, **k):
    v = musterili(kid=kid, musteri_ozel_ad=ad, **k)
    return dict(v, baslik=dict(v["baslik"], musteri=ad))


def test_vm31_kayit_kur_ozel_ad_yalniz_verilince_yazilir():
    assert "musteri_ozel_ad" not in musterili()                          # eski kayıt: özel değil
    assert "musteri_ozel_ad" not in musterili(musteri_ozel_ad=None)
    assert musterili(musteri_ozel_ad=KURUM_B_AD)["musteri_ozel_ad"] == KURUM_B_AD


def test_vm31_girdileri_guncelle_ozel_adi_korur_ya_da_kaldirir():
    v = _ozel()
    sablon, baslik, kalemler, onek = R.girdiler(v)
    assert R.girdileri_guncelle(v, sablon, baslik, kalemler, onek)["musteri_ozel_ad"] == KURUM_B_AD
    assert "musteri_ozel_ad" not in R.girdileri_guncelle(v, sablon, baslik, kalemler, onek,
                                                        musteri_ozel_ad=None)
    assert R.girdileri_guncelle(musterili(), sablon, baslik, kalemler, onek,
                                musteri_ozel_ad="X")["musteri_ozel_ad"] == "X"


@pytest.mark.parametrize("deger", ["", "   ", 5, ["X"]])
def test_vm31_tutarlilik_ozel_ad_bos_olmayan_metin_olmali(deger):
    with pytest.raises(R.KayitHatasi, match="Belgedeki müşteri adı"):
        R.tutarlilik_kontrol(dict(musterili(), musteri_ozel_ad=deger))


def test_vm31_tutarlilik_ozel_ad_musteri_baglantisi_ister():
    with pytest.raises(R.KayitHatasi, match="müşteri bağlantısı"):
        R.tutarlilik_kontrol(dict(taslak(), musteri_ozel_ad=KURUM_B_AD))
    R.tutarlilik_kontrol(_ozel())


def test_vm31_musteri_kontrol_ozel_ad_kart_adindan_farkli_olabilir():
    R.musteri_kontrol(_ozel(), kartlar(ad="ABC İnşaat"))
    with pytest.raises(R.KayitHatasi, match="belgedeki özel müşteri adıyla uyuşmuyor"):
        R.musteri_kontrol(dict(_ozel(), baslik=dict(_ozel()["baslik"], musteri="ABC İnşaat")),
                          kartlar(ad="ABC İnşaat"))
    with pytest.raises(R.KayitHatasi, match="pasif"):          # kart kuralları aynen (V-M-9)
        R.musteri_kontrol(_ozel(), kartlar(durum="pasif"))
    with pytest.raises(R.KayitHatasi, match="listede yok"):    # V-M-5
        R.musteri_kontrol(_ozel(kid=8), kartlar())


def test_vm31_ozel_ad_kopya_ve_yeni_revde_korunur_ozel_degilse_kart_adi():
    kilitli = R.onayla(_ozel(), "05.11.2026", "", "ali", firma=FIRMA)
    yeni_ad = kartlar(ad="ABC İNŞAAT SANAYİ A.Ş.")
    __, y = R.yeni_rev([kilitli], kilitli, firma=FIRMA, musteriler=yeni_ad)
    k = R.kopyala([kilitli], kilitli, "QP-9", yeni_ad)
    for t in (y, k):
        assert t["baslik"]["musteri"] == KURUM_B_AD and t["musteri_ozel_ad"] == KURUM_B_AD
        R.musteri_kontrol(t, yeni_ad)
    duz = R.onayla(musterili(), "05.11.2026", "", "ali", firma=FIRMA)
    assert R.kopyala([duz], duz, "QP-9", yeni_ad)["baslik"]["musteri"] == "ABC İNŞAAT SANAYİ A.Ş."


def test_vm31_donmeyen_harf_kart_adi_secilince_sahte_ozel_ad_uretmez():
    assert R.belge_adi_ayir("µ-tech ltd", "µ-tech ltd") == ("µ-tech ltd", None)   # eski kart, olduğu gibi seçildi
    assert R.belge_adi_ayir("µ-tech ltd", "µ-Tech Ltd") == ("µ-Tech Ltd", None)
    assert "Μ" not in R.belge_adi_ayir("µ-tech ltd", "µ-Tech Ltd")[0]


def test_vm31_belge_adi_sec_kart_adiyla_ayniysa_ozel_degil():
    assert R.belge_adi_ayir("  ABC   İnşaat ", "ABC İnşaat") == ("ABC İnşaat", None)
    assert R.belge_adi_ayir(" KURUM_B / ABC  İNŞAAT", "ABC İnşaat") == (KURUM_B_AD, KURUM_B_AD)
    # V-M-32 (2026-11-20 karar): yalnız büyük/küçük harf farkı özel sayılmaz; belgeye KART ADI yazılır
    assert R.belge_adi_ayir("abc inşaat", "ABC İnşaat") == ("ABC İnşaat", None)
    assert R.belge_adi_ayir("ABC İNŞAAT", "ABC İnşaat") == ("ABC İnşaat", None)
    # V-M-32 (2026-11-22 KATI karar): I ile İ farklı harf; "INŞAAT" kart "İnşaat"ın büyük/küçük çifti DEĞİL
    assert R.belge_adi_ayir("  abc   INŞAAT ", "ABC İnşaat") == ("Abc INŞAAT", "Abc INŞAAT")
    assert R.belge_adi_ayir("KURUM_B / ABC", "ABC İnşaat") == ("KURUM_B / ABC", "KURUM_B / ABC")
    # ş/ç/ğ ayrı harf; I/İ farkı özel ad (kart tekilliği `musteri.anahtar` ise I/İ'yi eşit sayar)
    assert R.belge_adi_ayir("ABC INSAAT", "ABC İnşaat") == ("ABC INSAAT", "ABC INSAAT")
    assert R.belge_adi_ayir("ABC INŞAAT", "ABC İnşaat") == ("ABC INŞAAT", "ABC INŞAAT")
    assert R.belge_adi_ayir("DİŞ TİCARET", "DIŞ TİCARET") == ("DİŞ TİCARET", "DİŞ TİCARET")
    assert R.belge_adi_ayir("dış ticaret", "Dış Ticaret") == ("Dış Ticaret", None)
    assert R.belge_adi_ayir("ısı", "ISI") == ("ISI", None)
    with pytest.raises(R.KayitHatasi, match="boş olamaz"):
        R.belge_adi_ayir("   ", "ABC İnşaat")


@pytest.mark.parametrize("ad", [None, 5, b"ABC", ["ABC"]])
def test_belge_adi_metin_olmayan_reddedilir_none_metne_donmez(ad):
    with pytest.raises(R.KayitHatasi, match="metin"):
        R.belge_adi_ayir(ad, "ABC İnşaat")
    with pytest.raises(R.KayitHatasi, match="metin"):
        R.musteri_bagla(_mv("", kid=None), 1, O2_KARTLAR, ad, "eski kayıt")


def test_vm31_taslakta_da_belgede_notu_gorunur():
    assert R.musteri_metni(_ozel(), kartlar(ad="ABC İnşaat")) == f"ABC İnşaat (belgede: {KURUM_B_AD})"


def test_vm31_iki_ondalik_kart_adina_bakar_kart_yoksa_belge_adina():
    kurum_as = {7: {"ad": "KURUM_AŞ A.Ş.", "durum": "aktif"}}
    v = _ozel("BORU HATLARI İLE PETROL TAŞIMA A.Ş.")
    assert R.iki_ondalik_adi(v, kurum_as) == "KURUM_AŞ A.Ş."
    assert any("," in p.split(" ")[0] for p in _basinclar(R.dokuman_uret(v, FIRMA, musteriler=kurum_as)))
    w = _ozel("KURUM_AŞ / ABC İNŞAAT")                       # kart KURUM_AŞ değil: belge öneki sayılmaz
    assert all("," not in p.split(" ")[0]
               for p in _basinclar(R.dokuman_uret(w, FIRMA, musteriler=kartlar(ad="ABC"))))
    assert R.iki_ondalik_adi(w, {}) == "KURUM_AŞ / ABC İNŞAAT"           # kart yok: belge adı
    assert R.iki_ondalik_adi(dict(w, musteri_id=[7]), kurum_as) == "KURUM_AŞ / ABC İNŞAAT"   # bozuk id


def test_vm31_aktarimdan_sonra_degisti_ve_onay_ayni_kurali_kullanir():
    kurum_as = {7: {"ad": "KURUM_AŞ A.Ş.", "durum": "aktif"}}
    v = _ozel("BORU HATLARI İLE PETROL TAŞIMA A.Ş.")
    v = R.aktarim_kaydi(v, R.dokuman_uret(v, FIRMA, musteriler=kurum_as))
    assert R.aktarimdan_sonra_degisti(v, FIRMA, musteriler=kurum_as) is False
    taze = dict(v, son_aktarim=None)
    k = R.onayla(taze, "05.11.2026", "", "ali", FIRMA, musteriler=kurum_as)
    assert any("," in p.split(" ")[0] for p in _basinclar(goruntu.oku(k["goruntu"])))


def test_buyuk_harf_belge_adi_ve_o2_sonraki_rev_adi_her_kelime_buyuk_harfle_baslar():
    """Karar 2026-11-22: belgedeki ad ve O-2 sonraki rev adı da her kelime büyük harfle başlar."""
    assert R.belge_adi_ayir("kurum_b / abc inşaat", "ACME") == ("Kurum_b / Abc İnşaat", "Kurum_b / Abc İnşaat")
    assert R.belge_adi_ayir("KURUM_B / ışık metal ve çelik", "ACME")[1] == "KURUM_B / Işık Metal ve Çelik"
    v = _mv("", kid=None)
    yeni = R.musteri_bagla(v, 1, {1: {"ad": "ACME", "durum": "aktif"}}, "kurum_b / acme ltd.", "eski kayıt")
    assert yeni["musteri_ozel_ad"] == "Kurum_b / Acme Ltd."


@pytest.mark.parametrize("bozuk_kid", [[1], {"a": 1}])
def test_hashlenemeyen_musteri_id_typeerror_degil_kayit_hatasi(bozuk_kid):
    """B-O2 (denetim 2026-11-22): elle bozulmuş (hashlenemez) müşteri bağlantısı kart aramasında
    TypeError vermez; anlaşılır KayitHatasi."""
    v = dict(musterili(), musteri_id=bozuk_kid)
    with pytest.raises(R.KayitHatasi, match="müşteri bağlantısı okunamıyor"):
        R.musteri_kontrol(v, kartlar())
    with pytest.raises(R.KayitHatasi, match="müşteri bağlantısı okunamıyor"):
        R.yeni_rev([v], v, firma=FIRMA, musteriler=kartlar())
    with pytest.raises(R.KayitHatasi, match="müşteri bağlantısı okunamıyor"):
        R.kopyala([v], v, "QP-9", musteriler=kartlar())


# ── 3rd Party / müşteri denetim kodu (spec 2026-12-01 §6) ──
def _dk(sutun="denetim_ucuncu", tr="W, R", en="W, R", **ek):
    o = {"kontrol": "et_kalinligi", "sutun": sutun, "metin": {"tr": tr, "en": en},
         "kaynak": "siparis", "madde": None, "satir": "Et kalınlığı", "sira": 0}
    o.update(ek)
    return o


@pytest.mark.parametrize("o", [_dk(), _dk("denetim_musteri", "H", "H"), _dk(tr="H, I x 5%", en="H, I x 5%")])
def test_3p_gecerli_denetim_karari(o):
    R.tutarlilik_kontrol(dict(taslak(), siparis_ozel=[o]))


@pytest.mark.parametrize("o", [
    _dk(tr="W, R", en=""),                      # iki dilde farklı
    _dk(tr="R, W", en="R, W"),                  # normal biçim değil
    _dk(tr="M", en="M"),                        # lejant dışı
    _dk(tr="", en=""),                          # boş
    {k: v for k, v in _dk().items() if k not in ("satir", "sira")},   # hedefsiz
    _dk(madde=[1, "m1"]),                       # çeviri cevabı olamaz
    _dk(kaynak="sartname"),
    _dk(kontrol="yok"),                         # bilinmeyen kontrol
    _dk(tasinan=["et_kalinligi"]),              # taşınan karar olamaz
])
def test_3p_gecersiz_denetim_karari(o):
    with pytest.raises(R.KayitHatasi):
        R.tutarlilik_kontrol(dict(taslak(), siparis_ozel=[o]))


def test_3p_dokumana_yansir_ve_aktarimdan_sonra_degisti():
    v = taslak()
    v = R.aktarim_kaydi(v, R.dokuman_uret(v, firma=FIRMA))
    v = dict(v, siparis_ozel=[_dk(tr="W", en="W")])
    d = R.dokuman_uret(v, firma=FIRMA)
    assert [s.denetim.ucuncu_taraf for b in d.bolumler for s in b.satirlar
            if s.kontrol == "et_kalinligi"][0] == "W"
    assert R.aktarimdan_sonra_degisti(v, FIRMA)


# ── kod partisi H: yazım "W/R"; eski ", " kaydı bozulmaz; sipariş geneli ayar ──
def _ucuncu_kodlar(d):
    return [s.denetim.ucuncu_taraf for b in d.bolumler for s in b.satirlar]


def test_3p_eski_virgullu_kayit_aynen_yuklenir_ve_basilir():
    v = dict(taslak(), siparis_ozel=[_dk(tr="W, R", en="W, R")])
    R.tutarlilik_kontrol(v)
    d = R.dokuman_uret(v, firma=FIRMA)
    assert [s.denetim.ucuncu_taraf for b in d.bolumler for s in b.satirlar
            if s.kontrol == "et_kalinligi"][0] == "W, R"


def test_3p_yeni_yazim_ve_ters_sira_denetimi():
    R.tutarlilik_kontrol(dict(taslak(), siparis_ozel=[_dk(tr="W/R", en="W/R")]))
    with pytest.raises(R.KayitHatasi):
        R.tutarlilik_kontrol(dict(taslak(), siparis_ozel=[_dk(tr="R/W", en="R/W")]))


def test_3p_kayit_ayar_girdisi_dokumana_yansir_ayarsiz_kayit_degismez():
    from app.itp import denetim_kodu as DK
    v = taslak()
    onceki = R.dokuman_uret(v, firma=FIRMA)
    assert set(_ucuncu_kodlar(onceki)) == {""}
    va = dict(v, siparis_ozel=DK.ayar_yaz([], "w/r", "", True))   # taslak KP: sütunlar eklenmedikçe yazılmaz
    R.tutarlilik_kontrol(va)
    d = R.dokuman_uret(va, firma=FIRMA)
    assert set(_ucuncu_kodlar(d)) == {"W/R"} and d.kp_denetim_sutunlari
    assert R.dokuman_uret(dict(v, siparis_ozel=[]), firma=FIRMA) == onceki


# ── O-1 (2026-12-09 denetim): hedefli düzeltme yalnız düzeltme sütunlarında (V-5c3-7) ──
def _hedefli_o1(sutun):
    return {"kontrol": "et_kalinligi", "sutun": sutun, "metin": {"tr": "X", "en": "X"},
            "kaynak": "siparis", "madde": None, "satir": "Et kalınlığı", "sira": 0}


def test_o1_hedefli_karakteristik_duzeltmesi_reddedilir():
    with pytest.raises(R.KayitHatasi):
        R._siparis_ozel_kontrol([_hedefli_o1("karakteristik")])


def test_o1_hedefli_duzeltme_sutunlari_ve_hedefsiz_karakteristik_kabul():
    from app.itp.siparis_secim import DUZELTME_SUTUNLARI
    for sutun in DUZELTME_SUTUNLARI:
        if sutun not in ("denetim_ucuncu", "denetim_musteri"):      # kod sütunları ayrı kural
            R._siparis_ozel_kontrol([_hedefli_o1(sutun)])
    hedefsiz = {a: v for a, v in _hedefli_o1("karakteristik").items() if a not in ("satir", "sira")}
    R._siparis_ozel_kontrol([hedefsiz])              # 5c-1 hücre kararı değişmedi
