# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""ITP sekmesi: kayıtlı sipariş listesi + düzenleyici (Plan 5a, K12/K13/K15).
Geçici klasörde Database; gerçek data/ ve yedek/ klasörlerine dokunulmaz."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import database, kimlik as K  # noqa: E402
from app import itp_page  # noqa: E402
from app.itp import kayit as R  # noqa: E402
from app import musteri as musteri_kural  # noqa: E402
from app.itp_sekme import ITPSekme  # noqa: E402
from PySide6.QtWidgets import QMessageBox  # noqa: E402
from tests import _musteri_sahte as sahte  # noqa: E402
from tests._musteri_sahte import UcSecim  # noqa: E402

SIFRE = "Guclu-Sifre-1"
# tools/ornek_cikti.py örnek başlıklarındaki (kurgusal) müşteri adları; "kurum_as" örneği ilkini kullanır
ORNEK_MUSTERI = "ÖRNEK MÜHENDİSLİK LTD."
DIGER_MUSTERI = "EXAMPLE CUSTOMER LTD."


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(database, "DATA_FILE", str(tmp_path / "data" / "data.json"))
    monkeypatch.setattr(database, "BACKUP_DIR", str(tmp_path / "yedek"))
    d = database.Database()
    # kurgusal firma (şema 6). V-M-6: örnek siparişin müşterisi ayardaki firma adıdır; bu testler
    # örnek müşteriyi (ORNEK_MUSTERI kartı) kullandığından firma adı o olur
    d.firma_kaydet(ORNEK_MUSTERI, None, beklenen=d.firma())
    for ad in (ORNEK_MUSTERI, DIGER_MUSTERI):                  # müşteri listeden seçilir (G4)
        d.add_musteri(musteri_kural.kayit_kur(ad))
    yield d
    d._c.close()


@pytest.fixture(autouse=True)
def _modal_yama(monkeypatch):
    """Modal pencere testte asılı kalır (kayıt hatasında QMessageBox, müşteri pencereleri):
    hepsi yamalı; testler gerekirse kendi cevaplarını enjekte eder."""
    sahte.yama(monkeypatch)
    monkeypatch.setattr(itp_page.MusteriSecDialog, "exec", lambda self: 0)
    # V-M-31: müşteri seçilince belge adı sorusu; varsayılan cevap kart adı (özel değil)
    monkeypatch.setattr(itp_page.ITPPage, "_belge_adi_sor", lambda self, varsayilan, kart_adi: varsayilan)
    for ad in ("warning", "information", "critical"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda *a, **k: QMessageBox.StandardButton.Yes))


def oturum(db, rol):
    ad = f"k{rol}"
    K.kullanici_ekle(db._c, ad, SIFRE, rol, yapan=None)
    db.kullanici = K.giris(db._c, ad, SIFRE)


class Cevaplar:
    """Enjekte edilen diyalog cevapları (sırayla tüketilir)."""
    def __init__(self, *girdiler, uc="kaydet"):
        self.girdiler, self.uc, self.mesajlar = list(girdiler), uc, []

    def girdi(self, baslik, etiket, varsayilan=""):
        return self.girdiler.pop(0) if self.girdiler else None

    def uc_secenek(self, baslik, metin):
        return self.uc

    def mesaj(self, tur, baslik, metin):
        self.mesajlar.append((tur, baslik, metin))
        return True


def sekme(db, c=None):
    c = c or Cevaplar()
    return ITPSekme(db, mesaj=c.mesaj, girdi=c.girdi, uc_secenek=c.uc_secenek), c


def kaydet_onizlemeli(e):
    """V-KP-74 kararı (2026-12-09, kp-k0) «Önce önizleme göster»: güncel önizleme yoksa ilk Kaydet
    yalnız Oluştur'u çalıştırıp önizlemeyi gösterir (kaydetmez); kullanıcı ikinci kez basar."""
    if e.dokuman is None:
        assert not e.kaydet()
    return e.kaydet()


def ornek_kaydet(s, no="QP-1"):
    s.yeni()
    s.editor.ornek_yukle("kurum_as")
    s.editor.alanlar["dokuman_no"].setText(no)
    assert kaydet_onizlemeli(s.editor)


def test_baslangicta_liste_ekrani(app, db):
    s, _ = sekme(db)
    assert s.currentWidget() is s.liste and s.tablo.rowCount() == 0


def test_yeni_kaydet_listede_gorunur_ve_kalici(app, db):
    s, _ = sekme(db)
    ornek_kaydet(s)
    assert len(db.get_itp()) == 1 and db.get_itp()[0]["no"] == "QP-1"
    assert s.listeye_don() and s.currentWidget() is s.liste
    assert s.tablo.item(0, 0).text() == "QP-1" and s.tablo.item(0, 6).text() == "Taslak"


def test_ayni_kaydi_tekrar_kaydetmek_gunceller(app, db):
    s, _ = sekme(db)
    ornek_kaydet(s)
    s.editor.alanlar["proje"].setText("Değişti")
    assert kaydet_onizlemeli(s.editor)
    assert len(db.get_itp()) == 1 and db.get_itp()[0]["baslik"]["proje"] == "Değişti"


def test_bos_dokuman_no_kaydedilmez(app, db):
    s, c = sekme(db)
    s.yeni()
    s.editor.ornek_yukle("kurum_as")
    s.editor.alanlar["dokuman_no"].setText("")
    assert not kaydet_onizlemeli(s.editor) and db.get_itp() == []
    assert c.mesajlar[-1][0] == "hata" and "Doküman No" in c.mesajlar[-1][2]


def test_arama_turkce_harf_katlamali(app, db):
    s, _ = sekme(db)
    ornek_kaydet(s, "KP-ÖRNEK-İ1")
    s.listeye_don()
    s.arama.setText("örnek-i1")
    assert not s.tablo.isRowHidden(0)
    s.arama.setText("yok-boyle")
    assert s.tablo.isRowHidden(0)


def test_onay_kilitler_ve_salt_okunur_acilir(app, db):
    s, _ = sekme(db, Cevaplar("05.11.2026", "yazı 1"))
    ornek_kaydet(s)
    s.listeye_don()
    s.onayla(0)
    assert db.get_itp()[0]["durum"] == R.ONAYLI
    assert s.tablo.item(0, 6).text() == "🔒 Onaylı (05.11.2026)"
    s.ac(0)
    assert s.editor.salt_okunur and s.editor.btn_kaydet.isHidden()


def test_yeni_rev_eskiyi_revize_yapar_yeni_taslak_acar(app, db):
    s, _ = sekme(db)
    ornek_kaydet(s)
    s.listeye_don()
    s.yeni_rev(0)
    revler = sorted((r["rev"], r["durum"]) for r in db.get_itp())
    assert revler == [("0", R.REVIZE), ("1", R.TASLAK)]
    assert s.currentWidget() is s.editor and s.editor.alanlar["rev"].text() == "1"


def test_kopyala_yeni_no_ister(app, db):
    s, _ = sekme(db, Cevaplar("QP-9"))
    ornek_kaydet(s)
    s.listeye_don()
    s.kopyala(0)
    assert sorted(r["no"] for r in db.get_itp()) == ["QP-1", "QP-9"]


def test_kaydedilmemis_degisiklikte_soru(app, db):
    c = Cevaplar(uc="vazgec")
    s, _ = sekme(db, c)
    ornek_kaydet(s)
    s.editor.alanlar["proje"].setText("kaydedilmedi")
    assert not s.listeye_don() and s.currentWidget() is s.editor
    c.uc = "atla"
    assert s.listeye_don() and db.get_itp()[0]["baslik"]["proje"] != "kaydedilmedi"


def test_kapatilabilir_kaydet_secenegi_kaydeder(app, db):
    s, _ = sekme(db, Cevaplar(uc="kaydet"))
    ornek_kaydet(s)
    s.editor.alanlar["proje"].setText("son hal")
    # V-KP-74 (2026-12-09, kp-k0): «Kaydet» seçeneği de önce önizleme gösterir; kapanmaz, kaydetmez
    assert not s.kapatilabilir() and db.get_itp()[0]["baslik"]["proje"] != "son hal"
    assert s.editor.dokuman is not None and s.currentWidget() is s.editor
    assert s.kapatilabilir() and db.get_itp()[0]["baslik"]["proje"] == "son hal"


def test_taslak_sil(app, db):
    s, _ = sekme(db)
    ornek_kaydet(s)
    s.listeye_don()
    s.sil(0)
    assert db.get_itp() == [] and s.tablo.rowCount() == 0


def test_okuyucu_yalniz_goruntuler(app, db):
    s0, _ = sekme(db)
    ornek_kaydet(s0)
    oturum(db, K.OKUYUCU)
    s, _ = sekme(db)
    s.tablo.selectRow(0)
    for b in (s.btn_yeni, s.btn_kopyala, s.btn_onay, s.btn_yeni_rev, s.btn_sil):
        assert b.isHidden()
    s.ac(0)
    assert s.editor.salt_okunur and s.editor.btn_excel.isHidden()
    assert s.editor.dokuman is not None


def test_aktarim_son_aktarimi_kaydeder(app, db, tmp_path, monkeypatch):
    monkeypatch.setattr(itp_page.QFileDialog, "getSaveFileName",
                        lambda *a, **k: (str(tmp_path / "x.xlsx"), ""))
    s, _ = sekme(db)
    ornek_kaydet(s)
    assert s.editor.excel_aktar()
    assert db.get_itp()[0]["son_aktarim"] is not None and db.get_itp()[0]["durum"] == R.TASLAK


