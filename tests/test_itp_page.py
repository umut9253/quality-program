# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""ITP sekmesi (Plan 4 Task 4): offscreen QApplication ile sayfa davranışı."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import openpyxl  # noqa: E402
import pytest  # noqa: E402
import dataclasses  # noqa: E402
import re  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QStackedWidget  # noqa: E402

from app import itp_page as modul  # noqa: E402
from app.firma import Firma  # noqa: E402
from app.itp.dokuman import Dokuman  # noqa: E402
from app.sayi_yazim import sayi_oku, sayi_yaz  # noqa: E402
from app.itp_page import (C_D, C_KALITE, C_PSL, C_SINIF, C_KAPLAMA, SABLON_SECENEKLERI,  # noqa: E402
                          ITPPage)

FIRMA = "ÖRNEK FİRMA"   # kurgusal firma adı (2026-11-02)


def firma_ayar():
    return Firma(FIRMA)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def mesajlar():
    return []


@pytest.fixture
def sayfa(app, mesajlar):
    return ITPPage(mesaj=lambda tur, baslik, metin: mesajlar.append((tur, baslik, metin)), firma=firma_ayar)


def test_sayfa_olusur(sayfa):
    assert sayfa.table.rowCount() == 1
    assert not sayfa.btn_excel.isEnabled()
    assert sayfa.cmb_sablon.count() == 3


def test_ornek_siparis_doldurur(sayfa):
    sayfa.ornek_yukle()
    assert sayfa.table.rowCount() == 4
    assert sayfa.alanlar["dokuman_no"].text() == "ITP-ORNEK-001"
    assert sayfa.table.cellWidget(0, C_KALITE).currentText() == "X52M"
    assert sayfa.table.cellWidget(0, C_KAPLAMA).currentText() == "3LPE"
    assert sayfa.table.cellWidget(0, C_SINIF).currentText() == "B"
    assert sayfa.table.item(0, C_D).text() == "323,9"


@pytest.mark.parametrize("indeks", range(len(SABLON_SECENEKLERI)))
def test_olustur_uc_sablon(sayfa, mesajlar, indeks):
    sayfa.ornek_yukle()
    sayfa.cmb_sablon.setCurrentIndex(indeks)
    d = sayfa.olustur()
    assert mesajlar == []
    assert isinstance(d, Dokuman)
    assert d.sablon == SABLON_SECENEKLERI[indeks][1]
    assert sayfa.tree.topLevelItemCount() > 0
    assert sayfa.btn_excel.isEnabled()
    assert "bölüm" in sayfa.lbl_durum.text()


def test_girdi_degisince_dokuman_gecersiz(sayfa):
    sayfa.ornek_yukle()
    assert sayfa.olustur() is not None
    sayfa.alanlar["rev"].setText("1")
    assert sayfa.dokuman is None
    assert not sayfa.btn_excel.isEnabled()


def test_psl_degisince_kalite_listesi_suzulur(sayfa):
    sayfa.table.cellWidget(0, C_PSL).setCurrentText("PSL 1")
    cb = sayfa.table.cellWidget(0, C_KALITE)
    kaliteler = [cb.itemText(i) for i in range(cb.count())]
    assert "B" in kaliteler and "X52M" not in kaliteler


def test_bos_d_hata_mesaji(sayfa, mesajlar):
    sayfa.ornek_yukle()
    sayfa.table.item(1, C_D).setText("")
    assert sayfa.olustur() is None
    assert len(mesajlar) == 1
    tur, _, metin = mesajlar[0]
    assert tur == "hata" and "D boş" in metin
    assert sayfa.dokuman is None and not sayfa.btn_excel.isEnabled()


def test_bos_tablo_hata_mesaji(sayfa, mesajlar):
    sayfa.table.setRowCount(0)
    assert sayfa.olustur() is None
    assert mesajlar and mesajlar[0][0] == "hata"


def test_excel_aktar(sayfa, mesajlar, tmp_path, monkeypatch):
    hedef = tmp_path / "cikti.xlsx"
    istenen = {}

    def sahte_dialog(parent, baslik, varsayilan, filtre):
        istenen["ad"] = varsayilan
        return str(hedef), filtre

    monkeypatch.setattr(modul.QFileDialog, "getSaveFileName", staticmethod(sahte_dialog))
    sayfa.ornek_yukle()
    sayfa.olustur()
    yol = sayfa.excel_aktar()
    assert istenen["ad"] == "ITP-ORNEK-001.xlsx"
    assert hedef.exists() and str(yol) == str(hedef)
    assert openpyxl.load_workbook(hedef)["ITP"].max_row > 5
    assert mesajlar[-1][0] == "bilgi" and str(hedef) in mesajlar[-1][2]


def test_excel_dosya_adi_onerisinde_gecersiz_karakter_olmaz(sayfa, monkeypatch):
    """Doküman no'da Windows'un dosya adında kabul etmediği karakter varsa (\\ / : * ? " < > |)
    önerilen ad kaydedilemiyordu; yalnız "/" değiştiriliyordu."""
    istenen = {}

    def sahte_dialog(parent, baslik, varsayilan, filtre):
        istenen["ad"] = varsayilan
        return "", filtre

    monkeypatch.setattr(modul.QFileDialog, "getSaveFileName", staticmethod(sahte_dialog))
    sayfa.ornek_yukle()
    sayfa.alanlar["dokuman_no"].setText('ABC/ITP:01*A?"<B>|C\\D')
    sayfa.olustur()
    assert sayfa.excel_aktar() is None
    assert istenen["ad"] == "ABC-ITP-01-A---B--C-D.xlsx"


def test_menude_indeks_5(app):
    """MainWindow kurucusu data/kalite.db'yi açar ve yedek alır; test gerçek veriye dokunmasın
    diye yalnızca Sidebar kurulur (MainWindow elle smoke-test edildi)."""
    from app.main_window import Sidebar
    sb = Sidebar(QStackedWidget())
    btn = sb.btn_group.button(5)
    assert btn is not None and btn.toolTip().startswith("ITP / Kalite Planı")


# ── Cila turu: sütun genişliği, önizleme, hata yolları ──────────────
def test_amac_sutunu_metni_tam_gorunur(sayfa):
    sayfa.ornek_yukle()
    cb = sayfa.table.cellWidget(0, modul.C_AMAC)
    en_uzun = max(cb.itemText(i) for i in range(cb.count()))
    assert sayfa.table.columnWidth(modul.C_AMAC) >= cb.fontMetrics().horizontalAdvance(en_uzun)
    assert sayfa.table.columnWidth(modul.C_AMAC) >= cb.sizeHint().width()


def test_onizleme_satir_ogesi_kabul_ozeti(sayfa):
    sayfa.ornek_yukle()
    sayfa.olustur()
    bolum = sayfa.tree.topLevelItem(0)
    dolu = [bolum.child(i) for i in range(bolum.childCount())
            if bolum.child(i).childCount() and bolum.child(i).text(2)]
    assert dolu, "kabul kriteri olan satır öğesinde ilk satır görünmeli"
    assert len(dolu[0].text(2)) <= 80


def test_satir_ekle_dugmesi_duz_arti(sayfa):
    assert sayfa.btn_ekle.text().startswith("+")


def test_ornek_kayipsiz_sayi(sayfa):
    from app.itp.dokuman import Kalem
    k = sayfa.kalemleri_oku  # noqa: F841 (sayfa kurulu)
    sayfa.table.setRowCount(0)
    ornek = Kalem(no=1, psl="PSL 2", grade="X52M", D=323.9, t=12.7, boy_m=12.123456789,
                  miktar_m=1234567890123.0, amac="doğalgaz", dis_kaplama="çıplak")
    sayfa.satir_ekle(ornek)
    assert sayi_oku(sayfa.table.item(0, modul.C_BOY).text()) == 12.123456789
    assert sayi_oku(sayfa.table.item(0, modul.C_MIKTAR).text()) == 1234567890123.0


def test_yeni_satir_no_max_arti_bir(sayfa):
    sayfa.ornek_yukle()            # 1..4
    sayfa.table.removeRow(1)       # 1,3,4 kaldı
    sayfa.satir_ekle()
    assert sayfa.table.item(sayfa.table.rowCount() - 1, modul.C_NO).text() == "5"


def test_ornek_listede_olmayan_deger_hata_gosterir(sayfa, mesajlar, monkeypatch):
    from app.itp.dokuman import Kalem
    kotu = Kalem(no=1, psl="PSL 2", grade="X52M", D=1.0, t=1.0, boy_m=1.0, miktar_m=1.0,
                 amac="doğalgaz", dis_kaplama="çıplak")
    object.__setattr__(kotu, "grade", "YOK-KALITE")
    monkeypatch.setattr(modul, "_ornek_siparis",
                        lambda *a: (modul.Baslik(*[""] * 10), [kotu], "itp_en"))
    sayfa.ornek_yukle()
    assert mesajlar and mesajlar[-1][0] == "hata" and "YOK-KALITE" in mesajlar[-1][2]


def test_durum_yeni_sayfaya_aynen_tasinir(app, sayfa):
    # Antigravity BULGU-05 / V-4-3: tema değişiminde yeniden kurulan sayfa girdileri korur
    sayfa.ornek_yukle("kurum_as_kaplama")
    sayfa.satir_ekle()
    sayfa.table.item(1, C_D).setText("abc")          # yarım/hatalı girdi de korunur
    sayfa.alanlar["proje"].setText("Değişti")
    yeni = ITPPage(mesaj=lambda *a: None, firma=firma_ayar)
    yeni.durumu_yukle(sayfa.durum())
    assert yeni.durum() == sayfa.durum()
    assert yeni.cmb_sablon.currentData() == "kp_kaplama"
    assert yeni.table.item(1, C_D).text() == "abc"
    assert yeni.dokuman is None and not yeni.btn_excel.isEnabled()


def test_durum_olusturulmus_dokumani_korur(app, sayfa):
    sayfa.ornek_yukle()
    d = sayfa.olustur()
    yeni = ITPPage(mesaj=lambda *a: None, firma=firma_ayar)
    yeni.durumu_yukle(sayfa.durum())
    assert yeni.dokuman == d and yeni.btn_excel.isEnabled()
    assert yeni.tree.topLevelItemCount() == sayfa.tree.topLevelItemCount()
    assert yeni.kalemleri_oku() == sayfa.kalemleri_oku()


def test_satir_sil_secim_yoksa_silmez_bilgi_verir(sayfa, mesajlar):
    # U-3 (V-4-4): seçili satır yoksa son satır sessizce silinmez
    sayfa.ornek_yukle()
    sayfa.table.clearSelection()
    sayfa.satir_sil()
    assert sayfa.table.rowCount() == 4
    assert mesajlar[-1][0] == "bilgi" and "seçin" in mesajlar[-1][2]


def test_satir_sil_secili_satiri_siler(sayfa):
    sayfa.ornek_yukle()
    sayfa.table.selectRow(1)
    sayfa.satir_sil()
    assert [sayfa.table.item(r, modul.C_NO).text() for r in range(3)] == ["1", "3", "4"]


@pytest.mark.parametrize("ad, sablon, adet", [("ornek", "itp_en", 4), ("kurum_as", "kp_ciplak", 1),
                                              ("kurum_as_kaplama", "kp_kaplama", 1)])
def test_ornek_secimi_sablonu_ve_kalemleri_yukler(sayfa, ad, sablon, adet):
    # U-4 (V-4-5): örnek ITP veya KURUM_AŞ (KP) örneği seçilebilir
    sayfa.ornek_yukle(ad)
    assert sayfa.cmb_sablon.currentData() == sablon
    assert sayfa.table.rowCount() == adet
    assert sayfa.olustur() is not None


def test_ornek_menusu_uc_secenek(sayfa):
    assert [a.text() for a in sayfa.btn_ornek.menu().actions()] == [
        ad for ad, _ in modul.ORNEK_SECENEKLERI]


def _onek_hatali_olustur(gercek):
    def f(sablon, baslik, kalemler, onek_duzelt=False, **ortam):
        if not onek_duzelt:
            raise modul.NumaraOnekiHatasi(["bölüm 4 satır '1.1'"])
        return gercek(sablon, baslik, kalemler, **ortam)
    return f


@pytest.mark.parametrize("cevap", [True, False])
def test_onek_hatasi_kullaniciya_sorulur(app, monkeypatch, cevap):
    # U-2 (V-5): önek uyumsuzluğunda uyarı + düzeltme onayı
    sorular = []

    def mesaj(tur, baslik, metin):
        if tur == "soru":
            sorular.append(metin)
            return cevap

    s = ITPPage(mesaj=mesaj, firma=firma_ayar)
    s.ornek_yukle()
    monkeypatch.setattr(modul, "olustur", _onek_hatali_olustur(modul.olustur))
    sonuc = s.olustur()
    assert sorular and "bölüm 4 satır '1.1'" in sorular[0]
    assert (sonuc is not None) is cevap
    assert s.btn_excel.isEnabled() is cevap


@pytest.mark.parametrize("hata", [modul.SablonHatasi, modul.EslesmeHatasi])
def test_olustur_sablon_eslesme_hatasi_mesaj(sayfa, mesajlar, monkeypatch, hata):
    sayfa.ornek_yukle()

    def patla(*a, **k):
        raise hata("deneme hatası")

    monkeypatch.setattr(modul, "olustur", patla)
    assert sayfa.olustur() is None
    assert mesajlar[-1][0] == "hata" and "deneme hatası" in mesajlar[-1][2]
    assert sayfa.dokuman is None and not sayfa.btn_excel.isEnabled()
    assert "deneme hatası" in sayfa.lbl_durum.text()


def test_sayi_olmayan_metin_hata(sayfa, mesajlar):
    sayfa.ornek_yukle()
    sayfa.table.item(0, C_D).setText("abc")
    assert sayfa.olustur() is None
    assert "sayı değil" in mesajlar[-1][2] and "abc" in mesajlar[-1][2]


def test_kaydet_iptal_hicbir_sey_yapmaz(sayfa, mesajlar, monkeypatch):
    cagrildi = []
    monkeypatch.setattr(modul.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: ("", "")))
    monkeypatch.setattr(modul, "excel_yaz", lambda *a, **k: cagrildi.append(1))
    sayfa.ornek_yukle(); sayfa.olustur()
    assert sayfa.excel_aktar() is None
    assert cagrildi == [] and mesajlar == []


def test_excel_yaz_oserror_mesaj(sayfa, mesajlar, monkeypatch):
    monkeypatch.setattr(modul.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: ("x.xlsx", "")))

    def patla(*a, **k):
        raise OSError("disk dolu")

    monkeypatch.setattr(modul, "excel_yaz", patla)
    sayfa.ornek_yukle(); sayfa.olustur()
    assert sayfa.excel_aktar() is None
    assert mesajlar[-1][0] == "hata" and "disk dolu" in mesajlar[-1][2]


@pytest.mark.parametrize("kaplama", ["çıplak", "FBE"])
def test_sinifsiz_kaplamada_sinif_combolari_yok_ve_pasif(sayfa, kaplama):
    sayfa.table.cellWidget(0, C_KAPLAMA).setCurrentText(kaplama)
    cb = sayfa.table.cellWidget(0, C_SINIF)
    assert cb.currentText() == modul.YOK and not cb.isEnabled()
    it = sayfa.table.item(0, modul.C_KALINLIK)
    if kaplama == "FBE":     # Plan 7 G10 (kod partisi G): epoksi kat kalınlıkları µm, boş = standart
        assert it.text() == "" and it.flags() & Qt.ItemFlag.ItemIsEditable
        return
    assert it.text() == modul.YOK and not (it.flags() & Qt.ItemFlag.ItemIsEditable)


def test_ic_kaplama_sutunu(sayfa):
    # V-5-4: iç kaplama görünür; V1'de tek seçenek "çıplak" → kilitli (gerçek seçenekler Plan 7)
    assert modul.SUTUNLAR[modul.C_IC_KAPLAMA] == "İç Kaplama"
    sayfa.ornek_yukle()
    for r in range(sayfa.table.rowCount()):
        cb = sayfa.table.cellWidget(r, modul.C_IC_KAPLAMA)
        assert cb.currentText() == "çıplak"
        assert not cb.isEnabled()
    assert {k.ic_kaplama for k in sayfa.kalemleri_oku()} == {"çıplak"}
    assert sayfa.durum()["satirlar"][0][modul.C_IC_KAPLAMA] == "çıplak"


def test_son_sutun_genis_ekranda_esnemez(sayfa):
    # tam ekranda son sütun (İç Kaplama) kalan boşluğu doldurup aşırı genişlemesin
    sayfa.resize(1900, 900); sayfa.show()
    genislik = sayfa.table.columnWidth(modul.C_IC_KAPLAMA)
    sayfa.close()
    assert genislik < 300


