# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""app/itp/tablet.py: tablet için salt okunur ITP/KP görünümü (Plan 5d-1). Qt'siz, sunucusuz."""
import dataclasses
import importlib.util
import io
import json
from pathlib import Path

import openpyxl
import pytest

from app.firma import Firma
from app.itp import kayit as R
from app.itp import sartname as S
from app.itp import tablet as T

FIRMA = Firma("ÖRNEK FİRMA")

_YOL = Path(__file__).resolve().parent.parent / "tools" / "ornek_cikti.py"
_spec = importlib.util.spec_from_file_location("ornek_cikti", _YOL)
O = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(O)


def taslak(no="QP-1", rev="0", sablon="kp_ciplak", kalemler=None, **kw):
    b = dataclasses.replace(O.KURUM_AS_BASLIK, dokuman_no=no, rev=rev)
    return R.kayit_kur(sablon, b, kalemler or O.KURUM_AS, **kw)


def aktarilmis(v):
    return R.aktarim_kaydi(v, R.dokuman_uret(v, firma=FIRMA.ad))


def onayli(v):
    return R.onayla(v, "05.11.2026", "yazı 1", "ali", firma=FIRMA.ad)


def _sartname(maddeler):
    v = dict(S.kayit_kur("KURUM", "Test Şartnamesi", "genel"), rev="1", durum=S.YURURLUKTE,
             maddeler=maddeler)
    S.tutarlilik_kontrol(v)
    return v


def _ek(id_, kontrol, kabul, etki="ek"):
    satir = {a: {"tr": "", "en": ""} for a in S.SATIR_ALANLARI}
    satir["karakteristik"] = {"tr": "Kar", "en": "Char"}
    satir["kabul"] = {"tr": kabul, "en": kabul}
    return {"id": id_, "kontrol": kontrol, "grup": "", "kaynak": "Md. 5.2", "tur": "ek_satir",
            "satir": satir, "yeni_bolum": None, "etki": etki}


# ── özet / liste ──
def test_ozet_alanlari_ve_buyuk_alanlar_gonderilmez():
    v = onayli(aktarilmis(taslak()))
    o = T.ozet(dict(v, _id=7, _surum=3))
    assert o["_id"] == 7 and (o["no"], o["rev"], o["durum"]) == ("QP-1", "0", R.ONAYLI)
    assert o["durum_metni"] == "🔒 Onaylı (05.11.2026)"
    assert (o["sablon"], o["format"]) == ("kp_ciplak", "KP")
    assert o["musteri"] == O.KURUM_AS_BASLIK.musteri and o["proje"] == O.KURUM_AS_BASLIK.proje
    assert o["kalem_sayisi"] == len(O.KURUM_AS) and o["excel"] is True
    assert "goruntu" not in o and "son_aktarim" not in o and "siparis_ozel" not in o
    json.dumps(o)


def test_ozet_excel_bayragi():
    assert T.ozet(dict(taslak(), _id=1))["excel"] is False           # hiç aktarılmamış taslak
    assert T.ozet(dict(aktarilmis(taslak()), _id=1))["excel"] is True
    assert T.ozet(dict(taslak(sablon="itp_en", kalemler=O.ORNEK), _id=1))["format"] == "ITP"


def test_liste_arama_turkce_harf_katlamali():
    kayitlar = [dict(taslak("KP-ÖRNEK-İ1"), _id=1), dict(taslak("ITP-2"), _id=2)]
    assert [o["_id"] for o in T.liste(kayitlar, "")] == [1, 2]
    assert [o["_id"] for o in T.liste(kayitlar, "örnek-i1")] == [1]
    assert [o["_id"] for o in T.liste(kayitlar, O.KURUM_AS_BASLIK.musteri.lower()[:4])] == [1, 2]
    assert T.liste(kayitlar, "yok-boyle") == []


