# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Arka plan Excel aktarımı ↔ kayıt izlenebilirliği (kod partisi D, bağımsız inceleme düzeltmesi).

Müşteriye giden dosya ile kayıttaki `son_aktarim` aynı kayıtta ve aynı içerikte olmalı:
aktarım sürerken başka kayıt açılsa, listeye dönülse, tema değişse, onay denense, sayfa silinse
ya da program kapansa da. Geçici klasörde Database; gerçek data/ ve yedek/ klasörlerine dokunulmaz."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import threading  # noqa: E402
import time  # noqa: E402

import openpyxl  # noqa: E402
import shiboken6  # noqa: E402
from PySide6.QtCore import QCoreApplication, QEvent  # noqa: E402
from PySide6.QtWidgets import QMessageBox  # noqa: E402

from app import dil, itp_arka, itp_page as modul, theme  # noqa: E402
from app.firma import Firma  # noqa: E402
from app.itp import goruntu, kayit as R  # noqa: E402
from app.itp.excel import excel_yaz  # noqa: E402
from app.itp_page import ITPPage  # noqa: E402
from tests.test_itp_sekme import _modal_yama, app, db, ornek_kaydet, pencere, sekme  # noqa: E402,F401

SURUYOR = "Excel aktarımı sürüyor; bitmesini bekleyin."


def bekle(app, kosul, sn=20):
    son = time.time() + sn
    while not kosul():
        assert time.time() < son, "zaman aşımı"
        app.processEvents()
        time.sleep(0.005)


def degerler(yol):
    wb = openpyxl.load_workbook(yol)
    return {ws.title: [[c.value for c in sat] for sat in ws.iter_rows()] for ws in wb.worksheets}


def yavaslat(monkeypatch, yol):
    """Dosya kutusu `yol` döner; iş parçacığı `birak` verilene kadar bekler."""
    monkeypatch.setattr(modul.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(yol), "")))
    birak, gercek = threading.Event(), modul.excel_yaz
    monkeypatch.setattr(modul, "excel_yaz", lambda *a, **k: (birak.wait(10), gercek(*a, **k))[1])
    return birak


def hazirla(db, tmp_path, monkeypatch, s=None, c=None):
    if s is None:
        s, c = sekme(db)
    ornek_kaydet(s, "QP-1"); s.listeye_don()
    ornek_kaydet(s, "QP-2"); s.listeye_don()
    yol = tmp_path / "giden.xlsx"
    return s, c, yavaslat(monkeypatch, yol), yol


def kayit(db, no):
    return next(r for r in db.get_itp() if r["no"] == no)


def idx(db, no):
    return [r["no"] for r in db.get_itp()].index(no)


def dosya_kayitla_ayni(db, no, yol, tmp_path):
    """Kayıttaki son_aktarim belgesinden yeniden yazılan dosya, müşteriye giden dosyayla aynı."""
    d = goruntu.oku(kayit(db, no)["son_aktarim"])
    assert d.baslik.dokuman_no == no
    kontrol = tmp_path / "kontrol.xlsx"
    excel_yaz(d, str(kontrol), db.firma())
    assert degerler(yol) == degerler(kontrol)


def test_aktarim_suresince_baska_kayit_acilamaz_listeye_donulmez(app, db, tmp_path, monkeypatch):
    s, c, birak, yol = hazirla(db, tmp_path, monkeypatch)
    s.ac(idx(db, "QP-1"))
    s.editor.excel_aktar_arka()
    assert s.editor.excel_calisiyor()
    assert not s.listeye_don()                                  # Y-2a
    assert c.mesajlar[-1][2] == SURUYOR
    s.ac(idx(db, "QP-2"))                                       # Y-1
    assert c.mesajlar[-1][2] == SURUYOR and s.currentWidget() is s.editor
    assert s.editor.alanlar["dokuman_no"].text() == "QP-1"
    birak.set()
    bekle(app, lambda: not s.editor.excel_calisiyor())
    assert kayit(db, "QP-2")["son_aktarim"] is None
    dosya_kayitla_ayni(db, "QP-1", yol, tmp_path)
    assert c.mesajlar[-1][:2] == ("bilgi", "Excel'e aktarıldı")
    assert s.listeye_don()                                      # bittikten sonra serbest


