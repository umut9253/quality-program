# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Müşteri yönetim penceresi + kart penceresi (G3, 2026-11-17). Geçici klasörde Database;
gerçek data/ ve yedek/ klasörlerine dokunulmaz. Müşteri adları kurgusaldır."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import database, kimlik as K, musteri as M  # noqa: E402
from app.itp import sartname as S  # noqa: E402
from app.musteri_page import MusterilerDialog, MusteriKartDialog, _Vazgec, sartname_aileleri  # noqa: E402
from tests._musteri_sahte import UcSecim  # noqa: E402

SIFRE = "Guclu-Sifre-1"
AILE_A = {"kurum": "KURUM-X", "ad": "Boru Şartnamesi"}
AILE_B = {"kurum": "KURUM-X", "ad": "Kaplama Şartnamesi"}


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(database, "DATA_FILE", str(tmp_path / "data" / "data.json"))
    monkeypatch.setattr(database, "BACKUP_DIR", str(tmp_path / "yedek"))
    d = database.Database()
    d.firma_kaydet("ÖRNEK FİRMA", None, beklenen=d.firma())
    yield d
    d._c.close()


def oturum(db, rol):
    ad = f"k{rol}"
    K.kullanici_ekle(db._c, ad, SIFRE, rol, yapan=None)
    db.kullanici = K.giris(db._c, ad, SIFRE)


class Cevaplar:
    def __init__(self, soru=True):
        self.soru, self.mesajlar = soru, []

    def mesaj(self, tur, baslik, metin):
        self.mesajlar.append((tur, baslik, metin))
        return self.soru if tur == "soru" else None


def pencere(db, soru=True):
    c = Cevaplar(soru)
    return MusterilerDialog(db, mesaj_kutusu=c.mesaj), c


def sartname_ekle(db, kurum, ad, durum=S.YURURLUKTE, rev="0", musteri_id=None):
    madde = {"id": "m1", "kontrol": "rt_boru_ucu", "grup": "", "kaynak": "9", "tur": "uygulanmaz",
             "gerekce": {"tr": "Şartnamede yok", "en": "Not in the specification"}}
    v = dict(S.kayit_kur(kurum, ad, musteri_id=musteri_id), rev=rev, rev_sira=0, maddeler=[madde])
    kid = db.add_sartname(v)
    if durum == S.YURURLUKTE:
        db.update_sartname(db.indeks("sartname", kid), S.yururluge_al(v),
                           anahtar=db.anahtar("sartname", db.indeks("sartname", kid)))
    return kid


def itp_ekle(db, kid, no="QP-1"):
    ad = db.musteri_sozlugu()[kid]["ad"]
    return db.add_itp({"no": no, "rev": "0", "rev_sira": 0, "durum": "taslak",
                       "baslik": {"musteri": ad}, "musteri_id": kid, "sablon": "x",
                       "kalemler": [], "onek_duzelt": False, "siparis_ozel": [],
                       "son_aktarim": None, "goruntu": None, "onay": None})


def satirlar(p):
    return [[p.tablo.item(r, c).text() for c in range(p.tablo.columnCount())]
            for r in range(p.tablo.rowCount())]


def kart_doldur(monkeypatch, ad=None, iletisim=None, aileler=None):
    """MusteriKartDialog.exec yerine: alanları doldurur, Tamam'a basar. Döner: kart listesi.
    iletisim: {alan: metin} (yetkili, telefon, eposta, adres)."""
    kartlar = []

    def sahte(self):
        kartlar.append(self)
        if ad is not None:
            self.ed_ad.setText(ad)
        for alan, metin in (iletisim or {}).items():
            ed = getattr(self, f"ed_{alan}")
            (ed.setPlainText if alan == "adres" else ed.setText)(metin)
        if aileler is not None:
            self.isaretle(aileler)
        self._tamam()
        return self.result()
    monkeypatch.setattr(MusteriKartDialog, "exec", sahte)
    return kartlar


# ── liste ────────────────────────────────────────────────────────────
def test_liste_sutunlar_ve_kullanim(app, db):
    sartname_ekle(db, **AILE_A)
    a = db.add_musteri(M.kayit_kur("ÖRNEK BORU A.Ş.", [AILE_A, AILE_B], yetkili="Ad Soyad",
                                   telefon="0312 000 00 00", eposta="satin@ornek.example",
                                   adres="Adres satırı"))
    db.add_musteri(M.kayit_kur("İKİNCİ LTD."))
    db.update_musteri(1, dict(db.get_musteri()[1], durum="pasif"), anahtar=db.anahtar("musteri", 1))
    itp_ekle(db, a, "QP-1")
    p, _ = pencere(db)
    assert [p.tablo.horizontalHeaderItem(c).text() for c in range(p.tablo.columnCount())] == [
        "Ad", "Durum", "ITP sayısı", "Yetkili kişi", "Telefon", "E-posta", "Varsayılan şartname"]
    assert satirlar(p) == [
        ["ÖRNEK BORU A.Ş.", "Aktif", "1", "Ad Soyad", "0312 000 00 00", "satin@ornek.example",
         "KURUM-X / Boru Şartnamesi; KURUM-X / Kaplama Şartnamesi"],
        ["İKİNCİ LTD.", "Pasif", "0", "", "", "", ""]]


def test_arama_tr_fold(app, db):
    db.add_musteri(M.kayit_kur("İSTANBUL BORU A.Ş."))
    db.add_musteri(M.kayit_kur("IŞIK PROFİL LTD."))
    p, _ = pencere(db)
    p.arama.setText("istanbul")
    assert [r[0] for r in satirlar(p)] == ["İSTANBUL BORU A.Ş."]
    p.arama.setText("ışık")
    assert [r[0] for r in satirlar(p)] == ["IŞIK PROFİL LTD."]
    p.arama.setText("")
    assert p.tablo.rowCount() == 2


def test_arama_iletisim_ve_sartname_alaninda_da(app, db):
    db.add_musteri(M.kayit_kur("A A.Ş.", [AILE_B], adres="Ankara şubesi"))
    db.add_musteri(M.kayit_kur("B A.Ş.", yetkili="Deneme Kişi", telefon="0312 555",
                               eposta="satin@ornek.example"))
    p, _ = pencere(db)
    for sorgu, beklenen in (("ankara", "A A.Ş."), ("kaplama", "A A.Ş."), ("DENEME KİŞİ", "B A.Ş."),
                            ("0312 555", "B A.Ş."), ("satin@", "B A.Ş.")):
        p.arama.setText(sorgu)
        assert [r[0] for r in satirlar(p)] == [beklenen], sorgu