# ── detay / önizleme ──
def test_detay_taslak_onizleme():
    d = T.detay(dict(taslak(), _id=4), FIRMA.ad, {})
    assert d["_id"] == 4 and d["onizleme_hatasi"] is None
    assert d["baslik"]["dokuman_no"] == "QP-1" and len(d["kalemler"]) == len(O.KURUM_AS)
    assert d["sartnameler"] == ""
    oz = d["onizleme"]
    gercek = R.dokuman_uret(taslak(), firma=FIRMA.ad)
    assert [b["no"] for b in oz["bolumler"]] == [b.no for b in gercek.bolumler]
    assert sum(len(b["satirlar"]) for b in oz["bolumler"]) == sum(len(b.satirlar)
                                                                 for b in gercek.bolumler)
    s = oz["bolumler"][0]["satirlar"][0]
    assert set(s) == {"no", "isaret", "aktivite", "karakteristik", "spec", "sorumlu", "frekans",
                      "kayit", "denetim", "uygulanmaz", "izler", "kabul"}
    turler = {p["tur"] for b in oz["bolumler"] for x in b["satirlar"] for p in x["kabul"]}
    assert turler <= {"metin", "tablo", "elle"} and {"metin", "tablo"} <= turler
    json.dumps(d)


def test_detay_tablo_parcasi_baslik_ve_satirlar():
    d = T.detay(dict(taslak(), _id=1), FIRMA.ad, {})
    tablo = next(p for b in d["onizleme"]["bolumler"] for s in b["satirlar"] for p in s["kabul"]
                 if p["tur"] == "tablo")
    assert tablo["basliklar"] and all(len(r) == len(tablo["basliklar"]) for r in tablo["satirlar"])


def test_detay_sartnameli_iz_isaret_not_ve_uygulanmaz():
    kayitlar = {5: _sartname([
        _ek("m1", "et_kalinligi", "Ek şart"),
        {"id": "m2", "kontrol": "kutle", "grup": "", "kaynak": "Md. 9", "tur": "uygulanmaz",
         "gerekce": {"tr": "Gerekmez", "en": "Not required"}},
        _ek("m3", "kaplama_hat_girisi", "x")])}                # KP çıplakta satırı yok: not
    v = taslak(sartnameler=[{"id": 5, "gruplar": []}])
    d = T.detay(dict(v, _id=1), FIRMA.ad, kayitlar)
    assert d["sartnameler"] == "Test Şartnamesi Rev. 1"
    satirlar = [s for b in d["onizleme"]["bolumler"] for s in b["satirlar"]]
    ekli = next(s for s in satirlar if s["isaret"] == "+")
    assert any("Md. 5.2" in iz for iz in ekli["izler"])
    uygulanmaz = [s for s in satirlar if s["uygulanmaz"]]
    assert uygulanmaz and all(s["isaret"] == "⊘" and s["uygulanmaz"] == "Gerekmez"
                              for s in uygulanmaz)
    (n,) = d["onizleme"]["notlar"]
    assert n["tur"] == "karsiligi_yok" and n["tur_adi"] == "karşılığı yok" and "Md. 5.2" in n["metin"]


def test_detay_kilitli_goruntuden():
    v = aktarilmis(taslak())
    gonderilen = R.dokuman_uret(v, firma=FIRMA.ad)
    v = R.girdileri_guncelle(v, "kp_kaplama", R.girdiler(v)[1], O.KURUM_AS_KAPLAMA, False)
    d = T.detay(dict(onayli(v), _id=1), FIRMA.ad, {})
    assert len(d["onizleme"]["bolumler"]) == len(gonderilen.bolumler)   # müşteriye giden


