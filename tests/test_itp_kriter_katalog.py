# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""app/itp/kriter_katalog.py: sayısal şartname maddesi kriter kataloğu (Plan 5c-4a)."""
import dataclasses

import pytest

from app.itp import kaplama as KAPL
from app.itp import kontrol as KO
from app.itp import kriter_katalog as KK
from app.itp import yer_tutucu as YT
from app.itp.hesap import BoruSonucu
from app.itp.veri.iso21809 import KRITERLER

_SAYISAL_YONLER = ("min", "maks", "aralık")


def test_her_kriter_tanimi_tam():
    for ad, k in KK.SAYISAL_KRITERLER.items():
        assert k["kontrol"] in KO.KONTROLLER, ad
        assert k["tur"] in KK.TURLER, ad
        assert k["birimler"][k["birim"]] == (1.0, None), ad          # standart birim katsayısız
        for birim, (katsayi, taban) in k["birimler"].items():
            assert katsayi > 0 and taban in KK.TABANLAR, (ad, birim)
        assert k["ad"].strip() and k["dayanak"].strip(), ad
        assert isinstance(k["eski"], bool)


def test_gosterim_kayitli_yer_tutucu_blok_ya_da_uretici():
    adlar = set(YT.YER_TUTUCULAR) | set(YT.BLOKLAR) | set(YT.URETECLER)
    for ad, k in KK.SAYISAL_KRITERLER.items():
        assert set(k["gosterim"]) <= adlar, ad


def _alan_yolu_var(yol):
    alan, _, alt = yol.partition(".")
    tip = {f.name: f.type for f in dataclasses.fields(BoruSonucu)}
    if alan not in tip:
        return False
    if not alt:
        return True
    from app.itp import hesap
    sinif = getattr(hesap, tip[alan]) if isinstance(tip[alan], str) else tip[alan]
    return alt in {f.name for f in dataclasses.fields(sinif)}


def test_boru_yolu_borusonucu_alani():
    for ad, k in KK.SAYISAL_KRITERLER.items():
        if isinstance(k["yol"], str) and k["yol"] not in ("kaplama_tablo2", "kaplama_din_tablo3"):
            assert _alan_yolu_var(k["yol"]), (ad, k["yol"])


def test_kaplama_yolu_iso21809_satirina_baglanir_ve_kontrolu_ayni():
    for ad, k in KK.SAYISAL_KRITERLER.items():
        if not isinstance(k["yol"], tuple):
            continue
        __, std, asama, kriter = k["yol"]
        satirlar = [r for r in KAPL.tum_kriterler() if (r[0], r[2], r[3]) == (std, asama, kriter)]
        assert satirlar, ad
        assert {r[4] for r in satirlar} == {k["birim"]}, ad          # birim veriyle aynı
        assert KO.kaplama_kontrolu(asama, kriter) == k["kontrol"], ad


def test_kaplama_sayisal_satirlarinin_hepsi_katalogda():
    """V-5c4-1 b (tam kapsam): yüzey hazırlığı / uygulanmış kaplama aşamasının her sayısal satırı
    bir kritere bağlı."""
    yollar = {k["yol"][1:] for k in KK.SAYISAL_KRITERLER.values() if isinstance(k["yol"], tuple)}
    eksik = {(r[0], r[2], r[3]) for r in KRITERLER
             if r[2] in ("yüzey hazırlığı", "uygulanmış kaplama") and r[6] in _SAYISAL_YONLER
             } - yollar
    assert eksik == set()


def test_kaplama_yt_anahtarlari_katalogda():
    for ad, (std, asama, kriter) in YT.KAPLAMA_YT.items():
        assert KK.SAYISAL_KRITERLER[ad]["yol"] == ("kaplama", std, asama, kriter), ad


