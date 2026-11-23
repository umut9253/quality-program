# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Antigravity 5d1-VK raporu (2026-11-17) bulgu dogrulamalari: BULGU-01/03/07/09/10/13/15/16/17/18."""
import pytest

from app.itp import sartname as S
from app.itp.dokuman import Baslik, Kalem
from app.itp.olustur import olustur
from app.itp.uygula import CakismaSorusu, uygula

FIRMA = "ÖRNEK FİRMA"
BASLIK = Baslik("KP-1", "0", "B", "06.11.2026", "M", "P", "S", "QE", "QM", "GM")
K1 = Kalem(no=1, psl="PSL 2", grade="X65M", D=406.4, t=8.7, boy_m=12, miktar_m=650,
           amac="doğalgaz")


def kp():
    return olustur("kp_ciplak", BASLIK, [K1], firma=FIRMA)


def _ek(id_, kontrol, kabul, etki="ek"):
    satir = {a: {"tr": "", "en": ""} for a in S.SATIR_ALANLARI}
    satir["karakteristik"] = {"tr": "Kar", "en": "Char"}
    satir["kabul"] = {"tr": kabul, "en": kabul + " EN"}
    return {"id": id_, "kontrol": kontrol, "grup": "", "kaynak": "Md. 5.2", "tur": "ek_satir",
            "satir": satir, "yeni_bolum": None, "etki": etki}


def _uyg(id_, kontrol):
    return {"id": id_, "kontrol": kontrol, "grup": "", "kaynak": "Md. 9", "tur": "uygulanmaz",
            "gerekce": {"tr": "Gerekmez", "en": "Gerekmez EN"}}


def _kayit(maddeler, tur, ad):
    v = dict(S.kayit_kur("KURUM", ad, tur), rev="1", rev_sira=0, durum=S.YURURLUKTE, no="",
             gruplar=[], maddeler=list(maddeler))
    S.tutarlilik_kontrol(v)
    return v


def test_bulgu01_uygulanmaz_hedefe_tasinan_cakisan_madde_soru_uretmez():
    k1 = _kayit([_uyg("m1", "et_kalinligi")], "genel", "Genel")
    k2 = _kayit([_ek("m1", "bobin_kabul", "A", etki="yerine")], "ozel", "Ozel A")
    k3 = _kayit([_ek("m1", "bobin_kabul", "B", etki="yerine")], "ozel", "Ozel B")
    secim = [{"id": i, "gruplar": []} for i in (1, 2, 3)]
    try:
        d = uygula(kp(), secim, {1: k1, 2: k2, 3: k3})
    except CakismaSorusu as e:      # eski kod: satir zaten uygulanmaz, soru gereksiz
        pytest.fail(f"gereksiz soru: {e}")
    assert [n.tur for n in d.notlar] == ["ezildi", "ezildi"]


# ── BULGU-03 / BULGU-10: bozuk mandrel girdisi sessiz yanlis deger yazmaz ──
import dataclasses
import importlib.util
from pathlib import Path

from app.itp import kayit as R
from app.itp import tablet as T
from app.itp.karar import mandrel_karari_yaz, mandrel_kararlari

_spec = importlib.util.spec_from_file_location(
    "ornek_cikti", Path(__file__).resolve().parent.parent / "tools" / "ornek_cikti.py")
O = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(O)


def _ozel(karar="anlasma", deger=None, D=114.3, t=8.0, grade="X65M"):
    return {"kontrol": "kilavuzlu_bukme", "sutun": "mandrel", "kaynak": "siparis", "madde": None,
            "kalem": {"D": D, "t": t, "grade": grade}, "karar": karar, "deger": deger}


def _supheli(ozel):
    kalem = dataclasses.replace(O.KURUM_AS[0], D=114.3, t=8.0)
    v = R.kayit_kur("kp_ciplak", dataclasses.replace(O.KURUM_AS_BASLIK, dokuman_no="QP-9"), [kalem])
    return dict(v, siparis_ozel=ozel)


def _eksik_deger():
    o = _ozel("anlasma")
    del o["deger"]
    return o


_BOZUK_MANDREL = [
    _ozel("deger", 0), _ozel("deger", -5), _ozel("deger", False), _ozel("deger", True),
    _ozel("deger", 100.5), _ozel("deger", float("nan")), _ozel("deger", float("-inf")),
    _ozel("deger", "100"), _ozel("deger", None), _ozel("deger", [100]), _ozel("belki"),
    _ozel("anlasma", 100), dict(_ozel(), kalem=None), dict(_ozel(), kalem=[1]),
    dict(_ozel(), kalem={"D": 114.3}),
]


