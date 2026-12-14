# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""app/database.py SQLite katmanı (2026-10-30): taşıma, kalıcılık, sıra, yedek, bozuk dosya.
Tüm testler geçici klasörde; gerçek data/ ve yedek/ klasörlerine dokunulmaz."""
import json
import sqlite3
from datetime import date

import pytest

from app import database

ORNEK = {
    "wps": [{"no": "WPS-001", "durum": "Aktif", "pqr": "PQR-001", "proses": "SAW",
             "detay": {"pasolar": [{"paso": "1", "akim": "500"}], "kaynakci": "Ömer Işık"}},
            {"no": "WPS-002", "durum": "İptal", "pqr": ""}],
    "pqr": [{"no": "PQR-001", "test": "Geçti", "diagram": {"tip": "V", "aci": 60}}],
    "std": [{"no": "API 5L", "status": "guncel", "lastCheck": "2026-10-27"},
            {"no": "ISO 21809-1", "status": "guncelleme", "lastCheck": ""}],
    "cert": [{"no": "C1", "ad": "ISO 9001", "bitis": "2027-05-01"},
             {"no": "C2", "ad": "EN 1090", "bitis": "2025-01-01"}],
    "itp": [],
    "sartname": [],
    "musteri": [],
}


@pytest.fixture
def klasor(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(database, "DATA_FILE", str(tmp_path / "data" / "data.json"))
    monkeypatch.setattr(database, "BACKUP_DIR", str(tmp_path / "yedek"))
    return tmp_path


def json_yaz(klasor, veri=ORNEK):
    (klasor / "data").mkdir(exist_ok=True)
    yol = klasor / "data" / "data.json"
    yol.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")
    return yol


def hepsi(db):
    return {b: db_get(db, b) for b in database.SECTIONS}


def db_get(db, b):
    return getattr(db, f"get_{b}")()


def test_ilk_kurulum_ornek_veri(klasor):
    db = database.Database()
    assert (klasor / "data" / "kalite.db").exists()
    assert hepsi(db) == database.SAMPLE_DATA
    assert not (klasor / "data" / "data.json").exists()   # artık JSON yazılmaz


def test_json_tasima_kayipsiz_ve_json_dokunulmaz(klasor):
    yol = json_yaz(klasor)
    once = yol.read_bytes()
    db = database.Database()
    assert hepsi(db) == ORNEK                              # sıra, iç içe alan, Türkçe aynı
    assert yol.read_bytes() == once
    assert hepsi(database.Database()) == ORNEK             # ikinci açılış DB'den


def test_db_varken_json_yeniden_tasinmaz(klasor):
    json_yaz(klasor)
    database.Database()
    json_yaz(klasor, dict(ORNEK, wps=[]))                  # JSON sonradan değişse de
    assert database.Database().get_wps() == ORNEK["wps"]


def test_yazma_islemleri_kalici_ve_sirali(klasor):
    json_yaz(klasor)
    db = database.Database()
    db.add_wps({"no": "WPS-003", "durum": "Aktif"})
    db.update_wps(0, dict(ORNEK["wps"][0], durum="Revizyon Bekliyor"))
    db.delete_wps(1)
    db.add_cert({"no": "C3", "bitis": "2028-01-01"})
    db.delete_cert(0)
    db.mark_std_checked(1, "2026", "guncel", title="Coatings")
    yeni = database.Database()
    assert [w["no"] for w in yeni.get_wps()] == ["WPS-001", "WPS-003"]
    assert yeni.get_wps()[0]["durum"] == "Revizyon Bekliyor"
    assert [c["no"] for c in yeni.get_cert()] == ["C2", "C3"]
    s = yeni.get_std()[1]
    assert (s["lastVer"], s["status"], s["title"], s["lastCheck"]) == \
        ("2026", "guncel", "Coatings", date.today().isoformat())
    assert yeni.wps_count_for_pqr("PQR-001") == 1


def test_turetilmis_sutunlar_sorgulanabilir(klasor):
    json_yaz(klasor)
    database.Database()
    with sqlite3.connect(klasor / "data" / "kalite.db") as c:
        assert c.execute("SELECT no FROM cert WHERE bitis < '2026-01-01'").fetchall() == [("C2",)]
        assert c.execute("SELECT no FROM wps WHERE durum = 'İptal'").fetchall() == [("WPS-002",)]
        assert c.execute("SELECT no FROM std WHERE status = 'guncelleme'").fetchall() == \
            [("ISO 21809-1",)]
        assert c.execute("PRAGMA user_version").fetchone()[0] == database.SEMA_SURUMU


def test_tum_veri_salt_okunur(klasor):
    json_yaz(klasor)
    database.Database()
    yol = str(klasor / "data" / "kalite.db")
    assert database.tum_veri(yol) == ORNEK
    with pytest.raises(sqlite3.OperationalError):          # sunucu yazamaz
        database._baglan(yol, salt_okunur=True).execute("DELETE FROM wps")


def test_gunluk_yedek_gecerli_ve_14_gun(klasor):
    json_yaz(klasor)
    database.Database()._c.close()                         # ilk açılış: bugünün yedeği
    yedek = klasor / "yedek"
    for g in range(1, 20):                                 # eski günlerin yedekleri
        (yedek / f"auto_kalite_2026-01-{g:02d}.db").write_bytes(b"")
    database.Database()
    bugun = yedek / f"auto_kalite_{date.today().isoformat()}.db"
    assert database.tum_veri(str(bugun)) == ORNEK
    assert len(list(yedek.glob("auto_kalite_*.db"))) == database.AUTO_BACKUP_KEEP


def test_bozuk_db_sessizce_ezilmez(klasor):
    (klasor / "data").mkdir()
    db_yolu = klasor / "data" / "kalite.db"
    db_yolu.write_bytes(b"bu bir veritabani degil" * 100)
    with pytest.raises(database.VeritabaniHatasi, match="bozuk"):
        database.Database()
    assert db_yolu.read_bytes() == b"bu bir veritabani degil" * 100
    assert list((klasor / "yedek").glob("kalite_BOZUK_*.db"))


def test_bozuk_json_tasinmaz(klasor):
    (klasor / "data").mkdir()
    (klasor / "data" / "data.json").write_text("{yarim", encoding="utf-8")
    with pytest.raises(database.VeritabaniHatasi, match="data.json"):
        database.Database()
    assert not (klasor / "data" / "kalite.db").exists()


# ── Doğrulama ajanı bulguları (2026-10-30) ───────────────────────────
def test_db_silinince_eski_jsondan_sessizce_kurulmaz(klasor):
    json_yaz(klasor)
    db = database.Database()
    db.add_wps({"no": "WPS-YENI"})                          # taşımadan sonraki değişiklik
    db._c.close()
    (klasor / "data" / "kalite.db").unlink()
    with pytest.raises(database.VeritabaniHatasi, match="yedek"):
        database.Database()                                # donmuş data.json'dan kurmaz
    assert not (klasor / "data" / "kalite.db").exists()


def test_yetim_wal_yeni_db_ye_karismaz(klasor):
    json_yaz(klasor)
    db = database.Database()
    for i in range(50):
        db.add_wps({"no": f"W{i}"})
    data = klasor / "data"
    wal = (data / "kalite.db-wal").read_bytes()
    shm = (data / "kalite.db-shm").read_bytes()
    db._c.close()                                          # "çökme" benzetimi
    for f in ("kalite.db", database.TASINDI_ISARETI):     # hiç kullanılmamış kurulum gibi
        (data / f).unlink()
    for f in (klasor / "yedek").glob("auto_kalite_*.db"):
        f.unlink()
    (data / "kalite.db-wal").write_bytes(wal)
    (data / "kalite.db-shm").write_bytes(shm)
    assert database.Database().get_wps() == ORNEK["wps"]   # 55 değil
    assert list((klasor / "yedek").glob("kalite_YETIM_*-wal"))


def test_kilitli_db_bozuk_sayilmaz(klasor, monkeypatch):
    json_yaz(klasor)
    database.Database()._c.close()
    monkeypatch.setattr(database, "KILIT_BEKLEME", 0.1)
    kilit = sqlite3.connect(klasor / "data" / "kalite.db")
    kilit.execute("PRAGMA locking_mode=EXCLUSIVE")   # WAL'da okuyucuyu da engeller
    kilit.execute("BEGIN EXCLUSIVE")
    kilit.execute("UPDATE wps SET sira = sira")
    try:
        with pytest.raises(database.VeritabaniHatasi, match="kilitli"):
            database.Database()
    finally:
        kilit.rollback(); kilit.close()
    assert not list((klasor / "yedek").glob("kalite_BOZUK_*"))


def test_acilamayan_db_anlamli_hata(klasor):
    (klasor / "data" / "kalite.db").mkdir(parents=True)    # dosya yerine klasör
    with pytest.raises(database.VeritabaniHatasi):
        database.Database()


@pytest.mark.parametrize("icerik", ['[1, 2]', '{"wps": null}', '{"wps": [{"a": NaN}]}',
                                    '{"wps": [1]}'])
def test_yapisal_bozuk_json_anlamli_hata(klasor, icerik):
    (klasor / "data").mkdir()
    (klasor / "data" / "data.json").write_text(icerik, encoding="utf-8")
    with pytest.raises(database.VeritabaniHatasi, match="data.json"):
        database.Database()
    assert not list((klasor / "data").glob("kalite.db*"))


def test_yazma_hatasinda_bellek_degismez(klasor):
    json_yaz(klasor)
    db = database.Database()
    once = json.loads(json.dumps(db.get_std()))
    db._c.close()                                          # yazma başarısız olsun
    with pytest.raises(database.VeritabaniHatasi):
        db.mark_std_checked(0, "2099", "guncelleme")
    with pytest.raises(database.VeritabaniHatasi):
        db.add_cert({"no": "X"})
    assert db.get_std() == once and len(db.get_cert()) == len(ORNEK["cert"])


def test_yeni_sema_surumu_reddedilir(klasor):
    json_yaz(klasor)
    database.Database()._c.close()
    with sqlite3.connect(klasor / "data" / "kalite.db") as c:
        c.execute("PRAGMA user_version = 99")
    with pytest.raises(database.VeritabaniHatasi, match="sürüm"):
        database.Database()


def test_ornek_veriyle_kurulum_isaret_birakmaz(klasor):
    database.Database()._c.close()                         # data.json yok → örnek veri
    assert not (klasor / "data" / database.TASINDI_ISARETI).exists()


def test_tasima_disk_hatasi_anlamli_ve_isaretsiz(klasor, monkeypatch):
    json_yaz(klasor)
    def bozuk(*a, **k):
        raise OSError("disk dolu")
    monkeypatch.setattr(database.os, "replace", bozuk)
    with pytest.raises(database.VeritabaniHatasi, match="disk dolu"):
        database.Database()
    data = klasor / "data"
    assert not (data / database.TASINDI_ISARETI).exists()
    assert not (data / "kalite.db").exists() and not list(data.glob("*.tasima"))


# ── Antigravity denetimi (DENETIM-RAPORU-ARAYUZ-TABLET-SQLITE-2026-10-30) ──
def test_isaret_eksikse_acilista_tamamlanir(klasor):
    # BULGU-01: replace ile işaret arasında çökme → DB var, işaret yok; koruma kendini onarır
    json_yaz(klasor)
    database.Database()._c.close()
    isaret = klasor / "data" / database.TASINDI_ISARETI
    isaret.unlink()
    database.Database()._c.close()
    assert isaret.exists()


def test_isaret_ve_db_silinse_de_yedek_varken_jsondan_kurulmaz(klasor):
    # BULGU-02: kalite.db* birlikte silinirse yedekler eski SQLite kullanımını ele verir
    json_yaz(klasor)
    database.Database()._c.close()
    for f in (klasor / "data").glob("kalite.db*"):
        f.unlink()
    with pytest.raises(database.VeritabaniHatasi, match="yedek"):
        database.Database()
    assert not (klasor / "data" / "kalite.db").exists()


# ── Kimlik/yetki/değişiklik kaydı (şema 2, 2026-10-30) ───────────────
from app import kimlik as KM  # noqa: E402

SIFRE = "Guclu-Sifre-1"


def oturumlu(klasor, rol=KM.DUZENLEYICI):
    json_yaz(klasor)
    db = database.Database()
    KM.kullanici_ekle(db._c, "ali", SIFRE, rol, yapan=None)
    db.kullanici = KM.giris(db._c, "ali", SIFRE)
    return db


def test_sema1_veritabani_yedeklenip_yukseltilir(klasor):
    json_yaz(klasor)
    database.Database()._c.close()
    yol = klasor / "data" / "kalite.db"
    with sqlite3.connect(yol) as c:                         # şema 1'e geri indir (benzetim)
        for b in database.SECTIONS:
            c.execute(f"ALTER TABLE {b} DROP COLUMN surum")
        for t in ("kullanicilar", "cihaz_kilit", "cihaz_hata", "oturumlar", "guvenlik",
                  "degisiklikler"):
            c.execute(f"DROP TABLE {t}")
        c.execute("PRAGMA user_version = 1")
    db = database.Database()
    assert {b: db_get(db, b) for b in database.SECTIONS} == ORNEK
    assert db._c.execute("PRAGMA user_version").fetchone()[0] == database.SEMA_SURUMU == 12
    yedek = list((klasor / "yedek").glob("kalite_SEMA1_YEDEK_*.db"))
    assert len(yedek) == 1 and database.tum_veri(str(yedek[0])) == ORNEK


def test_sema2_veritabani_sema3e_yukseltilir(klasor):
    """Şema 3 (V-7-15): cihaz_hata tablosu; şema 2 dosyası yedeklenip yükseltilir."""
    json_yaz(klasor)
    database.Database()._c.close()
    yol = klasor / "data" / "kalite.db"
    with sqlite3.connect(yol) as c:
        c.execute("DROP TABLE cihaz_hata")
        c.execute("PRAGMA user_version = 2")
    db = database.Database()
    assert {b: db_get(db, b) for b in database.SECTIONS} == ORNEK
    assert db._c.execute("PRAGMA user_version").fetchone()[0] == database.SEMA_SURUMU
    db._c.execute("SELECT ip, ad, adet, son FROM cihaz_hata").fetchall()
    assert len(list((klasor / "yedek").glob("kalite_SEMA2_YEDEK_*.db"))) == 1


def test_degisiklik_kaydi_kim_ne_zaman_once_sonra(klasor):
    db = oturumlu(klasor)
    db.add_cert({"no": "C9", "bitis": "2030-01-01"})
    db.update_cert(0, dict(ORNEK["cert"][0], bitis="2031-01-01"))
    db.delete_wps(1)
    k = db.degisiklik_kayitlari()
    assert [(x["islem"], x["bolum"], x["kullanici"], x["kaynak"]) for x in k] == [
        ("sil", "wps", "ali", "masaustu"), ("guncelle", "cert", "ali", "masaustu"),
        ("ekle", "cert", "ali", "masaustu")]
    assert k[1]["once"]["bitis"] == "2027-05-01" and k[1]["sonra"]["bitis"] == "2031-01-01"
    assert k[0]["kayit_no"] == "WPS-002" and k[0]["sonra"] is None


def test_okuyucu_yazamaz(klasor):
    db = oturumlu(klasor, KM.OKUYUCU)
    with pytest.raises(database.YetkiHatasi):
        db.add_wps({"no": "X"})
    with pytest.raises(database.YetkiHatasi):
        db.update_std(0, {"no": "Y"})
    assert db.get_wps() == ORNEK["wps"] and db.degisiklik_kayitlari() == []


def test_baska_cihaz_degistirince_cakisma_ve_yenileme(klasor):
    db = oturumlu(klasor)
    diger = database._baglan(database.db_yolu())             # tablet sunucusunun yazması
    kid, surum = db._ids["cert"][0], db._surum["cert"][0]
    database.kayit_guncelle(diger, "cert", kid, dict(ORNEK["cert"][0], ad="TABLETTEN"), surum,
                            "veli", "tablet")
    assert db.disaridan_degisti()
    with pytest.raises(database.CakismaHatasi):
        db.update_cert(0, dict(ORNEK["cert"][0], ad="MASAUSTU"))   # eski görünümden yazamaz
    assert db.get_cert()[0]["ad"] == "TABLETTEN"                  # liste yenilendi
    db.update_cert(0, dict(db.get_cert()[0], ad="MASAUSTU"))       # yeniden deneyince olur
    assert database.tum_veri(database.db_yolu())["cert"][0]["ad"] == "MASAUSTU"


def test_kayit_surumu_eskiyse_reddedilir(klasor):
    json_yaz(klasor)
    database.Database()._c.close()
    c = database._baglan(database.db_yolu())
    kid = c.execute("SELECT id FROM wps ORDER BY sira").fetchone()[0]
    yeni = database.kayit_guncelle(c, "wps", kid, {"no": "W1"}, 0, "a", "tablet")
    assert yeni == 1
    with pytest.raises(database.CakismaHatasi):
        database.kayit_guncelle(c, "wps", kid, {"no": "W2"}, 0, "b", "tablet")   # eski sürüm
    with pytest.raises(database.CakismaHatasi):
        database.kayit_sil(c, "wps", 99999, 0, "b", "tablet")


def test_gecersiz_bolum_adi_reddedilir(klasor):
    json_yaz(klasor)
    database.Database()._c.close()
    c = database._baglan(database.db_yolu())
    with pytest.raises(database.VeritabaniHatasi):
        database.kayit_ekle(c, "wps; DROP TABLE wps", {"no": "x"}, "a", "tablet")


def test_tablet_girisi_masaustu_yazmasini_engellemez(klasor):
    # data_version her yazmada artar (giriş/oturum kaydı dahil): yalnız KAYIT değişikliği sayılır
    db = oturumlu(klasor)
    diger = database._baglan(database.db_yolu())
    KM.kullanici_ekle(diger, "veli", SIFRE, KM.OKUYUCU, yapan=None)
    KM.oturum_ac(diger, KM.giris(diger, "veli", SIFRE, ip="10.0.0.5"), cihaz="tablet")
    assert not db.disaridan_degisti()
    db.update_cert(0, dict(ORNEK["cert"][0], ad="masaüstü"))         # çakışma hatası yok


# ── Antigravity 2026-10-30 BULGU-01: açık pencere sırasında 3 sn yenilemesi ─────────────
def tablet():
    return database._baglan(database.db_yolu())


def tablet_guncelle(kid, **alan):
    c = tablet()
    veri, surum = c.execute("SELECT veri, surum FROM cert WHERE id = ?", (kid,)).fetchone()
    database.kayit_guncelle(c, "cert", kid, dict(json.loads(veri), **alan), surum, "veli",
                            "tablet")


def test_pencere_acikken_yenileme_tablet_degisikligini_ezdirmez(klasor):
    db = oturumlu(klasor)
    a = db.anahtar("cert", 0)                       # düzenleme penceresi açıldı
    tablet_guncelle(a[0], ad="TABLETTEN")
    db.yeniden_yukle()                              # pencere açıkken 3 sn tıkı
    with pytest.raises(database.CakismaHatasi):
        db.update_cert(0, dict(ORNEK["cert"][0], ad="MASAUSTU"), anahtar=a)
    assert database.tum_veri(database.db_yolu())["cert"][0]["ad"] == "TABLETTEN"


def test_pencere_acikken_ustteki_kayit_silinirse_dogru_kayit_yazilir(klasor):
    db = oturumlu(klasor)
    a = db.anahtar("cert", 1)                       # C2 düzenleniyor
    c = tablet()
    database.kayit_sil(c, "cert", db._ids["cert"][0], 0, "veli", "tablet")   # C1 silindi
    db.yeniden_yukle()                              # indeksler kaydı: C2 artık 0
    db.update_cert(1, dict(ORNEK["cert"][1], ad="MASAUSTU"), anahtar=a)
    assert database.tum_veri(database.db_yolu())["cert"] == [dict(ORNEK["cert"][1], ad="MASAUSTU")]
    assert db.get_cert() == [dict(ORNEK["cert"][1], ad="MASAUSTU")]


def test_pencere_acikken_ustteki_kayit_silinirse_dogru_kayit_silinir(klasor):
    db = oturumlu(klasor)
    db.add_wps({"no": "WPS-003"})
    a = db.anahtar("wps", 1)                        # WPS-002 için silme onayı açık
    database.kayit_sil(tablet(), "wps", db._ids["wps"][0], 0, "veli", "tablet")
    db.yeniden_yukle()
    db.delete_wps(1, anahtar=a)                     # eski indeks artık WPS-003'ü gösteriyor
    assert [w["no"] for w in database.tum_veri(database.db_yolu())["wps"]] == ["WPS-003"]


def test_pencere_acikken_kayit_silindiyse_cakisma(klasor):
    db = oturumlu(klasor)
    a = db.anahtar("cert", 0)
    database.kayit_sil(tablet(), "cert", a[0], 0, "veli", "tablet")
    db.yeniden_yukle()
    with pytest.raises(database.CakismaHatasi):
        db.update_cert(0, {"no": "C1", "ad": "MASAUSTU"}, anahtar=a)
    assert [c["no"] for c in database.tum_veri(database.db_yolu())["cert"]] == ["C2"]


def test_silinen_kaydin_id_si_yeni_kayda_verilmez(klasor):
    # id yeniden kullanılırsa eski anahtar (id, sürüm 0) başka bir kaydı ezer (tablet formu dahil)
    db = oturumlu(klasor)
    a = db.anahtar("cert", 1)                       # en büyük id
    database.kayit_sil(tablet(), "cert", a[0], 0, "veli", "tablet")
    kid = database.kayit_ekle(tablet(), "cert", {"no": "C3"}, "veli", "tablet")
    assert kid != a[0]
    db.yeniden_yukle()
    with pytest.raises(database.CakismaHatasi):
        database.kayit_guncelle(tablet(), "cert", a[0], {"no": "eski form"}, a[1], "x", "tablet")


# ── Antigravity 2026-10-30 BULGU-02: salt okunur URI yüzde-kodlanmalı ──────────────────
@pytest.mark.parametrize("ad", ["Proje #1", "test%20dir", "QUALITY PROGRAM", "Güncel İş ı"])
def test_salt_okunur_baglanti_ozel_karakterli_klasorde(tmp_path, monkeypatch, ad):
    kok = tmp_path / ad
    kok.mkdir()
    monkeypatch.setattr(database, "DATA_DIR", str(kok / "data"))
    monkeypatch.setattr(database, "DATA_FILE", str(kok / "data" / "data.json"))
    monkeypatch.setattr(database, "BACKUP_DIR", str(kok / "yedek"))
    json_yaz(kok)
    database.Database()._c.close()
    assert database.tum_veri(database.db_yolu()) == ORNEK


# ── Antigravity 2026-10-30 NOT-01: günlük yedek tek dosya (WAL bayrağı yok) ────────────
def test_gunluk_yedek_tek_dosya_wal_kipinde_degil(klasor):
    json_yaz(klasor)
    db = database.Database()
    yedek = next((klasor / "yedek").glob("auto_kalite_*.db"))
    with sqlite3.connect(yedek) as c:
        assert c.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
    c.close()
    db._c.close()
    assert not list((klasor / "yedek").glob("auto_kalite_*.db-*"))
    assert database.tum_veri(str(yedek)) == ORNEK


def test_eszamanli_eklemeler_ayni_id_ye_carpmaz(klasor):
    # Doğrulama ajanı: id artık programda hesaplanıyor; MAX okuma ile INSERT arası atomik olmalı
    import threading
    json_yaz(klasor)
    database.Database()._c.close()
    hatalar, idler = [], []

    def ekle(n):
        c = database._baglan(database.db_yolu())
        for k in range(25):
            try:
                idler.append(database.kayit_ekle(c, "wps", {"no": f"T{n}-{k}"}, "x", "tablet"))
            except Exception as e:
                hatalar.append(e)
        c.close()
    isler = [threading.Thread(target=ekle, args=(n,)) for n in range(4)]
    for t in isler:
        t.start()
    for t in isler:
        t.join()
    assert hatalar == [] and len(set(idler)) == 100


# ── Plan 5a: itp bölümü ─────────────────────────────────────────────
MUSTERI_AD = "ÖRNEK BORU SANAYİ A.Ş."


def musteri_ac(db):
    """İlk müşteri kartını (id 1) açar; kart varsa dokunmaz (2026-11-17: ITP müşteri ister)."""
    from app import musteri as M
    if not db.get_musteri():
        db.add_musteri(M.kayit_kur(MUSTERI_AD))


def itp_ekle(db, r):
    musteri_ac(db)
    return db.add_itp(r)


def itp_kaydi(no="QP-1", rev="0", durum="taslak"):
    # kilitli kayıt tutarlı olmalı (denetim BULGU-01): görüntü dolu, onaylıda onay bilgisi
    kilitli = durum != "taslak"
    return {"no": no, "rev": rev, "rev_sira": 0, "durum": durum,
            "baslik": {"musteri": MUSTERI_AD}, "musteri_id": 1, "sablon": "x",
            "kalemler": [], "onek_duzelt": False, "siparis_ozel": [], "son_aktarim": None,
            "goruntu": {"__tur": "Dokuman"} if kilitli else None,
            "onay": {"tarih": "01.11.2026", "not": "", "kaydeden": "x"}
            if durum == "onayli" else None}


def kilitli_itp(db, durum="onayli"):
    """Kilitli kayıt yalnız onay ya da «Yeni rev»le oluşur (Antigravity tam program BULGU-06):
    onaylıda tek kayıt, revizede kaynak (indeks 0) + yeni taslak."""
    itp_ekle(db, itp_kaydi())
    if durum == "onayli":
        db.update_itp(0, itp_kaydi(durum="onayli"), anahtar=db.anahtar("itp", 0))
    else:
        db.itp_yeni_rev(0, itp_kaydi(durum="revize"), dict(itp_kaydi(rev="1"), rev_sira=1),
                        anahtar=db.anahtar("itp", 0))


def test_sema3_veritabani_sema4e_yukseltilir_ve_eski_yedek_okunur(klasor):
    json_yaz(klasor)
    database.Database()._c.close()
    yol = klasor / "data" / "kalite.db"
    with sqlite3.connect(yol) as c:
        c.execute("DROP TABLE itp")
        c.execute("PRAGMA user_version = 3")
    db = database.Database()
    assert db._c.execute("PRAGMA user_version").fetchone()[0] == database.SEMA_SURUMU
    assert {b: db_get(db, b) for b in database.SECTIONS} == ORNEK
    yedek = list((klasor / "yedek").glob("kalite_SEMA3_YEDEK_*.db"))
    assert len(yedek) == 1 and database.tum_veri(str(yedek[0])) == ORNEK   # itp tablosu yok: boş


def test_data_json_itp_anahtarsiz_tasinir(klasor):
    eski = {b: k for b, k in ORNEK.items() if b != "itp"}
    json_yaz(klasor, eski)
    assert database.Database().get_itp() == []


def test_itp_ekle_id_doner_guncelle_sil(klasor):
    db = oturumlu(klasor)
    kid = itp_ekle(db, itp_kaydi())
    assert db.anahtar("itp", 0) == (kid, 0)
    db.update_itp(0, dict(itp_kaydi(), rev="0"), anahtar=(kid, 0))
    db.delete_itp(0, anahtar=(kid, 1))
    assert db.get_itp() == []
    assert database.Database().get_itp() == []


def test_okuyucu_itp_yazamaz(klasor):
    db = oturumlu(klasor, rol=KM.OKUYUCU)
    with pytest.raises(database.YetkiHatasi):
        itp_ekle(db, itp_kaydi())


def test_kilitli_itp_yalniz_yonetici_gerekceyle_siler_ve_kaydeder(klasor):
    db = oturumlu(klasor, rol=KM.DUZENLEYICI)
    kilitli_itp(db)
    from app.itp.kayit import KayitHatasi
    with pytest.raises(KayitHatasi, match="yönetici"):
        db.delete_itp(0, gerekce="x")
    KM.kullanici_ekle(db._c, "yon", SIFRE, KM.YONETICI, yapan=None)
    db.kullanici = KM.giris(db._c, "yon", SIFRE)
    with pytest.raises(KayitHatasi, match="gerekçe"):
        db.delete_itp(0, gerekce=" ")
    db.delete_itp(0, gerekce="yanlış sipariş")
    olay = db._c.execute("SELECT olay, kullanici, yapan, ayrinti FROM guvenlik "
                         "WHERE olay = 'itp_kilitli_sil'").fetchone()
    assert olay == ("itp_kilitli_sil", "QP-1 Rev.0", "yon", "yanlış sipariş")


def test_itp_yeni_rev_tek_islemde_yarim_kalmaz(klasor, monkeypatch):
    """Eskiyi kilitleme + yeniyi ekleme tek işlem: ikinci adım düşerse ikisi de geri alınır."""
    db = oturumlu(klasor)
    itp_ekle(db, itp_kaydi())
    gercek = database._kaydet_degisiklik

    def bozuk(c, b, kid, islem, *a):
        if islem == "ekle":
            raise sqlite3.OperationalError("disk dolu")
        return gercek(c, b, kid, islem, *a)
    monkeypatch.setattr(database, "_kaydet_degisiklik", bozuk)
    with pytest.raises(database.VeritabaniHatasi):
        db.itp_yeni_rev(0, itp_kaydi(durum="revize"), dict(itp_kaydi(rev="1"), rev_sira=1),
                        anahtar=db.anahtar("itp", 0))
    monkeypatch.setattr(database, "_kaydet_degisiklik", gercek)
    assert [(r["rev"], r["durum"]) for r in database.Database().get_itp()] == [("0", "taslak")]
    assert [(r["rev"], r["durum"]) for r in db.get_itp()] == [("0", "taslak")]


def test_itp_yeni_rev_iki_kayit_yazar(klasor):
    db = oturumlu(klasor)
    itp_ekle(db, itp_kaydi())
    kid = db.itp_yeni_rev(0, itp_kaydi(durum="revize"), dict(itp_kaydi(rev="1"), rev_sira=1),
                          anahtar=db.anahtar("itp", 0))
    assert [(r["rev"], r["durum"]) for r in db.get_itp()] == [("0", "revize"), ("1", "taslak")]
    assert db.indeks("itp", kid) == 1


def test_kilitli_itp_veritabani_katmaninda_da_guncellenemez(klasor):
    db = oturumlu(klasor)
    kilitli_itp(db)
    from app.itp.kayit import KayitHatasi
    with pytest.raises(KayitHatasi, match="kilitli"):
        db.update_itp(0, itp_kaydi(), anahtar=db.anahtar("itp", 0))
    with pytest.raises(KayitHatasi, match="kilitli"):
        db.itp_yeni_rev(0, itp_kaydi(durum="revize"), itp_kaydi(rev="1"))
    assert db.get_itp()[0]["durum"] == "onayli"


@pytest.mark.parametrize("bozuk", [
    dict(itp_kaydi(), durum="onayli"),                      # görüntüsüz, onaysız onaylı
    dict(itp_kaydi(durum="onayli"), goruntu=None),          # görüntüsüz kilit
    dict(itp_kaydi(durum="onayli"), onay=None),             # onay bilgisi yok
    dict(itp_kaydi(), durum="revize"),                      # görüntüsüz revize
    dict(itp_kaydi(), durum="kilitsiz"),                    # bilinmeyen durum
])
def test_tutarsiz_itp_veritabanina_yazilamaz(klasor, bozuk):
    """Denetim BULGU-01: onay akışı atlanarak görüntüsüz kilit yazılırsa kayıt açılınca çöker."""
    db = oturumlu(klasor)
    itp_ekle(db, itp_kaydi())
    from app.itp.kayit import KayitHatasi
    with pytest.raises(KayitHatasi):
        db.update_itp(0, bozuk, anahtar=db.anahtar("itp", 0))
    with pytest.raises(KayitHatasi):
        itp_ekle(db, bozuk)
    with pytest.raises(KayitHatasi):
        db.itp_yeni_rev(0, bozuk, itp_kaydi(rev="1"), anahtar=db.anahtar("itp", 0))
    with pytest.raises(KayitHatasi):
        db.itp_yeni_rev(0, None, bozuk, anahtar=db.anahtar("itp", 0))
    assert [(r["rev"], r["durum"]) for r in database.Database().get_itp()] == [("0", "taslak")]


def test_kilitli_silme_ve_gerekce_kaydi_tek_islem(klasor, monkeypatch):
    db = oturumlu(klasor, rol=KM.YONETICI)
    kilitli_itp(db, "revize")

    def bozuk(*a, **k):
        raise sqlite3.OperationalError("disk dolu")
    monkeypatch.setattr(database.kimlik, "_olay", bozuk)
    with pytest.raises(database.VeritabaniHatasi):
        db.delete_itp(0, gerekce="yanlış")
    assert len(database.Database().get_itp()) == 2 and len(db.get_itp()) == 2


# ── Plan 5b: sartname bölümü ─────────────────────────────────────────
def sartname_kaydi(ad="KURUM_B Genel Şartname", rev="0", durum="taslak"):
    from app.itp import sartname as S
    v = dict(S.kayit_kur("KURUM_B", ad), rev=rev, durum=durum)
    v["maddeler"] = [{"id": "m1", "kontrol": "hidrostatik", "grup": "", "kaynak": "7.2.4",
                      "tur": "metin", "sutun": "frekans",
                      "metin": {"tr": "Her boru", "en": "Every pipe"}}]
    return v


def yururlukte_ekle(db, **k):
    """Kilitli kayıt yalnız taslak → yürürlükte geçişiyle oluşur (doğrulama ORTA-2)."""
    kid = db.add_sartname(sartname_kaydi(**k))
    i = db.indeks("sartname", kid)
    db.update_sartname(i, sartname_kaydi(durum="yururlukte", **k), anahtar=db.anahtar("sartname", i))
    return kid


def test_sema4_veritabani_sema5e_yukseltilir_ve_eski_yedek_okunur(klasor):
    json_yaz(klasor)
    database.Database()._c.close()
    yol = klasor / "data" / "kalite.db"
    with sqlite3.connect(yol) as c:
        c.execute("DROP TABLE sartname")
        c.execute("PRAGMA user_version = 4")
    db = database.Database()
    assert db._c.execute("PRAGMA user_version").fetchone()[0] == database.SEMA_SURUMU
    assert {b: db_get(db, b) for b in database.SECTIONS} == ORNEK
    yedek = list((klasor / "yedek").glob("kalite_SEMA4_YEDEK_*.db"))
    assert len(yedek) == 1 and database.tum_veri(str(yedek[0])) == ORNEK   # tablosuz: boş


def test_sartname_ekle_guncelle_sil_ve_degisiklik_kaydi(klasor):
    db = oturumlu(klasor)
    kid = db.add_sartname(sartname_kaydi())
    assert db.anahtar("sartname", 0) == (kid, 0)
    db.update_sartname(0, dict(sartname_kaydi(), no="ÇBŞ-1"), anahtar=(kid, 0))
    assert database.Database().get_sartname()[0]["no"] == "ÇBŞ-1"
    kayit_no = db._c.execute("SELECT kayit_no FROM degisiklikler WHERE bolum = 'sartname' "
                             "ORDER BY id").fetchall()
    assert kayit_no == [("KURUM_B Genel Şartname",), ("ÇBŞ-1",)]   # no boşsa ad
    db.delete_sartname(0, anahtar=(kid, 1))
    assert db.get_sartname() == [] and database.Database().get_sartname() == []


def test_okuyucu_sartname_yazamaz(klasor):
    db = oturumlu(klasor, rol=KM.OKUYUCU)
    with pytest.raises(database.YetkiHatasi):
        db.add_sartname(sartname_kaydi())


def test_kilitli_sartname_guncellenemez(klasor):
    from app.itp.sartname import SartnameHatasi
    db = oturumlu(klasor)
    yururlukte_ekle(db)
    with pytest.raises(SartnameHatasi, match="kilitli"):
        db.update_sartname(0, sartname_kaydi(), anahtar=db.anahtar("sartname", 0))
    with pytest.raises(SartnameHatasi, match="kilitli"):
        db.sartname_yeni_rev(0, sartname_kaydi(durum="revize"), sartname_kaydi(rev="1"))
    assert db.get_sartname()[0]["durum"] == "yururlukte"


def test_sartname_yeni_rev_iki_kayit_tek_islem(klasor, monkeypatch):
    db = oturumlu(klasor)
    db.add_sartname(sartname_kaydi())
    gercek = database._kaydet_degisiklik

    def bozuk(c, b, kid, islem, *a):
        if islem == "ekle":
            raise sqlite3.OperationalError("disk dolu")
        return gercek(c, b, kid, islem, *a)
    monkeypatch.setattr(database, "_kaydet_degisiklik", bozuk)
    with pytest.raises(database.VeritabaniHatasi):
        db.sartname_yeni_rev(0, sartname_kaydi(durum="revize"), dict(sartname_kaydi(rev="1"), rev_sira=1),
                             anahtar=db.anahtar("sartname", 0))
    monkeypatch.setattr(database, "_kaydet_degisiklik", gercek)
    assert [(r["rev"], r["durum"]) for r in database.Database().get_sartname()] == [("0", "taslak")]
    kid = db.sartname_yeni_rev(0, sartname_kaydi(durum="revize"), dict(sartname_kaydi(rev="1"), rev_sira=1),
                               anahtar=db.anahtar("sartname", 0))
    assert [(r["rev"], r["durum"]) for r in db.get_sartname()] == [("0", "revize"), ("1", "taslak")]
    assert db.indeks("sartname", kid) == 1


def test_kilitli_sartname_yonetici_gerekceyle_siler(klasor, monkeypatch):
    from app.itp.sartname import SartnameHatasi
    db = oturumlu(klasor, rol=KM.DUZENLEYICI)
    yururlukte_ekle(db)
    with pytest.raises(SartnameHatasi, match="yönetici"):
        db.delete_sartname(0, gerekce="x")
    KM.kullanici_ekle(db._c, "yon", SIFRE, KM.YONETICI, yapan=None)
    db.kullanici = KM.giris(db._c, "yon", SIFRE)

    def bozuk(*a, **k):
        raise sqlite3.OperationalError("disk dolu")
    gercek = database.kimlik._olay
    monkeypatch.setattr(database.kimlik, "_olay", bozuk)
    with pytest.raises(database.VeritabaniHatasi):
        db.delete_sartname(0, gerekce="yanlış")
    # undo() DEĞİL: klasor fikstürünün yollarını da geri alır, gerçek data/ açılır
    monkeypatch.setattr(database.kimlik, "_olay", gercek)
    assert len(database.Database().get_sartname()) == 1       # tek işlem: silme geri alındı
    db.delete_sartname(0, gerekce="yanlış kurum")
    olay = db._c.execute("SELECT olay, kullanici, yapan, ayrinti FROM guvenlik "
                         "WHERE olay = 'sartname_kilitli_sil'").fetchone()
    assert olay == ("sartname_kilitli_sil", "KURUM_B / KURUM_B Genel Şartname Rev.0", "yon",
                    "yanlış kurum")


def test_kilitli_sartname_yonetici_gerekceyle_duzeltir(klasor, monkeypatch):
    from app.itp.sartname import SartnameHatasi
    db = oturumlu(klasor, rol=KM.YONETICI)
    yururlukte_ekle(db)
    duz = sartname_kaydi(durum="yururlukte")
    duz["maddeler"][0]["metin"] = {"tr": "Her 10 boru", "en": "Every 10 pipes"}
    with pytest.raises(SartnameHatasi, match="'rev'"):
        db.sartname_kilitli_duzelt(0, dict(duz, rev="1"), "x")

    def bozuk(*a, **k):
        raise sqlite3.OperationalError("disk dolu")
    gercek = database.kimlik._olay
    monkeypatch.setattr(database.kimlik, "_olay", bozuk)
    with pytest.raises(database.VeritabaniHatasi):
        db.sartname_kilitli_duzelt(0, duz, "yazım hatası")
    monkeypatch.setattr(database.kimlik, "_olay", gercek)   # undo() değil (yolları geri alır)
    assert database.Database().get_sartname()[0]["maddeler"][0]["metin"]["tr"] == "Her boru"
    db.sartname_kilitli_duzelt(0, duz, "yazım hatası", anahtar=db.anahtar("sartname", 0))
    assert db.get_sartname()[0]["maddeler"][0]["metin"]["tr"] == "Her 10 boru"
    assert db.get_sartname()[0]["durum"] == "yururlukte"
    olay = db._c.execute("SELECT olay, kullanici, ayrinti FROM guvenlik "
                         "WHERE olay = 'sartname_kilitli_duzelt'").fetchone()
    assert olay == ("sartname_kilitli_duzelt", "KURUM_B / KURUM_B Genel Şartname Rev.0", "yazım hatası")


def test_duzenleyici_kilitli_sartnameyi_duzeltemez(klasor):
    from app.itp.sartname import SartnameHatasi
    db = oturumlu(klasor, rol=KM.DUZENLEYICI)
    yururlukte_ekle(db)
    with pytest.raises(SartnameHatasi, match="yönetici"):
        db.sartname_kilitli_duzelt(0, sartname_kaydi(durum="yururlukte"), "x")


@pytest.mark.parametrize("bozuk", [
    dict(sartname_kaydi(), durum="kilitsiz"),
    dict(sartname_kaydi(), tur="baska"),
    {k: v for k, v in sartname_kaydi().items() if k != "maddeler"},
    dict(sartname_kaydi(), maddeler=[{"id": "m1", "kontrol": "yok", "grup": "", "kaynak": "",
                                       "tur": "metin", "sutun": "kabul",
                                       "metin": {"tr": "x", "en": ""}}]),
    dict(sartname_kaydi(durum="yururlukte"), maddeler=[]) | {"maddeler": [
        {"id": "m1", "kontrol": "hidrostatik", "grup": "", "kaynak": "", "tur": "metin",
         "sutun": "kabul", "metin": {"tr": "", "en": ""}}]},          # kilitli + boş TR
])
def test_tutarsiz_sartname_yazilamaz(klasor, bozuk):
    from app.itp.sartname import SartnameHatasi
    db = oturumlu(klasor)
    db.add_sartname(sartname_kaydi())
    with pytest.raises(SartnameHatasi):
        db.update_sartname(0, bozuk, anahtar=db.anahtar("sartname", 0))
    with pytest.raises(SartnameHatasi):
        db.add_sartname(bozuk)
    with pytest.raises(SartnameHatasi):
        db.sartname_yeni_rev(0, None, bozuk, anahtar=db.anahtar("sartname", 0))
    assert [(r["rev"], r["durum"]) for r in database.Database().get_sartname()] == [("0", "taslak")]


# ── Doğrulama ORTA-2 / DÜŞÜK-5: veritabanı katmanı durum geçişlerini ve tekilliği korur ──
def _bos_maddeli(**k):
    return dict(sartname_kaydi(**k), maddeler=[])


@pytest.mark.parametrize("bozuk", [
    sartname_kaydi(durum="yururlukte"),             # kilitli kayıt doğrudan eklenemez
    sartname_kaydi(durum="revize"),
])
def test_sartname_yalniz_taslak_eklenir(klasor, bozuk):
    from app.itp.sartname import SartnameHatasi
    db = oturumlu(klasor)
    with pytest.raises(SartnameHatasi):
        db.add_sartname(bozuk)
    assert database.Database().get_sartname() == []


@pytest.mark.parametrize("bozuk", [
    _bos_maddeli(durum="yururlukte"),                # maddesiz kilit
    sartname_kaydi(rev="", durum="yururlukte"),      # rev'siz kilit
    sartname_kaydi(durum="revize"),                  # taslak → revize yalnız «Yeni rev»le
])
def test_sartname_guncellemede_gecersiz_gecis_reddedilir(klasor, bozuk):
    from app.itp.sartname import SartnameHatasi
    db = oturumlu(klasor)
    db.add_sartname(sartname_kaydi(rev=bozuk["rev"]))
    with pytest.raises(SartnameHatasi):
        db.update_sartname(0, bozuk, anahtar=db.anahtar("sartname", 0))
    assert database.Database().get_sartname()[0]["durum"] == "taslak"


def test_kilitli_duzeltme_maddeleri_bosaltamaz(klasor):
    from app.itp.sartname import SartnameHatasi
    db = oturumlu(klasor, rol=KM.YONETICI)
    yururlukte_ekle(db)
    with pytest.raises(SartnameHatasi, match="madde"):
        db.sartname_kilitli_duzelt(0, _bos_maddeli(durum="yururlukte"), "temizlik",
                                   anahtar=db.anahtar("sartname", 0))
    assert len(database.Database().get_sartname()[0]["maddeler"]) == 1


def test_sartname_yeni_rev_durumlari_korunur(klasor):
    from app.itp.sartname import SartnameHatasi
    db = oturumlu(klasor)
    db.add_sartname(sartname_kaydi())
    a = db.anahtar("sartname", 0)
    with pytest.raises(SartnameHatasi):              # yeni kayıt taslak olmalı
        db.sartname_yeni_rev(0, sartname_kaydi(durum="revize"),
                             sartname_kaydi(rev="1", durum="yururlukte"), anahtar=a)
    with pytest.raises(SartnameHatasi):              # kaynak "revize" olarak kilitlenir
        db.sartname_yeni_rev(0, sartname_kaydi(durum="yururlukte"), sartname_kaydi(rev="1"),
                             anahtar=a)
    with pytest.raises(SartnameHatasi):              # taslak kaynak kilitlenmeden bırakılamaz
        db.sartname_yeni_rev(0, None, sartname_kaydi(rev="1"), anahtar=a)
    assert [(r["rev"], r["durum"]) for r in database.Database().get_sartname()] == [("0", "taslak")]


def test_sartname_tekilligi_veritabaninda(klasor):
    from app.itp.sartname import SartnameHatasi
    db = oturumlu(klasor)
    db.add_sartname(sartname_kaydi())
    with pytest.raises(SartnameHatasi, match="zaten var"):        # aynı kurum + ad + rev
        db.add_sartname(sartname_kaydi())
    with pytest.raises(SartnameHatasi, match="zaten var"):        # aynı aileye yeni kayıt
        db.add_sartname(sartname_kaydi(rev="1"))
    db.add_sartname(sartname_kaydi(ad="KURUM_B Özel Teknik Şartname"))
    with pytest.raises(SartnameHatasi, match="zaten var"):        # başka aileye ad değişikliği
        db.update_sartname(1, sartname_kaydi(), anahtar=db.anahtar("sartname", 1))
    with pytest.raises(SartnameHatasi, match="zaten var"):        # yeni rev'de çakışan rev
        db.sartname_yeni_rev(0, sartname_kaydi(durum="revize"), dict(sartname_kaydi(), rev_sira=1),
                             anahtar=db.anahtar("sartname", 0))
    assert [r["ad"] for r in database.Database().get_sartname()] == [
        "KURUM_B Genel Şartname", "KURUM_B Özel Teknik Şartname"]


def test_degisiklik_kaydinda_ad_yedegi_yalniz_sartnamede(klasor):
    """Doğrulama DÜŞÜK-6: no'su boş sertifikada kayıt no'su eskisi gibi boş kalır."""
    db = oturumlu(klasor)
    db.add_cert({"no": "", "ad": "Ali Kaynakçı"})
    assert db._c.execute("SELECT kayit_no FROM degisiklikler WHERE bolum = 'cert'").fetchone() \
        == ("",)


# ── İkinci doğrulama BULGU-A / A2: yeni rev'de kaynağın kimliği ve revizyon sırası ──
@pytest.mark.parametrize("eski", [
    sartname_kaydi(ad="Başka Şartname", durum="revize"),   # kaynak başka aileye taşınamaz
    sartname_kaydi(rev="1", durum="revize"),                # geçmiş rev değiştirilemez
    dict(sartname_kaydi(durum="revize"), rev_sira=5),
])
def test_yeni_rev_kaynak_kimligi_degismez(klasor, eski):
    from app.itp.sartname import SartnameHatasi
    db = oturumlu(klasor)
    db.add_sartname(sartname_kaydi())
    with pytest.raises(SartnameHatasi):
        db.sartname_yeni_rev(0, eski, dict(sartname_kaydi(rev="2"), rev_sira=1),
                             anahtar=db.anahtar("sartname", 0))
    assert [(r["ad"], r["rev"], r["durum"]) for r in database.Database().get_sartname()] == [
        ("KURUM_B Genel Şartname", "0", "taslak")]


def test_yeni_rev_sirasi_ve_en_son_revizyon(klasor):
    from app.itp.sartname import SartnameHatasi
    db = oturumlu(klasor)
    yururlukte_ekle(db)
    with pytest.raises(SartnameHatasi):                       # rev_sira kaynak + 1 olmalı
        db.sartname_yeni_rev(0, None, sartname_kaydi(rev="1"), anahtar=db.anahtar("sartname", 0))
    db.sartname_yeni_rev(0, None, dict(sartname_kaydi(rev="1"), rev_sira=1),
                         anahtar=db.anahtar("sartname", 0))
    with pytest.raises(SartnameHatasi):                       # yalnız en son revizyondan
        db.sartname_yeni_rev(0, None, dict(sartname_kaydi(rev="2"), rev_sira=1),
                             anahtar=db.anahtar("sartname", 0))
    with pytest.raises(SartnameHatasi):                       # taslakta rev_sira değişmez
        db.update_sartname(1, dict(sartname_kaydi(rev="1"), rev_sira=7),
                           anahtar=db.anahtar("sartname", 1))
    assert [(r["rev"], r["rev_sira"]) for r in database.Database().get_sartname()] == [
        ("0", 0), ("1", 1)]


def test_cok_revizyonlu_ailede_taslak_adi_degismez(klasor):
    """Kullanıcı kararı 2026-11-01: ad değişince aile bölünmesin (tek revizyonlu taslakta serbest)."""
    from app.itp.sartname import SartnameHatasi
    db = oturumlu(klasor)
    db.add_sartname(sartname_kaydi())
    db.update_sartname(0, sartname_kaydi(ad="KURUM_B Genel Şartnamesi"), anahtar=db.anahtar("sartname", 0))
    db.sartname_yeni_rev(0, sartname_kaydi(ad="KURUM_B Genel Şartnamesi", durum="revize"),
                         dict(sartname_kaydi(ad="KURUM_B Genel Şartnamesi", rev="1"), rev_sira=1),
                         anahtar=db.anahtar("sartname", 0))
    for yeni in (dict(sartname_kaydi(ad="Yeni Ad", rev="1"), rev_sira=1),
                 dict(sartname_kaydi(ad="KURUM_B Genel Şartnamesi", rev="1"), rev_sira=1, kurum="KURUM_AŞ")):
        with pytest.raises(SartnameHatasi, match="revizyon"):
            db.update_sartname(1, yeni, anahtar=db.anahtar("sartname", 1))
    assert [r["ad"] for r in database.Database().get_sartname()] == ["KURUM_B Genel Şartnamesi"] * 2


def test_ailede_tur_degismez(klasor):
    """Kullanıcı kararı 2026-11-01: genel / özel teknik türü revizyonlar arasında değişmez."""
    from app.itp.sartname import SartnameHatasi
    db = oturumlu(klasor)
    yururlukte_ekle(db)
    with pytest.raises(SartnameHatasi, match="tür"):              # yeni rev başka türde açılamaz
        db.sartname_yeni_rev(0, None, dict(sartname_kaydi(rev="1"), rev_sira=1, tur="ozel"),
                             anahtar=db.anahtar("sartname", 0))
    db.sartname_yeni_rev(0, None, dict(sartname_kaydi(rev="1"), rev_sira=1),
                         anahtar=db.anahtar("sartname", 0))
    with pytest.raises(SartnameHatasi, match="tür"):              # çok revizyonlu ailede taslak
        db.update_sartname(1, dict(sartname_kaydi(rev="1"), rev_sira=1, tur="ozel"),
                           anahtar=db.anahtar("sartname", 1))
    db.add_sartname(sartname_kaydi(ad="Tek Revizyonlu"))           # tek revizyonlu taslakta serbest
    db.update_sartname(2, dict(sartname_kaydi(ad="Tek Revizyonlu"), tur="ozel"),
                       anahtar=db.anahtar("sartname", 2))
    assert [r["tur"] for r in database.Database().get_sartname()] == ["genel", "genel", "ozel"]


# ── Antigravity 5b-1 denetimi (2026-11-02) ──
def test_sartname_yeni_rev_kaynak_icerigi_degismez(klasor):
    """BULGU-01: taslak kaynak olduğu gibi revize olur; maddesi değiştirilerek kilitlenemez."""
    from app.itp.sartname import SartnameHatasi
    db = oturumlu(klasor)
    db.add_sartname(sartname_kaydi())
    eski = sartname_kaydi(durum="revize")
    eski["maddeler"][0]["metin"] = {"tr": "Değiştirilmiş", "en": "Changed"}
    with pytest.raises(SartnameHatasi, match="olduğu gibi"):
        db.sartname_yeni_rev(0, eski, dict(sartname_kaydi(rev="1"), rev_sira=1),
                             anahtar=db.anahtar("sartname", 0))
    assert database.Database().get_sartname()[0]["maddeler"][0]["metin"]["tr"] == "Her boru"


def test_itp_yeni_rev_kaynak_icerigi_degismez(klasor):
    """BULGU-01 (kullanıcı kararı: ITP'ye de): kaynak yalnız durum + görüntüyle kilitlenir;
    son aktarım varsa görüntü odur."""
    from app.itp.kayit import KayitHatasi
    db = oturumlu(klasor)
    son = {"__tur": "Dokuman", "x": 1}
    itp_ekle(db, dict(itp_kaydi(), son_aktarim=son))
    yeni = dict(itp_kaydi(rev="1"), rev_sira=1)
    for eski in (dict(itp_kaydi(durum="revize"), kalemler=["sızdırılmış"], son_aktarim=son,
                      goruntu=son),
                 dict(itp_kaydi(durum="revize"), son_aktarim=son,
                      goruntu={"__tur": "Dokuman", "x": 2})):
        with pytest.raises(KayitHatasi, match="olduğu gibi"):
            db.itp_yeni_rev(0, eski, yeni, anahtar=db.anahtar("itp", 0))
    assert [r["durum"] for r in database.Database().get_itp()] == ["taslak"]
    db.itp_yeni_rev(0, dict(itp_kaydi(durum="revize"), son_aktarim=son, goruntu=son), yeni,
                    anahtar=db.anahtar("itp", 0))
    assert [r["durum"] for r in database.Database().get_itp()] == ["revize", "taslak"]


def test_kilitli_kaynaktan_yeni_rev_surumu_islemde_denetlenir(klasor):
    """BULGU-05: kaynak zaten kilitliyken (eski None) de başka cihazdaki değişiklik yakalanır."""
    db = oturumlu(klasor)
    yururlukte_ekle(db)
    a = db.anahtar("sartname", 0)
    db._c.execute("UPDATE sartname SET surum = surum + 1 WHERE id = ?", (a[0],))
    db._c.commit()                                          # başka cihaz kaynağı değiştirdi
    with pytest.raises(database.CakismaHatasi):
        db.sartname_yeni_rev(0, None, dict(sartname_kaydi(rev="1"), rev_sira=1), anahtar=a)
    assert len(database.Database().get_sartname()) == 1


def test_5c1_sartname_sozlugu_kimlikle(klasor):
    db = oturumlu(klasor)
    kid = db.add_sartname(sartname_kaydi())
    assert db.sartname_sozlugu() == {kid: db.get_sartname()[0]}


# ── Müşteri listesi (2026-11-17): şema 8, kurallar, ad zinciri, göç ───────────────────────
def kart(ad=MUSTERI_AD, **k):
    from app import musteri as M
    return dict(M.kayit_kur(ad), **k)


def musterisiz(r):
    return {a: v for a, v in r.items() if a != "musteri_id"}


def test_sema8_taze_kurulumda_musteri_tablosu_var_no_indeksi_yok(klasor):
    db = database.Database()
    assert db._c.execute("PRAGMA user_version").fetchone()[0] == database.SEMA_SURUMU == 12
    assert db.get_musteri() == [] and db.musteri_sozlugu() == {}
    indeksler = {r[0] for r in db._c.execute("SELECT name FROM sqlite_master WHERE type = 'index'")}
    assert "musteri_no" not in indeksler and "wps_no" in indeksler    # musteri'de no sütunu yok
    assert database.SAMPLE_DATA["musteri"] == []


def test_musteri_ekle_guncelle_sil_ve_degisiklik_kaydi(klasor):
    db = oturumlu(klasor)
    kid = db.add_musteri(kart())
    assert db.anahtar("musteri", 0) == (kid, 0)
    assert db.musteri_sozlugu() == {kid: db.get_musteri()[0]}
    db.update_musteri(0, kart(durum="pasif"), anahtar=(kid, 0))
    assert database.Database().get_musteri()[0]["durum"] == "pasif"
    db.delete_musteri(0, anahtar=(kid, 1))
    assert db.get_musteri() == [] and database.Database().get_musteri() == []
    satirlar = db._c.execute("SELECT bolum, islem, kayit_no FROM degisiklikler WHERE bolum = "
                             "'musteri' ORDER BY id").fetchall()
    assert satirlar == [("musteri", "ekle", MUSTERI_AD), ("musteri", "guncelle", MUSTERI_AD),
                        ("musteri", "sil", MUSTERI_AD)]            # no yok: kayit_no = ad


def test_okuyucu_musteri_yazamaz(klasor):
    db = oturumlu(klasor, rol=KM.OKUYUCU)
    with pytest.raises(database.YetkiHatasi):
        db.add_musteri(kart())


def test_musteri_tekillik_ve_gecersiz_kayit_veritabaninda_denetlenir(klasor):
    from app.musteri import MusteriHatasi
    db = oturumlu(klasor)
    db.add_musteri(kart("İMALAT A.Ş."))
    with pytest.raises(MusteriHatasi, match="zaten kayıtlı"):
        db.add_musteri(kart("imalat a.ş."))
    with pytest.raises(MusteriHatasi, match="boş"):
        db.add_musteri(kart(""))
    db.add_musteri(kart("BAŞKA A.Ş."))
    with pytest.raises(MusteriHatasi, match="zaten kayıtlı"):
        db.update_musteri(1, kart("İmalat A.Ş."), anahtar=db.anahtar("musteri", 1))
    assert [m["ad"] for m in database.Database().get_musteri()] == ["İMALAT A.Ş.", "BAŞKA A.Ş."]


def test_kullanilmis_musteri_silinemez_kullanilmamis_silinir(klasor):
    from app.musteri import MusteriHatasi
    db = oturumlu(klasor)
    itp_ekle(db, itp_kaydi())
    bos = db.add_musteri(kart("KULLANILMAYAN A.Ş."))
    with pytest.raises(MusteriHatasi, match="1 ITP kaydında.*pasife"):
        db.delete_musteri(0, anahtar=db.anahtar("musteri", 0))
    j = db.indeks("musteri", bos)
    db.delete_musteri(j, anahtar=db.anahtar("musteri", j))
    assert [m["ad"] for m in db.get_musteri()] == [MUSTERI_AD]


def zincir_ortami(klasor):
    """Bir müşteri; iki taslak, bir onaylı ITP (üçü de karta bağlı) + başka müşterinin taslağı."""
    db = oturumlu(klasor)
    itp_ekle(db, itp_kaydi("QP-1"))
    itp_ekle(db, itp_kaydi("QP-2"))
    itp_ekle(db, itp_kaydi("QP-3"))
    db.update_itp(2, itp_kaydi("QP-3", durum="onayli"), anahtar=db.anahtar("itp", 2))
    diger = db.add_musteri(kart("DİĞER A.Ş."))
    db.add_itp(dict(itp_kaydi("QP-4"), musteri_id=diger, baslik={"musteri": "DİĞER A.Ş."}))
    return db


def test_ad_degisikligi_taslaklara_yansir_kilitli_degismez(klasor):
    db = zincir_ortami(klasor)
    kilitli_once = json.dumps(db.get_itp()[2], sort_keys=True)
    surum_once = [db.anahtar("itp", i)[1] for i in range(4)]
    degisim_once = db._c.execute("SELECT COUNT(*) FROM degisiklikler").fetchone()[0]
    yeni_ad = "ÖRNEK BORU SANAYİ ANONİM ŞİRKETİ"
    db.update_musteri(0, kart(yeni_ad), anahtar=db.anahtar("musteri", 0))
    for d in (database.Database(), db):                                # diskten ve bellekten
        assert d.get_musteri()[0]["ad"] == yeni_ad
        assert [r["baslik"]["musteri"] for r in d.get_itp()] == [yeni_ad] * 2 + [MUSTERI_AD,
                                                                                "DİĞER A.Ş."]
        assert json.dumps(d.get_itp()[2], sort_keys=True) == kilitli_once   # onaylı: aynen
        sonra = [d.anahtar("itp", i)[1] for i in range(4)]
        assert sonra == [surum_once[0] + 1, surum_once[1] + 1, surum_once[2], surum_once[3]]
    # 1 müşteri + 2 taslak = 3 değişiklik kaydı; kilitli ve başka müşteri yok
    assert db._c.execute("SELECT COUNT(*) FROM degisiklikler").fetchone()[0] == degisim_once + 3


def test_ad_disi_degisiklik_itp_kayitlarina_dokunmaz(klasor):
    db = zincir_ortami(klasor)
    sor = "SELECT COUNT(*) FROM degisiklikler WHERE bolum = 'itp'"
    once = db._c.execute(sor).fetchone()[0]
    db.update_musteri(0, kart(adres="Adres"), anahtar=db.anahtar("musteri", 0))
    assert db._c.execute(sor).fetchone()[0] == once
    assert db.get_itp()[0]["baslik"]["musteri"] == MUSTERI_AD


def test_ad_degisikligi_tek_islemde_ortada_hata_hicbiri_yazilmaz(klasor, monkeypatch):
    db = zincir_ortami(klasor)
    gercek = database._kaydet_degisiklik

    def bozuk(c, b, kid, islem, *a):
        if b == "itp" and islem == "guncelle":
            raise sqlite3.OperationalError("disk dolu")
        return gercek(c, b, kid, islem, *a)
    monkeypatch.setattr(database, "_kaydet_degisiklik", bozuk)
    with pytest.raises(database.VeritabaniHatasi):
        db.update_musteri(0, kart("YENİ AD A.Ş."), anahtar=db.anahtar("musteri", 0))
    monkeypatch.setattr(database, "_kaydet_degisiklik", gercek)
    for d in (database.Database(), db):
        assert d.get_musteri()[0]["ad"] == MUSTERI_AD
        assert {r["baslik"]["musteri"] for r in d.get_itp()[:3]} == {MUSTERI_AD}


def test_ad_degisikligi_surum_cakismasi_hicbiri_yazilmaz(klasor):
    db = zincir_ortami(klasor)
    eski = db.anahtar("musteri", 0)
    db.update_musteri(0, kart(adres="x"), anahtar=eski)               # sürüm 1 oldu
    with pytest.raises(database.CakismaHatasi):
        db.update_musteri(0, kart("ESKİ SÜRÜMLE A.Ş."), anahtar=eski)
    assert db.get_musteri()[0]["ad"] == MUSTERI_AD
    assert db.get_itp()[0]["baslik"]["musteri"] == MUSTERI_AD


def test_itp_ekleme_musteri_kurali(klasor):
    from app.itp.kayit import KayitHatasi
    db = oturumlu(klasor)
    musteri_ac(db)
    with pytest.raises(KayitHatasi, match="Müşteri seçilmedi"):
        db.add_itp(musterisiz(itp_kaydi()))
    with pytest.raises(KayitHatasi, match="listede yok"):
        db.add_itp(dict(itp_kaydi(), musteri_id=99))
    with pytest.raises(KayitHatasi, match="uyuşmuyor"):
        db.add_itp(dict(itp_kaydi(), baslik={"musteri": "BAŞKA AD"}))
    db.update_musteri(0, kart(durum="pasif"), anahtar=db.anahtar("musteri", 0))
    with pytest.raises(KayitHatasi, match="pasif"):
        db.add_itp(itp_kaydi())
    assert db.get_itp() == []


def test_itp_guncelleme_musteri_kurali_pasif_taslak_kaydedilemez_v_m_9(klasor):
    from app.itp.kayit import KayitHatasi
    db = oturumlu(klasor)
    itp_ekle(db, itp_kaydi())
    db.update_musteri(0, kart(durum="pasif"), anahtar=db.anahtar("musteri", 0))
    with pytest.raises(KayitHatasi, match="pasif; önce müşteri listesinden etkinleştirin"):
        db.update_itp(0, dict(itp_kaydi(), sablon="y"), anahtar=db.anahtar("itp", 0))
    assert db.get_itp()[0]["sablon"] == "x"                            # yazılmadı; kayıt okunur
    db.update_musteri(0, kart(), anahtar=db.anahtar("musteri", 0))
    db.update_itp(0, dict(itp_kaydi(), sablon="y"), anahtar=db.anahtar("itp", 0))
    assert db.get_itp()[0]["sablon"] == "y"                            # etkinleştirince kaydedilir
    with pytest.raises(KayitHatasi, match="uyuşmuyor"):
        db.update_itp(0, dict(itp_kaydi(), baslik={"musteri": "X"}), anahtar=db.anahtar("itp", 0))
    with pytest.raises(KayitHatasi, match="Müşteri seçilmedi"):
        db.update_itp(0, musterisiz(itp_kaydi()), anahtar=db.anahtar("itp", 0))


def _eski_musterisiz_kayit(db):
    """Eski kayıt: müşterisi yok (göçten önce yazılmış); doğrudan SQL ile."""
    db._c.execute("INSERT INTO itp (id, sira, veri) VALUES (1, 0, ?)",
                  (json.dumps(musterisiz(itp_kaydi()), ensure_ascii=False),))
    db._c.commit()
    db.yeniden_yukle()


def test_v_m_5_musterisiz_eski_kayit_onaylanamaz_revize_edilemez_ama_okunur(klasor):
    from app.itp.kayit import KayitHatasi
    db = oturumlu(klasor)
    _eski_musterisiz_kayit(db)
    assert db.get_itp()[0]["no"] == "QP-1"                             # okunur
    with pytest.raises(KayitHatasi, match="Müşteri seçilmedi"):
        db.update_itp(0, musterisiz(itp_kaydi(durum="onayli")), anahtar=db.anahtar("itp", 0))
    assert db.get_itp()[0]["durum"] == "taslak"
    # müşteri atanınca onaylanır
    musteri_ac(db)
    db.update_itp(0, itp_kaydi(), anahtar=db.anahtar("itp", 0))
    db.update_itp(0, itp_kaydi(durum="onayli"), anahtar=db.anahtar("itp", 0))
    assert db.get_itp()[0]["durum"] == "onayli"


def test_v_m_9_pasif_musteri_onay_kopya_ve_yeni_rev_acilamaz_okunur(klasor):
    from app.itp import kayit as R
    from app.itp.kayit import KayitHatasi
    db = oturumlu(klasor)
    itp_ekle(db, itp_kaydi("QP-1"))
    itp_ekle(db, itp_kaydi("QP-2"))
    db.update_itp(1, itp_kaydi("QP-2", durum="onayli"), anahtar=db.anahtar("itp", 1))
    db.update_musteri(0, kart(durum="pasif"), anahtar=db.anahtar("musteri", 0))
    mesaj = "pasif; önce müşteri listesinden etkinleştirin"
    assert [r["no"] for r in db.get_itp()] == ["QP-1", "QP-2"]          # okunur
    with pytest.raises(KayitHatasi, match=mesaj):                      # onay
        db.update_itp(0, itp_kaydi("QP-1", durum="onayli"), anahtar=db.anahtar("itp", 0))
    with pytest.raises(KayitHatasi, match=mesaj):                      # kopya
        R.kopyala(db.get_itp(), db.get_itp()[1], "QP-9", db.musteri_sozlugu())
    with pytest.raises(KayitHatasi, match=mesaj):                      # yeni rev (DB yolu)
        db.itp_yeni_rev(1, None, dict(itp_kaydi("QP-2", rev="1"), rev_sira=1),
                        anahtar=db.anahtar("itp", 1))
    with pytest.raises(KayitHatasi, match=mesaj):
        R.yeni_rev(db.get_itp(), db.get_itp()[1], firma="F", musteriler=db.musteri_sozlugu())
    assert [r["durum"] for r in database.Database().get_itp()] == ["taslak", "onayli"]


def test_v_m_5_musterisiz_kilitli_eski_kayitta_yeni_rev_acilamaz(klasor):
    from app.itp.kayit import KayitHatasi
    db = oturumlu(klasor)
    db._c.execute("INSERT INTO itp (id, sira, veri) VALUES (1, 0, ?)", (json.dumps(
        musterisiz(itp_kaydi(durum="onayli")), ensure_ascii=False),))   # eski, kilitli, müşterisiz
    db._c.commit()
    db.yeniden_yukle()
    with pytest.raises(KayitHatasi, match="Müşteri seçilmedi"):        # Y-1b + V-M-5
        db.itp_yeni_rev(0, None, dict(musterisiz(itp_kaydi(rev="1")), rev_sira=1),
                        anahtar=db.anahtar("itp", 0))
    assert [r["rev"] for r in db.get_itp()] == ["0"]


def sema7_yap(klasor, itp_listesi):
    """Şema 7 benzetimi: musteri tablosunu düşürür, ITP kayıtlarını (musteri_id'siz) ham yazar."""
    database.Database()._c.close()
    with sqlite3.connect(klasor / "data" / "kalite.db") as c:
        c.execute("DROP TABLE musteri")
        for i, r in enumerate(itp_listesi, start=1):
            c.execute("INSERT INTO itp (id, sira, veri) VALUES (?, ?, ?)",
                      (i, i, json.dumps(r, ensure_ascii=False)))
        c.execute("PRAGMA user_version = 7")


def eski_itp(no, musteri, durum="taslak"):
    r = dict(itp_kaydi(no, durum=durum), baslik={"musteri": musteri, "dokuman_no": no})
    del r["musteri_id"]
    return r


def test_goc_sema7_dosyasi_kartlar_baglanti_kilitli_degismez_yedek_idempotent(klasor):
    kayitlar = [eski_itp("QP-1", "KURUM_AŞ"), eski_itp("QP-2", "  kurum_aş "),
                eski_itp("QP-3", "KURUM_AS A.Ş.", durum="onayli"),
                eski_itp("QP-4", "   "), dict(eski_itp("QP-5", "x"), baslik="bozuk")]
    sema7_yap(klasor, kayitlar)
    db = database.Database()
    assert db._c.execute("PRAGMA user_version").fetchone()[0] == database.SEMA_SURUMU
    assert db.musteri_goc_ozeti == {
        "musteri": 2, "baglanan": 3, "bos": 1, "okunamayan": 1,
        # V-M-10: her eski ad -> bağlandığı kart (aynı karta birden çok eski ad bağlanabilir)
        "eslesme": [{"eski": "KURUM_AŞ", "kart": "KURUM_AŞ", "kayit": 1},
                    {"eski": "kurum_aş", "kart": "KURUM_AŞ", "kayit": 1},
                    {"eski": "KURUM_AS A.Ş.", "kart": "KURUM_AS A.Ş.", "kayit": 1}]}
    assert [m["ad"] for m in db.get_musteri()] == ["KURUM_AŞ", "KURUM_AS A.Ş."]
    assert all(m["varsayilan_sartnameler"] == [] and m["durum"] == "aktif"
               and all(m[a] == "" for a in ("yetkili", "telefon", "eposta", "adres"))
               for m in db.get_musteri())
    ids = list(db.musteri_sozlugu())
    itp = db.get_itp()
    assert [r.get("musteri_id") for r in itp] == [ids[0], ids[0], ids[1], None, None]
    assert itp[0]["baslik"]["musteri"] == "KURUM_AŞ" and itp[1]["baslik"]["musteri"] == "KURUM_AŞ"
    # kilitli kayıt: baslik ve goruntu aynen; yalnız bağlantı alanı eklendi
    assert musterisiz(itp[2]) == kayitlar[2] and itp[2]["musteri_id"] == ids[1]
    # bozuk/boş kayıt aynen
    assert itp[3] == kayitlar[3] and itp[4] == kayitlar[4]
    # yedek (göçten önce) ve değişiklik kayıtları
    yedek = list((klasor / "yedek").glob("kalite_SEMA7_YEDEK_*.db"))
    assert len(yedek) == 1
    assert [r["baslik"]["musteri"] for r in database.tum_veri(str(yedek[0]))["itp"][:2]] == \
        ["KURUM_AŞ", "  kurum_aş "]
    satirlar = db._c.execute("SELECT kullanici, kaynak, bolum, islem FROM degisiklikler "
                             "ORDER BY id").fetchall()
    kart, itp_g = ("sistem", "goc", "musteri", "ekle"), ("sistem", "goc", "itp", "guncelle")
    assert satirlar == [kart, itp_g, itp_g, kart, itp_g]   # kart, bağlanan kayıtları, sonraki kart
    # ikinci açılış: göç yok, değişiklik yok, özet yok
    db._c.close()
    db2 = database.Database()
    assert db2.musteri_goc_ozeti is None
    assert db2._c.execute("SELECT COUNT(*) FROM degisiklikler").fetchone()[0] == 5
    assert len(db2.get_musteri()) == 2


def test_goc_itpsiz_dosyada_kart_ve_ozet_yok(klasor):
    sema7_yap(klasor, [])
    db = database.Database()
    assert db.get_musteri() == [] and db.musteri_goc_ozeti is None
    assert db._c.execute("PRAGMA user_version").fetchone()[0] == database.SEMA_SURUMU


def test_goc_hata_verirse_tamami_geri_alinir_sonra_yeniden_denenebilir(klasor, monkeypatch):
    sema7_yap(klasor, [eski_itp("QP-1", "KURUM_AŞ")])
    gercek = database._kaydet_degisiklik

    def bozuk(c, b, kid, islem, *a):
        if b == "itp":
            raise sqlite3.OperationalError("disk dolu")
        return gercek(c, b, kid, islem, *a)
    monkeypatch.setattr(database, "_kaydet_degisiklik", bozuk)
    with pytest.raises(database.VeritabaniHatasi):
        database.Database()
    monkeypatch.setattr(database, "_kaydet_degisiklik", gercek)
    with sqlite3.connect(klasor / "data" / "kalite.db") as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == 7
        assert "musteri_id" not in c.execute("SELECT veri FROM itp").fetchone()[0]
    db = database.Database()
    assert db.musteri_goc_ozeti["baglanan"] == 1 and [m["ad"] for m in db.get_musteri()] == ["KURUM_AŞ"]



# ── Müşteri elle birleştirme (V-M-4, 2026-11-20) ──────────────────────
HEDEF_AD = "HEDEF BORU A.Ş."


GEREKCE = "Mükerrer kart"


def birlestirme_ortami(klasor, rol=KM.YONETICI):
    """Kaynak = MUSTERI_AD (id 1): QP-1 taslak, QP-2 onaylı. Hedef = HEDEF_AD: QP-3 taslak.
    C-O2 (2026-11-23): kaynakta onaylı kayıt olduğundan birleştirme Yönetici + gerekçe ister."""
    db = oturumlu(klasor, rol)
    itp_ekle(db, itp_kaydi("QP-1"))
    itp_ekle(db, itp_kaydi("QP-2"))
    db.update_itp(1, itp_kaydi("QP-2", durum="onayli"), anahtar=db.anahtar("itp", 1))
    hedef = db.add_musteri(kart(HEDEF_AD, telefon="0312", adres="Hedef adresi"))
    db.add_itp(dict(itp_kaydi("QP-3"), musteri_id=hedef, baslik={"musteri": HEDEF_AD}))
    return db, hedef


def hedef_anahtari(db, hedef):
    return db.anahtar("musteri", db.indeks("musteri", hedef))


def kopya(x):
    return json.loads(json.dumps(x, ensure_ascii=False))


def test_birlestirme_taslak_hedef_adini_alir_kilitli_degismez_kaynak_silinir(klasor):
    db, hedef = birlestirme_ortami(klasor)
    db.update_musteri(0, kart(telefon="9999", varsayilan_sartnameler=[{"kurum": "K", "ad": "S"}]),
                      anahtar=db.anahtar("musteri", 0))
    kilitli_once = kopya(db.get_itp()[1])
    hedef_once = kopya(db.musteri_sozlugu()[hedef])
    son_id = db._c.execute("SELECT MAX(id) FROM degisiklikler").fetchone()[0]
    sonuc = db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef), gerekce=GEREKCE)
    assert sonuc == {"taslak": 1, "kilitli": 1}
    for d in (database.Database(), db):                                # diskten ve bellekten
        assert d.musteri_sozlugu() == {hedef: hedef_once}              # hedef alanları aynen
        itp = d.get_itp()
        assert [r["musteri_id"] for r in itp] == [hedef] * 3
        assert [r["baslik"]["musteri"] for r in itp] == [HEDEF_AD, MUSTERI_AD, HEDEF_AD]
        assert musterisiz(itp[1]) == musterisiz(kilitli_once)          # kilitli: yalnız bağlantı
    satirlar = db._c.execute("SELECT bolum, islem FROM degisiklikler WHERE id > ? ORDER BY id",
                             (son_id,)).fetchall()
    assert satirlar == [("itp", "guncelle"), ("itp", "guncelle"), ("musteri", "sil")]
    db.update_itp(0, dict(db.get_itp()[0], sablon="y"), anahtar=db.anahtar("itp", 0))
    assert db.get_itp()[0]["sablon"] == "y"                            # taslak kaydedilebilir


