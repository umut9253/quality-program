# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Tablet sunucusu ITP / KP düzenleme uçları (Plan 5d-2): yetki matrisi, form, durumsuz soru
döngüsü, kaydet / güncelle (iyimser kilit); Excel'e aktar tablette 403 (V-5d2-7, tests/test_kp_tablet_i.py);
geçici veritabanı, gerçek data/ değil."""
import json

import pytest

from app import cihaz as CZ
from app import database
from app.itp import kayit as R, sartname as S
from test_sunucu import giris, iste, itp_ortam, ortam  # noqa: F401  (fikstürler)

ITP_YAZMA = [("POST", "/api/itp", {"form": {}}), ("PUT", "/api/itp/{id}", {"form": {}, "surum": 0}),
             ("POST", "/api/itp/olustur", {"form": {}}), ("POST", "/api/itp/{id}/aktar", {"surum": 0}),
             ("GET", "/api/itp/secenekler", None), ("GET", "/api/itp/{id}/form", None)]


def _durum(db):
    return (db._c.execute("SELECT COUNT(*) FROM degisiklikler").fetchone()[0],
            database.bolum_kayitlari(database.db_yolu(), "itp"))


def _kayit(kid):
    return next(r for r in database.bolum_kayitlari(database.db_yolu(), "itp") if r["_id"] == kid)


def _form(adres, kid, jeton):
    s, _, g = iste(adres, "GET", f"/api/itp/{kid}/form", jeton=jeton)
    assert s == 200, g
    surum = g.pop("surum")
    for a in ("ad_tazelendi", "kalinlik_oto"):
        g.pop(a)
    return g, surum


def _madde(id_, kabul):
    satir = {a: {"tr": "", "en": ""} for a in S.SATIR_ALANLARI}
    satir["karakteristik"] = {"tr": "Kar", "en": "Char"}
    satir["kabul"] = {"tr": kabul, "en": kabul}
    return {"id": id_, "kontrol": "et_kalinligi", "grup": "", "kaynak": "Md. 5.2", "tur": "ek_satir",
            "satir": satir, "yeni_bolum": None, "etki": "yerine"}


def _sartnameler(db, musteri_id):
    """2026-12-07: şartnameler siparişin müşterisine (musteri_id) ait olmalı."""
    idler = []
    for ad, kabul in (("Birinci", "A"), ("İkinci", "B")):
        v = dict(S.kayit_kur("KURUM", ad, "genel", musteri_id=musteri_id), rev="1", rev_sira=0, durum=S.YURURLUKTE,
                 maddeler=[_madde("m1", kabul)])
        idler.append(database.kayit_ekle(db._c, "sartname", v, "test", "test"))
    return [{"id": i, "gruplar": []} for i in idler]


def _meta_siz(v):
    return {a: x for a, x in v.items() if not a.startswith("_")}


@pytest.mark.parametrize("yontem, yol, govde", ITP_YAZMA)
def test_yetki_oturumsuz_401_okuyucu_403(itp_ortam, yontem, yol, govde):
    adres, db, idler = itp_ortam
    once = _durum(db)
    yol = yol.format(id=idler[0])
    assert iste(adres, yontem, yol, govde)[0] == 401
    s, _, g = iste(adres, yontem, yol, govde, jeton=giris(adres, "ayse"))
    assert s == 403 and "hata" in g
    assert _durum(db) == once


@pytest.mark.parametrize("yontem, yol", [("DELETE", "/api/itp/{id}/form"), ("POST", "/api/itp/{id}/excel"),
                                         ("PATCH", "/api/itp/{id}"), ("PUT", "/api/itp"),
                                         ("GET", "/api/itp/olustur"), ("PUT", "/api/itp/{id}/aktar")])
def test_izinsiz_yontem_405_ve_kayit_degismez(itp_ortam, yontem, yol):
    adres, db, idler = itp_ortam
    once = _durum(db)
    s, _, g = iste(adres, yontem, yol.format(id=idler[0]), {"surum": 0} if yontem != "GET" else None,
                   jeton=giris(adres, "admin"))
    assert s == 405 and "hata" in g
    assert _durum(db) == once


def test_bilinmeyen_alt_yol_404(itp_ortam):
    adres, __, idler = itp_ortam
    for yol in (f"/api/itp/{idler[0]}/baska", "/api/itp/secenekler/x", f"/api/itp/{idler[0]}/form/1"):
        assert iste(adres, "GET", yol, jeton=giris(adres))[0] == 404


def test_secenekler(itp_ortam):
    adres, __, __ = itp_ortam
    s, _, g = iste(adres, "GET", "/api/itp/secenekler", jeton=giris(adres))
    assert s == 200 and [x["id"] for x in g["sablonlar"]] == ["itp_en", "kp_ciplak", "kp_kaplama"]
    assert "X65M" in g["kaliteler"]["PSL 2"] and ["doğalgaz", "doğalgaz"] in g["amaclar"]
    assert g["musteriler"] and all(set(m) == {"id", "ad", "durum", "varsayilan"}
                                   for m in g["musteriler"])
    assert iste(adres, "PUT", "/api/ben/dil", {"dil": "en"}, jeton=giris(adres))[0] == 200
    s, _, g = iste(adres, "GET", "/api/itp/secenekler", jeton=giris(adres))
    assert ["doğalgaz", "natural gas"] in g["amaclar"]


def test_form_taslak_kilitli_yok(itp_ortam):
    adres, __, idler = itp_ortam
    j = giris(adres)
    f, surum = _form(adres, idler[0], j)
    assert surum == 0 and f["baslik"]["dokuman_no"] == "KP-TASLAK" and "musteri" not in f["baslik"]
    s, _, g = iste(adres, "GET", f"/api/itp/{idler[2]}/form", jeton=j)
    assert s == 409 and "düzenlenemez" in g["hata"]
    assert iste(adres, "GET", "/api/itp/99999/form", jeton=j)[0] == 404


def test_olustur_kaydet_guncelle(itp_ortam):
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, surum = _form(adres, idler[0], j)
    s, _, g = iste(adres, "POST", "/api/itp/olustur", {"form": f}, jeton=j)
    assert s == 200 and g["durum"] == "tamam" and g["onizleme"]["bolumler"]
    f["baslik"]["proje"] = "Tabletten"
    s, _, g = iste(adres, "PUT", f"/api/itp/{idler[0]}", {"form": f, "surum": surum}, jeton=j)
    assert (s, g) == (200, {"surum": 1})
    v = _kayit(idler[0])
    assert v["baslik"]["proje"] == "Tabletten" and v["durum"] == R.TASLAK
    son = db._c.execute("SELECT kaynak, kullanici FROM degisiklikler ORDER BY id DESC LIMIT 1")
    assert son.fetchone() == ("tablet", "ali")
    once = _durum(db)                                           # eski sürümle ikinci yazma
    s, _, g = iste(adres, "PUT", f"/api/itp/{idler[0]}", {"form": f, "surum": surum}, jeton=j)
    assert s == 409 and _durum(db) == once


def test_yeni_kayit_201_ayni_no_400(itp_ortam):
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, __ = _form(adres, idler[0], j)
    f["baslik"]["dokuman_no"] = "KP-YENİ"
    s, _, g = iste(adres, "POST", "/api/itp", {"form": f}, jeton=j)
    assert s == 201 and g["surum"] == 0 and _kayit(g["id"])["no"] == "KP-YENİ"
    once = _durum(db)
    s, _, g = iste(adres, "POST", "/api/itp", {"form": f}, jeton=j)
    assert s == 400 and "zaten var" in g["hata"] and _durum(db) == once


@pytest.mark.parametrize("bozuk", [{"durum": "onayli"}, {"goruntu": "x"}, {"fazla": 1},
                                   {"kalemler": []}, {"musteri_id": 999999}])
def test_bozuk_form_400_hicbir_sey_yazilmaz(itp_ortam, bozuk):
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, surum = _form(adres, idler[0], j)
    once = _durum(db)
    for yontem, yol, g in (("POST", "/api/itp", {"form": dict(f, **bozuk)}),
                           ("PUT", f"/api/itp/{idler[0]}", {"form": dict(f, **bozuk), "surum": surum}),
                           ("POST", "/api/itp/olustur", {"form": dict(f, **bozuk)})):
        s, _, h = iste(adres, yontem, yol, g, jeton=j)
        assert s == 400 and h["hata"], (yontem, yol, h)
    assert _durum(db) == once
    assert iste(adres, "POST", "/api/itp", {"form": f, "fazla": 1}, jeton=j)[0] == 400


def _yabanci_sartnameler(db):
    """2026-12-07: başka müşterinin ve müşterisiz birer yürürlükte şartname; [(id, ad)]."""
    from app import musteri as M
    baska = database.kayit_ekle(db._c, "musteri", M.kayit_kur("BAŞKA BORU A.Ş."), "test", "test")
    sonuc = []
    for ad, mid in (("Başkasının", baska), ("Bağsız", None)):
        v = dict(S.kayit_kur("KURUM", ad, "genel", musteri_id=mid), rev="1", rev_sira=0,
                 durum=S.YURURLUKTE, maddeler=[_madde("m1", "A")])
        sonuc.append((database.kayit_ekle(db._c, "sartname", v, "test", "test"), ad))
    return sonuc


def test_baska_musterinin_ya_da_musterisiz_sartname_400_hicbir_sey_yazilmaz(itp_ortam):
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, surum = _form(adres, idler[0], j)
    for sid, ad in _yabanci_sartnameler(db):
        once = _durum(db)
        g = dict(f, sartnameler=[{"id": sid, "gruplar": []}])
        for yontem, yol, govde in (("POST", "/api/itp", {"form": g}),
                                   ("PUT", f"/api/itp/{idler[0]}", {"form": g, "surum": surum}),
                                   ("POST", "/api/itp/olustur", {"form": g})):
            s, _, h = iste(adres, yontem, yol, govde, jeton=j)
            assert s == 400 and "müşterisine ait olmayan" in h["hata"] and ad in h["hata"], (yontem, h)
        assert _durum(db) == once


def test_secenekler_sartname_musteri_id_tasir_varsayilan_yalniz_musterininkinden(itp_ortam):
    adres, db, idler = itp_ortam
    j = giris(adres)
    kid = _kayit(idler[0])["musteri_id"]
    kendi = _sartnameler(db, kid)
    yabanci = _yabanci_sartnameler(db)
    aileler = [{"kurum": "KURUM", "ad": a} for a in ("Birinci", "Başkasının", "Bağsız")]
    m = next(r for r in database.bolum_kayitlari(database.db_yolu(), "musteri") if r["_id"] == kid)
    database.kayit_guncelle(db._c, "musteri", kid, dict(_meta_siz(m), varsayilan_sartnameler=aileler),
                            m["_surum"], "test", "test")
    s, _, g = iste(adres, "GET", "/api/itp/secenekler", jeton=j)
    assert s == 200
    satir = {r["id"]: r for r in g["sartnameler"]}
    assert satir[kendi[0]["id"]]["musteri_id"] == kid and satir[yabanci[1][0]]["musteri_id"] is None
    assert satir[yabanci[0][0]]["musteri_id"] not in (None, kid)
    m = next(r for r in g["musteriler"] if r["id"] == kid)
    assert m["varsayilan"] == [{"id": kendi[0]["id"], "gruplar": []}]


def test_kilitli_kayda_put_409(itp_ortam):
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, __ = _form(adres, idler[0], j)
    once = _durum(db)
    s, _, g = iste(adres, "PUT", f"/api/itp/{idler[2]}", {"form": f, "surum": 1}, jeton=j)
    assert s == 409 and _durum(db) == once


def test_soru_dongusu_ve_kayit(itp_ortam):
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, surum = _form(adres, idler[0], j)
    f["sartnameler"] = _sartnameler(db, f["musteri_id"])
    s, _, g = iste(adres, "POST", "/api/itp/olustur", {"form": f}, jeton=j)
    assert s == 200 and g["durum"] == "soru" and g["soru"]["tur"] == "cakisma"
    soru = g["soru"]
    assert [x["id"] for x in soru["secenekler"]] == ["a0", "a1", "kendi"]
    yanlis = {"anahtar": soru["anahtar"][:-1] + ["x"], "secim": "a0"}
    assert iste(adres, "POST", "/api/itp/olustur", {"form": f, "cevap": yanlis}, jeton=j)[0] == 409
    gecersiz = {"anahtar": soru["anahtar"], "secim": "a9"}
    assert iste(adres, "POST", "/api/itp/olustur", {"form": f, "cevap": gecersiz}, jeton=j)[0] == 400
    s, _, g = iste(adres, "POST", "/api/itp/olustur",
                   {"form": f, "cevap": {"anahtar": soru["anahtar"], "secim": "a1"}}, jeton=j)
    assert s == 200 and g["durum"] == "tamam" and g["siparis_ozel"][0]["metin"]["tr"] == "B"
    f["siparis_ozel"] = g["siparis_ozel"]
    s, _, g = iste(adres, "PUT", f"/api/itp/{idler[0]}", {"form": f, "surum": surum}, jeton=j)
    assert s == 200 and _kayit(idler[0])["siparis_ozel"][0]["metin"]["tr"] == "B"
    s, _, g = iste(adres, "POST", "/api/itp/olustur",            # cevaplanmış soru yeniden sorulmaz
                   {"form": f, "sorulan": [soru["anahtar"]]}, jeton=j)
    assert s == 200 and g["durum"] == "tamam"


# V-5d2-7 (kod partisi I): tablette aktarım yok (403); eski aktar testleri (son aktarım, cevapsız soru /
# pasif müşteri 409, bayat okuma, Excel üretilemez) kaldırıldı: yeni davranış tests/test_kp_tablet_i.py


def test_kaldirilan_cihaz_yazamaz_401(itp_ortam):
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, surum = _form(adres, idler[0], j)
    cid = db._c.execute("SELECT c.id FROM cihazlar c JOIN kullanicilar k ON k.id = c.kullanici_id "
                        "WHERE k.ad = 'ali'").fetchone()[0]
    CZ.kaldir(db._c, cid, "admin")
    once = _durum(db)
    assert iste(adres, "PUT", f"/api/itp/{idler[0]}", {"form": f, "surum": surum}, jeton=j)[0] == 401
    assert _durum(db) == once


def test_sayi_dili_tablet_dili_kayitli_dilden_bagimsiz(itp_ortam):
    """Bağımsız inceleme YÜKSEK-2: kullanıcının kayıtlı dili (masaüstünde değişmiş) EN, tablet TR yazıyor:
    form TR yazımla gelir, TR yazım TR okunur; değerler 1000 kat kaymaz."""
    adres, __, idler = itp_ortam
    j = giris(adres)
    once = _kayit(idler[0])["kalemler"][0]
    assert iste(adres, "PUT", "/api/ben/dil", {"dil": "en"}, jeton=j)[0] == 200
    s, _, g = iste(adres, "GET", f"/api/itp/{idler[0]}/form?sayi_dili=tr", jeton=j)
    assert s == 200 and g["sayi_dili"] == "tr"
    surum = g.pop("surum")
    for a in ("ad_tazelendi", "kalinlik_oto"):
        g.pop(a)
    g["kalemler"][0].update(t="7,925", miktar_m="12.000")
    s, _, r = iste(adres, "POST", "/api/itp/olustur", {"form": g}, jeton=j)
    assert s == 200 and r["durum"] in ("tamam", "soru"), r
    assert iste(adres, "PUT", f"/api/itp/{idler[0]}", {"form": g, "surum": surum}, jeton=j)[0] == 200
    k = _kayit(idler[0])["kalemler"][0]
    assert (k["D"], k["t"], k["miktar_m"]) == (once["D"], 7.925, 12000)
    s, _, g = iste(adres, "GET", f"/api/itp/{idler[0]}/form", jeton=j)   # eski istemci: istek dili
    assert s == 200 and g["sayi_dili"] == "en" and g["kalemler"][0]["t"] == "7.925"


@pytest.mark.parametrize("alan", ["D", "t", "boy_m", "miktar_m"])
def test_cok_buyuk_sayi_400_500_degil(itp_ortam, alan):
    """YENİ-ORTA-1: 1e22 tablet yolunda anlamlı 400 (yuvarlama ValueError'ı 500'e düşmez)."""
    adres, __, idler = itp_ortam
    j = giris(adres)
    f, __ = _form(adres, idler[0], j)
    f["kalemler"][0][alan] = "1" + "0" * 22
    s, _, g = iste(adres, "POST", "/api/itp/olustur", {"form": f}, jeton=j)
    assert s == 400 and g.get("hata"), (s, g)


@pytest.mark.parametrize("sorgu", ["sayi_dili=de", "sayi_dili=", "sayi_dili=tr&sayi_dili=en"])
def test_form_sayi_dili_gecersiz_400(itp_ortam, sorgu):
    adres, __, idler = itp_ortam
    s, _, g = iste(adres, "GET", f"/api/itp/{idler[0]}/form?{sorgu}", jeton=giris(adres))
    assert s == 400 and "hata" in g


def test_mesaj_ingilizce(itp_ortam):
    adres, __, idler = itp_ortam
    j = giris(adres)
    f, surum = _form(adres, idler[0], j)
    assert iste(adres, "PUT", "/api/ben/dil", {"dil": "en"}, jeton=j)[0] == 200
    s, _, g = iste(adres, "PUT", f"/api/itp/{idler[0]}", {"form": dict(f, durum="x"), "surum": surum},
                   jeton=j)
    assert s == 400 and "cannot be sent from the tablet" in g["hata"]


# ── doğrulama bulguları (2026-12-02) ────────────────────────────────
def test_surum_cakismasi_409_cakisma_alani_diger_409_larda_yok(itp_ortam):
    """ORTA-1: sürüm çakışması diğer 409'lardan (kilitli / pasif / cevapsız soru) ayrılır; istemci
    yalnız bu durumda güncel hali yükler. (Aktar tablette 403, V-5d2-7: yalnız PUT.)"""
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, surum = _form(adres, idler[0], j)
    assert iste(adres, "PUT", f"/api/itp/{idler[0]}", {"form": f, "surum": surum}, jeton=j)[0] == 200
    s, _, g = iste(adres, "PUT", f"/api/itp/{idler[0]}", {"form": f, "surum": surum}, jeton=j)
    assert s == 409 and g.get("cakisma") == "surum"
    s, _, g = iste(adres, "PUT", f"/api/itp/{idler[2]}", {"form": f, "surum": 1}, jeton=j)   # kilitli
    assert s == 409 and "cakisma" not in g


def test_bilinmeyen_ust_alan_400(itp_ortam):
    """DÜŞÜK-3: geçerli (yeni no'lu) formla yalnız fazla üst alan reddedilir; sebep o olmalı."""
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, surum = _form(adres, idler[0], j)
    f2 = dict(f, baslik=dict(f["baslik"], dokuman_no="KP-FAZLA"))
    once = _durum(db)
    for yontem, yol, govde in (("POST", "/api/itp", {"form": f2, "fazla": 1}),
                               ("PUT", f"/api/itp/{idler[0]}", {"form": f, "surum": surum, "x": 1})):
        s, _, g = iste(adres, yontem, yol, govde, jeton=j)
        assert s == 400 and "bilinmeyen alan" in g["hata"], (yontem, yol, g)
    assert _durum(db) == once


def test_form_bozuk_kalem_4xx_anlamli_mesaj(itp_ortam):
    """DÜŞÜK-7: elle bozulmuş kalem verisi 500 değil, anlamlı kullanıcı hatası."""
    adres, db, idler = itp_ortam
    j = giris(adres)
    v = _meta_siz(_kayit(idler[0]))
    v["kalemler"] = [dict(v["kalemler"][0], bilinmeyen=1)]
    db._c.execute("UPDATE itp SET veri = ? WHERE id = ?",
                  (json.dumps(v, ensure_ascii=False), idler[0]))
    db._c.commit()
    s, _, g = iste(adres, "GET", f"/api/itp/{idler[0]}/form", jeton=j)
    assert 400 <= s < 500 and "bozuk" in g["hata"], (s, g)


def test_denetim_ayar_tabletten_400_hicbir_sey_yazilmaz(itp_ortam):
    from app.itp import denetim_kodu as DK
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, surum = _form(adres, idler[0], j)
    f["siparis_ozel"] = DK.ayar_yaz([], "W", "", False)
    once = _durum(db)
    s, _, h = iste(adres, "PUT", f"/api/itp/{idler[0]}", {"form": f, "surum": surum}, jeton=j)
    assert s == 400 and h["hata"] and _durum(db) == once
    f2 = dict(f, baslik=dict(f["baslik"], dokuman_no="DENETIM-AYAR-1"))
    s, _, h = iste(adres, "POST", "/api/itp", {"form": f2}, jeton=j)
    assert s == 400 and h["hata"] and _durum(db) == once