def test_kayit_baslangictaki_anahtara_yazilir_acik_kayit_degisse_de(app, db, tmp_path, monkeypatch):
    """Y-1 çekirdeği: tamamlanınca o an açık olan kayıt değil, aktarımı başlatan kayıt yazılır."""
    s, c, birak, yol = hazirla(db, tmp_path, monkeypatch)
    s.ac(idx(db, "QP-1"))
    s.editor.excel_aktar_arka()
    s.acik = db.anahtar("itp", idx(db, "QP-2"))                 # engeller atlatılmış gibi
    birak.set()
    bekle(app, lambda: not s.editor.excel_calisiyor())
    assert kayit(db, "QP-2")["son_aktarim"] is None
    dosya_kayitla_ayni(db, "QP-1", yol, tmp_path)


def test_aktarim_suresince_onay_verilemez(app, db, tmp_path, monkeypatch):
    s, c, birak, yol = hazirla(db, tmp_path, monkeypatch)
    s.ac(idx(db, "QP-1"))
    s.editor.excel_aktar_arka()
    c.girdiler = ["04.12.2026", "x"]
    s.onayla(idx(db, "QP-1"))                                   # Y-3
    assert kayit(db, "QP-1")["durum"] == R.TASLAK and c.mesajlar[-1][2] == SURUYOR
    birak.set()
    bekle(app, lambda: not s.editor.excel_calisiyor())
    dosya_kayitla_ayni(db, "QP-1", yol, tmp_path)
    assert s.listeye_don()
    c.girdiler = ["04.12.2026", "x"]
    s.onayla(idx(db, "QP-1"))                                   # bitince onay, aktarılan belgeyi kilitler
    v = kayit(db, "QP-1")
    assert v["durum"] == R.ONAYLI and v["goruntu"] == v["son_aktarim"]


def test_aktarim_suresince_kapatilamaz(app, db, tmp_path, monkeypatch):
    s, c, birak, yol = hazirla(db, tmp_path, monkeypatch)
    s.ac(idx(db, "QP-1"))
    s.editor.excel_aktar_arka()
    assert not s.kapatilabilir() and c.mesajlar[-1][2] == SURUYOR
    birak.set()
    bekle(app, lambda: not s.editor.excel_calisiyor())
    assert s.kapatilabilir()


def test_aktarim_suresince_sayfa_salt_okunur(app, db, tmp_path, monkeypatch):
    """O-1: aktarım sürerken girdi/Oluştur/Kaydet yok; düğme tek kuralla (doküman var ve aktarım yok)."""
    s, c, birak, yol = hazirla(db, tmp_path, monkeypatch)
    s.ac(idx(db, "QP-1"))
    e = s.editor
    e.excel_aktar_arka()
    assert not e.isEnabled() and not e.btn_excel.isEnabled()
    assert e.olustur() is None and not e.btn_excel.isEnabled()
    assert not e.kaydet()
    assert e.excel_aktar_arka() is None
    birak.set()
    bekle(app, lambda: not e.excel_calisiyor())
    assert e.isEnabled() and e.btn_excel.isEnabled() and e.btn_excel.text() == "Excel'e aktar"
    dosya_kayitla_ayni(db, "QP-1", yol, tmp_path)


def test_tema_gecisi_aktarim_suresince_engellenir(app, pencere, tmp_path, monkeypatch):
    """Y-2b: yeniden kurulum sayfayı yok eder; aktarım sürerken tema / dil değişmez."""
    bilgi = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: bilgi.append(a)))
    db = pencere.db
    s = pencere.itp_page
    s, c, birak, yol = hazirla(db, tmp_path, monkeypatch, s=s)
    s.ac(idx(db, "QP-1"))
    s.editor.excel_aktar_arka()
    onceki, onceki_dil = theme.current(), dil.etkin()
    try:
        pencere.toggle_theme()
        pencere.toggle_dil()
    finally:                    # engel çalışmazsa dil/tema öteki testlere sızmasın
        yeni_dil = dil.etkin()
        dil.ayarla(onceki_dil)
        theme.set_theme(onceki)
    assert pencere.itp_page is s and yeni_dil == onceki_dil
    assert [a[2] for a in bilgi[-2:]] == [SURUYOR, SURUYOR]
    birak.set()
    bekle(app, lambda: not s.editor.excel_calisiyor())
    dosya_kayitla_ayni(db, "QP-1", yol, tmp_path)


