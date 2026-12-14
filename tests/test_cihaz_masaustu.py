# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Masaüstü cihaz onayı (spec 2026-11-26 §4.1, §5): kipli olmayan onay penceresi (yalnız Yönetici,
bu oturumda bir kez), Cihazlar sayfası (stacked 10), şema 9 göç özeti. Offscreen; veri ve QSettings
geçici klasörde, Gemini / zamanlayıcılar kapalı."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from app import cihaz as CZ  # noqa: E402
from app import database  # noqa: E402
from app import kimlik as K  # noqa: E402

SIFRE = "Guclu-Sifre-1"
ANAHTAR = "masaustu-test-anahtari-1"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def mesajlar(monkeypatch):
    """QMessageBox bilgi / soru pencereleri testte açılmaz: çağrılar kaydedilir, soru 'Evet'."""
    kayit = []
    monkeypatch.setattr(QMessageBox, "information",
                        staticmethod(lambda *a, **k: kayit.append(("bilgi",) + a[1:3])))
    monkeypatch.setattr(QMessageBox, "warning",
                        staticmethod(lambda *a, **k: kayit.append(("uyari",) + a[1:3])))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda *a, **k: kayit.append(("soru",) + a[1:3]) or QMessageBox.StandardButton.Yes))
    from app import cihaz_sayfasi
    monkeypatch.setattr(cihaz_sayfasi, "_soru", lambda e, b, m: kayit.append(("soru", b, m)) or True)
    return kayit


def _pencere_kur(tmp_path, monkeypatch, rol):
    for ad, deger in (("DATA_DIR", tmp_path / "data"), ("DATA_FILE", tmp_path / "data" / "x.json"),
                      ("BACKUP_DIR", tmp_path / "yedek")):
        monkeypatch.setattr(database, ad, str(deger))
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path))
    from app import pages
    monkeypatch.setattr(pages.STDPage, "auto_check_standards", lambda self: None)
    db = database.Database()
    K.kullanici_ekle(db._c, "admin", SIFRE, K.YONETICI, ad_soyad="Yonetici", yapan=None)
    K.kullanici_ekle(db._c, "ali", SIFRE, K.DUZENLEYICI, yapan=None)
    db.kullanici = K.giris(db._c, "admin" if rol == K.YONETICI else "ali", SIFRE)
    from app.main_window import MainWindow
    w = MainWindow(db=db)
    w.oto_kontrol_zamanlayici.stop(); w.daily_timer.stop(); w.dis_degisiklik_zamanlayici.stop()
    return w


def _kapat(w):
    if w.cihaz_onay_penceresi is not None:
        w.cihaz_onay_penceresi.close()
    w._zorla_kapat = True
    w.close()
    QApplication.instance().removeEventFilter(w)


@pytest.fixture
def pencere(app, tmp_path, monkeypatch, mesajlar):
    w = _pencere_kur(tmp_path, monkeypatch, K.YONETICI)
    yield w
    _kapat(w)


@pytest.fixture
def duz_pencere(app, tmp_path, monkeypatch, mesajlar):
    w = _pencere_kur(tmp_path, monkeypatch, K.DUZENLEYICI)
    yield w
    _kapat(w)


def talep(db, ad="ali", anahtar=ANAHTAR):
    k = K.giris(db._c, ad, SIFRE, olay_yaz=False)     # V-CE-28: cihaz kararı şifre özeti ister
    durum, s = CZ.giris_sonrasi(db._c, k, anahtar, "Android tablet · Chrome", "192.168.1.40")
    assert durum == CZ.BEKLIYOR
    return s


def satir(db):
    return db._c.execute("SELECT durum, onaylayan FROM cihazlar").fetchone()


# ── sekme ───────────────────────────────────────────────────────────
def test_cihazlar_sekmesi_indeks_10_digerleri_degismez(pencere):
    w = pencere
    assert w.stacked.count() == 11
    assert [w.stacked.widget(i) for i in (5, 6, 7, 8, 9, 10)] == [
        w.itp_page, w.sartname_page, w.kullanicilar_page, w.degisiklik_page, w.firma_page,
        w.cihazlar_page]
    assert w.sidebar.btn_group.button(10) is not None
    w.sidebar.btn_group.button(10).click()
    assert w.stacked.currentIndex() == 10