def test_baska_yerde_degisen_kayit_cakisma_mesaji(app, db):
    s, c = sekme(db)
    ornek_kaydet(s)
    kid, surum = db.anahtar("itp", 0)
    database.kayit_guncelle(db._c, "itp", kid, dict(db.get_itp()[0], rev="0"), surum,
                            "tablet", "tablet")
    s.editor.alanlar["proje"].setText("çakışan")
    assert not kaydet_onizlemeli(s.editor)
    assert c.mesajlar[-1][0] == "hata" and "değiştirildi" in c.mesajlar[-1][2]


def test_tema_durumu_acik_kaydi_korur(app, db):
    s, _ = sekme(db)
    ornek_kaydet(s)
    s.editor.alanlar["proje"].setText("yarım")
    d = s.durum()
    yeni, _ = sekme(db)
    yeni.durumu_yukle(d)
    assert yeni.currentWidget() is yeni.editor and yeni.editor.alanlar["proje"].text() == "yarım"
    assert yeni.editor.degisti
    yeni.editor.kaydet()
    assert len(db.get_itp()) == 1                    # aynı kayda yazıldı (yeni kayıt değil)


# ── ana pencere ──────────────────────────────────────────────────────
from app.main_window import MainWindow  # noqa: E402


@pytest.fixture
def pencere(app, db):
    # tests/test_giris_arayuz.py deseni: zamanlayıcılar durur; uygulama geneli olay süzgeci
    # test sonunda kaldırılır (kaldırılmazsa çöp toplamada süreç çöker)
    p = MainWindow(db)
    for z in (p.oto_kontrol_zamanlayici, p.daily_timer, p.dis_degisiklik_zamanlayici,
              p.bos_kilit_zamanlayici):
        z.stop()
    yield p
    p._zorla_kapat = True
    p.close()
    QApplication.instance().removeEventFilter(p)


def test_ana_pencerede_itp_sekmesi_indeks_5(pencere):
    assert isinstance(pencere.itp_page, ITPSekme)
    assert pencere.stacked.widget(5) is pencere.itp_page


def test_kilit_iptalinde_sorulmaz_kaydedilmez(pencere):
    s = pencere.itp_page
    sorulan = []
    s.uc_secenek = lambda *a: sorulan.append(a) or "kaydet"
    ornek_kaydet(s)
    s.editor.alanlar["proje"].setText("kilitte kaybolmalı")
    pencere._zorla_kapat = True
    pencere.close()
    assert sorulan == [] and pencere.db.get_itp()[0]["baslik"]["proje"] != "kilitte kaybolmalı"


def test_tema_degisiminde_acik_kayit_korunur(pencere):
    s = pencere.itp_page
    ornek_kaydet(s)
    s.editor.alanlar["proje"].setText("tema öncesi")
    pencere.toggle_theme()
    yeni = pencere.itp_page
    assert yeni is not s and yeni.currentWidget() is yeni.editor
    assert yeni.editor.alanlar["proje"].text() == "tema öncesi"


def test_kapanis_olayi_reddedilir(pencere):
    from PySide6.QtGui import QCloseEvent
    s = pencere.itp_page
    s.uc_secenek = lambda *a: "vazgec"
    ornek_kaydet(s)
    s.editor.alanlar["proje"].setText("yarım")
    olay = QCloseEvent()
    pencere.closeEvent(olay)
    assert not olay.isAccepted()
    assert s.currentWidget() is s.editor and s.editor.degisti


# ── doğrulama ajanı bulguları (2026-11-01) ───────────────────────────
def uc_kayit(db):
    b, kalemler, _ = itp_page._ornek_siparis("kurum_as")
    import dataclasses
    for no in ("QP-A", "QP-B", "QP-C"):
        db.add_itp(R.kayit_kur("kp_ciplak", dataclasses.replace(b, dokuman_no=no), kalemler,
                               musteri_id=_kart_id(db, ORNEK_MUSTERI)))


def tablet_siler(db, no):
    """Diyalog açıkken başka bağlantı (tablet) kaydı siler, 3 sn yenilemesi listeyi tazeler."""
    i = [r["no"] for r in db.get_itp()].index(no)
    kid, surum = db.anahtar("itp", i)
    database.kayit_sil(db._c, "itp", kid, surum, "tablet", "tablet")
    db.yeniden_yukle()


def test_onay_diyalogu_sirasinda_liste_kayarsa_dogru_kayit_onaylanir(app, db):
    uc_kayit(db)
    s, c = sekme(db)
    cevaplar = iter(["05.11.2026", ""])

    def girdi(*a):
        if db.get_itp()[0]["no"] == "QP-A":
            tablet_siler(db, "QP-A")
        return next(cevaplar)
    s.girdi = girdi
    s.onayla(1)                                              # QP-B
    durum = {r["no"]: r["durum"] for r in db.get_itp()}
    assert durum == {"QP-B": R.ONAYLI, "QP-C": R.TASLAK}


def test_silme_sorusu_sirasinda_liste_kayarsa_dogru_kayit_silinir(app, db):
    uc_kayit(db)
    s, c = sekme(db)

    def mesaj(tur, baslik, metin):
        if tur == "soru":
            tablet_siler(db, "QP-A")
            return True
    s._mesaj = mesaj
    s.sil(1)                                                 # QP-B
    assert [r["no"] for r in db.get_itp()] == ["QP-C"]


def test_kopya_diyalogu_sirasinda_liste_kayarsa_dogru_kaynak(app, db):
    uc_kayit(db)
    db.update_itp(1, dict(db.get_itp()[1], baslik=dict(db.get_itp()[1]["baslik"], proje="B-proje")),
                  anahtar=db.anahtar("itp", 1))
    s, c = sekme(db)

    def girdi(*a):
        tablet_siler(db, "QP-A")
        return "QP-Y"
    s.girdi = girdi
    s.kopyala(1)                                             # QP-B
    kopya = [r for r in db.get_itp() if r["no"] == "QP-Y"][0]
    assert kopya["baslik"]["proje"] == "B-proje"


def test_acilamayan_kayit_acik_birakmaz(app, db, monkeypatch):
    uc_kayit(db)
    s, c = sekme(db)

    def bozuk(veri, *a, **k):   # 5c-2: kaydi_yukle(veri, olustur)
        raise R.KayitHatasi("bozuk kayıt")
    monkeypatch.setattr(s.editor, "kaydi_yukle", bozuk)
    s.ac(0)
    assert s.acik is None and s.currentWidget() is s.liste


def test_tema_sirasinda_silinen_kayit_bildirilir(app, db):
    s, c = sekme(db)
    ornek_kaydet(s)
    s.editor.alanlar["proje"].setText("yarım")
    d = s.durum()
    db.delete_itp(0, anahtar=db.anahtar("itp", 0))
    yeni, c2 = sekme(db)
    yeni.durumu_yukle(d)
    assert yeni.acik is None and any("silinmiş" in m[2] for m in c2.mesajlar)


def test_revize_en_yuksekse_yeni_rev_dugmesi_acik(app, db):
    s, _ = sekme(db)
    ornek_kaydet(s)
    s.listeye_don()
    s.yeni_rev(0)
    s.listeye_don()
    rev1 = [i for i, r in enumerate(db.get_itp()) if r["rev"] == "1"][0]
    s.sil(rev1)
    s.tablo.selectRow(0)
    assert s.btn_yeni_rev.isEnabled()


# ── Plan 5c-2: şartname seçimi kayda geçer ──
def _yururlukte_sartname(db):
    from app.itp import sartname as S
    satir = {a: {"tr": "", "en": ""} for a in S.SATIR_ALANLARI}
    satir["karakteristik"] = {"tr": "Kar", "en": "Char"}
    satir["kabul"] = {"tr": "Şartname şartı", "en": "Spec requirement"}
    # 2026-12-07: şartname siparişin müşterisine (örnek müşteri) ait olmalı
    v = dict(S.kayit_kur("KURUM", "Test Şartnamesi", musteri_id=_kart_id(db, ORNEK_MUSTERI)),
             rev="1", maddeler=[
        {"id": "m1", "kontrol": "et_kalinligi", "grup": "", "kaynak": "5.2", "tur": "ek_satir",
         "satir": satir, "yeni_bolum": None}])
    kid = db.add_sartname(v)
    i = db.indeks("sartname", kid)
    db.update_sartname(i, dict(v, durum=S.YURURLUKTE), anahtar=db.anahtar("sartname", i))
    return kid


def _secimli_kaydet(s, kid):
    s.yeni()
    s.editor.ornek_yukle("kurum_as")
    s.editor.alanlar["dokuman_no"].setText("QP-1")
    s.editor._sartname_sec = lambda satirlar, secim: ([{"id": kid, "gruplar": []}], False)
    s.editor.sartname_sec()
    assert kaydet_onizlemeli(s.editor)


def test_5c2_secim_kaydedilir_ve_acilinca_geri_gelir(app, db):
    kid = _yururlukte_sartname(db)
    s, c = sekme(db)
    _secimli_kaydet(s, kid)
    assert db.get_itp()[0]["sartnameler"] == [{"id": kid, "gruplar": []}]
    s.listeye_don()
    s.ac(0)
    assert s.editor.secim == [{"id": kid, "gruplar": []}]
    assert s.editor.dokuman.sartnameler[-1].metin == "Test Şartnamesi, Rev. 1"
    assert c.mesajlar == []


def test_5c2_onay_ve_yeni_rev_sartnameli(app, db):
    from app.itp import goruntu
    kid = _yururlukte_sartname(db)
    s, c = sekme(db, Cevaplar("08.11.2026", ""))
    _secimli_kaydet(s, kid)
    s.listeye_don()
    s.onayla(0)
    v = db.get_itp()[0]
    assert v["durum"] == R.ONAYLI and c.mesajlar == []
    assert goruntu.oku(v["goruntu"]).sartnameler[-1].metin == "Test Şartnamesi, Rev. 1"
    s.yeni_rev(0)
    assert sorted(r["rev"] for r in db.get_itp()) == ["0", "1"]
    assert all(r["sartnameler"] == [{"id": kid, "gruplar": []}] for r in db.get_itp())



