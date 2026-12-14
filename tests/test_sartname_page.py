# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Şartname düzenleyici + madde / grup pencereleri (Plan 5b-2a Task 2-3). Veritabanı yok."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import dil, kimlik as K  # noqa: E402
from app.itp import sartname as S  # noqa: E402
from app.sartname_page import GrupDialog, MaddeDialog, SartnamePage  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ingilizce():
    dil.ayarla("en")
    yield
    dil.ayarla("tr")


def sayisal(id_="m1", grup=""):
    return {"id": id_, "kontrol": "et_kalinligi", "grup": grup, "kaynak": "5.1", "tur": "sayisal",
            "kriter": "et", "alt": -0.5, "ust": 1.0, "birim": "mm", "cap_aralik": None,
            "et_aralik": [5.0, 12.0]}


def metin(id_="m2"):
    return {"id": id_, "kontrol": "hidrostatik", "grup": "g1", "kaynak": "7.2.4", "tur": "metin",
            "sutun": "frekans", "metin": {"tr": "Her boru", "en": "Every pipe"}}


def ek_satir(id_="m3"):
    satir = {a: {"tr": f"{a} tr", "en": f"{a} en"} for a in S.SATIR_ALANLARI}
    return {"id": id_, "kontrol": "ut_kaynak", "grup": "", "kaynak": "8", "tur": "ek_satir",
            "satir": satir, "yeni_bolum": {"tr": "Ek kontroller", "en": "Additional checks"},
            "etki": "ek"}


def uygulanmaz(id_="m4"):
    return {"id": id_, "kontrol": "rt_boru_ucu", "grup": "", "kaynak": "9", "tur": "uygulanmaz",
            "gerekce": {"tr": "Şartnamede yok", "en": ""}}


GRUPLAR = [{"id": "g1", "ad": {"tr": "İlk gün testleri", "en": "First day tests"}}]


def kayit(durum=S.TASLAK):
    v = dict(S.kayit_kur("KURUM_B", "KURUM_B Genel Şartname", "ozel"), no="N-1", yayim_tarihi="2024",
             kaynak_klasor="C:/x", **{"not": "not"})
    v.update(gruplar=GRUPLAR, maddeler=[sayisal(), metin(), ek_satir(), uygulanmaz()],
             durum=durum)
    return v


class Kayitci:
    def __init__(self, sonuc=True):
        self.sonuc, self.kayitlar, self.duzeltmeler, self.mesajlar = sonuc, [], [], []

    def kaydet(self, veri):
        self.kayitlar.append(veri)
        return self.sonuc

    def duzelt(self, veri, gerekce):
        self.duzeltmeler.append((veri, gerekce))
        return self.sonuc

    def mesaj(self, tur, baslik, metin):
        self.mesajlar.append((tur, baslik, metin))
        return True


def sayfa(rol=None, girdi=None):
    k = Kayitci()
    p = SartnamePage(mesaj=k.mesaj, rol=rol, on_kaydet=k.kaydet, on_listeye_don=lambda: True,
                     on_duzelt=k.duzelt, girdi=girdi or (lambda *a: "gerekçe"))
    return p, k


# ── düzenleyici ──────────────────────────────────────────────────────
def test_yukle_oku_gidis_donus(app):
    p, _ = sayfa()
    v = kayit()
    p.kaydi_yukle(v)
    assert p.veri_oku() == v and not p.degisti
    assert p.alanlar["kurum"].text() == "KURUM_B" and p.cmb_tur.currentData() == "ozel"
    assert p.tablo.rowCount() == 4


def test_yeni_bos_form(app):
    p, _ = sayfa()
    p.kaydi_yukle(None)
    v = p.veri_oku()
    assert v == S.kayit_kur("", "") and p.tablo.rowCount() == 0 and not p.degisti


def test_alan_degisince_degisti(app):
    p, k = sayfa()
    p.kaydi_yukle(kayit())
    p.alanlar["no"].setText("N-2")
    assert p.degisti
    assert p.kaydet() and k.kayitlar[-1]["no"] == "N-2" and not p.degisti
    p.cmb_tur.setCurrentIndex(p.cmb_tur.findData("genel"))
    assert p.degisti


def test_kaydet_basarisizsa_degisti_kalir(app):
    p, k = sayfa()
    k.sonuc = False
    p.kaydi_yukle(kayit())
    p.alanlar["no"].setText("N-2")
    assert not p.kaydet() and p.degisti


def test_madde_tablosu_turkce(app):
    p, _ = sayfa()
    p.kaydi_yukle(kayit())
    satir = [[p.tablo.item(r, c).text() for c in range(6)] for r in range(4)]
    assert satir[0] == ["Sayısal", "Et kalınlığı", "Et kalınlığı (t)", "-0,5 – 1 mm · t 5–12", "Zorunlu", "5.1"]
    assert satir[1] == ["Metin", "Hidrostatik test", "Frekans", "Her boru", "İlk gün testleri",
                        "7.2.4"]
    assert satir[2][:4] == ["Ek satır", "Ultrasonik kontrol, kaynak dikişi", "karakteristik tr",
                            "kabul tr"]
    assert satir[3][:4] == ["Uygulanmaz", "Radyografik kontrol, boru ucu kaynağı", "",
                            "Şartnamede yok"]


def test_madde_tablosu_deger_ipucu_tam_metin(app):
    """Kesilen değer hücresinin üstüne gelince tam metin; ek satırda dolu tüm alanlar."""
    p, _ = sayfa()
    p.kaydi_yukle(kayit())
    assert p.tablo.item(1, 3).toolTip() == "Her boru"
    ipucu = p.tablo.item(2, 3).toolTip()
    for a in ("Aktivite: aktivite tr", "Karakteristik: karakteristik tr",
              "Kabul kriteri: kabul tr", "Frekans: frekans tr", "Denetim: denetim tr"):
        assert a in ipucu


def test_madde_tablosu_ingilizce_bos_en_turkceye_duser(app, ingilizce):
    p, _ = sayfa()
    p.kaydi_yukle(kayit())
    assert [p.tablo.item(1, c).text() for c in range(5)] == [
        "Text", "Hydrostatic test", "Frequency", "Every pipe", "First day tests"]
    assert p.tablo.item(3, 3).text() == "Şartnamede yok"            # EN boş: TR gösterilir


