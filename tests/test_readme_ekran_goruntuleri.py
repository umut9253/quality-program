# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""tools/readme_ekran_goruntuleri.py smoke testi: ilk PNG tmp_path'e yazilir (offscreen, gecici DB ve
QSettings; gercek kayit defterine / data/'ya dokunulmaz)."""
import importlib.util
from pathlib import Path

from PySide6 import QtCore

YOL = Path(__file__).resolve().parent.parent / "tools" / "readme_ekran_goruntuleri.py"


def test_readme_goruntusu_gecici_klasore_yazilir(tmp_path):
    ayar_sinifi = QtCore.QSettings   # arac modul yuklenirken QSettings'i degistirir: geri konur
    try:
        spec = importlib.util.spec_from_file_location("readme_ekran_goruntuleri", YOL)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        QtCore.QSettings = ayar_sinifi
    yollar = mod.goruntuleri_al(tmp_path, hizli=True)
    assert [p.name for p in yollar] == ["01-home-dark.png"]
    assert yollar[0].exists() and yollar[0].stat().st_size > 10_000