def test_program_kapanirken_bekleyip_kayda_gecirir(app, db, tmp_path, monkeypatch):
    """Y-2c: aboutToQuit → isleri_bekle; olay döngüsü dönmeden de kayıt yazılır."""
    s, c, birak, yol = hazirla(db, tmp_path, monkeypatch)
    s.ac(idx(db, "QP-1"))
    s.editor.excel_aktar_arka()
    birak.set()
    itp_arka.isleri_bekle()                                     # processEvents YOK
    assert not s.editor.excel_calisiyor()
    dosya_kayitla_ayni(db, "QP-1", yol, tmp_path)
    assert c.mesajlar[-1][:2] == ("bilgi", "Excel'e aktarıldı")
    app.processEvents()                                         # geciken sinyal ikinci kayıt yapmaz
    assert [m[1] for m in c.mesajlar].count("Excel'e aktarıldı") == 1


def test_dosya_yazildi_kayit_yazilamadi_gorunur_hata(app, db, tmp_path, monkeypatch):
    """Sessiz başarı yok: dosya yazıldı ama kayda geçmediyse kullanıcı yolu ile birlikte uyarılır."""
    s, c, birak, yol = hazirla(db, tmp_path, monkeypatch)
    s.ac(idx(db, "QP-1"))
    s.editor.excel_aktar_arka()

    def patla(*a):
        raise R.KayitHatasi("disk kilitli")
    monkeypatch.setattr(R, "aktarim_kaydi", patla)
    birak.set()
    bekle(app, lambda: not s.editor.excel_calisiyor())
    assert yol.exists() and kayit(db, "QP-1")["son_aktarim"] is None
    assert ("bilgi", "Excel'e aktarıldı") not in [m[:2] for m in c.mesajlar]
    hatalar = [m for m in c.mesajlar if m[0] == "hata"]
    assert len(hatalar) == 1                                    # neden + yol tek iletide
    assert str(yol) in hatalar[0][2] and "disk kilitli" in hatalar[0][2]
    assert "göndermeyin" in hatalar[0][2]


def test_surum_cakismasinda_tek_ileti_yeniden_ac_ipucu(app, db, tmp_path, monkeypatch):
    s, c, birak, yol = hazirla(db, tmp_path, monkeypatch)
    s.ac(idx(db, "QP-1"))
    s.editor.excel_aktar_arka()
    i = idx(db, "QP-1")                                         # başka cihaz kaydı değiştirir
    v = db.get_itp()[i]
    db.update_itp(i, dict(v, baslik=dict(v["baslik"], proje="Tablet")), anahtar=db.anahtar("itp", i))
    birak.set()
    bekle(app, lambda: not s.editor.excel_calisiyor())
    assert kayit(db, "QP-1")["son_aktarim"] is None
    hatalar = [m for m in c.mesajlar if m[0] == "hata"]
    assert len(hatalar) == 1 and str(yol) in hatalar[0][2]
    assert "Kaydı yeniden açıp tekrar aktarın." in hatalar[0][2]


def test_sekme_silinse_de_kayit_yazilir_yanlis_alarm_yok(app, db, tmp_path, monkeypatch):
    """D-a: kayıt yazıldıktan sonra liste tazelemesi (silinmiş sekme) kayıt hatası sayılmaz."""
    s, c, birak, yol = hazirla(db, tmp_path, monkeypatch)
    s.ac(idx(db, "QP-1"))
    s.editor.excel_aktar_arka()
    s.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    assert not shiboken6.isValid(s)
    birak.set()
    itp_arka.isleri_bekle()
    app.processEvents()
    dosya_kayitla_ayni(db, "QP-1", yol, tmp_path)
    assert [m[0] for m in c.mesajlar if m[0] == "hata"] == []
    assert c.mesajlar[-1][:2] == ("bilgi", "Excel'e aktarıldı")