def test_tek_sinirli_sayisal_gosterim(app):
    p, _ = sayfa()
    p.kaydi_yukle(dict(kayit(), maddeler=[dict(sayisal(), alt=None, ust=12.5, birim="bar")]))
    assert p.tablo.item(0, 3).text() == "≤ 12,5 bar · t 5–12"
    p.kaydi_yukle(dict(kayit(), maddeler=[dict(sayisal(), alt=3, ust=None, birim="")]))
    assert p.tablo.item(0, 3).text() == "≥ 3 · t 5–12"


def test_madde_sirasi_yukari_asagi(app):
    p, _ = sayfa()
    p.kaydi_yukle(kayit())
    p.tablo.selectRow(0)
    p.tasi(1)
    assert [m["id"] for m in p.veri_oku()["maddeler"]] == ["m2", "m1", "m3", "m4"]
    assert p.degisti and p.tablo.currentRow() == 1
    p.tasi(-1)
    p.tasi(-1)                                                       # ilk satırdan yukarı: değişmez
    assert [m["id"] for m in p.veri_oku()["maddeler"]] == ["m1", "m2", "m3", "m4"]


def test_madde_ekle_duzenle_sil_enjekte_pencere(app):
    p, k = sayfa()
    p.kaydi_yukle(kayit())
    gelen = []

    def pencere(madde, gruplar, yeni_id):
        gelen.append((madde, yeni_id))
        return dict(metin(yeni_id or madde["id"]), grup="")
    p.madde_penceresi = pencere
    p.madde_ekle()
    assert gelen[-1] == (None, "m5") and p.tablo.rowCount() == 5 and p.degisti
    p.madde_duzenle(0)
    assert gelen[-1][0]["id"] == "m1" and p.veri_oku()["maddeler"][0]["tur"] == "metin"
    p.madde_sil(4)
    assert [m["id"] for m in p.veri_oku()["maddeler"]] == ["m1", "m2", "m3", "m4"]


def test_madde_penceresi_vazgecilirse_degismez(app):
    p, _ = sayfa()
    p.kaydi_yukle(kayit())
    p.madde_penceresi = lambda *a: None
    p.madde_ekle()
    assert p.tablo.rowCount() == 4 and not p.degisti


def test_gruplar_enjekte_pencere(app):
    p, _ = sayfa()
    p.kaydi_yukle(kayit())
    p.grup_penceresi = lambda g, m: g + [{"id": "g2", "ad": {"tr": "Ek", "en": "Extra"}}]
    p.gruplari_duzenle()
    assert [g["id"] for g in p.veri_oku()["gruplar"]] == ["g1", "g2"] and p.degisti


def test_kilitli_salt_okunur(app):
    p, _ = sayfa(rol=K.DUZENLEYICI)
    p.kaydi_yukle(kayit(S.YURURLUKTE))
    assert p.salt_okunur and p.btn_kaydet.isHidden() and p.btn_madde_ekle.isHidden()
    assert p.alanlar["no"].isReadOnly() and p.btn_duzelt.isHidden()  # düzeltme yalnız Yönetici
    assert not p.kaydet()


def test_okuyucu_salt_okunur(app):
    p, _ = sayfa(rol=K.OKUYUCU)
    p.kaydi_yukle(kayit())
    assert p.salt_okunur and p.btn_kaydet.isHidden() and p.btn_gruplar.isHidden()
    assert p.btn_duzelt.isHidden() and not p.cmb_tur.isEnabled()


def test_gerekceyle_duzelt_yalniz_yonetici_kilitlide(app):
    p, k = sayfa(rol=K.YONETICI, girdi=lambda *a: "yanlış değer")
    p.kaydi_yukle(kayit())
    assert p.btn_duzelt.isHidden()                                   # taslakta normal kaydet
    p.kaydi_yukle(kayit(S.YURURLUKTE))
    assert not p.btn_duzelt.isHidden()
    p.duzelt_ac()
    assert not p.salt_okunur and p.btn_duzelt.isHidden()
    for a in ("kurum", "ad", "rev"):                                 # kimlik alanları değişmez
        assert p.alanlar[a].isReadOnly()
    assert not p.cmb_tur.isEnabled() and not p.alanlar["no"].isReadOnly()
    p.alanlar["no"].setText("N-9")
    assert p.kaydet() and k.kayitlar == []
    veri, gerekce = k.duzeltmeler[-1]
    assert veri["no"] == "N-9" and veri["durum"] == S.YURURLUKTE and gerekce == "yanlış değer"


def test_duzeltme_gerekcesi_vazgecilirse_kaydedilmez(app):
    p, k = sayfa(rol=K.YONETICI, girdi=lambda *a: None)
    p.kaydi_yukle(kayit(S.YURURLUKTE))
    p.duzelt_ac()
    p.alanlar["no"].setText("N-9")
    assert not p.kaydet() and k.duzeltmeler == [] and p.degisti


def test_durum_tasima(app):
    p, _ = sayfa(rol=K.YONETICI)
    p.kaydi_yukle(kayit(S.YURURLUKTE))
    p.duzelt_ac()
    p.alanlar["not"].setText("yarım")
    p.madde_sil(3)
    d = p.durum()
    yeni, _ = sayfa(rol=K.YONETICI)
    yeni.kaydi_yukle(kayit(S.YURURLUKTE))
    yeni.durumu_yukle(d)
    assert yeni.alanlar["not"].text() == "yarım" and yeni.tablo.rowCount() == 3
    assert not yeni.salt_okunur                                       # düzeltme kipi taşındı


# ── madde penceresi ──────────────────────────────────────────────────
@pytest.mark.parametrize("m", [sayisal(), metin(), ek_satir(), uygulanmaz()],
                         ids=["sayisal", "metin", "ek_satir", "uygulanmaz"])
def test_madde_penceresi_duzenle_ayni_maddeyi_doner(app, m):
    d = MaddeDialog(m, GRUPLAR)
    assert d.madde() == m


def test_madde_penceresi_yeni_metin_maddesi(app):
    d = MaddeDialog(None, GRUPLAR, yeni_id="m7")
    d.cmb_tur.setCurrentIndex(d.cmb_tur.findData("metin"))
    d.cmb_kontrol.setCurrentIndex(d.cmb_kontrol.findData("markalama"))
    d.cmb_sutun.setCurrentIndex(d.cmb_sutun.findData("kabul"))
    d.ed_metin_tr.setText("Şablon ile boyama")
    d.ed_kaynak.setText("ÖTŞ 4")
    d.cmb_grup.setCurrentIndex(d.cmb_grup.findData("g1"))
    m = d.madde()
    assert m == {"id": "m7", "kontrol": "markalama", "grup": "g1", "kaynak": "ÖTŞ 4",
                 "tur": "metin", "sutun": "kabul", "metin": {"tr": "Şablon ile boyama", "en": ""}}
    S.madde_dogrula(m, ["g1"], tam=True)