@pytest.mark.parametrize("yonetici", [True, False])   # C-O2 (b): onaylı kaynak / yalnız taslak
def test_birlestirme_tek_islemde_ortada_hata_hicbiri_yazilmaz(klasor, monkeypatch, yonetici):
    db, hedef = (birlestirme_ortami(klasor) if yonetici else taslak_ortami(klasor))
    itp_once, mus_once = kopya(db.get_itp()), kopya(db.get_musteri())
    gercek = database._kaydet_degisiklik

    def bozuk(c, b, kid, islem, *a):
        if b == "musteri" and islem == "sil":
            raise sqlite3.OperationalError("disk dolu")
        return gercek(c, b, kid, islem, *a)
    monkeypatch.setattr(database, "_kaydet_degisiklik", bozuk)
    with pytest.raises(database.VeritabaniHatasi):
        db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef), gerekce=GEREKCE)
    monkeypatch.setattr(database, "_kaydet_degisiklik", gercek)
    for d in (database.Database(), db):
        assert d.get_itp() == itp_once and d.get_musteri() == mus_once


def test_birlestirme_hatalari_anlasilir_ve_hicbir_sey_degismez(klasor):
    from app.musteri import MusteriHatasi
    db, hedef = birlestirme_ortami(klasor)
    k, h = db.anahtar("musteri", 0), hedef_anahtari(db, hedef)
    with pytest.raises(MusteriHatasi, match="kendisiyle"):
        db.musteri_birlestir(k, k)
    with pytest.raises(MusteriHatasi, match="listede yok"):
        db.musteri_birlestir((99, 0), h)
    with pytest.raises(MusteriHatasi, match="listede yok"):
        db.musteri_birlestir(k, (99, 0))
    db.update_musteri(db.indeks("musteri", hedef), dict(db.musteri_sozlugu()[hedef], durum="pasif"),
                      anahtar=h)
    with pytest.raises(MusteriHatasi, match="pasif"):
        db.musteri_birlestir(k, hedef_anahtari(db, hedef))
    assert len(db.get_musteri()) == 2 and [r["musteri_id"] for r in db.get_itp()] == [1, 1, hedef]