# ── Plan 5a: kayıt düzenleyicisi ─────────────────────────────────────
from app import kimlik as K  # noqa: E402
from app.itp import kayit as R  # noqa: E402


def _kayit(sablon="kp_ciplak"):
    b, kalemler, _ = modul._ornek_siparis("kurum_as")
    return R.kayit_kur(sablon, b, kalemler)


def test_kaydi_yukle_formu_doldurur_ve_olusturur(app, mesajlar):
    s = ITPPage(mesaj=lambda *a: mesajlar.append(a), firma=firma_ayar)
    v = _kayit()
    s.kaydi_yukle(v)
    sablon, baslik, kalemler, onek = s.girdi_verisi()
    assert (sablon, baslik, tuple(kalemler), onek) == R.girdiler(v)
    assert s.dokuman == R.dokuman_uret(v, firma=FIRMA) and not s.degisti and not s.salt_okunur


def test_girdi_degisince_degisti_bayragi(app):
    s = ITPPage(mesaj=lambda *a: None, firma=firma_ayar)
    s.kaydi_yukle(_kayit())
    s.alanlar["proje"].setText("yeni proje")
    assert s.degisti


def test_kilitli_kayit_salt_okunur_ve_goruntuden(app):
    s = ITPPage(mesaj=lambda *a: None, on_kaydet=lambda g: True, firma=firma_ayar)
    o = R.onayla(_kayit(), "05.11.2026", "", "ali", firma=FIRMA)
    s.kaydi_yukle(o)
    assert s.salt_okunur and s.dokuman == R.dokuman_uret(o, firma=FIRMA)
    assert s.alanlar["proje"].isReadOnly() and not s.cmb_sablon.isEnabled()
    assert s.btn_kaydet.isHidden() and s.btn_olustur.isHidden() and s.btn_ekle.isHidden()
    assert "Onaylı" in s.lbl_kayit.text()


def test_kaydet_dugmesi_on_kaydet_cagirir(app):
    gelen = []
    s = ITPPage(mesaj=lambda *a: None, on_kaydet=lambda g: gelen.append(g) or True, firma=firma_ayar)
    s.kaydi_yukle(_kayit())
    s.alanlar["proje"].setText("P2")
    s.btn_kaydet.click()            # V-KP-74 (2026-12-09, kp-k0): ilk basış yalnız önizleme
    assert gelen == [] and s.dokuman is not None and s.degisti
    s.btn_kaydet.click()            # önizleme güncel: kaydeder
    assert gelen and gelen[0][1].proje == "P2" and not s.degisti


def test_kaydet_dugmesi_yalniz_kayit_kipinde(app):
    assert ITPPage(mesaj=lambda *a: None, firma=firma_ayar).btn_kaydet.isHidden()


def test_okuyucu_excel_ve_yazma_dugmelerini_gormez(app):
    s = ITPPage(mesaj=lambda *a: None, rol=K.OKUYUCU, on_kaydet=lambda g: True, firma=firma_ayar)
    s.kaydi_yukle(_kayit())
    assert s.btn_excel.isHidden() and s.btn_kaydet.isHidden() and s.salt_okunur
    assert s.dokuman is not None                 # Excel'e aktarılacak sürümü görür
    assert s.excel_aktar() is None               # doğrudan çağrı da engelli


def test_onek_duzeltme_onayi_kayda_gecer(app, monkeypatch):
    gercek = modul.olustur
    monkeypatch.setattr(modul, "olustur", _onek_hatali_olustur(gercek))
    s = ITPPage(mesaj=lambda tur, b, m: True if tur == "soru" else None, firma=firma_ayar)
    s.ornek_yukle("ornek")
    s.olustur()
    assert s.onek_duzelt and s.girdi_verisi()[3] is True


def test_taslak_aktarimi_on_aktarim_cagirir_kilitli_cagirmaz(app, tmp_path, monkeypatch):
    aktarilan = []
    monkeypatch.setattr(modul.QFileDialog, "getSaveFileName",
                        lambda *a, **k: (str(tmp_path / "x.xlsx"), ""))
    s = ITPPage(mesaj=lambda *a: None, on_kaydet=lambda g: True,
                on_aktarim=lambda d, a: aktarilan.append(d) or True, firma=firma_ayar)
    s.kaydi_yukle(_kayit())
    assert s.excel_aktar() and aktarilan == [s.dokuman]
    s.kaydi_yukle(R.onayla(_kayit(), "05.11.2026", "", "a", firma=FIRMA))
    assert s.excel_aktar() and len(aktarilan) == 1


def test_kaydedilmemis_taslak_aktarimdan_once_kaydedilir(app, tmp_path, monkeypatch):
    sira = []
    monkeypatch.setattr(modul.QFileDialog, "getSaveFileName",
                        lambda *a, **k: (str(tmp_path / "x.xlsx"), ""))
    s = ITPPage(mesaj=lambda *a: None, on_kaydet=lambda g: sira.append("kaydet") or True,
                on_aktarim=lambda d, a: sira.append("aktar") or True, firma=firma_ayar)
    s.kaydi_yukle(_kayit())
    s.alanlar["proje"].setText("P3")
    assert s.excel_aktar() and sira == ["kaydet", "aktar"]


def test_acilan_kayitta_onek_onayi_kaydedilmeden_aktarilirsa_kayda_gecer(app, tmp_path,
                                                                         monkeypatch):
    """Doğrulama ajanı: onay yalnız bellekte kalıyordu; aktarım önce kaydetmeli."""
    gelen = []
    monkeypatch.setattr(modul, "olustur", _onek_hatali_olustur(modul.olustur))
    monkeypatch.setattr(modul.QFileDialog, "getSaveFileName",
                        lambda *a, **k: (str(tmp_path / "x.xlsx"), ""))
    s = ITPPage(mesaj=lambda tur, b, m: True if tur == "soru" else None,
                on_kaydet=lambda g: gelen.append(g) or True, on_aktarim=lambda d, a: True, firma=firma_ayar)
    s.kaydi_yukle(_kayit())
    assert s.onek_duzelt and s.degisti
    assert s.excel_aktar() and gelen and gelen[-1][3] is True


def test_firma_ayarlanmamissa_olusturulmaz(app):
    """Spec F4: firma adı yoksa Oluştur açık mesajla durur (sessiz yer tutucu yok)."""
    mesajlar = []
    s = ITPPage(mesaj=lambda *a: mesajlar.append(a))
    s.ornek_yukle()
    assert s.olustur() is None and not s.btn_excel.isEnabled()
    assert any("Firma adı ayarlanmamış" in m[2] for m in mesajlar)



# ── Plan 5c-2: şartname seçimi, sorular, önizleme ──
from app.itp import sartname as _S  # noqa: E402
from app.itp.uygula import CakismaSorusu as _CS  # noqa: E402


def _madde(id_, kontrol, kabul, etki="ek", en=None, tur="ek_satir", **kw):
    if tur == "uygulanmaz":
        return {"id": id_, "kontrol": kontrol, "grup": "", "kaynak": "Md. 9", "tur": tur,
                "gerekce": {"tr": kabul, "en": kabul if en is None else en}}
    satir = {a: {"tr": "", "en": ""} for a in _S.SATIR_ALANLARI}
    satir["karakteristik"] = {"tr": "Kar", "en": "Char"}
    satir["kabul"] = {"tr": kabul, "en": kabul if en is None else en}
    return {"id": id_, "kontrol": kontrol, "grup": "", "kaynak": "Md. 5.2", "tur": tur,
            "satir": satir, "yeni_bolum": None, "etki": etki, **kw}


def _sartname(maddeler, ad="Test Şartnamesi", rev="1", rev_sira=0, musteri_id=None):
    v = dict(_S.kayit_kur("KURUM", ad, "genel", musteri_id=musteri_id), rev=rev, rev_sira=rev_sira,
             durum=_S.YURURLUKTE, maddeler=list(maddeler))
    _S.tutarlilik_kontrol(v)
    return v


def _kayitli_sayfa(mesajlar, kayitlar):
    p = ITPPage(mesaj=lambda tur, b, m: mesajlar.append((tur, b, m)) or True, firma=firma_ayar,
                sartname_kayitlari=lambda: kayitlar)
    p.ornek_yukle("kurum_as")
    p.cmb_sablon.setCurrentIndex(p.cmb_sablon.findData("kp_ciplak"))
    return p


def _sec(p, secim, temizle=False):
    p._sartname_sec = lambda satirlar, mevcut: (secim, temizle)
    p.sartname_sec()


def _satirlar(d, kontrol):
    return [s for b in d.bolumler for s in b.satirlar if s.kontrol == kontrol]


def _agac_ogeleri(p):
    out = []
    for i in range(p.tree.topLevelItemCount()):
        t = p.tree.topLevelItem(i)
        out.append(t)
        out += [t.child(j) for j in range(t.childCount())]
    return out


def test_5c2_kayitsiz_kipte_sartname_satiri_gizli(sayfa):
    assert sayfa.btn_sartname.isHidden() and sayfa.lbl_sartname.isHidden()


def test_5c2_secim_olustur_iz_isareti(app, mesajlar):
    p = _kayitli_sayfa(mesajlar, {1: _sartname([_madde("m1", "et_kalinligi", "Eksi −0,04 mm")])})
    assert not p.btn_sartname.isHidden()
    p.degisti = False
    _sec(p, [{"id": 1, "gruplar": []}])
    assert p.degisti and p.secim == [{"id": 1, "gruplar": []}]
    assert "Test Şartnamesi Rev. 1" in p.lbl_sartname.text()
    d = p.olustur()
    assert mesajlar == [] and d.sartnameler[-1].metin == "Test Şartnamesi, Rev. 1"
    oge = next(o for o in _agac_ogeleri(p) if o.text(1) == "Et kalınlığı")
    assert oge.text(0).startswith("+") and "Ş.4 Md. 5.2" in oge.toolTip(1)


def test_5c2_iki_revizyon_secilemez(app, mesajlar):
    k = {1: _sartname([_madde("m1", "et_kalinligi", "x")]),
         2: _sartname([_madde("m1", "et_kalinligi", "y")], rev="2", rev_sira=1)}
    p = _kayitli_sayfa(mesajlar, k)
    cevaplar = [([{"id": 1, "gruplar": []}, {"id": 2, "gruplar": []}], False), None]
    p._sartname_sec = lambda satirlar, mevcut: cevaplar.pop(0)   # hata → pencere yeniden; vazgeç
    p.sartname_sec()
    assert p.secim == [] and mesajlar and mesajlar[-1][0] == "hata"


def test_5c2_cakisma_sorusu_cevabi_siparise_yazilir(app, mesajlar):
    k = {1: _sartname([_madde("m1", "et_kalinligi", "A", etki="yerine")]),
         2: _sartname([_madde("m1", "et_kalinligi", "B", etki="yerine")], ad="İkinci")}
    p = _kayitli_sayfa(mesajlar, k)
    _sec(p, [{"id": 1, "gruplar": []}, {"id": 2, "gruplar": []}])
    sorular = []
    p._cakisma_sor = lambda s: sorular.append(s) or "B"
    d = p.olustur()
    assert len(sorular) == 1 and [x[2] for x in sorular[0].adaylar] == ["A", "B"]
    assert p.siparis_ozel == [{"kontrol": "et_kalinligi", "sutun": "kabul",
                               "metin": {"tr": "B", "en": ""}, "kaynak": "siparis", "madde": None}]
    assert _satirlar(d, "et_kalinligi")[0].kabul[0].metin == "B" and p.degisti


def test_5c2_cakisma_vazgecilirse_dokuman_yok(app, mesajlar):
    k = {1: _sartname([_madde("m1", "et_kalinligi", "A", etki="yerine")]),
         2: _sartname([_madde("m1", "et_kalinligi", "B", etki="yerine")], ad="İkinci")}
    p = _kayitli_sayfa(mesajlar, k)
    _sec(p, [{"id": 1, "gruplar": []}, {"id": 2, "gruplar": []}])
    p._cakisma_sor = lambda s: None
    assert p.olustur() is None and p.dokuman is None
    assert mesajlar[-1][0] == "hata" and p.siparis_ozel == []


def test_5c2_ceviri_sorusu(app, mesajlar):
    p = _kayitli_sayfa(mesajlar, {1: _sartname([_madde("m1", "et_kalinligi", "Yalnız TR", en="")])})
    p.cmb_sablon.setCurrentIndex(p.cmb_sablon.findData("itp_en"))
    _sec(p, [{"id": 1, "gruplar": []}])
    p._ceviri_sor = lambda s: "Only EN"
    d = p.olustur()
    assert d is not None and p.siparis_ozel[0]["madde"] == [1, "m1"]
    assert any(getattr(x, "metin", "") == "Only EN" for x in _satirlar(d, "et_kalinligi")[0].kabul)


def test_5c2_ayni_soru_yeniden_gelirse_durur(app, mesajlar, monkeypatch):
    # V-5c2-6 (kullanıcı kararı 2026-11-09): sayı sınırı yok; cevaplanan soru tekrar gelirse
    # cevap işlenmemiş demektir (program hatası) → sonsuz döngü yerine hata
    p = _kayitli_sayfa(mesajlar, {1: _sartname([_madde("m1", "et_kalinligi", "x")])})
    _sec(p, [{"id": 1, "gruplar": []}])

    def hep_soru(*a, **k):
        raise _CS("et_kalinligi", "kabul", [("Ş.4", "1", "a"), ("Ş.5", "2", "b")])
    monkeypatch.setattr(modul, "uygula", hep_soru)
    sorulan = []
    p._cakisma_sor = lambda s: sorulan.append(s) or "x"
    assert p.olustur() is None and len(sorulan) == 1
    assert mesajlar[-1][0] == "hata" and "yeniden" in mesajlar[-1][2]


def test_5c2_notlar_dugumu_ve_uygulanmaz_gri(app, mesajlar):
    k = {1: _sartname([_madde("m1", "kaplama_darbe", "x"),
                       _madde("m2", "rt_boru_ucu", "Gerekmez", tur="uygulanmaz")])}
    p = _kayitli_sayfa(mesajlar, k)
    _sec(p, [{"id": 1, "gruplar": []}])
    p.olustur()
    ust = p.tree.topLevelItem(0)
    assert ust.text(1) == "Notlar (1)" and ust.childCount() == 1
    oge = next(o for o in _agac_ogeleri(p) if o.text(1) == "Boru ucu kaynağı")
    assert oge.text(0).startswith("⊘") and "Gerekmez" in oge.toolTip(1)
    assert oge.foreground(1).color().name() == "#808080"
    assert "1 not" in p.lbl_durum.text()


def test_5c2_secimden_cikarilan_sartnamenin_cevirisi_silinir(app, mesajlar):
    p = _kayitli_sayfa(mesajlar, {1: _sartname([_madde("m1", "et_kalinligi", "x")])})
    karar = {"kontrol": "et_kalinligi", "sutun": "kabul", "metin": {"tr": "K", "en": ""},
             "kaynak": "siparis", "madde": None}
    ceviri = dict(karar, madde=[1, "m1"])
    _sec(p, [{"id": 1, "gruplar": []}])
    p.siparis_ozel = [karar, ceviri]
    _sec(p, [])
    assert p.siparis_ozel == [karar]
    _sec(p, [], temizle=True)
    assert p.siparis_ozel == []


def test_5c2_durum_secimi_tasir(app, mesajlar):
    k = {1: _sartname([_madde("m1", "et_kalinligi", "x")])}
    p = _kayitli_sayfa(mesajlar, k)
    _sec(p, [{"id": 1, "gruplar": []}])
    d = p.durum()
    q = _kayitli_sayfa(mesajlar, k)
    q.durumu_yukle(d)
    assert q.secim == [{"id": 1, "gruplar": []}] and "Test Şartnamesi" in q.lbl_sartname.text()


def test_5c2_secim_penceresi_sonuc(app):
    from PySide6.QtCore import Qt
    from app.itp.siparis_secim import secim_satirlari
    from app.itp_page import SartnameSecDialog
    g = [{"id": "g1", "ad": {"tr": "İlk gün", "en": "First day"}}]
    k = {1: dict(_sartname([_madde("m1", "et_kalinligi", "x")]), gruplar=g),
         2: _sartname([_madde("m1", "et_kalinligi", "y")], ad="Diğer")}
    d = SartnameSecDialog(secim_satirlari(k), [{"id": 1, "gruplar": []}, {"id": 9, "gruplar": []}])
    assert d.agac.topLevelItemCount() == 3                    # 2 yürürlükte + bulunamayan 9
    ilk = d.agac.topLevelItem(1)                              # sıra: Diğer, Test, (9)
    assert ilk.data(0, Qt.ItemDataRole.UserRole) == 1
    ilk.child(0).setCheckState(0, Qt.CheckState.Checked)
    d.agac.topLevelItem(2).setCheckState(0, Qt.CheckState.Unchecked)
    assert d.sonuc() == ([{"id": 1, "gruplar": ["g1"]}], False)



