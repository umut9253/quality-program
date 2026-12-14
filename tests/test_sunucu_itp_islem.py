# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Tablet sunucusu ITP / KP onay, yeni rev, kopya, silme uçları (Plan 5d-3): yetki matrisi, iyimser
kilit, kilitli / onaylı kayıt kuralları, aktarim_farki sorusu, kilitli silme tablette 403 (V-5d3-2);
geçici veritabanı, gerçek data/ değil."""
import json

import pytest

from app import database
from app.itp import kayit as R
from test_sunucu import giris, iste, itp_ortam, ortam  # noqa: F401  (fikstürler)
from test_sunucu_itp_duzenleme import _durum, _form, _kayit, _meta_siz, _sartnameler

BUGUN = "02.12.2026"
UCLAR = [("POST", "/api/itp/{id}/onay", {"surum": 0, "tarih": BUGUN, "not": ""}),
         ("POST", "/api/itp/{id}/yeni-rev", {"surum": 0}),
         ("POST", "/api/itp/{id}/kopya", {"no": "KP-YENİ"}),
         ("DELETE", "/api/itp/{id}", {"surum": 0})]


def _guvenlik(db):
    return db._c.execute("SELECT olay, kullanici, ip, yapan, ayrinti FROM guvenlik "
                         "WHERE olay = 'itp_kilitli_sil' ORDER BY id").fetchall()


def _tum(db):
    return _durum(db), _guvenlik(db)


def _musteri_pasif(db, kid):
    m = next(r for r in database.bolum_kayitlari(database.db_yolu(), "musteri") if r["_id"] == kid)
    database.kayit_guncelle(db._c, "musteri", kid, dict(_meta_siz(m), durum="pasif"),
                            m["_surum"], "test", "test")


# ── yetki, yöntem, adres ─────────────────────────────────────────────
@pytest.mark.parametrize("yontem, yol, govde", UCLAR)
def test_yetki_oturumsuz_401_okuyucu_403_kayit_degismez(itp_ortam, yontem, yol, govde):
    adres, db, idler = itp_ortam
    once = _tum(db)
    yol = yol.format(id=idler[0])
    assert iste(adres, yontem, yol, govde)[0] == 401
    s, _, g = iste(adres, yontem, yol, govde, jeton=giris(adres, "ayse"))
    assert s == 403 and "hata" in g
    assert _tum(db) == once


@pytest.mark.parametrize("yontem, yol", [("GET", "/api/itp/{id}/onay"), ("PUT", "/api/itp/{id}/yeni-rev"),
                                         ("DELETE", "/api/itp/{id}/kopya"), ("GET", "/api/itp/{id}/kopya"),
                                         ("DELETE", "/api/itp"), ("PATCH", "/api/itp/{id}/onay")])
def test_izinsiz_yontem_405(itp_ortam, yontem, yol):
    adres, db, idler = itp_ortam
    once = _tum(db)
    s, _, g = iste(adres, yontem, yol.format(id=idler[0]), {"surum": 0} if yontem != "GET" else None,
                   jeton=giris(adres, "admin"))
    assert s == 405 and "hata" in g and _tum(db) == once


def test_bilinmeyen_islem_404_ve_yok_kayit_404(itp_ortam):
    adres, db, idler = itp_ortam
    j = giris(adres, "admin")
    assert iste(adres, "POST", f"/api/itp/{idler[0]}/sil", {"surum": 0}, jeton=j)[0] == 404
    assert iste(adres, "POST", f"/api/itp/{idler[0]}/onay/x", {"surum": 0}, jeton=j)[0] == 404
    for yontem, yol, govde in UCLAR:
        assert iste(adres, yontem, yol.format(id=99999), govde, jeton=j)[0] == 404


@pytest.mark.parametrize("yontem, yol, govde", UCLAR)
def test_bilinmeyen_ust_alan_400(itp_ortam, yontem, yol, govde):
    adres, db, idler = itp_ortam
    once = _tum(db)
    s, _, g = iste(adres, yontem, yol.format(id=idler[0]), dict(govde, durum="onayli"),
                   jeton=giris(adres, "admin"))
    assert s == 400 and "durum" in g["hata"] and _tum(db) == once


# ── onay ─────────────────────────────────────────────────────────────
def test_onay_aktarilmamis_taslak(itp_ortam):
    adres, db, idler = itp_ortam
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[0]}/onay",
                   {"surum": 0, "tarih": BUGUN, "not": "yazı 7"}, jeton=giris(adres))
    assert (s, g) == (200, {"surum": 1})
    v = _kayit(idler[0])
    assert v["durum"] == R.ONAYLI and v["goruntu"]
    assert v["onay"] == {"tarih": BUGUN, "not": "yazı 7", "kaydeden": "ali"}
    son = db._c.execute("SELECT kaynak, kullanici, islem FROM degisiklikler ORDER BY id DESC LIMIT 1")
    assert son.fetchone() == ("tablet", "ali", "guncelle")
    s, _, g = iste(adres, "GET", f"/api/itp/{idler[0]}/form", jeton=giris(adres))
    assert s == 409                                                 # artık düzenlenemez


def test_onay_aktarim_farki_sorusu_sonra_cevapla(itp_ortam):
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, surum = _form(adres, idler[1], j)
    f["baslik"]["proje"] = "Aktarımdan sonra değişti"
    s, _, g = iste(adres, "PUT", f"/api/itp/{idler[1]}", {"form": f, "surum": surum}, jeton=j)
    assert s == 200
    surum = g["surum"]
    once = _tum(db)
    govde = {"surum": surum, "tarih": BUGUN, "not": ""}
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[1]}/onay", govde, jeton=j)
    assert s == 200 and g["durum"] == "soru" and _tum(db) == once
    q = g["soru"]
    assert q["tur"] == "aktarim_farki" and q["anahtar"] == ["aktarim_farki", str(idler[1]), str(surum)]
    assert "Excel" in q["metin"] and [o["id"] for o in q["secenekler"]] == ["evet"]
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[1]}/onay",
                   dict(govde, cevap={"anahtar": ["aktarim_farki", str(idler[1]), str(surum - 1)],
                                      "secim": "evet"}), jeton=j)
    assert s == 409 and _tum(db) == once                            # eski sürümün cevabı
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[1]}/onay",
                   dict(govde, cevap={"anahtar": q["anahtar"], "secim": "hayir"}), jeton=j)
    assert s == 400 and _tum(db) == once
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[1]}/onay",
                   dict(govde, cevap={"anahtar": q["anahtar"], "secim": "evet"}), jeton=j)
    assert (s, g) == (200, {"surum": surum + 1})
    v = _kayit(idler[1])
    assert v["durum"] == R.ONAYLI and v["goruntu"] == v["son_aktarim"]   # kilitlenen = müşteriye giden


@pytest.mark.parametrize("govde, kod", [
    ({"surum": 0, "tarih": "2026-12-02", "not": ""}, 400),
    ({"surum": 0, "tarih": 5, "not": ""}, 400),
    ({"surum": 0, "not": ""}, 400),
    ({"surum": 0, "tarih": BUGUN, "not": ["x"]}, 400),
    ({"tarih": BUGUN, "not": ""}, 400),
    ({"surum": 3, "tarih": BUGUN, "not": ""}, 409)])
def test_onay_girdi_ve_surum_hatalari_kayit_degismez(itp_ortam, govde, kod):
    adres, db, idler = itp_ortam
    once = _tum(db)
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[0]}/onay", govde, jeton=giris(adres))
    assert s == kod and "hata" in g and _tum(db) == once
    if kod == 409:
        assert g.get("cakisma") == "surum"


def test_onay_kilitli_pasif_musteri_cevapsiz_soru_409(itp_ortam):
    adres, db, idler = itp_ortam
    j = giris(adres)
    once = _tum(db)
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[2]}/onay", {"surum": 1, "tarih": BUGUN, "not": ""},
                   jeton=j)
    assert s == 409 and "taslak" in g["hata"] and "cakisma" not in g and _tum(db) == once
    v = _kayit(idler[0])                                            # cevapsız çakışma sorusu
    database.kayit_guncelle(db._c, "itp", idler[0], dict(_meta_siz(v), sartnameler=_sartnameler(db, v["musteri_id"])),
                            0, "test", "test")
    once = _tum(db)
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[0]}/onay", {"surum": 1, "tarih": BUGUN, "not": ""},
                   jeton=j)
    assert s == 409 and "Oluştur" in g["hata"] and _tum(db) == once
    _musteri_pasif(db, v["musteri_id"])
    once = _tum(db)
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[1]}/onay", {"surum": 0, "tarih": BUGUN, "not": ""},
                   jeton=j)
    assert s == 409 and "pasif" in g["hata"] and _tum(db) == once


def test_onay_islem_icinde_musteri_pasiflesirse_409(itp_ortam, monkeypatch):
    """Doğrulama DÜŞÜK-4: ön denetimden sonra, yazma işleminden önce müşteri pasifleşirse işlem
    içindeki müşteri kuralı da ön denetimle aynı 409'u verir (400 değil); hiçbir şey yazılmaz."""
    from app.itp import duzenleme as DZ
    adres, db, idler = itp_ortam
    asil = DZ.onay_hazirla

    def arada_pasif(veri, *a, **k):            # sunucu iş parçacığında: kendi bağlantısıyla
        sonuc = asil(veri, *a, **k)
        baska = database._baglan(database.db_yolu())
        try:
            _musteri_pasif(type("Cihaz", (), {"_c": baska}), veri["musteri_id"])
        finally:
            baska.close()
        return sonuc
    monkeypatch.setattr(DZ, "onay_hazirla", arada_pasif)
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[0]}/onay", {"surum": 0, "tarih": BUGUN, "not": ""},
                   jeton=giris(adres))
    assert s == 409 and "pasif" in g["hata"] and "cakisma" not in g, g
    assert _kayit(idler[0])["durum"] == R.TASLAK