@pytest.mark.parametrize("bozucu, parca", [
    (lambda v: dict(v, sartnameler=[{"id": 99, "gruplar": []}]), "bulunamadı"),
    (lambda v: dict(v, kalemler=[dict(v["kalemler"][0], D=5000.0)]), "5000"),
])
def test_detay_onizleme_uretilemezse_mesaj_doner(bozucu, parca):
    d = T.detay(dict(bozucu(taslak()), _id=1), FIRMA.ad, {})
    assert d["onizleme"] is None and parca in d["onizleme_hatasi"]
    assert d["baslik"]["dokuman_no"] == "QP-1"                         # bilgiler yine gelir


def test_detay_firma_adi_yoksa_mesaj():
    d = T.detay(dict(taslak(), _id=1), "", {})
    assert d["onizleme"] is None and "Firma adı" in d["onizleme_hatasi"]


# ── Excel ──
def _oku(bayt):
    return openpyxl.load_workbook(io.BytesIO(bayt))


def test_excel_kilitli_goruntuden():
    ad, bayt = T.excel(onayli(aktarilmis(taslak("QP/1:A"))), FIRMA)
    assert ad == "QP-1-A_Rev0.xlsx"
    assert _oku(bayt).worksheets[0].max_row > 8


def test_excel_taslakta_son_aktarim():
    v = aktarilmis(taslak())
    v = R.girdileri_guncelle(v, "itp_en", R.girdiler(v)[1], O.ORNEK, False)   # sonradan değişti
    ad, bayt = T.excel(v, FIRMA)
    assert _oku(bayt).sheetnames == ["Kalite Planı"]                      # müşteriye giden KP


def test_excel_aktarilmamis_taslak_reddedilir():
    with pytest.raises(T.ExcelYok, match="masaüstü"):
        T.excel(taslak(), FIRMA)


def test_excel_dosya_adi_yalniz_guvenli_karakter():
    v = onayli(aktarilmis(taslak('KP ÖRNEK "1"\r\n', rev="A/1")))
    ad, __ = T.excel(v, FIRMA)
    assert ad == "KP--RNEK--1-_RevA-1.xlsx"


# ── doğrulama ajanı bulguları (2026-11-11) ──
def test_liste_bozuk_kayit_digerlerini_engellemez():
    saglam = dict(taslak("QP-1"), _id=1)
    bozuklar = [{"_id": 2, "no": "BOZUK-1", "rev": "0"},                       # alanlar eksik
                dict(taslak("BOZUK-2"), _id=3, baslik="metin"),                # başlık sözlük değil
                dict(taslak("BOZUK-3"), _id=4, kalemler=None),
                dict(taslak("BOZUK-4"), _id=5, durum="onayli", onay="metin")]
    out = T.liste([saglam] + bozuklar)
    assert [o["_id"] for o in out] == [1, 2, 3, 4, 5]
    assert out[0]["durum"] == "taslak"
    for o in out[1:]:
        assert o["durum"] == "bozuk" and o["excel"] is False and "bozuk" in o["durum_metni"].lower()
        assert o["no"].startswith("BOZUK-")
    json.dumps(out)


@pytest.mark.parametrize("bozucu", [
    lambda v: dict(v, kalemler=[{"no": 1}]),                                   # Kalem(**k) TypeError
    lambda v: dict(v, baslik={"dokuman_no": "QP-1"}),                          # Baslik(**b) TypeError
])
def test_detay_bozuk_girdide_bilgiler_doner_onizleme_mesaj(bozucu):
    d = T.detay(dict(bozucu(taslak()), _id=1), FIRMA.ad, {})
    assert d["onizleme"] is None and d["onizleme_hatasi"]
    assert d["no"] == "QP-1"


def test_detay_ici_bozuk_kilit_goruntusunde_mesaj():
    v = onayli(aktarilmis(taslak()))
    v = dict(v, goruntu=dict(v["goruntu"], bolumler=5))
    d = T.detay(dict(v, _id=1), FIRMA.ad, {})
    assert d["onizleme"] is None and d["onizleme_hatasi"]