def test_bulgu10_eksik_deger_anahtari_anlasma_hesapta_gecerli():
    # kural: anlasma/hesap'ta deger None ya da yok; okuma yolu KeyError vermez
    for karar in ("anlasma", "hesap"):
        o = _ozel(karar)
        del o["deger"]
        R.tutarlilik_kontrol(dict(taslak_veri(), siparis_ozel=[o]))
        assert mandrel_kararlari([o]) == {(114.3, 8.0, "X65M"): (karar, None)}
        d = R.dokuman_uret(_supheli([o]), "F")
        assert d is not None


def taslak_veri():
    return R.kayit_kur("kp_ciplak", dataclasses.replace(O.KURUM_AS_BASLIK, dokuman_no="QP-8"), O.KURUM_AS)


@pytest.mark.parametrize("o", _BOZUK_MANDREL, ids=repr)
def test_bulgu03_bozuk_mandrel_girdisi_okuma_yolunda_anlasilir_hata(o):
    v = _supheli([o])
    with pytest.raises(ValueError, match="mandrel"):
        R.dokuman_uret(v, "F")
    with pytest.raises(ValueError):
        mandrel_kararlari([o])
    d = T.detay(dict(v, _id=1), "F", {})          # tablet: kayit bilgisi doner, onizleme hatasi
    assert d["onizleme"] is None and "mandrel" in d["onizleme_hatasi"]


def test_bulgu10_mandrel_karari_yaz_bozuk_girdide_cokmez():
    yeni = mandrel_karari_yaz([dict(_ozel(), kalem=None), 7], 114.3, 8.0, "X65M", "anlasma", None)
    assert len(yeni) == 3 and yeni[-1]["karar"] == "anlasma"


# ── BULGU-09 / BULGU-18: uygula._satira ──
from app.itp.dokuman import Metin
from app.itp.uygula import CeviriSorusu


def _satirlar(d, kontrol):
    return [s for b in d.bolumler for s in b.satirlar if s.kontrol == kontrol]


def _itp():
    return olustur("itp_en", BASLIK, [K1], firma=FIRMA)


def _duz(kontrol, satir, en):
    return {"kontrol": kontrol, "sutun": "kabul", "metin": {"tr": "", "en": en},
            "kaynak": "siparis", "madde": None, "satir": satir, "sira": 0}


def test_bulgu09_bos_standart_govdede_standart_sapmaz():
    # "Sampling" kabulu yalniz atif: standart govde bos. Ek sonra duzeltme: tum izlerde standart "".
    eski = _satirlar(_itp(), "numune_alma")[0]
    assert len(eski.kabul) == 1
    k = _kayit([_ek("m1", "numune_alma", "Cert 3.1")], "genel", "G")
    s = _satirlar(uygula(_itp(), [{"id": 1, "gruplar": []}], {1: k},
                         [_duz("numune_alma", eski.karakteristik, "New text")]), "numune_alma")[0]
    assert [i.standart for i in s.izler if i.sutun == "kabul"] == ["", ""]


def test_bulgu09_gomulu_atif_sartname_metninden_gelirse_sahte_kayip_notu_yok():
    # sartnamenin yerine metni gomulu "Ş.9 ..." atif icerir; duzeltme onu degistirir: standart
    # kabul metninden atif kaybolmadi, "atif_kaybi" notu uretilmez
    k = _kayit([_ek("m1", "form_verme", "Per Ş.9 clause 2 applies", etki="yerine")], "genel", "G")
    hedef = _satirlar(kp(), "form_verme")[0].karakteristik
    oz = [{"kontrol": "form_verme", "sutun": "kabul", "metin": {"tr": "Yeni", "en": "Yeni"},
           "kaynak": "siparis", "madde": None, "satir": hedef, "sira": 0}]
    d = uygula(kp(), [{"id": 1, "gruplar": []}], {1: k}, oz)
    assert [n.tur for n in d.notlar if n.tur == "atif_kaybi"] == []


def test_bulgu18_ek_sart_noktalivirgul_ayrik_parcayla_ayniysa_sahte_zaten_var_yok():
    k = _kayit([_ek("m1", "form_verme", "X-1; Y-2"), _ek("m2", "form_verme", "Y-2")],
               "genel", "G")
    d = uygula(kp(), [{"id": 1, "gruplar": []}], {1: k})
    assert [n.tur for n in d.notlar] == []