# ── 5c-2 doğrulama bulguları ──
def _iki_yerine_sartname(db):
    from app.itp import sartname as S
    kidler = []
    for ad, kabul in (("Birinci", "A"), ("İkinci", "B")):
        satir = {a: {"tr": "", "en": ""} for a in S.SATIR_ALANLARI}
        satir["karakteristik"] = {"tr": "Kar", "en": "Char"}
        satir["kabul"] = {"tr": kabul, "en": kabul}
        v = dict(S.kayit_kur("KURUM", ad, musteri_id=_kart_id(db, ORNEK_MUSTERI)), rev="1",
                 maddeler=[
            {"id": "m1", "kontrol": "et_kalinligi", "grup": "", "kaynak": "5", "tur": "ek_satir",
             "satir": satir, "yeni_bolum": None, "etki": "yerine"}])
        kid = db.add_sartname(v)
        i = db.indeks("sartname", kid)
        db.update_sartname(i, dict(v, durum=S.YURURLUKTE), anahtar=db.anahtar("sartname", i))
        kidler.append(kid)
    return kidler


def _cevapsiz_kaydet(s, kidler):
    s.yeni()
    s.editor.ornek_yukle("kurum_as")
    s.editor.alanlar["dokuman_no"].setText("QP-1")
    s.editor._sartname_sec = lambda satirlar, secim: ([{"id": k, "gruplar": []} for k in kidler],
                                                      False)
    s.editor.sartname_sec()
    # kod partisi I (V-5d2-10): Kaydet artık önce Oluştur'u çalıştırır (soru sorulur); cevapsız soru
    # bırakan eski / bozuk kaydı kurmak için kayıt işlevi doğrudan çağrılır («Oluştur»a basılmadı)
    assert s.editor.on_kaydet(s.editor.girdi_verisi())
    s.editor.degisti = False                      # kaydet() başarıda yaptığı gibi


@pytest.mark.parametrize("islem", ["onayla", "yeni_rev"])
def test_y1_cevapsiz_soruda_onay_ve_yeni_rev_cokmez(app, db, islem):
    kidler = _iki_yerine_sartname(db)
    s, c = sekme(db, Cevaplar("08.11.2026", ""))
    _cevapsiz_kaydet(s, kidler)
    s.listeye_don()
    getattr(s, islem)(0)                          # istisna dışarı kaçmamalı (program kapanırdı)
    assert c.mesajlar and c.mesajlar[-1][0] == "hata" and "Oluştur" in c.mesajlar[-1][2]
    assert [r["durum"] for r in db.get_itp()] == [R.TASLAK]


def test_o2_tema_degisiminde_kaydedilmemis_cevap_tekrar_sorulmaz(app, db):
    kidler = _iki_yerine_sartname(db)
    s, c = sekme(db)
    _cevapsiz_kaydet(s, kidler)
    s.editor._cakisma_sor = lambda soru: "B"
    s.editor.olustur()
    assert s.editor.degisti                       # cevap kaydedilmedi
    d = s.durum()
    t, c2 = sekme(db)
    soruldu = []
    t.editor._cakisma_sor = lambda soru: soruldu.append(soru) or None
    t.durumu_yukle(d)
    assert soruldu == [] and c2.mesajlar == []
    assert t.editor.siparis_ozel == s.editor.siparis_ozel and t.editor.dokuman is not None


def test_d4_kilitli_kayitta_sartname_dugmesi_kapali(app, db):
    kid = _yururlukte_sartname(db)
    s, c = sekme(db, Cevaplar("08.11.2026", ""))
    _secimli_kaydet(s, kid)
    s.listeye_don()
    s.onayla(0)
    s.ac(0)
    assert not s.editor.btn_sartname.isEnabled()


# ── Plan 5c-3: düzeltme kayda geçer (K4) ──
def test_5c3_duzeltme_kaydedilir_ve_acilinca_uygulanir(app, db):
    s, c = sekme(db)
    s.yeni()
    s.editor.ornek_yukle("kurum_as")
    s.editor.alanlar["dokuman_no"].setText("QP-1")
    s.editor.olustur()
    oge = next(s.editor.tree.topLevelItem(i).child(j)
               for i in range(s.editor.tree.topLevelItemCount())
               for j in range(s.editor.tree.topLevelItem(i).childCount())
               if s.editor.tree.topLevelItem(i).child(j).text(1) == "Et kalınlığı")
    s.editor.tree.setCurrentItem(oge)
    s.editor._duzelt_sor = lambda satir, mevcut: ("frekans", "Her 5 boruda")
    s.editor.hucre_duzelt()
    assert kaydet_onizlemeli(s.editor)
    s.listeye_don()
    s.ac(0)
    satir = next(x for b in s.editor.dokuman.bolumler for x in b.satirlar
                 if x.kontrol == "et_kalinligi")
    assert satir.frekans == "Her 5 boruda" and c.mesajlar == []


# ── aktarımdan sonra değişen kayıt onaylanırken uyarı (2026-11-10) ──
def _aktar_sonra_degistir(s, tmp_path, monkeypatch):
    monkeypatch.setattr(itp_page.QFileDialog, "getSaveFileName",
                        lambda *a, **k: (str(tmp_path / "x.xlsx"), ""))
    ornek_kaydet(s)
    assert s.editor.excel_aktar()
    s.editor.alanlar["proje"].setText("Aktarımdan sonra değişti")
    assert kaydet_onizlemeli(s.editor)
    s.listeye_don()


def test_aktarimdan_sonra_degisen_kayit_onayda_sorulur(app, db, tmp_path, monkeypatch):
    s, c = sekme(db, Cevaplar("05.11.2026", "yazı 1"))
    _aktar_sonra_degistir(s, tmp_path, monkeypatch)
    s.onayla(0)
    sorular = [m for m in c.mesajlar if m[0] == "soru"]
    assert len(sorular) == 1 and "son Excel aktarımı" in sorular[0][2]
    v = db.get_itp()[0]                                   # evet: müşteriye giden kilitlenir
    assert v["durum"] == R.ONAYLI and v["goruntu"] == v["son_aktarim"]


def test_aktarimdan_sonra_degisen_kayit_onayindan_vazgecilir(app, db, tmp_path, monkeypatch):
    c = Cevaplar("05.11.2026", "yazı 1")
    c.mesaj = lambda tur, baslik, metin: c.mesajlar.append((tur, baslik, metin)) or tur != "soru"
    s, c = sekme(db, c)
    _aktar_sonra_degistir(s, tmp_path, monkeypatch)
    s.onayla(0)
    assert db.get_itp()[0]["durum"] == R.TASLAK
    assert len(c.girdiler) == 2                           # tarih ve not hiç sorulmadı


def test_aktarimdan_sonra_degismeyen_kayit_onayda_sorulmaz(app, db, tmp_path, monkeypatch):
    monkeypatch.setattr(itp_page.QFileDialog, "getSaveFileName",
                        lambda *a, **k: (str(tmp_path / "x.xlsx"), ""))
    s, c = sekme(db, Cevaplar("05.11.2026", "yazı 1"))
    ornek_kaydet(s)
    assert s.editor.excel_aktar()
    s.listeye_don()
    s.onayla(0)
    assert not [m for m in c.mesajlar if m[0] == "soru"]
    assert db.get_itp()[0]["durum"] == R.ONAYLI


def _kurum_as_kuralli_aktar_onayla(db, kart_ad, belge_adi, tmp_path, monkeypatch, aktar=True):
    """Kart `kart_ad`, belgedeki ad `belge_adi` (özel ad); KURUM_AŞ şartnamesi yok. Excel aktar
    (aktar=False: hiç aktarılmaz, kilit görüntüsü onayda üretilir) → onayla.
    Döner: (mesajlar, kilitli kayıt)."""
    monkeypatch.setattr(itp_page.QFileDialog, "getSaveFileName",
                        lambda *a, **k: (str(tmp_path / "x.xlsx"), ""))
    db.add_musteri(musteri_kural.kayit_kur(kart_ad))
    kid = _kart_id(db, kart_ad)
    s, c = sekme(db, Cevaplar("05.11.2026", "yazı 1"))
    s.yeni()
    s.editor.ornek_yukle("kurum_as")
    s.editor._musteri_ata(kid, belge_adi if belge_adi != kart_ad else None)
    s.editor.alanlar["dokuman_no"].setText("QP-1")
    assert kaydet_onizlemeli(s.editor) and (not aktar or s.editor.excel_aktar())
    s.listeye_don()
    s.onayla(0)
    return c.mesajlar, db.get_itp()[0]


def _kilit_basinclari(v, db):
    from tests.test_itp_kayit import _basinclar
    d = R.dokuman_uret(v, db.firma().ad, db.sartname_sozlugu(), db.musteri_sozlugu())
    return [p.split(" ")[0] for p in _basinclar(d)]


def test_onay_sekme_musteri_sozlugu_kart_adina_bakar_ozel_ad_kurum_as_yaniltmaz(
        app, db, tmp_path, monkeypatch):
    """ORTA-1 (2026-11-20): `aktarimdan_sonra_degisti` ve `onayla`ya `musteri_sozlugu()` verilmezse
    kart bulunamaz, KURUM_AŞ kuralı belgedeki "KURUM_AŞ / ABC" adına bakar (yanlış iki ondalık)."""
    mesajlar, v = _kurum_as_kuralli_aktar_onayla(db, "ABC", "KURUM_AŞ / ABC", tmp_path, monkeypatch)
    assert not [m for m in mesajlar if m[0] == "soru"]            # "Müşteri onayı / değişti" yok
    assert v["durum"] == R.ONAYLI and v["baslik"]["musteri"] == "KURUM_AŞ / ABC"
    basinc = _kilit_basinclari(v, db)
    assert basinc and all("," not in b for b in basinc), basinc    # tam sayı