def test_yonetici_olmayanda_sekme_ve_pencere_yok(duz_pencere):
    w = duz_pencere
    assert w.stacked.count() == 7 and w.sidebar.btn_group.button(10) is None
    talep(w.db)
    w.dis_degisiklik_kontrol()
    assert w.cihaz_onay_penceresi is None


# ── onay penceresi ──────────────────────────────────────────────────
def test_bekleyen_talepte_pencere_bir_kez_kipsiz_acilir(pencere):
    w = pencere
    w.dis_degisiklik_kontrol()
    assert w.cihaz_onay_penceresi is None                        # talep yok
    s = talep(w.db)
    w.dis_degisiklik_kontrol()
    d = w.cihaz_onay_penceresi
    assert d is not None and d.isVisible() and not d.isModal()
    metin = d.lbl_metin.text()
    assert "ali" in metin and CZ.kod_goster(s["kod"]) in metin and "192.168.1.40" in metin
    assert "Android tablet · Chrome" in metin
    w.dis_degisiklik_kontrol()
    assert w.cihaz_onay_penceresi is d                           # açıkken yenisi açılmaz
    d.btn_sonra.click()
    assert not d.isVisible()
    w.dis_degisiklik_kontrol()
    assert w.cihaz_onay_penceresi is d and not d.isVisible()     # "Sonra": bu oturumda tekrar açılmaz
    assert satir(w.db) == ("bekliyor", "")
    assert [t["durum"] for t in CZ.liste(w.db._c)] == ["bekliyor"]


def test_onayla_yazar_ve_sayfa_tazelenir(pencere):
    w = pencere
    talep(w.db)
    w.dis_degisiklik_kontrol()
    w.cihaz_onay_penceresi.btn_onayla.click()
    assert satir(w.db) == ("onayli", "admin")
    assert not w.cihaz_onay_penceresi.isVisible()
    assert w.cihazlar_page.table.item(0, 2).text() == "Onaylı"
    olay = w.db._c.execute("SELECT olay, ayrinti FROM guvenlik ORDER BY id DESC").fetchone()
    assert olay[0] == "cihaz_onaylandi" and "masaüstü" in olay[1]


def test_reddet_yazar(pencere):
    w = pencere
    talep(w.db)
    w.dis_degisiklik_kontrol()
    w.cihaz_onay_penceresi.btn_reddet.click()
    assert satir(w.db) == ("reddedildi", "admin")


def test_baska_yonetici_once_karar_verdiyse_mesaj(pencere, mesajlar):
    w = pencere
    s = talep(w.db)
    w.dis_degisiklik_kontrol()
    cid = w.db._c.execute("SELECT id FROM cihazlar").fetchone()[0]
    K.kullanici_ekle(w.db._c, "admin2", SIFRE, K.YONETICI, yapan=None)   # D-5: karar veren gerçek Yönetici
    CZ.karar_ver(w.db._c, cid, s["kod"], False, "admin2")        # tablet Yöneticisi önce davrandı
    w.cihaz_onay_penceresi.btn_onayla.click()
    assert satir(w.db) == ("reddedildi", "admin2")
    assert mesajlar and "zaten reddedildi" in mesajlar[-1][2]
    assert not w.cihaz_onay_penceresi.isVisible()


def test_yeni_talep_yeniden_pencere_acar(pencere):
    w = pencere
    talep(w.db)
    w.dis_degisiklik_kontrol()
    ilk = w.cihaz_onay_penceresi
    ilk.btn_sonra.click()
    talep(w.db, "admin", "ikinci-tablet-anahtari")
    w.dis_degisiklik_kontrol()
    assert w.cihaz_onay_penceresi is not ilk and w.cihaz_onay_penceresi.isVisible()
    assert "admin" in w.cihaz_onay_penceresi.lbl_metin.text()


def test_kilitliyken_pencere_acilmaz(pencere):
    w = pencere
    talep(w.db)
    w._kilitli = True
    w.dis_degisiklik_kontrol()
    assert w.cihaz_onay_penceresi is None
    w._kilitli = False
    w.dis_degisiklik_kontrol()
    assert w.cihaz_onay_penceresi is not None


