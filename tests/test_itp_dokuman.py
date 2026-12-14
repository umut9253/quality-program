# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""app/itp/dokuman.py testleri."""
import pytest

from app.itp.dokuman import (KAPLAMA_SINIFLARI, Bolum, Denetim, Dokuman, ElleGirilecek,
                             Kalem, KalemTablosu, Metin, Satir)
from app.itp.veri import iso21809 as KAP


def kalem(**kw):
    v = dict(no=1, psl="PSL 2", grade="X52M", D=323.9, t=7.9, boy_m=12, miktar_m=1000,
             amac="doğalgaz")
    v.update(kw)
    return Kalem(**v)


def test_kalem_ciplak_varsayilan():
    k = kalem()
    assert (k.dis_kaplama, k.ic_kaplama, k.kaplama_sinifi, k.kalinlik_sinifi) == \
        ("çıplak", "çıplak", None, None)


def test_kalem_3lpe_sinif_gerekli():
    with pytest.raises(ValueError, match="kaplama sınıfı"):
        kalem(dis_kaplama="3LPE")
    assert kalem(dis_kaplama="3LPE", kaplama_sinifi="B", kalinlik_sinifi=2).kaplama_sinifi == "B"


def test_kalem_3lpp_yalniz_c():
    with pytest.raises(ValueError, match="kaplama sınıfı"):
        kalem(dis_kaplama="3LPP", kaplama_sinifi="B", kalinlik_sinifi=1)
    assert kalem(dis_kaplama="3LPP", kaplama_sinifi="C", kalinlik_sinifi=1).kaplama_sinifi == "C"


def test_kalem_fbe_sinif_verilmez():
    with pytest.raises(ValueError, match="verilmez"):
        kalem(dis_kaplama="FBE", kaplama_sinifi="B", kalinlik_sinifi=2)


@pytest.mark.parametrize("alan, deger", [("dis_kaplama", "PE"), ("ic_kaplama", "FBE")])
def test_kalem_desteklenmeyen_kaplama(alan, deger):
    with pytest.raises(ValueError, match="desteklenmiyor"):
        kalem(**{alan: deger})


@pytest.mark.parametrize("alan, deger", [("psl", "PSL 3"), ("psl", "psl 2"),
                                         ("amac", "gaz"), ("amac", "dogalgaz")])
def test_kalem_psl_amac_dogrulama(alan, deger):
    with pytest.raises(ValueError, match="Kalem 7"):
        kalem(no=7, **{alan: deger})


@pytest.mark.parametrize("alan, etiket", [("D", "D"), ("t", "t"), ("boy_m", "boy"),
                                          ("miktar_m", "miktar")])
@pytest.mark.parametrize("deger", [0, -5])
def test_kalem_sayilar_pozitif(alan, etiket, deger):
    # Antigravity BULGU-06: sıfır/negatif ölçü sessizce doküman üretmesin
    with pytest.raises(ValueError, match=f"Kalem 7: {etiket} pozitif"):
        kalem(no=7, **{alan: deger})


def test_kalem_kalinlik_sinifi_gecersiz():
    with pytest.raises(ValueError, match="kalınlık sınıfı"):
        kalem(dis_kaplama="3LPE", kaplama_sinifi="B", kalinlik_sinifi=4)


def test_kaplama_siniflari_veriyle_ayni():
    veri = {r[1] for r in KAP.SINIFLAR if r[0] == KAP.P1}
    assert {s for ss in KAPLAMA_SINIFLARI.values() for s in ss} == veri


def test_denetim_varsayilan_bos():
    assert Denetim("H") == Denetim("H", "", "")