def test_onay_sekme_aktarimsiz_kilit_goruntusu_kart_adina_bakar(app, db, tmp_path, monkeypatch):
    """ORTA-1 (M17): hiç aktarılmamış kayıtta kilit görüntüsü onayda üretilir; `R.onayla`ya
    `musteri_sozlugu()` verilmezse "KURUM_AŞ / ABC" belge adı yanlış iki ondalık üretir."""
    mesajlar, v = _kurum_as_kuralli_aktar_onayla(db, "ABC", "KURUM_AŞ / ABC", tmp_path, monkeypatch,
                                              aktar=False)
    assert v["durum"] == R.ONAYLI and v["son_aktarim"] is None
    basinc = _kilit_basinclari(v, db)
    assert basinc and all("," not in b for b in basinc), basinc


def test_onay_sekme_kart_kurum_as_ise_iki_ondalik_kilit_goruntusunde(app, db, tmp_path, monkeypatch):
    """Kontrol: aynı akışta kart KURUM_AŞ ise kilit görüntüsü iki ondalıklı (test düzeneği anlamlı)."""
    mesajlar, v = _kurum_as_kuralli_aktar_onayla(db, "KURUM_AŞ A.Ş.", "KURUM_AŞ A.Ş.", tmp_path, monkeypatch)
    assert not [m for m in mesajlar if m[0] == "soru"]
    assert any("," in b for b in _kilit_basinclari(v, db))


# ── G4: müşteri listeden seçilir (2026-11-17) ──
def _kart_indeks(db, ad):
    return [k["ad"] for k in db.get_musteri()].index(ad)


def _kart_id(db, ad):
    return db.anahtar("musteri", _kart_indeks(db, ad))[0]


def test_g4_kayit_musteri_id_ve_kart_adini_yazar(app, db):
    s, _ = sekme(db)
    ornek_kaydet(s)
    v = db.get_itp()[0]
    assert v["musteri_id"] == _kart_id(db, ORNEK_MUSTERI) and v["baslik"]["musteri"] == ORNEK_MUSTERI
    assert s.editor.alanlar["musteri"].isReadOnly()


def test_g4_musterisiz_kayit_reddedilir(app, db):
    s, c = sekme(db)
    s.yeni()
    s.editor.ornek_yukle("kurum_as")
    s.editor._musteri_ata(None)
    assert not kaydet_onizlemeli(s.editor) and db.get_itp() == []
    assert c.mesajlar[-1][0] == "hata" and "Müşteri seçilmedi" in c.mesajlar[-1][2]


def test_g4_secilen_musteri_kayda_gider(app, db):
    s, _ = sekme(db)
    s.yeni()
    s.editor.ornek_yukle("kurum_as")
    s.editor.alanlar["dokuman_no"].setText("QP-1")
    diger = _kart_id(db, DIGER_MUSTERI)
    s.editor._musteri_sec = lambda secili: diger
    s.editor.musteri_sec()
    assert kaydet_onizlemeli(s.editor)
    v = db.get_itp()[0]
    assert v["musteri_id"] == diger and v["baslik"]["musteri"] == DIGER_MUSTERI


def test_g4_kopya_musteri_id_tasir(app, db):
    s, _ = sekme(db, Cevaplar("QP-9"))
    ornek_kaydet(s)
    s.listeye_don()
    s.kopyala(0)
    assert {r["musteri_id"] for r in db.get_itp()} == {_kart_id(db, ORNEK_MUSTERI)}


def test_g4_tema_durumu_musteri_id_tasir(app, db):
    s, _ = sekme(db)
    ornek_kaydet(s)
    d = s.durum()
    yeni, _ = sekme(db)
    yeni.durumu_yukle(d)
    assert yeni.editor.musteri_id == _kart_id(db, ORNEK_MUSTERI)


def test_g4_liste_musteriler_dugmesi_pencereyi_acar(app, db, monkeypatch):
    sinif = sahte.yama(monkeypatch)
    s, c = sekme(db)
    s.btn_musteriler.click()
    assert len(sinif.acilanlar) == 1 and sinif.acilanlar[0][0] is db
    assert sinif.acilanlar[0][1] is None and sinif.acilanlar[0][2] == s._mesaj   # mesaj_kutusu, bilgi metni değil


def _gercek_musteri_page(monkeypatch):
    """Autouse fikstürü sahteyi sys.modules'a koyar; gerçek modülü yeniden yükletip döner."""
    import importlib
    import sys
    monkeypatch.delitem(sys.modules, "app.musteri_page", raising=False)
    modul = importlib.import_module("app.musteri_page")
    assert modul.__file__ and "_musteri_sahte" not in modul.__file__
    return modul


def test_g4_sahte_imza_gercekle_ayni(monkeypatch):
    import inspect
    sahte_sinif = sahte.yama(monkeypatch)                    # sahte kurulur (sys.modules)
    gercek = _gercek_musteri_page(monkeypatch).MusterilerDialog
    assert inspect.signature(sahte_sinif.__init__) == inspect.signature(gercek.__init__)


def test_g4_dugme_gercek_musteriler_penceresini_acar(app, db, monkeypatch):
    musteri_page = _gercek_musteri_page(monkeypatch)
    acilan = []
    monkeypatch.setattr(musteri_page.MusterilerDialog, "exec", lambda self: acilan.append(self) or 0)
    s, c = sekme(db)
    s.btn_musteriler.click()
    assert len(acilan) == 1 and isinstance(acilan[0], musteri_page.MusterilerDialog)
    assert acilan[0]._mesaj == s._mesaj and not acilan[0].lbl_bilgi.isVisibleTo(acilan[0])


def test_g4_okuyucu_musterileri_gorur_ama_secemez(app, db):
    s0, _ = sekme(db)
    ornek_kaydet(s0)
    oturum(db, K.OKUYUCU)
    s, _ = sekme(db)
    assert not s.btn_musteriler.isHidden()
    s.tablo.selectRow(0)
    s.ac(0)
    assert s.editor.btn_musteri.isHidden() or not s.editor.btn_musteri.isEnabled()


def _adlandir(yeni_ad):
    def eylem(db):
        j = _kart_indeks(db, ORNEK_MUSTERI)
        db.update_musteri(j, dict(db.get_musteri()[j], ad=yeni_ad), anahtar=db.anahtar("musteri", j))
    return eylem


def test_g4_ad_degisince_acik_duzenleyici_esitlenir_ve_kaydedilir(app, db, monkeypatch):
    sahte.yama(monkeypatch, _adlandir("YENİ ÜNVAN A.Ş."))
    s, c = sekme(db)
    ornek_kaydet(s)
    s.musterileri_ac()
    assert s.editor.alanlar["musteri"].text() == "YENİ ÜNVAN A.Ş."
    assert not s.editor.degisti and s.editor.dokuman is not None
    s.editor.alanlar["proje"].setText("ad sonrası")
    assert kaydet_onizlemeli(s.editor)                                  # sürüm yenilendi: çakışma yok
    v = db.get_itp()[0]
    assert v["baslik"]["musteri"] == "YENİ ÜNVAN A.Ş." and v["baslik"]["proje"] == "ad sonrası"
    assert [m for m in c.mesajlar if m[0] == "hata"] == []


def test_g4_ad_degisince_kaydedilmemis_girdi_korunur(app, db, monkeypatch):
    sahte.yama(monkeypatch, _adlandir("YENİ ÜNVAN A.Ş."))
    s, c = sekme(db)
    ornek_kaydet(s)
    s.editor.alanlar["proje"].setText("yarım kalan")
    s.musterileri_ac()
    assert s.editor.alanlar["musteri"].text() == "YENİ ÜNVAN A.Ş."
    assert s.editor.alanlar["proje"].text() == "yarım kalan" and s.editor.degisti
    assert kaydet_onizlemeli(s.editor)
    assert db.get_itp()[0]["baslik"]["proje"] == "yarım kalan"


def test_g4_kilitli_kayit_ad_degisince_eski_adla_kalir(app, db, monkeypatch):
    s, c = sekme(db, Cevaplar("05.11.2026", ""))
    ornek_kaydet(s)
    s.listeye_don()
    s.onayla(0)
    sahte.yama(monkeypatch, _adlandir("YENİ ÜNVAN A.Ş."))
    s.ac(0)
    s.musterileri_ac()
    # V-M-14: ekranda güncel kart adı + belgedeki ad notu; belge (baslik, dokuman) eski adla kalır
    assert s.editor.alanlar["musteri"].text() == f"YENİ ÜNVAN A.Ş. (belgede: {ORNEK_MUSTERI})"
    assert s.editor.dokuman.baslik.musteri == ORNEK_MUSTERI
    assert db.get_itp()[0]["baslik"]["musteri"] == ORNEK_MUSTERI


def _musterileri_sil(db):
    for i in reversed(range(len(db.get_musteri()))):
        db.delete_musteri(i, anahtar=db.anahtar("musteri", i))


def test_g4_musteri_yokken_yeni_ekleme_ister_ve_pencereyi_acar(app, db, monkeypatch):
    _musterileri_sil(db)
    sinif = sahte.yama(monkeypatch)
    s, c = sekme(db)
    s.yeni()
    assert len(sinif.acilanlar) == 1                          # Evet: Müşteriler penceresi açıldı
    assert isinstance(sinif.acilanlar[0][1], str) and sinif.acilanlar[0][1]   # yönlendirme bilgi metni
    assert sinif.acilanlar[0][2] == s._mesaj
    assert any(m[0] == "soru" and "müşteri" in m[2].lower() for m in c.mesajlar)
    assert s.currentWidget() is s.liste                       # müşteri eklenmedi: ITP açılmaz


