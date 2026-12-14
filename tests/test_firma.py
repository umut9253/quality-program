# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Firma kimliği (ad + logo): `ayarlar` tablosu, şema 6 (spec 2026-11-02 F1, F4)."""
import hashlib
import json
import sqlite3

import pytest

from app import database, firma
from app import kimlik as KM

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
SIFRE = "Guclu-Sifre-1"


@pytest.fixture
def klasor(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(database, "DATA_FILE", str(tmp_path / "data" / "data.json"))
    monkeypatch.setattr(database, "BACKUP_DIR", str(tmp_path / "yedek"))
    return tmp_path


def oturumlu(rol):
    db = database.Database()
    KM.kullanici_ekle(db._c, "ali", SIFRE, rol, yapan=None)
    db.kullanici = KM.giris(db._c, "ali", SIFRE)
    return db


def test_bos_veritabaninda_firma_yok(klasor):
    assert database.Database().firma() == firma.Firma("", None)


def test_kaydet_ve_oku(klasor):
    db = oturumlu(KM.YONETICI)
    db.firma_kaydet("  ÖRNEK FİRMA ", PNG, beklenen=db.firma())
    assert db.firma() == firma.Firma("ÖRNEK FİRMA", PNG)
    db.firma_kaydet("ÖRNEK FİRMA", None, beklenen=db.firma())      # logoyu kaldır
    assert database.Database().firma() == firma.Firma("ÖRNEK FİRMA", None)


def test_degisiklik_kaydi_logo_baytini_yazmaz(klasor):
    db = oturumlu(KM.YONETICI)
    db.firma_kaydet("A", JPEG, beklenen=db.firma())
    bolum, no, once, sonra = db._c.execute(
        "SELECT bolum, kayit_no, once, sonra FROM degisiklikler WHERE bolum = 'ayarlar'"
    ).fetchone()
    assert (bolum, no) == ("ayarlar", "Firma bilgileri")
    assert json.loads(once) == {"firma_adi": "", "firma_logo": None}
    assert json.loads(sonra) == {"firma_adi": "A", "firma_logo": {
        "bayt": len(JPEG), "sha256": hashlib.sha256(JPEG).hexdigest()}}


def test_degismeyen_kayit_kayda_gecmez(klasor):
    db = oturumlu(KM.YONETICI)
    db.firma_kaydet("A", None, beklenen=db.firma())
    db.firma_kaydet("A", None, beklenen=db.firma())
    assert db._c.execute("SELECT COUNT(*) FROM degisiklikler WHERE bolum = 'ayarlar'"
                         ).fetchone()[0] == 1


@pytest.mark.parametrize("rol", [KM.DUZENLEYICI, KM.OKUYUCU])
def test_yalniz_yonetici_yazar(klasor, rol):
    db = oturumlu(rol)
    with pytest.raises(database.YetkiHatasi):
        db.firma_kaydet("A", None, beklenen=db.firma())
    assert db.firma() == firma.Firma("", None)


def test_eszamanli_degisiklik_cakisma(klasor):
    db = oturumlu(KM.YONETICI)
    eski = db.firma()
    db.firma_kaydet("A", None, beklenen=eski)
    with pytest.raises(database.CakismaHatasi):
        db.firma_kaydet("B", None, beklenen=eski)
    assert db.firma().ad == "A"


@pytest.mark.parametrize("veri, mesaj", [(b"GIF89a" + b"\x00" * 10, "PNG ya da JPEG"),
                                         (PNG + b"\x00" * firma.LOGO_EN_BUYUK, "en çok")],
                         ids=["gif", "buyuk"])
def test_gecersiz_logo(klasor, veri, mesaj):
    db = oturumlu(KM.YONETICI)
    with pytest.raises(ValueError, match=mesaj):
        db.firma_kaydet("A", veri, beklenen=db.firma())
    assert db.firma() == firma.Firma("", None)


def test_logo_turu():
    assert firma.logo_turu(PNG) == "png" and firma.logo_turu(JPEG) == "jpeg"


@pytest.mark.parametrize("ad", ["", "   ", None])
def test_ad_dogrula_bos(ad):
    with pytest.raises(ValueError, match="Firma adı ayarlanmamış"):
        firma.ad_dogrula(ad)


def test_sema5_dosyasi_yukseltilir(klasor):
    database.Database()._c.close()
    yol = klasor / "data" / "kalite.db"
    with sqlite3.connect(yol) as c:
        c.execute("DROP TABLE ayarlar")
        c.execute("PRAGMA user_version = 5")
    db = database.Database()
    assert db._c.execute("PRAGMA user_version").fetchone()[0] == database.SEMA_SURUMU
    assert db.firma() == firma.Firma("", None)
    assert len(list((klasor / "yedek").glob("kalite_SEMA5_YEDEK_*.db"))) == 1


def test_ekstruzyon_yontemi_yoneticide_kaydedilir(klasor):
    """V-P7-6 (kod partisi G): firma üretim yöntemi ayarda; değişiklik kaydında (yalnız Yönetici:
    test_yalniz_yonetici_yazar aynı yoldan)."""
    db = oturumlu(KM.YONETICI)
    assert db.firma().ekstruzyon == "sarma"
    db.firma_kaydet("A", None, beklenen=db.firma(), ekstruzyon="hortum")
    assert db.firma() == firma.Firma("A", None, "hortum")
    db.firma_kaydet("B", None, beklenen=db.firma())          # verilmezse korunur
    assert db.firma().ekstruzyon == "hortum"
    sonra = [json.loads(s) for (s,) in db._c.execute(
        "SELECT sonra FROM degisiklikler WHERE bolum = 'ayarlar' ORDER BY id")]
    assert sonra[0]["uretim_yontemleri"] == {"ekstruzyon": "hortum"}
    assert "uretim_yontemleri" not in sonra[1]


def _bozuk_yontem(db):
    with db._c:
        db._c.execute("INSERT OR REPLACE INTO ayarlar VALUES ('uretim_yontemleri', 'bozuk')")


def test_bozuk_uretim_yontemi_okuma_hata_yazma_duzeltir(klasor):
    """Bozuk `uretim_yontemleri`: db.firma() anlamli hata verir (belge uretilmez), ama
    firma_ayar.yaz gecerli yontemle kaydi duzeltir (yeniden kaydetme yolu)."""
    db = oturumlu(KM.YONETICI)
    _bozuk_yontem(db)
    with pytest.raises(ValueError, match="Firma Bilgileri"):
        db.firma()
    f, uyari = firma.oku_gevsek(db._c)
    assert f == firma.Firma("", None) and "Firma Bilgileri" in uyari
    db.firma_kaydet("ÖRNEK FİRMA", None, beklenen=f, ekstruzyon="sarma")
    assert db.firma() == firma.Firma("ÖRNEK FİRMA", None, "sarma")
    assert firma.oku_gevsek(db._c)[1] is None


def test_bozuk_uretim_yontemi_hortumla_duzeltilir(klasor):
    db = oturumlu(KM.YONETICI)
    _bozuk_yontem(db)
    db.firma_kaydet("A", None, beklenen=firma.oku_gevsek(db._c)[0], ekstruzyon="hortum")
    assert db.firma().ekstruzyon == "hortum"
