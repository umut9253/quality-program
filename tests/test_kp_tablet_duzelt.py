# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Kod partisi I (2026-12-09), V-ON-13 (= V-5d2-18 değişikliği): tablette ITP / KP satır hücreleri
(kabul, frekans, denetim...) düzenlenebilir. Kural masaüstü «Hücreyi düzelt» ile ortak
(siparis_secim.duzeltme_sonucu / duzeltme_yaz / satir_hedefi); sunucu aynı doğrulamayı yapar.
Geçici veritabanı + test sunucusu (gerçek data/ ve gerçek tablet sunucusu değil)."""
import pytest

from app.itp import denetim_kodu as DK
from app.itp import duzenleme as DZ
from app.itp import siparis_secim as SS
from test_itp_duzenleme import FIRMA, KARTLAR, form, oku
from test_sunucu import giris, iste, itp_ortam, ortam  # noqa: F401  (fikstürler)
from test_sunucu_itp_duzenleme import _durum, _form, _kayit


def ortam_():
    return DZ.Ortam(firma=FIRMA, sartnameler={}, musteriler=KARTLAR)


# ── ortak kural (masaüstü penceresi ve sunucu) ────────────────────────
@pytest.mark.parametrize("sutun, metin, ilk, kw, beklenen", [
    ("kabul", " Yeni ", "Eski", {}, "Yeni"),
    ("kabul", "Eski ", "Eski", {}, None),                         # değişiklik yok
    ("denetim_ucuncu", "r, w", "", {}, "W/R"),                    # V-3P-4 tek biçim
    ("denetim_ucuncu", "W/R", "W/R", {}, None),
    ("denetim_ucuncu", "", "W", {"yok": True}, ""),               # açık «Denetim yok»
    ("denetim_musteri", "", "", {"yok": True, "zaten_yok": True}, None),
])
def test_duzeltme_sonucu(sutun, metin, ilk, kw, beklenen):
    assert SS.duzeltme_sonucu(sutun, metin, ilk, **kw) == beklenen


@pytest.mark.parametrize("sutun, metin, ilk, kw, parca", [
    ("kabul", "  ", "Eski", {}, "boş"),
    ("kabul", "a [tablo] b", "Eski", {}, "[tablo]"),
    ("denetim_ucuncu", "ZZ", "", {}, "Geçersiz denetim kodu"),
    ("frekans", "", "Her boru", {"yok": True}, "Denetim yok"),
])
def test_duzeltme_sonucu_hatalari(sutun, metin, ilk, kw, parca):
    with pytest.raises(SS.DuzeltmeHatasi) as e:
        SS.duzeltme_sonucu(sutun, metin, ilk, **kw)
    assert parca in str(e.value)


def test_duzeltme_sutunlari_qtsiz_ve_masaustuyle_ayni():
    from app import itp_page
    assert itp_page.duzeltme_sutunlari is SS.duzeltme_sutunlari
    assert "denetim_musteri" not in SS.duzeltme_sutunlari("KP")
    assert "denetim_musteri" in SS.duzeltme_sutunlari("KP", True)


# ── Qt'siz çekirdek: DZ.duzelt ───────────────────────────────────────
def _ilk_satir(d):
    return next((bi, si) for bi, b in enumerate(d.bolumler) for si, s in enumerate(b.satirlar)
                if not s.uygulanmaz)


def test_duzelt_masaustu_ile_ayni_girdi():
    g = oku(form())
    d = DZ.hazirla(g, ortam_()).dokuman
    bi, si = _ilk_satir(d)
    oz = DZ.duzelt(g, ortam_(), [bi, si], "kabul", "Tabletten kabul")
    beklenen = SS.duzeltme_yaz([], SS.satir_hedefi(d, bi, si), "kabul", d.dil, "Tabletten kabul")
    assert oz == beklenen
    g2 = oku(form(siparis_ozel=oz))
    d2 = DZ.hazirla(g2, ortam_()).dokuman
    assert "Tabletten kabul" in SS.hucre_metni(d2.bolumler[bi].satirlar[si], "kabul")
    assert DZ.duzelt(g2, ortam_(), [bi, si], "kabul", None) == []          # kaldır


def test_duzelt_denetim_kodu_ve_denetim_yok():
    g = oku(form())
    d = DZ.hazirla(g, ortam_()).dokuman
    bi, si = _ilk_satir(d)
    oz = DZ.duzelt(g, ortam_(), [bi, si], "denetim_ucuncu", "r,w")
    assert oz[0]["metin"] == {"tr": "W/R", "en": "W/R"}
    oz = DZ.duzelt(g, ortam_(), [bi, si], "denetim_ucuncu", "", yok=True)
    assert oz[0]["metin"] == {"tr": "", "en": ""} and oz[0]["yok"] is True


@pytest.mark.parametrize("hedef, sutun, metin, parca", [
    ([999, 0], "kabul", "x", "bulunamadı"),
    ([0, -1], "kabul", "x", "bulunamadı"),
    ("0,0", "kabul", "x", "geçersiz"),
    ([0, 0], "aktivite", "x", "düzeltilemez"),
    ([0, 0], "denetim_musteri", "W", "düzeltilemez"),         # KP: müşteri sütunu yok
    ([0, 0], "denetim_ucuncu", "ZZ", "Geçersiz denetim kodu"),
    ([0, 0], "kabul", 5, "geçersiz"),
])
def test_duzelt_gecersiz_form_hatasi(hedef, sutun, metin, parca):
    g = oku(form())
    d = DZ.hazirla(g, ortam_()).dokuman
    if hedef == [0, 0]:
        hedef = list(_ilk_satir(d))
    with pytest.raises(DZ.FormHatasi) as e:
        DZ.duzelt(g, ortam_(), hedef, sutun, metin)
    assert parca in str(e.value)


def test_hedefli_duzeltme_artik_tablet_kaydinda_eklenir_ve_degisir():
    """V-ON-13: V-5d2-18 alt küme kuralı kalktı (yapı kayit._siparis_ozel_kontrol ile denetlenir);
    sipariş geneli denetim ayarı yine masaüstü işi (V-KP-44)."""
    hedefli = {"kontrol": "et_kalinligi", "sutun": "kabul", "metin": {"tr": "X", "en": ""},
               "kaynak": "siparis", "madde": None, "satir": "Et kalınlığı", "sira": 0}
    v = DZ.kayit_kur(oku(form(siparis_ozel=[hedefli])))
    assert v["siparis_ozel"] == [hedefli]
    degisen = dict(hedefli, metin={"tr": "Y", "en": ""})
    assert DZ.taslak_guncelle(v, oku(form(siparis_ozel=[degisen])))["siparis_ozel"] == [degisen]
    ayar = DK.ayar_yaz([], "W", "", False)
    with pytest.raises(DZ.FormHatasi):
        DZ.taslak_guncelle(v, oku(form(siparis_ozel=ayar)))
    with pytest.raises(DZ.FormHatasi):
        DZ.kayit_kur(oku(form(siparis_ozel=ayar)))


def test_tablet_onizlemesi_duzeltme_bilgisi_tasir():
    g = oku(form())
    s = DZ.hazirla(g, ortam_())
    from app.itp import tablet
    o = tablet.onizleme(s.dokuman, s.siparis_ozel)
    assert [x[0] for x in o["duzeltme_sutunlari"]] == list(SS.duzeltme_sutunlari("KP"))
    assert o["kod_ipucu"] == DK.ipucu()
    bi, si = _ilk_satir(s.dokuman)
    satir = o["bolumler"][bi]["satirlar"][si]
    assert satir["duzeltme"]["kabul"] == {"ilk": SS.hucre_metni(s.dokuman.bolumler[bi].satirlar[si],
                                                                 "kabul"), "mevcut": None}
    assert "duzeltme" not in tablet.onizleme(s.dokuman)["bolumler"][bi]["satirlar"][si]


# ── sunucu ───────────────────────────────────────────────────────────
def _duzeltilebilir(adres, f, j):
    s, _, g = iste(adres, "POST", "/api/itp/olustur", {"form": f}, jeton=j)
    assert s == 200 and g["durum"] == "tamam"
    return next([bi, si] for bi, b in enumerate(g["onizleme"]["bolumler"])
                for si, x in enumerate(b["satirlar"]) if "duzeltme" in x)


def test_sunucu_duzelt_olustur_kaydet(itp_ortam):
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, surum = _form(adres, idler[0], j)
    hedef = _duzeltilebilir(adres, f, j)
    once = _durum(db)
    s, _, g = iste(adres, "POST", "/api/itp/duzelt",
                   {"form": f, "hedef": hedef, "sutun": "frekans", "metin": "Her 10 boruda bir"}, jeton=j)
    assert s == 200 and g["siparis_ozel"][0]["sutun"] == "frekans"
    assert _durum(db) == once                                   # düzeltme kaydetmez
    f["siparis_ozel"] = g["siparis_ozel"]
    s, _, g = iste(adres, "POST", "/api/itp/olustur", {"form": f}, jeton=j)
    x = g["onizleme"]["bolumler"][hedef[0]]["satirlar"][hedef[1]]
    assert x["frekans"] == "Her 10 boruda bir" and x["duzeltme"]["frekans"]["mevcut"] == "Her 10 boruda bir"
    s, _, g = iste(adres, "PUT", f"/api/itp/{idler[0]}", {"form": f, "surum": surum}, jeton=j)
    assert s == 200 and _kayit(idler[0])["siparis_ozel"] == f["siparis_ozel"]


@pytest.mark.parametrize("ek, kod", [
    ({"sutun": "aktivite", "metin": "x"}, 400),
    ({"sutun": "denetim_ucuncu", "metin": "QQ"}, 400),
    ({"sutun": "kabul", "metin": "x", "hedef": [999, 0]}, 400),
    ({"sutun": "kabul", "metin": "x", "fazla": 1}, 400),
])
def test_sunucu_duzelt_gecersiz_400(itp_ortam, ek, kod):
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, __ = _form(adres, idler[0], j)
    govde = dict({"form": f, "hedef": _duzeltilebilir(adres, f, j)}, **ek)
    s, _, g = iste(adres, "POST", "/api/itp/duzelt", govde, jeton=j)
    assert s == kod and g["hata"]


def test_sunucu_duzelt_okuyucu_403(itp_ortam):
    adres, __, idler = itp_ortam
    f, __ = _form(adres, idler[0], giris(adres))
    s, _, g = iste(adres, "POST", "/api/itp/duzelt",
                   {"form": f, "hedef": [0, 0], "sutun": "kabul", "metin": "x"}, jeton=giris(adres, "ayse"))
    assert s == 403
    assert iste(adres, "GET", "/api/itp/duzelt", jeton=giris(adres))[0] == 405


# ── denetim bulguları (ORTA-1, DÜŞÜK-1): kayıt yolunda da içerik kuralı ───
def _hedefli(sutun="kabul", metin=None, **ek):
    return dict({"kontrol": "et_kalinligi", "sutun": sutun,
                 "metin": metin or {"tr": "X", "en": ""}, "kaynak": "siparis", "madde": None,
                 "satir": "Et kalınlığı", "sira": 0}, **ek)


@pytest.mark.parametrize("metin", [
    {"tr": "", "en": ""}, {"tr": "  ", "en": " "}, {"tr": "[tablo]", "en": ""},
    {"tr": "a", "en": "x [tablo] y"},
])
def test_kayit_yolunda_gecersiz_duzeltme_metni_reddedilir(metin):
    g = oku(form(siparis_ozel=[_hedefli(metin=metin)]))
    with pytest.raises(DZ.FormHatasi):
        DZ.kayit_kur(g)
    v = DZ.kayit_kur(oku(form(siparis_ozel=[_hedefli()])))
    with pytest.raises(DZ.FormHatasi):
        DZ.taslak_guncelle(v, g)


def test_kayit_yolunda_yok_istisnasi_ve_eski_kayit_korunur():
    yok = _hedefli("denetim_ucuncu", {"tr": "", "en": ""}, yok=True)
    assert DZ.kayit_kur(oku(form(siparis_ozel=[yok])))["siparis_ozel"] == [yok]
    kotu = _hedefli(metin={"tr": "", "en": ""})
    # eski kayıtta zaten var olan, değişmeyen girdi reddedilmez (eski kayıtlar kaydedilebilmeli)
    eski = DZ.kayit_kur(oku(form(siparis_ozel=[_hedefli()])))
    eski["siparis_ozel"] = [kotu]
    DZ.taslak_guncelle(eski, oku(form(siparis_ozel=[kotu])))
    # değişen girdi ise denetlenir
    with pytest.raises(DZ.FormHatasi):
        DZ.taslak_guncelle(eski, oku(form(siparis_ozel=[_hedefli(metin={"tr": "[tablo]", "en": ""})])))


def test_duzelt_uygulanmaz_satir_form_hatasi(monkeypatch):
    import dataclasses
    g = oku(form())
    s = DZ.hazirla(g, ortam_())
    bi, si = _ilk_satir(s.dokuman)
    satir = dataclasses.replace(s.dokuman.bolumler[bi].satirlar[si], uygulanmaz="Şartname gerekçesi")
    satirlar = list(s.dokuman.bolumler[bi].satirlar)
    satirlar[si] = satir
    bolumler = list(s.dokuman.bolumler)
    bolumler[bi] = dataclasses.replace(bolumler[bi], satirlar=tuple(satirlar))
    sahte = dataclasses.replace(s, dokuman=dataclasses.replace(s.dokuman, bolumler=tuple(bolumler)))
    monkeypatch.setattr(DZ, "hazirla", lambda *a, **k: sahte)
    with pytest.raises(DZ.FormHatasi) as e:
        DZ.duzelt(g, ortam_(), [bi, si], "kabul", "x")
    assert "Uygulanmaz" in str(e.value)


@pytest.mark.parametrize("metin", [{"tr": "", "en": ""}, {"tr": "[tablo]", "en": ""}])
def test_sunucu_kayit_yolu_gecersiz_duzeltme_400(itp_ortam, metin):
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, surum = _form(adres, idler[0], j)
    f["siparis_ozel"] = [_hedefli(metin=metin)]
    once = _durum(db)
    s, _, g = iste(adres, "PUT", f"/api/itp/{idler[0]}", {"form": f, "surum": surum}, jeton=j)
    assert s == 400 and g["hata"]
    assert _durum(db) == once
    s, _, g = iste(adres, "POST", "/api/itp", {"form": f}, jeton=j)
    assert s == 400 and g["hata"]