def test_g4_musteri_yokken_pencerede_eklenirse_itp_acilir(app, db, monkeypatch):
    _musterileri_sil(db)
    sahte.yama(monkeypatch, lambda d: d.add_musteri(musteri_kural.kayit_kur("YENİ EKLENEN A.Ş.")))
    s, c = sekme(db)
    s.yeni()
    assert s.currentWidget() is s.editor


def test_g4_musteri_varken_yeni_soru_sormaz(app, db):
    s, c = sekme(db)
    s.yeni()
    assert s.currentWidget() is s.editor and c.mesajlar == []


def _goc_ozeti(**k):
    return dict({"musteri": 2, "baglanan": 3, "bos": 1, "okunamayan": 0,
                 "eslesme": [{"eski": "KURUM_AŞ", "kart": "KURUM_AŞ", "kayit": 2},
                             {"eski": "kurum_aş", "kart": "KURUM_AŞ", "kayit": 1}]}, **k)


def test_g4_goc_ozeti_bilgi_kutusu_bir_kez(pencere, monkeypatch):
    from app import main_window
    gosterilen = []
    monkeypatch.setattr(main_window.GocOzetiDialog, "exec", lambda self: gosterilen.append(self) or 0)
    pencere.goc_ozeti_goster()
    assert gosterilen == []                                   # göç çalışmadı: kutu yok
    pencere.db.musteri_goc_ozeti = _goc_ozeti()
    pencere.goc_ozeti_goster()
    pencere.goc_ozeti_goster()
    assert len(gosterilen) == 1
    metin = gosterilen[0].lbl_metin.text()
    assert "2" in metin and "3" in metin and "1" in metin


def test_v_m_10_goc_ozeti_eslesme_listesi_gosterir(pencere, monkeypatch):
    from app import main_window
    gosterilen = []
    monkeypatch.setattr(main_window.GocOzetiDialog, "exec", lambda self: gosterilen.append(self) or 0)
    pencere.db.musteri_goc_ozeti = _goc_ozeti()
    pencere.goc_ozeti_goster()
    liste = gosterilen[0].liste.toPlainText().splitlines()
    assert liste == ["KURUM_AŞ  →  KURUM_AŞ  (2 ITP kaydı)", "kurum_aş  →  KURUM_AŞ  (1 ITP kaydı)"]


def test_v_m_10_uzun_eslesme_listesi_kaydirilabilir_alanda_kutuyu_tasirmaz(pencere, monkeypatch):
    from app import main_window
    gosterilen = []
    monkeypatch.setattr(main_window.GocOzetiDialog, "exec", lambda self: gosterilen.append(self) or 0)
    uzun = [{"eski": f"MÜŞTERİ {n}", "kart": f"MÜŞTERİ {n}", "kayit": 1} for n in range(300)]
    pencere.db.musteri_goc_ozeti = _goc_ozeti(musteri=300, baglanan=300, eslesme=uzun)
    pencere.goc_ozeti_goster()
    d = gosterilen[0]
    assert d.liste.isReadOnly() and len(d.liste.toPlainText().splitlines()) == 300
    assert d.liste.maximumHeight() <= 300                     # sabit yükseklik; fazlası kaydırılır
    assert d.liste.verticalScrollBarPolicy() != main_window.Qt.ScrollBarPolicy.ScrollBarAlwaysOff


def test_v_m_10_eslesmesiz_ozet_liste_gostermez(pencere, monkeypatch):
    from app import main_window
    gosterilen = []
    monkeypatch.setattr(main_window.GocOzetiDialog, "exec", lambda self: gosterilen.append(self) or 0)
    pencere.db.musteri_goc_ozeti = {"musteri": 0, "baglanan": 0, "bos": 2, "okunamayan": 0,
                                    "eslesme": []}
    pencere.goc_ozeti_goster()
    assert gosterilen[0].liste is None


# ── Antigravity 5d1-VK BULGU-02: iptal edilen oluşturma kayıt belleğine sızmaz (2026-11-17) ──
def test_ag_vk02_iptal_edilen_ceviri_cevabi_kayit_belleginde_kalmaz(app, db, monkeypatch):
    import copy
    from app.itp.uygula import CeviriSorusu
    s, c = sekme(db)
    ornek_kaydet(s)
    s.listeye_don()
    kayit = db.get_itp()[0]
    kayit["sartnameler"] = [{"id": 1, "gruplar": []}]
    kayit["siparis_ozel"] = [{"kontrol": "et_kalinligi", "sutun": "kabul", "kaynak": "siparis",
                              "madde": [1, "m1"], "metin": {"tr": "", "en": ""}}]
    onceki = copy.deepcopy(kayit["siparis_ozel"])

    def sahte_uygula(dokuman, secim, kayitlar, ozel):
        for mid in ("m1", "m2"):
            var = [o for o in ozel if o.get("madde") == [1, mid]]
            if not var or not var[0]["metin"].get(dokuman.dil):
                raise CeviriSorusu("et_kalinligi", "kabul", 1, mid, "E", "x")
        return dokuman
    monkeypatch.setattr(itp_page, "uygula", sahte_uygula)
    cevaplar = iter(["SIZAN", None])
    monkeypatch.setattr(s.editor, "_ceviri_sor", lambda soru: next(cevaplar))
    s.ac(0)                          # açılışta oluştur(): ilk soruya cevap, ikincide iptal
    s.listeye_don()
    assert db.get_itp()[0]["siparis_ozel"] == onceki



# ── V-M-4: elle birleştirme sonrası açık düzenleyici (2026-11-20) ──
def test_vm4_birlestirmede_acik_duzenleyici_hedefe_esitlenir_ve_kaydedilir(app, db, monkeypatch):
    def birlestir(db):
        k, h = _kart_indeks(db, ORNEK_MUSTERI), _kart_indeks(db, DIGER_MUSTERI)
        db.musteri_birlestir(db.anahtar("musteri", k), db.anahtar("musteri", h))
    sahte.yama(monkeypatch, birlestir)
    s, c = sekme(db)
    ornek_kaydet(s)
    s.editor.alanlar["proje"].setText("yarım kalan")
    s.musterileri_ac()
    diger = _kart_id(db, DIGER_MUSTERI)
    assert s.editor.musteri_id == diger and s.editor.alanlar["musteri"].text() == DIGER_MUSTERI
    assert s.editor.alanlar["proje"].text() == "yarım kalan"
    assert kaydet_onizlemeli(s.editor)
    v = db.get_itp()[0]
    assert (v["musteri_id"], v["baslik"]["musteri"], v["baslik"]["proje"]) == (
        diger, DIGER_MUSTERI, "yarım kalan")
    assert [m for m in c.mesajlar if m[0] == "hata"] == []


def test_y1_ad_duzeltmesinden_sonra_onayli_kayittan_kopya_ve_yeni_rev_acilir(app, db):
    s, c = sekme(db, Cevaplar("05.11.2026", ""))
    ornek_kaydet(s)
    s.listeye_don()
    s.onayla(0)
    assert db.get_itp()[0]["durum"] == "onayli"
    i = db.indeks("musteri", _kart_id(db, ORNEK_MUSTERI))
    db.update_musteri(i, dict(db.get_musteri()[i], ad="ÖRNEK MÜHENDİSLİK ANONİM ŞİRKETİ"),
                      anahtar=db.anahtar("musteri", i))
    assert db.get_itp()[0]["baslik"]["musteri"] == ORNEK_MUSTERI      # kilitli: eski ad
    c.girdiler.append("QP-9")
    s.kopyala(0)
    s.yeni_rev(0)
    assert sorted(r["no"] for r in db.get_itp()) == ["QP-1", "QP-1", "QP-9"]
    assert {r["baslik"]["musteri"] for r in db.get_itp() if r["durum"] == "taslak"} == {
        "ÖRNEK MÜHENDİSLİK ANONİM ŞİRKETİ"}
    assert not [m for m in c.mesajlar if m[0] == "hata"]


def _musterisiz_yap(db):
    """Kaydı eski biçime çevirir (musteri_id yok; göçten önce yazılmış kayıt), doğrudan SQL ile."""
    import json
    r = {a: v for a, v in db.get_itp()[0].items() if a != "musteri_id"}
    db._c.execute("UPDATE itp SET veri = ?", (json.dumps(r, ensure_ascii=False),))
    db._c.commit()
    db.yeniden_yukle()


def test_v_m_5_musterisiz_eski_kayit_onay_yeni_rev_kopya_diyalog_acmadan_reddedilir(app, db):
    s, c = sekme(db, Cevaplar("05.11.2026", "", "QP-9"))
    ornek_kaydet(s)
    s.listeye_don()
    _musterisiz_yap(db)
    s.onayla(0)
    s.yeni_rev(0)
    s.kopyala(0)
    assert [m[0] for m in c.mesajlar] == ["hata"] * 3
    assert all("Müşteri seçilmedi" in m[2] for m in c.mesajlar)
    assert len(c.girdiler) == 3                                      # hiçbir giriş diyaloğu açılmadı
    assert len(db.get_itp()) == 1 and db.get_itp()[0]["durum"] == "taslak"