def test_birlestirme_pasif_kaynak_kabul(klasor):
    db, hedef = birlestirme_ortami(klasor)
    db.update_musteri(0, kart(durum="pasif"), anahtar=db.anahtar("musteri", 0))
    db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef), gerekce=GEREKCE)
    assert list(db.musteri_sozlugu()) == [hedef]


def test_birlestirme_surum_cakismasi_hicbiri_yazilmaz(klasor):
    db, hedef = birlestirme_ortami(klasor)
    k = db.anahtar("musteri", 0)
    db.update_musteri(0, kart(adres="x"), anahtar=k)                  # kaynak pencere açıkken değişti
    with pytest.raises(database.CakismaHatasi):
        db.musteri_birlestir(k, hedef_anahtari(db, hedef), gerekce=GEREKCE)
    h = hedef_anahtari(db, hedef)
    db.update_musteri(db.indeks("musteri", hedef), dict(db.musteri_sozlugu()[hedef], adres="y"),
                      anahtar=h)                                         # hedef değişti
    with pytest.raises(database.CakismaHatasi):
        db.musteri_birlestir(db.anahtar("musteri", 0), h, gerekce=GEREKCE)
    for d in (database.Database(), db):
        assert len(d.get_musteri()) == 2 and [r["musteri_id"] for r in d.get_itp()] == [1, 1, hedef]
        assert d.get_itp()[0]["baslik"]["musteri"] == MUSTERI_AD


