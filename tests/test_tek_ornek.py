# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Masaüstü tek örnek kilidi (2026-11-23, Antigravity A-O1 / AGM-2): kilit fonksiyonu ayrı test edilir."""
import os
import socket
import subprocess
import sys

import pytest

from app import tek_ornek


def test_ikinci_kilit_alinamaz_birakilinca_alinir(tmp_path):
    ilk = tek_ornek.kilit_al(str(tmp_path))
    assert ilk is not None
    assert tek_ornek.kilit_al(str(tmp_path)) is None
    ilk.unlock()
    ikinci = tek_ornek.kilit_al(str(tmp_path))
    assert ikinci is not None
    ikinci.unlock()


def test_bayat_kilit_temizlenir(tmp_path):
    """Çöken örneğin bıraktığı kilit (işlem artık yok) bir sonraki açılışı engellemez."""
    ol = subprocess.Popen([sys.executable, "-c", "pass"])
    ol.wait()
    yol = tek_ornek.kilit_yolu(str(tmp_path))
    with open(yol, "w") as f:
        f.write(f"{ol.pid}\npython\n{socket.gethostname()}\n")
    kilit = tek_ornek.kilit_al(str(tmp_path))
    assert kilit is not None
    kilit.unlock()


def test_klasor_yoksa_olusturulur(tmp_path):
    hedef = tmp_path / "yok" / "data"
    kilit = tek_ornek.kilit_al(str(hedef))
    assert kilit is not None and os.path.isdir(hedef)
    kilit.unlock()


def test_varsayilan_klasor_veritabani_klasorudur(tmp_path, monkeypatch):
    from app import database
    monkeypatch.setattr(database, "DATA_DIR", str(tmp_path / "d"))
    assert tek_ornek.kilit_yolu() == os.path.join(str(tmp_path / "d"), "kalite.lock")


def test_tablet_sunucusu_kilidi_kullanmaz():
    """Sunucu ayrı süreç ve aynı veritabanı: kilit yalnız masaüstü main.py'dedir."""
    kok = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(kok, "app", "sunucu.py"), encoding="utf-8") as f:
        assert "tek_ornek" not in f.read()
    with open(os.path.join(kok, "main.py"), encoding="utf-8") as f:
        assert "tek_ornek.kilit_al" in f.read()


def test_kilit_main_de_veritabanindan_once_alinir():
    """Kilit Database()'den ÖNCE alınmalı: ikinci örnek veritabanını hiç açmadan çıkar (yalnız varlık yetmez)."""
    kok = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(kok, "main.py"), encoding="utf-8") as f:
        kaynak = f.read()
    assert kaynak.count("tek_ornek.kilit_al(") == 1 and kaynak.count("Database()") == 1
    assert kaynak.index("tek_ornek.kilit_al(") < kaynak.index("Database()")


def test_kilit_dosyasi_yazilamazsa_zaten_acik_denmez(tmp_path):
    """Klasör yerine dosya var: kilit alınamayan başka örnek değil, gerçek hata (OSError)."""
    dosya = tmp_path / "dosya"
    dosya.write_text("x")
    with pytest.raises(OSError):
        tek_ornek.kilit_al(str(dosya))


def test_kilit_izin_hatasi_oserror(tmp_path, monkeypatch):
    class Sahte:
        class _E:
            name = "PermissionError"
        def __init__(self, yol): pass
        def setStaleLockTime(self, ms): pass
        def tryLock(self, ms): return False
        def error(self): return Sahte._E()
    monkeypatch.setattr(tek_ornek, "QLockFile", Sahte)
    with pytest.raises(OSError):
        tek_ornek.kilit_al(str(tmp_path))


def test_canli_kilit_30_sn_sonra_da_korunur(tmp_path):
    """D5: yaş sınırıyla bayatlatma kapalı (setStaleLockTime(0)): sahibi yaşayan kilidin dosyası eski
    olsa da ikinci örnek kilidi çalamaz (varsayılan 30 sn'de çalardı)."""
    ilk = tek_ornek.kilit_al(str(tmp_path))
    assert ilk is not None and ilk.staleLockTime() == 0   # varsayılan 30000 ms değil
    try:
        yol = tek_ornek.kilit_yolu(str(tmp_path))
        eski = os.path.getmtime(yol) - 3600
        os.utime(yol, (eski, eski))
        assert tek_ornek.kilit_al(str(tmp_path)) is None
    finally:
        ilk.unlock()