def test_v_m_9_pasif_musteri_taslak_kaydedilemez_onay_kopya_yeni_rev_reddedilir_kayit_acilir(app, db):
    s, c = sekme(db, Cevaplar("05.11.2026", "", "QP-9"))
    ornek_kaydet(s)
    s.listeye_don()
    i = db.indeks("musteri", _kart_id(db, ORNEK_MUSTERI))
    db.update_musteri(i, dict(db.get_musteri()[i], durum="pasif"), anahtar=db.anahtar("musteri", i))
    s.onayla(0)
    s.yeni_rev(0)
    s.kopyala(0)
    beklenen = f"Müşteri '{ORNEK_MUSTERI}' pasif; önce müşteri listesinden etkinleştirin."
    assert [m[2] for m in c.mesajlar] == [beklenen] * 3 and len(c.girdiler) == 3
    s.ac(0)                                                          # açılıp okunur
    assert s.currentWidget() is s.editor
    s.editor.alanlar["proje"].setText("Değişti")
    assert not kaydet_onizlemeli(s.editor)
    assert c.mesajlar[-1] == ("hata", "Kaydedilemedi", beklenen)
    assert len(db.get_itp()) == 1 and db.get_itp()[0]["baslik"]["proje"] != "Değişti"


# ── V-M-6: ITP sekmesi örnek siparişte firma adıyla kart açar (V-M-2 benzer soru dahil) ───────
def test_v_m_6_sekme_firma_listede_yoksa_evet_kart_acilir_ve_secilir(app, db):
    d_adi = "SEKME FİRMASI A.Ş."
    db.firma_kaydet(d_adi, None, beklenen=db.firma())
    s, c = sekme(db)
    s.yeni()
    s.editor.ornek_yukle("kurum_as")
    assert [m[0] for m in c.mesajlar if m[0] == "soru"] == ["soru"]        # Cevaplar: Evet
    assert d_adi in [k["ad"] for k in db.get_musteri()]
    assert s.editor.musteri_id == _kart_id(db, d_adi) and s.editor.alanlar["musteri"].text() == d_adi


def test_v_m_6_sekme_benzer_kart_varsa_v_m_2_sorusu_mevcut_kart_secilir(app, db):
    db.firma_kaydet("ÖRNEK KURUM_AS", None, beklenen=db.firma())
    db.add_musteri(musteri_kural.kayit_kur("ÖRNEK KURUM_AŞ"))
    s, c = sekme(db)
    s._uc_secim_musteri = UcSecim("mevcut")
    s.yeni()
    s.editor.ornek_yukle("kurum_as")
    assert len(db.get_musteri()) == 3                                      # fikstür 2 + KURUM_AŞ; yeni kart yok
    assert s.editor.musteri_id == _kart_id(db, "ÖRNEK KURUM_AŞ")
    assert s._uc_secim_musteri.sorular[0][1].startswith("'ÖRNEK KURUM_AŞ' zaten kayıtlı. Aynı firma mı?")


def test_v_m_6_sekme_benzer_kart_vazgec_musteri_bos(app, db):
    db.firma_kaydet("ÖRNEK KURUM_AS", None, beklenen=db.firma())
    db.add_musteri(musteri_kural.kayit_kur("ÖRNEK KURUM_AŞ"))
    s, c = sekme(db)
    s._uc_secim_musteri = UcSecim("vazgec")
    s.yeni()
    s.editor.ornek_yukle("kurum_as")
    assert len(db.get_musteri()) == 3 and s.editor.musteri_id is None


def test_v_m_6_sekme_firma_adi_yoksa_kart_acilmaz_durum_satiri(app, db):
    db.firma_kaydet("", None, beklenen=db.firma())
    s, c = sekme(db)
    s.yeni()
    n = len(db.get_musteri())
    s.editor.ornek_yukle("kurum_as")
    assert len(db.get_musteri()) == n and s.editor.musteri_id is None
    assert "Firma adı ayarlarda tanımlı değil" in s.editor.lbl_durum.text()


# ── V-M-14 (2026-11-20): liste ve kayıt ekranında güncel kart adı + "(belgede: eski)" notu ────────
def _onayli_ve_taslak(db, yeni_ad="YENİ ÜNVAN A.Ş."):
    """İki kayıt: QP-1 onaylı (kilitli), QP-2 taslak; sonra kart adı düzeltilir (S4: yalnız taslak ad
    kopyasını alır, kilitli belge eski adla kalır)."""
    s, __ = sekme(db, Cevaplar("05.11.2026", ""))
    ornek_kaydet(s, "QP-1")
    s.listeye_don()
    s.onayla(0)
    ornek_kaydet(s, "QP-2")
    s.listeye_don()
    _adlandir(yeni_ad)(db)
    s.refresh()
    return s


def test_v_m_14_liste_kilitli_kayitta_guncel_ad_ve_belgede_notu_taslakta_not_yok(app, db):
    s = _onayli_ve_taslak(db)
    metinler = {s.tablo.item(r, 0).text(): s.tablo.item(r, 2).text() for r in range(2)}
    assert metinler["QP-1"] == f"YENİ ÜNVAN A.Ş. (belgede: {ORNEK_MUSTERI})"
    assert metinler["QP-2"] == "YENİ ÜNVAN A.Ş."
    assert db.get_itp()[0]["baslik"]["musteri"] == ORNEK_MUSTERI            # S4: kayıt değişmez
    assert db.get_itp()[0]["goruntu"] is not None


def test_v_m_14_kayit_ekrani_kilitli_guncel_ad_notlu_belge_eski_adla(app, db):
    s = _onayli_ve_taslak(db)
    s.ac(0)
    assert s.editor.salt_okunur
    assert s.editor.alanlar["musteri"].text() == f"YENİ ÜNVAN A.Ş. (belgede: {ORNEK_MUSTERI})"
    assert s.editor.dokuman.baslik.musteri == ORNEK_MUSTERI                   # belge / önizleme eski ad
    s.ac(1)
    assert s.editor.alanlar["musteri"].text() == "YENİ ÜNVAN A.Ş."           # taslakta not çıkmaz



# ── V-M-17 değişikliği (2026-11-20): ITP sekmesi yolları (örnek sipariş) pasif kart için sorar ──
def _pasif_firma_karti(db, ad="ÖRNEK KURUM_AŞ", kayit_ad="ÖRNEK KURUM_AS"):
    db.firma_kaydet(kayit_ad, None, beklenen=db.firma())
    kid = db.add_musteri(musteri_kural.kayit_kur(ad))
    j = db.indeks("musteri", kid)
    db.update_musteri(j, dict(db.get_musteri()[j], durum="pasif"), anahtar=db.anahtar("musteri", j))
    return kid


def test_v_m_17_sekme_benzer_pasif_kart_mevcut_evet_aktiflesir_ve_secilir(app, db):
    kid = _pasif_firma_karti(db)
    s, c = sekme(db)
    s._uc_secim_musteri = UcSecim("mevcut")
    s.yeni()
    s.editor.ornek_yukle("kurum_as")
    sorular = [m[2] for m in c.mesajlar if m[0] == "soru"]
    assert "'ÖRNEK KURUM_AŞ' pasif. Aktifleştirilsin mi?" in sorular
    assert db.musteri_sozlugu()[kid]["durum"] == "aktif" and len(db.get_musteri()) == 3
    assert s.editor.musteri_id == kid and s.editor.alanlar["musteri"].text() == "ÖRNEK KURUM_AŞ"


def test_v_m_17_sekme_benzer_pasif_kart_hayir_pasif_kalir_musteri_bos(app, db):
    kid = _pasif_firma_karti(db)
    c = Cevaplar()
    c.mesaj = lambda tur, b, m: c.mesajlar.append((tur, b, m)) or (False if "pasif." in m else True)
    s = ITPSekme(db, mesaj=c.mesaj, girdi=c.girdi, uc_secenek=c.uc_secenek)
    s._uc_secim_musteri = UcSecim("mevcut")
    s.yeni()
    s.editor.ornek_yukle("kurum_as")
    assert db.musteri_sozlugu()[kid]["durum"] == "pasif" and len(db.get_musteri()) == 3   # yeni kart yok
    assert s.editor.musteri_id is None


def test_v_m_17_sekme_yetkisiz_kullanicida_soru_yok_bilgi_kutusu(app, db):
    kid = _pasif_firma_karti(db)
    oturum(db, K.OKUYUCU)
    s, c = sekme(db)
    s._uc_secim_musteri = UcSecim("mevcut")
    assert s._musteri_ekle("ÖRNEK KURUM_AS") is None
    assert [m[0] for m in c.mesajlar] == ["bilgi"] and db.musteri_sozlugu()[kid]["durum"] == "pasif"


def test_v_m_20_firma_adli_kart_pasifse_aktifleştirilsin_mi_evet_aktiflesir_ve_secilir(app, db):
    db.firma_kaydet(ORNEK_MUSTERI, None, beklenen=db.firma())
    kid = _kart_id(db, ORNEK_MUSTERI)
    j = db.indeks("musteri", kid)
    db.update_musteri(j, dict(db.get_musteri()[j], durum="pasif"), anahtar=db.anahtar("musteri", j))
    s, c = sekme(db)
    s.yeni()
    s.editor.ornek_yukle("kurum_as")
    assert f"'{ORNEK_MUSTERI}' pasif. Aktifleştirilsin mi?" in [m[2] for m in c.mesajlar if m[0] == "soru"]
    assert db.musteri_sozlugu()[kid]["durum"] == "aktif" and s.editor.musteri_id == kid


# ── O-2 (2026-11-20): yönetici, müşterisiz kilitli kayda «Müşteri bağla…» ile bağlantı ekler ──────
O2_SORU = ("Bu onaylı kayda yalnız müşteri bağlantısı eklenecek; belge içeriği değişmez. Devam?")


def _o2_onayli_musterisiz(db):
    """QP-1 onaylanır, sonra müşteri listesinden önceki biçime çevrilir: musteri_id yok, ad kopyası
    boş (doğrudan SQL). Döner: ham JSON metni."""
    import json
    s, __ = sekme(db, Cevaplar("05.11.2026", ""))
    ornek_kaydet(s, "QP-1")
    s.listeye_don()
    s.onayla(0)
    r = {a: v for a, v in db.get_itp()[0].items() if a != "musteri_id"}
    r["baslik"] = dict(r["baslik"], musteri="")
    metin = json.dumps(r, ensure_ascii=False)
    db._c.execute("UPDATE itp SET veri = ?", (metin,))
    db._c.commit()
    db.yeniden_yukle()
    return metin