def test_madde_penceresi_yeni_sayisal_virgullu(app):
    d = MaddeDialog(None, [], yeni_id="m1")
    d.cmb_tur.setCurrentIndex(d.cmb_tur.findData("sayisal"))
    d.cmb_kontrol.setCurrentIndex(d.cmb_kontrol.findData("dis_cap"))
    assert [d.cmb_kriter.itemData(i) for i in range(d.cmb_kriter.count())] == ["cap_govde", "cap_uc"]
    d.cmb_kriter.setCurrentIndex(1)
    d.ed_eksi.setText("1,6"); d.ed_arti.setText("2,4")
    d.ed_cap_min.setText("508"); d.ed_cap_max.setText("1422")
    m = d.madde()
    assert (m["kriter"], m["eksi"], m["arti"], m["birim"], m["cap_aralik"], m["et_aralik"]) == (
        "cap_uc", 1.6, 2.4, "mm", [508.0, 1422.0], None)


@pytest.mark.parametrize("hazirla, eslesme", [
    (lambda d: (d.ed_alt.setText("3"), d.ed_ust.setText("1")), "alt sınır"),
    (lambda d: (d.ed_alt.setText("abc"),), "okunamadı"),
    (lambda d: (d.ed_alt.setText(""), d.ed_ust.setText("")), "en az biri"),
    (lambda d: (d.ed_cap_min.setText("-1"), d.ed_cap_max.setText("5")), "aralık"),
    (lambda d: (d.ed_alt.setText("1.5"),), "okunamadı"),
    (lambda d: (d.ed_ust.setText("1" + "0" * 22),), "çok büyük"),     # Y-4: |x| < 1e22
])
def test_madde_penceresi_gecersiz_sayisal(app, hazirla, eslesme):
    d = MaddeDialog(sayisal(), [])
    hazirla(d)
    with pytest.raises(S.SartnameHatasi, match=eslesme):
        d.madde()
    d._tamam()
    assert eslesme in d.lbl_hata.text() and d.sonuc is None and d.result() == 0


def test_madde_penceresi_sayilari_yuvarlamaz(app):
    """Doğrulama O-1: format 'g' 6 basamağa yuvarlıyordu."""
    m = dict(sayisal(), alt=-1.234567, ust=1234567.0, et_aralik=[5.123456789, 12.0])
    assert MaddeDialog(m, []).madde() == m
    p, _ = sayfa()
    p.kaydi_yukle(dict(kayit(), maddeler=[m]))
    assert p.tablo.item(0, 3).text() == "-1,234567 – 1234567 mm · t 5,123456789–12"


def test_listede_olmayan_kontrol_cokertmez(app):
    """Doğrulama D-2."""
    d = MaddeDialog(dict(metin(), kontrol="kaldirilmis", grup=""), [])
    assert "listede yok" in d.lbl_sablon.text()
    with pytest.raises(S.SartnameHatasi, match="kontrol"):
        d.madde()
    p, _ = sayfa()
    eksik = {k: v for k, v in sayisal().items() if k not in ("alt", "ust")}
    p.kaydi_yukle(dict(kayit(), maddeler=[eksik]))       # D-1: eksik alt/üst çökertmez
    assert p.tablo.item(0, 3).text() == "mm · t 5–12"


def test_secim_yokken_mesaj(app):
    """Doğrulama D-3: Yukarı / Aşağı ve Grubu sil sessiz kalmaz."""
    p, k = sayfa()
    p.kaydi_yukle(kayit())
    p.tablo.setCurrentCell(-1, -1)
    p.tasi(1)
    assert k.mesajlar[-1][0] == "bilgi" and not p.degisti
    d = GrupDialog(GRUPLAR, [])
    d.tablo.setCurrentCell(-1, -1)
    assert not d.sil() and "seçin" in d.lbl_hata.text()


def test_madde_penceresi_metin_tr_bos_hata(app):
    d = MaddeDialog(dict(metin(), grup=""), [])
    d.ed_metin_tr.setText(" ")
    d._tamam()
    assert "TR" in d.lbl_hata.text() and d.sonuc is None


def test_madde_penceresi_gecerli_tamam_kabul_eder(app):
    d = MaddeDialog(uygulanmaz(), [])
    d._tamam()
    assert d.sonuc == uygulanmaz() and d.result() == 1


def test_kriteri_olmayan_kontrolde_sayisal_girilemez(app):
    d = MaddeDialog(None, [], yeni_id="m1")
    d.cmb_tur.setCurrentIndex(d.cmb_tur.findData("sayisal"))
    d.cmb_kontrol.setCurrentIndex(d.cmb_kontrol.findData("markalama"))
    assert d.cmb_kriter.count() == 0 and not d.lbl_kriter_yok.isHidden()
    with pytest.raises(S.SartnameHatasi, match="sayısal kriteri"):
        d.madde()


def test_kontrol_degisince_sablon_bilgisi(app):
    d = MaddeDialog(None, [], yeni_id="m1")
    d.cmb_kontrol.setCurrentIndex(d.cmb_kontrol.findData("hidrostatik"))
    assert "ITP (EN)" in d.lbl_sablon.text() and "çıplak" in d.lbl_sablon.text()
    d.cmb_kontrol.setCurrentIndex(d.cmb_kontrol.findData("ic_kaplama_epoksi"))
    assert "henüz şablonu yok" in d.lbl_sablon.text()


def test_ek_satir_yeni_bolum_bossa_none(app):
    m = dict(ek_satir(), yeni_bolum=None)
    d = MaddeDialog(m, [])
    assert d.madde()["yeni_bolum"] is None


# ── grup penceresi ───────────────────────────────────────────────────
def test_grup_ekle_adlandir(app):
    d = GrupDialog(GRUPLAR, [metin()])
    d.ekle("Kaplama testleri", "Coating tests")
    assert d.gruplar() == GRUPLAR + [{"id": "g2", "ad": {"tr": "Kaplama testleri",
                                                          "en": "Coating tests"}}]
    d.tablo.item(0, 0).setText("İlk üretim testleri")
    assert d.gruplar()[0] == {"id": "g1", "ad": {"tr": "İlk üretim testleri",
                                                 "en": "First day tests"}}