def test_kontrol_kriterleri_katalogdan():
    """KONTROLLER[k]["kriterler"] seçilebilir (eski olmayan) katalog kriterleriyle aynı."""
    for anahtar, k in KO.KONTROLLER.items():
        assert k["kriterler"] == KK.kriterleri(anahtar), anahtar
    assert KO.KONTROLLER["hidrostatik"]["kriterler"] == ("p_test", "p_tavan", "hidro_sure")
    assert "charpy" not in KO.KONTROLLER["charpy"]["kriterler"]
    assert "charpy" in KK.kriterleri("charpy", eski=True)


@pytest.mark.parametrize("kriter, tur", [
    ("p_test", "min"), ("p_tavan", "yonsuz"), ("et", "tolerans"), ("cap_govde", "tolerans"),
    ("ovallik_uc", "maks"), ("dogrusallik_toplam", "maks"), ("lot", "maks"), ("mandrel", "maks"),
    ("charpy_govde_ort", "min"), ("charpy_sicaklik", "maks"), ("k1_fbe_kalinlik", "aralik"),
    ("k1_yapistirici", "min"), ("k1_tuz", "maks"), ("k1_sicak_su", "maks"),
    ("k1_sicak_su_ort", "maks"),     # kod partisi F: V-5c4-21 b (Table 7 ortalama / en büyük)
    ("k2_sureklilik", "yonsuz"), ("charpy", "yonsuz"),
])
def test_pdf_dogrulanmis_yonler(kriter, tur):
    """İki ajan PDF doğrulaması (docs/denetim/KRITER-KATALOGU-PDF-DOGRULAMA-2026-11-27.md)."""
    assert KK.SAYISAL_KRITERLER[kriter]["tur"] == tur


@pytest.mark.parametrize("deger, birim, kriter, beklenen", [
    (1.0, "MPa", "p_test", 10.0),
    (2.0, "µg/cm²", "k1_tuz", 20.0),
    (0.5, "mm", "k1_fbe_kalinlik", 500.0),
    (12.5, "%t", "et", 1.0),                 # t = 8
    (0.1, "%L", "dogrusallik_toplam", 12.0),  # L = 12000 mm
    (100.0, "%SMYS", "p_test", 150.0),        # P100 = 150 bar
    (3.0, "×t", "mandrel", 24.0),
])
def test_standart_birime(deger, birim, kriter, beklenen):
    tabanlar = {"t": 8.0, "D": 400.0, "L": 12000.0, "P100": 150.0}
    assert KK.standart_birime(deger, birim, kriter, tabanlar) == pytest.approx(beklenen)


def test_standart_birime_bilinmeyen_birim():
    with pytest.raises(KeyError):
        KK.standart_birime(1.0, "inch", "et", {})


# ── Plan 7 G8: DIN 30670-1 kriterleri (spec §4.5; V-P7-21) ──
from app.itp.veri import din30670 as DIN  # noqa: E402

_YON = {KK.MIN: "min", KK.MAKS: "maks", KK.ARALIK: "aralık"}
# ad → (kontrol, tür, standart birim, izinli birimler) — spec §4.5 tablosu
_D1 = {
    "d1_tuz": ("kaplama_cozunur_tuz", KK.MAKS, "mg/m²", {"mg/m²", "µg/cm²"}),
    "d1_puruzluluk": ("kaplama_puruzluluk", KK.ARALIK, "µm", {"µm", "mm"}),
    "d1_epoksi_kalinlik": ("kaplama_kalinlik_epoksi", KK.MIN, "µm", {"µm", "mm"}),
    "d1_yapistirici": ("kaplama_kalinlik_yapistirici", KK.MIN, "µm", {"µm", "mm"}),
    "d1_toplam_kalinlik": ("kaplama_kalinlik_toplam", KK.MIN, "mm", {"mm", "µm"}),
    "d1_katodik_65": ("kaplama_katodik", KK.MAKS, "mm", {"mm"}),
    # kod partisi F (V-P7-17): KURUM_AŞ 5410 7.4.4 N/mm yazar → N/mm izinli (1 N/mm = 10 N/cm)
    "d1_soyulma_hortum_20": ("kaplama_soyulma", KK.MIN, "N/cm", {"N/cm", "N/mm"}),
    "d1_soyulma_sarma_20": ("kaplama_soyulma", KK.MIN, "N/cm", {"N/cm", "N/mm"}),
    "d1_darbe": ("kaplama_darbe", KK.MIN, "J/mm", {"J/mm"}),
    "d1_indentasyon_23": ("kaplama_indentasyon", KK.MAKS, "mm", {"mm"}),
    "d1_indentasyon_tasarim": ("kaplama_indentasyon", KK.MAKS, "mm", {"mm"}),
    "d1_uzama": ("kaplama_uzama", KK.MIN, "%", {"%"}),
    "d1_mfr": ("kaplama_kararlilik", KK.MAKS, "%", {"%"}),
}