def test_okuyucu_birlestiremez(klasor):
    db, hedef = birlestirme_ortami(klasor)
    KM.kullanici_ekle(db._c, "okur", SIFRE, KM.OKUYUCU, yapan=None)
    db.kullanici = KM.giris(db._c, "okur", SIFRE)
    with pytest.raises(database.YetkiHatasi):
        db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef), gerekce=GEREKCE)
    assert len(db.get_musteri()) == 2


# ── C-O2 (Antigravity, KARAR 2026-11-23): kilitli kayıt içeren kartı yalnız Yönetici birleştirir ──
OLAY_BIRLESTIR = "musteri_birlestir_kilitli"


def taslak_ortami(klasor, rol=KM.DUZENLEYICI):
    """Kaynak = MUSTERI_AD (id 1): yalnız QP-1 taslak. Hedef = HEDEF_AD (kayıtsız)."""
    db = oturumlu(klasor, rol)
    itp_ekle(db, itp_kaydi("QP-1"))
    hedef = db.add_musteri(kart(HEDEF_AD))
    return db, hedef


def birlestirme_olaylari(db):
    return db._c.execute("SELECT olay, kullanici, yapan, ayrinti FROM guvenlik WHERE olay = ?",
                         (OLAY_BIRLESTIR,)).fetchall()


