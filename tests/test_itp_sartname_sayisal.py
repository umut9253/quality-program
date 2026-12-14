# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Plan 5c-4a: genişletilmiş `sayisal` şartname maddesi (app/itp/sartname.py)."""
import pytest

from app.itp import sartname as S


def _m(**k):
    return dict({"id": "m1", "kontrol": "et_kalinligi", "grup": "", "kaynak": "5.2",
                 "tur": "sayisal", "kriter": "et", "birim": "mm"}, **k)


def _taslak(*maddeler):
    v = S.kayit_kur("KURUM_AŞ", "Boru şartnamesi")
    v["maddeler"] = list(maddeler)
    return v


# ── yeni biçim: geçerli maddeler (yapı + yürürlük + katalog) ──
@pytest.mark.parametrize("madde", [
    _m(eksi=0.04, arti=None, et_aralik=[None, 8.7]),                  # KURUM_AŞ Tablo-4, açık alt uç
    _m(eksi=0.15, et_aralik=[14.3, None], et_dahil=[True, True]),     # "≥ 14,3"
    _m(eksi=0.0, arti=2.0, bos_uc="sinirsiz"),
    _m(kontrol="dogrusallik", kriter="dogrusallik_toplam", ust=0.1, birim="%L"),
    _m(kontrol="ovalite", kriter="ovallik_uc", carpan=0.5, birim=""),  # API değerinin %50'si
    _m(kontrol="kaynak_geometrisi", kriter="bead_dis", ust=3.5, et_aralik=[None, 12.5]),
    _m(kontrol="kaynak_geometrisi", kriter="bead_dis", ust=4.8, et_aralik=[12.5, None],
       et_dahil=[False, True]),                                       # KURUM_B "T > 12,5"
    _m(kontrol="charpy", kriter="charpy_govde_ort", alt=40.0, birim="J",
       kalite=["X60M", "X65M"]),
    _m(kontrol="charpy", kriter="charpy_sicaklik", ust=-20.0, birim="°C"),
    _m(kontrol="hidrostatik", kriter="p_test", alt=100.0, birim="%SMYS"),
    _m(kontrol="hidrostatik", kriter="hidro_sure", alt=20.0, birim="s"),
    _m(kontrol="kaplama_kalinlik_epoksi", kriter="k1_fbe_kalinlik", alt=120.0, birim="µm"),
    _m(kontrol="kaplama_puruzluluk", kriter="k1_puruzluluk", alt=60.0, ust=100.0, birim="µm"),
    _m(kontrol="kaplama_cozunur_tuz", kriter="k1_tuz", ust=2.0, birim="µg/cm²",
       metin={"tr": "< 2 µg/cm²", "en": "< 2 µg/cm²"}),
])
def test_yeni_bicim_gecerli(madde):
    S.madde_dogrula(madde, [])
    S.madde_dogrula(madde, [], tam=True, katalog=True)
    assert S.yururluge_al(_taslak(madde))["durum"] == S.YURURLUKTE


# ── yapı hataları (her yazmada) ──
@pytest.mark.parametrize("madde, eslesme", [
    (_m(eksi=-0.04), "eksi"),                                          # V-5c4-15 b: pozitif
    (_m(arti="1"), "artı"),
    (_m(kontrol="ovalite", kriter="ovallik_uc", eksi=0.5), "tolerans"),  # eksi/artı yalnız tolerans
    (_m(carpan=0.0), "çarpan"),
    (_m(carpan=0.5, eksi=0.1), "çarpan"),                              # çarpan ile değer birlikte olmaz
    (_m(bos_uc="hic"), "boş uç"),
    (_m(et_aralik=[None, None]), "aralık"),
    (_m(et_aralik=[12.0, 8.0]), "aralık"),
    (_m(et_aralik=[0, None]), "aralık"),
    (_m(et_aralik=[5.0, 8.0], et_dahil=[True]), "dahil"),
    (_m(et_aralik=[5.0, 8.0], et_dahil=[1, 0]), "dahil"),
    (_m(et_dahil=[True, True]), "dahil"),                              # aralıksız dahil bayrağı
    (_m(kalite=[]), "kalite"),
    (_m(kalite=["X65M", "X65M"]), "kalite"),
    (_m(kalite=["X65M", " "]), "kalite"),
    (_m(kalite="X65M"), "kalite"),
    (_m(metin="düz"), "TR/EN"),
    (_m(kontrol="charpy", kriter="et"), "sayısal kriteri"),
    (_m(kontrol="kaplama_cozunur_tuz", kriter="k2_tuz", ust=float("nan"), birim="mg/m²"), "sayı"),
])
def test_yapi_hatalari(madde, eslesme):
    with pytest.raises(S.SartnameHatasi, match=eslesme):
        S.madde_dogrula(madde, [])