# ── BULGU-07 / BULGU-15 / BULGU-13 / BULGU-16 ──
from app.itp.hesap import basinc_yuvarla, excel_round
from app.itp.karar import basinc_iki_ondalik
from app.itp.yer_tutucu import sayi


@pytest.mark.parametrize("x", [float("inf"), float("-inf"), float("nan"), 1e28, 1e100, 1e308])
def test_bulgu07_15_yuvarlama_anlasilir_hata(x):
    for f in (excel_round, basinc_yuvarla, lambda v: sayi(v, "tr")):
        with pytest.raises(ValueError, match="yuvarlanamaz"):
            f(x)


def test_bulgu07_15_normal_yuvarlama_degismedi():
    assert [excel_round(x) for x in (0.005, 1.005, 2.675, -0.005, 1e21)] == [
        0.01, 1.01, 2.68, -0.01, 1e21]
    assert [basinc_yuvarla(x) for x in (0.5, 1.5, 2.5, 162.5, 163.5)] == [0, 2, 2, 162, 164]
    assert str(basinc_yuvarla(-0.5)) == "0.0"            # -0.0 olmaz


@pytest.mark.parametrize("mm", [1e100, 1e308, 1001, 250.01, 1e-5, 0.009])
def test_bulgu07_13_kaplama_mm_gercekci_aralik_disi_reddedilir(mm):
    with pytest.raises(ValueError, match="kaplama kalınlığı"):
        dataclasses.replace(O.KURUM_AS[0], dis_kaplama="3LPE", kaplama_sinifi="B", kalinlik_sinifi=None,
                            kaplama_kalinligi=mm)


@pytest.mark.parametrize("mm", [0.01, 3.5, 250])
def test_bulgu07_13_kaplama_mm_sinirlar_gecerli(mm):
    dataclasses.replace(O.KURUM_AS[0], dis_kaplama="3LPE", kaplama_sinifi="B", kalinlik_sinifi=None,
                        kaplama_kalinligi=mm)


def test_bulgu16_nfd_kurum_as_taninir():
    assert basinc_iki_ondalik([], {}, "KURUM_AS\u0327") is True
    assert basinc_iki_ondalik([], {}, "KURUM_AŞ") is True
    assert basinc_iki_ondalik([], {}, "KURUM_AŞAŞ") is False


# ── BULGU-17: test bosluklari ──
from app.itp.veri import api5l_47 as API


def _p_sutunu(d):
    for b in d.bolumler:
        for s in b.satirlar:
            for p in s.kabul:
                if getattr(p, "basliklar", ()) and p.basliklar[-1] == "P (bar)":
                    return [r[-1] for r in p.satirlar]
    raise AssertionError("test basinci tablosu yok")


def test_bulgu17_p_hucresi_tam_sayi_yazimi_yuvarlama_adimina_bagli():
    # yer_tutucu._p_hucre sayi(..., 0) kullanir: yalniz adim 1 bar iken (0,1 MPa) gizli ROUND_HALF_UP
    # devreye girmez. Adim degisirse bu test kirilir ve _p_hucre elden gecirilmeli.
    assert API.PARAMETRELER["hidro_yuvarlama_mpa"] * 10 == 1


def test_bulgu17_musteri_degisince_basinc_yazimi_degisir_ve_yarim_cifte_yuvarlanir():
    tam = _p_sutunu(olustur("kp_ciplak", BASLIK, [K1], firma=FIRMA, basinc_iki_ondalik=False))
    iki = _p_sutunu(olustur("kp_ciplak", BASLIK, [K1], firma=FIRMA, basinc_iki_ondalik=True))
    assert "," not in tam[0].split(" ")[0] and "," in iki[0].split(" ")[0]
    assert basinc_iki_ondalik([], {}, "KURUM_AŞ") and not basinc_iki_ondalik([], {}, "Başka Kurum")


@pytest.mark.parametrize("x, beklenen", [(0, 0), (0.5, 0), (1.5, 2), (2.5, 2), (3.5, 4),
                                         (162.5, 162), (163.5, 164), (0.4999, 0), (0.5001, 1)])
def test_bulgu17_basinc_yuvarla_yarim_degerler(x, beklenen):
    assert basinc_yuvarla(x) == beklenen
