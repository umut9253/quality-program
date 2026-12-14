# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Kalıcı göç zinciri testi (kod partisi L doğrulaması, 2026-12-14): şema 7 dosyası (müşteri tablosu
yok, kaplama kalemli ITP) TEK açılışta şema 8..12 zincirini geçer. Tek tek göç testleri (şema 8, şema 12)
zincirin bağlantısını görmez: burada şema 8 göçünün müşteri_id bağı ile şema 12 göçünün kaplama standardı /
sınıf anahtarı aynı işlemde, tek yedekle birlikte doğrulanır. Geçici klasör; gerçek data/ kullanılmaz."""
import json
import sqlite3
from contextlib import closing

import pytest

from app import database
from tests.test_kaplama_standardi import P1, P2, PD, _eski_taslak


@pytest.fixture
def klasor(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(database, "DATA_FILE", str(tmp_path / "data" / "data.json"))
    monkeypatch.setattr(database, "BACKUP_DIR", str(tmp_path / "yedek"))
    return tmp_path


def test_sema7_dosyasi_tek_acilista_sema12ye_gocer(klasor):
    database.Database()._c.close()   # güncel şemada boş dosya
    v = _eski_taslak()               # kalemde standart alanı yok, sayısal karar sınıfsız
    v.pop("musteri_id", None)
    v["baslik"]["musteri"] = "ÖRNEK MÜŞTERİ"
    with closing(sqlite3.connect(klasor / "data" / "kalite.db")) as c:
        for tablo in ("musteri", "cihazlar"):   # şema 7'de yoktu
            c.execute(f"DROP TABLE {tablo}")
        c.execute("INSERT INTO itp (id, sira, veri) VALUES (1, 1, ?)", (json.dumps(v, ensure_ascii=False),))
        c.execute("PRAGMA user_version = 7")
        c.commit()

    db = database.Database()
    try:
        assert db._c.execute("PRAGMA user_version").fetchone()[0] == database.SEMA_SURUMU == 12
        (t,) = db.get_itp()
        # şema 8: kayıt, açılan müşteri kartına bağlanır
        kartlar = db._c.execute("SELECT id, veri FROM musteri").fetchall()
        assert len(kartlar) == 1
        assert t["musteri_id"] == kartlar[0][0]
        assert json.loads(kartlar[0][1])["ad"] == t["baslik"]["musteri"]
        assert db.musteri_goc_ozeti["baglanan"] == 1
        # şema 12: kaplama tipinin varsayılan standardı (çıplak kalem None), DIN kalemi zaten DIN
        assert [k.get("dis_kaplama_standardi") for k in t["kalemler"]] == [P1, P1, PD, P2, None]
        # şema 12: sınıfsız karar her sınıfa (A, B, DIN N, FBE, çıplak) kopyalanır
        assert [o["kalem"]["sinif"] for o in t["siparis_ozel"]] == ["A", "B", "N", None]
        # tek yedek, göçün başladığı şema (7) adıyla
        assert len(list((klasor / "yedek").glob("kalite_SEMA7_YEDEK_*.db"))) == 1
        assert len(list((klasor / "yedek").glob("kalite_SEMA*_YEDEK_*.db"))) == 1
    finally:
        db._c.close()