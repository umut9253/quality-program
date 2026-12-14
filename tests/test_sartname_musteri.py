# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Şartname müşteri bağı (V-5c4c-10 / V-5d2-23; kullanıcı kararı 2026-12-07): her şartname kaydı tek
bir müşteriye aittir; siparişte yalnız siparişin müşterisinin şartnameleri seçilebilir. Şema 11 göçü
müşteri kartlarının varsayılan şartname listesinden bağlar. Testler geçici klasörde."""
import json
import sqlite3

import pytest

from app import database, musteri as M
from app.itp import kayit as R, sartname as S


# ── Qt'siz kurallar (app/itp/sartname.py) ────────────────────────────
def sartname(kurum="KURUM_AŞ", ad="Boru Şartnamesi", musteri_id=None, durum=S.TASLAK, rev="0",
             rev_sira=0):
    satir = {a: {"tr": "", "en": ""} for a in S.SATIR_ALANLARI}
    satir["karakteristik"] = {"tr": "Kar", "en": "Char"}
    satir["kabul"] = {"tr": "Şart", "en": "Req"}
    return dict(S.kayit_kur(kurum, ad, musteri_id=musteri_id), durum=durum, rev=rev,
                rev_sira=rev_sira,
                maddeler=[{"id": "m1", "kontrol": "et_kalinligi", "grup": "", "kaynak": "5",
                           "tur": "ek_satir", "satir": satir, "yeni_bolum": None}])


def test_kayit_kur_musteri_alani():
    assert S.kayit_kur("A", "B")["musteri_id"] is None
    assert S.kayit_kur("A", "B", musteri_id=3)["musteri_id"] == 3
    assert "musteri_id" in S.ALANLAR


@pytest.mark.parametrize("deger", ["3", 1.0, True, 0, -2])
def test_tutarlilik_musteri_kimligi_pozitif_tam_sayi(deger):
    with pytest.raises(S.SartnameHatasi, match="Müşteri kimliği"):
        S.tutarlilik_kontrol(dict(sartname(), musteri_id=deger))


def test_tutarlilik_musteri_alani_eksikse_hata():
    v = sartname()
    del v["musteri_id"]
    with pytest.raises(S.SartnameHatasi, match="musteri_id"):
        S.tutarlilik_kontrol(v)


def test_musteri_kontrol_zorunlu_ve_kart_var():
    kartlar = {1: M.kayit_kur("KURUM_AŞ")}
    S.musteri_kontrol(sartname(musteri_id=1), kartlar, zorunlu=True)
    S.musteri_kontrol(sartname(), kartlar)                     # zorunlu değilse boş geçer (göç)
    with pytest.raises(S.SartnameHatasi, match="müşterisini seçin"):
        S.musteri_kontrol(sartname(), kartlar, zorunlu=True)
    with pytest.raises(S.SartnameHatasi, match="müşteri kartı yok"):
        S.musteri_kontrol(sartname(musteri_id=9), kartlar)


def test_guncelle_tek_revizyonlu_taslakta_musteri_degisir_coklu_ailede_degismez():
    tek = [sartname(musteri_id=1)]
    S.guncelle_kontrol(tek, 0, dict(tek[0], musteri_id=2))
    iki = [sartname(musteri_id=1, durum=S.REVIZE), sartname(musteri_id=1, rev="1", rev_sira=1)]
    with pytest.raises(S.SartnameHatasi, match="müşterisi"):
        S.guncelle_kontrol(iki, 1, dict(iki[1], musteri_id=2))


def test_yeni_rev_ve_kilitli_duzeltme_musteriyi_degistirmez():
    kaynak = sartname(musteri_id=1, durum=S.YURURLUKTE)
    kayitlar = [kaynak]
    eski, yeni = S.yeni_rev(kayitlar, kaynak)
    assert yeni["musteri_id"] == 1                             # yeni rev müşteriyi taşır
    with pytest.raises(S.SartnameHatasi, match="müşteri"):
        S.yeni_rev_kontrol(kayitlar, 0, eski, dict(yeni, musteri_id=2))
    with pytest.raises(S.SartnameHatasi, match="musteri_id"):
        S.kilitli_duzelt_kontrol(kaynak, dict(kaynak, musteri_id=2), None, "x")


def test_musteri_ata_plani_tum_aile_bagsizsa():
    kayitlar = [sartname(durum=S.REVIZE), sartname(rev="1", rev_sira=1),
                sartname(ad="Başka", musteri_id=2)]
    kartlar = {1: M.kayit_kur("KURUM_AŞ"), 2: M.kayit_kur("KURUM_B")}
    assert S.musteri_ata_plani(kayitlar, 1, 1, kartlar) == [0, 1]
    with pytest.raises(S.SartnameHatasi, match="zaten"):
        S.musteri_ata_plani(kayitlar, 2, 1, kartlar)
    with pytest.raises(S.SartnameHatasi, match="müşteri kartı yok"):
        S.musteri_ata_plani(kayitlar, 0, 7, kartlar)


def test_musteri_suz_ve_yabanci_secim():
    kayitlar = {1: sartname(musteri_id=10), 2: sartname(ad="KURUM_B Genel", musteri_id=20),
                3: sartname(ad="Bağsız")}
    assert list(S.musteri_suz(kayitlar, 10)) == [1]
    assert S.musteri_suz(kayitlar, None) == {}               # müşterisiz siparişte hiçbiri
    secim = [{"id": 1, "gruplar": []}, {"id": 2, "gruplar": []}, {"id": 3, "gruplar": []},
             {"id": 99, "gruplar": []}]                      # kütüphanede olmayan atlanır
    assert S.yabanci_secim(secim, kayitlar, 10) == ["KURUM_AŞ / KURUM_B Genel Rev.0",
                                                    "KURUM_AŞ / Bağsız Rev.0"]
    assert S.yabanci_secim(secim[:1], kayitlar, 10) == []


def test_goc_plani_kart_listesinden_yalniz_tek_kartta_gecen_aile():
    kartlar = {5: M.kayit_kur("KURUM_AŞ", [{"kurum": "kurum_aş", "ad": "BORU ŞARTNAMESİ"}]),
               6: M.kayit_kur("KURUM_B", [{"kurum": "KURUM_B", "ad": "Ortak"}]),
               7: M.kayit_kur("İSKİ", [{"kurum": "KURUM_B", "ad": "Ortak"}])}
    kayitlar = [sartname("KURUM_AŞ", "Boru Şartnamesi", durum=S.REVIZE),     # tek kart: 5
                sartname("KURUM_AŞ", "Boru Şartnamesi", rev="1", rev_sira=1),
                sartname("KURUM_B", "Ortak"),                                  # iki kart: bağsız
                sartname("KURUM_B", "Hiçbir kartta yok"),                      # kart yok: bağsız
                sartname("X", "Zaten bağlı", musteri_id=6)]                # alanı olan: dokunulmaz
    for r in kayitlar[:4]:
        del r["musteri_id"]
    assert S.musteri_goc_plani(kayitlar, kartlar) == [(0, 5), (1, 5), (2, None), (3, None)]


# ── siparişte seçim: kayıt kuralı (app/itp/kayit.py) ─────────────────
def test_kayit_yabanci_sartname_reddedilir_adlariyla():
    sartnameler = {1: sartname(musteri_id=10), 2: sartname(ad="KURUM_B Genel", musteri_id=20)}
    R.sartname_musteri_kontrol({"musteri_id": 10, "sartnameler": [{"id": 1, "gruplar": []}]},
                               sartnameler)
    with pytest.raises(R.KayitHatasi, match="KURUM_B Genel"):
        R.sartname_musteri_kontrol({"musteri_id": 10, "sartnameler": [{"id": 2, "gruplar": []}]},
                                   sartnameler)


# ── müşteri kartı: varsayılan öneri yalnız müşterinin şartnamelerinden ──
def test_varsayilan_secim_musteriye_suzulmus_kayitlarla():
    kart = M.kayit_kur("KURUM_AŞ", [{"kurum": "KURUM_AŞ", "ad": "Boru Şartnamesi"}])
    kayitlar = {1: sartname(durum=S.YURURLUKTE, musteri_id=20)}   # aynı aile, başka müşteri
    secim, yok = M.varsayilan_secim(kart, S.musteri_suz(kayitlar, 10))
    assert secim == [] and yok == [{"kurum": "KURUM_AŞ", "ad": "Boru Şartnamesi"}]


# ── veritabanı ───────────────────────────────────────────────────────
@pytest.fixture
def klasor(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(database, "DATA_FILE", str(tmp_path / "data" / "data.json"))
    monkeypatch.setattr(database, "BACKUP_DIR", str(tmp_path / "yedek"))
    return tmp_path


def sema10_yap(klasor, kartlar, sartnameler):
    """Şema 10 benzetimi: kartlar + musteri_id alanı olmayan şartname kayıtları ham yazılır."""
    database.Database()._c.close()
    with sqlite3.connect(klasor / "data" / "kalite.db") as c:
        for i, k in enumerate(kartlar, start=1):
            c.execute("INSERT INTO musteri (id, sira, veri) VALUES (?, ?, ?)",
                      (i, i, json.dumps(k, ensure_ascii=False)))
        for i, r in enumerate(sartnameler, start=1):
            r = {a: v for a, v in r.items() if a != "musteri_id"}
            c.execute("INSERT INTO sartname (id, sira, veri) VALUES (?, ?, ?)",
                      (i, i, json.dumps(r, ensure_ascii=False)))
        c.execute("PRAGMA user_version = 10")


def test_sema11_gocu_kart_listesinden_baglar_yedekli_idempotent(klasor):
    kartlar = [M.kayit_kur("KURUM_AŞ", [{"kurum": "KURUM_AŞ", "ad": "Boru Şartnamesi"},
                                     {"kurum": "KURUM_B", "ad": "Ortak"}]),
               M.kayit_kur("KURUM_B", [{"kurum": "KURUM_B", "ad": "Ortak"}])]
    sema10_yap(klasor, kartlar, [sartname(durum=S.YURURLUKTE),            # tek kart → KURUM_AŞ (1)
                                 sartname(rev="1", rev_sira=1),
                                 sartname("KURUM_B", "Ortak", durum=S.YURURLUKTE),   # iki kart: bağsız
                                 sartname("İSKİ", "Kartsız")])                   # kart yok: bağsız
    db = database.Database()
    assert db._c.execute("PRAGMA user_version").fetchone()[0] == database.SEMA_SURUMU == 12
    assert [r["musteri_id"] for r in db.get_sartname()] == [1, 1, None, None]
    assert db.get_sartname()[0]["durum"] == S.YURURLUKTE              # kilitli kayıt da bağlanır
    satirlar = db._c.execute("SELECT kullanici, kaynak, bolum, islem FROM degisiklikler").fetchall()
    assert satirlar == [("sistem", "goc", "sartname", "guncelle")] * 4
    yedek = list((klasor / "yedek").glob("kalite_SEMA10_YEDEK_*.db"))
    assert len(yedek) == 1
    assert all("musteri_id" not in r for r in database.tum_veri(str(yedek[0]))["sartname"])
    db._c.close()
    db2 = database.Database()                                         # ikinci açılış: göç yok
    assert db2._c.execute("SELECT COUNT(*) FROM degisiklikler").fetchone()[0] == 4
    assert database._sartname_musteri_gocu(db2._c) == 0
    db2._c.close()


def _db_kartli(klasor, n=2):
    db = database.Database()
    kidler = [db.add_musteri(M.kayit_kur(ad)) for ad in ("KURUM_AŞ", "KURUM_B", "İSKİ")[:n]]
    return db, kidler


def test_add_sartname_bilinmeyen_musteri_reddedilir(klasor):
    db, (a, __) = _db_kartli(klasor)
    db.add_sartname(sartname(musteri_id=a))
    with pytest.raises(S.SartnameHatasi, match="müşteri kartı yok"):
        db.add_sartname(sartname(ad="Diğer", musteri_id=999))
    assert len(db.get_sartname()) == 1


def test_musteri_ata_aileye_tek_islemde_kilitli_dahil(klasor):
    db, (a, b) = _db_kartli(klasor)
    kid = db.add_sartname(sartname())
    i = db.indeks("sartname", kid)
    db.update_sartname(i, dict(db.get_sartname()[i], durum=S.YURURLUKTE),
                       anahtar=db.anahtar("sartname", i))
    eski, yeni = S.yeni_rev(db.get_sartname(), db.get_sartname()[i])
    db.sartname_yeni_rev(i, eski, yeni, anahtar=db.anahtar("sartname", i))
    db.sartname_musteri_ata(1, a, anahtar=db.anahtar("sartname", 1))
    assert [r["musteri_id"] for r in db.get_sartname()] == [a, a]
    assert db.get_sartname()[0]["durum"] == S.YURURLUKTE              # kilit korunur
    with pytest.raises(S.SartnameHatasi, match="zaten"):
        db.sartname_musteri_ata(0, b, anahtar=db.anahtar("sartname", 0))


def test_musteri_ata_surum_cakismasinda_hic_yazilmaz(klasor):
    db, (a, __) = _db_kartli(klasor)
    db.add_sartname(sartname())
    anahtar = db.anahtar("sartname", 0)
    db.update_sartname(0, dict(db.get_sartname()[0], no="X"), anahtar=anahtar)
    with pytest.raises(database.CakismaHatasi):
        db.sartname_musteri_ata(0, a, anahtar=anahtar)
    assert db.get_sartname()[0]["musteri_id"] is None


def test_sartnamesi_olan_musteri_silinmez(klasor):
    db, (a, __) = _db_kartli(klasor)
    db.add_sartname(sartname(musteri_id=a))
    with pytest.raises(M.MusteriHatasi, match="şartname"):
        db.delete_musteri(db.indeks("musteri", a), anahtar=db.anahtar("musteri", 0))
    assert len(db.get_musteri()) == 2


def test_birlestirmede_kaynagin_sartnameleri_hedefe_gecer(klasor):
    db, (a, b) = _db_kartli(klasor)
    db.add_sartname(sartname(musteri_id=a))
    db.musteri_birlestir(db.anahtar("musteri", db.indeks("musteri", a)),
                         db.anahtar("musteri", db.indeks("musteri", b)))
    assert db.get_sartname()[0]["musteri_id"] == b and list(db.musteri_sozlugu()) == [b]


def _itp(musteri_id, ad, secim):
    from app.itp.dokuman import Baslik
    return R.kayit_kur("kp_ciplak", Baslik("QP-1", "0", "A", "01.12.2026", ad, "P", "S", "x", "y",
                                           "z"), [], sartnameler=secim, musteri_id=musteri_id)


def test_itp_yazmasi_yabanci_sartnameyi_reddeder_kendi_musterisininkini_kabul_eder(klasor):
    db, (a, b) = _db_kartli(klasor)
    kendi = db.add_sartname(sartname(musteri_id=a))
    yabanci = db.add_sartname(sartname(ad="KURUM_B Genel", musteri_id=b))
    bagsiz = db.add_sartname(sartname(ad="Bağsız"))
    for kid in (yabanci, bagsiz):
        with pytest.raises(R.KayitHatasi, match="müşterisine ait olmayan"):
            db.add_itp(_itp(a, "KURUM_AŞ", [{"id": kid, "gruplar": []}]))
    assert db.get_itp() == []
    db.add_itp(_itp(a, "KURUM_AŞ", [{"id": kendi, "gruplar": []}]))
    v = db.get_itp()[0]
    with pytest.raises(R.KayitHatasi, match="KURUM_B Genel"):
        db.update_itp(0, dict(v, sartnameler=[{"id": yabanci, "gruplar": []}]),
                      anahtar=db.anahtar("itp", 0))
    assert db.get_itp()[0]["sartnameler"] == [{"id": kendi, "gruplar": []}]


# ── O-2 (2026-12-09 denetim): bozuk müşteri kartında kayıt kimlikli ValueError, göç geri alınır ──
_O2_BOZUK = ["{bozuk", "[1]", {"ad": "X"}, {"ad": "X", "varsayilan_sartnameler": "KURUM_AŞ"},
             {"ad": "X", "varsayilan_sartnameler": [{"kurum": "KURUM_AŞ"}]},
             {"ad": "X", "varsayilan_sartnameler": ["KURUM_AŞ / Boru"]},
             {"ad": "X", "varsayilan_sartnameler": [{"kurum": 1, "ad": "Boru"}]}]
_O2_ADLAR = ["json", "sozluk_degil", "liste_yok", "liste_degil", "ad_yok", "metin_eleman", "tur"]


@pytest.mark.parametrize("bozuk", _O2_BOZUK, ids=_O2_ADLAR)
def test_o2_bozuk_musteri_karti_kayit_kimlikli_valueerror(bozuk):
    # şema tablosunda json_valid CHECK + üretilmiş sütun var; bozuk JSON yalnız kısıtsız tabloda kurulur
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE sartname (id INTEGER, sira INTEGER, veri TEXT, surum INTEGER)")
    c.execute("CREATE TABLE musteri (id INTEGER, veri TEXT)")
    c.execute("INSERT INTO musteri VALUES (7, ?)",
              (bozuk if isinstance(bozuk, str) else json.dumps(bozuk, ensure_ascii=False),))
    with pytest.raises(ValueError, match=r"Müşteri kaydı 7\b.*şema 11 göçü yapılamadı"):
        database._sartname_musteri_gocu(c)


@pytest.mark.parametrize("bozuk", _O2_BOZUK[2:], ids=_O2_ADLAR[2:])
def test_o2_bozuk_musteri_kartinda_goc_geri_alinir(klasor, bozuk):
    sema10_yap(klasor, [M.kayit_kur("KURUM_AŞ")], [sartname()])
    with sqlite3.connect(klasor / "data" / "kalite.db") as c:
        c.execute("INSERT INTO musteri (id, sira, veri) VALUES (7, 7, ?)",
                  (json.dumps(bozuk, ensure_ascii=False),))
    with pytest.raises(Exception, match="Müşteri kaydı 7"):
        database.Database()
    with sqlite3.connect(klasor / "data" / "kalite.db") as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == 10          # geri alındı
        assert "musteri_id" not in json.loads(c.execute("SELECT veri FROM sartname").fetchone()[0])


# ── O-7 (2026-12-09 denetim): ön doğrulama bayat bellek değil, yenilenmiş veriyle ──
def test_o7_baska_baglantinin_karti_bayat_bellekle_reddedilmez(klasor):
    db, (a,) = _db_kartli(klasor, 1)
    kid = db.add_sartname(sartname(musteri_id=a))
    db2 = database.Database()
    yeni = db2.add_musteri(M.kayit_kur("İSKİ"))       # başka cihaz: yeni kart
    db2._c.close()
    with pytest.raises(database.CakismaHatasi):           # «müşteri kartı yok» değil: yenile + tekrar
        db.add_sartname(sartname(ad="Diğer", musteri_id=yeni))
    db.add_sartname(sartname(ad="Diğer", musteri_id=yeni))
    i = db.indeks("sartname", kid)
    db3 = database.Database()
    yeni2 = db3.add_musteri(M.kayit_kur("ASKİ"))
    db3._c.close()
    with pytest.raises(database.CakismaHatasi):
        db.update_sartname(i, dict(db.get_sartname()[i], musteri_id=yeni2))
    assert [r["musteri_id"] for r in db.get_sartname()] == [a, yeni]
    db._c.close()