def test_bilgi_satiri_yalniz_mesaj_verilince(app, db):
    p, _ = pencere(db)
    assert p.lbl_bilgi.isHidden()
    p2 = MusterilerDialog(db, mesaj="3 müşteri eski kayıtlardan aktarıldı.")
    assert not p2.lbl_bilgi.isHidden()
    assert p2.lbl_bilgi.text() == "3 müşteri eski kayıtlardan aktarıldı."


# ── ekle / düzenle ───────────────────────────────────────────────────
def test_ekle_listede_gorunur_ve_kalici(app, db, monkeypatch):
    sartname_ekle(db, **AILE_A)
    p, _ = pencere(db)
    kart_doldur(monkeypatch, ad="  YENİ   MÜŞTERİ A.Ş. ",
                iletisim={"adres": "Adres satırı 1\nAdres satırı 2", "telefon": " 0312 000 ",
                          "eposta": "a@ornek.example", "yetkili": "Ad Soyad"},
                aileler=[AILE_A])
    p.yeni()
    assert [r[0] for r in satirlar(p)] == ["YENİ MÜŞTERİ A.Ş."]
    m = db.get_musteri()[0]
    assert (m["adres"], m["telefon"], m["eposta"], m["yetkili"]) == (
        "Adres satırı 1\nAdres satırı 2", "0312 000", "a@ornek.example", "Ad Soyad")
    assert m["durum"] == "aktif"
    # 2026-12-07 (V-5c4c-10): yeni kartın henüz şartnamesi yok; müşterisiz AILE_A sunulmaz
    assert m["varsayilan_sartnameler"] == []


def test_kart_yalniz_kendi_sartname_ailelerini_sunar(app, db, monkeypatch):
    """2026-12-07 (V-5c4c-10): düzenlenen kartın varsayılan listesinde yalnız o müşterinin
    şartnameleri; başka müşterinin ve müşterisiz şartname sunulmaz."""
    a = db.add_musteri(M.kayit_kur("A A.Ş."))
    b = db.add_musteri(M.kayit_kur("B A.Ş."))
    sartname_ekle(db, **AILE_A, musteri_id=a)
    sartname_ekle(db, **AILE_B, musteri_id=b)
    sartname_ekle(db, "KURUM-Z", "Müşterisiz Şartname")
    p, _ = pencere(db)
    p.tablo.selectRow([r[0] for r in satirlar(p)].index("A A.Ş."))
    kartlar = kart_doldur(monkeypatch, aileler=[AILE_A])
    p.duzenle()
    k = kartlar[0]
    assert [k.liste.item(i).text() for i in range(k.liste.count())] == ["KURUM-X / Boru Şartnamesi"]
    assert db.musteri_sozlugu()[a]["varsayilan_sartnameler"] == [AILE_A]


def test_kart_hata_pencerede_gosterilir_ve_kapanmaz(app, db):
    db.add_musteri(M.kayit_kur("VAR A.Ş."))
    k = MusteriKartDialog(None, [], kaydet=db.add_musteri)
    k.ed_ad.setText("   ")
    k._tamam()
    assert "boş olamaz" in k.lbl_hata.text() and k.result() == 0 and not k.lbl_hata.isHidden()
    k.ed_ad.setText("var a.ş.")
    k._tamam()
    assert "zaten kayıtlı" in k.lbl_hata.text() and k.result() == 0
    assert len(db.get_musteri()) == 1
    k.ed_ad.setText("BAŞKA A.Ş.")
    k._tamam()
    assert k.result() == 1 and len(db.get_musteri()) == 2 and k.lbl_hata.isHidden()


def test_kart_eposta_at_isaretsizse_hata_pencerede_bos_iletisim_kabul(app, db):
    """V-M-1: iletişim alanları isteğe bağlı; e-posta yalnız '@' içeriyor mu diye denetlenir."""
    k = MusteriKartDialog(None, [], kaydet=db.add_musteri)
    k.ed_ad.setText("X A.Ş.")
    k.ed_eposta.setText("satin.ornek.example")
    k._tamam()
    assert "@" in k.lbl_hata.text() and k.result() == 0 and db.get_musteri() == []
    k.ed_eposta.setText("")
    k._tamam()
    assert k.result() == 1 and db.get_musteri()[0]["eposta"] == ""


def test_duzenle_ad_duzelt_tasar_ve_durumu_korur(app, db, monkeypatch):
    kid = db.add_musteri(M.kayit_kur("ESKI AD A.Ş."))
    db.update_musteri(0, dict(db.get_musteri()[0], durum="pasif"), anahtar=db.anahtar("musteri", 0))
    p, _ = pencere(db)
    p.tablo.selectRow(0)
    kart_doldur(monkeypatch, ad="YENİ AD A.Ş.", iletisim={"yetkili": "Yeni Yetkili"})
    p.duzenle()
    m = db.get_musteri()[0]
    assert (m["ad"], m["durum"], m["yetkili"]) == ("YENİ AD A.Ş.", "pasif", "Yeni Yetkili")
    assert db.indeks("musteri", kid) == 0 and satirlar(p)[0][:2] == ["YENİ AD A.Ş.", "Pasif"]


def test_duzenle_kart_onceki_degerlerle_acilir(app, db, monkeypatch):
    sartname_ekle(db, **AILE_A)
    sartname_ekle(db, **AILE_B)
    db.add_musteri(M.kayit_kur("X A.Ş.", [AILE_B], yetkili="Kişi", telefon="0312", eposta="x@y",
                               adres="Satır 1\nSatır 2"))
    p, _ = pencere(db)
    p.tablo.selectRow(0)
    kartlar = kart_doldur(monkeypatch)
    p.duzenle()
    k = kartlar[0]
    assert k.ed_ad.text() == "X A.Ş." and k.ed_adres.toPlainText() == "Satır 1\nSatır 2"
    assert (k.ed_yetkili.text(), k.ed_telefon.text(), k.ed_eposta.text()) == ("Kişi", "0312", "x@y")
    assert k.secili() == [AILE_B]


def test_duzenle_anahtar_pencere_acilirken_alinir(app, db, monkeypatch):
    """Kart açıkken kayıt başka yerde değişirse sessiz ezme yok: kayıt korunur."""
    db.add_musteri(M.kayit_kur("X A.Ş."))
    p, c = pencere(db)
    p.tablo.selectRow(0)

    def sahte(self):
        db.update_musteri(0, dict(db.get_musteri()[0], adres="BAŞKASI YAZDI"),
                          anahtar=db.anahtar("musteri", 0))
        self.ed_ad.setText("Y A.Ş.")
        self._tamam()
        return self.result()
    monkeypatch.setattr(MusteriKartDialog, "exec", sahte)
    p.duzenle()
    m = db.get_musteri()[0]
    assert m["ad"] == "X A.Ş." and m["adres"] == "BAŞKASI YAZDI"