# ── 5c-2 doğrulama bulguları ──
def _iki_yerine(mesajlar):
    k = {1: _sartname([_madde("m1", "et_kalinligi", "A", etki="yerine")]),
         2: _sartname([_madde("m1", "et_kalinligi", "B", etki="yerine")], ad="İkinci")}
    p = _kayitli_sayfa(mesajlar, k)
    _sec(p, [{"id": 1, "gruplar": []}, {"id": 2, "gruplar": []}])
    return p


def test_o1_dil_degisince_karar_cevirisi_sorulur_ve_karara_yazilir(app, mesajlar):
    p = _iki_yerine(mesajlar)
    p._cakisma_sor = lambda s: "B TÜRKÇE"
    p.olustur()
    p.cmb_sablon.setCurrentIndex(p.cmb_sablon.findData("itp_en"))
    sorular = []
    p._ceviri_sor = lambda s: sorular.append(s) or "B ENGLISH"
    d = p.olustur()
    assert len(sorular) == 1 and sorular[0].diger == "B TÜRKÇE"
    assert p.siparis_ozel == [{"kontrol": "et_kalinligi", "sutun": "kabul",
                               "metin": {"tr": "B TÜRKÇE", "en": "B ENGLISH"},
                               "kaynak": "siparis", "madde": None}]
    assert _satirlar(d, "et_kalinligi")[0].kabul[0].metin == "B ENGLISH"


def test_d1_cok_sayida_farkli_soru_sorulur(app, mesajlar, monkeypatch):
    # V-5c2-6: 60 farklı hücrenin sorusu da sorulur (eski 50 sınırı kalktı)
    p = _kayitli_sayfa(mesajlar, {1: _sartname([_madde("m1", "et_kalinligi", "x")])})
    _sec(p, [{"id": 1, "gruplar": []}])
    sayac = [0]

    def altmis_soru(dokuman, *a, **k):
        sayac[0] += 1
        if sayac[0] <= 60:
            raise _CS(f"k{sayac[0]}", "kabul", [("Ş.4", "1", "a"), ("Ş.5", "2", "b")])
        return dokuman
    monkeypatch.setattr(modul, "uygula", altmis_soru)
    p._cakisma_sor = lambda s: "x"
    assert p.olustur() is not None and len(p.siparis_ozel) == 60


def test_d3_secim_penceresi_ingilizce(app):
    import re
    from app import dil
    from app.itp.siparis_secim import secim_satirlari
    from app.itp_page import SartnameSecDialog
    g = [{"id": "g1", "ad": {"tr": "İlk gün", "en": "First day"}}]
    k = {1: dict(_sartname([_madde("m1", "et_kalinligi", "x")], ad="Test Spec"), gruplar=g),
         2: _sartname([_madde("m1", "et_kalinligi", "y")], ad="Test Spec", rev="2", rev_sira=1)}
    dil.ayarla("en")
    try:
        d = SartnameSecDialog(secim_satirlari(k), [{"id": 9, "gruplar": []}])
        metinler = [d.windowTitle(), d.chk_temizle.text()] + [
            d.agac.topLevelItem(i).text(0) for i in range(d.agac.topLevelItemCount())] + [
            d.agac.topLevelItem(0).child(0).text(0)]
    finally:
        dil.ayarla("tr")
    assert not any(re.search(r"[çğıöşüÇĞİÖŞÜ]", m) for m in metinler), metinler
    assert "newer: Rev. 2" in metinler[2] and metinler[-1] == "Group: First day"


def test_d6_yururlukte_olmayan_secili_kayit_adiyla_ve_gruplariyla_kalir(app):
    from PySide6.QtCore import Qt
    from app.itp_page import SartnameSecDialog
    d = SartnameSecDialog([], [{"id": 7, "gruplar": ["g1"]}], adlar={7: "Eski Şartname Rev. 3"})
    oge = d.agac.topLevelItem(0)
    assert "Eski Şartname Rev. 3" in oge.text(0)
    assert oge.checkState(0) == Qt.CheckState.Checked
    assert d.sonuc() == ([{"id": 7, "gruplar": ["g1"]}], False)


def test_d7_iki_revizyon_hatasinda_pencere_yeniden_acilir(app, mesajlar):
    k = {1: _sartname([_madde("m1", "et_kalinligi", "x")]),
         2: _sartname([_madde("m1", "et_kalinligi", "y")], rev="2", rev_sira=1)}
    p = _kayitli_sayfa(mesajlar, k)
    cevaplar = [([{"id": 1, "gruplar": []}, {"id": 2, "gruplar": []}], False),
                ([{"id": 2, "gruplar": []}], False)]
    gorulen = []
    p._sartname_sec = lambda satirlar, secim: gorulen.append(secim) or cevaplar.pop(0)
    p.sartname_sec()
    assert p.secim == [{"id": 2, "gruplar": []}] and mesajlar[-1][0] == "hata"
    assert gorulen[1] == [{"id": 1, "gruplar": []}, {"id": 2, "gruplar": []}]


def test_d8_degisiklik_yoksa_gecersiz_kilinmaz(app, mesajlar):
    p = _kayitli_sayfa(mesajlar, {1: _sartname([_madde("m1", "et_kalinligi", "x")])})
    _sec(p, [{"id": 1, "gruplar": []}])
    p.olustur()
    p.degisti = False
    _sec(p, [{"id": 1, "gruplar": []}], temizle=True)
    assert not p.degisti and p.dokuman is not None


# ── Plan 5c-3: önizlemede hücre düzeltme ──
def _satir_ogesi(p, karakteristik):
    return next(o for o in _agac_ogeleri(p) if o.text(1) == karakteristik)


def _olusmus_kp(mesajlar):
    p = ITPPage(mesaj=lambda tur, b, m: mesajlar.append((tur, b, m)) or True, firma=firma_ayar)
    p.ornek_yukle("kurum_as")
    p.cmb_sablon.setCurrentIndex(p.cmb_sablon.findData("kp_ciplak"))
    p.olustur()
    return p


def test_5c3_duzelt_kaydedilir_ve_onizlemeye_yansir(app, mesajlar):
    p = _olusmus_kp(mesajlar)
    p.tree.setCurrentItem(_satir_ogesi(p, "Et kalınlığı"))
    assert p.btn_duzelt.isEnabled()
    p.degisti = False
    p._duzelt_sor = lambda satir, mevcut: ("frekans", "Her 5 boruda")
    p.hucre_duzelt()
    assert p.siparis_ozel == [{"kontrol": "et_kalinligi", "sutun": "frekans",
                               "metin": {"tr": "Her 5 boruda", "en": ""}, "kaynak": "siparis",
                               "madde": None, "satir": "Et kalınlığı", "sira": 0}]
    assert p.degisti and _satirlar(p.dokuman, "et_kalinligi")[0].frekans == "Her 5 boruda"
    assert _satir_ogesi(p, "Et kalınlığı").text(0).startswith("⇄")
    p.olustur()                                             # yeniden oluşturmada kaybolmaz (K4)
    assert _satirlar(p.dokuman, "et_kalinligi")[0].frekans == "Her 5 boruda"


def test_5c3_duzeltme_kaldirilir(app, mesajlar):
    p = _olusmus_kp(mesajlar)
    eski = _satirlar(p.dokuman, "et_kalinligi")[0].frekans
    p.tree.setCurrentItem(_satir_ogesi(p, "Et kalınlığı"))
    p._duzelt_sor = lambda satir, mevcut: ("frekans", "X")
    p.hucre_duzelt()
    p.tree.setCurrentItem(_satir_ogesi(p, "Et kalınlığı"))
    gorulen = []
    p._duzelt_sor = lambda satir, mevcut: gorulen.append(mevcut) or ("frekans", None)
    p.hucre_duzelt()
    assert "frekans" in gorulen[0] and p.siparis_ozel == []
    assert _satirlar(p.dokuman, "et_kalinligi")[0].frekans == eski


def test_5c3_secim_yokken_bilgi(app, mesajlar):
    p = _olusmus_kp(mesajlar)
    p.tree.setCurrentItem(p.tree.topLevelItem(0))           # bölüm düğümü, satır değil
    assert not p.btn_duzelt.isEnabled()
    p.hucre_duzelt()
    assert mesajlar and mesajlar[-1][0] == "bilgi"


def test_5c3_okuyucu_duzeltemez(app):
    s = ITPPage(mesaj=lambda *a: None, rol=K.OKUYUCU, firma=firma_ayar)
    assert s.btn_duzelt.isHidden()
    s._duzelt_sor = lambda satir, mevcut: ("frekans", "X")
    s.hucre_duzelt()
    assert s.siparis_ozel == []


def test_5c3_pencere_mevcut_metin_ve_kaldir(app, mesajlar):
    from app.itp_page import HucreDuzeltDialog
    p = _olusmus_kp(mesajlar)
    satir = _satirlar(p.dokuman, "et_kalinligi")[0]
    d = HucreDuzeltDialog(satir, {"frekans": "Elle"})
    d.cmb_sutun.setCurrentIndex(d.cmb_sutun.findData("kabul"))
    assert "[tablo]" in d.ed_metin.toPlainText() and not d.btn_kaldir.isEnabled()
    d.cmb_sutun.setCurrentIndex(d.cmb_sutun.findData("frekans"))
    assert d.ed_metin.toPlainText() == "Elle" and d.btn_kaldir.isEnabled()
    d.ed_metin.setPlainText("Yeni")
    d._tamam()
    assert d.sonuc == ("frekans", "Yeni")



# ── 5c-3 doğrulama bulguları ──
def test_5c3_y1_karakteristik_duzeltilemez():
    from app.itp_page import DUZELTME_SUTUNLARI
    assert "karakteristik" not in DUZELTME_SUTUNLARI      # hedef anahtarı kaymasın (V-5c3-7)


def test_5c3_o3_degistirmeden_tamam_duzeltme_yazmaz_yer_tutucu_engellenir(app, mesajlar):
    from app.itp_page import HucreDuzeltDialog
    p = _olusmus_kp(mesajlar)
    satir = _satirlar(p.dokuman, "et_kalinligi")[0]
    d = HucreDuzeltDialog(satir, {})
    d._tamam()                                              # metin değişmedi
    assert d.sonuc is None and d.result() == 0
    d.ed_metin.setPlainText(d.ed_metin.toPlainText() + " ek")   # [tablo] hâlâ metinde
    d._tamam()
    assert d.sonuc is None and "[tablo]" in d.lbl_uyari.text()
    d.ed_metin.setPlainText("")
    d._tamam()
    assert d.sonuc is None and d.lbl_uyari.text()


def test_5c3_d3_uygulanmaz_satirda_duzelt_kapali_d5_alt_ogede_acik(app, mesajlar):
    import dataclasses
    p = _olusmus_kp(mesajlar)
    oge = _satir_ogesi(p, "Et kalınlığı")
    p.tree.setCurrentItem(oge.child(0))                     # kabul parçası alt öğesi
    assert p.btn_duzelt.isEnabled()
    d = p.dokuman
    p.dokuman = dataclasses.replace(d, bolumler=tuple(
        dataclasses.replace(b, satirlar=tuple(dataclasses.replace(s, uygulanmaz="g")
                                              if s.kontrol == "et_kalinligi" else s
                                              for s in b.satirlar)) for b in d.bolumler))
    p.tree.setCurrentItem(oge)
    p._duzelt_durumu()
    assert not p.btn_duzelt.isEnabled()


# ── Antigravity 5c-2 raporu (2026-11-09) ──
def _taslak_veri(secim, siparis_ozel=()):
    from app.itp import kayit as R
    baslik, kalemler, __ = modul._ornek_siparis("kurum_as")
    return R.kayit_kur("kp_ciplak", baslik, kalemler, sartnameler=secim,
                       siparis_ozel=list(siparis_ozel))


def _iki_cakisma_kayitlari():
    return {1: _sartname([_madde("m1", "et_kalinligi", "A", etki="yerine"),
                          _madde("m2", "hidrostatik", "H1", etki="yerine")]),
            2: _sartname([_madde("m1", "et_kalinligi", "B", etki="yerine"),
                          _madde("m2", "hidrostatik", "H2", etki="yerine")], ad="İkinci")}


def test_ag1_okuyucuya_soru_sorulmaz(app, mesajlar):
    k = _iki_cakisma_kayitlari()
    p = ITPPage(mesaj=lambda tur, b, m: mesajlar.append((tur, b, m)) or True, rol=K.OKUYUCU,
                firma=firma_ayar, sartname_kayitlari=lambda: k)
    soruldu = []
    p._cakisma_sor = lambda s: soruldu.append(s) or "X"
    p.kaydi_yukle(_taslak_veri([{"id": 1, "gruplar": []}, {"id": 2, "gruplar": []}]))
    assert soruldu == [] and p.siparis_ozel == [] and p.dokuman is None
    assert mesajlar and mesajlar[-1][0] == "hata"


def test_ag2_ayni_hucreye_ikinci_karar_yazilmaz(app, mesajlar):
    k = {1: _sartname([_madde("m1", "et_kalinligi", "A", etki="yerine")])}
    p = _kayitli_sayfa(mesajlar, k)
    _sec(p, [{"id": 1, "gruplar": []}])
    karar = {"kontrol": "et_kalinligi", "sutun": "kabul", "kaynak": "siparis", "madde": None}
    p.siparis_ozel = [dict(karar, metin={"tr": "K1", "en": ""}),
                      dict(karar, metin={"tr": "K2", "en": ""})]
    p._cakisma_sor = lambda s: "K3"
    d = p.olustur()
    assert d is not None and p.siparis_ozel == [dict(karar, metin={"tr": "K3", "en": ""})]


def test_ag3_ceviri_cevabi_mevcut_kayda_yazilir(app, mesajlar):
    k = {1: _sartname([_madde("m1", "et_kalinligi", "TR", en="")])}
    p = _kayitli_sayfa(mesajlar, k)
    _sec(p, [{"id": 1, "gruplar": []}])
    p.cmb_sablon.setCurrentIndex(p.cmb_sablon.findData("itp_en"))
    p.siparis_ozel = [{"kontrol": "et_kalinligi", "sutun": "kabul", "metin": {"tr": "eski", "en": ""},
                       "kaynak": "siparis", "madde": [1, "m1"]}]
    p._ceviri_sor = lambda s: "EN"
    p.olustur()
    assert p.siparis_ozel == [{"kontrol": "et_kalinligi", "sutun": "kabul",
                               "metin": {"tr": "eski", "en": "EN"}, "kaynak": "siparis",
                               "madde": [1, "m1"]}]


def test_ag4_ikinci_soruda_vazgecince_hicbir_sey_degismez(app, mesajlar):
    p = _kayitli_sayfa(mesajlar, _iki_cakisma_kayitlari())
    _sec(p, [{"id": 1, "gruplar": []}, {"id": 2, "gruplar": []}])
    p.degisti = False
    cevaplar = ["B", None]
    p._cakisma_sor = lambda s: cevaplar.pop(0)
    assert p.olustur() is None
    assert p.siparis_ozel == [] and not p.degisti and p.dokuman is None


# ── Antigravity 5c-3 raporu (2026-11-09) ──
def _uygulanmaz_yap(p, kontrol):
    import dataclasses
    d = p.dokuman
    p.dokuman = dataclasses.replace(d, bolumler=tuple(
        dataclasses.replace(b, satirlar=tuple(dataclasses.replace(s, uygulanmaz="g")
                                              if s.kontrol == kontrol else s
                                              for s in b.satirlar)) for b in d.bolumler))


def test_ag5c3_b01_uygulanmaz_satirda_sag_tik_ve_duzelt_calismaz(app, mesajlar, monkeypatch):
    from PySide6.QtCore import QPoint
    p = _olusmus_kp(mesajlar)
    oge = _satir_ogesi(p, "Et kalınlığı")
    _uygulanmaz_yap(p, "et_kalinligi")
    p.tree.setCurrentItem(oge)
    p._duzelt_durumu()

    class Yasak:
        def __init__(self, *a):
            raise AssertionError("uygulanmaz satırda menü açılmamalı")
    monkeypatch.setattr(modul, "QMenu", Yasak)
    p._agac_menusu(QPoint(0, 0))
    p._duzelt_sor = lambda satir, mevcut: ("frekans", "X")
    p.hucre_duzelt()
    assert p.siparis_ozel == [] and mesajlar[-1][0] == "bilgi"


def test_ag5c3_b04_olusturma_basarisizsa_duzeltme_geri_alinir(app, mesajlar):
    p = _olusmus_kp(mesajlar)
    p.tree.setCurrentItem(_satir_ogesi(p, "Et kalınlığı"))
    p.degisti = False
    p._duzelt_sor = lambda satir, mevcut: ("frekans", "X")
    p.olustur = lambda: None                                # oluşturma başarısız / vazgeçildi
    p.hucre_duzelt()
    assert p.siparis_ozel == [] and not p.degisti