def durum_fotografi(db):
    """Diskten okunan tam durum: kartlar, ITP kayıtları, değişiklik ve güvenlik satırı sayıları."""
    d = database.Database()
    try:
        return (kopya(d.get_musteri()), kopya(d.get_itp()),
                d._c.execute("SELECT COUNT(*) FROM degisiklikler").fetchone()[0],
                d._c.execute("SELECT COUNT(*) FROM guvenlik").fetchone()[0])
    finally:
        d._c.close()


def test_c_o2_duzenleyici_yalniz_taslakli_karti_gerekcesiz_birlestirir_olay_yok(klasor):
    db, hedef = taslak_ortami(klasor)
    assert db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef)) == {
        "taslak": 1, "kilitli": 0}
    assert list(db.musteri_sozlugu()) == [hedef] and db.get_itp()[0]["musteri_id"] == hedef
    assert birlestirme_olaylari(db) == []


def test_c_o2_duzenleyici_kilitli_kayitli_karti_birlestiremez_hicbir_sey_yazilmaz(klasor):
    db, hedef = birlestirme_ortami(klasor, KM.DUZENLEYICI)
    once = durum_fotografi(db)
    for gerekce in ("", GEREKCE):
        with pytest.raises(database.YetkiHatasi, match="yalnız Yönetici"):
            db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef),
                                 gerekce=gerekce)
    assert durum_fotografi(db) == once


