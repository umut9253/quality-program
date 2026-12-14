# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""ITP / Kalite Planı sekmesi (Plan 5a): kayıtlı siparişlerin listesi + düzenleyici.

Liste → Aç / Yeni → ITPPage (kayıt kipi). Kurallar app/itp/kayit.py'de (Qt'siz); burada
yalnız seçim, diyalog ve veritabanı çağrısı vardır. Diyaloglar (girdi, üç seçenekli soru,
mesaj) testler için enjekte edilebilir. Kayıt kalıcı kimliği (id, sürüm) açılışta alınır:
liste yenilense de aynı kayda, açıldığı sürümle yazılır (2026-10-31 deseni).
"""
import collections.abc
from datetime import date

from PySide6.QtWidgets import (QHBoxLayout, QHeaderView, QInputDialog, QLineEdit, QMessageBox,
                             QPushButton, QStackedWidget, QTableWidget, QTableWidgetItem,
                             QVBoxLayout, QWidget)

from . import kimlik
from . import musteri as musteri_kural
from .database import CakismaHatasi, VeritabaniHatasi, YetkiHatasi
from .itp import kayit as R
from .itp.goruntu import GoruntuHatasi
from .itp_page import HATALAR, ITPPage, MusteriSecDialog, _varsayilan_mesaj
from .search_utils import tr_fold
from .widgets import page_header
from .dil import N_, _

SUTUNLAR = (N_("Doküman No"), N_("Rev"), N_("Müşteri"), N_("Proje"), N_("Sipariş No"), N_("Tarih"), N_("Durum"))
_YAZMA_HATALARI = (R.KayitHatasi, CakismaHatasi, YetkiHatasi, VeritabaniHatasi,
                   GoruntuHatasi) + HATALAR


class ITPSekme(QStackedWidget):
    def __init__(self, db, mesaj=None, girdi=None, uc_secenek=None):
        super().__init__()
        self.db = db
        self._mesaj = mesaj or (lambda tur, b, m: _varsayilan_mesaj(self, tur, b, m))
        self.girdi = girdi or self._qt_girdi
        self.uc_secenek = uc_secenek or self._qt_uc_secenek
        self._uc_secim_musteri = None   # V-M-2 sorusu (testler enjekte eder); None = Qt kutusu
        self._musteri_secici = None     # O-2 kart seçimi (testler enjekte eder); None = MusteriSecDialog
        k = db.kullanici
        self.rol = k.rol if k else None
        self.acik = None            # açık kaydın (id, sürüm); None = yeni (kaydedilmemiş)
        self._satir_indeks = []     # tablo satırı → db listesindeki indeks
        self.liste = self._liste_kur()
        self.editor = ITPPage(mesaj=self._mesaj, rol=self.rol, on_kaydet=self._kaydet,
                              on_aktarim=self._aktarim, on_listeye_don=self.listeye_don,
                              firma=db.firma, sartname_kayitlari=db.sartname_sozlugu,
                              musteriler=db.musteri_sozlugu, musteri_yonet=self.musterileri_ac,
                              musteri_ekle=self._musteri_ekle,
                              musteri_aktiflestir=self._musteri_aktiflestir,
                              musteri_anahtar=self._musteri_anahtar,
                              kayit_anahtari=lambda: self.acik)
        self.addWidget(self.liste)
        self.addWidget(self.editor)
        self.refresh()

    # ── varsayılan diyaloglar ──────────────────────────────────────
    def _qt_girdi(self, baslik, etiket, varsayilan=""):
        metin, ok = QInputDialog.getText(self, baslik, etiket, text=varsayilan)
        return metin if ok else None

    def _qt_uc_secenek(self, baslik, metin):
        B = QMessageBox.StandardButton
        y = QMessageBox.question(self, baslik, metin, B.Save | B.Discard | B.Cancel, B.Save)
        return {B.Save: "kaydet", B.Discard: "atla"}.get(y, "vazgec")

    # ── yetki ─────────────────────────────────────────────────────
    def _yazabilir(self):
        return self.rol is None or kimlik.yetkili(self.rol, kimlik.DUZENLEYICI)

    # ── liste ──────────────────────────────────────────────────────
    def _liste_kur(self):
        w = QWidget()
        L = QVBoxLayout(w); L.setContentsMargins(24, 20, 24, 16); L.setSpacing(10)
        L.addWidget(page_header(_("ITP / Kalite Planı"),
                                _("Kayıtlı ITP ve Kalite Planları; açın, yeni oluşturun, "
                                "revizyon açın")))
        ust = QHBoxLayout()
        self.arama = QLineEdit(); self.arama.setPlaceholderText(_("Ara (no, müşteri, proje…)"))
        self.arama.textChanged.connect(self._suz)   # liste kısa: anında süz (test de bekler)
        ust.addWidget(self.arama, 1)
        self.btn_yeni = QPushButton(_("+  Yeni")); self.btn_yeni.setObjectName("btn_primary")
        self.btn_ac = QPushButton(_("Aç"))
        self.btn_kopyala = QPushButton(_("Kopyala"))
        self.btn_onay = QPushButton(_("Müşteri onayı"))
        self.btn_yeni_rev = QPushButton(_("Yeni rev"))
        self.btn_sil = QPushButton(_("Sil"))
        self.btn_musteri_bagla = QPushButton(_("Müşteri bağla…"))   # O-2: yalnız Yönetici görür
        self.btn_musteriler = QPushButton(_("Müşteriler…")); self.btn_musteriler.setObjectName("btn_ghost")
        self.btn_musteriler.clicked.connect(lambda _=False: self.musterileri_ac())
        self.btn_yeni.clicked.connect(self.yeni)
        for b, fn in ((self.btn_ac, self.ac), (self.btn_kopyala, self.kopyala),
                      (self.btn_onay, self.onayla), (self.btn_yeni_rev, self.yeni_rev),
                      (self.btn_sil, self.sil), (self.btn_musteri_bagla, self.musteri_bagla)):
            b.setObjectName("btn_ghost" if b is not self.btn_ac else "btn_primary")
            b.clicked.connect(lambda _=False, fn=fn: self._secili_ile(fn))
        for b in (self.btn_yeni, self.btn_ac, self.btn_kopyala, self.btn_onay,
                  self.btn_yeni_rev, self.btn_sil, self.btn_musteri_bagla, self.btn_musteriler):
            ust.addWidget(b)
        L.addLayout(ust)
        self.tablo = QTableWidget(0, len(SUTUNLAR))
        self.tablo.setHorizontalHeaderLabels([_(x) for x in SUTUNLAR])
        self.tablo.verticalHeader().setVisible(False)
        self.tablo.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tablo.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tablo.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tablo.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tablo.itemSelectionChanged.connect(self._dugmeler)
        self.tablo.cellDoubleClicked.connect(lambda r, _c: self._secili_ile(self.ac))
        L.addWidget(self.tablo, 1)
        return w

    def refresh(self):
        kayitlar = self.db.get_itp()
        kartlar = self.db.musteri_sozlugu()
        sira = sorted(range(len(kayitlar)),
                      key=lambda i: (tr_fold(kayitlar[i]["no"]), -kayitlar[i]["rev_sira"]))
        self._satir_indeks = sira
        self.tablo.setRowCount(0)
        for i in sira:
            v = kayitlar[i]
            b = v["baslik"]
            r = self.tablo.rowCount()
            self.tablo.insertRow(r)
            if isinstance(v.get("musteri_id"), collections.abc.Hashable):
                musteri = R.musteri_metni(v, kartlar)                                  # V-M-14
            else:   # hashlenemeyen musteri_id (bozuk kayıt): kayıttaki ad gösterilir
                musteri = b.get("musteri", "")
            for c, metin in enumerate((v["no"], v["rev"], musteri,
                                       b.get("proje", ""), b.get("siparis_no", ""),
                                       b.get("tarih", ""), R.durum_metni(v))):
                self.tablo.setItem(r, c, QTableWidgetItem(str(metin)))
        self._suz()
        self._dugmeler()

    def _suz(self, *_):
        q = tr_fold(self.arama.text().strip())
        for r in range(self.tablo.rowCount()):
            metin = " ".join(self.tablo.item(r, c).text() for c in range(len(SUTUNLAR)))
            self.tablo.setRowHidden(r, bool(q) and q not in tr_fold(metin))

    def secili_indeks(self):
        satirlar = self.tablo.selectionModel().selectedRows()
        return self._satir_indeks[satirlar[0].row()] if satirlar else None

    def _secili_ile(self, fn):
        i = self.secili_indeks()
        if i is None:
            self._mesaj("bilgi", _("Seçim yok"), _("Önce listeden bir kayıt seçin."))
            return
        fn(i)

    def _dugmeler(self):
        yaz = self._yazabilir()
        for b in (self.btn_yeni, self.btn_kopyala, self.btn_onay, self.btn_yeni_rev):
            b.setVisible(yaz)
        i = self.secili_indeks()
        v = None if i is None else self.db.get_itp()[i]
        sil_gorunur = yaz and (v is None or v["durum"] == R.TASLAK
                               or self.rol in (None, kimlik.YONETICI))
        self.btn_sil.setVisible(sil_gorunur)
        self.btn_ac.setEnabled(v is not None)
        self.btn_kopyala.setEnabled(v is not None)
        self.btn_onay.setEnabled(v is not None and v["durum"] == R.TASLAK)
        self.btn_yeni_rev.setEnabled(v is not None and R.en_yuksek_mi(self.db.get_itp(), v))
        self.btn_sil.setEnabled(v is not None)
        # O-2 / O-2b: müşterisiz ya da belgede adı boş kilitli kayıt seçiliyken yalnız Yönetici;
        # yetki asıl DB katmanında
        self.btn_musteri_bagla.setVisible(self.rol in (None, kimlik.YONETICI) and v is not None
                                          and R.musteri_baglanabilir(v))

    # ── ekran geçişi ───────────────────────────────────────────────
    def _aktif_musteri_var(self):
        return any(k.get("durum") == musteri_kural.AKTIF for k in self.db.get_musteri())

    def excel_bekleniyor(self):
        """Excel aktarımı sürerken sonucu kaybettirecek ya da başka kayda yazdıracak geçişler
        (listeye dönüş, başka kayıt açma, onay, tema/dil yeniden kurulumu, kapanış) engellenir.
        Engellendiyse kullanıcıya söylenir ve True döner."""
        if not self.editor.excel_calisiyor():
            return False
        self._mesaj("bilgi", _("Excel aktarımı"), _("Excel aktarımı sürüyor; bitmesini bekleyin."))
        return True

    def yeni(self):
        if self.excel_bekleniyor():
            return
        if not self._aktif_musteri_var():     # müşteri yoksa ITP yok: önce müşteri eklenir
            if self._mesaj("soru", _("Müşteri yok"), _(
                    "ITP / Kalite Planı oluşturmak için önce müşteri eklemelisiniz. "
                    "Müşteriler penceresi açılsın mı?")):
                self.musterileri_ac(_("Önce bir müşteri ekleyin; ardından ITP oluşturabilirsiniz."))
            if not self._aktif_musteri_var():
                return
        self._yeni_form()

    def _yeni_form(self):
        self.acik = None
        self.editor.kaydi_yukle(None)
        self.setCurrentWidget(self.editor)

    # ── müşteriler (G4) ────────────────────────────────────────────
    def musterileri_ac(self, bilgi=None):
        """Müşteriler penceresi (kipli; G3). `bilgi`: pencere üstündeki bilgi satırı metni;
        hata/soru kutuları `mesaj_kutusu` ile bu sekmenin `_mesaj`ına gider.
        Kapanınca liste ve açık düzenleyici eşitlenir."""
        from .musteri_page import MusterilerDialog   # geç: pencere yalnız gerektiğinde yüklensin
        d = MusterilerDialog(self.db, self, mesaj=bilgi, mesaj_kutusu=self._mesaj)
        d.exec()
        self._musteri_esitle()
        return d.secilen_id   # V-M-2: "Mevcut kartı kullan" denen kart (seçici onu ön seçer)

    def _musteri_ekle(self, ad):
        """«Örnek sipariş yükle»de firma adı listede yoksa (V-M-6) o adla kart açar; Müşteriler
        penceresindeki gibi önce kesin hatalar, sonra aksan katlamalı benzer kart sorusu (V-M-2).
        Döner: kart id'si (yeni ya da "Mevcut kartı kullan"); vazgeçilirse / hata olursa None."""
        from .musteri_soru import benzer_karar, uc_secim_kutusu
        uc = self._uc_secim_musteri or (lambda b, m, s: uc_secim_kutusu(self, b, m, s))
        try:
            veri = musteri_kural.kayit_kur(musteri_kural.buyuk_harfle_baslat(ad))   # 2026-11-22
            musteri_kural.ekle_kontrol(self.db.get_musteri(), veri)
            eslesen = musteri_kural.benzer_kartlar(veri["ad"], self.db.musteri_sozlugu())
            if eslesen:
                karar = benzer_karar(uc, veri["ad"], eslesen, True)
                if karar == "vazgec":
                    return None
                if karar == "mevcut":
                    kid, kart = eslesen[0]
                    if kart["durum"] != musteri_kural.AKTIF:
                        if not musteri_kural.aktiflestirme_sorulur(kart, self.rol):   # V-M-17
                            self._mesaj("bilgi", _("Müşteri"), _(
                                "'{ad}' kartı pasif; seçilebilmesi için önce «Etkinleştir» ile aktif "
                                "yapın.").format(ad=kart["ad"]))
                            return None
                        a = self._musteri_anahtar(kid)      # sorudan ÖNCE (kimlik kuralı)
                        if not self._mesaj("soru", _("Müşteri"), musteri_kural.aktiflestirme_sorusu(kart)):
                            return None
                        return kid if self._musteri_aktiflestir(kid, a) else None
                    return kid
            return self.db.add_musteri(veri)
        except _YAZMA_HATALARI + (musteri_kural.MusteriHatasi,) as e:
            self._mesaj("hata", _("Örnek sipariş"), str(e))
            return None

    def _musteri_anahtar(self, kid):
        """Kartın (id, sürüm) anahtarı; kart yoksa None. Evet/Hayır sorusu AÇILMADAN önce alınır."""
        j = self.db.indeks("musteri", kid)
        return None if j is None else self.db.anahtar("musteri", j)

    def _musteri_aktiflestir(self, kid, anahtar=None):
        """Pasif kartı aktif yapar (V-M-17): Müşteriler penceresindeki «Etkinleştir» ile aynı
        güncelleme yolu (sürüm denetimi, denetim izi). `anahtar`: soru açılmadan önce alınan
        (id, sürüm); soru sırasında kart değişmişse CakismaHatasi (veri ezilmez). Başarılıysa True;
        hata mesajla gösterilir."""
        if anahtar is None:
            anahtar = self._musteri_anahtar(kid)

        def yaz():
            j = None if anahtar is None else self.db.indeks("musteri", anahtar[0])
            if j is None:
                raise CakismaHatasi(_("Müşteri kartı başka bir cihazda silinmiş."))
            self.db.update_musteri(j, dict(self.db.get_musteri()[j], durum=musteri_kural.AKTIF),
                                   anahtar=anahtar)
        return self._yaz(_("Güncellenemedi"), yaz)

    def _musteri_esitle(self):
        """Ad değişikliği sonrası: bağlı taslaklar yeni adı almıştır (zincirli yazma kaydın
        sürümünü artırmış olabilir); açık düzenleyici de yeni ada ve sürüme eşitlenir.
        Kaydedilmemiş girdiler korunur. Kilitli kayıtta belge eski adla kalır; ekranda güncel kart adı
        ve "(belgede: eski ad)" notu görünür (V-M-14)."""
        self.refresh()
        e = self.editor
        if self.currentWidget() is e and e._kilitli_kayit and self.acik is not None:
            j = self.db.indeks("itp", self.acik[0])
            if j is not None:
                e.kaydi_yukle(self.db.get_itp()[j])
            return
        if self.currentWidget() is not e or e.salt_okunur or e.musteri_id is None:
            return
        if self.acik is not None:
            j = self.db.indeks("itp", self.acik[0])
            if j is None:       # başka cihazda silinmiş: kaydet çakışma mesajını verir
                return
            self.acik = self.db.anahtar("itp", j)
            if not e.degisti:   # değişiklik yok: kaydı yeniden oku (belge de yeni adla oluşur)
                try:
                    e.kaydi_yukle(self.db.get_itp()[j])
                except _YAZMA_HATALARI as hata:
                    self._mesaj("hata", _("Açılamadı"), str(hata))
                return
            if e.musteri_id not in self.db.musteri_sozlugu():   # kart birleştirilip silindi (V-M-4):
                e.musteri_id = self.db.get_itp()[j].get("musteri_id")   # kayıt hedefe bağlandı
        e._musteri_ata(e.musteri_id, e.musteri_ozel_ad)   # V-M-31: özel belge adı ezilmez

    def ac(self, i, olustur=True):
        if self.excel_bekleniyor():
            return
        anahtar = self.db.anahtar("itp", i)
        try:
            self.editor.kaydi_yukle(self.db.get_itp()[i], olustur)
        except _YAZMA_HATALARI as e:
            self._mesaj("hata", _("Açılamadı"), str(e))
            return
        self.acik = anahtar
        self.setCurrentWidget(self.editor)

    def _kaydedilmemis_sor(self):
        """Düzenleyicide kaydedilmemiş değişiklik varsa sorar. Devam edilebilir mi?"""
        if self.currentWidget() is not self.editor or not self.editor.degisti \
                or self.editor.salt_okunur:
            return True
        secim = self.uc_secenek(_("Kaydedilmemiş değişiklik"),
                                _("ITP / Kalite Planı'nda kaydedilmemiş değişiklik var. "
                                "Kaydedilsin mi?"))
        if secim == "kaydet":
            return self.editor.kaydet()
        return secim == "atla"

    def listeye_don(self):
        if self.excel_bekleniyor() or not self._kaydedilmemis_sor():
            return False
        self.acik = None
        self.refresh()
        self.setCurrentWidget(self.liste)
        return True

    def kapatilabilir(self):
        return not self.excel_bekleniyor() and self._kaydedilmemis_sor()

    # ── yazma ──────────────────────────────────────────────────────
    def _yaz(self, baslik, fn):
        """fn() veritabanına yazar; hata mesajla gösterilir. Başarılıysa True."""
        try:
            fn()
        except _YAZMA_HATALARI as e:
            self._mesaj("hata", baslik, str(e))
            if isinstance(e, CakismaHatasi):
                self.refresh()
            return False
        self.refresh()
        return True

    def _kaydet(self, girdi):
        kayitlar = self.db.get_itp()
        secim = dict(sartnameler=self.editor.secim, siparis_ozel=self.editor.siparis_ozel,
                     musteri_id=self.editor.musteri_id,
                     musteri_ozel_ad=self.editor.musteri_ozel_ad)        # V-M-31

        def yaz():
            if self.acik is None:
                veri = R.kayit_kur(*girdi, **secim)
                R.kaydet_kontrol(kayitlar, veri)
                kid = self.db.add_itp(veri)
                self.acik = (kid, 0)
            else:
                i = self.db.indeks("itp", self.acik[0])
                if i is None:
                    raise CakismaHatasi(_("Kayıt başka bir cihazda silinmiş."))
                veri = R.girdileri_guncelle(kayitlar[i], *girdi, **secim)
                R.kaydet_kontrol(kayitlar, veri, haric=i)
                self.db.update_itp(i, veri, anahtar=self.acik)
                self.acik = self.db.anahtar("itp", self.db.indeks("itp", self.acik[0]))
        if not self._yaz(_("Kaydedilemedi"), yaz):
            return False
        i = self.db.indeks("itp", self.acik[0])
        self.editor.lbl_kayit.setText(
            _("{d}  Rev.{d2}  ·  Taslak").format(d=self.db.get_itp()[i]['no'], d2=self.db.get_itp()[i]['rev']))
        return True

    def _aktarim(self, dokuman, anahtar):
        """Aktarılan belgeyi `anahtar`daki kayda (`son_aktarim`) yazar: aktarım BAŞLARKEN açık olan
        kayıt; bittiğinde açık olan değil (bağımsız inceleme Y-1). Kayıt yazılamazsa istisna fırlatır;
        çağıran nedeni dosya yoluyla TEK iletide gösterir. Liste tazelemesi kaydın parçası değildir:
        sekme yok edilmişse tazeleme atlanır, yazılmış kayıt hata sayılmaz (D-a)."""
        if anahtar is None:
            raise R.KayitHatasi(_("Aktarılan belge kayıtlı değil."))
        try:
            i = self.db.indeks("itp", anahtar[0])
            if i is None:
                raise CakismaHatasi(_("Kayıt başka bir cihazda silinmiş."))
            self.db.update_itp(i, R.aktarim_kaydi(self.db.get_itp()[i], dokuman), anahtar=anahtar)
        except CakismaHatasi as e:
            self._liste_tazele()
            raise CakismaHatasi(f"{e} " + _("Kaydı yeniden açıp tekrar aktarın.")) from e
        if self.acik is not None and self.acik[0] == anahtar[0]:
            self.acik = self.db.anahtar("itp", self.db.indeks("itp", anahtar[0]))
        self._liste_tazele()

    def _liste_tazele(self):
        try:
            self.refresh()
        except RuntimeError:     # sekme yok edilmiş (ör. program kapanırken); kayıt etkilenmez
            pass

    def _guncel_indeks(self, anahtar):
        """Diyalogdan sonra: kayıt hâlâ var mı, şimdiki indeksi (liste 3 sn'de yenilenir)."""
        j = self.db.indeks("itp", anahtar[0])
        if j is None:
            self._mesaj("hata", _("Kayıt yok"), _("Kayıt başka bir cihazda silinmiş; liste yenilendi."))
            self.refresh()
        return j

    def _musteri_hazir(self, baslik, fn, v):
        """Müşterisiz / pasif müşterili kayıtta işlem, girdi diyalogları açılmadan reddedilir;
        asıl denetim yine veritabanı katmanındadır (V-M-5, V-M-9)."""
        return self._yaz(baslik, lambda: fn(v, self.db.musteri_sozlugu()))

    def onayla(self, i):
        if self.excel_bekleniyor():          # Y-3: kilit, aktarım kayda geçmeden alınmasın
            return
        if not self._musteri_hazir(_("Onaylanamadı"), R.musteri_kontrol, self.db.get_itp()[i]):
            return
        # Kayıt kimliği diyalogdan ÖNCE (CLAUDE.md: indeks diyalog sırasında kayabilir)
        anahtar = self.db.anahtar("itp", i)
        if (R.aktarimdan_sonra_degisti(self.db.get_itp()[i], self.db.firma().ad,
                                       self.db.sartname_sozlugu(), self.db.musteri_sozlugu(),
                                       self.db.firma().ekstruzyon)
                and not self._mesaj("soru", _("Müşteri onayı"), _(R.AKTARIM_FARKI))):
            return
        tarih = self.girdi(_("Müşteri onayı"), _("Onay tarihi (GG.AA.YYYY):"),
                           date.today().strftime("%d.%m.%Y"))
        if tarih is None:
            return
        not_ = self.girdi(_("Müşteri onayı"), _("Not (yazı no vb., isteğe bağlı):"), "")
        if not_ is None or (j := self._guncel_indeks(anahtar)) is None:
            return
        k = self.db.kullanici
        self._yaz(_("Onaylanamadı"), lambda: self.db.update_itp(
            j, R.onayla(self.db.get_itp()[j], tarih, not_, k.ad if k else "sistem",
                     self.db.firma().ad, self.db.sartname_sozlugu(), self.db.musteri_sozlugu(),
                     self.db.firma().ekstruzyon),
            anahtar=anahtar))

    def yeni_rev(self, i):
        v = self.db.get_itp()[i]
        if not self._musteri_hazir(_("Yeni rev açılamadı"), R.musteri_adini_esitle, v):
            return
        anahtar = self.db.anahtar("itp", i)
        rev = None
        if R.rev_sorulur(v):
            rev = self.girdi(_("Yeni rev"), _("Rev '{d}' sayısal değil; yeni rev:").format(d=v['rev']), "")
            if rev is None:
                return
        if (j := self._guncel_indeks(anahtar)) is None:
            return
        sonuc = {}

        def yaz():
            kayitlar = self.db.get_itp()
            eski, yeni = R.yeni_rev(kayitlar, kayitlar[j], rev, firma=self.db.firma().ad,
                                    sartname_kayitlari=self.db.sartname_sozlugu(),
                                    musteriler=self.db.musteri_sozlugu(),
                                    ekstruzyon=self.db.firma().ekstruzyon)
            # kilitleme + yeni taslak tek işlemde; sürüm açılıştaki (arada değiştiyse çakışma)
            sonuc["kid"] = self.db.itp_yeni_rev(j, eski, yeni, anahtar=anahtar)
        if self._yaz(_("Yeni rev açılamadı"), yaz):
            self.ac(self.db.indeks("itp", sonuc["kid"]))

    def kopyala(self, i):
        if not self._musteri_hazir(_("Kopyalanamadı"), R.musteri_adini_esitle, self.db.get_itp()[i]):
            return
        anahtar = self.db.anahtar("itp", i)
        no = self.girdi(_("Kopyala"), _("Yeni doküman no:"), "")
        if no is None or (j := self._guncel_indeks(anahtar)) is None:
            return
        kayitlar = self.db.get_itp()
        self._yaz(_("Kopyalanamadı"), lambda: self.db.add_itp(
            R.kopyala(kayitlar, kayitlar[j], no, self.db.musteri_sozlugu())))

    def _qt_musteri_sec(self):
        d = MusteriSecDialog(self.db.musteri_sozlugu, None, self)   # yalnız aktif kartlar
        return d.sonuc() if d.exec() else None

    def musteri_bagla(self, i):
        """O-2: müşterisiz kilitli kayda Yönetici yalnız müşteri bağlantısı ekler; O-2b: belgede adı
        boş bağlı kaydın bağlantısını başka karta taşır. Belge değişmez. Sırayla: kart seçimi, belgede
        kullanılacak ad (V-M-28; kart adı önceden dolu), gerekçe (V-M-29), onay sorusu (yeniden
        bağlamada eski ve yeni kart adı). Kayıt ve kart kimliği (id, sürüm) sorular açılmadan alınır;
        kurallar `kayit.musteri_bagla`, yazma `Database.itp_musteri_bagla`."""
        anahtar = self.db.anahtar("itp", i)
        v = self.db.get_itp()[i]
        kid = (self._musteri_secici or self._qt_musteri_sec)()
        if kid is None:
            return
        k = self.db.indeks("musteri", kid)
        kart = None if k is None else self.db.anahtar("musteri", k)
        if kart is None:       # C-O1: sorular açılmadan (kart başka cihazda silinmiş)
            self._mesaj("hata", _("Müşteri bağla"), _("Müşteri kartı başka bir cihazda silinmiş."))
            return
        kartlar = self.db.musteri_sozlugu()
        yeni_ad = kartlar[kid]["ad"] if kid in kartlar else ""
        belge_adi = self.girdi(_("Müşteri bağla"), _(
            "Belgede müşteri adı ne olsun? (onaylı belge değişmez; bu ad sonraki revizyon ve "
            "kopyada kullanılır. Her kelime büyük harfle başlatılır (kısaltmaları büyük harfle yazın, "
            "ör. KURUM_B). Yalnız büyük/küçük harf farkı "
            "kart adı sayılır; farklı bir ad belgeye yazılır.)"), yeni_ad)
        if belge_adi is None:
            return
        gerekce = self.girdi(_("Müşteri bağla"), _(
            "{d} Rev.{d2} kilitli. Müşteri bağlama gerekçesi:").format(d=v["no"], d2=v["rev"]), "")
        if gerekce is None:
            return
        eski_id = v.get("musteri_id")
        if eski_id is None:
            soru = _("Bu onaylı kayda yalnız müşteri bağlantısı eklenecek; belge içeriği değişmez. "
                     "Devam?")
        else:
            eski = kartlar.get(eski_id) if isinstance(eski_id, collections.abc.Hashable) else None
            soru = _("Bu kaydın müşteri bağlantısı değiştirilecek; belge içeriği değişmez.\n\n"
                     "Eski kart: {eski}\nYeni kart: {yeni}\n\nDevam?").format(
                         eski=eski["ad"] if eski else _("(kart yok)"), yeni=yeni_ad)
        if not self._mesaj("soru", _("Müşteri bağla"), soru):
            return
        if (j := self._guncel_indeks(anahtar)) is None:
            return

        def yaz():
            if kart is None:
                raise CakismaHatasi(_("Seçilen müşteri kartı başka bir cihazda silinmiş; liste "
                                      "yenilendi."))
            self.db.itp_musteri_bagla(j, kart, belge_adi=belge_adi, gerekce=gerekce,
                                      anahtar=anahtar)
        if self._yaz(_("Müşteri bağlanamadı"), yaz):
            self._mesaj("bilgi", _("Müşteri bağla"), _(
                "Müşteri bağlantısı eklendi; bu kayıttan artık yeni rev / kopya açılabilir."))

    def sil(self, i):
        anahtar = self.db.anahtar("itp", i)
        v = self.db.get_itp()[i]
        gerekce = ""
        if R.kilitli(v):
            gerekce = self.girdi(_("Kilitli revizyonu sil"),
                                 _("{d} Rev.{d2} kilitli. Silme gerekçesi:").format(d=v['no'], d2=v['rev']), "")
            if gerekce is None:
                return
        elif not self._mesaj("soru", _("Sil"), _("{d} Rev.{d2} taslağı silinsin mi?").format(d=v['no'], d2=v['rev'])):
            return
        # anahtar verildiği için delete_itp kaydı id ile bulur (indeks kaymış olsa da)
        self._yaz(_("Silinemedi"), lambda: self.db.delete_itp(i, anahtar=anahtar, gerekce=gerekce))

    # ── tema geçişinde durum taşıma (V-4-3) ────────────────────────
    def durum(self):
        return {"ekran": "editor" if self.currentWidget() is self.editor else "liste",
                "acik": self.acik, "degisti": self.editor.degisti,
                "editor": self.editor.durum(), "arama": self.arama.text()}

    def durumu_yukle(self, d):
        self.arama.setText(d["arama"])
        if d["ekran"] != "editor":
            return
        i = None if d["acik"] is None else self.db.indeks("itp", d["acik"][0])
        if i is not None and not d["degisti"]:
            self.ac(i)
            return
        if i is not None:
            self.ac(i, olustur=False)   # doküman ve cevaplar durumdan gelir (5c-2 doğrulama O-2)
        else:
            self._yeni_form()           # müşteri denetimi yok: durum geri yüklenir
            if d["acik"] is not None:   # sessizce yeni kayıt olarak eklenmesin
                self._mesaj("bilgi", _("Kayıt silinmiş"),
                            _("Açık kayıt başka bir cihazda silinmiş; girdileriniz yeni kayıt "
                            "olarak açıldı. Kaydederseniz yeni kayıt oluşur."))
        self.acik = d["acik"] if i is not None else None
        self.editor.durumu_yukle(d["editor"])
        self.editor.degisti = d["degisti"]