def test_ag5c3_d3_geri_alma_derin_kopyadan(app, mesajlar):
    p = _olusmus_kp(mesajlar)
    eski = {"kontrol": "x", "sutun": "kabul", "metin": {"tr": "Eski", "en": ""},
            "kaynak": "siparis", "madde": [1, "m1"]}
    p.siparis_ozel = [eski]
    p.tree.setCurrentItem(_satir_ogesi(p, "Et kalınlığı"))
    p.degisti = False
    p._duzelt_sor = lambda satir, mevcut: ("frekans", "X")

    def basarisiz():                       # soru cevabı yerinde yazıldı, sonra vazgeçildi
        p.siparis_ozel[0]["metin"]["tr"] = "Yarım cevap"
        return None
    p.olustur = basarisiz
    p.hucre_duzelt()
    assert p.siparis_ozel == [{"kontrol": "x", "sutun": "kabul", "metin": {"tr": "Eski", "en": ""},
                               "kaynak": "siparis", "madde": [1, "m1"]}] and not p.degisti


def test_kd_o2b_tasinan_cakisma_cevabi_kaydedilir(app, mesajlar, monkeypatch):
    p = _kayitli_sayfa(mesajlar, {1: _sartname([_madde("m1", "et_kalinligi", "x")])})
    _sec(p, [{"id": 1, "gruplar": []}])
    sayac = [0]

    def bir_soru(dokuman, *a, **k):
        sayac[0] += 1
        if sayac[0] == 1:
            raise _CS("et_kalinligi", "kabul", [("Ş.4", "1", "a"), ("Ş.4", "2", "b")],
                      tasinan=("bobin_kabul",))
        return dokuman
    monkeypatch.setattr(modul, "uygula", bir_soru)
    p._cakisma_sor = lambda s: "a"
    assert p.olustur() is not None
    assert p.siparis_ozel[-1]["tasinan"] == ["bobin_kabul"]


def test_kalem_tablosu_hucre_duzenleyicisinde_yazi_kesilmez(app, sayfa):
    """Sayı hücresine yazarken yazı kesiliyordu: hücre düzenleyicisi (QLineEdit) temanın form
    dolgusunu (8px 13px) alıyor, 40 px'lik dar hücrede yazıya yer kalmıyordu."""
    from PySide6.QtWidgets import QLineEdit, QStyle, QStyleOptionFrame
    from app.itp_page import C_T
    import app.theme as theme
    app.setStyleSheet(theme.build_stylesheet())
    try:
        sayfa.resize(1200, 700); sayfa.show(); app.processEvents()
        sayfa.table.openPersistentEditor(sayfa.table.item(0, C_T))
        app.processEvents()
        ed = sayfa.table.findChild(QLineEdit)
        assert ed is not None
        o = QStyleOptionFrame(); ed.initStyleOption(o)
        ic = ed.style().subElementRect(QStyle.SubElement.SE_LineEditContents, o, ed)
        fm = ed.fontMetrics()
        assert ic.height() >= fm.height(), (ic, fm.height())
        assert ic.width() >= fm.horizontalAdvance("12.7"), (ic, ed.size())
    finally:
        sayfa.hide(); app.setStyleSheet("")


# --- kaplama kalınlığı mm olarak (kullanıcı kararı 2026-11-11) -------------------
def _pe_satiri(sayfa, D="406,4", t="8,7"):
    sayfa.table.item(0, C_D).setText(D)
    sayfa.table.item(0, modul.C_T).setText(t)
    sayfa.table.item(0, modul.C_BOY).setText("12")
    sayfa.table.item(0, modul.C_MIKTAR).setText("100")
    sayfa.table.cellWidget(0, C_KAPLAMA).setCurrentText("3LPE")
    return sayfa.table.item(0, modul.C_KALINLIK)


def _sinif1(D, t, sinif="A"):
    from app.itp import kaplama as KAPL
    from app.itp.hesap import pm
    return KAPL.min_kalinlik(sinif, 1, pm(D, t)).deger


def test_kalinlik_hucresi_standart_minimumu_gosterir_ve_guncellenir(sayfa):
    """Hücre Tablo 2 sınıf 1 değerini mm olarak gösterir; çap / et / sınıf değişince güncellenir."""
    # Plan 7 G10 (kod partisi G): epoksi kalemi µm kat girer
    assert sayfa.table.horizontalHeaderItem(modul.C_KALINLIK).text() == \
        "Kaplama Kalınlığı (mm · epoksi µm)"
    assert sayfa.table.cellWidget(0, modul.C_KALINLIK) is None       # artık sınıf listesi değil
    _pe_satiri(sayfa)
    it = lambda: sayfa.table.item(0, modul.C_KALINLIK)
    sinif = sayfa.table.cellWidget(0, C_SINIF).currentData()
    assert sayi_oku(it().text()) == _sinif1(406.4, 8.7, sinif)
    sayfa.table.item(0, C_D).setText("1219,2")
    sayfa.table.item(0, modul.C_T).setText("14,3")
    assert sayi_oku(it().text()) == _sinif1(1219.2, 14.3, sinif) != _sinif1(406.4, 8.7, sinif)
    k = sayfa.kalemleri_oku()[0]
    assert (k.kaplama_kalinligi, k.kalinlik_sinifi) == (_sinif1(1219.2, 14.3, sinif), None)


def test_kalinlik_hucresine_yazilan_deger_korunur_silinince_standarda_doner(sayfa):
    _pe_satiri(sayfa).setText("3,2")
    sayfa.table.item(0, C_D).setText("1219,2")            # elle girilen değer ezilmez
    assert sayfa.table.item(0, modul.C_KALINLIK).text() == "3,2"
    assert sayfa.kalemleri_oku()[0].kaplama_kalinligi == 3.2
    sayfa.table.item(0, modul.C_KALINLIK).setText("")
    assert sayi_oku(sayfa.table.item(0, modul.C_KALINLIK).text()) == _sinif1(1219.2, 8.7)
    sayfa.table.item(0, modul.C_KALINLIK).setText("abc")
    with pytest.raises(ValueError, match="kaplama kalınlığı"):
        sayfa.kalemleri_oku()


def test_kalinlik_durum_gidis_donus_ve_eski_kayit(app, sayfa):
    _pe_satiri(sayfa).setText("3,2")
    yeni = ITPPage(mesaj=lambda *a: None, firma=firma_ayar)
    yeni.durumu_yukle(sayfa.durum())
    assert yeni.kalemleri_oku() == sayfa.kalemleri_oku()
    assert yeni.kalemleri_oku()[0].kaplama_kalinligi == 3.2
    # eski kayıt (kalınlık sınıfı 2): mm'ye çevrilip gösterilir, kayıtta mm olur
    eski = dataclasses.replace(sayfa.kalemleri_oku()[0], kaplama_kalinligi=None, kalinlik_sinifi=2)
    yeni.table.setRowCount(0)
    yeni.satir_ekle(eski)
    from app.itp import kaplama as KAPL
    from app.itp.hesap import pm
    mm = KAPL.min_kalinlik(eski.kaplama_sinifi, 2, pm(eski.D, eski.t)).deger
    assert sayi_oku(yeni.table.item(0, modul.C_KALINLIK).text()) == mm
    assert yeni.kalemleri_oku()[0].kaplama_kalinligi == mm


def test_standart_altindaki_kalinlikta_uyarir_ama_olusturur(sayfa, mesajlar):
    sayfa.cmb_sablon.setCurrentIndex(sayfa.cmb_sablon.findData("kp_kaplama"))
    alt = _sinif1(406.4, 8.7)
    _pe_satiri(sayfa).setText(sayi_yaz(alt - 0.3))
    assert sayfa.olustur() is not None
    # Plan 7 G10 (kod partisi G): genel metin, kalem satırında standardın atfı
    assert mesajlar[-1][0] == "bilgi" and "ISO 21809-1 Tablo 2" in mesajlar[-1][2]
    assert format(alt, "g").replace(".", ",") in mesajlar[-1][2]   # TR arayüz: virgül
    mesajlar.clear()
    sayfa.table.item(0, modul.C_KALINLIK).setText(sayi_yaz(alt + 1))
    assert sayfa.olustur() is not None and not mesajlar


# ── V-K-2b/V-K-13: mandrel çapı 2D'yi aşarsa soru ──
def _supheli_sayfa(mesajlar, kayitlar=None):
    from app.itp_page import C_T
    p = _kayitli_sayfa(mesajlar, kayitlar or {})
    p.table.item(0, C_D).setText("114,3")
    p.table.item(0, C_T).setText("8")
    return p


def _agb(d):
    for b in d.bolumler:
        for s in b.satirlar:
            for x in s.kabul:
                if len(getattr(x, "basliklar", ())) > 4 and "Agb" in x.basliklar[4]:
                    return x.satirlar[0][4]


def test_vk2b_cevap_yazilir_ve_ikinci_olusturda_sorulmaz(app, mesajlar):
    p = _supheli_sayfa(mesajlar)
    sorular = []
    p._mandrel_sor = lambda s: sorular.append(s) or ("anlasma", None)
    p.degisti = False
    d = p.olustur()
    assert len(sorular) == 1 and (sorular[0].D, sorular[0].t, sorular[0].agb_mm) == (114.3, 8.0, 313)
    assert _agb(d) == "anlaşmaya bağlı" and p.degisti
    assert p.siparis_ozel == [{"kontrol": "kilavuzlu_bukme", "sutun": "mandrel", "kaynak": "siparis",
                               "madde": None, "kalem": {"D": 114.3, "t": 8.0, "grade": "X65M"},
                               "karar": "anlasma", "deger": None}]
    p._mandrel_sor = lambda s: pytest.fail("ikinci Oluştur'da sorulmamalı")
    assert p.olustur() is not None
    assert any(n.tur == "uyari" for n in p.dokuman.notlar)


def test_vk2b_hesap_ve_deger_cevabi(app, mesajlar):
    p = _supheli_sayfa(mesajlar)
    p._mandrel_sor = lambda s: ("hesap", None)
    assert _agb(p.olustur()) == "313"
    p = _supheli_sayfa(mesajlar)
    p._mandrel_sor = lambda s: ("deger", 100)
    assert _agb(p.olustur()) == "100"
    assert p.siparis_ozel[0]["karar"] == "deger" and p.siparis_ozel[0]["deger"] == 100


def test_vk2b_vazgec_hicbir_sey_degismez(app, mesajlar):
    p = _supheli_sayfa(mesajlar)
    p._mandrel_sor = lambda s: None
    p.degisti = False
    assert p.olustur() is None and p.dokuman is None
    assert p.siparis_ozel == [] and not p.degisti
    assert mesajlar[-1][0] == "hata" and "Mandrel" in mesajlar[-1][2]


def test_vk2b_mandrelden_sonra_cakismada_vazgecilirse_mandrel_cevabi_da_geri_alinir(app, mesajlar):
    k = _iki_cakisma_kayitlari()
    p = _supheli_sayfa(mesajlar, k)
    _sec(p, [{"id": 1, "gruplar": []}, {"id": 2, "gruplar": []}])
    p.degisti = False
    p._mandrel_sor = lambda s: ("anlasma", None)
    p._cakisma_sor = lambda s: None
    assert p.olustur() is None
    assert p.siparis_ozel == [] and not p.degisti


def test_vk2b_okuyucuya_sorulmaz_cevapsizda_hata(app, mesajlar):
    p = _supheli_sayfa(mesajlar)
    p.salt_okunur = True
    p._mandrel_sor = lambda s: pytest.fail("okuyucuya sorulmamalı")
    assert p.olustur() is None
    assert mesajlar[-1][0] == "hata" and "mandrel" in mesajlar[-1][2]


def test_vk2b_okuyucuya_cevapli_belge(app, mesajlar):
    p = _supheli_sayfa(mesajlar)
    p._mandrel_sor = lambda s: ("anlasma", None)
    p.olustur()
    p.salt_okunur = True
    p._mandrel_sor = lambda s: pytest.fail("okuyucuya sorulmamalı")
    assert _agb(p.olustur()) == "anlaşmaya bağlı"


def test_vk2b_t_degisince_yeniden_sorulur(app, mesajlar):
    from app.itp_page import C_T
    p = _supheli_sayfa(mesajlar)
    sorular = []
    p._mandrel_sor = lambda s: sorular.append(s) or ("anlasma", None)
    p.olustur()
    p.table.item(0, C_T).setText("8,5")
    p.olustur()
    assert len(sorular) == 2 and len(p.siparis_ozel) == 2


def test_vk2b_ayni_soru_yeniden_gelirse_durur(app, mesajlar, monkeypatch):
    from app.itp.yer_tutucu import MandrelSorusu
    p = _supheli_sayfa(mesajlar)

    def hep_soru(*a, **k):
        raise MandrelSorusu(1, 114.3, 8.0, "X65M", 313, None)
    monkeypatch.setattr(modul, "olustur", hep_soru)
    n = []
    p._mandrel_sor = lambda s: n.append(1) or ("anlasma", None)
    assert p.olustur() is None and len(n) == 1
    assert mesajlar[-1][0] == "hata" and "yeniden" in mesajlar[-1][2]


def test_vk2b_gercek_dialog_kurulur(app, mesajlar, monkeypatch):
    """_mandrel_sor gerçek kod yolu: seçenekler ve elle değer sınırı (QInputDialog taklit)."""
    from app.itp.yer_tutucu import MandrelSorusu
    p = _supheli_sayfa(mesajlar)
    s = MandrelSorusu(1, 114.3, 8.0, "X65M", 313, None)
    secenekler = {}

    def getItem(ust, baslik, etiket, secs, cur, edit):
        secenekler["secs"] = list(secs)
        secenekler["etiket"] = etiket
        return secs[secenekler.get("i", 0)], True

    def getInt(ust, baslik, etiket, deger, mn, mx):
        secenekler["aralik"] = (mn, mx)
        return 100, True
    monkeypatch.setattr(modul.QInputDialog, "getItem", staticmethod(getItem))
    monkeypatch.setattr(modul.QInputDialog, "getInt", staticmethod(getInt))
    assert p._mandrel_sor(s) == ("anlasma", None)
    assert len(secenekler["secs"]) == 3 and "313" in secenekler["etiket"]
    secenekler["i"] = 1
    assert p._mandrel_sor(s) == ("hesap", None)
    secenekler["i"] = 2
    assert p._mandrel_sor(s) == ("deger", 100) and secenekler["aralik"] == (1, 313)
    monkeypatch.setattr(modul.QInputDialog, "getItem", staticmethod(lambda *a: ("", False)))
    assert p._mandrel_sor(s) is None
    monkeypatch.setattr(modul.QInputDialog, "getItem", staticmethod(getItem))
    # int32 sınırı: astronomik Agb QInputDialog.getInt'te OverflowError vermesin
    dev = MandrelSorusu(1, 114.3, 8.0, "X65M", 10 ** 15, None)
    assert p._mandrel_sor(dev) == ("deger", 100) and secenekler["aralik"] == (1, 2 ** 31 - 1)
    assert "114,3" in secenekler["etiket"]      # soru metni arayüz diline göre (TR)
    monkeypatch.setattr(modul.QInputDialog, "getItem", staticmethod(getItem))
    monkeypatch.setattr(modul.QInputDialog, "getInt", staticmethod(lambda *a: (0, False)))
    assert p._mandrel_sor(s) is None


def test_kalinlik_uyarisinda_ondalik_ayraci_arayuz_diline_uyar(sayfa, mesajlar):
    from app import dil
    sayfa.cmb_sablon.setCurrentIndex(sayfa.cmb_sablon.findData("kp_kaplama"))
    alt = _sinif1(406.4, 8.7)
    _pe_satiri(sayfa).setText("0,5")
    assert sayfa.olustur() is not None
    assert "0,5 mm" in mesajlar[-1][2] and "0.5 mm" not in mesajlar[-1][2]
    assert f"{alt:g}".replace(".", ",") + " mm" in mesajlar[-1][2]
    mesajlar.clear()
    q = _dil_gecisi(sayfa, "en", mesajlar)     # TR hücreler ("406,4", "0,5") EN yazıma çevrilir
    try:
        assert q.table.item(0, modul.C_KALINLIK).text() == "0.5"
        assert q.olustur() is not None
    finally:
        dil.ayarla("tr")
    assert "0.5 mm" in mesajlar[-1][2]


def _dil_gecisi(sayfa, yeni, mesajlar=None):
    """main_window.toggle_dil sırası: dil.ayarla(yeni) → durum() → sayfa yeniden kurulur →
    durumu_yukle (çağıran dili geri alır)."""
    from app import dil
    dil.ayarla(yeni)
    d = sayfa.durum()
    q = ITPPage(mesaj=lambda tur, b, m: (mesajlar if mesajlar is not None else []).append((tur, b, m)),
                firma=firma_ayar)
    q.durumu_yukle(d)
    return q


