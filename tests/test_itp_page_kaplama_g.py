# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Kod partisi G (Plan 7 G10): masaüstü kalem tablosunda Kaplama Standardı sütunu (V-5c4d-1 =
V-P7-1), DN sütunu, epoksi µm kat hücresi, genel uyarılar; Excel genel bilgi FBE(350µm).
Beklenen değerler kaplama.py yardımcılarından (veri) okunur; değer uydurulmaz."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import dataclasses  # noqa: E402

import openpyxl  # noqa: E402
import pytest  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import itp_page as M  # noqa: E402
from app.firma import Firma  # noqa: E402
from app.itp import kaplama as KAPL  # noqa: E402
from app.itp.dokuman import Kalem  # noqa: E402
from app.itp.excel import excel_yaz  # noqa: E402
from app.itp.olustur import olustur  # noqa: E402
from app.sayi_yazim import sayi_yaz  # noqa: E402

FIRMA = "ÖRNEK FİRMA"
DIN = "DIN 30670-1"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def mesajlar():
    return []


@pytest.fixture
def sayfa(app, mesajlar):
    return M.ITPPage(mesaj=lambda tur, b, m: mesajlar.append((tur, b, m)),
                     firma=lambda: Firma(FIRMA))


def satir(p, kaplama, D="323,9", t="7,9"):
    p.table.item(0, M.C_D).setText(D)
    p.table.item(0, M.C_T).setText(t)
    p.table.item(0, M.C_BOY).setText("12")
    p.table.item(0, M.C_MIKTAR).setText("100")
    p.table.cellWidget(0, M.C_KAPLAMA).setCurrentText(kaplama)


def std_sec(p, std):
    cb = p.table.cellWidget(0, M.C_STANDART)
    cb.setCurrentIndex(cb.findData(std))


def metin(p, c):
    return p.table.item(0, c).text()


def duzenlenir(p, c):
    return bool(p.table.item(0, c).flags() & Qt.ItemFlag.ItemIsEditable)


def test_sutunlar():
    s = list(M.SUTUNLAR)
    assert s[s.index("Dış Kaplama") + 1] == "Kaplama Standardı"
    assert s[s.index("Kaplama Sınıfı") + 1] == "DN"
    assert M.SUTUNLAR[M.C_KALINLIK] == "Kaplama Kalınlığı (mm · epoksi µm)"
    assert (M.C_STANDART, M.C_DN) == (M.C_KAPLAMA + 1, M.C_SINIF + 1)
    assert M.C_DN in M.SAYI_HUCRELERI


def test_iso_3lpe_varsayilan_standart_dn_kilitli(sayfa):
    satir(sayfa, "3LPE")
    cb = sayfa.table.cellWidget(0, M.C_STANDART)
    assert [cb.itemData(i) for i in range(cb.count())] == list(KAPL.standartlar("3LPE"))
    assert cb.currentData() == "ISO 21809-1" and cb.isEnabled()
    assert metin(sayfa, M.C_DN) == M.YOK and not duzenlenir(sayfa, M.C_DN)
    k = sayfa.kalemleri_oku()[0]
    assert (k.dis_kaplama_standardi, k.dn, k.kat_kalinliklari_um) == ("ISO 21809-1", None, None)


def test_ciplak_standart_yok(sayfa):
    satir(sayfa, "çıplak")
    cb = sayfa.table.cellWidget(0, M.C_STANDART)
    assert cb.currentText() == M.YOK and not cb.isEnabled()
    assert sayfa.kalemleri_oku()[0].dis_kaplama_standardi is None