def test_excel_goruntusuz_kilitli_kayitta_taslak_denmez():
    v = dict(onayli(aktarilmis(taslak())), goruntu=None)
    with pytest.raises(T.ExcelYok) as e:
        T.excel(v, FIRMA)
    assert "taslak" not in str(e.value).lower() and "görüntü" in str(e.value)


def test_dosya_adi_uzunluk_siniri():
    ad = T.dosya_adi(dict(taslak("A" * 5000), rev="B" * 5000))
    assert len(ad) <= 120 and ad.endswith(".xlsx")


# ── V-K-1: önizleme test basıncı yazımı ──
def _tablet_basinclar(d):
    return [r[-1] for b in d["onizleme"]["bolumler"] for s in b["satirlar"] for p in s["kabul"]
            if p["tur"] == "tablo" and p["basliklar"][-1] == "P (bar)" for r in p["satirlar"]]


def test_detay_basinc_tam_sayi_ve_kurum_as_iki_ondalik():
    d = T.detay(dict(taslak(), _id=1), FIRMA.ad, {})
    assert d["onizleme_hatasi"] is None
    assert all("," not in p.split(" ")[0] for p in _tablet_basinclar(d))
    v = taslak()
    v["baslik"] = dict(v["baslik"], musteri="KURUM_AŞ")
    d = T.detay(dict(v, _id=1), FIRMA.ad, {})
    assert any("," in p.split(" ")[0] for p in _tablet_basinclar(d))


# ── V-K-2b: tablet mandrel sorusu sormaz ──
def _supheli_tablet(**kw):
    return taslak(kalemler=[dataclasses.replace(O.KURUM_AS[0], D=114.3, t=8.0)], **kw)


def test_vk2b_tablet_cevapsizda_onizleme_hatasi():
    d = T.detay(dict(_supheli_tablet(), _id=1), FIRMA.ad, {})
    assert d["onizleme"] is None and "mandrel" in d["onizleme_hatasi"]


def test_vk2b_tablet_cevapliada_anlasmaya_bagli():
    ozel = {"kontrol": "kilavuzlu_bukme", "sutun": "mandrel", "kaynak": "siparis", "madde": None,
            "kalem": {"D": 114.3, "t": 8.0, "grade": "X65M"}, "karar": "anlasma", "deger": None}
    d = T.detay(dict(_supheli_tablet(siparis_ozel=[ozel]), _id=1), FIRMA.ad, {})
    assert d["onizleme_hatasi"] is None
    metin = json.dumps(d["onizleme"], ensure_ascii=False)
    assert "anlaşmaya bağlı" in metin


# ── Antigravity 5d1-VK raporu (2026-11-17) ──
def test_ag_vk04_arama_metin_olmayan_alanli_bozuk_kayitta_dusmez():
    bozuk = dict(taslak("QP-2"), _id=2, no=12345)
    bozuk["baslik"] = dict(bozuk["baslik"], musteri=999, proje=["x"])
    out = T.liste([dict(taslak("QP-1"), _id=1), bozuk], "QP")
    assert [o["_id"] for o in out] == [1]
    assert [o["_id"] for o in T.liste([bozuk], "12345")] == [2]


def test_ag_vk05_excel_bozuk_goruntu_turu_kayit_bozuk_olur():
    v = onayli(aktarilmis(taslak()))
    v = dict(v, goruntu={"__tur": ["Dokuman"]})            # unhashable → TypeError
    with pytest.raises(T.KayitBozuk):
        T.excel(v, FIRMA)


# ── V-M-14 (2026-11-20): tablette müşterinin güncel kart adı + belgede notu; iletişim çıkmaz ────
KART = {1: {"ad": "YENİ AD A.Ş.", "telefon": "0555 000 11 22", "eposta": "x@y.z", "adres": "Gizli Cd. 1"}}


