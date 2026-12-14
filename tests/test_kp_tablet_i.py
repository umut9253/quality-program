# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Kod partisi I (2026-12-09): tablet kuralları. Geçici veritabanı + test sunucusu (gerçek data/ ve
gerçek tablet sunucusu değil).
- V-5d2-7: müşteriye aktarım (Excel'e aktar) yalnız PC'den: POST /api/itp/{id}/aktar 403.
- V-5d3-2: kilitli revizyon silme yalnız PC'den: tablette DELETE 403 (Yönetici + gerekçe dahil).
- V-5d2-11: sabit kalem sınırı (100) yok; yalnız istek boyutu sınırı, anlaşılır 413.
- V-5d2-10: Kaydet için Oluştur şart: sunucu soru sormadan oluşturulamayan formu yazmaz (409)."""
import json

import pytest

from app import database
from app import sunucu as SV
from app.itp import duzenleme as DZ
from test_sunucu import giris, iste, itp_ortam, ortam  # noqa: F401  (fikstürler)
from test_sunucu_itp_duzenleme import _durum, _form, _kayit, _sartnameler


def _guvenlik(db):
    return db._c.execute("SELECT COUNT(*) FROM guvenlik").fetchone()[0]


# ── V-5d2-7: aktarım yalnız PC'den ────────────────────────────────────
@pytest.mark.parametrize("ad", ["ali", "admin"])
def test_aktar_tablette_403_kayit_degismez(itp_ortam, ad):
    adres, db, idler = itp_ortam
    once = _durum(db)
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[0]}/aktar", {"surum": 0}, jeton=giris(adres, ad))
    assert s == 403 and "masaüstü" in g["hata"]
    assert _durum(db) == once and not _kayit(idler[0])["son_aktarim"]


def test_aktar_403_ingilizce(itp_ortam):
    adres, __, idler = itp_ortam
    j = giris(adres)
    assert iste(adres, "PUT", "/api/ben/dil", {"dil": "en"}, jeton=j)[0] == 200
    s, _, g = iste(adres, "POST", f"/api/itp/{idler[0]}/aktar", {"surum": 0}, jeton=j)
    assert s == 403 and "desktop" in g["hata"]


# ── V-5d3-2: kilitli silme yalnız PC'den ──────────────────────────────
@pytest.mark.parametrize("govde", [{"surum": 1, "gerekce": "sipariş iptal"}, {"surum": 1}])
def test_kilitli_sil_tablette_yoneticiye_de_403(itp_ortam, govde):
    adres, db, idler = itp_ortam
    j = giris(adres, "admin")                    # giriş de güvenlik olayı yazar: önce giriş
    once = (_durum(db), _guvenlik(db))
    s, _, g = iste(adres, "DELETE", f"/api/itp/{idler[2]}", govde, jeton=j)
    assert s == 403 and "masaüstü" in g["hata"]
    assert (_durum(db), _guvenlik(db)) == once


# ── V-5d2-11: kalem sınırı yok, istek boyutu sınırı anlaşılır ─────────
def test_kalem_sinir_yok_form_oku():
    assert not hasattr(DZ, "EN_COK_KALEM")


def test_kalem_sinir_yok_100_den_fazla_kalem_kaydedilir(itp_ortam):
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, surum = _form(adres, idler[0], j)
    k = f["kalemler"][0]
    f["kalemler"] = [dict(k, no=str(i + 1)) for i in range(101)]
    s, _, g = iste(adres, "PUT", f"/api/itp/{idler[0]}", {"form": f, "surum": surum}, jeton=j)
    assert s == 200, g
    assert len(_kayit(idler[0])["kalemler"]) == 101
    s, _, g = iste(adres, "GET", "/api/itp/secenekler", jeton=j)
    assert "en_cok_kalem" not in g


def test_bos_kalem_listesi_anlamli_400(itp_ortam):
    adres, __, idler = itp_ortam
    j = giris(adres)
    f, __ = _form(adres, idler[0], j)
    s, _, g = iste(adres, "POST", "/api/itp/olustur", {"form": dict(f, kalemler=[])}, jeton=j)
    assert s == 400 and "en az bir kalem" in g["hata"]


def test_istek_boyutu_asilirsa_anlasilir_413(itp_ortam, monkeypatch):
    adres, db, idler = itp_ortam
    monkeypatch.setattr(SV, "EN_FAZLA_GOVDE", 2000)
    j = giris(adres)
    f, surum = _form(adres, idler[0], j)
    f["kalemler"] = [dict(f["kalemler"][0], no=str(i + 1)) for i in range(40)]
    assert len(json.dumps({"form": f}).encode()) > 2000
    once = _durum(db)
    s, _, g = iste(adres, "PUT", f"/api/itp/{idler[0]}", {"form": f, "surum": surum}, jeton=j)
    assert s == 413 and "kalem" in g["hata"] and "masaüstü" in g["hata"]
    assert _durum(db) == once


# ── V-5d2-10: Kaydet için Oluştur şart (sunucu denetimi) ──────────────
def test_kaydet_cevapsiz_soruda_409_hicbir_sey_yazilmaz(itp_ortam):
    """İstemci Oluştur'u atlasa da (eski app.js) soru cevaplanmadan oluşturulamayan form yazılmaz."""
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, surum = _form(adres, idler[0], j)
    f["sartnameler"] = _sartnameler(db, f["musteri_id"])     # iki şartname çelişir: soru
    once = _durum(db)
    for yontem, yol, govde in (("PUT", f"/api/itp/{idler[0]}", {"form": f, "surum": surum}),
                               ("POST", "/api/itp", {"form": dict(
                                   f, baslik=dict(f["baslik"], dokuman_no="KP-YENI"))})):
        s, _, g = iste(adres, yontem, yol, govde, jeton=j)
        assert s == 409 and "Oluştur" in g["hata"], (yontem, g)
    assert _durum(db) == once


def test_kaydet_cevaplanmis_soruyla_yazilir(itp_ortam):
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, surum = _form(adres, idler[0], j)
    f["sartnameler"] = _sartnameler(db, f["musteri_id"])
    s, _, g = iste(adres, "POST", "/api/itp/olustur", {"form": f}, jeton=j)
    s, _, g = iste(adres, "POST", "/api/itp/olustur",
                   {"form": f, "cevap": {"anahtar": g["soru"]["anahtar"], "secim": "a0"}}, jeton=j)
    assert g["durum"] == "tamam"
    f["siparis_ozel"] = g["siparis_ozel"]
    s, _, g = iste(adres, "PUT", f"/api/itp/{idler[0]}", {"form": f, "surum": surum}, jeton=j)
    assert s == 200, g


def test_kaydet_olusturulamayan_form_400(itp_ortam):
    adres, db, idler = itp_ortam
    j = giris(adres)
    f, surum = _form(adres, idler[0], j)
    f["kalemler"][0]["grade"] = "YOK-BOYLE-KALITE"
    once = _durum(db)
    s, _, g = iste(adres, "PUT", f"/api/itp/{idler[0]}", {"form": f, "surum": surum}, jeton=j)
    assert s == 400 and g["hata"]
    assert _durum(db) == once