# ── pasif / sil ──────────────────────────────────────────────────────
def test_pasife_al_ve_etkinlestir(app, db):
    db.add_musteri(M.kayit_kur("X A.Ş."))
    p, _ = pencere(db)
    p.tablo.selectRow(0)
    assert p.btn_durum.text() == "Pasife al"
    p.durum_degistir()
    assert db.get_musteri()[0]["durum"] == "pasif" and satirlar(p)[0][1] == "Pasif"
    p.tablo.selectRow(0)
    assert p.btn_durum.text() == "Etkinleştir"
    p.durum_degistir()
    assert db.get_musteri()[0]["durum"] == "aktif"


def test_kullanilmamis_silinir_soru_hayirsa_silinmez(app, db):
    db.add_musteri(M.kayit_kur("X A.Ş."))
    p, c = pencere(db, soru=False)
    p.tablo.selectRow(0)
    p.sil()
    assert len(db.get_musteri()) == 1 and c.mesajlar[0][0] == "soru"
    c.soru = True
    p.sil()
    assert db.get_musteri() == [] and p.tablo.rowCount() == 0


def test_kullanilmis_silinemez_mesaj_pasife_alin(app, db):
    kid = db.add_musteri(M.kayit_kur("X A.Ş."))
    itp_ekle(db, kid)
    p, c = pencere(db)
    p.tablo.selectRow(0)
    p.sil()
    assert len(db.get_musteri()) == 1
    tur, _, metin = c.mesajlar[-1]
    assert tur == "hata" and "pasife alın" in metin


def test_dugmeler_secimsiz_kapali(app, db):
    db.add_musteri(M.kayit_kur("X A.Ş."))
    p, _ = pencere(db)
    assert not p.btn_duzenle.isEnabled() and not p.btn_durum.isEnabled() and not p.btn_sil.isEnabled()
    assert p.btn_yeni.isEnabled()
    p.tablo.selectRow(0)
    assert p.btn_duzenle.isEnabled() and p.btn_durum.isEnabled() and p.btn_sil.isEnabled()


# ── yetki ────────────────────────────────────────────────────────────
def test_okuyucu_gorur_duzenleyemez(app, db):
    db.add_musteri(M.kayit_kur("X A.Ş.", adres="adres"))
    oturum(db, K.OKUYUCU)
    p, c = pencere(db)
    assert p.tablo.rowCount() == 1
    for b in (p.btn_yeni, p.btn_duzenle, p.btn_durum, p.btn_sil):
        assert b.isHidden()
    p.tablo.selectRow(0)
    p.sil()                      # düğme gizli; yine de çağrılırsa veritabanı reddeder
    assert len(db.get_musteri()) == 1


def test_duzenleyici_yazar(app, db):
    oturum(db, K.DUZENLEYICI)
    p, _ = pencere(db)
    assert not p.btn_yeni.isHidden() and not p.btn_sil.isHidden()


# ── kart: şartname aileleri ──────────────────────────────────────────
def test_sartname_aileleri_tekil_ve_yururluk_notu(app):
    def r(kurum, ad, durum, rev):
        return {"kurum": kurum, "ad": ad, "durum": durum, "rev": rev}
    sozluk = {1: r("KURUM-X", "Boru Şartnamesi", S.YURURLUKTE, "0"),
              2: r("kurum-x", "BORU ŞARTNAMESİ", S.TASLAK, "1"),      # aynı aile, tek satır
              3: r("KURUM-X", "Kaplama Şartnamesi", S.TASLAK, "0")}   # yürürlükte revizyon yok
    aileler = sartname_aileleri(sozluk)
    assert aileler == [dict(AILE_A, yururlukte=True), dict(AILE_B, yururlukte=False)]
    k = MusteriKartDialog(None, aileler)
    metinler = [k.liste.item(i).text() for i in range(k.liste.count())]
    assert metinler == ["KURUM-X / Boru Şartnamesi",
                        "KURUM-X / Kaplama Şartnamesi (yürürlükte revizyon yok)"]


def test_kart_coklu_secim_ve_kutuphanede_olmayan_aile_korunur(app, db):
    aileler = [dict(AILE_A, yururlukte=True), dict(AILE_B, yururlukte=True)]
    eski = {"kurum": "SILINMIS", "ad": "Eski Şartname"}
    kayit = M.kayit_kur("X A.Ş.", [eski, AILE_B])
    k = MusteriKartDialog(kayit, aileler)
    assert k.secili() == [AILE_B, eski]        # kütüphane sırası, sonra kütüphanede olmayanlar
    texts = [k.liste.item(i).text() for i in range(k.liste.count())]
    assert texts[-1] == "SILINMIS / Eski Şartname (kütüphanede yok)"
    k.isaretle([AILE_A, AILE_B])
    assert k.secili() == [AILE_A, AILE_B, eski]
    k.liste.item(2).setCheckState(Qt.CheckState.Unchecked)
    assert k.secili() == [AILE_A, AILE_B]


def test_arayuz_dili_ingilizce(app, db):
    from app import dil
    dil.ayarla("en")
    try:
        p, _ = pencere(db)
        assert p.btn_yeni.text() == "New" and p.btn_sil.text() == "Delete"
        k = MusteriKartDialog(None, [])
        assert k.windowTitle() == "Customer"
    finally:
        dil.ayarla("tr")


def test_hata_etiketi_iki_temada_renkli(app, db):
    """lbl_hata rengi hücre/etiket stilinden değil tema QSS'inden (objectName) gelir."""
    from app import theme
    k = MusteriKartDialog(None, [], kaydet=db.add_musteri)
    assert k.lbl_hata.objectName() == "musteri_hata" and k.lbl_hata.styleSheet() == ""
    for pal in (theme._DARK, theme._LIGHT):
        assert "QLabel#musteri_hata { color: %s;" % pal["danger_text"] in theme._QSS_TEMPLATE % pal



# ── elle birleştirme (V-M-4, 2026-11-20) ─────────────────────────────
def iki_kart(db):
    k = db.add_musteri(M.kayit_kur("ESKİ YAZIM A.Ş.", telefon="1111"))
    h = db.add_musteri(M.kayit_kur("DOĞRU UNVAN A.Ş.", yetkili="Ad Soyad"))
    return k, h


def test_birlestir_onay_sorusu_bilgileri_ve_sonuc(app, db):
    k, h = iki_kart(db)
    itp_ekle(db, k, "QP-1")
    p, c = pencere(db)
    p.tablo.selectRow(0)
    p._hedef_sec = lambda kaynak_id: h
    p.birlestir()
    tur, _b, metin = c.mesajlar[0]
    assert tur == "soru"
    for parca in ("ESKİ YAZIM A.Ş.", "1111", "DOĞRU UNVAN A.Ş.", "Ad Soyad", "1 taslak",
                  "0 kilitli", "geri alınamaz"):
        assert parca in metin, parca
    assert satirlar(p) == [["DOĞRU UNVAN A.Ş.", "Aktif", "1", "Ad Soyad", "", "", ""]]
    assert db.get_itp()[0]["baslik"]["musteri"] == "DOĞRU UNVAN A.Ş."
    assert [m for m in c.mesajlar if m[0] == "hata"] == []