def _sayi_satiri(p, D, t, boy, miktar, kalinlik):
    p.table.item(0, C_D).setText(D)
    p.table.item(0, modul.C_T).setText(t)
    p.table.item(0, modul.C_BOY).setText(boy)
    p.table.item(0, modul.C_MIKTAR).setText(miktar)
    p.table.cellWidget(0, C_KAPLAMA).setCurrentText("3LPE")
    p.table.item(0, modul.C_KALINLIK).setText(kalinlik)


def test_dil_gecisinde_sayi_metni_yazildigi_dille_okunur_tr_en(app):
    """Bağımsız inceleme YÜKSEK-1: TR "7,925" / "12.000" EN'e geçişte 7925 / 12 okunmaz; hücreler
    yeni dilin yazımına çevrilir, değer aynı kalır."""
    from app import dil
    p = ITPPage(mesaj=lambda *a: None, firma=firma_ayar)
    _sayi_satiri(p, "323,9", "7,925", "12", "12.000", "1,5")
    try:
        q = _dil_gecisi(p, "en")
        assert [q.table.item(0, c).text() for c in (C_D, modul.C_T, modul.C_MIKTAR, modul.C_KALINLIK)] \
            == ["323.9", "7.925", "12000", "1.5"]
        k = q.kalemleri_oku()[0]
    finally:
        dil.ayarla("tr")
    assert (k.D, k.t, k.boy_m, k.miktar_m, k.kaplama_kalinligi) == (323.9, 7.925, 12, 12000, 1.5)


def test_dil_gecisinde_sayi_metni_yazildigi_dille_okunur_en_tr(app):
    from app import dil
    dil.ayarla("en")
    try:
        p = ITPPage(mesaj=lambda *a: None, firma=firma_ayar)
        _sayi_satiri(p, "323.9", "7.925", "12", "12,000", "1.5")
    finally:
        dil.ayarla("tr")
    q = _dil_gecisi(p, "tr")
    assert [q.table.item(0, c).text() for c in (C_D, modul.C_T, modul.C_MIKTAR, modul.C_KALINLIK)] \
        == ["323,9", "7,925", "12000", "1,5"]
    k = q.kalemleri_oku()[0]
    assert (k.D, k.t, k.boy_m, k.miktar_m, k.kaplama_kalinligi) == (323.9, 7.925, 12, 12000, 1.5)


def test_dil_gecisinde_okunamayan_sayi_ham_kalir(app):
    """Okunamayan yazım çevrilmez (kullanıcı hatayı görür); aynı dile yeniden kurulumda metin aynen kalır."""
    from app import dil
    p = ITPPage(mesaj=lambda *a: None, firma=firma_ayar)
    _sayi_satiri(p, "abc", "1,5", "12", "", "1,5")
    try:
        q = _dil_gecisi(p, "en")
        assert [q.table.item(0, c).text() for c in (C_D, modul.C_T, modul.C_MIKTAR)] == ["abc", "1.5", ""]
    finally:
        dil.ayarla("tr")
    r = _dil_gecisi(p, "tr")                   # tema geçişi (dil aynı): kullanıcının yazımı korunur
    assert r.table.item(0, modul.C_KALINLIK).text() == "1,5"


def test_dil_gecisinde_eski_dilde_okunamayan_yeni_dilde_gecerli_metin_isaretlenir(app):
    """Yeniden inceleme DÜŞÜK-1: TR'de okunamayan "1.5" / "0.500" EN'de geçerli (1,5 / 0,5) — sessizce
    kabul edilmez: hücre işaretlenir, Oluştur / kaydet kullanıcı düzeltene kadar reddeder; işaret ikinci
    geçişte de taşınır."""
    from app import dil
    p = ITPPage(mesaj=lambda *a: None, firma=firma_ayar)
    _sayi_satiri(p, "323,9", "1.5", "12", "0.500", "1,5")
    try:
        q = _dil_gecisi(p, "en")
        it = q.table.item(0, modul.C_T)
        assert it.text() == "1.5" and re.search("okunamadı|could not be read", it.toolTip(), re.I)
        with pytest.raises(ValueError, match="(?i)okunamadı|could not be read"):
            q.kalemleri_oku()
        r = _dil_gecisi(q, "tr")                 # işaret taşınır, metin çevrilmez
        assert r.table.item(0, modul.C_T).text() == "1.5"
        assert r.table.item(0, modul.C_D).text() == "323,9"
        with pytest.raises(ValueError, match="(?i)okunamadı|could not be read"):
            r.kalemleri_oku()
        dil.ayarla("en")
        q.table.item(0, modul.C_T).setText("1.6")     # kullanıcı düzeltti: işaret kalkar
        assert q.table.item(0, modul.C_T).toolTip() == ""
        with pytest.raises(ValueError, match="miktar"):
            q.kalemleri_oku()                          # öbür işaretli hücre (miktar) hâlâ reddedilir
        q.table.item(0, modul.C_MIKTAR).setText("500")
        k = q.kalemleri_oku()[0]
    finally:
        dil.ayarla("tr")
    assert (k.t, k.miktar_m) == (1.6, 500)


# ── G4: müşteri listeden seçilir (2026-11-17) ──
from app import kimlik as _K, musteri as _M  # noqa: E402
from app.itp import kayit as _R  # noqa: E402

ORNEK_AD = "ÖRNEK MÜHENDİSLİK LTD."   # tools/ornek_cikti.py "kurum_as" örneğinin (kurgusal) müşterisi


def _kart(ad, sartnameler=(), durum="aktif"):
    return dict(_M.kayit_kur(ad, sartnameler), durum=durum)


def _mpage(mesajlar, kartlar, sart=None, soru=True, yonet=None, rol=None):
    """Müşteri listesi verilmiş (kayıt kipi) sayfa; 'soru' turundaki mesajlara `soru` döner."""
    return ITPPage(mesaj=lambda tur, b, m: mesajlar.append((tur, b, m)) or (soru if tur == "soru" else None),
                   firma=firma_ayar, sartname_kayitlari=lambda: sart or {},
                   musteriler=lambda: kartlar, musteri_yonet=yonet, rol=rol)


def _sec_musteri(p, kid):
    p._musteri_sec = lambda secili: kid
    p._belge_adi_sor = lambda varsayilan, kart_adi: varsayilan   # V-M-31: kart adı kabul edilir
    p.musteri_sec()


def test_g4_musteriler_verilmeden_serbest_metin(sayfa):
    assert not sayfa.alanlar["musteri"].isReadOnly() and sayfa.btn_musteri.isHidden()
    sayfa.ornek_yukle("kurum_as")
    assert sayfa.alanlar["musteri"].text() == FIRMA and sayfa.olustur() is not None   # V-M-6


def test_g4_musterili_sayfada_alan_salt_okunur_ve_sec_dugmesi_gorunur(app, mesajlar):
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD)})
    assert p.alanlar["musteri"].isReadOnly() and not p.btn_musteri.isHidden()
    assert p.musteri_id is None


def test_g4_okuyucuda_sec_dugmesi_kapali_ve_secim_yapilmaz(app, mesajlar):
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD)}, rol=_K.OKUYUCU)
    assert p.btn_musteri.isHidden() or not p.btn_musteri.isEnabled()
    _sec_musteri(p, 1)
    assert p.musteri_id is None


def test_g4_musteri_sec_id_ve_adi_yazar(app, mesajlar):
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD), 2: _kart("EXAMPLE CUSTOMER LTD.")})
    p.degisti = False
    _sec_musteri(p, 2)
    assert p.musteri_id == 2 and p.alanlar["musteri"].text() == "EXAMPLE CUSTOMER LTD."
    assert p.baslik_oku().musteri == "EXAMPLE CUSTOMER LTD." and p.degisti


def test_g4_musteri_sec_vazgecilirse_degismez(app, mesajlar):
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD)})
    _sec_musteri(p, 1)
    p._musteri_sec = lambda secili: None
    p.musteri_sec()
    assert p.musteri_id == 1


def test_g4_musterisiz_olustur_hata_verir(app, mesajlar):
    p = _mpage(mesajlar, {5: _kart("BAŞKA A.Ş.")})            # örnekteki ad listede yok
    p.ornek_yukle("kurum_as")
    assert p.musteri_id is None and p.alanlar["musteri"].text() == ""
    assert "Müşteri seçin" in p.lbl_durum.text()
    assert p.olustur() is None and not p.btn_excel.isEnabled()
    assert mesajlar[-1][0] == "hata" and "Müşteri seçilmedi" in mesajlar[-1][2]
    _sec_musteri(p, 5)
    assert p.olustur() is not None


def test_g4_ornek_yukle_listedeki_musteriyi_secer(app, mesajlar):
    kart_adi = "ÖRNEK FIRMA"                                   # İ yerine I: tr_fold eşdeğer sayar
    p = _mpage(mesajlar, {7: _kart(kart_adi)})
    p.ornek_yukle("kurum_as")                                     # V-M-6: müşteri = ayardaki firma adı
    assert p.musteri_id == 7 and p.alanlar["musteri"].text() == kart_adi
    assert p.olustur() is not None and mesajlar == []


def test_g4_ornek_yukle_pasif_musteriyi_secmez(app, mesajlar):
    p = _mpage(mesajlar, {7: _kart(FIRMA, durum="pasif")})
    p.ornek_yukle("kurum_as")
    assert p.musteri_id is None
    assert "pasif; önce müşteri listesinden etkinleştirin" in p.lbl_durum.text()
    assert not [m for m in mesajlar if m[0] == "soru"]         # pasif kart varken kart açma sorusu yok


# ── V-M-6 (2026-11-20): örnek siparişin müşterisi = ayardaki firma adı ────────────────────────
def _fpage(mesajlar, kartlar, firma_adi=FIRMA, soru=True, ekle=None):
    return ITPPage(mesaj=lambda tur, b, m: mesajlar.append((tur, b, m)) or (soru if tur == "soru" else None),
                   firma=lambda: Firma(firma_adi), musteriler=lambda: kartlar, musteri_ekle=ekle)


def test_v_m_6_ornek_musterisi_ayardaki_firma_adi_aktif_kart_secilir_soru_yok(app, mesajlar):
    p = _fpage(mesajlar, {3: _kart("BAŞKA A.Ş."), 9: _kart("  örnek  firma ")})   # kesin anahtar eşleşir
    p.ornek_yukle("kurum_as")
    assert p.musteri_id == 9 and p.alanlar["musteri"].text() == "  örnek  firma ".strip().replace("  ", " ")
    assert mesajlar == []


def test_v_m_6_firma_listede_yoksa_sorar_evet_kart_acilir_ve_secilir(app, mesajlar):
    kartlar, istenen = {}, []

    def ekle(ad):
        istenen.append(ad)
        kartlar[4] = _kart(ad)
        return 4
    p = _fpage(mesajlar, kartlar, ekle=ekle)
    p.ornek_yukle("kurum_as")
    soru = [m for m in mesajlar if m[0] == "soru"]
    assert len(soru) == 1 and soru[0][2] == (
        f"Firma adınız ('{FIRMA}') müşteri listesinde yok. Örnek için kart açılsın mı?")
    assert istenen == [FIRMA] and p.musteri_id == 4 and p.alanlar["musteri"].text() == FIRMA
    assert p.olustur() is not None


def test_v_m_6_firma_listede_yoksa_hayir_musteri_bos_durum_satirinda_soylenir(app, mesajlar):
    p = _fpage(mesajlar, {}, soru=False, ekle=lambda ad: pytest.fail("kart açılmamalı"))
    p.ornek_yukle("kurum_as")
    assert p.musteri_id is None and p.alanlar["musteri"].text() == ""
    assert "müşteri listesinde yok" in p.lbl_durum.text() and "Müşteri boş" in p.lbl_durum.text()


def test_v_m_6_kart_acma_vazgecilir_ya_da_hata_olursa_musteri_bos(app, mesajlar):
    p = _fpage(mesajlar, {}, ekle=lambda ad: None)             # benzer soruda Vazgeç / hata: None
    p.ornek_yukle("kurum_as")
    assert p.musteri_id is None and "Müşteri boş" in p.lbl_durum.text()


def test_v_m_6_firma_adi_yoksa_musteri_bos_durum_satirinda_ayarlarda_tanimli_degil(app, mesajlar):
    p = _fpage(mesajlar, {5: _kart("X A.Ş.")}, firma_adi="  ", ekle=lambda ad: pytest.fail("açılmamalı"))
    p.ornek_yukle("kurum_as")
    assert p.musteri_id is None and p.alanlar["musteri"].text() == ""
    assert "Firma adı ayarlarda tanımlı değil" in p.lbl_durum.text()
    assert not [m for m in mesajlar if m[0] == "soru"]


def test_v_m_6_ornek_siparis_musteri_adi_koda_sabit_degil(app, mesajlar):
    """Başka firma adı → başka müşteri; örnek dosyadaki kurgusal ad hiç kullanılmaz."""
    p = _fpage(mesajlar, {2: _kart("DENEME TİCARET A.Ş.")}, firma_adi="Deneme Ticaret A.Ş.")
    p.ornek_yukle("ornek")
    assert p.musteri_id == 2 and ORNEK_AD not in p.alanlar["musteri"].text()


def test_v_m_6_serbest_metin_kipinde_firma_adi_yazilir_yoksa_bos_ve_not(app, mesajlar):
    p = ITPPage(mesaj=lambda *a: None, firma=firma_ayar)       # musteriler verilmedi
    p.ornek_yukle("kurum_as")
    assert p.alanlar["musteri"].text() == FIRMA
    q = ITPPage(mesaj=lambda *a: None, firma=lambda: Firma(""))
    q.ornek_yukle("kurum_as")
    assert q.alanlar["musteri"].text() == "" and "Firma adı ayarlarda tanımlı değil" in q.lbl_durum.text()


def _sartnameli(**kw):
    # 2026-12-07: varsayılan öneri yalnız müşterinin (kart 1) şartnamelerinden
    sart = {10: _sartname([_madde("m1", "et_kalinligi", "Boru şartı")], ad="Boru Şartı", rev_sira=1,
                          musteri_id=1)}
    return sart, _kart(ORNEK_AD, [{"kurum": "KURUM", "ad": "Boru Şartı"}], **kw)


# ── 2026-12-07 (V-5c4c-10): şartname tek müşteriye aittir ──
def _uc_musterili():
    """10: kart 1'in, 11: kart 2'nin, 12: müşterisiz şartname."""
    m = [_madde("m1", "et_kalinligi", "Boru şartı")]
    return {10: _sartname(m, ad="Bir", musteri_id=1), 11: _sartname(m, ad="İki", musteri_id=2),
            12: _sartname(m, ad="Bağsız")}


def test_musteri_yalniz_kendi_sartnameleri_secime_sunulur(app, mesajlar):
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD), 2: _kart("BAŞKA A.Ş.")}, _uc_musterili())
    _sec_musteri(p, 1)
    gorulen = []
    p._sartname_sec = lambda satirlar, mevcut: gorulen.append([s["id"] for s in satirlar])
    p.sartname_sec()
    assert gorulen == [[10]]


def test_musteri_secilmeden_sartname_secilemez(app, mesajlar):
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD)}, _uc_musterili())
    acildi = []
    p._sartname_sec = lambda satirlar, mevcut: acildi.append(1)
    p.sartname_sec()
    assert acildi == [] and mesajlar[-1][0] == "bilgi" and "Önce müşteriyi seçin" in mesajlar[-1][2]


def test_baska_musterinin_sartnamesi_secilirse_hata_pencere_yeniden(app, mesajlar):
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD), 2: _kart("BAŞKA A.Ş.")}, _uc_musterili())
    _sec_musteri(p, 1)
    cevaplar = [([{"id": 11, "gruplar": []}], False), None]
    p._sartname_sec = lambda satirlar, mevcut: cevaplar.pop(0)
    p.sartname_sec()
    assert cevaplar == [] and p.secim == []
    assert mesajlar[-1][0] == "hata" and "müşterisine ait olmayan" in mesajlar[-1][2]
    assert "İki" in mesajlar[-1][2]