class _SoruCevabi(Cevaplar):
    def __init__(self, *girdiler, evet=True):
        super().__init__(*girdiler)
        self.evet = evet

    def mesaj(self, tur, baslik, metin):
        super().mesaj(tur, baslik, metin)
        return self.evet if tur == "soru" else True


def test_o2_yonetici_dugmeyi_gorur_baglar_liste_notu_ve_yeni_rev_kartin_adini_alir(app, db):
    oturum(db, K.YONETICI)
    _o2_onayli_musterisiz(db)
    kid = _kart_id(db, ORNEK_MUSTERI)
    s, c = sekme(db, Cevaplar(ORNEK_MUSTERI, "eski kayıt"))           # V-M-28 belge adı, V-M-29 gerekçe
    s._musteri_secici = lambda: kid
    s.tablo.selectRow(0)
    assert not s.btn_musteri_bagla.isHidden()
    s._secili_ile(s.musteri_bagla)
    assert ("soru", "Müşteri bağla", O2_SORU) in c.mesajlar
    assert db.get_itp()[0]["musteri_id"] == kid and db.get_itp()[0]["baslik"]["musteri"] == ""
    assert s.tablo.item(0, 2).text() == f"{ORNEK_MUSTERI} (belgede müşteri adı boş)"   # V-M-28 kararı
    s.tablo.selectRow(0)
    assert not s.btn_musteri_bagla.isHidden()       # O-2b: belgede ad boş, yeniden bağlanabilir
    s.yeni_rev(0)                                                     # V-M-5 artık geçer
    taslak = [r for r in db.get_itp() if r["durum"] == R.TASLAK]
    assert len(taslak) == 1 and taslak[0]["baslik"]["musteri"] == ORNEK_MUSTERI
    assert s.currentWidget() is s.editor and s.editor.alanlar["musteri"].text() == ORNEK_MUSTERI


def test_o2_vazgecilirse_ya_da_secim_yoksa_hicbir_sey_yazilmaz(app, db):
    oturum(db, K.YONETICI)
    ham = _o2_onayli_musterisiz(db)
    s, c = sekme(db, _SoruCevabi(ORNEK_MUSTERI, "g", ORNEK_MUSTERI, evet=False))
    s._musteri_secici = lambda: _kart_id(db, ORNEK_MUSTERI)
    s.musteri_bagla(0)                                                # soruda Hayır
    s.musteri_bagla(0)                                                # gerekçe sorusunda vazgeç
    s.musteri_bagla(0)                                                # belge adı sorusunda vazgeç
    s._musteri_secici = lambda: None                                  # seçici kapatıldı
    s.musteri_bagla(0)
    assert db._c.execute("SELECT veri FROM itp").fetchone()[0] == ham
    assert [m[0] for m in c.mesajlar] == ["soru"]


@pytest.mark.parametrize("rol", [K.DUZENLEYICI, K.OKUYUCU])
def test_o2_yonetici_olmayan_dugmeyi_gormez_dogrudan_cagri_da_reddedilir(app, db, rol):
    ham = _o2_onayli_musterisiz(db)
    oturum(db, rol)
    s, c = sekme(db, Cevaplar(ORNEK_MUSTERI, "g"))
    s._musteri_secici = lambda: _kart_id(db, ORNEK_MUSTERI)
    s.tablo.selectRow(0)
    assert s.btn_musteri_bagla.isHidden()
    s.musteri_bagla(0)                                                # düğme gizli; DB katmanı reddeder
    assert c.mesajlar[-1][0] == "hata" and "yalnız Yönetici" in c.mesajlar[-1][2]
    assert db._c.execute("SELECT veri FROM itp").fetchone()[0] == ham


def test_o2_bagli_kilitli_ya_da_taslak_kayitta_dugme_gizli(app, db):
    oturum(db, K.YONETICI)
    s, __ = sekme(db, Cevaplar("05.11.2026", ""))
    ornek_kaydet(s, "QP-1")
    s.listeye_don()
    s.tablo.selectRow(0)
    assert s.btn_musteri_bagla.isHidden()                             # taslak
    s.onayla(0)
    s.tablo.selectRow(0)
    assert s.btn_musteri_bagla.isHidden()                             # onaylı ama bağlı


# ── V-M-17 ORTA-1 (2026-11-20): kart kimliği "Aktifleştirilsin mi?" sorusundan ÖNCE alınır ──
def _soruda_degistir(db, olay):
    c = Cevaplar()

    def mesaj(tur, b, m):
        c.mesajlar.append((tur, b, m))
        if tur == "soru" and "Aktifleştirilsin" in m:
            d2 = database.Database()
            if olay == "telefon":
                d2.update_musteri(2, dict(d2.get_musteri()[2], telefon="0312 999"),
                                  anahtar=d2.anahtar("musteri", 2))
            else:
                d2.delete_musteri(2, anahtar=d2.anahtar("musteri", 2))
            d2._c.close()
            db.yeniden_yukle()
        return True
    c.mesaj = mesaj
    return ITPSekme(db, mesaj=c.mesaj, girdi=c.girdi, uc_secenek=c.uc_secenek), c


@pytest.mark.parametrize("olay", ["telefon", "sil"])
@pytest.mark.parametrize("yol", ["benzer", "ornek"])
def test_v_m_17_sekme_soru_acikken_kart_degisirse_ezilmez_cokme_yok(app, db, olay, yol):
    kid = _pasif_firma_karti(db, kayit_ad="ÖRNEK KURUM_AŞ" if yol == "ornek" else "ÖRNEK KURUM_AS")
    s, c = _soruda_degistir(db, olay)
    s._uc_secim_musteri = UcSecim("mevcut")
    s.yeni()
    s.editor.ornek_yukle("kurum_as")                  # TypeError yok
    assert "hata" in [m[0] for m in c.mesajlar]
    if olay == "telefon":
        kart = db.musteri_sozlugu()[kid]
        assert kart["telefon"] == "0312 999" and kart["durum"] == "pasif"
    else:
        assert kid not in db.musteri_sozlugu()
    assert s.editor.musteri_id is None


def test_d4_kilitli_kayittan_sonra_pasif_musterili_taslak_olustur_false_uyari_gosterir(app, db):
    """D-4 sırası (2026-11-20): kilitli kayıt (salt_okunur) → pasif müşterili taslak `olustur=False`
    ile açılınca `salt_okunur` önceki kayıttan kalmaz; pasif müşteri uyarısı görünür."""
    s, __ = sekme(db, Cevaplar("05.11.2026", ""))
    ornek_kaydet(s, "QP-1")
    s.listeye_don()
    s.onayla(0)
    ornek_kaydet(s, "QP-2")
    s.listeye_don()
    j = _kart_indeks(db, ORNEK_MUSTERI)
    db.update_musteri(j, dict(db.get_musteri()[j], durum="pasif"), anahtar=db.anahtar("musteri", j))
    s.refresh()
    i_k = next(i for i, v in enumerate(db.get_itp()) if v["no"] == "QP-1")
    i_t = next(i for i, v in enumerate(db.get_itp()) if v["no"] == "QP-2")
    s.ac(i_k)
    assert s.editor.salt_okunur
    s.ac(i_t, olustur=False)
    assert not s.editor.salt_okunur
    assert "Müşteri pasif" in s.editor.lbl_durum.text()


def test_bozuk_musteri_id_masaustu_listeyi_dusurmez_kayittaki_ad_gorunur(app, db):
    """Hashlenemeyen musteri_id (bozuk kayıt; tablet "bozuk" gösterir) masaüstü ITP listesini
    düşürmez: müşteri hücresinde kayıttaki ad görünür."""
    import json
    s, __ = sekme(db, Cevaplar("05.11.2026", ""))
    ornek_kaydet(s, "QP-1")
    s.listeye_don()
    r = dict(db.get_itp()[0], musteri_id=[1])
    db._c.execute("UPDATE itp SET veri = ?", (json.dumps(r, ensure_ascii=False),))
    db._c.commit()
    db.yeniden_yukle()
    s.refresh()                                      # TypeError yok
    assert s.tablo.rowCount() == 1
    assert s.tablo.item(0, 2).text() == ORNEK_MUSTERI


def test_bozuk_musteri_id_kayit_acilinca_anlasilir_hata_program_dusmez(app, db):
    """C (2026-11-20): hashlenemeyen musteri_id'li kayıt listede görünür; açılınca TypeError yerine
    "Kayıt bozuk: müşteri bağlantısı okunamıyor" mesajı çıkar, ekran listede kalır (sessiz değil)."""
    import json
    c = Cevaplar("05.11.2026", "")
    s, __ = sekme(db, c)
    ornek_kaydet(s, "QP-1")
    s.listeye_don()
    r = dict(db.get_itp()[0], musteri_id=[1])
    db._c.execute("UPDATE itp SET veri = ?", (json.dumps(r, ensure_ascii=False),))
    db._c.commit()
    db.yeniden_yukle()
    s.refresh()
    c.mesajlar.clear()
    s.ac(0)                                          # TypeError yok
    assert c.mesajlar == [("hata", "Açılamadı", "Kayıt bozuk: müşteri bağlantısı okunamıyor.")]
    assert s.currentWidget() is s.liste and s.acik is None