def test_din_secimi_sinif_dn_ve_oto_kalinlik(sayfa):
    satir(sayfa, "3LPE")
    std_sec(sayfa, DIN)
    sn = sayfa.table.cellWidget(0, M.C_SINIF)
    assert [sn.itemData(i) for i in range(sn.count())] == ["N", "S"] and sn.currentData() == "N"
    assert metin(sayfa, M.C_DN) == "" and duzenlenir(sayfa, M.C_DN)
    assert metin(sayfa, M.C_KALINLIK) == ""                 # DN yok: oto değer yok
    sayfa.table.item(0, M.C_DN).setText("300")
    oto = sayi_yaz(KAPL.din_kalinlik("n", 300).deger)
    assert metin(sayfa, M.C_KALINLIK) == oto
    sn.setCurrentIndex(sn.findData("S"))                    # Tablo 3 n değeri sınıfa bağlı değil
    assert metin(sayfa, M.C_KALINLIK) == oto
    sayfa.table.item(0, M.C_KALINLIK).setText("2,9")
    sayfa.table.item(0, M.C_DN).setText("400")              # elle yazılan değer korunur
    assert metin(sayfa, M.C_KALINLIK) == "2,9"
    k = sayfa.kalemleri_oku()[0]
    assert (k.dis_kaplama, k.dis_kaplama_standardi, k.dn, k.kaplama_sinifi,
            k.kaplama_kalinligi) == ("3LPE", DIN, 400, "S", 2.9)


@pytest.mark.parametrize("dn", ["300,5", "abc", ""])
def test_din_dn_hatali(sayfa, dn):
    satir(sayfa, "3LPE")
    std_sec(sayfa, DIN)
    sayfa.table.item(0, M.C_DN).setText(dn)
    sayfa.table.item(0, M.C_KALINLIK).setText("2,5")
    with pytest.raises(ValueError, match="Satır 1: DN"):
        sayfa.kalemleri_oku()


def test_fbe_kat_hucresi(sayfa):
    satir(sayfa, "FBE")
    assert sayfa.table.cellWidget(0, M.C_STANDART).currentData() == "ISO 21809-2"
    assert metin(sayfa, M.C_KALINLIK) == "" and duzenlenir(sayfa, M.C_KALINLIK)
    assert sayfa.kalemleri_oku()[0].kat_kalinliklari_um is None
    sayfa.table.item(0, M.C_KALINLIK).setText("50 + 300")
    k = sayfa.kalemleri_oku()[0]
    assert (k.kat_kalinliklari_um, k.kaplama_kalinligi) == ((50.0, 300.0), None)
    sayfa.table.item(0, M.C_KALINLIK).setText("50 + x")
    with pytest.raises(ValueError, match="Satır 1: kaplama kalınlığı"):
        sayfa.kalemleri_oku()
    sayfa.table.item(0, M.C_KALINLIK).setText("0,5")        # Kalem sınırı (V-P7-28: en az 1 µm)
    with pytest.raises(ValueError, match="kat kalınlığı"):
        sayfa.kalemleri_oku()


KAYITLI_DIN = Kalem(no=1, psl="PSL 2", grade="X52M", D=323.9, t=7.9, boy_m=12, miktar_m=100,
                    amac="su", dis_kaplama="3LPE", dis_kaplama_standardi=DIN,
                    kaplama_sinifi="S", kaplama_kalinligi=2.9, dn=300)
KAYITLI_FBE = Kalem(no=2, psl="PSL 2", grade="X52M", D=323.9, t=7.9, boy_m=12, miktar_m=100,
                    amac="su", dis_kaplama="FBE", dis_kaplama_standardi="ISO 21809-2",
                    kat_kalinliklari_um=(62.5, 300.0))


def test_kayitli_kalemler_acilir_ve_aynen_okunur(sayfa):
    sayfa.table.setRowCount(0)
    sayfa.satir_ekle(KAYITLI_DIN)
    sayfa.satir_ekle(KAYITLI_FBE)
    assert sayfa.table.cellWidget(0, M.C_STANDART).currentData() == DIN
    assert sayfa.table.item(0, M.C_DN).text() == "300"
    assert sayfa.table.item(0, M.C_KALINLIK).text() == "2,9"
    assert sayfa.table.item(1, M.C_KALINLIK).text() == "62,5 + 300"
    assert sayfa.kalemleri_oku() == [KAYITLI_DIN, KAYITLI_FBE]


def test_eski_kayit_standartsiz_kalem_varsayilanla_acilir(sayfa):
    sayfa.table.setRowCount(0)
    eski = dataclasses.replace(KAYITLI_FBE, dis_kaplama_standardi=None, kat_kalinliklari_um=None)
    sayfa.satir_ekle(eski)
    assert sayfa.kalemleri_oku()[0].dis_kaplama_standardi == "ISO 21809-2"