def _bozuk_kayit(db, kaynak):
    """Elle bozulmuş kayıt: müşterili, ama başlık alanı yok (hazırlamada KeyError)."""
    v = dict(_meta_siz(_kayit(kaynak)), no="BOZUK")
    del v["baslik"]
    db._c.execute("INSERT INTO itp (sira, veri) VALUES (99, ?)", (json.dumps(v),))
    db._c.commit()
    return db._c.execute("SELECT id FROM itp WHERE sira = 99").fetchone()[0]


@pytest.mark.parametrize("yontem, yol, govde", UCLAR[:3])
def test_bozuk_kayit_islem_409(itp_ortam, yontem, yol, govde):
    adres, db, idler = itp_ortam
    kid = _bozuk_kayit(db, idler[1])
    once = _tum(db)
    s, _, g = iste(adres, yontem, yol.format(id=kid), govde, jeton=giris(adres, "admin"))
    assert s == 409 and "bozuk" in g["hata"] and _tum(db) == once


@pytest.mark.parametrize("yontem, yol, govde, yazma", [
    ("POST", "/api/itp/{id}/onay", {"surum": 0, "tarih": BUGUN, "not": ""}, "itp_guncelle_yaz"),
    ("POST", "/api/itp/{id}/yeni-rev", {"surum": 0}, "itp_rev_yaz"),
    ("POST", "/api/itp/{id}/kopya", {"no": "KP-YENİ"}, "itp_ekle_yaz"),
    ("DELETE", "/api/itp/{id}", {"surum": 0}, "itp_sil_yaz")])