def test_birlestir_soru_hayirsa_hicbir_sey_degismez(app, db):
    k, h = iki_kart(db)
    p, c = pencere(db, soru=False)
    p.tablo.selectRow(0)
    p._hedef_sec = lambda kaynak_id: h
    p.birlestir()
    assert [t for t, *_ in c.mesajlar] == ["soru"] and len(db.get_musteri()) == 2


def test_birlestir_hedef_secilmezse_soru_yok(app, db):
    iki_kart(db)
    p, c = pencere(db)
    p.tablo.selectRow(0)
    p._hedef_sec = lambda kaynak_id: None
    p.birlestir()
    assert c.mesajlar == [] and len(db.get_musteri()) == 2


def test_birlestir_kendisiyle_anlasilir_hata(app, db):
    iki_kart(db)
    p, c = pencere(db)
    p.tablo.selectRow(0)
    p._hedef_sec = lambda kaynak_id: kaynak_id
    p.birlestir()
    assert len(c.mesajlar) == 1 and c.mesajlar[0][0] == "hata" and "kendisiyle" in c.mesajlar[0][2]
    assert len(db.get_musteri()) == 2


def test_birlestir_hedef_listesi_kaynagi_ve_pasifi_gostermez(app, db, monkeypatch):
    from app import itp_page
    k, h = iki_kart(db)
    db.add_musteri(M.kayit_kur("PASİF LTD."))
    db.update_musteri(2, dict(db.get_musteri()[2], durum="pasif"), anahtar=db.anahtar("musteri", 2))
    goren = []

    def sahte(self):
        goren.append([self.liste.item(n).text() for n in range(self.liste.count())])
        self.liste.setCurrentRow(0)
        return 1
    monkeypatch.setattr(itp_page.MusteriSecDialog, "exec", sahte)
    p, _ = pencere(db)
    assert p._hedef_sec(k) == h and goren == [["DOĞRU UNVAN A.Ş."]]


def test_birlestir_dugmesi_secimle_acilir_okuyucuda_gizli(app, db):
    iki_kart(db)
    p, _ = pencere(db)
    assert not p.btn_birlestir.isHidden() and not p.btn_birlestir.isEnabled()
    p.tablo.selectRow(0)
    assert p.btn_birlestir.isEnabled()
    oturum(db, K.OKUYUCU)
    p2, c = pencere(db)
    assert p2.btn_birlestir.isHidden()


# ── V-M-2 (2026-11-20): benzer (aksan farkı) kart sorusu ──────────────────────────────────────
def test_v_m_2_benzer_kart_sorusu_mevcut_karti_kullan_yeni_kart_acilmaz(app, db, monkeypatch):
    bid = db.add_musteri(M.kayit_kur("KURUM_AŞ A.Ş."))
    db.add_musteri(M.kayit_kur("DİĞER A.Ş."))
    p, c = pencere(db)
    p._uc_secim = UcSecim("mevcut")
    kartlar = kart_doldur(monkeypatch, ad="KURUM_AS A.S.")
    p.yeni()
    assert [m["ad"] for m in db.get_musteri()] == ["KURUM_AŞ A.Ş.", "DİĞER A.Ş."]   # yeni kart yok
    assert p._uc_secim.sorular[0][1].startswith("'KURUM_AŞ A.Ş.' zaten kayıtlı. Aynı firma mı?")
    assert p._uc_secim.sorular[0][2] == ["mevcut", "yeni", "vazgec"]
    assert kartlar[0].result() == 1 and p.secilen_id == bid                  # kart penceresi kapanır
    assert p._satir_indeks[p.tablo.currentRow()] == 0                        # mevcut kart seçili


def test_v_m_2_benzer_kart_sorusu_yine_de_yeni_kart_acar(app, db, monkeypatch):
    db.add_musteri(M.kayit_kur("KURUM_AŞ A.Ş."))
    p, c = pencere(db)
    p._uc_secim = UcSecim("yeni")
    kart_doldur(monkeypatch, ad="KURUM_AS A.S.")
    p.yeni()
    assert [m["ad"] for m in db.get_musteri()] == ["KURUM_AŞ A.Ş.", "KURUM_AS A.S."]
    assert p.secilen_id is None


def test_v_m_2_benzer_kart_sorusu_vazgec_kart_penceresi_acik_kalir_hicbir_sey_yazilmaz(
        app, db, monkeypatch):
    db.add_musteri(M.kayit_kur("KURUM_AŞ A.Ş."))
    p, c = pencere(db)
    p._uc_secim = UcSecim("vazgec")
    kartlar = kart_doldur(monkeypatch, ad="KURUM_AS A.S.")
    p.yeni()
    assert len(db.get_musteri()) == 1
    assert kartlar[0].result() == 0 and kartlar[0].lbl_hata.isHidden()


def test_v_m_2_kesin_ayni_ad_soru_sormadan_eski_hata(app, db, monkeypatch):
    db.add_musteri(M.kayit_kur("KURUM_AŞ A.Ş."))
    p, c = pencere(db)
    p._uc_secim = UcSecim()                                     # çağrılırsa IndexError
    kartlar = kart_doldur(monkeypatch, ad="kurum_aş a.ş.")
    p.yeni()
    assert p._uc_secim.sorular == [] and "zaten kayıtlı" in kartlar[0].lbl_hata.text()
    assert len(db.get_musteri()) == 1


def test_v_m_2_benzer_yoksa_soru_yok(app, db, monkeypatch):
    db.add_musteri(M.kayit_kur("KURUM_AŞ A.Ş."))
    p, c = pencere(db)
    p._uc_secim = UcSecim()
    kart_doldur(monkeypatch, ad="BAŞKA A.Ş.")
    p.yeni()
    assert p._uc_secim.sorular == [] and len(db.get_musteri()) == 2


def test_v_m_2_ad_degistirirken_benzer_kart_varsa_sorulur(app, db, monkeypatch):
    db.add_musteri(M.kayit_kur("KURUM_AŞ A.Ş."))
    db.add_musteri(M.kayit_kur("ESKİ AD A.Ş."))
    p, c = pencere(db)
    p.tablo.selectRow(1)
    p._uc_secim = UcSecim("yeni", "mevcut")
    kart_doldur(monkeypatch, ad="KURUM_AS A.Ş.")
    p.duzenle()
    assert [m["ad"] for m in db.get_musteri()] == ["KURUM_AŞ A.Ş.", "KURUM_AS A.Ş."]   # "yeni": ad değişti
    assert len(p._uc_secim.sorular) == 1
    p.tablo.selectRow(1)
    kart_doldur(monkeypatch, ad="KURUM_AŞ A.S.")
    p.duzenle()                                                  # "mevcut": değişiklik yapılmaz
    assert [m["ad"] for m in db.get_musteri()] == ["KURUM_AŞ A.Ş.", "KURUM_AS A.Ş."]
    assert p.secilen_id == db.anahtar("musteri", 0)[0]


