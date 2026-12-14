# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Kod partisi J (2026-12-09): PyQt6 (GPL) -> PySide6 (LGPL) gecisi.
Kaynak dosyalarda PyQt6 ice aktarimi / pyqtSignal / pyqtSlot / sip kalmamali."""
import re
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
YASAK = re.compile(r"PyQt" + r"6|pyqt(?:Signal|Slot|Property)|\bimport sip\b|\bfrom sip\b")


def _kaynaklar():
    for ad in ("app", "tests", "tools"):
        yield from (KOK / ad).rglob("*.py")
    yield KOK / "main.py"


def test_kaynakta_pyqt_kalintisi_yok():
    bu = Path(__file__).resolve()
    kalinti = []
    for dosya in _kaynaklar():
        if dosya.resolve() == bu:
            continue
        metin = dosya.read_text(encoding="utf-8", errors="replace")
        for n, satir in enumerate(metin.splitlines(), 1):
            if YASAK.search(satir):
                kalinti.append(f"{dosya.relative_to(KOK)}:{n}")
    assert not kalinti, kalinti


def test_pyside6_kurulu_ve_ice_aktarilabilir():
    from PySide6 import QtCore, QtWidgets  # noqa: F401
    assert QtCore.__name__.startswith("PySide6")