def test_isci_sonuc_vermeden_biterse_kayit_yok_gorunur_hata(app, db, tmp_path, monkeypatch):
    """D-b: iş parçacığı ne sonuç ne istisna bıraktıysa (BaseException vb.) kayıt yazılmaz."""
    s, c, birak, yol = hazirla(db, tmp_path, monkeypatch)
    monkeypatch.setattr(modul, "excel_yaz", lambda *a, **k: None)
    s.ac(idx(db, "QP-1"))
    s.editor.excel_aktar_arka()
    bekle(app, lambda: not s.editor.excel_calisiyor())
    assert kayit(db, "QP-1")["son_aktarim"] is None
    assert c.mesajlar[-1][:2] == ("hata", "Excel'e aktarılamadı")
    assert ("bilgi", "Excel'e aktarıldı") not in [m[:2] for m in c.mesajlar]


def test_ekran_kilitliyken_sonuc_iletisi_bekletilir(app, db, tmp_path, monkeypatch):
    """D-c: kilit ekranı açıkken dosya yolu kimliği doğrulanmamış kişiye gösterilmez; kayıt yazılır,
    ileti kilit açılınca gösterilir."""
    s, c, birak, yol = hazirla(db, tmp_path, monkeypatch)
    kilitli = [True]
    s.editor.ekran_kilitli = lambda: kilitli[0]
    s.ac(idx(db, "QP-1"))
    s.editor.excel_aktar_arka()
    n = len(c.mesajlar)
    birak.set()
    bekle(app, lambda: not s.editor.excel_calisiyor())
    dosya_kayitla_ayni(db, "QP-1", yol, tmp_path)
    assert c.mesajlar[n:] == []
    kilitli[0] = False
    s.editor.bekleyen_mesajlari_goster()
    assert c.mesajlar[n:] == [("bilgi", "Excel'e aktarıldı", f"Dosya kaydedildi:\n{yol}")]
    s.editor.bekleyen_mesajlari_goster()                         # bir kez
    assert len(c.mesajlar) == n + 1


def test_kilit_ekrani_ana_pencere_baglantisi(app, pencere, tmp_path, monkeypatch):
    """D-c: MainWindow.kilitle sırasında biten aktarımın iletisi kilit açılınca gösterilir."""
    bilgi = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: bilgi.append(a)))
    db = pencere.db
    s, c, birak, yol = hazirla(db, tmp_path, monkeypatch, s=pencere.itp_page)
    s.ac(idx(db, "QP-1"))
    s.editor.excel_aktar_arka()
    kilit_sirasinda = []

    def sahte_kilit():
        birak.set()
        bekle(app, lambda: not s.editor.excel_calisiyor())
        kilit_sirasinda.extend(bilgi)
    monkeypatch.setattr(pencere, "_kilit_ekrani", sahte_kilit)
    pencere.kilitle()
    dosya_kayitla_ayni(db, "QP-1", yol, tmp_path)
    assert kilit_sirasinda == []
    assert [a[1] for a in bilgi] == ["Excel'e aktarıldı"]


def test_sayfa_silinse_de_kayit_yazilir(app, tmp_path, monkeypatch):
    """O-2 + Y-2: sayfa gerçekten silinir (DeferredDelete işlenir); kayıt yine başlangıç anahtarına."""
    yazilan, mesajlar = [], []
    s = ITPPage(mesaj=lambda *a: mesajlar.append(a), firma=lambda: Firma("ÖRNEK FİRMA"),
                on_aktarim=lambda d, a: yazilan.append((d.baslik.dokuman_no, a)) or True,
                kayit_anahtari=lambda: ("kid-1", 3))
    s.ornek_yukle(); s.olustur()
    no = s.dokuman.baslik.dokuman_no
    yol = tmp_path / "k.xlsx"
    birak = yavaslat(monkeypatch, yol)
    s.excel_aktar_arka()
    s.close()
    s.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    assert not shiboken6.isValid(s)
    birak.set()
    itp_arka.isleri_bekle()
    app.processEvents()
    assert yol.exists()
    assert yazilan == [(no, ("kid-1", 3))]
    assert mesajlar[-1][:2] == ("bilgi", "Excel'e aktarıldı")