def test_v_m_2_ad_degismiyorsa_ya_da_baska_alan_duzeltiliyorsa_soru_yok(app, db, monkeypatch):
    db.add_musteri(M.kayit_kur("KURUM_AŞ A.Ş."))
    db.add_musteri(M.kayit_kur("KURUM_AS A.Ş."))                    # eski kayıt: ikisi ayrı kart
    p, c = pencere(db)
    p.tablo.selectRow(0)
    p._uc_secim = UcSecim()
    kart_doldur(monkeypatch, iletisim={"telefon": "0312"})       # ad aynı: soru yok
    p.duzenle()
    assert p._uc_secim.sorular == [] and db.get_musteri()[0]["telefon"] == "0312"


def _pasif_benzer(db):
    db.add_musteri(M.kayit_kur("KURUM_AŞ A.Ş."))
    db.update_musteri(0, dict(db.get_musteri()[0], durum="pasif"), anahtar=db.anahtar("musteri", 0))


def test_v_m_17_pasif_benzer_kart_mevcut_secilirse_aktiflestirme_sorulur_evet_aktif_olur_ve_secilir(
        app, db, monkeypatch):
    """V-M-17 (2026-11-20 değişikliği; eski test 'bilgi verilir' superseded): Evet → kart aktif yapılır
    (güncelleme yolu: denetim izi + sürüm) ve mevcut kart olarak kullanılır."""
    _pasif_benzer(db)
    p, c = pencere(db)
    p._uc_secim = UcSecim("mevcut")
    kart_doldur(monkeypatch, ad="KURUM_AS A.S.")
    iz = "SELECT COUNT(*) FROM degisiklikler WHERE bolum='musteri' AND islem='guncelle'"
    once = db._c.execute(iz).fetchone()[0]
    p.yeni()
    assert len(db.get_musteri()) == 1                              # yeni kart yok
    sorular = [m for m in c.mesajlar if m[0] == "soru"]
    assert len(sorular) == 1 and sorular[0][2] == "'KURUM_AŞ A.Ş.' pasif. Aktifleştirilsin mi?"
    assert [m for m in c.mesajlar if m[0] == "bilgi"] == []
    assert db.get_musteri()[0]["durum"] == "aktif" and p.secilen_id == 1
    assert db._c.execute(iz).fetchone()[0] == once + 1             # denetim izine düştü


def test_v_m_17_pasif_benzer_kart_aktiflestirme_hayir_hicbir_sey_secilmez_yazilmaz(app, db, monkeypatch):
    _pasif_benzer(db)
    p, c = pencere(db, soru=False)
    p._uc_secim = UcSecim("mevcut")
    kart_doldur(monkeypatch, ad="KURUM_AS A.S.")
    p.yeni()
    assert len(db.get_musteri()) == 1 and db.get_musteri()[0]["durum"] == "pasif"
    assert p.secilen_id is None
    assert [m[0] for m in c.mesajlar] == ["soru"]


def test_v_m_17_yetkisiz_kullanicida_soru_yok_bilgi_kutusu_kalir(app, db, monkeypatch):
    _pasif_benzer(db)
    oturum(db, K.OKUYUCU)
    p, c = pencere(db)
    p._uc_secim = UcSecim("mevcut")
    kart_doldur(monkeypatch, ad="KURUM_AS A.S.")
    p.yeni()
    assert [m[0] for m in c.mesajlar] == ["bilgi"] and "pasif" in c.mesajlar[-1][2]
    assert db.get_musteri()[0]["durum"] == "pasif" and p.secilen_id is None


def test_v_m_2_secici_yonet_donusundeki_mevcut_karti_on_secer(app, db):
    from app.itp_page import MusteriSecDialog
    db.add_musteri(M.kayit_kur("A A.Ş."))
    b = db.add_musteri(M.kayit_kur("KURUM_AŞ A.Ş."))
    d = MusteriSecDialog(db.musteri_sozlugu, None, None, yonet=lambda: b)
    d.btn_yonet.click()
    assert d.sonuc() == b
    d2 = MusteriSecDialog(db.musteri_sozlugu, None, None, yonet=lambda: None)   # seçim yok: değişmez
    d2.liste.setCurrentRow(0)
    d2.btn_yonet.click()
    assert d2.sonuc() == db.anahtar("musteri", 0)[0]


@pytest.mark.parametrize("dugme, beklenen", [(0, "mevcut"), (1, "yeni"), (2, "vazgec")])
def test_v_m_2_gercek_uc_secenekli_kutu_dugmeleri(app, db, monkeypatch, dugme, beklenen):
    from PySide6.QtWidgets import QMessageBox
    p, __ = pencere(db)
    etiket = "ABC"[dugme]
    monkeypatch.setattr(QMessageBox, "exec", lambda self: next(
        b for b in self.buttons() if b.text() == etiket).click())
    secenekler = [("mevcut", "A"), ("yeni", "B"), ("vazgec", "C")]
    assert p._uc_secim_kutusu("t", "m", secenekler) == beklenen


def test_v_m_2_gercek_kutu_kapatilirsa_vazgec(app, db, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    p, __ = pencere(db)
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)       # düğmesiz kapanış (Esc benzeri)
    assert p._uc_secim_kutusu("t", "m", [("mevcut", "A"), ("yeni", "B"), ("vazgec", "C")]) == "vazgec"


def _soru_aninda(db, p, olay):
    """Aktifleştirme sorusu açıkken başka bağlantı (ikinci Database) kartı değiştirir/siler ve ana
    penceredeki 3 sn yenilemesi (yeniden_yukle) çalışır."""
    eski = p._mesaj

    def mesaj(tur, baslik, metin):
        r = eski(tur, baslik, metin)
        if tur == "soru" and "Aktifleştirilsin" in metin:
            d2 = database.Database()
            if olay == "telefon":
                d2.update_musteri(0, dict(d2.get_musteri()[0], telefon="0312 999"),
                                  anahtar=d2.anahtar("musteri", 0))
            else:
                d2.delete_musteri(0, anahtar=d2.anahtar("musteri", 0))
            d2._c.close()
            db.yeniden_yukle()
        return r
    p._mesaj = mesaj