def test_tam_en_az_bir_deger_ya_da_carpan():
    with pytest.raises(S.SartnameHatasi, match="en az biri"):
        S.madde_dogrula(_m(), [], tam=True)
    S.madde_dogrula(_m(carpan=0.75, birim=""), [], tam=True)
    S.madde_dogrula(_m(arti=0.5), [], tam=True)


# ── katalog denetimi (yürürlüğe alma; 5c-4c madde penceresi) ──
@pytest.mark.parametrize("madde, eslesme", [
    (_m(eksi=0.04, birim="inç"), "birim"),
    (_m(eksi=0.04, birim="%t "), "birim"),                             # serbest metin: tam eşleşme
    (_m(alt=-0.04, ust=0.5), "eksi"),                                  # eski biçim tolerans (alt/üst)
    (_m(kontrol="ovalite", kriter="ovallik_uc", alt=1.0), "en çok"),   # maks türünde alt
    (_m(kontrol="charpy", kriter="charpy_govde_ort", ust=40.0, birim="J"), "en az"),
    (_m(kontrol="charpy", kriter="charpy", alt=40.0, birim="J"), "eski"),  # V-5c4-9
])
def test_katalog_hatalari(madde, eslesme):
    S.madde_dogrula(madde, [])                    # eski kayıt yazma yolu bozulmaz
    with pytest.raises(S.SartnameHatasi, match=eslesme):
        S.madde_dogrula(madde, [], tam=True, katalog=True)
    with pytest.raises(S.SartnameHatasi, match=eslesme):
        S.yururluge_al(_taslak(madde))


def test_eski_serbest_birimli_madde_reddedilmez():
    """§2.5: kilitli eski kayıt (serbest birim, alt/üst tolerans) okunur ve yazılabilir kalır."""
    eski = _m(alt=-12.5, ust=15.0, birim="%t ", cap_aralik=[100, 500], et_aralik=None)
    v = dict(_taslak(eski), durum=S.YURURLUKTE, rev="0")
    S.tutarlilik_kontrol(v)
    S.madde_dogrula(dict(eski, kriter="charpy", kontrol="charpy", birim="J"), [], tam=True)


def test_carpanda_birim_bos_olabilir_degerde_olamaz():
    with pytest.raises(S.SartnameHatasi, match="birim"):
        S.madde_dogrula(_m(eksi=0.04, birim=""), [], tam=True, katalog=True)


# ── sayı girişi (V-5c4-13 a; V-5c4-25: TR virgül ondalık, nokta binlik) ──
@pytest.mark.parametrize("metin, deger", [
    ("0,04", 0.04), ("1.500", 1500.0), ("2,500", 2.5), ("1.234,5", 1234.5), ("1.234.567", 1234567.0),
    ("12.345", 12345.0), ("1.500,5", 1500.5), ("-0,04", -0.04), ("−0,04", -0.04), ("+2", 2.0),
    (" 12,5 ", 12.5), ("1500", 1500.0), ("0,125", 0.125), ("10", 10.0), (",5", 0.5),
    ("12,50", 12.5), ("1,5", 1.5),
])
def test_sayi_oku(metin, deger):
    assert S.sayi_oku(metin) == pytest.approx(deger)


@pytest.mark.parametrize("metin", ["1,500.5", "1.2.3", "1,2,3", "abc", "", " ",
                                   "1e3", "inf", "nan", "1 500", "--1", "1.5", "12.34", "1.50",
                                   "1.2345", ".5", "1.", "0.04", "0.500"])
def test_sayi_oku_reddeder(metin):
    with pytest.raises(S.SartnameHatasi):
        S.sayi_oku(metin)