def test_yazma_katmaninda_programlama_hatasi_500(itp_ortam, monkeypatch, yontem, yol, govde, yazma):
    """Doğrulama DÜŞÜK-1: yazma katmanındaki beklenmeyen hata (programlama hatası) yanıltıcı
    "Kayıt bozuk" 409'u değil, genel 500 yolunu izler."""
    adres, db, idler = itp_ortam

    def hatali(*a, **k):
        raise TypeError("programlama hatası")
    monkeypatch.setattr(database, yazma, hatali)
    s, _, g = iste(adres, yontem, yol.format(id=idler[0]), govde, jeton=giris(adres, "admin"))
    assert s == 500 and "bozuk" not in g["hata"]


# ── yeni rev ─────────────────────────────────────────────────────────
def test_yeni_rev_taslak_kaynak_revize_olur(itp_ortam):
    adres, db, idler = itp_ortam
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[0]}/yeni-rev", {"surum": 0}, jeton=giris(adres))
    assert s == 201 and g["surum"] == 0
    yeni, eski = _kayit(g["id"]), _kayit(idler[0])
    assert (yeni["no"], yeni["rev"], yeni["rev_sira"], yeni["durum"]) == ("KP-TASLAK", "1", 1, R.TASLAK)
    assert eski["durum"] == R.REVIZE and eski["goruntu"]
    assert iste(adres, "GET", f"/api/itp/{g['id']}/form", jeton=giris(adres))[0] == 200
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[0]}/yeni-rev", {"surum": 1}, jeton=giris(adres))
    assert s == 400 and "en son" in g["hata"]                       # artık en son revizyon değil


def test_yeni_rev_kilitli_kaynak_dokunulmaz(itp_ortam):
    adres, db, idler = itp_ortam
    once = _kayit(idler[2])
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[2]}/yeni-rev", {"surum": 1}, jeton=giris(adres))
    assert s == 201 and _kayit(g["id"])["rev"] == "1" and _kayit(idler[2]) == once