def test_cihaz_adi_zengin_metin_olarak_yorumlanmaz(pencere):
    w = pencere
    k = K.giris(w.db._c, "ali", SIFRE, olay_yaz=False)
    CZ.giris_sonrasi(w.db._c, k, ANAHTAR, "<b>sahte</b><img src=x>", "10.0.0.9")
    w.dis_degisiklik_kontrol()
    metin = w.cihaz_onay_penceresi.lbl_metin.text()
    # etiket karakterleri sunucuda atılır (Y-1); pencere ayrıca html.escape uygular
    assert "sahte" in metin and "<b>sahte" not in metin and "<img" not in metin


# ── Cihazlar sayfası ────────────────────────────────────────────────
def test_sayfa_listeler_onaylar_kaldirir(pencere, mesajlar):
    w = pencere
    sayfa = w.cihazlar_page
    s = talep(w.db)
    sayfa.refresh()
    assert sayfa.table.rowCount() == 1
    hucreler = [sayfa.table.item(0, i).text() for i in range(sayfa.table.columnCount())]
    assert hucreler[:5] == ["ali", "Android tablet · Chrome", "Onay bekliyor",
                            CZ.kod_goster(s["kod"]), "192.168.1.40"]
    sayfa.table.selectRow(0)
    sayfa.onayla()
    assert mesajlar[-1][0] == "soru" and CZ.kod_goster(s["kod"]) in mesajlar[-1][2]
    assert satir(w.db) == ("onayli", "admin")
    # onaylı cihazda oturum aç, sonra kaldır: oturum silinir
    k = K.giris(w.db._c, "ali", SIFRE, olay_yaz=False)
    __, jeton = CZ.giris_sonrasi(w.db._c, k, ANAHTAR, "x", "192.168.1.40")
    sayfa.refresh()
    sayfa.table.selectRow(0)
    sayfa.kaldir()
    assert mesajlar[-1][0] == "soru"
    assert w.db._c.execute("SELECT COUNT(*) FROM cihazlar").fetchone()[0] == 0
    assert K.oturum_dogrula(w.db._c, jeton) is None and sayfa.table.rowCount() == 0


def test_sayfa_reddet_ve_secimsiz_uyari(pencere, mesajlar):
    w = pencere
    sayfa = w.cihazlar_page
    sayfa.refresh()
    sayfa.onayla()
    assert mesajlar[-1][0] == "bilgi" and "seçin" in mesajlar[-1][2]
    talep(w.db)
    sayfa.refresh()
    sayfa.table.selectRow(0)
    sayfa.reddet()
    assert satir(w.db) == ("reddedildi", "admin")
    sayfa.table.selectRow(0)
    sayfa.onayla()                                              # karar verilmiş satır
    assert mesajlar[-1][0] == "bilgi" and satir(w.db) == ("reddedildi", "admin")


def test_kaldir_vazgecilirse_silinmez(pencere, monkeypatch):
    w = pencere
    talep(w.db)
    w.cihazlar_page.refresh()
    w.cihazlar_page.table.selectRow(0)
    from app import cihaz_sayfasi
    monkeypatch.setattr(cihaz_sayfasi, "_soru", lambda *a: False)   # kullanıcı Hayır der
    w.cihazlar_page.kaldir()
    assert w.db._c.execute("SELECT COUNT(*) FROM cihazlar").fetchone()[0] == 1


def test_guvenlik_kaydinda_cihaz_olaylari_adlandirilir(pencere):
    from app.yonetim_sayfalari import OLAY_ADI
    for olay in ("cihaz_onay_talebi", "cihaz_onaylandi", "cihaz_reddedildi", "cihaz_kaldirildi",
                 "cihaz_talep_iptal", "giris_onay_bekliyor", "giris_bekletildi", "giris_iptal",
                 "cihaz_karar_reddedildi"):
        assert olay in OLAY_ADI


# ── şema 9 göç özeti ────────────────────────────────────────────────
def test_goc_ozeti_bir_kez(pencere, mesajlar):
    w = pencere
    w.db.cihaz_goc_ozeti = True
    w.goc_ozeti_goster()
    w.goc_ozeti_goster()
    bilgi = [m for m in mesajlar if m[0] == "bilgi"]
    assert len(bilgi) == 1 and "Tablet güvenliği güncellendi" in bilgi[0][2]