def test_v_m_17_soru_acikken_baska_baglanti_karti_degistirirse_veri_ezilmez_cakisma_mesaji(
        app, db, monkeypatch):
    """ORTA-1: anahtar sorudan ÖNCE alınır; araya giren değişiklik (telefon) Evet'ten sonra ezilmez."""
    _pasif_benzer(db)
    p, c = pencere(db)
    p._uc_secim = UcSecim("mevcut")
    kart_doldur(monkeypatch, ad="KURUM_AS A.S.")
    _soru_aninda(db, p, "telefon")
    p.yeni()
    kart = db.get_musteri()[0]
    assert kart["telefon"] == "0312 999" and kart["durum"] == "pasif"
    assert c.mesajlar[-1][0] == "hata"


def test_v_m_17_soru_acikken_kart_silinirse_cokme_yok_anlasilir_hata(app, db, monkeypatch):
    """ORTA-1: kart sorudan sonra silinmiş → TypeError yok, hata mesajı, seçim yok."""
    _pasif_benzer(db)
    p, c = pencere(db)
    p._uc_secim = UcSecim("mevcut")
    kart_doldur(monkeypatch, ad="KURUM_AS A.S.")
    _soru_aninda(db, p, "sil")
    p.yeni()
    assert db.get_musteri() == []
    assert c.mesajlar[-1][0] == "hata" and p.secilen_id is None


def test_buyuk_harf_yeni_kart_adi_donusturulur_alan_donusmus_gosterilir_db_donusmus(app, db):
    k = MusteriKartDialog(None, [], kaydet=db.add_musteri)
    k.ed_ad.setText("  istanbul   boru ve çelik a.ş.")
    k._tamam()
    assert k.ed_ad.text() == "İstanbul Boru ve Çelik A.Ş." and k.result() == 1
    assert db.get_musteri()[0]["ad"] == "İstanbul Boru ve Çelik A.Ş."
    assert "Her kelime büyük harfle başlatılır." in k.lbl_ad_aciklama.text()
    k.show()
    assert k.lbl_ad_aciklama.isVisible() and k.layout().indexOf(k.lbl_ad_aciklama) >= 0
    assert k.lbl_ad_aciklama.y() < k.ed_ad.y()      # etiket ad alanının ÜSTÜNDE
    k.close()


def test_buyuk_harf_tekillik_donusmus_degerle_hata_alan_donusmus_kalir(app, db):
    db.add_musteri(M.kayit_kur("Abc İnşaat"))
    k = MusteriKartDialog(None, [], kaydet=db.add_musteri)
    k.ed_ad.setText("abc inşaat")
    k._tamam()
    assert "zaten kayıtlı" in k.lbl_hata.text() and "Abc İnşaat" in k.lbl_hata.text()
    assert k.ed_ad.text() == "Abc İnşaat" and len(db.get_musteri()) == 1


def test_buyuk_harf_eski_kart_yalniz_ad_degisirse_donusur_baska_alan_degisince_ad_korunur(app, db):
    db.add_musteri(M.kayit_kur("eski küçük ad a.ş."))      # eski kayıt (göç emsali): dönüşmemiş
    kayit = db.get_musteri()[0]
    k = MusteriKartDialog(kayit, [], kaydet=lambda v: db.update_musteri(
        0, v, anahtar=db.anahtar("musteri", 0)))
    k.ed_telefon.setText("0312 000")
    k._tamam()
    assert db.get_musteri()[0]["ad"] == "eski küçük ad a.ş." and k.result() == 1
    k2 = MusteriKartDialog(db.get_musteri()[0], [], kaydet=lambda v: db.update_musteri(
        0, v, anahtar=db.anahtar("musteri", 0)))
    k2.ed_ad.setText("yeni ad a.ş.")
    k2._tamam()
    assert db.get_musteri()[0]["ad"] == "Yeni Ad A.Ş."


# ── Antigravity A-D3 / A-O4 (2026-11-23) ──────────────────────────────
def test_ag_d3_pasif_benzer_kart_aktiflestirme_hayir_kart_penceresi_acik_kalir(app, db, monkeypatch):
    """Kullanıcı kararı 2026-11-23: Hayır → kart penceresi girdilerle AÇIK (V-M-18 Vazgeç gibi);
    hiçbir şey yazılmaz, seçilmez (satır seçimi dahil)."""
    _pasif_benzer(db)
    p, c = pencere(db, soru=False)
    p._uc_secim = UcSecim("mevcut")
    kartlar = kart_doldur(monkeypatch, ad="KURUM_AS A.S.", iletisim={"telefon": "0312 1"})
    p.yeni()
    kart = kartlar[0]
    assert kart.result() == 0 and kart.veri is None            # accept() çağrılmadı: pencere açık
    assert kart.ed_ad.text() == "KURUM_AS A.S." and kart.ed_telefon.text() == "0312 1"   # girdiler duruyor
    assert len(db.get_musteri()) == 1 and db.get_musteri()[0]["durum"] == "pasif"
    assert p.secilen_id is None and p._secilecek_id is None and p.tablo.selectedItems() == []


def test_ag_o4_mevcut_kart_silinmisse_anlasilir_mesaj_secilen_id_atanmaz(app, db):
    db.add_musteri(M.kayit_kur("KURUM_AŞ A.Ş."))
    p, c = pencere(db)
    db.delete_musteri(0, anahtar=db.anahtar("musteri", 0))
    with pytest.raises(_Vazgec):                                # A-O4: kart penceresi açık kalsın
        p._mevcut_kullan(1)                                     # kart artık yok
    assert p.secilen_id is None and p._secilecek_id is None
    assert c.mesajlar and c.mesajlar[-1][0] == "hata" and "silinmiş" in c.mesajlar[-1][2]


def test_ag_o5_onaydan_sonra_baglanan_itp_onaysiz_birlestirilmez(app, db):
    """Onay sorusu açıkken başka bağlantı kaynağa ITP bağlar ve ana pencere yeniden yüklenir: onaylanan
    küme {QP-1} ≠ şimdiki küme {QP-1, QP-NEW} → CakismaHatasi, hiçbir şey yazılmaz."""
    k, h = iki_kart(db)
    itp_ekle(db, k, "QP-1")                                    # onaylanan küme = {QP-1}
    p, c = pencere(db)
    p.tablo.selectRow(0)
    p._hedef_sec = lambda kaynak_id: h
    eski = p._mesaj

    def mesaj(tur, baslik, metin):
        r = eski(tur, baslik, metin)
        if tur == "soru":
            d2 = database.Database()
            itp_ekle(d2, k, "QP-NEW")
            d2._c.close()
            db.yeniden_yukle()
        return r
    p._mesaj = mesaj
    p.birlestir()
    assert c.mesajlar[-1][0] == "hata"
    assert len(db.get_musteri()) == 2                                 # kart silinmedi
    assert [r["musteri_id"] for r in db.get_itp()] == [k, k]          # hiçbir ITP taşınmadı