def test_kullanilan_grup_silinmez(app):
    d = GrupDialog(GRUPLAR, [metin()])                               # metin() g1'de
    assert not d.sil(0) and "kullanılıyor" in d.lbl_hata.text()
    assert len(d.gruplar()) == 1
    d2 = GrupDialog(GRUPLAR, [sayisal()])
    assert d2.sil(0) and d2.gruplar() == []


def test_grup_tr_adi_bos_olamaz(app):
    d = GrupDialog([], [])
    d.ekle("", "x")
    with pytest.raises(S.SartnameHatasi, match="boş"):
        d.gruplar()
    d._tamam()
    assert "boş" in d.lbl_hata.text() and d.sonuc is None


# ── Plan 5c-1: etki ──
def test_madde_penceresi_etki(app):
    m = dict(ek_satir(), etki="yerine", yeni_bolum=None)
    assert MaddeDialog(m, GRUPLAR).madde() == m
    y = MaddeDialog(None, [], yeni_id="m9")
    y.cmb_tur.setCurrentIndex(y.cmb_tur.findData("ek_satir"))
    assert y.cmb_etki.currentData() == "ek"


def test_madde_tablosu_yerine_isareti(app):
    from app.sartname_page import madde_ozeti
    assert "[yerine geçer]" in madde_ozeti(dict(ek_satir(), etki="yerine", yeni_bolum=None),
                                           GRUPLAR)[2]
    assert "[yerine geçer]" not in madde_ozeti(ek_satir(), GRUPLAR)[2]



# ── doğrulama DÜŞÜK-6: yeni bölümlü maddede etki yok sayılır ──
def test_yeni_bolumlu_maddede_etki_isareti_ve_secimi_yok(app):
    from app.sartname_page import madde_ozeti
    m = dict(ek_satir(), etki="yerine")        # fikstürde yeni_bolum dolu
    assert "[yerine geçer]" not in madde_ozeti(m, GRUPLAR)[2]
    d = MaddeDialog(m, GRUPLAR)
    assert not d.cmb_etki.isEnabled()
    d.ek["yeni_bolum"][0].setText("")
    d.ek["yeni_bolum"][1].setText("")
    assert d.cmb_etki.isEnabled()


# ── bağımsız doğrulama 2026-11-27 (ORTA-1 önlemi): pencere katalog denetimi ──
def _yeni_sayisal(d, kontrol, kriter, birim, **alanlar):
    d.cmb_tur.setCurrentIndex(d.cmb_tur.findData("sayisal"))
    d.cmb_kontrol.setCurrentIndex(d.cmb_kontrol.findData(kontrol))
    d.cmb_kriter.setCurrentIndex(d.cmb_kriter.findData(kriter))
    d.cmb_birim.setCurrentIndex(d.cmb_birim.findData(birim))
    for ad, v in alanlar.items():
        getattr(d, ad).setText(v)
    d.ed_kaynak.setText("5.1")


def test_madde_penceresi_tolerans_maddesi_eski_alt_ust_ile_tamamda_reddedilir(app):
    """Eski alt / üst tolerans biçimi (eski kayıt) düzenlenirken yürürlüğe alma kuralı girişte:
    hata yürürlüğe almada değil Tamam'da."""
    m = {"id": "m1", "kontrol": "dis_cap", "grup": "", "kaynak": "5.1", "tur": "sayisal",
         "kriter": "cap_govde", "alt": -1.0, "ust": 2.0, "birim": "mm", "cap_aralik": None,
         "et_aralik": None}
    d = MaddeDialog(m, [])
    assert d.ed_alt.isEnabled() and d.ed_ust.isEnabled()      # eski değer kaybolmaz
    assert d.madde() == m
    d._tamam()
    assert "eksi" in d.lbl_hata.text() and d.sonuc is None and d.result() == 0


def test_madde_penceresi_birim_acilir_listesi_yalniz_izinli_birimler(app):
    d = MaddeDialog(None, [], yeni_id="m1")
    _yeni_sayisal(d, "kaplama_cozunur_tuz", "k2_tuz", "mg/m²", ed_ust="2")
    assert [d.cmb_birim.itemData(i) for i in range(d.cmb_birim.count())] == ["mg/m²", "µg/cm²"]
    d._tamam()
    assert d.lbl_hata.text() == "" and d.result() == 1 and d.sonuc["birim"] == "mg/m²"


def test_madde_penceresi_eski_serbest_birim_gorunur_ve_tamamda_reddedilir(app):
    m = {"id": "m1", "kontrol": "kaplama_cozunur_tuz", "grup": "", "kaynak": "5.1",
         "tur": "sayisal", "kriter": "k2_tuz", "alt": None, "ust": 2.0, "birim": "inç",
         "cap_aralik": None, "et_aralik": None}
    d = MaddeDialog(m, [])
    assert d.cmb_birim.currentData() == "inç" and "eski" in d.cmb_birim.currentText()
    assert d.madde() == m
    d._tamam()
    assert "birim" in d.lbl_hata.text() and d.sonuc is None


def test_madde_penceresi_eski_esdeger_birim_katalog_yazimina_cevrilir(app):
    m = {"id": "m1", "kontrol": "kaplama_cozunur_tuz", "grup": "", "kaynak": "5.1",
         "tur": "sayisal", "kriter": "k2_tuz", "alt": None, "ust": 2.0, "birim": "mg/m2",
         "cap_aralik": None, "et_aralik": None}
    d = MaddeDialog(m, [])
    d._tamam()
    assert d.lbl_hata.text() == "" and d.sonuc["birim"] == "mg/m²"


def test_madde_penceresi_eski_charpy_kriteri_gorunur(app):
    m = {"id": "m1", "kontrol": "charpy", "grup": "", "kaynak": "9.8", "tur": "sayisal",
         "kriter": "charpy", "alt": 40.0, "ust": None, "birim": "J",
         "cap_aralik": None, "et_aralik": None}
    d = MaddeDialog(m, [])
    assert d.cmb_kriter.currentData() == "charpy"
    assert "eski" in d.cmb_kriter.currentText()
    assert d.madde() == m                         # düzenleme penceresi eski maddeyi bozmaz
    d._tamam()                                    # ama yeni kural: eski ad ile Tamam reddedilir
    assert "eski" in d.lbl_hata.text() and d.sonuc is None