def test_elle_girilecekler_sirali():
    def satir(kabul):
        return Satir("1", "a", "", "", "", "", "", Denetim("H"), tuple(kabul))
    d = Dokuman(format="ITP", dil="en", sablon="t", baslik=None, kalemler=(), sonuclar=(),
                sartnameler=(), bolumler=(Bolum("1", "b", (
                    satir([Metin("x"), ElleGirilecek("Lot size")]),
                    satir([KalemTablosu(("a",), (("1",),)), ElleGirilecek("Mass tolerance")]),
                )),))
    assert d.elle_girilecekler() == ("Lot size", "Mass tolerance")


def test_elle_girilecekler_tekrarsiz_ilk_gorunme_sirasi():
    def satir(kabul):
        return Satir("1", "a", "", "", "", "", "", Denetim("H"), tuple(kabul))
    d = Dokuman(format="ITP", dil="en", sablon="t", baslik=None, kalemler=(), sonuclar=(),
                sartnameler=(), bolumler=(Bolum("1", "b", (
                    satir([ElleGirilecek("Lot size"), ElleGirilecek("Mass tolerance")]),
                    satir([ElleGirilecek("Lot size"), ElleGirilecek("Charpy")]),
                    satir([ElleGirilecek("Mass tolerance")]),
                )),))
    assert d.elle_girilecekler() == ("Lot size", "Mass tolerance", "Charpy")


def test_kalem_kaplama_kalinligi_mm():
    """Kalınlık mm olarak girilir (2026-11-11); eski kayıtların kalınlık sınıfı okunmaya devam eder."""
    k = kalem(dis_kaplama="3LPE", kaplama_sinifi="B", kaplama_kalinligi=3.2)
    assert (k.kaplama_kalinligi, k.kalinlik_sinifi) == (3.2, None)
    with pytest.raises(ValueError, match="kaplama kalınlığı"):
        kalem(dis_kaplama="3LPE", kaplama_sinifi="B", kaplama_kalinligi=0)
    with pytest.raises(ValueError, match="kaplama kalınlığı"):
        kalem(dis_kaplama="3LPE", kaplama_sinifi="B", kaplama_kalinligi="3")
    with pytest.raises(ValueError, match="ikisi birden"):
        kalem(dis_kaplama="3LPE", kaplama_sinifi="B", kalinlik_sinifi=2, kaplama_kalinligi=3.2)
    with pytest.raises(ValueError, match="verilmez"):
        kalem(dis_kaplama="FBE", kaplama_kalinligi=3.2)


def test_kalem_kaplama_kalinligi_sonsuz_reddedilir():
    """'inf' yazılırsa float olur ve > 0 sınamasını geçerdi; JSON kaydı da bozulurdu."""
    with pytest.raises(ValueError, match="kaplama kalınlığı"):
        kalem(dis_kaplama="3LPE", kaplama_sinifi="B", kaplama_kalinligi=float("inf"))


# ── Plan 7: DIN ve epoksi kat (spec §4.1) ──
import dataclasses as _dc  # noqa: E402

from app.itp.dokuman import DIN_30670, DN_MAKS  # noqa: E402


def din(**kw):
    v = dict(dis_kaplama="3LPE", dis_kaplama_standardi=DIN_30670, kaplama_sinifi="N",
             kaplama_kalinligi=2.2, dn=300)
    v.update(kw)
    return kalem(**v)


def test_din_gecerli():
    k = din()
    assert (k.dis_kaplama, k.dis_kaplama_standardi, k.kaplama_sinifi, k.kaplama_kalinligi, k.dn) == \
        ("3LPE", "DIN 30670-1", "N", 2.2, 300)
    assert din(kaplama_sinifi="S", dn=1).kaplama_sinifi == "S"
    assert din(dn=DN_MAKS).dn == DN_MAKS
    assert din(kaplama_kalinligi=0.01).kaplama_kalinligi == 0.01
    assert din(kaplama_kalinligi=250).kaplama_kalinligi == 250


_STD = "kaplama standardı"
_DN = "DN 1 ile"