def test_yeni_rev_sayisal_olmayan_rev_istenir(itp_ortam):
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, surum = _form(adres, idler[0], j)
    f["baslik"]["rev"] = "A"
    assert iste(adres, "PUT", f"/api/itp/{idler[0]}", {"form": f, "surum": surum}, jeton=j)[0] == 200
    once = _tum(db)
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[0]}/yeni-rev", {"surum": 1}, jeton=j)
    assert s == 400 and g["gerekli"] == "rev" and "A" in g["hata"] and _tum(db) == once
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[0]}/yeni-rev", {"surum": 1, "rev": "B"}, jeton=j)
    assert s == 201 and _kayit(g["id"])["rev"] == "B"


@pytest.mark.parametrize("govde, kod", [({"surum": 0, "rev": "5"}, 400), ({"surum": 0, "rev": 5}, 400),
                                        ({"surum": 2}, 409), ({}, 400)])
def test_yeni_rev_hatalari_kayit_degismez(itp_ortam, govde, kod):
    adres, db, idler = itp_ortam
    once = _tum(db)
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[0]}/yeni-rev", govde, jeton=giris(adres))
    assert s == kod and "gerekli" not in g and _tum(db) == once


def test_yeni_rev_pasif_musteri_409(itp_ortam):
    adres, db, idler = itp_ortam
    _musteri_pasif(db, _kayit(idler[2])["musteri_id"])
    once = _tum(db)
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[2]}/yeni-rev", {"surum": 1}, jeton=giris(adres))
    assert s == 409 and "pasif" in g["hata"] and _tum(db) == once


# ── kopya ────────────────────────────────────────────────────────────
def test_kopya_kilitli_kaynaktan_yeni_taslak(itp_ortam):
    adres, db, idler = itp_ortam
    once = _kayit(idler[2])
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[2]}/kopya", {"no": " KP-KOPYA "}, jeton=giris(adres))
    assert s == 201 and g["surum"] == 0
    y = _kayit(g["id"])
    assert (y["no"], y["rev"], y["durum"], y["goruntu"], y["onay"]) == ("KP-KOPYA", "0", R.TASLAK, None, None)
    assert _kayit(idler[2]) == once
    son = db._c.execute("SELECT kaynak, kullanici, islem FROM degisiklikler ORDER BY id DESC LIMIT 1")
    assert son.fetchone() == ("tablet", "ali", "ekle")


@pytest.mark.parametrize("govde, kod", [({"no": "kp-taslak"}, 400), ({"no": "  "}, 400), ({"no": 5}, 400),
                                        ({}, 400)])
def test_kopya_hatalari_kayit_degismez(itp_ortam, govde, kod):
    adres, db, idler = itp_ortam
    once = _tum(db)
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[1]}/kopya", govde, jeton=giris(adres))
    assert s == kod and "hata" in g and _tum(db) == once


def test_kopya_pasif_musteri_409(itp_ortam):
    adres, db, idler = itp_ortam
    _musteri_pasif(db, _kayit(idler[1])["musteri_id"])
    once = _tum(db)
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[1]}/kopya", {"no": "KP-X"}, jeton=giris(adres))
    assert s == 409 and "pasif" in g["hata"] and _tum(db) == once


# ── silme ────────────────────────────────────────────────────────────
def test_sil_taslak_duzenleyici_olay_yok(itp_ortam):
    adres, db, idler = itp_ortam
    once = _guvenlik(db)
    s, _, g = iste(adres, "DELETE", f"/api/itp/{idler[0]}", {"surum": 0}, jeton=giris(adres))
    assert (s, g) == (200, {"tamam": True})
    assert all(r["_id"] != idler[0] for r in database.bolum_kayitlari(database.db_yolu(), "itp"))
    assert _guvenlik(db) == once
    son = db._c.execute("SELECT kaynak, kullanici, islem FROM degisiklikler ORDER BY id DESC LIMIT 1")
    assert son.fetchone() == ("tablet", "ali", "sil")


def test_sil_kilitli_tablette_herkese_403(itp_ortam):
    """V-5d3-2 (kod partisi I): kilitli revizyon silme yalnız PC'de; tablette Yönetici + gerekçe de
    403, güvenlik olayı yazılmaz (önce: Yönetici + gerekçeyle silinirdi)."""
    adres, db, idler = itp_ortam
    once = _tum(db)
    for ad in ("ali", "admin"):
        for gerekce in (None, "", "   ", " sipariş iptal "):
            govde = {"surum": 1} if gerekce is None else {"surum": 1, "gerekce": gerekce}
            s, _, g = iste(adres, "DELETE", f"/api/itp/{idler[2]}", govde, jeton=giris(adres, ad))
            assert s == 403 and "masaüstü" in g["hata"] and _tum(db) == once