def test_c_o2_yonetici_kilitli_kayitli_karti_gerekceyle_birlestirir_tek_olay(klasor):
    db, hedef = birlestirme_ortami(klasor)
    son_id = db._c.execute("SELECT MAX(id) FROM degisiklikler").fetchone()[0]
    sonuc = db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef),
                                 gerekce="  Mükerrer kart  ")
    assert sonuc == {"taslak": 1, "kilitli": 1}
    assert birlestirme_olaylari(db) == [
        (OLAY_BIRLESTIR, f"{MUSTERI_AD} → {HEDEF_AD}", "ali", "Mükerrer kart")]
    satirlar = db._c.execute("SELECT bolum, islem FROM degisiklikler WHERE id > ? ORDER BY id",
                             (son_id,)).fetchall()
    assert satirlar == [("itp", "guncelle"), ("itp", "guncelle"), ("musteri", "sil")]
    assert [r["musteri_id"] for r in database.Database().get_itp()] == [hedef] * 3


def test_c_o2_yonetici_kilitli_kayitli_kartta_bos_gerekce_reddedilir(klasor):
    from app.musteri import MusteriHatasi
    db, hedef = birlestirme_ortami(klasor)
    once = durum_fotografi(db)
    for gerekce in ("", "   "):
        with pytest.raises(MusteriHatasi, match="gerekçe"):
            db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef),
                                 gerekce=gerekce)
    assert durum_fotografi(db) == once


def test_c_o2_olay_yazilamazsa_hicbir_sey_yazilmaz_gercek_trigger(klasor):
    db, hedef = birlestirme_ortami(klasor)
    db._c.execute("CREATE TRIGGER olay_yok BEFORE INSERT ON guvenlik "
                  "BEGIN SELECT RAISE(ABORT, 'guvenlik yazilamadi'); END")
    once = durum_fotografi(db)
    with pytest.raises(database.VeritabaniHatasi, match="guvenlik yazilamadi"):
        db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef), gerekce=GEREKCE)
    assert durum_fotografi(db) == once
    assert len(db.get_musteri()) == 2 and [r["musteri_id"] for r in db.get_itp()] == [1, 1, hedef]


def _plandan_sonra_baska_baglanti_onaylar(monkeypatch, diger):
    """Plan hesaplandıktan SONRA (işlemden önce) ikinci bağlantı kaynaktaki QP-1 taslağını onaylar."""
    from app import musteri as M
    gercek = M.birlestir_plani

    def plan(*a):
        sonuc = gercek(*a)
        diger.update_itp(0, itp_kaydi("QP-1", durum="onayli"), anahtar=diger.anahtar("itp", 0))
        return sonuc
    monkeypatch.setattr(M, "birlestir_plani", plan)


@pytest.mark.parametrize("onaylanan", [False, True])
def test_c_o2_plandan_sonra_onaylanan_kayit_islem_icinde_yakalanir_duzenleyici_red(
        klasor, monkeypatch, onaylanan):
    db, hedef = taslak_ortami(klasor)
    diger = oturumlu_ikinci(db)
    _plandan_sonra_baska_baglanti_onaylar(monkeypatch, diger)
    monkeypatch.setattr(db, "disaridan_degisti", lambda: False)   # denetim sonrası dar pencere
    k = {"onaylanan_itp": frozenset({db.anahtar("itp", 0)[0]})} if onaylanan else {}
    with pytest.raises(database.YetkiHatasi, match="yalnız Yönetici"):
        db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef), **k)
    d = database.Database()
    assert len(d.get_musteri()) == 2 and d.get_itp()[0]["musteri_id"] == 1     # hiçbir şey taşınmadı
    assert d.get_itp()[0]["durum"] == "onayli" and birlestirme_olaylari(d) == []


def test_c_o2_plandan_sonra_onaylanan_kayit_yoneticide_gerekcesiz_reddedilir(klasor, monkeypatch):
    from app.musteri import MusteriHatasi
    db, hedef = taslak_ortami(klasor, KM.YONETICI)
    _plandan_sonra_baska_baglanti_onaylar(monkeypatch, oturumlu_ikinci(db))
    monkeypatch.setattr(db, "disaridan_degisti", lambda: False)
    with pytest.raises(MusteriHatasi, match="gerekçe"):
        db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef))
    d = database.Database()
    assert len(d.get_musteri()) == 2 and d.get_itp()[0]["musteri_id"] == 1


@pytest.mark.parametrize("ortam", [taslak_ortami, birlestirme_ortami])
def test_c_o2_okuyucu_her_durumda_reddedilir(klasor, ortam):
    db, hedef = ortam(klasor)
    KM.kullanici_ekle(db._c, "okur", SIFRE, KM.OKUYUCU, yapan=None)
    db.kullanici = KM.giris(db._c, "okur", SIFRE)
    once = durum_fotografi(db)
    with pytest.raises(database.YetkiHatasi):
        db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef), gerekce=GEREKCE)
    assert durum_fotografi(db) == once


def test_c_o2_kullanicisiz_sistem_kipi_kilitli_karti_gerekceyle_birlestirir(klasor):
    """V-M-29 / V-M-38 emsali: kullanici=None (testler / araçlar) işlemi yapabilir, gerekçe yine zorunlu."""
    from app.musteri import MusteriHatasi
    db, hedef = birlestirme_ortami(klasor)
    db.kullanici = None
    with pytest.raises(MusteriHatasi, match="gerekçe"):
        db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef))
    db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef), gerekce=GEREKCE)
    assert birlestirme_olaylari(db) == [
        (OLAY_BIRLESTIR, f"{MUSTERI_AD} → {HEDEF_AD}", "sistem", GEREKCE)]