@pytest.mark.parametrize("kw, parca", [
    # DIN yalnız 3LPE: diğer değerler geçerli DIN değerleri (N, 2,2 mm, DN 300) — hata yalnız kaplamadan
    (dict(dis_kaplama="3LPP"), _STD),
    (dict(dis_kaplama="FBE"), _STD),
    (dict(dis_kaplama_standardi="DIN 30670"), _STD),        # bilinmeyen standart
    (dict(dis_kaplama_standardi="ISO 21809-2"), _STD),      # 3LPE'de ISO 21809-2 seçilemez (G)
    (dict(kaplama_sinifi="B"), "kaplama sınıfı"),           # ISO sınıfı DIN'de geçmez
    (dict(kaplama_sinifi=None), "kaplama sınıfı"),
    (dict(kalinlik_sinifi=1), "ikisi birden"),              # eski sınıf alanı DIN'de yok
    (dict(kalinlik_sinifi=1, kaplama_kalinligi=None), "zorunlu"),
    (dict(kaplama_kalinligi=None), "zorunlu"),
    (dict(dn=None), _DN), (dict(dn=0), _DN), (dict(dn=-1), _DN), (dict(dn=True), _DN),
    (dict(dn=300.0), _DN), (dict(dn="300"), _DN), (dict(dn=DN_MAKS + 1), _DN),
    (dict(kaplama_kalinligi=0.005), "en az"), (dict(kaplama_kalinligi=251), "en çok"),
    (dict(kaplama_kalinligi=float("nan")), "pozitif sayı"),
])
def test_din_hatalari(kw, parca):
    with pytest.raises(ValueError, match=f"^Kalem 1: .*{parca}"):
        din(**kw)


@pytest.mark.parametrize("kw", [
    dict(dis_kaplama="3LPE", kaplama_sinifi="B", kaplama_kalinligi=3.2),
    dict(dis_kaplama="FBE"),
    dict(),
])
def test_din_olmayan_kalemde_dn_hata(kw):
    assert kalem(**kw).dn is None
    with pytest.raises(ValueError, match="DN"):
        kalem(dn=300, **kw)


def test_epoksi_kat_gecerli():
    k = kalem(dis_kaplama="FBE", kat_kalinliklari_um=(50, 300))
    assert k.kat_kalinliklari_um == (50, 300)
    j = kalem(dis_kaplama="FBE", kat_kalinliklari_um=[50, 300])     # JSON'dan list gelir
    assert j.kat_kalinliklari_um == (50, 300) and isinstance(j.kat_kalinliklari_um, tuple)
    assert j == k and hash(j) == hash(k)
    assert Kalem(**_dc.asdict(j)) == j
    assert kalem(dis_kaplama="FBE", kat_kalinliklari_um=(350,)).kat_kalinliklari_um == (350,)
    assert kalem(dis_kaplama="FBE", kat_kalinliklari_um=(62.5,)).kat_kalinliklari_um == (62.5,)
    assert kalem(dis_kaplama="FBE", kat_kalinliklari_um=(1, 2, 3, 4, 2000)).kat_kalinliklari_um[-1] == 2000


_YALNIZ = "yalnız FBE kaleminde"
_SAYI = "kat sayısı"
_KAT = "kat kalınlığı en az"
_LISTE = "liste olarak"