def test_sayfa_sorularinda_cihaz_adi_etiket_icermez(pencere, mesajlar):
    """Y-1: veritabanına doğrudan yazılmış kötü ad bile (sunucu süzgecini aşmış sayılır) onay / kaldır
    sorusunda etiket olarak gitmez; QMessageBox metni HTML sanmaz (UNC <img> → NTLM sızıntısı yok)."""
    w = pencere
    s = talep(w.db)
    w.db._c.execute("UPDATE cihazlar SET ad = ?", ('<img src="file://192.168.1.99/s/a.png">',))
    w.db._c.commit()
    sayfa = w.cihazlar_page
    sayfa.refresh()
    sayfa.table.selectRow(0)
    sayfa.onayla()
    assert mesajlar[-1][0] == "soru" and "<" not in mesajlar[-1][2] and ">" not in mesajlar[-1][2]
    assert CZ.kod_goster(s["kod"]) in mesajlar[-1][2]
    k = K.giris(w.db._c, "ali", SIFRE, olay_yaz=False)
    CZ.giris_sonrasi(w.db._c, k, ANAHTAR, "x", "192.168.1.40")
    w.db._c.execute("UPDATE cihazlar SET ad = ?", ("<h1>sahte</h1>",))
    w.db._c.commit()
    sayfa.refresh()
    sayfa.table.selectRow(0)
    sayfa.kaldir()
    assert mesajlar[-1][0] == "soru" and "<" not in mesajlar[-1][2]


def test_soru_duz_metin_kullanici_adi_etiketi_zengin_metin_sayilmaz(app, monkeypatch):
    """Doğrulama DÜŞÜK-1 (2026-11-26): kullanıcı adı < > içerebilir (Yönetici koyar); onay / kaldır
    soruları düz metin kipinde kurulur, Qt metni HTML sanmaz."""
    from PySide6.QtCore import Qt
    from app import cihaz_sayfasi
    gorulen = []

    def exec_(self):
        gorulen.append((self.textFormat(), self.text()))
        return QMessageBox.StandardButton.Yes
    monkeypatch.setattr(QMessageBox, "exec", exec_)
    assert cihaz_sayfasi._soru(None, "B", '<img src="file://1.2.3.4/s/a.png"> ali') is True
    assert gorulen == [(Qt.TextFormat.PlainText, '<img src="file://1.2.3.4/s/a.png"> ali')]


# ── V-CE-22 D-5 (kod partisi C, 2026-12-04): rol düşünce masaüstü onay yetkisi anında düşer ──
def test_d5_rolu_dusen_yonetici_acik_pencereden_ve_sayfadan_karar_veremez(pencere, mesajlar):
    w = pencere
    K.kullanici_ekle(w.db._c, "admin2", SIFRE, K.YONETICI, yapan=None)
    talep(w.db)
    w.dis_degisiklik_kontrol()
    d = w.cihaz_onay_penceresi
    assert d is not None and d.isVisible()                       # rol düşmeden açılmış pencere
    K.rol_degistir(w.db._c, "admin", K.DUZENLEYICI, yapan="admin2")
    d.btn_onayla.click()
    assert satir(w.db) == ("bekliyor", "")
    assert mesajlar[-1][0] == "bilgi" and "Yönetici" in mesajlar[-1][2]
    sayfa = w.cihazlar_page
    sayfa.refresh()
    sayfa.table.selectRow(0)
    sayfa.onayla()
    sayfa.table.selectRow(0)
    sayfa.reddet()
    assert satir(w.db) == ("bekliyor", "")
    assert "cihaz_onaylandi" not in [r[0] for r in w.db._c.execute("SELECT olay FROM guvenlik")]


def test_d5_rolu_dusen_yoneticiye_yeni_onay_penceresi_acilmaz(pencere):
    w = pencere
    K.kullanici_ekle(w.db._c, "admin2", SIFRE, K.YONETICI, yapan=None)
    K.rol_degistir(w.db._c, "admin", K.OKUYUCU, yapan="admin2")
    talep(w.db)
    w.dis_degisiklik_kontrol()
    assert w.cihaz_onay_penceresi is None                         # kod gösteren pencere yok
    K.rol_degistir(w.db._c, "admin", K.YONETICI, yapan="admin2")  # rol geri gelirse yine açılır
    w.dis_degisiklik_kontrol()
    assert w.cihaz_onay_penceresi is not None