def test_din_katalogu_13_kriter():
    assert {ad for ad in KK.SAYISAL_KRITERLER if ad.startswith("d1_")} == set(_D1)


@pytest.mark.parametrize("ad", sorted(_D1))
def test_din_kriter_tanimi(ad):
    kontrol, tur, birim, birimler = _D1[ad]
    t = KK.SAYISAL_KRITERLER[ad]
    assert (t["kontrol"], t["tur"], t["birim"], set(t["birimler"])) == (kontrol, tur, birim, birimler)
    assert t["dayanak"].startswith("DIN 30670-1 ") and not t["eski"]
    assert ad in KO.KONTROLLER[kontrol]["kriterler"]


@pytest.mark.parametrize("ad", sorted(set(_D1) - {"d1_toplam_kalinlik"}))
@pytest.mark.parametrize("sinif", ["N", "S"])
def test_din_yolu_her_sinifta_tek_satira_cozulur_ve_yon_veriden(ad, sinif):
    """Yön VERİDEN doğrulanır: katalog türü, kalemin sınıfındaki satırın yönüyle aynı."""
    t = KK.SAYISAL_KRITERLER[ad]
    __, std, asama, kriter = t["yol"]
    assert std == DIN.P
    r = YT.kriter_satiri(std, sinif, asama, kriter)            # tek_satir: tam bir satır
    assert r[6] == _YON[t["tur"]] and r[4] == t["birim"], (ad, sinif, r[6])
    assert t["gosterim"] == (ad, "kaplama_kriterleri")


def test_din_toplam_kalinlik_tablo3_yolu():
    t = KK.SAYISAL_KRITERLER["d1_toplam_kalinlik"]
    assert t["yol"] == "kaplama_din_tablo3"
    assert t["birimler"] == KK.SAYISAL_KRITERLER["k1_toplam_kalinlik"]["birimler"]
    assert t["gosterim"] == ("kaplama_kalinligi", "kaplama_kriterleri")


def test_din_kaplama_yt_katalogla_ayni():
    din_yt = {ad for ad in YT.KAPLAMA_YT if ad.startswith("d1_")}
    assert din_yt == set(_D1) - {"d1_toplam_kalinlik"}         # tablo3 yer tutucu değil (blok)
    for ad in din_yt:
        assert ("kaplama",) + YT.KAPLAMA_YT[ad] == KK.SAYISAL_KRITERLER[ad]["yol"], ad


def test_din_sayisal_satirlarinin_hepsi_katalogda_cutback_haric():
    """V-P7-21: yüzey hazırlığı / uygulanmış kaplama aşamasının sayısal DIN satırları katalogda;
    tek istisna cutback satırları (kontrol kaplama_cutback; k1_* kapsamında da yok)."""
    yollar = {k["yol"][1:] for k in KK.SAYISAL_KRITERLER.values() if isinstance(k["yol"], tuple)}
    eksik = {(r[0], r[2], r[3]) for r in DIN.KRITERLER
             if r[2] in ("yüzey hazırlığı", "uygulanmış kaplama") and r[6] in _SAYISAL_YONLER
             } - yollar
    assert {KO.kaplama_kontrolu(a, k) for __, a, k in eksik} == {"kaplama_cutback"}