@pytest.mark.parametrize("kw, parca", [
    (dict(dis_kaplama="3LPE", kaplama_sinifi="B", kaplama_kalinligi=3.2, kat_kalinliklari_um=(50,)),
     _YALNIZ),
    (dict(kat_kalinliklari_um=(50,)), _YALNIZ),                                  # çıplak
    (dict(dis_kaplama="FBE", kat_kalinliklari_um=()), _SAYI),                    # boş = None demek
    (dict(dis_kaplama="FBE", kat_kalinliklari_um=(50,) * 6), _SAYI),
    (dict(dis_kaplama="FBE", kat_kalinliklari_um=(0,)), _KAT),
    (dict(dis_kaplama="FBE", kat_kalinliklari_um=(50, -5)), _KAT),
    (dict(dis_kaplama="FBE", kat_kalinliklari_um=(float("nan"),)), _KAT),
    (dict(dis_kaplama="FBE", kat_kalinliklari_um=(float("inf"),)), _KAT),
    (dict(dis_kaplama="FBE", kat_kalinliklari_um=(2001,)), _KAT),
    (dict(dis_kaplama="FBE", kat_kalinliklari_um=(True,)), _KAT),
    (dict(dis_kaplama="FBE", kat_kalinliklari_um=("50",)), _KAT),
    (dict(dis_kaplama="FBE", kat_kalinliklari_um=(0.09,)), _KAT),                # alt sınır (V-P7-28)
    (dict(dis_kaplama="FBE", kat_kalinliklari_um=(1e-300,)), _KAT),
    (dict(dis_kaplama="FBE", kat_kalinliklari_um="50"), _LISTE),                # düz değer: tür hatası
    (dict(dis_kaplama="FBE", kat_kalinliklari_um=50), _LISTE),
    (dict(dis_kaplama="FBE", kat_kalinliklari_um=50.0), _LISTE),
])
def test_epoksi_kat_hatalari(kw, parca):
    with pytest.raises(ValueError, match=f"^Kalem 1: .*{parca}"):
        kalem(**kw)


def test_epoksi_kat_alt_siniri_kabul():
    """V-P7-28 kararı (2026-12-02): kat alt sınırı 1 µm (önce 0,1)."""
    from app.itp.dokuman import KAT_KALINLIGI_MIN_UM
    assert KAT_KALINLIGI_MIN_UM == 1
    assert kalem(dis_kaplama="FBE", kat_kalinliklari_um=(1,)).kat_kalinliklari_um == (1,)


def test_epoksi_kat_hata_metinleri_tuple_yazimi_yok():
    """Mesajda ('FBE',) değil 'FBE' (TR ve EN aynı biçim)."""
    from app import dil
    with pytest.raises(ValueError) as e:
        kalem(kat_kalinliklari_um=(50,))
    assert "yalnız FBE kaleminde" in str(e.value) and "('" not in str(e.value)
    try:
        dil.ayarla("en")
        with pytest.raises(ValueError) as e:
            kalem(kat_kalinliklari_um=(50,))
        assert "only to FBE items" in str(e.value) and "('" not in str(e.value)
        with pytest.raises(ValueError) as e:
            kalem(dis_kaplama="FBE", kat_kalinliklari_um=50)
        assert "must be given as a list" in str(e.value)
    finally:
        dil.ayarla("tr")


def test_din_kaleminde_kat_hata():
    with pytest.raises(ValueError, match="Kalem 1"):
        din(kat_kalinliklari_um=(80,))


def test_fbe_katli_kalemde_sinif_ve_mm_hala_yasak():
    with pytest.raises(ValueError, match="verilmez"):
        kalem(dis_kaplama="FBE", kat_kalinliklari_um=(350,), kaplama_kalinligi=0.35)


def test_eski_kayit_sozlugu_yeni_alanlar_none():
    eski = dict(no=1, psl="PSL 2", grade="X52M", D=323.9, t=7.9, boy_m=12, miktar_m=1000,
                amac="doğalgaz", dis_kaplama="3LPE", ic_kaplama="çıplak", kaplama_sinifi="B",
                kalinlik_sinifi=2, kaplama_kalinligi=None)
    k = Kalem(**eski)
    assert (k.dis_kaplama_standardi, k.dn, k.kat_kalinliklari_um) == (None, None, None)
    assert k == kalem(dis_kaplama="3LPE", kaplama_sinifi="B", kalinlik_sinifi=2)


def test_din_siniflari_veriyle_ayni():
    from app.itp.dokuman import DIN_SINIFLARI
    from app.itp.veri import din30670 as DIN
    assert DIN_30670 == DIN.P
    assert DIN_SINIFLARI == tuple(r[1] for r in DIN.SINIFLAR)