@pytest.mark.parametrize("yol, govde, kod", [
    ("/api/itp/{id}", {"surum": 5}, 409),
    ("/api/itp/{id}", {"surum": 0, "gerekce": "taslakta gerekçe"}, 400),
    ("/api/itp/{id}?surum=0", {"surum": 0}, 400),
    ("/api/itp/{id}", {"surum": 0, "gerekce": 3}, 400),
    ("/api/itp/{id}", {}, 400),
    ("/api/itp/{id}", None, (411, 415))])
def test_sil_hatalari_kayit_degismez(itp_ortam, yol, govde, kod):
    adres, db, idler = itp_ortam
    once = _tum(db)
    s, _, g = iste(adres, "DELETE", yol.format(id=idler[0]), govde, jeton=giris(adres, "admin"))
    assert s in (kod if isinstance(kod, tuple) else (kod,)) and "hata" in g and _tum(db) == once


def test_sil_okuyucu_gerekceyle_de_403(itp_ortam):
    adres, db, idler = itp_ortam
    once = _tum(db)
    s, _, g = iste(adres, "DELETE", f"/api/itp/{idler[2]}", {"surum": 1, "gerekce": "x"},
                   jeton=giris(adres, "ayse"))
    assert s == 403 and _tum(db) == once


# ── detay, dil, cihaz ────────────────────────────────────────────────
def test_detay_en_yuksek_ve_rev_sorulur(itp_ortam):
    adres, db, idler = itp_ortam
    j = giris(adres)
    s, _, g = iste(adres, "GET", f"/api/itp/{idler[0]}", jeton=j)
    assert s == 200 and g["en_yuksek"] is True and g["rev_sorulur"] is False and g["surum"] == 0
    s, _, y = iste(adres, "POST", f"/api/itp/{idler[0]}/yeni-rev", {"surum": 0}, jeton=j)
    assert iste(adres, "GET", f"/api/itp/{idler[0]}", jeton=j)[2]["en_yuksek"] is False
    assert iste(adres, "GET", f"/api/itp/{y['id']}", jeton=j)[2]["en_yuksek"] is True


def test_mesaj_ingilizce(itp_ortam):
    adres, db, idler = itp_ortam
    j = giris(adres, "admin")
    assert iste(adres, "PUT", "/api/ben/dil", {"dil": "en"}, jeton=j)[0] == 200
    s, _, g = iste(adres, "DELETE", f"/api/itp/{idler[2]}", {"surum": 1}, jeton=j)
    assert s == 403 and not any(c in g["hata"] for c in "çğışÇĞİŞ")   # V-5d3-2: kilitli silme PC'de
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[2]}/onay", {"surum": 1, "tarih": BUGUN, "not": ""},
                   jeton=j)
    assert s == 409 and not any(c in g["hata"] for c in "çğışÇĞİŞ")


def test_kaldirilan_cihaz_silemez_401(itp_ortam):
    from app import cihaz as CZ
    adres, db, idler = itp_ortam
    j = giris(adres)
    cid = db._c.execute("SELECT c.id FROM cihazlar c JOIN kullanicilar k ON k.id = c.kullanici_id "
                        "WHERE k.ad = 'ali'").fetchone()[0]
    CZ.kaldir(db._c, cid, "admin")
    once = _tum(db)
    assert iste(adres, "DELETE", f"/api/itp/{idler[0]}", {"surum": 0}, jeton=j)[0] == 401
    assert _tum(db) == once


def test_masaustu_ile_ayni_kurallar_iki_istemci_ayni_rev(itp_ortam):
    """Tablet rev açtıktan sonra masaüstü (bayat bellekle) aynı kaynaktan rev açamaz (işlem içi kural)."""
    adres, db, idler = itp_ortam
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[2]}/yeni-rev", {"surum": 1}, jeton=giris(adres))
    assert s == 201
    db.disaridan_degisti = lambda: False
    j = db.indeks("itp", idler[2])
    yeni = R.yeni_rev(db.get_itp(), db.get_itp()[j], None, firma=db.firma().ad,
                      sartname_kayitlari=db.sartname_sozlugu(), musteriler=db.musteri_sozlugu())[1]
    with pytest.raises(R.KayitHatasi):
        db.itp_yeni_rev(j, None, yeni, anahtar=(idler[2], 1))
    assert len(database.bolum_kayitlari(database.db_yolu(), "itp")) == 4