def test_gerekceyle_duzeltmede_madde_penceresi_katalog_denetimi_yapmaz(app, monkeypatch):
    """Doğrulama ORTA-B (2026-11-27): kilitli kaydın gerekçeyle düzeltmesi yapı denetimiyle kalır
    (§2.5): eski sayısal madde (eski kriter, serbest birim, alt/üst tolerans) yazım düzeltmesi için
    kaydedilebilmeli. Taslakta pencere katalog denetimi yapar."""
    import app.sartname_page as SP
    gorulen = []

    class _Sahte:
        def __init__(self, *a, katalog=True, **k):
            gorulen.append(katalog)

        def exec(self):
            return SP.QDialog.DialogCode.Rejected
    monkeypatch.setattr(SP, "MaddeDialog", _Sahte)
    p, k = sayfa(rol=K.YONETICI, girdi=lambda *a: "yazım")
    p.kaydi_yukle(kayit())
    p._qt_madde(None, [], "m9")
    p.kaydi_yukle(kayit(S.YURURLUKTE))
    p.duzelt_ac()
    p._qt_madde(None, [], "m9")
    assert gorulen == [True, False]


def test_duzeltme_kipinde_gercek_pencere_eski_maddeyi_kaydeder(app):
    """Doğrulama DÜŞÜK-1 (2026-11-27): MaddeDialog(katalog=False)._tamam eski maddeyi kabul eder."""
    m = {"id": "m1", "kontrol": "charpy", "grup": "", "kaynak": "9.8 düzeltildi", "tur": "sayisal",
         "kriter": "charpy", "alt": 40.0, "ust": None, "birim": "J",
         "cap_aralik": None, "et_aralik": None}
    d = MaddeDialog(m, [], katalog=False)
    d._tamam()
    assert d.sonuc == m and d.lbl_hata.text() == ""


# ── Plan 5c-4c: madde penceresi (spec §4.1) ──
def _sayisal_pencere(kontrol, kriter, **alanlar):
    d = MaddeDialog(None, [], yeni_id="m1")
    d.cmb_tur.setCurrentIndex(d.cmb_tur.findData("sayisal"))
    d.cmb_kontrol.setCurrentIndex(d.cmb_kontrol.findData(kontrol))
    d.cmb_kriter.setCurrentIndex(d.cmb_kriter.findData(kriter))
    for ad, v in alanlar.items():
        getattr(d, ad).setText(v)
    d.ed_kaynak.setText("5.2")
    return d


def test_5c4c_alanlar_kriter_turune_gore_acilir(app):
    d = _sayisal_pencere("et_kalinligi", "et")                       # tolerans
    assert "Tolerans" in d.lbl_kriter_turu.text()
    assert (d.ed_eksi.isEnabled(), d.ed_arti.isEnabled(), d.ed_alt.isEnabled(),
            d.ed_ust.isEnabled()) == (True, True, False, False)
    assert d.cmb_bos_uc.isEnabled()
    d.cmb_kontrol.setCurrentIndex(d.cmb_kontrol.findData("hidrostatik"))
    d.cmb_kriter.setCurrentIndex(d.cmb_kriter.findData("p_test"))    # min
    assert "En az" in d.lbl_kriter_turu.text()
    assert (d.ed_eksi.isEnabled(), d.ed_alt.isEnabled(), d.ed_ust.isEnabled()) == (False, True, False)
    assert not d.cmb_bos_uc.isEnabled()                              # boş uç yalnız tolerans / aralık
    d.cmb_kontrol.setCurrentIndex(d.cmb_kontrol.findData("ovalite"))   # maks
    assert (d.ed_alt.isEnabled(), d.ed_ust.isEnabled()) == (False, True)
    d.cmb_kontrol.setCurrentIndex(d.cmb_kontrol.findData("kaplama_kalinlik_epoksi"))
    d.cmb_kriter.setCurrentIndex(d.cmb_kriter.findData("k1_fbe_kalinlik"))   # aralık
    assert (d.ed_alt.isEnabled(), d.ed_ust.isEnabled(), d.cmb_bos_uc.isEnabled()) == (True, True, True)


def test_5c4c_tur_degisince_kapanan_alanin_metni_silinir(app):
    d = _sayisal_pencere("hidrostatik", "p_test", ed_alt="70")
    d.cmb_kontrol.setCurrentIndex(d.cmb_kontrol.findData("ovalite"))
    assert d.ed_alt.text() == "" and d.ed_ust.text() == ""
    d.ed_ust.setText("1")
    assert d.madde(katalog=True)["alt"] is None


def test_5c4c_birim_listesi_kritere_gore_ve_standart_birim_basta(app):
    d = _sayisal_pencere("et_kalinligi", "et")
    assert [d.cmb_birim.itemData(i) for i in range(d.cmb_birim.count())] == ["mm", "%t"]
    d.cmb_kontrol.setCurrentIndex(d.cmb_kontrol.findData("hidrostatik"))
    d.cmb_kriter.setCurrentIndex(d.cmb_kriter.findData("p_test"))
    assert [d.cmb_birim.itemData(i) for i in range(d.cmb_birim.count())] == ["bar", "MPa", "%SMYS"]


def test_5c4c_standart_degeri_ornegi_dayanagi_gosterir(app):
    d = _sayisal_pencere("et_kalinligi", "et")
    assert "API 5L 47 Table 11" in d.lbl_standart.text()
    d.cmb_kontrol.setCurrentIndex(d.cmb_kontrol.findData("kaplama_cozunur_tuz"))
    d.cmb_kriter.setCurrentIndex(d.cmb_kriter.findData("k2_tuz"))
    assert "ISO 21809-2 Tablo 3" in d.lbl_standart.text()   # V-P7-31: TR arayüzde Tablo


def test_5c4c_tolerans_eksi_arti_ve_bos_uc(app):
    d = _sayisal_pencere("et_kalinligi", "et", ed_eksi="0,04")
    m = d.madde(katalog=True)
    assert m["eksi"] == 0.04 and m.get("arti") is None and m["birim"] == "mm" and "bos_uc" not in m
    d.cmb_bos_uc.setCurrentIndex(d.cmb_bos_uc.findData("sinirsiz"))
    m = d.madde(katalog=True)
    assert m["bos_uc"] == "sinirsiz"
    d.ed_eksi.setText(""); d.ed_arti.setText("")
    with pytest.raises(S.SartnameHatasi, match="eksi ya da artı"):
        d.madde()


def test_5c4c_tolerans_negatif_girilince_hata(app):
    d = _sayisal_pencere("et_kalinligi", "et", ed_eksi="-0,04")
    with pytest.raises(S.SartnameHatasi, match="işaretsiz"):
        d.madde()