def test_kayitli_yabanci_secim_okunur_uyarilir_penceresinde_isaretli(app, mesajlar, monkeypatch):
    """Önceki kurala göre kaydedilmiş başka müşterinin / müşterisiz seçimi: kayıt açılır, uyarı
    verilir; seçim penceresinde ⚠ ile işaretli (kaldırılabilir)."""
    from app.itp_page import SartnameSecDialog
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD)}, _uc_musterili())
    secim = [{"id": 11, "gruplar": []}, {"id": 10, "gruplar": []}, {"id": 12, "gruplar": []}]
    p.kaydi_yukle(dict(_taslak(1, ORNEK_AD), sartnameler=secim))
    assert p.secim == secim
    hatalar = [m for m in mesajlar if m[0] == "hata"]
    assert len(hatalar) == 1
    assert "KURUM / İki Rev.1; KURUM / Bağsız Rev.1." in hatalar[0][2] and "Bir" not in hatalar[0][2]
    gorulen = []

    def exec_(d):
        gorulen.extend(d.agac.topLevelItem(i).text(0) for i in range(d.agac.topLevelItemCount()))
        return 0
    monkeypatch.setattr(SartnameSecDialog, "exec", exec_)
    p.sartname_sec()
    assert gorulen[0].startswith("Bir")
    assert gorulen[1:] == ["⚠ İki Rev. 1 (bu siparişin müşterisine ait değil; kaldırın)",
                           "⚠ Bağsız Rev. 1 (bu siparişin müşterisine ait değil; kaldırın)"]


def test_kilitli_kayitta_yabanci_secim_uyarisi_yok(app, mesajlar):
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD)}, _uc_musterili())
    v = dict(_R.onayla(_taslak(1, ORNEK_AD), "05.11.2026", "", "kullanıcı", FIRMA, {}),
             sartnameler=[{"id": 11, "gruplar": []}])     # eski kurala göre onaylanmış seçim
    p.kaydi_yukle(v)
    assert [m for m in mesajlar if m[0] == "hata"] == []


def test_g4_varsayilan_sartname_onerisi_evet(app, mesajlar):
    sart, kart = _sartnameli()
    p = _mpage(mesajlar, {1: kart}, sart, soru=True)
    _sec_musteri(p, 1)
    sorular = [m for m in mesajlar if m[0] == "soru"]
    assert len(sorular) == 1 and ORNEK_AD in sorular[0][2]
    assert p.secim == [{"id": 10, "gruplar": []}] and "Boru Şartı" in p.lbl_sartname.text()


def test_g4_varsayilan_sartname_onerisi_hayir(app, mesajlar):
    sart, kart = _sartnameli()
    p = _mpage(mesajlar, {1: kart}, sart, soru=False)
    _sec_musteri(p, 1)
    assert p.secim == [] and p.musteri_id == 1


def test_g4_evette_mevcut_ayni_sartnamenin_gruplari_ve_ozel_kararlar_korunur(app, mesajlar):
    sart, kart = _sartnameli()
    p = _mpage(mesajlar, {1: kart}, sart, soru=True)
    p.secim = [{"id": 10, "gruplar": ["g1"]}, {"id": 99, "gruplar": []}]
    karar = {"satir": 1, "sutun": "kabul", "madde": None, "metin": "k"}
    ceviri = {"sutun": "kabul", "madde": [99, "m1"], "metin": "c"}
    p.siparis_ozel = [karar, ceviri]
    _sec_musteri(p, 1)
    assert p.secim == [{"id": 10, "gruplar": ["g1"]}]
    assert p.siparis_ozel == [karar]               # hücre kararı kalır, çıkan şartnamenin cevabı düşer


def test_g4_oneri_secimle_ayniysa_soru_yok(app, mesajlar):
    sart, kart = _sartnameli()
    p = _mpage(mesajlar, {1: kart}, sart, soru=True)
    p.secim = [{"id": 10, "gruplar": []}]
    _sec_musteri(p, 1)
    assert [m for m in mesajlar if m[0] == "soru"] == []


def test_g4_yururlukte_sartname_yoksa_durum_satirinda_bildirilir(app, mesajlar):
    __, kart = _sartnameli()
    p = _mpage(mesajlar, {1: kart}, {}, soru=True)             # kütüphanede yürürlükte şartname yok
    _sec_musteri(p, 1)
    assert [m for m in mesajlar if m[0] == "soru"] == [] and p.secim == []
    assert "yürürlükte değil" in p.lbl_durum.text() and "Boru Şartı" in p.lbl_durum.text()


def test_g4_kartta_varsayilan_yoksa_oneri_yok(app, mesajlar):
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD)}, {}, soru=True)
    _sec_musteri(p, 1)
    assert mesajlar == []


def _taslak(kid, ad):
    b, kalemler, __ = modul._ornek_siparis("kurum_as")
    return _R.kayit_kur("kp_ciplak", dataclasses.replace(b, musteri=ad), kalemler, musteri_id=kid)


def test_g4_yuklemede_taslak_adi_listeden_tazelenir_soru_sormaz(app, mesajlar):
    sart, kart = _sartnameli()
    p = _mpage(mesajlar, {1: dict(kart, ad="YENİ ÜNVAN A.Ş.")}, sart, soru=True)
    p.kaydi_yukle(_taslak(1, ORNEK_AD), olustur=False)
    assert p.musteri_id == 1 and p.alanlar["musteri"].text() == "YENİ ÜNVAN A.Ş."
    assert p.degisti                                            # kaydedilince kopya güncellenir
    assert [m for m in mesajlar if m[0] == "soru"] == [] and p.secim == []


def test_g4_yuklemede_ad_ayniysa_degisti_degil(app, mesajlar):
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD)})
    p.kaydi_yukle(_taslak(1, ORNEK_AD), olustur=False)
    assert p.musteri_id == 1 and not p.degisti


def test_g4_kilitli_kayitta_ekranda_guncel_ad_belge_kopyadan(app, mesajlar):
    """V-M-14 (eski test 'ad kopyadan gelir' superseded): ekranda güncel kart adı + belgede notu;
    belge (dokuman / kayıt) kayıttaki ad kopyasıyla kalır (S4)."""
    p = _mpage(mesajlar, {1: _kart("YENİ ÜNVAN A.Ş.")})
    v = _R.onayla(_taslak(1, ORNEK_AD), "05.11.2026", "", "kullanıcı", FIRMA, {})
    p.kaydi_yukle(v)
    assert p.musteri_id == 1 and p.salt_okunur
    assert p.alanlar["musteri"].text() == f"YENİ ÜNVAN A.Ş. (belgede: {ORNEK_AD})"
    assert p.dokuman.baslik.musteri == ORNEK_AD and v["baslik"]["musteri"] == ORNEK_AD


def test_v_m_14_kilitli_kayitta_ad_ayniysa_not_yok_kart_yoksa_kayittaki_ad(app, mesajlar):
    v = _R.onayla(_taslak(1, ORNEK_AD), "05.11.2026", "", "kullanıcı", FIRMA, {})
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD)})
    p.kaydi_yukle(v)
    assert p.alanlar["musteri"].text() == ORNEK_AD
    p = _mpage(mesajlar, {})                                  # kart silinmiş / yok
    p.kaydi_yukle(v)
    assert p.alanlar["musteri"].text() == ORNEK_AD


def test_g4_musterisiz_eski_taslak_acilinca_hata_yagmaz(app, mesajlar):
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD)})
    v = _taslak(None, "")
    v.pop("musteri_id", None)
    p.kaydi_yukle(v)
    assert mesajlar == [] and p.musteri_id is None and "Müşteri seçin" in p.lbl_durum.text()


def test_g4_durum_musteri_id_tasir(app, mesajlar):
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD)})
    _sec_musteri(p, 1)
    d = p.durum()
    q = _mpage(mesajlar, {1: _kart(ORNEK_AD)})
    q.durumu_yukle(d)
    assert q.musteri_id == 1 and q.alanlar["musteri"].text() == ORNEK_AD


def test_g4_sec_penceresi_yalniz_aktif_ve_tr_fold_arama(app):
    kartlar = {1: _kart("IŞIK ÇELİK LTD."), 2: _kart("ÖRNEK BORU A.Ş."),
               3: _kart("PASİF LTD.", durum="pasif")}
    d = modul.MusteriSecDialog(lambda: kartlar, secili=2)
    assert d.liste.count() == 2 and d.liste.item(0).text() == "IŞIK ÇELİK LTD."   # Türk alfabesi sırası
    assert d.sonuc() == 2                                      # mevcut seçim işaretli gelir
    d.arama.setText("ışık")                                    # ı/i eşdeğer (tr_fold)
    assert [d.liste.item(i).text() for i in range(d.liste.count()) if not d.liste.item(i).isHidden()] == [
        "IŞIK ÇELİK LTD."]
    d.arama.setText("yok-boyle")
    assert d.sonuc() is None or d.liste.currentItem().isHidden() is False


def test_g4_sec_penceresi_bos_liste_yonlendirir(app):
    d = modul.MusteriSecDialog(lambda: {}, yonet=lambda: None)
    assert d.liste.count() == 0 and "Kayıtlı müşteri yok" in d.lbl_bos.text()
    assert not d.btn_yonet.isHidden() and d.sonuc() is None


def test_g4_sec_penceresi_yonet_sonrasi_yenilenir(app):
    kartlar = {}
    d = modul.MusteriSecDialog(lambda: kartlar, yonet=lambda: kartlar.update({4: _kart("YENİ A.Ş.")}))
    d.btn_yonet.click()
    assert d.liste.count() == 1


def test_g4_sec_penceresi_yonet_yoksa_dugme_gizli(app):
    d = modul.MusteriSecDialog(lambda: {1: _kart("A A.Ş.")})
    assert d.btn_yonet.isHidden()


def test_ag_vk08_excel_onerilen_dosya_adinda_kontrol_karakteri_ve_uzunluk(sayfa, tmp_path, monkeypatch):
    import dataclasses
    istenen = {}
    monkeypatch.setattr(modul.QFileDialog, "getSaveFileName", staticmethod(
        lambda parent, baslik, varsayilan, filtre: istenen.update(ad=varsayilan) or ("", filtre)))
    sayfa.ornek_yukle()
    sayfa.olustur()
    sayfa.dokuman = dataclasses.replace(sayfa.dokuman, baslik=dataclasses.replace(
        sayfa.dokuman.baslik, dokuman_no="A\tB\nC\x00D" + "x" * 400))
    sayfa.excel_aktar()
    ad = istenen["ad"]
    assert not any(ord(c) < 32 for c in ad) and len(ad) <= 90 and ad.endswith(".xlsx")
    assert ad.startswith("A-B-C-Dxxx")



# ── O-1 / V-M-21 (2026-11-20): müşteri sorunu varsa Excel dosyası HİÇ yazılmaz ────────────────
def _aktarim_sayfasi(mesajlar, kartlar, aktarilan, tmp_path, monkeypatch):
    yol = tmp_path / "x.xlsx"
    monkeypatch.setattr(modul.QFileDialog, "getSaveFileName", lambda *a, **k: (str(yol), ""))
    p = ITPPage(mesaj=lambda tur, b, m: mesajlar.append((tur, b, m)) or (True if tur == "soru" else None),
                firma=firma_ayar, musteriler=lambda: kartlar, on_kaydet=lambda g: True,
                on_aktarim=lambda d, a: aktarilan.append(d) or True)
    p.ornek_yukle("kurum_as")
    _sec_musteri(p, 1)
    assert p.olustur() is not None
    p.degisti = False
    mesajlar.clear()
    return p, yol


def test_o1_aktif_musteride_aktarim_aynen_calisir(app, mesajlar, tmp_path, monkeypatch):
    aktarilan = []
    p, yol = _aktarim_sayfasi(mesajlar, {1: _kart(ORNEK_AD)}, aktarilan, tmp_path, monkeypatch)
    assert p.excel_aktar()
    assert yol.exists() and len(aktarilan) == 1
    assert [m[1] for m in mesajlar if m[0] == "bilgi"][0] == "Excel'e aktarıldı"


@pytest.mark.parametrize("durum", ["pasif", "silinmis"])
def test_o1_musteri_sorunu_varsa_dosya_yazilmaz_tek_hata(app, mesajlar, tmp_path, monkeypatch, durum):
    kartlar, aktarilan = {1: _kart(ORNEK_AD)}, []
    p, yol = _aktarim_sayfasi(mesajlar, kartlar, aktarilan, tmp_path, monkeypatch)
    if durum == "pasif":
        kartlar[1]["durum"] = "pasif"
    else:
        kartlar.clear()                                  # kart bu arada silindi
    assert p.excel_aktar() is None
    assert not yol.exists() and aktarilan == []
    assert len(mesajlar) == 1 and mesajlar[0][0] == "hata"
    assert not [m for m in mesajlar if "aktarıldı" in m[1]]


def test_o1_musterisiz_kayitta_dosya_yazilmaz(app, mesajlar, tmp_path, monkeypatch):
    kartlar, aktarilan = {1: _kart(ORNEK_AD)}, []
    p, yol = _aktarim_sayfasi(mesajlar, kartlar, aktarilan, tmp_path, monkeypatch)
    p.musteri_id = None
    assert p.excel_aktar() is None
    assert not yol.exists() and len(mesajlar) == 1 and mesajlar[0][0] == "hata"


# ── D-4 (2026-11-20): pasif müşterili taslak açılınca durum satırında uyarı ────────────────────
PASIF_UYARI = "Müşteri pasif; kaydetmek için aktif bir müşteri seçin."


def _pasif_taslak(mesajlar, kartlar, kid=1):
    b, kalemler, _ = modul._ornek_siparis("kurum_as")
    b = dataclasses.replace(b, musteri=kartlar[kid]["ad"])
    p = _mpage(mesajlar, kartlar)
    p.kaydi_yukle(R.kayit_kur("kp_ciplak", b, kalemler, musteri_id=kid))
    return p


def test_d4_pasif_musterili_taslakta_uyari_kayit_duzenlenebilir(app, mesajlar):
    p = _pasif_taslak(mesajlar, {1: _kart(ORNEK_AD, durum="pasif"), 2: _kart("BAŞKA A.Ş.")})
    assert PASIF_UYARI in p.lbl_durum.text()
    assert not p.salt_okunur and p.btn_musteri.isEnabled() and p.musteri_id == 1


def test_d4_aktif_musteriye_gecince_uyari_kalkar_ve_kaydedilebilir(app, mesajlar):
    p = _pasif_taslak(mesajlar, {1: _kart(ORNEK_AD, durum="pasif"), 2: _kart("BAŞKA A.Ş.")})
    _sec_musteri(p, 2)
    assert PASIF_UYARI not in p.lbl_durum.text()
    assert p.olustur() is not None and PASIF_UYARI not in p.lbl_durum.text()


def test_d4_uyari_baska_alan_duzenlenince_de_durur(app, mesajlar):
    p = _pasif_taslak(mesajlar, {1: _kart(ORNEK_AD, durum="pasif")})
    p.alanlar["proje"].setText("P9")
    assert PASIF_UYARI in p.lbl_durum.text()


def test_d4_aktif_musterili_taslakta_uyari_yok(app, mesajlar):
    p = _pasif_taslak(mesajlar, {1: _kart(ORNEK_AD)})
    assert PASIF_UYARI not in p.lbl_durum.text()


# ── V-M-20 + V-M-17 değişikliği (2026-11-20): firma adlı kart pasifse "Aktifleştirilsin mi?" ──────
def _apage(mesajlar, kartlar, soru=True, rol=None, aktiflestirilen=None):
    def aktiflestir(kid):
        (aktiflestirilen if aktiflestirilen is not None else []).append(kid)
        kartlar[kid]["durum"] = "aktif"
        return True
    return ITPPage(mesaj=lambda tur, b, m: mesajlar.append((tur, b, m)) or (soru if tur == "soru" else None),
                   firma=lambda: Firma(FIRMA), musteriler=lambda: kartlar, rol=rol,
                   musteri_aktiflestir=aktiflestir)


def test_v_m_20_pasif_firma_karti_evet_aktiflesir_ve_secilir(app, mesajlar):
    kartlar, aktiflesen = {7: _kart(FIRMA, durum="pasif")}, []
    p = _apage(mesajlar, kartlar, aktiflestirilen=aktiflesen)
    p.ornek_yukle("kurum_as")
    sorular = [m[2] for m in mesajlar if m[0] == "soru"]
    assert sorular == [f"'{FIRMA}' pasif. Aktifleştirilsin mi?"]
    assert aktiflesen == [7] and p.musteri_id == 7 and p.alanlar["musteri"].text() == FIRMA
    assert "pasif" not in p.lbl_durum.text()


def test_v_m_20_pasif_firma_karti_hayir_musteri_bos_kalir_durum_satiri_soyler(app, mesajlar):
    kartlar, aktiflesen = {7: _kart(FIRMA, durum="pasif")}, []
    p = _apage(mesajlar, kartlar, soru=False, aktiflestirilen=aktiflesen)
    p.ornek_yukle("kurum_as")
    assert aktiflesen == [] and kartlar[7]["durum"] == "pasif" and p.musteri_id is None
    assert "pasif; önce müşteri listesinden etkinleştirin" in p.lbl_durum.text()