def test_ag_o5_musteri_birlestir_onaylanan_kume_farkliysa_cakisma_ayni_kume_gecer(app, db):
    k, h = iki_kart(db)
    a = itp_ekle(db, k, "QP-1")
    kk, hh = db.anahtar("musteri", db.indeks("musteri", k)), db.anahtar("musteri", db.indeks("musteri", h))
    with pytest.raises(database.CakismaHatasi):
        db.musteri_birlestir(kk, hh, onaylanan_itp=frozenset())
    assert len(db.get_musteri()) == 2 and db.get_itp()[0]["musteri_id"] == k
    assert db.musteri_birlestir(kk, hh, onaylanan_itp=frozenset({a})) == {"taslak": 1, "kilitli": 0}


# ── C-O2 (Antigravity, KARAR 2026-11-23): kilitli kayıt içeren kart yalnız Yönetici + gerekçe ──
def kilitli_kaynakli_kartlar(db):
    """Kaynak (ESKİ YAZIM): QP-1 onaylı; hedef (DOĞRU UNVAN) kayıtsız."""
    k, h = iki_kart(db)
    itp_ekle(db, k, "QP-1")
    v = dict(db.get_itp()[0], durum="onayli", goruntu={"__tur": "Dokuman"},
             onay={"tarih": "01.11.2026", "not": "", "kaydeden": "x"})
    db.update_itp(0, v, anahtar=db.anahtar("itp", 0))
    return k, h


class Girdi:
    def __init__(self, cevap):
        self.cevap, self.sorular = cevap, []

    def __call__(self, baslik, etiket, varsayilan=""):
        self.sorular.append((baslik, etiket))
        return self.cevap


def birlestir_penceresi(db, h, gerekce):
    p, c = pencere(db)
    p.tablo.selectRow(0)
    p._hedef_sec = lambda kaynak_id: h
    p._girdi = g = Girdi(gerekce)
    return p, c, g


def guvenlik_olaylari(db):
    return db._c.execute("SELECT olay, kullanici, ayrinti FROM guvenlik "
                         "WHERE olay = 'musteri_birlestir_kilitli'").fetchall()


def test_c_o2_duzenleyiciye_kilitli_kartta_erken_mesaj_soru_ve_yazma_yok(app, db):
    k, h = kilitli_kaynakli_kartlar(db)
    oturum(db, K.DUZENLEYICI)
    p, c, g = birlestir_penceresi(db, h, "gerekçe")
    p.birlestir()
    assert len(c.mesajlar) == 1 and c.mesajlar[0][0] == "hata"
    assert "yalnız Yönetici" in c.mesajlar[0][2] and g.sorular == []
    assert len(db.get_musteri()) == 2 and db.get_itp()[0]["musteri_id"] == k


def test_c_o2_duzenleyici_yalniz_taslakli_karti_gerekcesiz_birlestirir(app, db):
    k, h = iki_kart(db)
    itp_ekle(db, k, "QP-1")
    oturum(db, K.DUZENLEYICI)
    p, c, g = birlestir_penceresi(db, h, "gerekçe")
    p.birlestir()
    assert g.sorular == [] and [t for t, *_ in c.mesajlar] == ["soru"]
    assert list(db.musteri_sozlugu()) == [h] and guvenlik_olaylari(db) == []


@pytest.mark.parametrize("rol", [K.YONETICI, None])
def test_c_o2_yoneticiye_gerekce_sorulur_olay_yazilir(app, db, rol):
    k, h = kilitli_kaynakli_kartlar(db)
    if rol:
        oturum(db, rol)
    p, c, g = birlestir_penceresi(db, h, "Mükerrer kart")
    p.birlestir()
    assert len(g.sorular) == 1
    assert "ESKİ YAZIM A.Ş." in g.sorular[0][1] and "1 onaylı / revize" in g.sorular[0][1]
    assert [t for t, *_ in c.mesajlar] == ["soru"]
    assert list(db.musteri_sozlugu()) == [h] and db.get_itp()[0]["musteri_id"] == h
    assert guvenlik_olaylari(db) == [("musteri_birlestir_kilitli",
                                      "ESKİ YAZIM A.Ş. → DOĞRU UNVAN A.Ş.", "Mükerrer kart")]


def test_c_o2_yonetici_gerekceden_vazgecerse_soru_ve_yazma_yok(app, db):
    k, h = kilitli_kaynakli_kartlar(db)
    oturum(db, K.YONETICI)
    p, c, g = birlestir_penceresi(db, h, None)
    p.birlestir()
    assert len(g.sorular) == 1 and c.mesajlar == []
    assert len(db.get_musteri()) == 2 and db.get_itp()[0]["musteri_id"] == k
    assert guvenlik_olaylari(db) == []


def test_c_o2_yonetici_bos_gerekce_anlasilir_hata_yazma_yok(app, db):
    k, h = kilitli_kaynakli_kartlar(db)
    oturum(db, K.YONETICI)
    p, c, g = birlestir_penceresi(db, h, "   ")
    p.birlestir()
    assert c.mesajlar[-1][0] == "hata" and "gerekçe" in c.mesajlar[-1][2]
    assert len(db.get_musteri()) == 2 and guvenlik_olaylari(db) == []


def test_c_o2_gerekce_sorusu_acikken_kaynaga_kayit_baglanirsa_onaylanan_kume_korunur(app, db):
    """Kimlikler diyaloglardan ÖNCE alınır: gerekçe sorusu açıkken başka bağlantı kaynağa yeni kayıt
    bağlarsa A-O5 denetimi CakismaHatasi verir, hiçbir şey yazılmaz."""
    k, h = kilitli_kaynakli_kartlar(db)
    oturum(db, K.YONETICI)
    p, c, g = birlestir_penceresi(db, h, "Mükerrer kart")

    def girdi(baslik, etiket, varsayilan=""):
        d2 = database.Database()
        itp_ekle(d2, k, "QP-NEW")
        d2._c.close()
        db.yeniden_yukle()
        return "Mükerrer kart"
    p._girdi = girdi
    p.birlestir()
    assert c.mesajlar[-1][0] == "hata"
    assert len(db.get_musteri()) == 2 and [r["musteri_id"] for r in db.get_itp()] == [k, k]
    assert guvenlik_olaylari(db) == []


def _bayat_cift(db):
    """db (d1) iki kart görür; ikinci bağlantı (d2) 0. kartı 'C A.Ş.' yapar (d1 yeniden yüklemedi)."""
    db.add_musteri(M.kayit_kur("A A.Ş."))
    db.add_musteri(M.kayit_kur("B A.Ş."))
    d2 = database.Database()
    d2.update_musteri(0, dict(d2.get_musteri()[0], ad="C A.Ş."), anahtar=d2.anahtar("musteri", 0))
    d2._c.close()