def _kilitli(musteri_id=1, eski=None):
    v = onayli(aktarilmis(taslak(musteri_id=musteri_id)))
    return dict(v, _id=7, _surum=1) if eski is None else dict(
        v, baslik=dict(v["baslik"], musteri=eski), _id=7, _surum=1)


def test_ozet_kilitli_kayitta_guncel_ad_ve_belgede_notu():
    o = T.ozet(_kilitli(eski="ESKİ AD"), KART)
    assert o["musteri"] == "YENİ AD A.Ş." and o["musteri_belgede"] == "ESKİ AD"


def test_ozet_ad_ayniysa_taslakta_ve_kart_yokken_not_bos():
    ayni = {1: {"ad": O.KURUM_AS_BASLIK.musteri}}
    assert T.ozet(_kilitli(), ayni)["musteri_belgede"] == ""
    assert T.ozet(dict(taslak(musteri_id=1), _id=1), ayni)["musteri_belgede"] == ""
    o = T.ozet(_kilitli(eski="ESKİ AD"), {})                     # kart yok: kayıttaki ad, sessiz boş yok
    assert (o["musteri"], o["musteri_belgede"]) == ("ESKİ AD", "")
    o = T.ozet(_kilitli(eski="ESKİ AD"))                         # kartlar verilmedi
    assert (o["musteri"], o["musteri_belgede"]) == ("ESKİ AD", "")


def test_ozet_bosluktan_ibaret_belgede_adi_bos_gider():
    """Kayıttaki ad yalnız boşluktan oluşuyorsa tablet "(belgede: )" yerine boş not gösterir."""
    o = T.ozet(_kilitli(eski="   "), KART)
    assert o["musteri"] == "YENİ AD A.Ş." and o["musteri_belgede"] == ""


def test_ozet_ve_detay_iletisim_bilgisi_ve_belge_degismez():
    k = _kilitli(eski="ESKİ AD")
    o = T.ozet(k, KART)
    d = T.detay(k, FIRMA.ad, {}, KART)
    for cikti in (json.dumps(o), json.dumps(d, default=str)):
        assert "0555" not in cikti and "x@y.z" not in cikti and "Gizli" not in cikti
    assert d["musteri"] == "YENİ AD A.Ş." and d["musteri_belgede"] == "ESKİ AD"
    assert d["baslik"]["musteri"] == "ESKİ AD" and k["baslik"]["musteri"] == "ESKİ AD"   # S4


def test_liste_arama_guncel_ve_belgedeki_adla_bulur():
    kayitlar = [_kilitli(eski="ESKİ AD")]
    assert len(T.liste(kayitlar, "yeni ad", KART)) == 1
    assert len(T.liste(kayitlar, "eski ad", KART)) == 1
    assert T.liste(kayitlar, "baska", KART) == []


def test_tablet_istemci_aramasi_belgedeki_adi_da_arar():
    """ORTA-3 (2026-11-20): istemci tarafı arama (tablet/web/app.js, itpSayfasi) `musteri_belgede`
    alanına da bakar; JS test altyapısı olmadığından kaynak denetimi + sunucu yanıtında alanın var
    olması (yukarıdaki testler) birlikte güvence verir."""
    js = (Path(__file__).resolve().parent.parent / "tablet" / "web" / "app.js").read_text(encoding="utf-8")
    assert "eslesir(q, [k.no, k.rev, k.musteri, k.musteri_belgede" in js