def test_kilit_iptalinde_ileti_gosterilmez_kayit_yazilir(app, pencere, tmp_path, monkeypatch):
    """D-c: kilit iptal edilirse (_zorla_kapat; kimlik doğrulanmadı) dosya yolu gösterilmez."""
    bilgi = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: bilgi.append(a)))
    db = pencere.db
    s, c, birak, yol = hazirla(db, tmp_path, monkeypatch, s=pencere.itp_page)
    s.ac(idx(db, "QP-1"))
    s.editor.excel_aktar_arka()

    def sahte_kilit():
        birak.set()
        bekle(app, lambda: not s.editor.excel_calisiyor())
        pencere._zorla_kapat = True
    monkeypatch.setattr(pencere, "_kilit_ekrani", sahte_kilit)
    pencere.kilitle()
    dosya_kayitla_ayni(db, "QP-1", yol, tmp_path)
    assert bilgi == []


def _kutular(monkeypatch):
    kutular = []
    for ad in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: kutular.append(a)))
    return kutular


def _aktarim_olaylari(db):
    from app import kimlik
    return [g for g in kimlik.guvenlik_kayitlari(db._c) if g["olay"] == "itp_aktarim_kayit_hatasi"]


def _patlat(monkeypatch):
    def patla(*a):
        raise R.KayitHatasi("disk kilitli")
    monkeypatch.setattr(R, "aktarim_kaydi", patla)


def test_kilit_iptalinde_kayit_hatasi_guvenlik_gunlugune_yazilir(app, pencere, tmp_path, monkeypatch):
    """Kilitliyken biten aktarımın kaydı yazılamadı, kilit iptal edildi: kutu yok, güvenlik olayı var."""
    kutular = _kutular(monkeypatch)
    db = pencere.db
    s, c, birak, yol = hazirla(db, tmp_path, monkeypatch, s=pencere.itp_page)
    s.ac(idx(db, "QP-1"))
    s.editor.excel_aktar_arka()
    _patlat(monkeypatch)

    def sahte_kilit():
        birak.set()
        bekle(app, lambda: not s.editor.excel_calisiyor())
        pencere._zorla_kapat = True
    monkeypatch.setattr(pencere, "_kilit_ekrani", sahte_kilit)
    pencere.kilitle()
    assert kutular == []
    olay = _aktarim_olaylari(db)
    assert len(olay) == 1 and str(yol) in olay[0]["ayrinti"] and "disk kilitli" in olay[0]["ayrinti"]


def test_kilit_iptalinden_sonra_biten_aktarim_ileti_gostermez(app, pencere, tmp_path, monkeypatch):
    """Kilit iptal edildi, aktarım hâlâ sürüyor; sonra biter (aboutToQuit → isleri_bekle): kutu yok."""
    kutular = _kutular(monkeypatch)
    db = pencere.db
    s, c, birak, yol = hazirla(db, tmp_path, monkeypatch, s=pencere.itp_page)
    s.ac(idx(db, "QP-1"))
    s.editor.excel_aktar_arka()
    monkeypatch.setattr(pencere, "_kilit_ekrani", lambda: setattr(pencere, "_zorla_kapat", True))
    pencere.kilitle()
    assert s.editor.excel_calisiyor()
    birak.set()
    itp_arka.isleri_bekle()
    dosya_kayitla_ayni(db, "QP-1", yol, tmp_path)
    assert kutular == [] and _aktarim_olaylari(db) == []      # başarı: olay yok


def test_kilit_iptali_sonrasi_kapanista_kayit_hatasi_gunluge(app, pencere, tmp_path, monkeypatch):
    """Kilit iptali → pencere kapanır (gerçek akış): kapanış aktarımı bekler; kayıt hatası günlüğe."""
    kutular = _kutular(monkeypatch)
    db = pencere.db
    s, c, birak, yol = hazirla(db, tmp_path, monkeypatch, s=pencere.itp_page)
    s.ac(idx(db, "QP-1"))
    s.editor.excel_aktar_arka()
    _patlat(monkeypatch)
    monkeypatch.setattr(pencere, "_kilit_ekrani", lambda: setattr(pencere, "_zorla_kapat", True))
    pencere.kilitle()
    birak.set()
    pencere.close()                                             # kilit iptalinin kapanışı
    assert not s.editor.excel_calisiyor()
    assert kutular == []
    olay = _aktarim_olaylari(db)
    assert len(olay) == 1 and str(yol) in olay[0]["ayrinti"]