def test_5c4c_carpan_standart_degerin_orani(app):
    d = _sayisal_pencere("et_kalinligi", "et")
    d.chk_carpan.setChecked(True)
    d.ed_carpan.setText("0,5")
    assert not d.ed_eksi.isEnabled() and not d.cmb_birim.isEnabled()
    m = d.madde(katalog=True)
    assert m["carpan"] == 0.5 and m["birim"] == "" and m.get("eksi") is None
    d.chk_carpan.setChecked(False)
    assert d.ed_eksi.isEnabled() and d.cmb_birim.isEnabled()
    d.ed_eksi.setText("0,1")
    assert "carpan" not in d.madde()
    d.chk_carpan.setChecked(True); d.ed_carpan.setText("0")
    with pytest.raises(S.SartnameHatasi, match="çarpan"):
        d.madde()


def test_5c4c_carpan_kayittan_yuklenir_ve_geri_yazilir(app):
    m = {"id": "m1", "kontrol": "et_kalinligi", "grup": "", "kaynak": "5.2", "tur": "sayisal",
         "kriter": "et", "alt": None, "ust": None, "birim": "", "carpan": 0.75,
         "cap_aralik": None, "et_aralik": None}
    d = MaddeDialog(m, [])
    assert d.chk_carpan.isChecked() and d.ed_carpan.text() == "0,75"
    assert d.madde(katalog=True) == m


@pytest.mark.parametrize("dosya, mid, alan", [
    ("kurum_as_5410", "s5", "kesin"), ("kurum_b_ozel", "s6", "tavan"),
    ("kurum_b_ozel", "s10", "yalniz_tam_kalinlik")])
def test_pencerede_olmayan_alanlar_kayitta_korunur(app, dosya, mid, alan):
    """Kod partisi E1 alanları (kesin, tavan, yalniz_tam_kalinlik) ve bilinmeyen alanlar
    pencerede düzenlenmez; açıp Tamam'a basmak onları silmez. Açıklama (metin) penceredendir.
    Maddeler başlangıç tohumlarından (E1 kurallarına uygun gerçek maddeler)."""
    import json
    from pathlib import Path
    yol = Path(__file__).resolve().parents[1] / "tools" / "sartname_baslangic" / f"{dosya}.json"
    veri = json.loads(yol.read_text(encoding="utf-8"))
    m = dict(next(x for x in veri["maddeler"] if x["id"] == mid))
    assert alan in m
    m["gelecek_alan"] = {"x": 1}
    m["metin"] = {"tr": "Açıklama", "en": "Note"}
    d = MaddeDialog(m, veri["gruplar"])

    def dolu(x):          # pencere boş alanları None olarak yazar (normal biçim); karşılaştırma dolularla
        return {k: v for k, v in x.items() if v is not None}
    assert dolu(d.madde(katalog=True)) == dolu(m)
    d.ed_aciklama_tr.setText("Yeni açıklama")
    assert dolu(d.madde()) == dolu(dict(m, metin={"tr": "Yeni açıklama", "en": "Note"}))


def test_tur_degisince_eski_turun_alanlari_tasinmaz(app):
    m = {"id": "m1", "kontrol": "et_kalinligi", "grup": "", "kaynak": "5.2", "tur": "sayisal",
         "kriter": "et", "alt": None, "ust": None, "birim": "", "carpan": 0.75,
         "cap_aralik": None, "et_aralik": None, "kesin": True, "tavan": 12.5}
    d = MaddeDialog(m, [])
    d.cmb_tur.setCurrentIndex(d.cmb_tur.findData("uygulanmaz"))
    d.ed_gerekce_tr.setText("Yok"); d.ed_gerekce_en.setText("None")
    assert d.madde() == {"id": "m1", "kontrol": "et_kalinligi", "grup": "", "kaynak": "5.2",
                         "tur": "uygulanmaz", "gerekce": {"tr": "Yok", "en": "None"}}


def test_5c4c_carpan_oran_olarak_girilir_ve_okunan_gosterilir(app):
    """V-5c4c-4: çarpan yüzde değil ORAN (0,75 yazılır, kayıtta 0,75); canlı okunan değer."""
    d = _sayisal_pencere("et_kalinligi", "et")
    d.chk_carpan.setChecked(True)
    d.ed_carpan.setText("0,75")
    assert d.madde(katalog=True)["carpan"] == 0.75
    assert d.lbl_okunan.text() == "Çarpan = 0,75 (standart değer × %75)"   # ORTA-1: yüzde de
    d.ed_carpan.setText("1.250,5")                   # TR: nokta binlik
    assert d.madde()["carpan"] == 1250.5
    d.ed_carpan.setText("0.75")                       # TR'de bozuk gruplama: hata
    with pytest.raises(S.SartnameHatasi):
        d.madde()

def test_carpan_ingilizce_ozet_ve_okunan_yuzde(app, ingilizce):
    """ORTA-1 / ORTA-2: EN arayüzde oran nokta ondalıklı, yüzde EN yazımıyla."""
    from app.sartname_page import madde_ozeti
    m = {"id": "m1", "kontrol": "et_kalinligi", "grup": "", "kaynak": "5.2", "tur": "sayisal",
         "kriter": "et", "alt": None, "ust": None, "birim": "", "carpan": 0.75}
    assert madde_ozeti(m, [])[3] == "0.75 × std."
    d = _sayisal_pencere("et_kalinligi", "et")
    d.chk_carpan.setChecked(True)
    d.ed_carpan.setText("0.75")
    assert d.lbl_okunan.text() == "Multiplier = 0.75 (standard value × 75%)"


def _carpan_tamam(metin, cevap):
    """Çarpan yazılı pencerede Tamam; büyük çarpan sorusu enjekte (cevap) ve kaydedilir."""
    d = _sayisal_pencere("et_kalinligi", "et")
    d.chk_carpan.setChecked(True)
    d.ed_carpan.setText(metin)
    sorular = []
    d.soru = lambda baslik, soru: sorular.append(soru) or cevap
    d._tamam()
    return d, sorular


@pytest.mark.parametrize("metin", ["0,75", "1", "9,99"])
def test_carpan_10_altinda_soru_sorulmaz(app, metin):
    d, sorular = _carpan_tamam(metin, False)
    assert sorular == [] and d.sonuc is not None and d.result() == 1


def test_carpan_10_ve_ustunde_onay_hayir_pencere_acik_kalir(app):
    """ORTA-1 (V-KP-21): eski alışkanlıkla "75" yazan 75 kat standart girmesin: Hayır = pencere açık."""
    d, sorular = _carpan_tamam("75", False)
    assert len(sorular) == 1 and "75" in sorular[0] and "%7500" in sorular[0]
    assert d.sonuc is None and d.result() == 0
    d, sorular = _carpan_tamam("10", False)
    assert len(sorular) == 1 and d.sonuc is None


