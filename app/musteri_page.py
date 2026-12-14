# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Müşteri yönetim penceresi (G3, 2026-11-17): ITP listesindeki "Müşteriler…" düğmesiyle açılan
kipli pencere (yan menü sayfası değil). Kurallar app/musteri.py'de (Qt'siz); burada yalnız liste,
kart penceresi ve veritabanı çağrısı vardır.

MusterilerDialog(db, parent=None, mesaj=None).exec(): mesaj (metin) verilirse pencerenin üstünde
bilgi satırı olarak görünür. Yazma yetkisi (kimlik.DUZENLEYICI ve üstü) yoksa düzenleme düğmeleri gizlenir.
Kayda indeksle yazan her akış kimliği pencere/kart açılmadan alır (`db.anahtar`; CLAUDE.md).
"""
import unicodedata

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QHeaderView,
                             QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                             QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import kimlik, musteri as M
from .database import CakismaHatasi, VeritabaniHatasi, YetkiHatasi
from .dil import N_, _
from .itp_page import MusteriSecDialog, _varsayilan_mesaj
from .musteri_soru import benzer_karar, uc_secim_kutusu
from .search_utils import matches_query, tr_fold

# N_: yalnız işaretleme (modül yüklenirken çevrilmez); çeviri kullanım yerinde `_()` ile yapılır
SUTUNLAR = (N_("Ad"), N_("Durum"), N_("ITP sayısı"), N_("Yetkili kişi"), N_("Telefon"), N_("E-posta"),
            N_("Varsayılan şartname"))
# kart penceresindeki iletişim alanları (V-M-1): (kayıt alanı, etiket); adres çok satırlı
ILETISIM_ETIKETLERI = (("yetkili", N_("Yetkili kişi")), ("telefon", N_("Telefon")),
                       ("eposta", N_("E-posta")), ("adres", N_("Adres")))
_YAZMA_HATALARI = (M.MusteriHatasi, CakismaHatasi, YetkiHatasi, VeritabaniHatasi)


class _Vazgec(Exception):
    """Kullanıcı kart kaydından vazgeçti (benzer kart sorusu); kart penceresi açık kalır, hata yok."""


def _aile_anahtari(k):
    return tr_fold(k["kurum"].strip()), tr_fold(k["ad"].strip())


def _aile_metni(k):
    return f"{k['kurum']} / {k['ad']}"


def sartname_aileleri(sozluk):
    """Şartname kütüphanesinden (id → kayıt) kurum + ad aileleri, ilk görülme sırasıyla; her biri
    {"kurum", "ad", "yururlukte"} (yururlukte: ailede yürürlükte revizyon var mı)."""
    from .itp.sartname import YURURLUKTE   # geç: ITP motoru yalnız gerektiğinde yüklensin
    aileler = {}
    for r in sozluk.values():
        a = aileler.setdefault(_aile_anahtari(r), {"kurum": r["kurum"].strip(),
                                                   "ad": r["ad"].strip(), "yururlukte": False})
        if r["durum"] == YURURLUKTE:
            a["yururlukte"] = True
    return list(aileler.values())


class MusteriKartDialog(QDialog):
    """Müşteri kartı: ad, varsayılan şartname aileleri (çoklu seçim), iletişim alanları (yetkili
    kişi, telefon, e-posta, adres; hepsi isteğe bağlı, belgeye girmez; V-M-1).
    Alan kutuları `ed_<alan>` (ör. ed_telefon; adres çok satırlı).
    kayit None = yeni kart. kaydet(veri): veritabanına yazan çağrı; hata verirse mesaj pencerede
    gösterilir ve pencere kapanmaz. Başarılı kayıttan sonra .veri yazılan kayıttır."""

    def __init__(self, kayit, aileler, parent=None, kaydet=None):
        super().__init__(parent)
        self.setWindowTitle(_("Müşteri"))
        self.setMinimumWidth(520)
        self._kayit, self._kaydet, self.veri = kayit, kaydet, None
        L = QVBoxLayout(self)
        L.addWidget(QLabel(_("Ad (tam unvan)")))
        self.lbl_ad_aciklama = QLabel(_("Her kelime büyük harfle başlatılır."))
        L.addWidget(self.lbl_ad_aciklama)
        self.ed_ad = QLineEdit(kayit["ad"] if kayit else "")
        self.ed_ad.setPlaceholderText(_("Tam unvan, ör. ÖRNEK BORU SANAYİ A.Ş."))
        L.addWidget(self.ed_ad)
        L.addWidget(QLabel(_("Varsayılan şartnameler")))
        self.liste = QListWidget()
        secili = {_aile_anahtari(k) for k in (kayit["varsayilan_sartnameler"] if kayit else [])}
        bilinen = set()
        for a in aileler:
            bilinen.add(_aile_anahtari(a))
            metin = _aile_metni(a)
            if not a.get("yururlukte", True):
                metin += " " + _("(yürürlükte revizyon yok)")
            self._oge(metin, a, _aile_anahtari(a) in secili)
        for k in (kayit["varsayilan_sartnameler"] if kayit else []):   # silinmiş aile sessizce düşmez
            if _aile_anahtari(k) not in bilinen:
                self._oge(_aile_metni(k) + " " + _("(kütüphanede yok)"), k, True)
        self.liste.setMinimumHeight(120)
        L.addWidget(self.liste)
        L.addWidget(QLabel(_("İletişim bilgileri (belgeye girmez)")))
        form = QFormLayout()
        for alan, etiket in ILETISIM_ETIKETLERI:
            deger = kayit[alan] if kayit else ""
            ed = QPlainTextEdit(deger) if alan == "adres" else QLineEdit(deger)
            if alan == "adres":
                ed.setMinimumHeight(70)
            setattr(self, f"ed_{alan}", ed)
            form.addRow(_(etiket), ed)
        L.addLayout(form)
        self.lbl_hata = QLabel()
        self.lbl_hata.setObjectName("musteri_hata")   # renk tema QSS'inde (theme.py)
        self.lbl_hata.setWordWrap(True)
        self.lbl_hata.hide()
        L.addWidget(self.lbl_hata)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                              | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._tamam)
        bb.rejected.connect(self.reject)
        L.addWidget(bb)

    def _oge(self, metin, aile, isaretli):
        o = QListWidgetItem(metin, self.liste)
        o.setFlags(o.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        o.setData(Qt.ItemDataRole.UserRole, {"kurum": aile["kurum"], "ad": aile["ad"]})
        o.setCheckState(Qt.CheckState.Checked if isaretli else Qt.CheckState.Unchecked)

    def secili(self):
        """İşaretli aileler: [{"kurum", "ad"}] (liste sırasıyla)."""
        return [self.liste.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.liste.count())
                if self.liste.item(i).checkState() == Qt.CheckState.Checked]

    def isaretle(self, aileler):
        """Kütüphane satırlarının işaretini verilen ailelere ayarlar; kütüphanede olmayan
        (uyarılı) satırlara dokunmaz."""
        hedef = {_aile_anahtari(k) for k in aileler}
        for i in range(self.liste.count()):
            o = self.liste.item(i)
            if _("(kütüphanede yok)") in o.text():
                continue
            o.setCheckState(Qt.CheckState.Checked if _aile_anahtari(o.data(Qt.ItemDataRole.UserRole))
                            in hedef else Qt.CheckState.Unchecked)

    def _tamam(self):
        ad = self.ed_ad.text()
        # ORTA-1 (AGM-7): ad yalnız NFC/NFD yazım farkıyla aynıysa değişmemiş sayılır
        ayni_ad = bool(self._kayit) and (unicodedata.normalize("NFC", M.ad_duzelt(ad))
                                         == unicodedata.normalize("NFC", self._kayit["ad"]))
        if not ayni_ad:                  # yeni kart ya da ad gerçekten değişti: büyük harf kuralı
            ad = M.buyuk_harfle_baslat(ad)
            self.ed_ad.setText(ad)       # kullanıcı dönüşümü kayıtta görür (hata olsa da)
        veri = M.kayit_kur(ad, self.secili(), yetkili=self.ed_yetkili.text(),
                           telefon=self.ed_telefon.text(), eposta=self.ed_eposta.text(),
                           adres=self.ed_adres.toPlainText())
        if self._kayit:
            veri["durum"] = self._kayit["durum"]
            if ayni_ad:
                veri["ad"] = self._kayit["ad"]   # eski yazım korunur: soru yok, taslak adları yeniden yazılmaz
        try:
            if self._kaydet:
                self._kaydet(veri)
            else:
                M.tutarlilik_kontrol(veri)
        except _Vazgec:
            return
        except _YAZMA_HATALARI as e:
            self.lbl_hata.setText("⚠ " + str(e))
            self.lbl_hata.show()
            return
        self.lbl_hata.hide()
        self.veri = veri
        self.accept()


class MusterilerDialog(QDialog):
    def __init__(self, db, parent=None, mesaj=None, mesaj_kutusu=None):
        """mesaj: üstte gösterilen bilgi metni (G4 göç özeti vb.). mesaj_kutusu(tur, baslik, metin):
        testler için enjekte edilen hata/soru kutusu (ITPSekme._mesaj ile aynı imza)."""
        super().__init__(parent)
        self.db = db
        self._mesaj = mesaj_kutusu or (lambda tur, b, m: _varsayilan_mesaj(self, tur, b, m))
        self._satir_indeks = []     # tablo satırı → db.get_musteri() indeksi
        # V-M-2: "aynı firma mı?" sorusu; (başlık, metin, [(anahtar, etiket)]) → anahtar. Testler
        # değiştirir (ctor imzası G4 sahtesiyle aynı kalsın diye öznitelik).
        self._uc_secim = self._uc_secim_kutusu
        self._girdi = self._qt_girdi    # C-O2 birleştirme gerekçesi; (başlık, etiket, varsayılan) → metin / None
        self.secilen_id = None      # "Mevcut kartı kullan" denilen kart (ITP seçim bağlamı okur)
        self._secilecek_id = None
        k = db.kullanici
        self.rol = k.rol if k else None
        self.setWindowTitle(_("Müşteriler"))
        self.setMinimumSize(980, 460)
        L = QVBoxLayout(self)
        self.lbl_bilgi = QLabel(mesaj or "")
        self.lbl_bilgi.setObjectName("home_sub")
        self.lbl_bilgi.setWordWrap(True)
        self.lbl_bilgi.setVisible(bool(mesaj))
        L.addWidget(self.lbl_bilgi)
        ust = QHBoxLayout()
        self.arama = QLineEdit()
        self.arama.setPlaceholderText(_("Ara (ad, şartname, iletişim…)"))
        self.arama.textChanged.connect(self._suz)
        ust.addWidget(self.arama, 1)
        self.btn_yeni = QPushButton(_("Yeni")); self.btn_yeni.setObjectName("btn_primary")
        self.btn_duzenle = QPushButton(_("Düzenle")); self.btn_duzenle.setObjectName("btn_ghost")
        self.btn_durum = QPushButton(_("Pasife al")); self.btn_durum.setObjectName("btn_ghost")
        self.btn_sil = QPushButton(_("Sil")); self.btn_sil.setObjectName("btn_ghost")
        self.btn_birlestir = QPushButton(_("Birleştir…")); self.btn_birlestir.setObjectName("btn_ghost")
        self.btn_yeni.clicked.connect(self.yeni)
        self.btn_duzenle.clicked.connect(self.duzenle)
        self.btn_durum.clicked.connect(self.durum_degistir)
        self.btn_sil.clicked.connect(self.sil)
        self.btn_birlestir.clicked.connect(lambda _=False: self.birlestir())
        yazabilir = self._yazabilir()
        for b in (self.btn_yeni, self.btn_duzenle, self.btn_durum, self.btn_sil, self.btn_birlestir):
            b.setVisible(yazabilir)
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
        self.tablo.cellDoubleClicked.connect(lambda *_a: self.duzenle())
        L.addWidget(self.tablo, 1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(self.reject)
        bb.button(QDialogButtonBox.StandardButton.Close).setText(_("Kapat"))
        L.addWidget(bb)
        self.refresh()

    # ── yetki ──────────────────────────────────────────────────────
    def _yazabilir(self):
        return self.rol is None or kimlik.yetkili(self.rol, kimlik.DUZENLEYICI)

    # ── liste ──────────────────────────────────────────────────────
    def refresh(self):
        self._suz()

    def _suz(self, *_a):
        self.tablo.setRowCount(0)
        self._satir_indeks = []
        sorgu = self.arama.text()
        itp = self.db.get_itp()
        ids = self.db.musteri_sozlugu()
        kimlikler = list(ids)
        for i, r in enumerate(self.db.get_musteri()):
            sartname = "; ".join(_aile_metni(k) for k in r["varsayilan_sartnameler"])
            if not matches_query(sorgu, r["ad"], sartname, *(r[a] for a in M.ILETISIM_ALANLARI)):
                continue
            durum = _("Aktif") if r["durum"] == M.AKTIF else _("Pasif")
            satir = self.tablo.rowCount()
            self.tablo.insertRow(satir)
            for c, metin in enumerate((r["ad"], durum, str(M.kullanim_sayisi(kimlikler[i], itp)),
                                       r["yetkili"], r["telefon"], r["eposta"], sartname)):
                self.tablo.setItem(satir, c, QTableWidgetItem(metin))
            self._satir_indeks.append(i)
        self._dugmeler()

    def _secili_indeks(self):
        satir = self.tablo.currentRow()
        if satir < 0 or not self.tablo.item(satir, 0) or not self.tablo.item(satir, 0).isSelected():
            return None
        return self._satir_indeks[satir]

    def _dugmeler(self):
        i = self._secili_indeks()
        for b in (self.btn_duzenle, self.btn_durum, self.btn_sil, self.btn_birlestir):
            b.setEnabled(i is not None)
        if i is not None:
            pasif = self.db.get_musteri()[i]["durum"] == M.PASIF
            self.btn_durum.setText(_("Etkinleştir") if pasif else _("Pasife al"))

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

    def _kart(self, kayit, kaydet, kid=None):
        """kid: düzenlenen kartın id'si (yeni kartta None). Varsayılan şartname listesinde yalnız bu
        müşterinin şartname aileleri sunulur (2026-12-07; yeni kartın henüz şartnamesi yok)."""
        from .itp.sartname import musteri_suz
        kart = MusteriKartDialog(kayit, sartname_aileleri(musteri_suz(self.db.sartname_sozlugu(), kid)),
                                 self, kaydet)
        kart.exec()
        self.refresh()
        if self._secilecek_id is not None:        # "Mevcut kartı kullan": o kart seçili görünür
            self._satir_sec(self._secilecek_id)
            self._secilecek_id = None

    def _satir_sec(self, kid):
        j = self.db.indeks("musteri", kid)
        if j is None:
            return
        if j not in self._satir_indeks:           # arama süzgeci gizlemiş: süzgeci kaldır
            self.arama.setText("")
        self.tablo.selectRow(self._satir_indeks.index(j))

    # ── benzer kart sorusu (V-M-2) ─────────────────────────────────
    def _uc_secim_kutusu(self, baslik, metin, secenekler):
        return uc_secim_kutusu(self, baslik, metin, secenekler)

    def _mevcut_kullan(self, kid):
        """Yeni kart açılmaz / ad değişmez; mevcut kart seçilir (ITP seçim bağlamında seçici onu
        ön seçer). Pasif kart (V-M-17, 2026-11-20): düzenleme yetkisi varsa "Aktifleştirilsin mi?"
        sorulur: Evet → kart aktif yapılır ve seçilir, Hayır → hiçbir şey seçilmez ve kart penceresi açık
        kalır (_Vazgec, A-D3); yetkisizde (soru
        yok) bilgi verilir ve kart seçilmez. Kart soru açıkken silinmişse hata mesajı sonrası
        _Vazgec (A-O4)."""
        kart = self.db.musteri_sozlugu().get(kid)
        if kart is None:                          # A-O4: soru açıkken başka cihazda silinmiş
            self._mesaj("hata", _("Müşteri"), _("Müşteri kartı başka bir cihazda silinmiş."))
            self.refresh()
            raise _Vazgec()                       # A-O4 (2026-11-23): kart penceresi girdilerle açık kalır
        self._secilecek_id = kid
        if kart["durum"] != M.AKTIF:
            if not M.aktiflestirme_sorulur(kart, self.rol):
                self._mesaj("bilgi", _("Müşteri"), _("'{ad}' kartı pasif; seçilebilmesi için önce "
                                                    "«Etkinleştir» ile aktif yapın.").format(ad=kart["ad"]))
                return
            a = self.db.anahtar("musteri", self.db.indeks("musteri", kid))   # sorudan ÖNCE (kimlik kuralı)
            if not self._mesaj("soru", _("Müşteri"), M.aktiflestirme_sorusu(kart)):
                self._secilecek_id = None
                raise _Vazgec()                   # A-D3: Hayır → kart penceresi girdilerle açık kalır

            def yaz():
                j = self.db.indeks("musteri", a[0])
                if j is None:
                    raise CakismaHatasi(_("Müşteri kartı başka bir cihazda silinmiş."))
                self.db.update_musteri(j, dict(kart, durum=M.AKTIF), anahtar=a)
            if not self._yaz(_("Güncellenemedi"), yaz):
                return
        self.secilen_id = kid

    def _benzer_kontrol(self, veri, haric=None, yeni_kart=True):
        """True: kullanıcı mevcut kartı seçti, yazma yapılmaz. Vazgeçilirse _Vazgec. Aksi halde
        (benzer yok / "yine de") False."""
        eslesen = M.benzer_kartlar(veri["ad"], self.db.musteri_sozlugu(), haric=haric)
        if not eslesen:
            return False
        karar = benzer_karar(self._uc_secim, veri["ad"], eslesen, yeni_kart)
        if karar == "vazgec":
            raise _Vazgec()
        if karar == "mevcut":
            self._mevcut_kullan(eslesen[0][0])
            return True
        return False

    def _ekle(self, veri):
        M.ekle_kontrol(self.db.get_musteri(), veri)     # kesin hatalar soru sorulmadan
        if not self._benzer_kontrol(veri):
            self.db.add_musteri(veri)

    def _guncelle(self, i, a, veri):
        j = self.db.indeks("musteri", a[0])
        if j is not None and veri["ad"] != self.db.get_musteri()[j]["ad"]:   # yalnız ad değişirken
            M.guncelle_kontrol(self.db.get_musteri(), j, veri)
            if self._benzer_kontrol(veri, haric=a[0], yeni_kart=False):
                return
        self.db.update_musteri(i, veri, anahtar=a)

    def yeni(self):
        self._kart(None, self._ekle)

    def duzenle(self):
        i = self._secili_indeks()
        if i is None or not self._yazabilir():
            return
        a = self.db.anahtar("musteri", i)            # kart açılmadan alınır
        self._kart(self.db.get_musteri()[i], lambda v: self._guncelle(i, a, v), a[0])

    def durum_degistir(self):
        i = self._secili_indeks()
        if i is None:
            return
        a = self.db.anahtar("musteri", i)
        r = self.db.get_musteri()[i]
        yeni = dict(r, durum=M.AKTIF if r["durum"] == M.PASIF else M.PASIF)
        self._yaz(_("Güncellenemedi"), lambda: self.db.update_musteri(i, yeni, anahtar=a))

    def sil(self):
        i = self._secili_indeks()
        if i is None:
            return
        a = self.db.anahtar("musteri", i)
        ad = self.db.get_musteri()[i]["ad"]
        if not self._mesaj("soru", _("Sil"), _("{ad} müşterisi silinsin mi?").format(ad=ad)):
            return
        self._yaz(_("Silinemedi"), lambda: self.db.delete_musteri(i, anahtar=a))

    # ── elle birleştirme (V-M-4) ───────────────────────────────────
    def _hedef_sec(self, kaynak_id):
        """Hedef kart seçimi: aktif kartlar, kaynak hariç. Seçilen id ya da None. Testler değiştirir."""
        d = MusteriSecDialog(lambda: {i: k for i, k in self.db.musteri_sozlugu().items()
                                      if i != kaynak_id}, None, self)
        d.setWindowTitle(_("Birleştir: hedef kartı seçin"))
        return d.sonuc() if d.exec() else None

    @staticmethod
    def _kart_ozeti(kart):
        durum = _("Aktif") if kart["durum"] == M.AKTIF else _("Pasif")
        return " · ".join([f"{kart['ad']} ({durum})"]
                          + [kart[a] for a in ("yetkili", "telefon", "eposta") if kart[a]])

    def _qt_girdi(self, baslik, etiket, varsayilan=""):
        metin, ok = QInputDialog.getText(self, baslik, etiket, text=varsayilan)
        return metin if ok else None

    def birlestir(self):
        """Seçili kart (kaynak) seçilen hedefe birleşir; bilgi + açık onay sorusundan sonra.
        C-O2 (KARAR 2026-11-23): kaynağa bağlı kilitli (onaylı / revize) kayıt varsa Yönetici olmayan
        kullanıcıya baştan mesaj; Yöneticiye (ve kullanıcısız sistem kipine) onay sorusundan önce
        gerekçe sorulur (vazgeçilirse hiçbir şey yazılmaz). Asıl denetim veritabanı katmanındadır."""
        i = self._secili_indeks()
        if i is None or not self._yazabilir():
            return
        kaynak = self.db.anahtar("musteri", i)        # pencere açılmadan alınır
        hid = self._hedef_sec(kaynak[0])
        if hid is None:
            return
        j = self.db.indeks("musteri", hid)
        hedef = self.db.anahtar("musteri", j) if j is not None else (hid, None)
        kartlar = self.db.musteri_sozlugu()
        try:
            plan = M.birlestir_plani(kaynak[0], hid, kartlar, self.db.get_itp())
        except M.MusteriHatasi as e:
            self._mesaj("hata", _("Birleştirilemedi"), str(e))
            return
        metin = _("«{k}» kartı «{h}» kartıyla birleştirilsin mi?\n\n"
                  "Kaynak (silinecek): {ko}\nHedef (korunur): {ho}\n\n"
                  "Etkilenecek ITP kayıtları: {t} taslak (müşteri adı «{h}» olur), {n} kilitli "
                  "(onaylı / revize; belge ve üzerindeki ad değişmez, yalnız bağlantı hedefe geçer).\n"
                  "Kaynak kartın iletişim bilgileri ve varsayılan şartnameleri hedefe aktarılmaz.\n\n"
                  "Bu işlem geri alınamaz.").format(
            k=kartlar[kaynak[0]]["ad"], h=kartlar[hid]["ad"], ko=self._kart_ozeti(kartlar[kaynak[0]]),
            ho=self._kart_ozeti(kartlar[hid]), t=len(plan["taslak"]), n=len(plan["kilitli"]))
        onaylanan = frozenset(self.db.anahtar("itp", n)[0]       # sorulardan ÖNCE (indeks kayabilir)
                              for n in plan["taslak"] + plan["kilitli"])
        gerekce = ""
        if plan["kilitli"]:     # C-O2: kilitli kayıt içeren kartı yalnız Yönetici gerekçeyle birleştirir
            if self.rol is not None and self.rol != kimlik.YONETICI:
                self._mesaj("hata", _("Birleştirilemedi"), _(
                    "Onaylı kayıt içeren kartı yalnız Yönetici birleştirebilir ({n} onaylı / revize "
                    "ITP kaydı bağlı).").format(n=len(plan["kilitli"])))
                return
            gerekce = self._girdi(_("Müşteri birleştir"), _(
                "«{k}» kartına bağlı {n} onaylı / revize ITP kaydı var. Birleştirme gerekçesi "
                "(güvenlik kaydına yazılır):").format(k=kartlar[kaynak[0]]["ad"],
                                                      n=len(plan["kilitli"])), "")
            if gerekce is None:
                return
        if not self._mesaj("soru", _("Müşteri birleştir"), metin):
            return
        self._yaz(_("Birleştirilemedi"),
                  lambda: self.db.musteri_birlestir(kaynak, hedef, onaylanan_itp=onaylanan,
                                                    gerekce=gerekce))