def test_vm31_ozel_belge_adi_kaydedilir_listede_not_kart_adi_degisince_ezilmez_kopyada_kalir(app, db):
    """V-M-31 (2026-11-20): müşteri seçilince sorulan belge adı kayda özel ad olarak girer; liste
    "<kart> (belgede: <belge adı>)" gösterir; kart adı değişince özel ad ezilmez; kopya korur."""
    s, c = sekme(db, Cevaplar("QP-9"))
    ornek_kaydet(s, "QP-1")
    diger = _kart_id(db, DIGER_MUSTERI)
    kurum_b = f"KURUM_B / {DIGER_MUSTERI}"
    s.editor._musteri_sec = lambda secili: diger
    s.editor._belge_adi_sor = lambda varsayilan, kart_adi: f"KURUM_B / {varsayilan}"
    s.editor.musteri_sec()
    assert kaydet_onizlemeli(s.editor)
    v = db.get_itp()[0]
    assert v["musteri_id"] == diger and v["musteri_ozel_ad"] == kurum_b == v["baslik"]["musteri"]
    s.listeye_don()
    assert s.tablo.item(0, 2).text() == f"{DIGER_MUSTERI} (belgede: {kurum_b})"
    j = _kart_indeks(db, DIGER_MUSTERI)
    db.update_musteri(j, dict(db.get_musteri()[j], ad="EXAMPLE CUSTOMER LIMITED"),
                      anahtar=db.anahtar("musteri", j))
    assert db.get_itp()[0]["baslik"]["musteri"] == kurum_b                 # zincirli ad yazımı atladı
    s.ac(0)
    assert s.editor.baslik_oku().musteri == kurum_b
    assert s.editor.alanlar["musteri"].text() == f"EXAMPLE CUSTOMER LIMITED (belgede: {kurum_b})"
    s.listeye_don()
    s.kopyala(0)
    kopya = [r for r in db.get_itp() if r["no"] == "QP-9"][0]
    assert kopya["baslik"]["musteri"] == kurum_b and kopya["musteri_ozel_ad"] == kurum_b


def test_vm31_acik_duzenleyicide_ozel_ad_musteriler_penceresinden_sonra_korunur(app, db):
    s, c = sekme(db)
    ornek_kaydet(s, "QP-1")
    s.editor._belge_adi_sor = lambda varsayilan, kart_adi: "KURUM_B / X"
    s.editor.belge_adi_duzenle()
    s.musterileri_ac()                                                 # _musteri_esitle
    assert s.editor.musteri_ozel_ad == "KURUM_B / X" and s.editor.baslik_oku().musteri == "KURUM_B / X"
    assert kaydet_onizlemeli(s.editor) and db.get_itp()[0]["musteri_ozel_ad"] == "KURUM_B / X"



# ── V-M-28 / V-M-29 / O-2b (2026-11-20) ─────────────────────────────────────────────────────────
class _KayitliGirdi(_SoruCevabi):
    """Girdi sorularının etiket ve varsayılanlarını da kaydeder."""
    def __init__(self, *girdiler, evet=True):
        super().__init__(*girdiler, evet=evet)
        self.sorulan = []

    def girdi(self, baslik, etiket, varsayilan=""):
        self.sorulan.append((baslik, etiket, varsayilan))
        return super().girdi(baslik, etiket, varsayilan)


def test_vm28_vm29_baglamada_belge_adi_kart_adiyla_dolu_sorulur_gerekce_guvenlik_kaydina(app, db):
    oturum(db, K.YONETICI)
    _o2_onayli_musterisiz(db)
    kid = _kart_id(db, ORNEK_MUSTERI)
    c = _KayitliGirdi("KURUM_B / ÖRNEK", "müşteri listesinden önce onaylandı")
    s, __ = sekme(db, c)
    s._musteri_secici = lambda: kid
    s.musteri_bagla(0)
    assert c.sorulan[0] == ("Müşteri bağla", "Belgede müşteri adı ne olsun? (onaylı belge değişmez; "
                            "bu ad sonraki revizyon ve kopyada kullanılır. Her kelime büyük harfle "
                            "başlatılır (kısaltmaları büyük harfle yazın, ör. KURUM_B). Yalnız büyük/küçük "
                            "harf farkı kart adı sayılır; farklı bir ad belgeye yazılır.)", ORNEK_MUSTERI)
    assert "gerekçe" in c.sorulan[1][1]
    r = db.get_itp()[0]
    assert r["musteri_id"] == kid and r["musteri_ozel_ad"] == "KURUM_B / ÖRNEK" and r["baslik"]["musteri"] == ""
    olay = db._c.execute("SELECT olay, ayrinti FROM guvenlik WHERE olay LIKE 'itp_musteri%'").fetchall()
    assert olay == [("itp_musteri_bagla", "müşteri listesinden önce onaylandı")]
    s.yeni_rev(0)
    taslak = [x for x in db.get_itp() if x["durum"] == R.TASLAK]
    assert taslak[0]["baslik"]["musteri"] == "KURUM_B / ÖRNEK"


def test_vm40_liste_ve_kayit_ekrani_sonraki_rev_adini_gosterir(app, db):
    oturum(db, K.YONETICI)
    _o2_onayli_musterisiz(db)
    kid = _kart_id(db, ORNEK_MUSTERI)
    s, __ = sekme(db, Cevaplar("KURUM_B / ÖRNEK", "müşteri listesinden önce onaylandı"))
    s._musteri_secici = lambda: kid
    s.musteri_bagla(0)
    beklenen = f"{ORNEK_MUSTERI} (belgede müşteri adı boş; sonraki rev: KURUM_B / ÖRNEK)"
    assert s.tablo.item(0, 2).text() == beklenen
    s.ac(0)
    assert s.editor.alanlar["musteri"].text() == beklenen


def test_o2b_yeniden_baglama_sorusunda_eski_ve_yeni_kart_adi(app, db):
    oturum(db, K.YONETICI)
    _o2_onayli_musterisiz(db)
    eski, yeni = _kart_id(db, ORNEK_MUSTERI), _kart_id(db, DIGER_MUSTERI)
    c = _SoruCevabi(ORNEK_MUSTERI, "g1", DIGER_MUSTERI, "yanlış kart")
    s, __ = sekme(db, c)
    s._musteri_secici = lambda: eski
    s.musteri_bagla(0)
    s._musteri_secici = lambda: yeni
    s.musteri_bagla(0)
    soru = [m[2] for m in c.mesajlar if m[0] == "soru"][-1]
    assert soru == ("Bu kaydın müşteri bağlantısı değiştirilecek; belge içeriği değişmez.\n\n"
                    f"Eski kart: {ORNEK_MUSTERI}\nYeni kart: {DIGER_MUSTERI}\n\nDevam?")
    assert db.get_itp()[0]["musteri_id"] == yeni and db.get_itp()[0]["baslik"]["musteri"] == ""
    olaylar = [o[0] for o in db._c.execute("SELECT olay FROM guvenlik WHERE olay LIKE 'itp_musteri%'")]
    assert olaylar == ["itp_musteri_bagla", "itp_musteri_yeniden_bagla"]


def test_o2b_belgede_adi_dolu_kilitli_kayitta_dugme_gizli_dogrudan_cagri_anlasilir_hata(app, db):
    oturum(db, K.YONETICI)
    s, c = sekme(db, Cevaplar("05.11.2026", "", DIGER_MUSTERI, "g"))
    ornek_kaydet(s, "QP-1")
    s.listeye_don()
    s.onayla(0)
    s.tablo.selectRow(0)
    assert s.btn_musteri_bagla.isHidden()
    s._musteri_secici = lambda: _kart_id(db, DIGER_MUSTERI)
    s.musteri_bagla(0)
    assert c.mesajlar[-1][0] == "hata" and "Belgede müşteri adı dolu" in c.mesajlar[-1][2]
    assert db.get_itp()[0]["musteri_id"] == _kart_id(db, ORNEK_MUSTERI)


def test_buyuk_harf_ornek_siparis_kart_acma_yolu_adi_donusturur(app, db):
    s, c = sekme(db)
    kid = s._musteri_ekle("zeta   yapı ve mühendislik ltd.")
    assert db.musteri_sozlugu()[kid]["ad"] == "Zeta Yapı ve Mühendislik Ltd."


def test_c_o1_secilen_kart_silinmisse_sorular_acilmadan_hata(app, db):
    """C-O1 (denetim 2026-11-22): seçici kartı verdi ama kart o sırada silinmişse belge adı /
    gerekçe / onay sorusu AÇILMAZ; anlaşılır hata ve yazma yok."""
    oturum(db, K.YONETICI)
    _o2_onayli_musterisiz(db)
    c = _KayitliGirdi("KURUM_B / ÖRNEK", "müşteri listesinden önce onaylandı")
    s, __ = sekme(db, c)
    s._musteri_secici = lambda: 999                                  # kart listede yok
    s.musteri_bagla(0)
    assert c.sorulan == []
    assert c.mesajlar == [("hata", "Müşteri bağla", "Müşteri kartı başka bir cihazda silinmiş.")]
    r = db.get_itp()[0]
    assert r.get("musteri_id") is None and "musteri_ozel_ad" not in r
    assert db._c.execute("SELECT COUNT(*) FROM guvenlik WHERE olay LIKE 'itp_musteri%'").fetchone()[0] == 0


def test_dil_gecisinde_yeni_formda_olusturulmus_belge_korunur(pencere):
    """B-O1/D1: durumu_yukle içindeki _yukleniyor koruması: müşteri alanı metni yeniden yazılırken
    belge sıfırlanmaz (koruma kalkarsa dil geçişi oluşturulmuş belgeyi siler)."""
    from app import dil
    s = pencere.itp_page
    s.yeni()
    s.editor.ornek_yukle("kurum_as")
    s.editor._musteri_ata(_kart_id(pencere.db, DIGER_MUSTERI), "KURUM_B ÖZEL")
    assert s.editor.olustur() is not None
    try:
        pencere.toggle_dil()
        e = pencere.itp_page.editor
        assert e.dokuman is not None and e.btn_excel.isEnabled()
    finally:
        dil.ayarla("tr")