def test_carpan_10_ve_ustunde_onay_evet_kaydedilir(app):
    """Üst sınır yok: kullanıcı onaylarsa büyük çarpan da kaydedilir."""
    d, sorular = _carpan_tamam("75", True)
    assert len(sorular) == 1 and d.sonuc["carpan"] == 75.0 and d.result() == 1



def test_5c4c_carpan_ingilizce_kipte_nokta_ondalik(app, ingilizce):
    d = _sayisal_pencere("et_kalinligi", "et")
    d.chk_carpan.setChecked(True)
    d.ed_carpan.setText("0.75")
    assert d.madde(katalog=True)["carpan"] == 0.75


def test_5c4c_eski_kayit_orani_degismeden_yuklenir_ve_yazilir(app):
    """Eski kayıtlar zaten oran saklıyordu (0,5 = %50): göç yok, pencere aynı oranı gösterir."""
    m = {"id": "m1", "kontrol": "et_kalinligi", "grup": "", "kaynak": "5.2", "tur": "sayisal",
         "kriter": "et", "alt": None, "ust": None, "birim": "", "carpan": 0.5,
         "cap_aralik": None, "et_aralik": None}
    d = MaddeDialog(m, [])
    assert d.ed_carpan.text() == "0,5"
    assert d.madde(katalog=True)["carpan"] == 0.5


def test_5c4c_metin_alani_girilir_yuklenir_bos_birakilirsa_yazilmaz(app):
    """V-5c4c-8: TR/EN açıklama metni (metin) pencerede girilir; boş = alan yok."""
    d = _sayisal_pencere("et_kalinligi", "et", ed_eksi="0,1")
    assert "metin" not in d.madde(katalog=True)
    d.ed_aciklama_tr.setText("Şartname 5.2 özel koşul"); d.ed_aciklama_en.setText("Spec 5.2 special")
    m = d.madde(katalog=True)
    assert m["metin"] == {"tr": "Şartname 5.2 özel koşul", "en": "Spec 5.2 special"}
    d2 = MaddeDialog(m, [])
    assert d2.ed_aciklama_tr.text() == "Şartname 5.2 özel koşul"
    assert d2.ed_aciklama_en.text() == "Spec 5.2 special"
    assert d2.madde(katalog=True) == m
    d2.ed_aciklama_tr.setText(""); d2.ed_aciklama_en.setText("")
    assert "metin" not in d2.madde(katalog=True)      # silinince alan kaybolur


def test_5c4c_metin_yalniz_en_girilirse_kaydedilir(app):
    d = _sayisal_pencere("et_kalinligi", "et", ed_eksi="0,1", ed_aciklama_en="only en")
    assert d.madde(katalog=True)["metin"] == {"tr": "", "en": "only en"}


def test_5c4c_aralik_acik_uc_ve_dahil_bayragi(app):
    d = _sayisal_pencere("et_kalinligi", "et", ed_eksi="0,1", ed_cap_max="14,3")
    d.chk_cap_ust_dahil.setChecked(False)
    m = d.madde(katalog=True)
    assert m["cap_aralik"] == [None, 14.3] and m["cap_dahil"] == [True, False]
    assert m["et_aralik"] is None and "et_dahil" not in m
    d.ed_cap_max.setText("")                         # iki uç boş: aralık yok, dahil bayrağı yazılmaz
    m = d.madde(katalog=True)
    assert m["cap_aralik"] is None and "cap_dahil" not in m


def test_5c4c_aralik_varsayilan_dahil_yazilmaz(app):
    d = _sayisal_pencere("et_kalinligi", "et", ed_eksi="0,1", ed_et_min="5", ed_et_max="15")
    m = d.madde(katalog=True)
    assert m["et_aralik"] == [5.0, 15.0] and "et_dahil" not in m


def test_5c4c_kalite_listesi(app):
    d = _sayisal_pencere("et_kalinligi", "et", ed_eksi="0,1", ed_kalite="X60M, X70M ,")
    assert d.madde(katalog=True)["kalite"] == ["X60M", "X70M"]
    d.ed_kalite.setText("X60M, X60M")
    with pytest.raises(S.SartnameHatasi, match="kalite"):
        d.madde()
    d.ed_kalite.setText("")
    assert "kalite" not in d.madde(katalog=True)


def test_5c4c_yeni_alanlarin_hepsi_kayittan_yuklenir(app):
    m = {"id": "m1", "kontrol": "et_kalinligi", "grup": "", "kaynak": "5.2", "tur": "sayisal",
         "kriter": "et", "alt": None, "ust": None, "eksi": 0.04, "birim": "%t",
         "bos_uc": "sinirsiz", "cap_aralik": [508.0, None], "cap_dahil": [False, True],
         "et_aralik": [5.0, 15.0], "et_dahil": [True, False], "kalite": ["X60M"],
         "metin": {"tr": "özel", "en": "special"}}
    d = MaddeDialog(m, [])
    assert d.ed_eksi.text() == "0,04" and d.cmb_birim.currentData() == "%t"
    assert d.cmb_bos_uc.currentData() == "sinirsiz"
    assert not d.chk_cap_alt_dahil.isChecked() and d.chk_cap_ust_dahil.isChecked()
    assert d.chk_et_alt_dahil.isChecked() and not d.chk_et_ust_dahil.isChecked()
    assert d.ed_kalite.text() == "X60M"
    assert d.madde(katalog=True) == m                 # açıklama (TR/EN) dahil gidiş-dönüş


def test_5c4c_okunan_deger_anlik_gosterilir(app):
    d = _sayisal_pencere("et_kalinligi", "et")
    d.ed_eksi.setText("0,04")
    assert "0,04" in d.lbl_okunan.text() and "mm" in d.lbl_okunan.text()
    d.ed_arti.setText("1.500")                       # TR: nokta binlik → 1500
    assert "1500 mm" in d.lbl_okunan.text()
    d.ed_arti.setText("1.5")                         # bozuk gruplama → hata gösterilir
    assert "okunamadı" in d.lbl_okunan.text()
    d.ed_arti.setText("")
    d.ed_eksi.setText("")
    assert d.lbl_okunan.text() == ""


