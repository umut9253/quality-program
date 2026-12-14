# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Excel aktarımı arka planda (kod partisi D): arayüz donmaz, düğme kilitlenir, sonuç aynı."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import threading
import time

import openpyxl
import pytest
import shiboken6
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from app import itp_page as modul
from app.firma import Firma
from app.itp_page import ITPPage


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def mesajlar():
    return []


@pytest.fixture
def sayfa(app, mesajlar):
    s = ITPPage(mesaj=lambda tur, baslik, metin: mesajlar.append((tur, baslik, metin)),
                firma=lambda: Firma("ÖRNEK FİRMA"))
    s.ornek_yukle()
    s.olustur()
    return s


def bekle(app, kosul, sn=20):
    son = time.time() + sn
    while not kosul():
        assert time.time() < son, "zaman aşımı"
        app.processEvents()
        time.sleep(0.005)


def dialog(monkeypatch, yol):
    monkeypatch.setattr(modul.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(yol), "")))


def degerler(yol):
    wb = openpyxl.load_workbook(yol)
    return {ws.title: [[c.value for c in sat] for sat in ws.iter_rows()] for ws in wb.worksheets}


def test_arka_plan_cikti_senkronla_ayni(app, sayfa, mesajlar, tmp_path, monkeypatch):
    a, b = tmp_path / "sync.xlsx", tmp_path / "arka.xlsx"
    dialog(monkeypatch, a)
    assert sayfa.excel_aktar()
    dialog(monkeypatch, b)
    sayfa.excel_aktar_arka()
    bekle(app, lambda: not sayfa.excel_calisiyor())
    assert degerler(a) == degerler(b)
    assert mesajlar[-1][0] == "bilgi" and str(b) in mesajlar[-1][2]


def test_calisirken_dugme_kilitli_sonra_acilir(app, sayfa, tmp_path, monkeypatch):
    dialog(monkeypatch, tmp_path / "x.xlsx")
    ac, birak = threading.Event(), threading.Event()
    gercek = modul.excel_yaz

    def yavas(*a, **k):
        ac.set()
        birak.wait(10)
        return gercek(*a, **k)

    monkeypatch.setattr(modul, "excel_yaz", yavas)
    sayfa.excel_aktar_arka()
    assert sayfa.excel_calisiyor() and not sayfa.btn_excel.isEnabled()
    bekle(app, ac.is_set)
    app.processEvents()                      # arayüz iş sürerken yanıt veriyor
    assert not sayfa.btn_excel.isEnabled()
    birak.set()
    bekle(app, lambda: not sayfa.excel_calisiyor())
    assert sayfa.btn_excel.isEnabled()


def test_ikinci_aktarim_baslamaz(app, sayfa, tmp_path, monkeypatch):
    dialog(monkeypatch, tmp_path / "x.xlsx")
    birak = threading.Event()
    cagri = []
    gercek = modul.excel_yaz

    def yavas(*a, **k):
        cagri.append(1)
        birak.wait(10)
        return gercek(*a, **k)

    monkeypatch.setattr(modul, "excel_yaz", yavas)
    sayfa.excel_aktar_arka()
    assert sayfa.excel_aktar_arka() is None          # ikinci istek yok sayılır
    birak.set()
    bekle(app, lambda: not sayfa.excel_calisiyor())
    assert cagri == [1]


def test_isci_hatasi_arayuz_is_parcaciginda_gosterilir(app, sayfa, mesajlar, tmp_path, monkeypatch):
    dialog(monkeypatch, tmp_path / "x.xlsx")
    kimlik = {}

    def patla(*a, **k):
        kimlik["isci"] = threading.get_ident()
        raise OSError("disk dolu")

    monkeypatch.setattr(modul, "excel_yaz", patla)
    mesaj_kimlik = []
    asil = sayfa._mesaj
    sayfa._mesaj = lambda *a: (mesaj_kimlik.append(threading.get_ident()), asil(*a))
    sayfa.excel_aktar_arka()
    bekle(app, lambda: not sayfa.excel_calisiyor())
    assert mesajlar[-1][0] == "hata" and "disk dolu" in mesajlar[-1][2]
    assert mesaj_kimlik == [threading.get_ident()] != [kimlik["isci"]]
    assert sayfa.btn_excel.isEnabled()


def test_sayfa_aktarim_surerken_kapatilirsa_cokmez(app, mesajlar, tmp_path, monkeypatch):
    s = ITPPage(mesaj=lambda *a: mesajlar.append(a), firma=lambda: Firma("ÖRNEK FİRMA"))
    s.ornek_yukle(); s.olustur()
    hedef = tmp_path / "k.xlsx"
    dialog(monkeypatch, hedef)
    birak = threading.Event()
    gercek = modul.excel_yaz
    monkeypatch.setattr(modul, "excel_yaz", lambda *a, **k: (birak.wait(10), gercek(*a, **k))[1])
    s.excel_aktar_arka()
    s.close()
    s.deleteLater()
    # processEvents DeferredDelete işlemez (bağımsız inceleme O-2): sayfa gerçekten silinir
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    assert not shiboken6.isValid(s)
    birak.set()
    modul.excel_isleri_bekle()
    app.processEvents()
    assert hedef.exists()