def test_v_m_20_pasif_firma_karti_yetkisiz_rolde_soru_yok(app, mesajlar):
    kartlar, aktiflesen = {7: _kart(FIRMA, durum="pasif")}, []
    p = _apage(mesajlar, kartlar, rol=_K.OKUYUCU, aktiflestirilen=aktiflesen)
    p.ornek_yukle("kurum_as")
    assert not [m for m in mesajlar if m[0] == "soru"] and aktiflesen == [] and p.musteri_id is None
    assert "pasif; önce müşteri listesinden etkinleştirin" in p.lbl_durum.text()



# ── V-M-31 (2026-11-20): belgedeki müşteri adı ITP başına sorulur ──────────────────────────────
KURUM_B = "KURUM_B / ÖRNEK MÜHENDİSLİK"


def _sec_ozel(p, kid, cevap):
    sorulan = []
    p._musteri_sec = lambda secili: kid
    p._belge_adi_sor = lambda varsayilan, kart_adi: sorulan.append((varsayilan, kart_adi)) or cevap
    p.musteri_sec()
    return sorulan


def test_vm31_secince_belge_adi_sorulur_kart_adi_onceden_dolu(app, mesajlar):
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD)})
    assert _sec_ozel(p, 1, ORNEK_AD) == [(ORNEK_AD, ORNEK_AD)]
    assert p.musteri_id == 1 and p.musteri_ozel_ad is None              # kart adı: özel değil
    assert p.alanlar["musteri"].text() == ORNEK_AD and p.baslik_oku().musteri == ORNEK_AD


def test_vm31_ozel_ad_belgeye_girer_ekranda_kart_adi_ve_belgede_notu(app, mesajlar):
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD)})
    _sec_ozel(p, 1, "  KURUM_B /  ÖRNEK MÜHENDİSLİK ")
    assert p.musteri_ozel_ad == KURUM_B and p.baslik_oku().musteri == KURUM_B
    assert p.alanlar["musteri"].text() == f"{ORNEK_AD} (belgede: {KURUM_B})"
    p.ornek_yukle("kurum_as")                                  # V-M-6: örnek siparişte soru yok
    assert p.musteri_ozel_ad is None and p.musteri_id is None


def test_vm31_soru_vazgecilir_ya_da_bos_cevapta_secim_degismez(app, mesajlar):
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD), 2: _kart("BAŞKA A.Ş.")})
    _sec_ozel(p, 1, KURUM_B)
    _sec_ozel(p, 2, None)                                               # vazgeç
    assert p.musteri_id == 1 and p.musteri_ozel_ad == KURUM_B
    _sec_ozel(p, 2, "   ")                                              # boş: hata, değişmez
    assert p.musteri_id == 1 and p.musteri_ozel_ad == KURUM_B
    assert mesajlar[-1][0] == "hata" and "boş olamaz" in mesajlar[-1][2]


def test_vm31_belge_adi_dugmesi_sonradan_degistirir(app, mesajlar):
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD)})
    assert not p.btn_belge_adi.isHidden() and not p.btn_belge_adi.isEnabled()   # müşteri yok
    _sec_ozel(p, 1, ORNEK_AD)
    assert p.btn_belge_adi.isEnabled()
    sorulan = []
    p._belge_adi_sor = lambda v, k: sorulan.append((v, k)) or KURUM_B
    p.degisti = False
    p.belge_adi_duzenle()
    assert sorulan == [(ORNEK_AD, ORNEK_AD)] and p.musteri_ozel_ad == KURUM_B and p.degisti
    p._belge_adi_sor = lambda v, k: sorulan.append((v, k)) or ORNEK_AD    # kart adına dönüş
    p.belge_adi_duzenle()
    assert sorulan[-1] == (KURUM_B, ORNEK_AD) and p.musteri_ozel_ad is None
    assert p.baslik_oku().musteri == ORNEK_AD


def test_vm31_belge_adi_degismeden_tamam_hicbir_sey_yapmaz(app, mesajlar):
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD)})
    _sec_ozel(p, 1, KURUM_B)
    p.musteri_ozel_ad = "kurum_b / örnek mühendislik"            # eski küçük harfli özel ad (kural öncesi kayıt)
    p._belge_adi_sor = lambda v, k: v                          # kullanıcı varsayılanı değiştirmeden Tamam
    p.degisti = False
    p.belge_adi_duzenle()
    assert p.musteri_ozel_ad == "kurum_b / örnek mühendislik" and not p.degisti


def test_vm31_belge_adi_dugmesi_okuyucuda_ve_serbest_kipte_yok(app, mesajlar, sayfa):
    assert sayfa.btn_belge_adi.isHidden()
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD)}, rol=_K.OKUYUCU)
    assert p.btn_belge_adi.isHidden() or not p.btn_belge_adi.isEnabled()


def test_vm31_ozel_adli_taslak_yuklenince_ad_tazelenmez_durum_tasinir(app, mesajlar):
    from app.itp import kayit as R
    kartlar = {1: _kart("YENİ KART ADI")}
    p = _mpage(mesajlar, kartlar)
    _sec_ozel(p, 1, KURUM_B)
    v = R.kayit_kur("kp_ciplak", p.baslik_oku(), [], musteri_id=1, musteri_ozel_ad=KURUM_B)
    q = _mpage(mesajlar, kartlar)
    q.kaydi_yukle(v, olustur=False)
    assert q.musteri_ozel_ad == KURUM_B and q.baslik_oku().musteri == KURUM_B and not q.degisti
    assert q.alanlar["musteri"].text() == f"YENİ KART ADI (belgede: {KURUM_B})"
    r = _mpage(mesajlar, kartlar)
    r.durumu_yukle(q.durum())
    assert r.musteri_ozel_ad == KURUM_B and r.baslik_oku().musteri == KURUM_B


def test_vm31_kurum_as_kurali_kart_adina_bakar(app, mesajlar, monkeypatch):
    gorulen = []
    monkeypatch.setattr(modul, "basinc_iki_ondalik",
                        lambda secim, kayitlar, musteri: gorulen.append(musteri) or False)
    p = _mpage(mesajlar, {1: _kart("KURUM_AŞ A.Ş.")})
    p.ornek_yukle("kurum_as")
    _sec_ozel(p, 1, "BORU HATLARI İLE PETROL TAŞIMA A.Ş.")
    p.olustur()
    assert gorulen[-1] == "KURUM_AŞ A.Ş."


def test_vm32_belge_adi_sorusu_buyuk_harf_ve_kart_adi_kuralini_dogru_anlatir(app, mesajlar, monkeypatch):
    p = _mpage(mesajlar, {1: _kart(ORNEK_AD)})
    gorulen = []
    monkeypatch.setattr(modul.QInputDialog, "getText", staticmethod(
        lambda parent, baslik, etiket, text="": gorulen.append(etiket) or (text, True)))
    assert p._belge_adi_sor(ORNEK_AD, ORNEK_AD) == ORNEK_AD
    assert "Her kelime büyük harfle başlatılır (" in gorulen[0]
    assert "Yalnız büyük/küçük harf farkı kart adı sayılır" in gorulen[0]
    assert "farklı bir ad belgeye yazılır" in gorulen[0] and ORNEK_AD in gorulen[0]
    assert "kısaltmaları büyük harfle yazın, ör. KURUM_B" in gorulen[0] and "aynen" not in gorulen[0]
    assert "farklı yazarsanız" not in gorulen[0]


def test_ek1_yasak_kontrol_karakteri_mesaj_verir_dosya_yazilmaz(sayfa, mesajlar, tmp_path, monkeypatch):
    """Başlıkta \x0b gibi karakter: program düşmez (yakalanmayan hata yok), tek hata mesajı, dosya yok."""
    hedef = tmp_path / "cikti.xlsx"
    monkeypatch.setattr(modul.QFileDialog, "getSaveFileName",
                        staticmethod(lambda p, b, v, f: (str(hedef), f)))
    sayfa.ornek_yukle()
    sayfa.alanlar["dokuman_no"].setText("A\x0bB")
    sayfa.olustur()
    mesajlar.clear()
    assert sayfa.excel_aktar() is None
    assert len(mesajlar) == 1 and mesajlar[0][0] == "hata" and "görünmez karakter" in mesajlar[0][2]
    assert not hedef.exists()


# ── B-O1 (2026-11-23): tema/dil geçişinde «Belge adı…» düğmesi ve müşteri alanı tazelenir ─────
def test_bo1_tema_gecisinde_belge_adi_dugmesi_ve_alan_ayni_kalir(app, mesajlar):
    kartlar = {1: _kart("ABC İNŞAAT A.Ş.")}
    p = _mpage(mesajlar, kartlar)
    _sec_ozel(p, 1, KURUM_B)
    p.alanlar["proje"].setText("yarım")
    p.degisti = True
    assert p.btn_belge_adi.isEnabled()
    q = _mpage(mesajlar, kartlar)
    q.durumu_yukle(p.durum())
    assert q.btn_belge_adi.isEnabled() and q.musteri_id == 1 and q.musteri_ozel_ad == KURUM_B
    assert q.alanlar["musteri"].text() == p.alanlar["musteri"].text()
    assert q.alanlar["proje"].text() == "yarım" and q.degisti


def test_bo1_dil_degisince_belgede_notu_yeni_dilde(app, mesajlar):
    from app import dil
    kartlar = {1: _kart("ABC İNŞAAT A.Ş.")}
    p = _mpage(mesajlar, kartlar)
    _sec_ozel(p, 1, KURUM_B)
    assert "(belgede: " in p.alanlar["musteri"].text()
    d = p.durum()
    dil.ayarla("en")
    try:
        q = _mpage(mesajlar, kartlar)
        q.durumu_yukle(d)
        assert q.alanlar["musteri"].text() == f"ABC İNŞAAT A.Ş. (in the document: {KURUM_B})"
        assert q.musteri_ozel_ad == KURUM_B
    finally:
        dil.ayarla("tr")


def test_bo1_yeni_form_ve_musterisiz_durum(app, mesajlar):
    kartlar = {1: _kart("ABC İNŞAAT A.Ş.")}
    p = _mpage(mesajlar, kartlar)
    _sec_musteri(p, 1)
    q = _mpage(mesajlar, kartlar)
    assert not q.btn_belge_adi.isEnabled()
    q.durumu_yukle(p.durum())                   # yeni form, müşteri seçili: düğme etkin
    assert q.btn_belge_adi.isEnabled()
    p._musteri_ata(None)
    r = _mpage(mesajlar, kartlar)
    r._musteri_ata(1)                           # düğme etkin iken müşterisiz durum yüklenir
    assert r.btn_belge_adi.isEnabled()
    r.durumu_yukle(p.durum())
    assert not r.btn_belge_adi.isEnabled() and r.musteri_id is None


def test_bo1_tazeleme_olusturulmus_dokumani_bozmaz(app, mesajlar):
    kartlar = {1: _kart("ABC İNŞAAT A.Ş.")}
    p = _mpage(mesajlar, kartlar)
    p.ornek_yukle()
    _sec_ozel(p, 1, KURUM_B)
    assert p.olustur() is not None
    d = p.durum()
    q = _mpage(mesajlar, kartlar)
    q.durumu_yukle(d)
    assert q.dokuman is not None and q.btn_excel.isEnabled()


def test_sablon_secenekleri_sabit_sira_ve_ad():
    """Doğrulama DÜŞÜK-3: görünen adlar olustur.SABLON_GORUNEN'e taşındı; masaüstü listesi aynı kalmalı."""
    assert SABLON_SECENEKLERI == (("ITP (EN)", "itp_en"), ("Kalite Planı – çıplak boru (TR)", "kp_ciplak"),
                                  ("Kalite Planı – kaplama (TR)", "kp_kaplama"))


# ── Plan 5c-4b: sayısal çakışma sorusu (asgari pencere; ayrıntılısı 5c-4c) ──
def _sayisal_madde(id_, eksi, kaynak="Md. 5.2"):
    return {"id": id_, "kontrol": "et_kalinligi", "grup": "", "kaynak": kaynak, "tur": "sayisal",
            "kriter": "et", "birim": "mm", "eksi": eksi}


def _iki_sayisal(mesajlar):
    k = {1: _sartname([_sayisal_madde("a", 0.1)]),
         2: _sartname([_sayisal_madde("b", 0.04, "Md. 3")], ad="İkinci")}
    p = _kayitli_sayfa(mesajlar, k)
    _sec(p, [{"id": 1, "gruplar": []}, {"id": 2, "gruplar": []}])
    return p


def test_5c4b_sayisal_cakisma_cevabi_siparise_yazilir(app, mesajlar):
    p = _iki_sayisal(mesajlar)
    sorular = []
    p._sayisal_sor = lambda s: sorular.append(s) or s.varsayilan
    d = p.olustur()
    assert d is not None and len(sorular) == 1 and sorular[0].varsayilan == 1   # sıkı olan
    assert p.siparis_ozel[0]["deger"] == {"madde": [2, "b"]} and p.degisti
    oge = next(o for o in _agac_ogeleri(p) if o.text(1) == "Et kalınlığı")
    assert oge.text(0).startswith("✔") and "Ş.5 Md. 3" in oge.toolTip(1)
    p._sayisal_sor = lambda s: pytest.fail("cevaplanmış soru yeniden soruldu")
    assert p.olustur() is not None


def test_5c4b_sayisal_cakisma_vazgecilirse_dokuman_yok(app, mesajlar):
    p = _iki_sayisal(mesajlar)
    p._sayisal_sor = lambda s: None
    assert p.olustur() is None and p.dokuman is None and p.siparis_ozel == []
    assert mesajlar[-1][0] == "hata"


# ── Plan 5c-4c: sayısal çakışma penceresi sayfaya bağlandı; önizleme notları ──
def test_5c4c_kendi_degerim_cevabi_siparise_yazilir(app, mesajlar):
    p = _iki_sayisal(mesajlar)
    sorular = []
    p._sayisal_sor = lambda s: sorular.append(s) or {"eksi": 0.05, "birim": "mm"}
    d = p.olustur()
    assert d is not None and len(sorular) == 1
    o = p.siparis_ozel[0]
    assert o["deger"] == {"eksi": 0.05, "birim": "mm"} and o["madde"] is None and p.degisti
    assert o["kalem"]["D"] > 0 and o["kalem"]["grade"]
    assert any("sipariş kararı geçerli" in n.metin for n in d.notlar)
    oge = next(o for o in _agac_ogeleri(p) if o.text(1) == "Et kalınlığı")
    assert "Sipariş kararı" in oge.toolTip(1)
    p._sayisal_sor = lambda s: pytest.fail("cevaplanmış soru yeniden soruldu")
    assert p.olustur() is not None


def test_5c4c_gercek_pencere_aday_ya_da_kendi_deger_dondurur(app, mesajlar, monkeypatch):
    p = _iki_sayisal(mesajlar)
    sorular = []
    p._sayisal_sor = lambda s: sorular.append(s) or s.varsayilan
    assert p.olustur() is not None
    del p._sayisal_sor                                  # gerçek yöntem
    soru = sorular[0]
    monkeypatch.setattr(modul.SayisalCakismaDialog, "exec", lambda self: (self._tamam(), 1)[1])
    assert p._sayisal_sor(soru) == soru.varsayilan == 1

    def kendi(self):
        self.rad_kendi.setChecked(True)
        self.ed_eksi.setText("0,05")
        self._tamam()
        return 1
    monkeypatch.setattr(modul.SayisalCakismaDialog, "exec", kendi)
    assert p._sayisal_sor(soru) == {"eksi": 0.05, "birim": "mm"}
    monkeypatch.setattr(modul.SayisalCakismaDialog, "exec", lambda self: 0)
    assert p._sayisal_sor(soru) is None


def test_5c4c_notlar_dugumu_aralik_disi(app, mesajlar):
    m = dict(_sayisal_madde("a", 0.1), et_aralik=[200.0, 300.0])
    p = _kayitli_sayfa(mesajlar, {1: _sartname([m])})
    _sec(p, [{"id": 1, "gruplar": []}])
    assert p.olustur() is not None
    notlar = [o for o in _agac_ogeleri(p) if o.text(1) == "aralık dışı"]
    assert len(notlar) == 1 and "Md. 5.2" in notlar[0].text(2)


# ── 3rd Party / müşteri denetim kodu (spec 2026-12-01 §5) ──
def _olusmus_itp(mesajlar):
    p = ITPPage(mesaj=lambda tur, b, m: mesajlar.append((tur, b, m)) or True, firma=firma_ayar)
    p.ornek_yukle("ornek")
    p.cmb_sablon.setCurrentIndex(p.cmb_sablon.findData("itp_en"))
    p.olustur()
    return p


def test_3p_duzeltme_sutunlari_kpde_musteri_yok():
    from app.itp_page import DUZELTME_SUTUNLARI, duzeltme_sutunlari
    assert DUZELTME_SUTUNLARI[-2:] == ("denetim_ucuncu", "denetim_musteri")
    assert "karakteristik" not in DUZELTME_SUTUNLARI
    assert duzeltme_sutunlari("ITP") == DUZELTME_SUTUNLARI
    assert "denetim_musteri" not in duzeltme_sutunlari("KP")
    assert "denetim_ucuncu" in duzeltme_sutunlari("KP")