def test_okunan_deger_cok_buyuk_sayi_kirmizi_hata_istisna_yok(app):
    """Yeniden inceleme YENİ-ORTA-1: 1e22 madde penceresinde de istisna değil kırmızı hata."""
    d = _sayisal_pencere("et_kalinligi", "et")
    d.ed_eksi.blockSignals(True)
    d.ed_eksi.setText("1" + "0" * 22)
    d.ed_eksi.blockSignals(False)
    d._okunan_guncelle()
    assert "çok büyük" in d.lbl_okunan.text()
    d.ed_eksi.setText("2" + "0" * 22)
    assert "çok büyük" in d.lbl_okunan.text()


def test_5c4c_uc_basamakli_kayit_yuklenince_ayni_deger_okunur(app):
    m = {"id": "m1", "kontrol": "et_kalinligi", "grup": "", "kaynak": "5.2", "tur": "sayisal",
         "kriter": "et", "alt": None, "ust": None, "eksi": 1.234, "arti": None, "birim": "mm",
         "cap_aralik": None, "et_aralik": None}
    d = MaddeDialog(m, [])
    assert d.ed_eksi.text() == "1,234"                 # TR biçiminde yüklenir (V-5c4c-5)
    assert d.madde(katalog=True)["eksi"] == 1.234     # gidiş-dönüş: aynı değer
    d.ed_eksi.setText("2.345")                         # kullanıcının yazdığı: TR'de nokta binlik = 2345
    assert d.madde()["eksi"] == 2345.0
    d.ed_eksi.setText("2.34")                          # bozuk gruplama: hata
    with pytest.raises(S.SartnameHatasi, match="okunamadı"):
        d.madde()


def test_5c4c_madde_ozeti_ve_ipucu(app):
    from app.sartname_page import madde_ipucu, madde_ozeti
    base = {"id": "m1", "kontrol": "et_kalinligi", "grup": "", "kaynak": "5.2", "tur": "sayisal",
            "kriter": "et", "alt": None, "ust": None, "birim": "mm"}
    ozet = lambda **k: madde_ozeti(dict(base, **k), [])[3]    # noqa: E731
    assert ozet(eksi=0.04) == "−0,04 mm / std. artı"
    assert ozet(eksi=0.04, arti=0.87, bos_uc="sinirsiz") == "−0,04 mm / +0,87 mm"
    assert ozet(arti=0.87, bos_uc="sinirsiz") == "sınırsız eksi / +0,87 mm"
    assert ozet(carpan=0.5, birim="") == "0,5 × std."          # ORTA-2: oran, pencereyle aynı
    assert ozet(carpan=0.75, birim="") == "0,75 × std."
    assert ozet(eksi=0.04, et_aralik=[None, 8.7]) == "−0,04 mm / std. artı · t ≤ 8,7"
    assert ozet(eksi=0.04, cap_aralik=[508.0, 1422.0], et_dahil=None) == \
        "−0,04 mm / std. artı · Ø 508–1422"
    assert ozet(eksi=0.04, et_aralik=[5.0, 15.0], et_dahil=[False, True]) == \
        "−0,04 mm / std. artı · t > 5, ≤ 15"
    assert ozet(eksi=0.04, kalite=["X60M", "X70M"]) == "−0,04 mm / std. artı · X60M, X70M"
    m = dict(base, eksi=0.04, et_aralik=[None, 8.7])
    ipucu = madde_ipucu(m, madde_ozeti(m, [])[3])
    assert "Tolerans" in ipucu and "−0,04 mm" in ipucu and "t ≤ 8,7" in ipucu


def test_madde_ozeti_ingilizce_arayuzde_nokta_ondalik(app):
    """V-5c4c-2: tablo özeti arayüz diline uyar (EN nokta); kayıttaki değer değişmez."""
    from app.sartname_page import madde_ozeti
    m = {"id": "m1", "kontrol": "et_kalinligi", "grup": "", "kaynak": "5.2", "tur": "sayisal",
         "kriter": "et", "alt": None, "ust": None, "birim": "mm", "eksi": 0.04, "arti": 0.87,
         "bos_uc": "sinirsiz"}
    dil.ayarla("en")
    try:
        assert madde_ozeti(m, [])[3] == "−0.04 mm / +0.87 mm"
    finally:
        dil.ayarla("tr")
    assert madde_ozeti(m, [])[3] == "−0,04 mm / +0,87 mm" and m["eksi"] == 0.04


# ── O-3 (2026-12-09 denetim): birim / çarpan değişince geçersizleşen gizli alan Tamam'da sorulur ──
def _o3_pencere(dosya, mid, cevap):
    import json
    from pathlib import Path
    yol = Path(__file__).resolve().parents[1] / "tools" / "sartname_baslangic" / f"{dosya}.json"
    veri = json.loads(yol.read_text(encoding="utf-8"))
    d = MaddeDialog(dict(next(x for x in veri["maddeler"] if x["id"] == mid)), veri["gruplar"])
    d.chk_carpan.setChecked(True)                    # çarpanlı: tavan / kesin artık geçersiz
    d.ed_carpan.setText("0,5")
    sorular = []
    d.soru = lambda baslik, soru: sorular.append(soru) or cevap
    d._tamam()
    return d, sorular


@pytest.mark.parametrize("dosya, mid, alan", [("kurum_b_ozel", "s6", "tavan"),
                                              ("kurum_as_5410", "s5", "kesin")])
def test_o3_gecersiz_gizli_alan_evet_birakilir_kaydedilir(app, dosya, mid, alan):
    d, sorular = _o3_pencere(dosya, mid, True)
    assert len(sorular) == 1 and alan in sorular[0]
    assert d.result() == 1 and alan not in d.sonuc and d.sonuc["carpan"] == 0.5
    S.madde_dogrula(d.sonuc, set(), tam=True, katalog=True)


@pytest.mark.parametrize("dosya, mid", [("kurum_b_ozel", "s6"), ("kurum_as_5410", "s5")])
def test_o3_gecersiz_gizli_alan_hayir_pencere_acik(app, dosya, mid):
    d, sorular = _o3_pencere(dosya, mid, False)
    assert len(sorular) == 1 and d.sonuc is None and d.result() == 0 and d.lbl_hata.text()


def test_o3_gecerli_gizli_alan_soru_yok_korunur(app):
    import json
    from pathlib import Path
    yol = Path(__file__).resolve().parents[1] / "tools" / "sartname_baslangic" / "kurum_b_ozel.json"
    veri = json.loads(yol.read_text(encoding="utf-8"))
    d = MaddeDialog(dict(next(x for x in veri["maddeler"] if x["id"] == "s6")), veri["gruplar"])
    sorular = []
    d.soru = lambda baslik, soru: sorular.append(soru) or False
    d._tamam()
    assert sorular == [] and d.sonuc["tavan"] == 3.2
