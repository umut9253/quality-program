# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""tools/tablet_ekran_goruntuleri.py: tarayicisiz kisim. Gecici veritabani gercek data/ yolunu
kullanmaz, cikista eski yollar geri gelir ve klasor silinir; veri kurgusal (gercek kurum/kisi adi
yok); Yonetici cihazi onayli, A. Brown'un talebi bekliyor. Tarayicili uctan uca kisim testte kosmaz."""
import importlib.util
import os
import re
from pathlib import Path

from PySide6 import QtCore

from app import cihaz as CZ
from app import database

KOK = Path(__file__).resolve().parent.parent
YOL = KOK / "tools" / "tablet_ekran_goruntuleri.py"
# gercek kurum adlari parcali yazilir: public kopyanin sizinti denetimi (tools/public_kopya.py YASAKLI)
# duz yazilmis adi kopyada bulgu sayar
GERCEK_AD = re.compile("|".join(["nok" + "sel", "bot" + "a[sş]", "(?<![a-z])d" + "s[iİı](?![a-z])",
                                 "go" + "gc", "[iİ]sken" + "derun"]), re.IGNORECASE)


def _arac():
    ayar_sinifi = QtCore.QSettings   # readme araci yuklenirken QSettings'i degistirir: geri konur
    try:
        spec = importlib.util.spec_from_file_location("tablet_ekran_goruntuleri", YOL)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        QtCore.QSettings = ayar_sinifi
    return mod


def test_gecici_veritabani_yalitilmis_ve_kurgusal():
    mod = _arac()
    eski = (database.DATA_DIR, database.BACKUP_DIR)
    with mod.gecici_veritabani() as (db, gecici):
        yol = os.path.abspath(database.db_yolu())
        assert yol.startswith(os.path.abspath(gecici))
        assert not yol.startswith(str(KOK / "data"))
        metin = "\n".join(str(r) for tablo in ("kullanicilar", "itp", "musteri", "sartname", "wps")
                          for r in db._c.execute(f"SELECT * FROM {tablo}"))
        assert "ACME Gas Inc." in metin and "J. Smith" in metin
        assert not GERCEK_AD.search(metin)
        durumlar = dict(db._c.execute(
            "SELECT k.ad, c.durum FROM cihazlar c JOIN kullanicilar k ON k.id = c.kullanici_id"))
        assert durumlar == {mod.R.KULLANICI: CZ.ONAYLI}
        mod.cihaz_talebi_ac(db)
        assert len(CZ.bekleyenler(db._c)) == 1
    assert (database.DATA_DIR, database.BACKUP_DIR) == eski
    assert not os.path.exists(gecici)