# ── bağımsız doğrulama 2026-11-27 (ORTA-1 önlemi, DÜŞÜK-1, DÜŞÜK-3) ──
@pytest.mark.parametrize("kontrol, kriter, birim, kanonik", [
    ("kaplama_kalinlik_toplam", "k2_kalinlik", "μm", "µm"),      # U+03BC, katalog U+00B5
    ("kaplama_kalinlik_toplam", "k2_kalinlik", "µm", "µm"),
    ("hidrostatik", "p_test", "mpa", "MPa"),
    ("hidrostatik", "p_test", "MPA", "MPa"),
    ("kaplama_cozunur_tuz", "k2_tuz", "mg/m2", "mg/m²"),
    ("kaplama_cozunur_tuz", "k2_tuz", "MG/M²", "mg/m²"),
    ("kaplama_cozunur_tuz", "k2_tuz", "µg/cm²", "µg/cm²"),
    ("kaplama_cozunur_tuz", "k2_tuz", "μg/cm2", "µg/cm²"),
])
def test_birim_esdeger_yazimlar(kontrol, kriter, birim, kanonik):
    from app.itp import kriter_katalog as KK
    assert KK.birim_esle(kriter, birim) == kanonik
    alan = "ust" if kriter == "k2_tuz" else "alt"           # k2_tuz maks, diğerleri min / aralık
    m = _m(kontrol=kontrol, kriter=kriter, birim=birim, **{alan: 10.0})
    if birim == kanonik:
        S.madde_dogrula(m, [], tam=True, katalog=True)
        S.sayisal_deger_dogrula(kontrol, kriter, {alan: 10.0, "birim": birim})
    else:   # doğrulama DÜŞÜK-2 (2026-11-27): kayda yalnız kanonik yazım girer, hata doğrusunu söyler
        with pytest.raises(S.SartnameHatasi, match=kanonik):
            S.madde_dogrula(m, [], tam=True, katalog=True)
        with pytest.raises(S.SartnameHatasi, match=kanonik):
            S.sayisal_deger_dogrula(kontrol, kriter, {alan: 10.0, "birim": birim})
    # motor tahmin yapmaz: dönüştürme kanonik yazımla (kayda pencere kanonik yazımı koyar)
    assert KK.standart_birime(1.0, KK.birim_esle(kriter, birim), kriter, {}) ==         KK.standart_birime(1.0, kanonik, kriter, {})


@pytest.mark.parametrize("birim", ["inç", "um", "mpaa", "mg/m3", " mm", ""])
def test_birim_tahmin_yok(birim):
    from app.itp import kriter_katalog as KK
    assert KK.birim_esle("k2_tuz", birim) is None
    with pytest.raises(S.SartnameHatasi, match="birim"):
        S.madde_dogrula(_m(kontrol="kaplama_cozunur_tuz", kriter="k2_tuz", ust=2.0, birim=birim),
                        [], tam=True, katalog=True)


@pytest.mark.parametrize("metin", ["٣", "１２", "１,５", "٣.٥"])
def test_sayi_oku_yalniz_ascii_rakam(metin):
    with pytest.raises(S.SartnameHatasi):
        S.sayi_oku(metin)


def test_tolerans_ikisi_de_bos_mesaji():
    with pytest.raises(S.SartnameHatasi, match="eksi ya da artı toleranstan en az biri"):
        S.madde_dogrula(_m(), [], tam=True)
    with pytest.raises(S.SartnameHatasi, match="alt ya da üst sınırdan en az biri"):
        S.madde_dogrula(_m(kontrol="ovalite", kriter="ovallik_uc"), [], tam=True)


# ── doğrulama ORTA-A (2026-11-27): önekli birimde harf büyüklüğü anlam taşır ──
@pytest.mark.parametrize("kriter, birim", [("p_test", "mPa"), ("et", "Mm"), ("hidro_sure", "S"),
                                          ("et", "%T"), ("cap_govde", "%d")])
def test_birim_karisik_harf_ve_tek_harf_katlanmaz(kriter, birim):
    """mPa (milipaskal) MPa değildir; S (siemens) s değildir: yalnız tamamen küçük ya da tamamen
    büyük, birden çok harfli yazım katlanır ("mpa", "MPA", "MM")."""
    from app.itp import kriter_katalog as KK
    assert KK.birim_esle(kriter, birim) is None


@pytest.mark.parametrize("birim", ["mpa", "MPa ", "μg/cm²"])
def test_standart_birime_tahmin_yapmaz(birim):
    """Motor (5c-4b) kayıttaki birimi olduğu gibi kullanır; eşdeğer yazım bile anlaşılır hata (V-5c4-9)."""
    from app.itp import kriter_katalog as KK
    kriter = "k1_tuz" if "g/" in birim else "p_test"
    with pytest.raises(KeyError):
        KK.standart_birime(1.0, birim, kriter, {"P100": 100.0})