def test_3p_itp_ucuncu_taraf_kaydedilir_ve_agacta_gorunur(app, mesajlar):
    p = _olusmus_itp(mesajlar)
    s = _satirlar(p.dokuman, "et_kalinligi")[0]
    p.tree.setCurrentItem(_satir_ogesi(p, s.karakteristik))
    p._duzelt_sor = lambda satir, mevcut: ("denetim_ucuncu", "W/R")
    p.hucre_duzelt()
    o = p.siparis_ozel[-1]
    assert (o["sutun"], o["metin"], o["satir"], o["sira"]) == (
        "denetim_ucuncu", {"tr": "W/R", "en": "W/R"}, s.karakteristik, 0)
    yeni = _satirlar(p.dokuman, "et_kalinligi")[0]
    assert yeni.denetim.ucuncu_taraf == "W/R"
    assert _satir_ogesi(p, s.karakteristik).text(3) == f"{s.denetim.firma} · W/R · —"


def test_3p_kp_agacta_yalniz_ucuncu_taraf(app, mesajlar):
    p = _olusmus_kp(mesajlar)
    p.tree.setCurrentItem(_satir_ogesi(p, "Et kalınlığı"))
    gorulen = []
    p._duzelt_sor = lambda satir, mevcut: gorulen.append(mevcut) or ("denetim_ucuncu", "H")
    p.hucre_duzelt()
    assert _satir_ogesi(p, "Et kalınlığı").text(3) == "H"
    p.tree.setCurrentItem(_satir_ogesi(p, "Et kalınlığı"))   # önizleme yenilenince seçim kalkar
    p._duzelt_sor = lambda satir, mevcut: gorulen.append(mevcut) or ("denetim_ucuncu", None)
    p.hucre_duzelt()
    assert gorulen[1] == {"denetim_ucuncu": "H"}
    assert _satir_ogesi(p, "Et kalınlığı").text(3) == ""
    assert not any(o["sutun"] == "denetim_ucuncu" for o in p.siparis_ozel)


def test_3p_pencere_kodu_normaller_gecersizi_reddeder(app, mesajlar):
    from app.itp_page import HucreDuzeltDialog, duzeltme_sutunlari
    p = _olusmus_itp(mesajlar)
    satir = _satirlar(p.dokuman, "et_kalinligi")[0]
    d = HucreDuzeltDialog(satir, {}, None, duzeltme_sutunlari("ITP"))
    assert d.lbl_kod.isHidden()                            # ilk sütun kabul
    d.cmb_sutun.setCurrentIndex(d.cmb_sutun.findData("denetim_ucuncu"))
    assert not d.lbl_kod.isHidden() and "SW" in d.lbl_kod.text()
    d.ed_metin.setPlainText("M")
    d._tamam()
    assert d.sonuc is None and "M" in d.lbl_uyari.text()
    d.ed_metin.setPlainText("r/w")
    d._tamam()
    assert d.sonuc == ("denetim_ucuncu", "W/R")


def test_3p_pencere_ayni_kod_yazilmaz(app, mesajlar):
    from app.itp_page import HucreDuzeltDialog, duzeltme_sutunlari
    p = _olusmus_itp(mesajlar)
    satir = _satirlar(p.dokuman, "et_kalinligi")[0]
    d = HucreDuzeltDialog(satir, {"denetim_ucuncu": "W/R"}, None, duzeltme_sutunlari("ITP"))
    d.cmb_sutun.setCurrentIndex(d.cmb_sutun.findData("denetim_ucuncu"))
    d.ed_metin.setPlainText("w, r")                        # normallenince aynı
    d._tamam()
    assert d.sonuc is None and d.result() == 0


def test_3p_kp_penceresinde_musteri_secenegi_yok(app, mesajlar):
    from app.itp_page import HucreDuzeltDialog, duzeltme_sutunlari
    p = _olusmus_kp(mesajlar)
    d = HucreDuzeltDialog(_satirlar(p.dokuman, "et_kalinligi")[0], {}, None, duzeltme_sutunlari("KP"))
    assert d.cmb_sutun.findData("denetim_musteri") == -1
    assert d.cmb_sutun.findData("denetim_ucuncu") >= 0


def test_3p_agac_dort_sutun(app, mesajlar):
    p = _olusmus_itp(mesajlar)
    assert p.tree.columnCount() == 4
    assert p.tree.headerItem().text(3) == "Denetim"


# ── kod partisi H: sipariş geneli denetim kodu, KP'de iki sütun (V-3P-1 d, V-3P-6) ──
def test_3p_kp_duzeltme_sutunlari_isaretliyse_musteri_de_var():
    from app.itp_page import duzeltme_sutunlari
    assert "denetim_musteri" not in duzeltme_sutunlari("KP")
    assert "denetim_musteri" in duzeltme_sutunlari("KP", True)
    assert duzeltme_sutunlari("ITP", False) == duzeltme_sutunlari("ITP", True)


def test_3p_ayar_penceresi_itp_iki_alan_normaller(app):
    from app.itp_page import DenetimAyarDialog
    d = DenetimAyarDialog("ITP", ("", "", False))
    assert d.chk_kp.isHidden() and d.ed_ucuncu.isEnabled() and d.ed_musteri.isEnabled()
    d.ed_ucuncu.setText("r/w")
    d.ed_musteri.setText("h")
    d._tamam()
    assert d.sonuc == ("W/R", "H", False)


def test_3p_ayar_penceresi_gecersiz_kod_reddedilir(app):
    from app.itp_page import DenetimAyarDialog
    d = DenetimAyarDialog("ITP", ("", "", False))
    d.ed_ucuncu.setText("M")
    d._tamam()
    assert d.sonuc is None and "M" in d.lbl_uyari.text()


def test_3p_ayar_penceresi_kp_kutu_isaretlenmeden_alanlar_kapali(app):
    from app.itp_page import DenetimAyarDialog
    d = DenetimAyarDialog("KP", ("", "", False))
    assert not d.chk_kp.isHidden() and not d.ed_ucuncu.isEnabled() and not d.ed_musteri.isEnabled()
    d.chk_kp.setChecked(True)
    assert d.ed_ucuncu.isEnabled() and d.ed_musteri.isEnabled()
    d.ed_ucuncu.setText("w")
    d._tamam()
    assert d.sonuc == ("W", "", True)
    d2 = DenetimAyarDialog("KP", ("W", "H", True))
    d2._onay = lambda metin: True                  # dolu kodlarda onay sorulur (inceleme DÜŞÜK-1)
    d2.chk_kp.setChecked(False)
    d2._tamam()
    assert d2.sonuc == ("", "", False)


def test_3p_sayfa_itp_varsayilan_kodu_tum_satirlara_ve_agaca(app, mesajlar):
    from app.itp import denetim_kodu as DK
    p = _olusmus_itp(mesajlar)
    p._denetim_ayar_sor = lambda format, mevcut: ("W/R", "H", False)
    p.denetim_ayar_duzenle()
    assert DK.ayar_oku(p.siparis_ozel) == ("W/R", "H", False)
    s = _satirlar(p.dokuman, "et_kalinligi")[0]
    assert _satir_ogesi(p, s.karakteristik).text(3) == f"{s.denetim.firma} · W/R · H"
    # satır istisnası varsayılanı yalnız o satırda ezer
    p.tree.setCurrentItem(_satir_ogesi(p, s.karakteristik))
    p._duzelt_sor = lambda satir, mevcut: ("denetim_ucuncu", "R")
    p.hucre_duzelt()
    assert _satir_ogesi(p, s.karakteristik).text(3) == f"{s.denetim.firma} · R · H"
    diger = _satirlar(p.dokuman, "ovalite")[0]
    assert _satir_ogesi(p, diger.karakteristik).text(3) == f"{diger.denetim.firma} · W/R · H"


def test_3p_sayfa_ayar_kaldirilinca_girdi_silinir(app, mesajlar):
    from app.itp import denetim_kodu as DK
    p = _olusmus_itp(mesajlar)
    p._denetim_ayar_sor = lambda format, mevcut: ("W", "", False)
    p.denetim_ayar_duzenle()
    gorulen = []
    p._denetim_ayar_sor = lambda format, mevcut: gorulen.append(mevcut) or ("", "", False)
    p.denetim_ayar_duzenle()
    assert gorulen == [("W", "", False)]
    assert DK.ayar_oku(p.siparis_ozel) is None


def test_3p_sayfa_kp_sutunlar_eklenince_agac_ve_pencere(app, mesajlar):
    p = _olusmus_kp(mesajlar)
    gorulen = []
    p._denetim_ayar_sor = lambda format, mevcut: gorulen.append(format) or ("W", "H", True)
    p.denetim_ayar_duzenle()
    assert gorulen == ["KP"] and p.dokuman.kp_denetim_sutunlari
    assert _satir_ogesi(p, "Et kalınlığı").text(3) == "W · H"
    p.tree.setCurrentItem(_satir_ogesi(p, "Et kalınlığı"))
    secenekler = []
    p._duzelt_sor = lambda satir, mevcut: secenekler.append(mevcut) or ("denetim_musteri", "R")
    p.hucre_duzelt()
    assert _satir_ogesi(p, "Et kalınlığı").text(3) == "W · R"


def test_3p_sayfa_kp_pencere_sutunlari_isarete_gore(app, mesajlar, monkeypatch):
    import app.itp_page as modul
    p = _olusmus_kp(mesajlar)
    p._denetim_ayar_sor = lambda format, mevcut: ("", "", True)
    p.denetim_ayar_duzenle()
    gorulen = []
    class Sahte(modul.HucreDuzeltDialog):
        def exec(self):
            gorulen.append([self.cmb_sutun.itemData(i) for i in range(self.cmb_sutun.count())])
            return 0
    monkeypatch.setattr(modul, "HucreDuzeltDialog", Sahte)
    p.tree.setCurrentItem(_satir_ogesi(p, "Et kalınlığı"))
    p.hucre_duzelt()
    assert "denetim_musteri" in gorulen[0] and "denetim_ucuncu" in gorulen[0]


def test_3p_sayfa_denetim_dugmesi_salt_okunurda_gizli(app, mesajlar):
    p = ITPPage(mesaj=lambda tur, b, m: mesajlar.append((tur, b, m)) or True, firma=firma_ayar)
    p.salt_okunur = True
    p._denetim_ayar_sor = lambda format, mevcut: pytest.fail("pencere açılmamalı")
    p.denetim_ayar_duzenle()


def test_3p_ayar_penceresi_itp_kp_isaretini_korur(app):
    from app.itp_page import DenetimAyarDialog
    d = DenetimAyarDialog("ITP", ("", "", True))
    d.ed_ucuncu.setText("W")
    d._tamam()
    assert d.sonuc == ("W", "", True)


def test_3p_ayar_penceresi_kp_isaret_kaldirma_dolu_kodlarda_onay_ister(app):
    from app.itp_page import DenetimAyarDialog
    sorulan = []
    d = DenetimAyarDialog("KP", ("W", "H", True))
    d._onay = lambda metin: sorulan.append(metin) or False
    d.chk_kp.setChecked(False)
    d._tamam()
    assert len(sorulan) == 1 and d.sonuc is None          # Hayır: pencere açık, hiçbir şey silinmedi
    d._onay = lambda metin: True
    d._tamam()
    assert d.sonuc == ("", "", False)
    d2 = DenetimAyarDialog("KP", ("", "", True))           # boş kodlarda soru yok
    d2._onay = lambda metin: pytest.fail("soru sorulmamalı")
    d2.chk_kp.setChecked(False)
    d2._tamam()
    assert d2.sonuc == ("", "", False)


def test_3p_sayfa_ayar_olustur_basarisizsa_geri_alinir(app, mesajlar):
    from app.itp import denetim_kodu as DK
    p = _olusmus_itp(mesajlar)
    onceki = list(p.siparis_ozel)
    p.degisti = False
    p._denetim_ayar_sor = lambda format, mevcut: ("W", "", False)
    p.olustur = lambda: None
    p.denetim_ayar_duzenle()
    assert p.siparis_ozel == onceki and DK.ayar_oku(p.siparis_ozel) is None and not p.degisti


def test_3p_hucre_penceresi_denetim_yok_secenegi(app, mesajlar):
    from app.itp_page import HucreDuzeltDialog, duzeltme_sutunlari
    p = _olusmus_itp(mesajlar)
    satir = _satirlar(p.dokuman, "et_kalinligi")[0]
    d = HucreDuzeltDialog(satir, {}, None, duzeltme_sutunlari("ITP"))
    assert d.chk_yok.isHidden()                              # ilk sütun kabul
    d.cmb_sutun.setCurrentIndex(d.cmb_sutun.findData("denetim_ucuncu"))
    assert not d.chk_yok.isHidden() and not d.chk_yok.isChecked()
    d.ed_metin.setPlainText("")                              # yalnız boş metin hâlâ reddedilir
    d._tamam()
    assert d.sonuc is None
    d.chk_yok.setChecked(True)
    assert not d.ed_metin.isEnabled()
    d._tamam()
    assert d.sonuc == ("denetim_ucuncu", "")
    d2 = HucreDuzeltDialog(satir, {"denetim_ucuncu": ""}, None, duzeltme_sutunlari("ITP"))
    d2.cmb_sutun.setCurrentIndex(d2.cmb_sutun.findData("denetim_ucuncu"))
    assert d2.chk_yok.isChecked()                            # kayıtlı boş istisna işaretli gelir
    d2.chk_yok.setChecked(False)
    d2.ed_metin.setPlainText("W")
    d2._tamam()
    assert d2.sonuc == ("denetim_ucuncu", "W")


def test_3p_sayfa_denetim_yok_varsayilani_uygulamaz_kaldirinca_doner(app, mesajlar):
    p = _olusmus_itp(mesajlar)
    p._denetim_ayar_sor = lambda format, mevcut: ("W", "", False)
    p.denetim_ayar_duzenle()
    s = _satirlar(p.dokuman, "et_kalinligi")[0]
    p.tree.setCurrentItem(_satir_ogesi(p, s.karakteristik))
    p._duzelt_sor = lambda satir, mevcut: ("denetim_ucuncu", "")
    p.hucre_duzelt()
    assert _satir_ogesi(p, s.karakteristik).text(3) == f"{s.denetim.firma} · — · —"
    p.tree.setCurrentItem(_satir_ogesi(p, s.karakteristik))
    gorulen = []
    p._duzelt_sor = lambda satir, mevcut: gorulen.append(mevcut) or ("denetim_ucuncu", None)
    p.hucre_duzelt()
    assert gorulen == [{"denetim_ucuncu": ""}]
    assert _satir_ogesi(p, s.karakteristik).text(3) == f"{s.denetim.firma} · W · —"


def test_o6_olusturma_basarisizsa_denetim_ayari_uygulanmadi_denir(app, mesajlar):
    """O-6 (2026-12-09 denetim): olustur() başarısızsa ayar geri alınır ve kullanıcıya söylenir
    (yeni pencere yok; durum satırı)."""
    from app.itp import denetim_kodu as DK
    p = _olusmus_itp(mesajlar)
    p.olustur = lambda: None                          # ör. eksik satırlı taslak
    n = len(mesajlar)
    p._denetim_ayar_sor = lambda format, mevcut: ("W", "", False)
    p.denetim_ayar_duzenle()
    assert DK.ayar_oku(p.siparis_ozel) is None and len(mesajlar) == n
    assert "Denetim ayarı uygulanmadı" in p.lbl_durum.text()


def test_d6_mandrel_kesirli_sinir_tam_sayi_ust_siniri_acik(app, mesajlar, monkeypatch):
    """D-6 (2026-12-09 denetim): kesirli sınır (450,5) getInt'e örtük budanmadan verilmez; en çok
    tam değer (450) açıkça int olarak verilir, etiket tam sayı olduğunu söyler (V-KP-92)."""
    import app.itp_page as IP
    from app.itp.yer_tutucu import MandrelSorusu
    soru = MandrelSorusu(1, 200.0, 10.0, "X65M", 450.5, None)
    assert soru.sinir == 450.5
    p = _olusmus_itp(mesajlar)
    monkeypatch.setattr(IP.QInputDialog, "getItem",
                        staticmethod(lambda w, b, e, liste, *a: (liste[2], True)))
    cagri = []
    monkeypatch.setattr(IP.QInputDialog, "getInt",
                        staticmethod(lambda w, b, e, *a: cagri.append((e, *a)) or (450, True)))
    assert p._mandrel_sor(soru) == ("deger", 450)
    etiket, varsayilan, en_az, en_cok = cagri[0]
    assert (varsayilan, en_az, en_cok) == (450, 1, 450) and type(en_cok) is int
    assert "450,5" in etiket and "tam sayı" in etiket