def test_c_o2_olay_adi_guvenlik_sayfasinda_cevrilir():
    from app.dil_en import EN
    from app.yonetim_sayfalari import OLAY_ADI
    assert EN[OLAY_ADI[OLAY_BIRLESTIR]]


# ── Y-1a / Y-1b (2026-11-20): ad düzeltmesi / birleştirme sonrası türetilen kayıt ─────────────
def test_y1_birlestirmeden_sonra_kilitli_kayittan_kopya_ve_yeni_rev_kartin_guncel_adini_alir(klasor):
    from app.itp import kayit as R
    db, hedef = birlestirme_ortami(klasor)
    db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef), gerekce=GEREKCE)
    kilitli = db.get_itp()[1]                                   # QP-2 onaylı: adı eski kart adı
    assert kilitli["baslik"]["musteri"] == MUSTERI_AD and kilitli["musteri_id"] == hedef
    k = R.kopyala(db.get_itp(), kilitli, "QP-9", db.musteri_sozlugu())
    assert k["baslik"]["musteri"] == HEDEF_AD
    db.add_itp(k)                                               # eskiden "uyuşmuyor" hatası
    eski, yeni = R.yeni_rev(db.get_itp(), kilitli, firma="F", musteriler=db.musteri_sozlugu())
    assert yeni["baslik"]["musteri"] == HEDEF_AD
    db.itp_yeni_rev(1, eski, yeni, anahtar=db.anahtar("itp", 1))
    assert [r["baslik"]["musteri"] for r in db.get_itp() if r["durum"] == "taslak"] == [HEDEF_AD] * 4


def test_y1_ad_duzeltmesinden_sonra_kilitli_kayittan_kopya(klasor):
    from app.itp import kayit as R
    db = zincir_ortami(klasor)
    db.update_musteri(0, kart("YENİ AD A.Ş."), anahtar=db.anahtar("musteri", 0))
    k = R.kopyala(db.get_itp(), db.get_itp()[2], "QP-9", db.musteri_sozlugu())
    assert k["baslik"]["musteri"] == "YENİ AD A.Ş."
    db.add_itp(k)


def test_y1_kart_yoksa_kopya_ve_yeni_rev_anlasilir_hata(klasor):
    from app.itp import kayit as R
    db = zincir_ortami(klasor)
    with pytest.raises(R.KayitHatasi, match="listede yok"):
        R.kopyala(db.get_itp(), db.get_itp()[2], "QP-9", {})
    with pytest.raises(R.KayitHatasi, match="listede yok"):
        R.yeni_rev(db.get_itp(), db.get_itp()[2], firma="F", musteriler={})


def test_y1b_itp_yeni_rev_musteri_denetiminden_gecer_ad_uyusmazligi_yazilmaz(klasor):
    from app.itp.kayit import KayitHatasi
    db = zincir_ortami(klasor)
    db.update_musteri(0, kart("YENİ AD A.Ş."), anahtar=db.anahtar("musteri", 0))
    yeni = dict(itp_kaydi("QP-3", rev="1"), rev_sira=1)         # eski adı taşıyor
    with pytest.raises(KayitHatasi, match="uyuşmuyor"):
        db.itp_yeni_rev(2, None, yeni, anahtar=db.anahtar("itp", 2))
    assert [r["rev"] for r in database.Database().get_itp()] == ["0", "0", "0", "0"]


# ── D-1 (2026-11-20): plan ile işlem arasında kaynağa bağlanan ITP kaydı ─────────────────────
def _plandan_sonra_baska_baglanti_itp_baglar(monkeypatch, diger, kid):
    """Plan hesaplandıktan SONRA (işlemden önce) ikinci bağlantı kaynak karta ITP bağlar."""
    from app import musteri as M
    gercek = M.birlestir_plani

    def plan(*a):
        sonuc = gercek(*a)
        diger.add_itp(dict(itp_kaydi("QP-8"), musteri_id=kid))
        return sonuc
    monkeypatch.setattr(M, "birlestir_plani", plan)


@pytest.mark.parametrize("yonetici", [True, False])   # C-O2 (b): onaylı kaynak / yalnız taslak
def test_d1_birlestirme_planindan_sonra_kaynaga_itp_baglanirsa_cakisma_hicbir_sey_yazilmaz(
        klasor, monkeypatch, yonetici):
    db, hedef = (birlestirme_ortami(klasor) if yonetici else taslak_ortami(klasor))
    kaynak = db.anahtar("musteri", 0)[0]
    onceki = [r["musteri_id"] for r in db.get_itp()]
    diger = oturumlu_ikinci(db)
    _plandan_sonra_baska_baglanti_itp_baglar(monkeypatch, diger, kaynak)
    monkeypatch.setattr(db, "disaridan_degisti", lambda: False)   # denetim sonrası dar pencere
    with pytest.raises(database.CakismaHatasi):
        db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef), gerekce=GEREKCE)
    d = database.Database()
    assert kaynak in d.musteri_sozlugu()                         # kaynak silinmedi
    assert [r["musteri_id"] for r in d.get_itp()] == onceki + [kaynak]   # hiçbiri değişmedi
    assert {r["musteri_id"] for r in d.get_itp()} <= set(d.musteri_sozlugu())          # sarkan bağ yok


def test_d1_silme_kontrolunden_sonra_kaynaga_itp_baglanirsa_cakisma(klasor, monkeypatch):
    from app import musteri as M
    db = oturumlu(klasor)
    kid = db.add_musteri(kart("BOŞ A.Ş."))
    diger = oturumlu_ikinci(db)
    gercek = M.sil_kontrol

    def kontrol(*a):
        gercek(*a)                                               # bellekte kullanılmıyor görünür
        diger.add_itp(dict(itp_kaydi("QP-8"), musteri_id=kid, baslik={"musteri": "BOŞ A.Ş."}))
    monkeypatch.setattr(M, "sil_kontrol", kontrol)
    # _yazma_oncesi'nin veri-sürümü denetimi ile işlem arasındaki dar pencere: denetim geçmiş sayılır
    monkeypatch.setattr(db, "disaridan_degisti", lambda: False)
    with pytest.raises(database.CakismaHatasi):
        db.delete_musteri(0, anahtar=db.anahtar("musteri", 0))
    d = database.Database()
    assert kid in d.musteri_sozlugu() and d.get_itp()[0]["musteri_id"] == kid


def oturumlu_ikinci(db):
    """Aynı veritabanı dosyasına ikinci bağlantı (başka cihaz benzetimi)."""
    diger = database.Database()
    diger.kullanici = db.kullanici
    return diger


def test_v_m_10_goc_eslesmesi_ayni_eski_ad_birlesir_kayit_sayisi_ve_sira(klasor):
    kayitlar = [eski_itp("QP-1", "KURUM_B  Genel"), eski_itp("QP-2", "kurum_b genel"),
                eski_itp("QP-3", " KURUM_B Genel "), eski_itp("QP-4", "Ağır Sanayi")]
    sema7_yap(klasor, kayitlar)
    db = database.Database()
    assert db.musteri_goc_ozeti["eslesme"] == [
        {"eski": "KURUM_B Genel", "kart": "KURUM_B Genel", "kayit": 2},     # boşluk farkı aynı eski ad sayılır
        {"eski": "kurum_b genel", "kart": "KURUM_B Genel", "kayit": 1},
        {"eski": "Ağır Sanayi", "kart": "Ağır Sanayi", "kayit": 1}]
    assert db.musteri_goc_ozeti["baglanan"] == 4


# ── O-2 (2026-11-20): Yönetici, müşterisiz kilitli kayda YALNIZ müşteri bağlantısını ekler ─────────
def _o2_kilitli_musterisiz(db, durum="onayli"):
    """Müşteri listesinden önce onaylanmış eski kayıt: kilitli, musteri_id yok, ad kopyası boş;
    doğrudan SQL ile (onay artık müşteri ister, V-M-5). Müşteri kartı (id 1) de açılır.
    Döner: kayıttaki ham JSON metni."""
    k, db.kullanici = db.kullanici, None                               # kart: rolden bağımsız
    musteri_ac(db)
    db.kullanici = k
    r = dict(musterisiz(itp_kaydi(durum=durum)), baslik={"musteri": "", "dokuman_no": "QP-1"},
             son_aktarim={"__tur": "Dokuman", "aktarim": "müşteriye giden"})
    metin = json.dumps(r, ensure_ascii=False)
    db._c.execute("INSERT INTO itp (id, sira, veri) VALUES (1, 0, ?)", (metin,))
    db._c.commit()
    db.yeniden_yukle()
    return metin


def _ham_itp(db, kid=1):
    return db._c.execute("SELECT veri FROM itp WHERE id = ?", (kid,)).fetchone()[0]


# V-M-28/29 (2026-11-20): bağlama belge adı (burada kart adı: özel değil) ve gerekçe ister
BAG = dict(belge_adi=MUSTERI_AD, gerekce="eski kayıt")


def kart_anahtari(db, kid=1):
    return db.anahtar("musteri", db.indeks("musteri", kid))


@pytest.mark.parametrize("durum", ["onayli", "revize"])
def test_o2_yonetici_kilitli_musterisiz_kayda_yalniz_baglanti_ekler_icerik_bayt_bayt_ayni(
        klasor, durum):
    db = oturumlu(klasor, KM.YONETICI)
    ham_once = _o2_kilitli_musterisiz(db, durum)
    son_id = db._c.execute("SELECT MAX(id) FROM degisiklikler").fetchone()[0]
    db.itp_musteri_bagla(0, kart_anahtari(db), **BAG, anahtar=db.anahtar("itp", 0))
    # belge içeriği bayt bayt aynı; yalnız sona musteri_id eklenir
    assert _ham_itp(db) == ham_once[:-1] + ', "musteri_id": 1}'
    once = json.loads(ham_once)
    for d in (database.Database(), db):                                # diskten ve bellekten
        r = d.get_itp()[0]
        assert r["musteri_id"] == 1 and musterisiz(r) == once
        assert r["baslik"]["musteri"] == ""                            # ad kopyası boş kalır
    satirlar = db._c.execute("SELECT kullanici, bolum, islem, once, sonra FROM degisiklikler "
                             "WHERE id > ? ORDER BY id", (son_id,)).fetchall()
    assert len(satirlar) == 1 and satirlar[0][:3] == ("ali", "itp", "guncelle")   # denetim izi
    assert "musteri_id" not in json.loads(satirlar[0][3])
    assert json.loads(satirlar[0][4])["musteri_id"] == 1


def test_o2_baglantidan_sonra_yeni_rev_ve_kopya_acilir_taslak_kartin_adini_alir(klasor):
    from app.itp import kayit as R
    db = oturumlu(klasor, KM.YONETICI)
    _o2_kilitli_musterisiz(db)
    with pytest.raises(R.KayitHatasi, match="Müşteri seçilmedi"):    # önce: V-M-5 engeller
        R.yeni_rev(db.get_itp(), db.get_itp()[0], firma="F", musteriler=db.musteri_sozlugu())
    db.itp_musteri_bagla(0, kart_anahtari(db), **BAG, anahtar=db.anahtar("itp", 0))
    kilitli = db.get_itp()[0]
    eski, yeni = R.yeni_rev(db.get_itp(), kilitli, firma="F", musteriler=db.musteri_sozlugu())
    assert eski is None and yeni["baslik"]["musteri"] == MUSTERI_AD
    db.itp_yeni_rev(0, eski, yeni, anahtar=db.anahtar("itp", 0))
    db.add_itp(R.kopyala(db.get_itp(), db.get_itp()[0], "QP-9", db.musteri_sozlugu()))
    taslaklar = [r for r in database.Database().get_itp() if r["durum"] == "taslak"]
    assert [(r["no"], r["baslik"]["musteri"], r["musteri_id"]) for r in taslaklar] == [
        ("QP-1", MUSTERI_AD, 1), ("QP-9", MUSTERI_AD, 1)]
    assert db.get_itp()[0]["baslik"]["musteri"] == ""                 # kaynak belge değişmedi


@pytest.mark.parametrize("rol", [KM.DUZENLEYICI, KM.OKUYUCU])
def test_o2_duzenleyici_ve_okuyucu_reddedilir_hicbir_sey_yazilmaz(klasor, rol):
    db = oturumlu(klasor, rol)
    ham_once = _o2_kilitli_musterisiz(db)
    with pytest.raises(database.YetkiHatasi, match="yalnız Yönetici"):
        db.itp_musteri_bagla(0, kart_anahtari(db), **BAG, anahtar=db.anahtar("itp", 0))
    assert _ham_itp(db) == ham_once and "musteri_id" not in db.get_itp()[0]


@pytest.mark.parametrize("ad", [None, 5])
def test_o2_metin_olmayan_belge_adi_reddedilir_none_metne_donmez(klasor, ad):
    from app.itp.kayit import KayitHatasi
    db = oturumlu(klasor, KM.YONETICI)
    ham_once = _o2_kilitli_musterisiz(db)
    with pytest.raises(KayitHatasi, match="metin olmalı"):
        db.itp_musteri_bagla(0, kart_anahtari(db), belge_adi=ad, gerekce="eski kayıt",
                             anahtar=db.anahtar("itp", 0))
    assert _ham_itp(db) == ham_once


def test_o2_taslak_kayitta_reddedilir(klasor):
    from app.itp.kayit import KayitHatasi
    db = oturumlu(klasor, KM.YONETICI)
    _eski_musterisiz_kayit(db)                                         # taslak, müşterisiz
    musteri_ac(db)
    ham_once = _ham_itp(db)
    with pytest.raises(KayitHatasi, match="taslakta müşteriyi kayıt ekranından seçin"):
        db.itp_musteri_bagla(0, kart_anahtari(db), **BAG, anahtar=db.anahtar("itp", 0))
    assert _ham_itp(db) == ham_once


def test_o2_bagli_kilitli_kayitta_reddedilir_birlestirmeye_yonlendirir(klasor):
    """O-2b (2026-11-20): belgede adı DOLU bağlı kilitli kayıt yeniden bağlanmaz; mesaj birleştirmeyi
    yalnız kart gerçekten mükerrerse önerir (eski yanıltıcı metin düzeltildi)."""
    from app.itp.kayit import KayitHatasi
    db = oturumlu(klasor, KM.YONETICI)
    kilitli_itp(db)                                                    # onaylı, kart 1'e bağlı
    ikinci = db.add_musteri(kart("İKİNCİ A.Ş."))
    ham_once = _ham_itp(db)
    with pytest.raises(KayitHatasi, match="Belgede müşteri adı dolu.*Birleştir"):
        db.itp_musteri_bagla(0, kart_anahtari(db, ikinci), **BAG, anahtar=db.anahtar("itp", 0))
    assert _ham_itp(db) == ham_once