def test_durum_gidis_donus_ve_dil_gecisi(app, sayfa):
    from app import dil
    sayfa.table.setRowCount(0)
    sayfa.satir_ekle(KAYITLI_DIN)
    sayfa.satir_ekle(KAYITLI_FBE)
    q = M.ITPPage(mesaj=lambda *a: None, firma=lambda: Firma(FIRMA))
    q.durumu_yukle(sayfa.durum())
    assert q.kalemleri_oku() == [KAYITLI_DIN, KAYITLI_FBE]
    dil.ayarla("en")
    try:
        d = sayfa.durum()
        e = M.ITPPage(mesaj=lambda *a: None, firma=lambda: Firma(FIRMA))
        e.durumu_yukle(d)
        assert e.table.item(1, M.C_KALINLIK).text() == "62.5 + 300"
        assert e.table.item(0, M.C_KALINLIK).text() == "2.9"
        assert e.kalemleri_oku() == [KAYITLI_DIN, KAYITLI_FBE]
    finally:
        dil.ayarla("tr")


def test_uyarilar_din_ve_fbe_engellemez(sayfa, mesajlar):
    sayfa.cmb_sablon.setCurrentIndex(sayfa.cmb_sablon.findData("kp_kaplama"))
    sayfa.table.setRowCount(0)
    sayfa.satir_ekle(dataclasses.replace(KAYITLI_DIN, kaplama_kalinligi=1.9))
    sayfa.satir_ekle(dataclasses.replace(KAYITLI_FBE, kat_kalinliklari_um=(100.0, 100.0)))
    assert sayfa.olustur() is not None
    tur, __, m = mesajlar[-1]
    alt = KAPL.din_kalinlik("n", 300).deger
    assert tur == "bilgi" and "DIN 30670-1 Tablo 3 (n)" in m and sayi_yaz(alt) in m
    assert "ISO 21809-2 Tablo 4" in m and sayi_yaz(KAPL.epoksi_standart_alt()) in m
    assert "Kalem 1" in m and "Kalem 2" in m


def test_excel_genel_bilgi_fbe_kat_toplami(tmp_path):
    d = olustur("itp_en", __import__("app.itp.dokuman", fromlist=["Baslik"]).Baslik(
        "ITP-1", "0", "B", "01.12.2026", "M", "P", "S", "QE", "QM", "GM"),
        [dataclasses.replace(KAYITLI_FBE, no=1, kat_kalinliklari_um=(50.0, 300.0))], firma=FIRMA)
    yol = excel_yaz(d, tmp_path / "x.xlsx", Firma(FIRMA))
    ws = openpyxl.load_workbook(yol)["General Information"]
    assert "FBE(350µm)/BARE" in [c.value for r in ws.iter_rows() for c in r]


def test_kilitli_din_kaydi_ekstruzyonu_goruntuden(app):
    """V-P7-6: kilitli kayıt anlık görüntüden gelir; onaydaki ekstrüzyon yöntemi kalır, firma
    ayarı sonradan değişse de (firma adı gibi) belge değişmez."""
    from app.itp import kayit as R
    k = Kalem(no="1", psl="PSL 2", grade="X52M", D=323.9, t=7.9, boy_m=12, miktar_m=100,
              amac="doğalgaz", dis_kaplama="3LPE", dis_kaplama_standardi=DIN, kaplama_sinifi="N",
              dn=300, kaplama_kalinligi=KAPL.din_kalinlik("n", 300).deger)
    b, _, _ = M._ornek_siparis("kurum_as")
    o = R.onayla(R.kayit_kur("kp_kaplama", b, [k]), "05.11.2026", "", "ali", firma=FIRMA,
                 ekstruzyon="hortum")
    s = M.ITPPage(mesaj=lambda *a: None, on_kaydet=lambda g: True,
                  firma=lambda: Firma(FIRMA, ekstruzyon="sarma"))
    s.kaydi_yukle(o)
    assert s.salt_okunur and s.dokuman.ekstruzyon == "hortum"