def test_ag_o1_update_musteri_bayat_onbellekte_cakisma_hatasi_ve_liste_tazelenir(app, db):
    _bayat_cift(db)
    with pytest.raises(database.CakismaHatasi):
        db.update_musteri(1, M.kayit_kur("A A.Ş."), anahtar=db.anahtar("musteri", 1))
    assert [k["ad"] for k in db.get_musteri()] == ["C A.Ş.", "B A.Ş."]


def test_ag_o1_add_musteri_bayat_onbellekte_cakisma_hatasi_ve_liste_tazelenir(app, db):
    _bayat_cift(db)
    with pytest.raises(database.CakismaHatasi):
        db.add_musteri(M.kayit_kur("A A.Ş."))
    assert [k["ad"] for k in db.get_musteri()] == ["C A.Ş.", "B A.Ş."]


# ── ORTA-1 / AGM-7 (2026-11-23): eski NFD adlı kartta yalnız başka alan düzenlenince ad korunur ──
def _nfd_kart_yaz(db, ad):
    """Eski kayıt taklidi: kayit_kur NFC yaptığından doğrudan DB'ye yazılır."""
    v = dict(M.kayit_kur("GECICI"), ad=M.ad_duzelt(ad))
    kid = database.kayit_ekle(db._c, "musteri", v, "sistem", "test")
    db.yeniden_yukle()
    return kid


def test_orta1_nfd_kart_yalniz_telefon_duzenlenir_ad_ve_taslak_degismez(app, db, monkeypatch):
    import unicodedata
    nfd = unicodedata.normalize("NFD", "KURUM_AŞ A.Ş.")
    kid = _nfd_kart_yaz(db, nfd)
    db.add_musteri(M.kayit_kur("KURUM_AS"))                                 # benzer (aksan) kart
    itp = itp_ekle(db, kid, "QP-T")
    j = db.indeks("itp", itp)
    db.update_itp(j, dict(db.get_itp()[j], baslik={"musteri": nfd}), anahtar=db.anahtar("itp", j))
    p, c = pencere(db)
    p.tablo.selectRow(p._satir_indeks.index(db.indeks("musteri", kid)))
    p._uc_secim = UcSecim("yine")
    kart_doldur(monkeypatch, iletisim={"telefon": "0312"})
    n0 = db._c.execute("SELECT COUNT(*) FROM degisiklikler").fetchone()[0]
    p.duzenle()
    assert p._uc_secim.sorular == []                                     # V-M-18: soru yalnız ad değişince
    kart = db.musteri_sozlugu()[kid]
    assert kart["telefon"] == "0312" and kart["ad"] == nfd               # eski yazım korunur
    assert db.get_itp()[db.indeks("itp", itp)]["baslik"]["musteri"] == nfd
    assert db._c.execute("SELECT COUNT(*) FROM degisiklikler").fetchone()[0] - n0 == 1


def test_agm17_nfd_kartta_ayni_adin_nfc_yazimi_degisiklik_sayilmaz(app, db, monkeypatch):
    """AGM-17: ed_ad'a aynı adın NFC biçimi yazılıp kaydedilirse soru çıkmaz, kart adı eski (NFD) yazımda kalır."""
    import unicodedata
    nfd = unicodedata.normalize("NFD", "KURUM_AŞ A.Ş.")
    nfc = unicodedata.normalize("NFC", nfd)
    assert nfd != nfc
    kid = _nfd_kart_yaz(db, nfd)
    p, c = pencere(db)
    p.tablo.selectRow(p._satir_indeks.index(db.indeks("musteri", kid)))
    p._uc_secim = UcSecim("yine")
    kart_doldur(monkeypatch, ad=nfc, iletisim={"telefon": "0312"})
    p.duzenle()
    assert p._uc_secim.sorular == []
    kart = db.musteri_sozlugu()[kid]
    assert kart["telefon"] == "0312" and kart["ad"] == nfd


def test_orta1_ad_gercekten_degisirse_yine_sorulur_ve_nfc_olur(app, db, monkeypatch):
    import unicodedata
    nfd = unicodedata.normalize("NFD", "KURUM_AŞ A.Ş.")
    kid = _nfd_kart_yaz(db, nfd)
    db.add_musteri(M.kayit_kur("KURUM_AS A.S."))
    p, c = pencere(db)
    p.tablo.selectRow(p._satir_indeks.index(db.indeks("musteri", kid)))
    p._uc_secim = UcSecim("yeni")
    kart_doldur(monkeypatch, ad="KURUM_AŞ A.Ş. Ankara")
    p.duzenle()
    assert db.musteri_sozlugu()[kid]["ad"] == "KURUM_AŞ A.Ş. Ankara"


# ── A-O4 (KARAR 2026-11-23): "Mevcut kartı kullan" denen kart silinmişse kart penceresi açık kalır ──
def test_ao4_silinmis_benzer_kartta_kart_penceresi_girdilerle_acik_kalir(app, db, monkeypatch):
    db.add_musteri(M.kayit_kur("KURUM_AŞ A.Ş."))
    p, c = pencere(db)

    class SoruAninda(UcSecim):
        def __call__(self, *a, **k):                # soru açıkken başka cihaz kartı siler
            d2 = database.Database()
            d2.delete_musteri(0, anahtar=d2.anahtar("musteri", 0))
            d2._c.close()
            db.yeniden_yukle()
            return super().__call__(*a, **k)
    p._uc_secim = SoruAninda("mevcut")
    kartlar = kart_doldur(monkeypatch, ad="KURUM_AS A.S.", iletisim={"telefon": "0312 1"})
    p.yeni()
    kart = kartlar[0]
    assert kart.result() == 0 and kart.veri is None            # accept() çağrılmadı: pencere açık
    assert kart.ed_ad.text() == "KURUM_AS A.S." and kart.ed_telefon.text() == "0312 1"
    assert db.get_musteri() == [] and p.secilen_id is None
    assert c.mesajlar[-1][0] == "hata" and "silinmiş" in c.mesajlar[-1][2]


def test_musteriler_sutun_basliklari_ingilizce_kipte_cevrilir(app, db):
    """Ekran görüntüsü bulgusu (denetim 2026-11-22): SUTUNLAR modül yüklenirken _() ile çevrildiği
    için İngilizce kipte başlıklar Türkçe kalıyordu; çeviri kullanım yerinde yapılır."""
    from app import dil
    dil.ayarla("en")
    try:
        p, _c = pencere(db)
        basliklar = [p.tablo.horizontalHeaderItem(i).text() for i in range(p.tablo.columnCount())]
        assert basliklar == ["Name", "Status", "ITP count", "Contact person", "Phone", "E-mail",
                             "Default specification"]
    finally:
        dil.ayarla("tr")