def test_o2_pasif_ya_da_olmayan_hedef_kart_reddedilir(klasor):
    from app.itp.kayit import KayitHatasi
    db = oturumlu(klasor, KM.YONETICI)
    ham_once = _o2_kilitli_musterisiz(db)
    with pytest.raises(KayitHatasi, match="listede yok"):
        db.itp_musteri_bagla(0, (99, 0), **BAG, anahtar=db.anahtar("itp", 0))
    db.update_musteri(0, kart(durum="pasif"), anahtar=db.anahtar("musteri", 0))
    with pytest.raises(KayitHatasi, match="pasif"):
        db.itp_musteri_bagla(0, kart_anahtari(db), **BAG, anahtar=db.anahtar("itp", 0))
    assert _ham_itp(db) == ham_once


def test_o2_surum_cakismasinda_hicbir_sey_yazilmaz(klasor, monkeypatch):
    db = oturumlu(klasor, KM.YONETICI)
    ham_once = _o2_kilitli_musterisiz(db)
    itp_a, kart_a = db.anahtar("itp", 0), kart_anahtari(db)
    diger = oturumlu_ikinci(db)
    # 1) ITP kaydı pencere açıkken başka bağlantıda değişti (sürüm arttı)
    diger._c.execute("UPDATE itp SET surum = surum + 1 WHERE id = 1")
    diger._c.commit()
    with pytest.raises(database.CakismaHatasi):
        db.itp_musteri_bagla(0, kart_a, **BAG, anahtar=itp_a)
    assert _ham_itp(db) == ham_once
    # 2) hedef kart başka cihazda pasife alındı: bellekte aktif görünse de işlem içinde yakalanır
    diger.update_musteri(0, kart(durum="pasif"), anahtar=diger.anahtar("musteri", 0))
    monkeypatch.setattr(db, "disaridan_degisti", lambda: False)
    with pytest.raises(database.CakismaHatasi):
        db.itp_musteri_bagla(0, kart_a, **BAG, anahtar=db.anahtar("itp", 0))
    assert _ham_itp(db) == ham_once
    assert db._c.execute("SELECT COUNT(*) FROM degisiklikler WHERE bolum = 'itp'").fetchone()[0] == 0


def test_o2_tek_islemde_denetim_izi_yazilamazsa_baglanti_da_yazilmaz(klasor, monkeypatch):
    db = oturumlu(klasor, KM.YONETICI)
    ham_once = _o2_kilitli_musterisiz(db)

    def bozuk(*a):
        raise sqlite3.OperationalError("disk dolu")
    monkeypatch.setattr(database, "_kaydet_degisiklik", bozuk)
    with pytest.raises(database.VeritabaniHatasi):
        db.itp_musteri_bagla(0, kart_anahtari(db), **BAG, anahtar=db.anahtar("itp", 0))
    assert _ham_itp(database.Database()) == ham_once



# ── V-M-31 (2026-11-20): özel belge adı otomatik ezilmez; özel değilse kartı izler ───────────────
KURUM_B_AD = "KURUM_B / ÖRNEK BORU"


def _ozel_itp(no):
    return dict(itp_kaydi(no), musteri_ozel_ad=KURUM_B_AD, baslik={"musteri": KURUM_B_AD})


def test_vm31_ozel_adli_taslak_kaydedilir_ad_degisikligi_onu_ezmez(klasor):
    db = oturumlu(klasor)
    itp_ekle(db, itp_kaydi("QP-1"))
    itp_ekle(db, _ozel_itp("QP-2"))
    surum = db.anahtar("itp", 1)[1]
    db.update_musteri(0, kart("YENİ AD A.Ş."), anahtar=db.anahtar("musteri", 0))
    for d in (database.Database(), db):
        assert [r["baslik"]["musteri"] for r in d.get_itp()] == ["YENİ AD A.Ş.", KURUM_B_AD]
        assert d.get_itp()[1]["musteri_ozel_ad"] == KURUM_B_AD
    assert db.anahtar("itp", 1)[1] == surum                            # özel adlı taslağa yazılmadı
    db.update_itp(1, dict(db.get_itp()[1], sablon="y"), anahtar=db.anahtar("itp", 1))   # kaydedilir


def test_vm31_birlestirmede_ozel_adli_taslak_adini_korur(klasor):
    db, hedef = birlestirme_ortami(klasor)
    db.update_itp(0, _ozel_itp("QP-1"), anahtar=db.anahtar("itp", 0))
    db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef), gerekce=GEREKCE)
    for d in (database.Database(), db):
        itp = d.get_itp()
        assert [r["musteri_id"] for r in itp] == [hedef] * 3
        assert [r["baslik"]["musteri"] for r in itp] == [KURUM_B_AD, MUSTERI_AD, HEDEF_AD]
        assert itp[0]["musteri_ozel_ad"] == KURUM_B_AD
    db.update_itp(0, dict(db.get_itp()[0], sablon="y"), anahtar=db.anahtar("itp", 0))


def test_vm31_ozel_ad_uyusmazsa_ve_bos_ozel_ad_reddedilir(klasor):
    from app.itp.kayit import KayitHatasi
    db = oturumlu(klasor)
    musteri_ac(db)
    with pytest.raises(KayitHatasi, match="özel müşteri adıyla uyuşmuyor"):
        db.add_itp(dict(_ozel_itp("QP-1"), baslik={"musteri": MUSTERI_AD}))
    with pytest.raises(KayitHatasi, match="boş olmayan"):
        db.add_itp(dict(itp_kaydi("QP-1"), musteri_ozel_ad="  "))
    assert db.get_itp() == []



# ── V-M-28 / V-M-29 / O-2b (2026-11-20): bağlamada belge adı + gerekçe + güvenlik kaydı ─────────
def _guvenlik(db):
    return db._c.execute("SELECT olay, kullanici, yapan, ayrinti FROM guvenlik "
                         "WHERE olay LIKE 'itp_musteri%' ORDER BY rowid").fetchall()


def test_vm29_baglama_gerekceyle_guvenlik_olay_kaydina_ve_degisikliklere_yazilir(klasor):
    db = oturumlu(klasor, KM.YONETICI)
    _o2_kilitli_musterisiz(db)
    db.itp_musteri_bagla(0, kart_anahtari(db), belge_adi=MUSTERI_AD, gerekce="  eski kayıt  ",
                         anahtar=db.anahtar("itp", 0))
    assert _guvenlik(db) == [("itp_musteri_bagla", "QP-1 Rev.0", "ali", "eski kayıt")]
    assert db._c.execute("SELECT COUNT(*) FROM degisiklikler WHERE bolum = 'itp'").fetchone()[0] == 1


def test_vm29_gerekcesiz_baglama_reddedilir_hicbir_sey_yazilmaz(klasor):
    from app.itp.kayit import KayitHatasi
    db = oturumlu(klasor, KM.YONETICI)
    ham_once = _o2_kilitli_musterisiz(db)
    with pytest.raises(KayitHatasi, match="gerekçe zorunlu"):
        db.itp_musteri_bagla(0, kart_anahtari(db), belge_adi=MUSTERI_AD, gerekce="  ",
                             anahtar=db.anahtar("itp", 0))
    assert _ham_itp(db) == ham_once and _guvenlik(db) == []


def test_vm29_guvenlik_kaydi_yazilamazsa_baglanti_da_yazilmaz(klasor, monkeypatch):
    db = oturumlu(klasor, KM.YONETICI)
    ham_once = _o2_kilitli_musterisiz(db)

    def bozuk(*a, **k):
        raise sqlite3.OperationalError("disk dolu")
    monkeypatch.setattr(database.kimlik, "_olay", bozuk)
    with pytest.raises(database.VeritabaniHatasi):
        db.itp_musteri_bagla(0, kart_anahtari(db), **BAG, anahtar=db.anahtar("itp", 0))
    assert _ham_itp(database.Database()) == ham_once
    assert db._c.execute("SELECT COUNT(*) FROM degisiklikler WHERE bolum = 'itp'").fetchone()[0] == 0


def test_vm28_baglamada_ozel_ad_belge_disi_alanda_yeni_rev_ve_kopya_onu_alir(klasor):
    from app.itp import kayit as R
    db = oturumlu(klasor, KM.YONETICI)
    ham_once = _o2_kilitli_musterisiz(db)
    db.itp_musteri_bagla(0, kart_anahtari(db), belge_adi="KURUM_B / ÖRNEK BORU", gerekce="eski kayıt",
                         anahtar=db.anahtar("itp", 0))
    r = db.get_itp()[0]
    assert r["musteri_ozel_ad"] == "KURUM_B / ÖRNEK BORU"
    assert {a: x for a, x in r.items() if a not in ("musteri_id", "musteri_ozel_ad")} == json.loads(ham_once)
    eski, yeni = R.yeni_rev(db.get_itp(), r, firma="F", musteriler=db.musteri_sozlugu())
    db.itp_yeni_rev(0, eski, yeni, anahtar=db.anahtar("itp", 0))
    db.add_itp(R.kopyala(db.get_itp(), db.get_itp()[0], "QP-9", db.musteri_sozlugu()))
    taslaklar = [x for x in database.Database().get_itp() if x["durum"] == "taslak"]
    assert [x["baslik"]["musteri"] for x in taslaklar] == ["KURUM_B / ÖRNEK BORU"] * 2
    assert db.get_itp()[0]["baslik"]["musteri"] == ""                 # kilitli belge değişmedi


def test_o2b_belgede_adi_bos_bagli_kayit_yonetici_baska_aktif_karta_tasir(klasor):
    db = oturumlu(klasor, KM.YONETICI)
    ham_once = _o2_kilitli_musterisiz(db)
    db.itp_musteri_bagla(0, kart_anahtari(db), **BAG, anahtar=db.anahtar("itp", 0))
    dogru = db.add_musteri(kart("DOĞRU MÜŞTERİ A.Ş."))
    db.itp_musteri_bagla(0, kart_anahtari(db, dogru), belge_adi="DOĞRU MÜŞTERİ A.Ş.",
                         gerekce="yanlış kart seçilmişti", anahtar=db.anahtar("itp", 0))
    for d in (database.Database(), db):
        r = d.get_itp()[0]
        assert r["musteri_id"] == dogru and "musteri_ozel_ad" not in r
        assert musterisiz(r) == json.loads(ham_once)                   # belge bayt bayt aynı
    assert [g[0] for g in _guvenlik(db)] == ["itp_musteri_bagla", "itp_musteri_yeniden_bagla"]
    assert _guvenlik(db)[1][3] == "yanlış kart seçilmişti"


@pytest.mark.parametrize("rol", [KM.DUZENLEYICI, KM.OKUYUCU])
def test_o2b_yeniden_baglama_yalniz_yonetici(klasor, rol):
    db = oturumlu(klasor, KM.YONETICI)
    _o2_kilitli_musterisiz(db)
    db.itp_musteri_bagla(0, kart_anahtari(db), **BAG, anahtar=db.anahtar("itp", 0))
    dogru = db.add_musteri(kart("DOĞRU MÜŞTERİ A.Ş."))
    KM.kullanici_ekle(db._c, "veli", SIFRE, rol, yapan=None)
    db.kullanici = KM.giris(db._c, "veli", SIFRE)
    with pytest.raises(database.YetkiHatasi, match="yalnız Yönetici"):
        db.itp_musteri_bagla(0, kart_anahtari(db, dogru), **BAG, anahtar=db.anahtar("itp", 0))
    assert db.get_itp()[0]["musteri_id"] == 1


def test_o2b_pasif_hedefe_tasinmaz(klasor):
    from app.itp.kayit import KayitHatasi
    db = oturumlu(klasor, KM.YONETICI)
    _o2_kilitli_musterisiz(db)
    db.itp_musteri_bagla(0, kart_anahtari(db), **BAG, anahtar=db.anahtar("itp", 0))
    pasif = db.add_musteri(kart("PASİF A.Ş.", durum="pasif"))
    with pytest.raises(KayitHatasi, match="pasif"):
        db.itp_musteri_bagla(0, kart_anahtari(db, pasif), belge_adi="PASİF A.Ş.", gerekce="g",
                             anahtar=db.anahtar("itp", 0))
    assert db.get_itp()[0]["musteri_id"] == 1


@pytest.mark.parametrize("rol", ["sahte_rol", None])
def test_c_d1_gecersiz_rol_yetki_hatasi_keyerror_degil(klasor, rol):
    """C-D1 (denetim 2026-11-22): tanınmayan rol (ya da None) yazmada KeyError değil,
    YetkiHatasi üretir (rol adı yoksa ham rol metni gösterilir)."""
    import dataclasses
    db = oturumlu(klasor, KM.DUZENLEYICI)
    db.kullanici = dataclasses.replace(db.kullanici, rol=rol)
    with pytest.raises(database.YetkiHatasi, match="kayıt değiştirmeye yetmiyor"):
        db.add_wps({"no": "X"})
    assert db.get_wps() == ORNEK["wps"]


class _Vekil:
    """Bağlantı vekili: BEGIN IMMEDIATE'ten hemen önce kanca çalışır (C-O2 (a): işlem içi sayım)."""
    def __init__(self, c, kanca):
        self._c, self._kanca = c, kanca

    def execute(self, sql, *a):
        if sql == "BEGIN IMMEDIATE" and self._kanca:
            k, self._kanca = self._kanca, None
            k()
        return self._c.execute(sql, *a)

    def __enter__(self):
        return self._c.__enter__()

    def __exit__(self, *a):
        return self._c.__exit__(*a)

    def __getattr__(self, ad):
        return getattr(self._c, ad)


def test_sayim_begin_immediate_icinde_kilitli_kayit_yetki_hatasi(klasor, monkeypatch):
    """C-O2 (a) (bağımsız doğrulama önerisi): Düzenleyici birleştirmede kilitli kayıt sayımı işlem
    İÇİNDE (BEGIN IMMEDIATE sonrası) yapılır; sayım o anda onaylanmış kaydı görürse YetkiHatasi,
    hiçbir şey yazılmaz. Mevcut davranışı sabitler."""
    db, hedef = taslak_ortami(klasor)
    d2 = oturumlu_ikinci(db)
    gercek = database.musteri_birlestir_yaz

    def sar(c, *a, **k):
        return gercek(_Vekil(c, lambda: d2.update_itp(0, itp_kaydi("QP-1", durum="onayli"),
                                                      anahtar=d2.anahtar("itp", 0))), *a, **k)
    monkeypatch.setattr(database, "musteri_birlestir_yaz", sar)
    with pytest.raises(database.YetkiHatasi):
        db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef))
    d = database.Database()
    assert d.get_itp()[0]["musteri_id"] == 1 and len(d.get_musteri()) == 2


def test_durum_alani_bos_kayit_kilitli_sayilir_duzenleyici_yetki_hatasi(klasor):
    """C-O2 (c) (bağımsız doğrulama önerisi): durum alanı olmayan (bozuk) kayıt kilitli sayılır;
    Düzenleyici birleştiremez (YetkiHatasi). Mevcut davranışı sabitler."""
    db, hedef = taslak_ortami(klasor)
    db._c.execute("UPDATE itp SET veri = json_remove(veri, '$.durum')")
    db._c.commit()
    db.yeniden_yukle()
    with pytest.raises(database.YetkiHatasi):
        db.musteri_birlestir(db.anahtar("musteri", 0), hedef_anahtari(db, hedef))