def test_vm31_tablet_ozel_adli_taslak_kart_adi_belgede_notu_ve_kurum_as_karttan():
    """V-M-31: taslakta özel belge adı tablette "musteri_belgede" olarak gelir (iletişim çıkmaz);
    KURUM_AŞ iki ondalık kuralı kart adına bakar (masaüstüyle aynı)."""
    kart = {1: {"ad": "KURUM_AŞ A.Ş."}}
    ad = "BORU HATLARI İLE PETROL TAŞIMA A.Ş."
    v = taslak(musteri_id=1, musteri_ozel_ad=ad)
    v["baslik"] = dict(v["baslik"], musteri=ad)
    d = T.detay(dict(v, _id=1), FIRMA.ad, {}, kart)
    assert (d["musteri"], d["musteri_belgede"]) == ("KURUM_AŞ A.Ş.", ad)
    assert any("," in p.split(" ")[0] for p in _tablet_basinclar(d))
    d = T.detay(dict(v, _id=1), FIRMA.ad, {}, KART)                     # kart KURUM_AŞ değil
    assert all("," not in p.split(" ")[0] for p in _tablet_basinclar(d))
    assert "0555" not in json.dumps(d, default=str)


def test_vm40_o2_bagli_kilitli_kayitta_ozel_ad_ve_sonraki_rev_metni_tablet_jsonunda_yok():
    """V-M-40: O-2 ile bağlanan kilitli kaydın saklanan sonraki rev adı (musteri_ozel_ad) yalnız
    masaüstünde görünür; tablet liste ve detay JSON'u onu ve "sonraki rev" metnini taşımaz."""
    kartlar = {1: {"ad": "YENİ AD A.Ş.", "durum": "aktif"}}
    ozel = "Kurum_b / Gizli Özel Ad Ltd."
    k = R.musteri_bagla(_kilitli(musteri_id=None, eski=""), 1, kartlar, ozel, "eski kayıt")
    assert k["musteri_ozel_ad"] == ozel and k["baslik"]["musteri"] == ""
    k = dict(k, _id=7, _surum=1)
    cikti = [json.dumps(T.liste([k], "", kartlar), default=str, ensure_ascii=False),
             json.dumps(T.detay(k, FIRMA.ad, {}, kartlar), default=str, ensure_ascii=False)]
    for c in cikti:
        assert "YENİ AD A.Ş." in c                                        # kart adı gelir
        assert "Gizli" not in c and "Kurum_b" not in c
        assert "sonraki rev" not in c and "musteri_ozel_ad" not in c


@pytest.mark.parametrize("kalemler", ["ABC", {"no": 1}, 5])
def test_d_d2_kalemler_liste_degilse_kayit_bozuk(kalemler):
    """D-D2 (denetim 2026-11-22): kalemler liste değilse (metin / sözlük gibi len'i olan değerler
    dahil) kayıt bozuk sayılır: listede "bozuk" satırı, ayrıntıda KayitBozuk (sunucuda 409)."""
    v = dict(taslak("QP-1"), _id=1, kalemler=kalemler)
    out = T.liste([v])
    assert out[0]["durum"] == "bozuk" and out[0]["kalem_sayisi"] == 0
    with pytest.raises(T.KayitBozuk):
        T.detay(v, FIRMA.ad, {})


def test_3p_onizleme_denetim_listesi_konumlu():
    v = taslak(siparis_ozel=[{"kontrol": "et_kalinligi", "sutun": "denetim_ucuncu",
                              "metin": {"tr": "W", "en": "W"}, "kaynak": "siparis", "madde": None,
                              "satir": "Et kalınlığı", "sira": 0}])
    o = T.onizleme(R.dokuman_uret(v, firma=FIRMA.ad))
    s = next(s for b in o["bolumler"] for s in b["satirlar"] if s["karakteristik"] == "Et kalınlığı")
    assert len(s["denetim"]) == 3 and s["denetim"][1:] == ["W", ""] and s["denetim"][0]


def test_3p_app_js_denetim_konumlu_etiketli():
    js = (Path(__file__).resolve().parent.parent / "tablet" / "web" / "app.js").read_text(encoding="utf-8")
    assert 's.denetim.filter(Boolean)' not in js
    for parca in ('[t("Firma denetimi"), s.denetim[0]]', '[t("3rd Party"), s.denetim[1]]',
                  '[t("Müşteri denetimi"), s.denetim[2]]'):
        assert parca in js
