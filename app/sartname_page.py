# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Şartname düzenleyici (Plan 5b-2a): üst bilgiler + madde tablosu; madde ve grup pencereleri.

Kurallar app/itp/sartname.py'de (Qt'siz); burada yalnız girdi ve gösterim vardır. Madde metinleri
veridir ({tr, en}): tablo etkin dilde gösterir (EN boşsa TR), pencerede ikisi de düzenlenir.
Kilitli kayıt salt okunur; Yönetici «Gerekçeyle düzelt» ile düzenlemeyi açar, Kaydet gerekçe
ister (B6). Pencereler (madde, grup, girdi, klasör seçimi) testler için enjekte edilebilir.
"""
import copy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QGridLayout,
                             QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit,
                             QPushButton, QStackedWidget, QTableWidget, QTableWidgetItem,
                             QVBoxLayout, QWidget)

from . import dil, kimlik, theme
from .itp import sartname as S
from .itp.kontrol import KONTROLLER, kontrol_adi, sablonlari
from .itp import kriter_katalog as KK
from .itp import sayisal_arayuz as SA
from .itp.kriter_katalog import SAYISAL_KRITERLER
from .itp_page import SABLON_SECENEKLERI, _varsayilan_mesaj
from .sayi_yazim import sayi_yaz
from .search_utils import tr_fold
from .widgets import page_header
from .dil import N_, _

ALANLAR = (("kurum", N_("Kurum")), ("ad", N_("Şartname adı")), ("no", N_("No")),
           ("rev", N_("Rev")), ("yayim_tarihi", N_("Yayım tarihi")),
           ("kaynak_klasor", N_("Kaynak klasör")), ("not", N_("Not")))
TURLER = (("genel", N_("Genel")), ("ozel", N_("Özel teknik")))
TUR_ADLARI = {"sayisal": N_("Sayısal"), "metin": N_("Metin"), "ek_satir": N_("Ek satır"),
              "uygulanmaz": N_("Uygulanmaz")}
ETKI_ADLARI = {"ek": N_("Ek şart (standart metnin arkasına)"),
               "yerine": N_("Yerine geçer (standart kabulün yerine)")}
SUTUN_ADLARI = {"karakteristik": N_("Karakteristik"), "kabul": N_("Kabul kriteri"),
                "frekans": N_("Frekans"), "kayit": N_("Kayıt"), "denetim": N_("Denetim")}
SATIR_ADLARI = dict(SUTUN_ADLARI, aktivite=N_("Aktivite"), sorumlu=N_("Sorumlu"))
# sayısal kriterlerin adları: tek kaynak app/itp/kriter_katalog.py (Plan 5c-4a)
KRITER_ADLARI = {ad: k["ad"] for ad, k in SAYISAL_KRITERLER.items()}
SABLON_ADLARI = {kod: ad for ad, kod in SABLON_SECENEKLERI}
TABLO_SUTUNLARI = (N_("Tür"), N_("Kontrol"), N_("Sütun / Kriter"), N_("Değer / Metin"),
                   N_("Grup"), N_("Kaynak"))
# V-KP-21: eski alışkanlıkla yüzde yazılan çarpan ("75" → 75 kat) bu değerden itibaren onay ister
# (eşik varsayımdır; üst sınır yok, kullanıcı onaylarsa kaydedilir)
CARPAN_UYARI_SINIRI = 10
# MaddeDialog'un türe göre yazdığı alanlar; kayıttaki öteki alanlar (kod partisi E1'in kesin /
# tavan / yalniz_tam_kalinlik'i, bilinmeyen alanlar) tür değişmedikçe olduğu gibi korunur
_PENCERE_ALANLARI = {
    "sayisal": {"kriter", "alt", "ust", "birim", "cap_aralik", "et_aralik", "eksi", "arti",
                "carpan", "bos_uc", "cap_dahil", "et_dahil", "kalite", "metin"},
    "metin": {"sutun", "metin"},
    "ek_satir": {"satir", "yeni_bolum", "etki"},
    "uygulanmaz": {"gerekce"},
}
_ORTAK_ALANLAR = {"id", "kontrol", "grup", "kaynak", "tur"}
# O-3: pencerede düzenlenmeyen E1 alanları; birim / çarpan / kriter değişince geçersizleşirse Tamam'da sorulur
_GIZLI_ALAN_ADLARI = {"tavan": N_("tavan («en çok … mm»)"), "kesin": N_("kesin sınır (> / <)"),
                      "yalniz_tam_kalinlik": N_("yalnız tam kalınlık")}


def metin_goster(x):
    """{tr, en} → etkin dilde (EN boşsa TR)."""
    if not isinstance(x, dict):
        return ""
    return (x.get("en") or x.get("tr", "")) if dil.etkin() == "en" else x.get("tr", "")


def _sayi_metni(x):
    """Gösterim = kayıt değeri, 15 anlamlı basamak (format "g" 6 basamağa yuvarlıyordu); yazım
    arayüz diline göre (V-5c4c-2: TR virgül, EN nokta; kayıt değişmez)."""
    return "" if x is None else sayi_yaz(x, dil.etkin())


def _grup_adi(grup, gruplar):
    if not grup:
        return _("Zorunlu")
    for g in gruplar:
        if g["id"] == grup:
            return metin_goster(g["ad"]) or grup
    return grup


def _aralik_ozeti(sembol, aralik, dahil):
    """"Ø 508–1422", "t > 5, ≤ 15" (açık uç ve hariç uç yazılır; spec §4.1)."""
    if not aralik:
        return ""
    a, b = (_sayi_metni(x) for x in aralik)
    ad, ud = dahil or (True, True)
    if a and b and ad and ud:
        return f"{sembol} {a}–{b}"
    parcalar = ([f"{'≥' if ad else '>'} {a}"] if a else []) + ([f"{'≤' if ud else '<'} {b}"] if b else [])
    return f"{sembol} {', '.join(parcalar)}"


def _sayisal_deger_ozeti(m):
    """Sayısal maddenin değer hücresi: "−0,04 mm / std. artı · t ≤ 8,7" (tolerans), "0,5 × std."
    (çarpan: pencerede girildiği gibi oran), "≥ 3 bar" (eski alt / üst biçimi korunur). Gösterim =
    kayıt (15 anlamlı basamak), arayüz dilinin sayı yazımıyla."""
    birim = m.get("birim", "")
    eksi, arti, carpan = m.get("eksi"), m.get("arti"), m.get("carpan")
    if carpan is not None:
        deger = f"{_sayi_metni(carpan)} × std."
    elif eksi is not None or arti is not None:
        bos = _("sınırsız") if m.get("bos_uc") == "sinirsiz" else _("std.")
        sol = f"−{_sayi_metni(eksi)} {birim}" if eksi is not None else f"{bos} {_('eksi')}"
        sag = f"+{_sayi_metni(arti)} {birim}" if arti is not None else f"{bos} {_('artı')}"
        deger = f"{sol} / {sag}"
    else:
        alt, ust = _sayi_metni(m.get("alt")), _sayi_metni(m.get("ust"))
        deger = (f"{alt} – {ust}" if alt and ust else f"≥ {alt}" if alt
                 else f"≤ {ust}" if ust else "")
        deger = f"{deger} {birim}".strip()
    ek = [_aralik_ozeti("Ø", m.get("cap_aralik"), m.get("cap_dahil")),
          _aralik_ozeti("t", m.get("et_aralik"), m.get("et_dahil")),
          ", ".join(m.get("kalite") or [])]
    return " · ".join([deger] + [x for x in ek if x])


def madde_ozeti(m, gruplar):
    """Tablo satırı: tür, kontrol, sütun / kriter, değer / metin, grup, kaynak."""
    tur = m.get("tur")
    if tur == "sayisal":
        sk = _(KRITER_ADLARI.get(m["kriter"], m["kriter"]))
        deger = _sayisal_deger_ozeti(m)
    elif tur == "metin":
        sk, deger = _(SUTUN_ADLARI.get(m["sutun"], m["sutun"])), metin_goster(m["metin"])
    elif tur == "ek_satir":
        sk, deger = (metin_goster(m["satir"].get("karakteristik")),
                     metin_goster(m["satir"].get("kabul")))
        if m.get("etki") == "yerine" and not m.get("yeni_bolum"):   # yeni bölümde etki yok
            sk = f"{sk} {_('[yerine geçer]')}"
    else:
        sk, deger = "", metin_goster(m.get("gerekce"))
    return (_(TUR_ADLARI.get(tur, str(tur))), kontrol_adi(m["kontrol"]), sk, deger,
            _grup_adi(m["grup"], gruplar), m["kaynak"])


def madde_ipucu(m, deger):
    """Değer hücresinin ipucu: tam metin; ek satırda dolu tüm alanlar (tabloda kesilir)."""
    if m.get("tur") == "sayisal":      # tam ifade: tür, değer + aralık / kalite, standart değer örneği
        kriter = m.get("kriter")
        if kriter not in SAYISAL_KRITERLER:
            return deger
        return "\n".join([_(SA.TUR_ADI[SAYISAL_KRITERLER[kriter]["tur"]]), deger,
                          SA.standart_ornegi(kriter, dil.etkin())])
    if m.get("tur") != "ek_satir":
        return deger
    return "\n".join(f"{_(SATIR_ADLARI[a])}: {metin_goster(m['satir'].get(a))}"
                     for a in S.SATIR_ALANLARI if metin_goster(m["satir"].get(a)))


def _yuzde_metni(carpan):
    """Çarpanın yüzde sayısı arayüz dilinde (0,75 → "75"); % işareti çeviri metnindedir (TR "%75",
    EN "75%"; V-KP-21)."""
    return _sayi_metni(round(carpan * 100, 10))


def _hata_etiketi():
    lbl = QLabel()
    lbl.setWordWrap(True)
    lbl.setStyleSheet(f"color: {theme.t('danger_text')};")
    return lbl


def _tamam_vazgec(dialog):
    sat = QHBoxLayout(); sat.addStretch()
    tamam = QPushButton(_("Tamam")); tamam.setObjectName("btn_primary")
    vazgec = QPushButton(_("Vazgeç")); vazgec.setObjectName("btn_ghost")
    tamam.clicked.connect(dialog._tamam); vazgec.clicked.connect(dialog.reject)
    sat.addWidget(vazgec); sat.addWidget(tamam)
    return sat


def _panel():
    """Madde penceresinin türe göre alan paneli: pencere zemininde (tema QWidget zemini değil)."""
    w = QWidget(); w.setObjectName("madde_paneli")
    return w


def _tr_en(tr, en):
    return {"tr": tr.text().strip(), "en": en.text().strip()}


# ── madde penceresi ──────────────────────────────────────────────────
class MaddeDialog(QDialog):
    """Önce tür, sonra kontrol (bulunduğu şablonlarla), türe göre alanlar. Geçersiz madde
    pencerede hata olarak gösterilir, pencere kapanmaz."""

    def __init__(self, madde=None, gruplar=(), parent=None, yeni_id="m1", katalog=True):
        """katalog=False: kilitli kaydın gerekçeyle düzeltmesi — yalnız yapı denetimi (§2.5;
        eski sayısal madde yazım düzeltmesi için kaydedilebilsin; doğrulama ORTA-B)."""
        super().__init__(parent)
        self._katalog = katalog
        # Evet/Hayır sorusu (büyük çarpan onayı, V-KP-21); testler değiştirir
        self.soru = lambda baslik, metin: _varsayilan_mesaj(self, "soru", baslik, metin)
        self.setWindowTitle(_("Madde düzenle") if madde else _("Madde ekle"))
        self.setMinimumWidth(640)
        self._id = madde["id"] if madde else yeni_id
        # (tür, {alan: değer}): pencerede düzenlenmeyen kayıt alanları; aynı türde geri yazılır
        self._korunan = (None, {})
        self._grup_idleri = [g["id"] for g in gruplar]
        self.sonuc = None
        self._eski_kriter = None
        L = QVBoxLayout(self)
        form = QFormLayout()
        self.cmb_tur = QComboBox()
        for t in S.MADDE_TURLERI:
            self.cmb_tur.addItem(_(TUR_ADLARI[t]), t)
        self.cmb_kontrol = QComboBox()
        for k in KONTROLLER:
            self.cmb_kontrol.addItem(kontrol_adi(k), k)
        self.lbl_sablon = QLabel(); self.lbl_sablon.setWordWrap(True)
        self.cmb_grup = QComboBox()
        self.cmb_grup.addItem(_("Zorunlu"), "")
        for g in gruplar:
            self.cmb_grup.addItem(metin_goster(g["ad"]) or g["id"], g["id"])
        self.ed_kaynak = QLineEdit()
        self.ed_kaynak.setPlaceholderText(_("Şartname madde no (örn. 7.2.4)"))
        form.addRow(_("Madde türü"), self.cmb_tur)
        form.addRow(_("Kontrol"), self.cmb_kontrol)
        form.addRow("", self.lbl_sablon)
        form.addRow(_("Grup"), self.cmb_grup)
        form.addRow(_("Kaynak"), self.ed_kaynak)
        L.addLayout(form)
        self.paneller = QStackedWidget(); self.paneller.setObjectName("madde_paneli")
        for kur in (self._sayisal_paneli, self._metin_paneli, self._ek_satir_paneli,
                    self._uygulanmaz_paneli):
            self.paneller.addWidget(kur())
        L.addWidget(self.paneller)
        self.lbl_hata = _hata_etiketi()
        L.addWidget(self.lbl_hata)
        L.addLayout(_tamam_vazgec(self))
        self.cmb_tur.currentIndexChanged.connect(self._tur_degisti)
        self.cmb_kontrol.currentIndexChanged.connect(self._kontrol_degisti)
        self._kontrol_degisti()
        if madde:
            self._doldur(madde)
        self._tur_degisti()

    # ── paneller ──
    def _sayisal_paneli(self):
        w = _panel(); f = QFormLayout(w); f.setContentsMargins(0, 0, 0, 0)
        self._yuklenen = None          # (kriter, birim): kayıttaki eski birim «(eski)» sunulur
        self.cmb_kriter = QComboBox()
        self.lbl_kriter_yok = QLabel(_("Bu kontrolün sayısal kriteri yok; sayısal madde girilemez."))
        self.lbl_kriter_yok.setWordWrap(True)
        self.lbl_kriter_turu = QLabel(); self.lbl_kriter_turu.setWordWrap(True)
        self.lbl_standart = QLabel(); self.lbl_standart.setWordWrap(True)
        self.lbl_standart.setStyleSheet(f"color: {theme.t('text_muted')};")
        self.chk_carpan = QCheckBox(_("Standart değerin katı (çarpan) olarak gir"))
        self.ed_carpan = QLineEdit(); self.ed_carpan.setPlaceholderText(_("oran (örn. 0,75)"))
        self.ed_eksi, self.ed_arti = QLineEdit(), QLineEdit()
        self.ed_alt, self.ed_ust = QLineEdit(), QLineEdit()
        for ed in (self.ed_eksi, self.ed_arti, self.ed_alt, self.ed_ust):
            ed.setPlaceholderText(_("boş: «Boş uç» seçimine göre"))
        self.cmb_birim = QComboBox()
        self.cmb_bos_uc = QComboBox()
        self.cmb_bos_uc.addItem(_("Standart kalır"), "standart")
        self.cmb_bos_uc.addItem(_("Sınırsız"), "sinirsiz")
        self.ed_cap_min, self.ed_cap_max = QLineEdit(), QLineEdit()
        self.ed_et_min, self.ed_et_max = QLineEdit(), QLineEdit()
        self.chk_cap_alt_dahil, self.chk_cap_ust_dahil = QCheckBox(_("dahil")), QCheckBox(_("dahil"))
        self.chk_et_alt_dahil, self.chk_et_ust_dahil = QCheckBox(_("dahil")), QCheckBox(_("dahil"))
        self.ed_kalite = QLineEdit()
        self.ed_kalite.setPlaceholderText(_("virgülle ayırın (örn. X60M, X70M); boş = tüm kaliteler"))
        self.ed_aciklama_tr, self.ed_aciklama_en = QLineEdit(), QLineEdit()
        self.lbl_okunan = QLabel(); self.lbl_okunan.setWordWrap(True)
        f.addRow(_("Kriter"), self.cmb_kriter)
        f.addRow("", self.lbl_kriter_yok)
        f.addRow("", self.lbl_kriter_turu)
        f.addRow("", self.lbl_standart)
        f.addRow("", self.chk_carpan)
        f.addRow(_("Çarpan (standart değerin katı)"), self.ed_carpan)
        f.addRow(_("Eksi tolerans (işaretsiz)"), self.ed_eksi)
        f.addRow(_("Artı tolerans (işaretsiz)"), self.ed_arti)
        f.addRow(_("Alt sınır"), self.ed_alt)
        f.addRow(_("Üst sınır"), self.ed_ust)
        f.addRow(_("Birim"), self.cmb_birim)
        f.addRow(_("Boş uç"), self.cmb_bos_uc)
        f.addRow("", self.lbl_okunan)
        for etiket, en_az, en_cok, d1, d2 in (
                (_("Çap aralığı (mm, isteğe bağlı)"), self.ed_cap_min, self.ed_cap_max,
                 self.chk_cap_alt_dahil, self.chk_cap_ust_dahil),
                (_("Et aralığı (mm, isteğe bağlı)"), self.ed_et_min, self.ed_et_max,
                 self.chk_et_alt_dahil, self.chk_et_ust_dahil)):
            en_az.setPlaceholderText(_("en az (boş = açık uç)"))
            en_cok.setPlaceholderText(_("en çok (boş = açık uç)"))
            d1.setChecked(True); d2.setChecked(True)
            sat = QHBoxLayout()
            for x in (en_az, d1, en_cok, d2):
                sat.addWidget(x)
            f.addRow(etiket, sat)
        f.addRow(_("Kalite (isteğe bağlı)"), self.ed_kalite)
        f.addRow(_("Açıklama (TR, isteğe bağlı)"), self.ed_aciklama_tr)
        f.addRow(_("Açıklama (EN, isteğe bağlı)"), self.ed_aciklama_en)
        self.cmb_kriter.currentIndexChanged.connect(self._kriter_degisti)
        self.chk_carpan.toggled.connect(self._alan_durumu)
        for ed in (self.ed_carpan, self.ed_eksi, self.ed_arti, self.ed_alt, self.ed_ust,
                   self.ed_cap_min, self.ed_cap_max, self.ed_et_min, self.ed_et_max):
            ed.textChanged.connect(self._okunan_guncelle)
        for ed, chk in ((self.ed_cap_min, self.chk_cap_alt_dahil),
                        (self.ed_cap_max, self.chk_cap_ust_dahil),
                        (self.ed_et_min, self.chk_et_alt_dahil),
                        (self.ed_et_max, self.chk_et_ust_dahil)):
            ed.textChanged.connect(lambda __, ed=ed, chk=chk: chk.setEnabled(bool(ed.text().strip())))
            chk.setEnabled(False)       # uç boşken «dahil» anlamsız
        return w

    def _metin_paneli(self):
        w = _panel(); f = QFormLayout(w); f.setContentsMargins(0, 0, 0, 0)
        self.cmb_sutun = QComboBox()
        for s in S.SUTUNLAR:
            self.cmb_sutun.addItem(_(SUTUN_ADLARI[s]), s)
        self.ed_metin_tr, self.ed_metin_en = QLineEdit(), QLineEdit()
        f.addRow(_("Değişen sütun"), self.cmb_sutun)
        f.addRow(_("Metin (TR)"), self.ed_metin_tr)
        f.addRow(_("Metin (EN)"), self.ed_metin_en)
        return w

    def _ek_satir_paneli(self):
        w = _panel(); g = QGridLayout(w); g.setContentsMargins(0, 0, 0, 0)
        g.addWidget(QLabel(_("TR")), 0, 1); g.addWidget(QLabel(_("EN")), 0, 2)
        self.ek = {}
        for r, (a, etiket) in enumerate([(a, SATIR_ADLARI[a]) for a in S.SATIR_ALANLARI]
                                        + [("yeni_bolum", N_("Yeni bölüm (isteğe bağlı)"))],
                                        start=1):
            g.addWidget(QLabel(_(etiket)), r, 0)
            self.ek[a] = (QLineEdit(), QLineEdit())
            g.addWidget(self.ek[a][0], r, 1); g.addWidget(self.ek[a][1], r, 2)
        self.cmb_etki = QComboBox()
        for e in S.ETKILER:
            self.cmb_etki.addItem(_(ETKI_ADLARI[e]), e)
        g.addWidget(QLabel(_("Etki")), r + 1, 0)
        g.addWidget(self.cmb_etki, r + 1, 1, 1, 2)
        for ed in self.ek["yeni_bolum"]:       # yeni bölümlü maddede etki yok sayılır (spec 1.2)
            ed.textChanged.connect(self._etki_durumu)
        return w

    def _etki_durumu(self, *__):
        self.cmb_etki.setEnabled(not any(ed.text().strip() for ed in self.ek["yeni_bolum"]))

    def _uygulanmaz_paneli(self):
        w = _panel(); f = QFormLayout(w); f.setContentsMargins(0, 0, 0, 0)
        self.ed_gerekce_tr, self.ed_gerekce_en = QLineEdit(), QLineEdit()
        f.addRow(_("Gerekçe (TR)"), self.ed_gerekce_tr)
        f.addRow(_("Gerekçe (EN)"), self.ed_gerekce_en)
        return w

    # ── davranış ──
    def _tur_degisti(self, *__):
        self.paneller.setCurrentIndex(S.MADDE_TURLERI.index(self.cmb_tur.currentData()))

    def _kontrol_degisti(self, *__):
        k = self.cmb_kontrol.currentData()
        secili = self.cmb_kriter.currentData()
        self.cmb_kriter.clear()
        if k not in KONTROLLER:   # kayıttaki anahtar listeden kalkmışsa çökmesin
            self.cmb_kriter.setEnabled(False)
            self.lbl_kriter_yok.setVisible(True)
            self.lbl_sablon.setText(_("Kayıttaki kontrol listede yok; listeden bir kontrol seçin."))
            return
        for kr in KONTROLLER[k]["kriterler"]:
            self.cmb_kriter.addItem(_(KRITER_ADLARI.get(kr, kr)), kr)
        if (i := self.cmb_kriter.findData(secili)) >= 0:
            self.cmb_kriter.setCurrentIndex(i)
        self._eski_kriteri_ekle(k)
        self.cmb_kriter.setEnabled(self.cmb_kriter.count() > 0)
        self.lbl_kriter_yok.setVisible(self.cmb_kriter.count() == 0)
        s = sablonlari(k)
        self.lbl_sablon.setText(
            _("Bulunduğu şablonlar: {d}").format(d=", ".join(_(SABLON_ADLARI[x]) for x in s)) if s
            else _("Bu kontrolün henüz şablonu yok; madde kaydedilir, şablon gelince uygulanır."))

    def _eski_kriteri_ekle(self, kontrol):
        """Kayıttaki eski kriter adı (örn. `charpy`) listede olmadığından kutu boş kalırdı: eski adı
        «(eski)» etiketiyle ekle ve seçili tut. Yeni maddede seçilmez; Tamam'da katalog denetimi
        anlaşılır hata verir (V-5c4-9)."""
        eski = self._eski_kriter
        if (eski and self.cmb_kriter.findData(eski) < 0 and eski in SAYISAL_KRITERLER
                and SAYISAL_KRITERLER[eski]["kontrol"] == kontrol):
            self.cmb_kriter.addItem(_("{ad} (eski)").format(ad=_(KRITER_ADLARI[eski])), eski)
            self.cmb_kriter.setCurrentIndex(self.cmb_kriter.findData(eski))
            self.cmb_kriter.setEnabled(True)
            self.lbl_kriter_yok.setVisible(False)

    def _kriter_degisti(self, *__):
        """Kriter seçilince: tür açıklaması, standart değer örneği, izinli birim listesi, türe uygun
        alanlar (spec §4.1)."""
        kriter = self.cmb_kriter.currentData()
        tanim = SAYISAL_KRITERLER.get(kriter)
        onceki = self.cmb_birim.currentData()
        self.cmb_birim.clear()
        if tanim is None:
            self.lbl_kriter_turu.clear(); self.lbl_standart.clear()
            self.chk_carpan.setEnabled(False)
            self._alan_durumu()
            return
        self.lbl_kriter_turu.setText(_(SA.TUR_ADI[tanim["tur"]]))
        self.lbl_standart.setText(_("Standart değer örneği: {d}").format(
            d=SA.standart_ornegi(kriter, dil.etkin())))
        for b in tanim["birimler"]:
            self.cmb_birim.addItem(b, b)
        if (self._yuklenen and self._yuklenen[0] == kriter
                and self.cmb_birim.findData(self._yuklenen[1]) < 0):
            self.cmb_birim.addItem(_("{b} (eski)").format(b=self._yuklenen[1]), self._yuklenen[1])
        if (i := self.cmb_birim.findData(onceki)) >= 0:
            self.cmb_birim.setCurrentIndex(i)
        self.chk_carpan.setEnabled(tanim["yol"] is not None)   # standart değeri olmayanın katı olmaz
        if tanim["yol"] is None:
            self.chk_carpan.setChecked(False)
        self._alan_durumu()

    def _alan_durumu(self, *__, koru=False):
        """Yalnız türe uygun değer alanları etkin; kapananın metni silinir (eski değer sızmasın).
        koru=True (kayıt yüklenirken): kapalı alanda dolu eski değer varsa açık kalır, görünür."""
        kriter = self.cmb_kriter.currentData()
        carpan = self.chk_carpan.isChecked()
        tanim = SAYISAL_KRITERLER.get(kriter)
        izinli = set(SA.deger_alanlari(kriter)) if tanim is not None and not carpan else set()
        for ad, ed in (("eksi", self.ed_eksi), ("arti", self.ed_arti), ("alt", self.ed_alt),
                       ("ust", self.ed_ust)):
            acik = ad in izinli or (koru and not carpan and bool(ed.text().strip()))
            ed.setEnabled(acik)
            if not acik:
                ed.clear()
        self.ed_carpan.setEnabled(carpan)
        if not carpan:
            self.ed_carpan.clear()
        self.cmb_birim.setEnabled(not carpan and self.cmb_birim.count() > 0)
        bos_uc_turu = (tanim is not None and tanim["tur"] in (KK.TOLERANS, KK.ARALIK)
                       and not carpan)
        self.cmb_bos_uc.setEnabled(
            bos_uc_turu or (koru and self.cmb_bos_uc.currentData() != "standart"))
        if not self.cmb_bos_uc.isEnabled():
            self.cmb_bos_uc.setCurrentIndex(0)
        self._okunan_guncelle()

    def _okunan_guncelle(self, *__):
        """Yazılan sayıların okunan hâli (§3.6): "Eksi tolerans = 0,04 mm"; belirsiz / geçersiz
        yazım hata olarak gösterilir (kaydetmeyi ise madde() reddeder)."""
        birim = self.cmb_birim.currentData() or ""
        parcalar = []
        try:
            for etiket, ed, b in ((_("Çarpan"), self.ed_carpan, ""),
                                  (_("Eksi tolerans"), self.ed_eksi, birim),
                                  (_("Artı tolerans"), self.ed_arti, birim),
                                  (_("Alt sınır"), self.ed_alt, birim),
                                  (_("Üst sınır"), self.ed_ust, birim),
                                  (_("Çap"), self.ed_cap_min, "mm"), (_("Çap"), self.ed_cap_max, "mm"),
                                  (_("Et"), self.ed_et_min, "mm"), (_("Et"), self.ed_et_max, "mm")):
                if ed.text().strip():
                    x = self._sayi(ed, etiket)
                    try:
                        g = SA.okunan_goster(x, dil.etkin())   # 1e22: hata, istisna değil
                    except S.SartnameHatasi as e:
                        raise S.SartnameHatasi(f"{etiket}: {e}") from None
                    metin = f"{etiket} = {g} {b}".strip()
                    if ed is self.ed_carpan:      # V-KP-21: oranın yüzde karşılığı da görünsün
                        metin += " " + _("(standart değer × %{y})").format(y=_yuzde_metni(x))
                    parcalar.append(metin)
            self.lbl_okunan.setStyleSheet("")
            self.lbl_okunan.setText(" · ".join(parcalar))
        except S.SartnameHatasi as e:
            self.lbl_okunan.setStyleSheet(f"color: {theme.t('danger_text')};")
            self.lbl_okunan.setText(str(e))

    def _doldur(self, m):
        duzenlenen = _ORTAK_ALANLAR | _PENCERE_ALANLARI.get(m["tur"], set())
        self._korunan = (m["tur"], {a: v for a, v in m.items() if a not in duzenlenen})
        self.cmb_tur.setCurrentIndex(self.cmb_tur.findData(m["tur"]))
        self._eski_kriter = m.get("kriter") if m["tur"] == "sayisal" else None
        if m["tur"] == "sayisal":
            self._yuklenen = (m.get("kriter"), m.get("birim", ""))
        self.cmb_kontrol.setCurrentIndex(self.cmb_kontrol.findData(m["kontrol"]))
        self._eski_kriteri_ekle(m["kontrol"])      # kontrol zaten seçiliyse sinyal gelmez
        self.cmb_grup.setCurrentIndex(max(0, self.cmb_grup.findData(m["grup"])))
        self.ed_kaynak.setText(m["kaynak"])
        if m["tur"] == "sayisal":
            self.cmb_kriter.setCurrentIndex(self.cmb_kriter.findData(m["kriter"]))
            self._kriter_degisti()
            if (i := self.cmb_birim.findData(m.get("birim", ""))) >= 0:
                self.cmb_birim.setCurrentIndex(i)
            if m.get("carpan") is not None:
                self.chk_carpan.setChecked(True)
                self._yaz(self.ed_carpan, m["carpan"])
            for a, ed in (("eksi", self.ed_eksi), ("arti", self.ed_arti), ("alt", self.ed_alt),
                          ("ust", self.ed_ust)):
                self._yaz(ed, m.get(a))
            self.cmb_bos_uc.setCurrentIndex(
                max(0, self.cmb_bos_uc.findData(m.get("bos_uc", "standart"))))
            for ad, en_az, en_cok, d1, d2 in (
                    ("cap", self.ed_cap_min, self.ed_cap_max, self.chk_cap_alt_dahil,
                     self.chk_cap_ust_dahil),
                    ("et", self.ed_et_min, self.ed_et_max, self.chk_et_alt_dahil,
                     self.chk_et_ust_dahil)):
                if m.get(f"{ad}_aralik"):
                    self._yaz(en_az, m[f"{ad}_aralik"][0]); self._yaz(en_cok, m[f"{ad}_aralik"][1])
                    d1.setChecked((m.get(f"{ad}_dahil") or [True, True])[0])
                    d2.setChecked((m.get(f"{ad}_dahil") or [True, True])[1])
            self.ed_kalite.setText(", ".join(m.get("kalite") or []))
            if m.get("metin"):
                self.ed_aciklama_tr.setText(m["metin"]["tr"])
                self.ed_aciklama_en.setText(m["metin"]["en"])
            self._alan_durumu(koru=True)
        elif m["tur"] == "metin":
            self.cmb_sutun.setCurrentIndex(self.cmb_sutun.findData(m["sutun"]))
            self.ed_metin_tr.setText(m["metin"]["tr"]); self.ed_metin_en.setText(m["metin"]["en"])
        elif m["tur"] == "ek_satir":
            for a in S.SATIR_ALANLARI:
                self.ek[a][0].setText(m["satir"][a]["tr"]); self.ek[a][1].setText(m["satir"][a]["en"])
            if m.get("yeni_bolum"):
                self.ek["yeni_bolum"][0].setText(m["yeni_bolum"]["tr"])
                self.ek["yeni_bolum"][1].setText(m["yeni_bolum"]["en"])
            self.cmb_etki.setCurrentIndex(max(0, self.cmb_etki.findData(m.get("etki", "ek"))))
        else:
            self.ed_gerekce_tr.setText(m["gerekce"]["tr"]); self.ed_gerekce_en.setText(m["gerekce"]["en"])

    @staticmethod
    def _yaz(ed, x):
        """Kayıttaki sayıyı alana arayüz dilinde yazar (15 anlamlı basamak; TR "1234,5", binliksiz;
        yazım sayi_oku ile aynı değere döner). Metin değişmediği sürece kayıttaki değer okunur."""
        metin = _sayi_metni(x)
        ed.setProperty("yuklenen_metin", metin)
        ed.setProperty("yuklenen_deger", x)
        ed.setText(metin)

    @staticmethod
    def _sayi(ed, ad):
        """Alandaki sayı (V-5c4-25 / V-KP-1): arayüz dilinin kuralı (app/sayi_yazim.py; TR virgül
        ondalık, nokta binlik; EN tersi), bozuk gruplama hata; kayıttan yüklenip değişmemiş metin
        kayıttaki değerdir."""
        t = ed.text().strip()
        if not t:
            return None
        if ed.property("yuklenen_metin") == t:
            return ed.property("yuklenen_deger")
        try:
            return S.sayi_oku(t)
        except S.SartnameHatasi as e:
            raise S.SartnameHatasi(f"{ad}: {e}") from None

    def _aralik(self, en_az, en_cok, chk_alt, chk_ust, ad):
        """(aralık | None, dahil | None): bir uç boş = açık uç (V-5c4-5); iki uç da doluysa ve
        ikisi de dahilse dahil bayrağı yazılmaz (varsayılan)."""
        a, b = self._sayi(en_az, ad), self._sayi(en_cok, ad)
        if a is None and b is None:
            return None, None
        dahil = [chk_alt.isChecked() if a is not None else True,
                 chk_ust.isChecked() if b is not None else True]
        return [a, b], (None if dahil == [True, True] else dahil)

    def madde(self, katalog=False, birak=()):
        """Penceredeki madde (tam doğrulanmış); geçersizse SartnameHatasi. katalog=True: sayısal
        maddede yürürlüğe alma denetimi (birim, tür–alan uyumu, eski ad) girişte de uygulanır."""
        tur = self.cmb_tur.currentData()
        m = {"id": self._id, "kontrol": self.cmb_kontrol.currentData(),
             "grup": self.cmb_grup.currentData(), "kaynak": self.ed_kaynak.text().strip(),
             "tur": tur}
        if tur == "sayisal":
            cap, cap_d = self._aralik(self.ed_cap_min, self.ed_cap_max, self.chk_cap_alt_dahil,
                                      self.chk_cap_ust_dahil, _("Çap aralığı"))
            et, et_d = self._aralik(self.ed_et_min, self.ed_et_max, self.chk_et_alt_dahil,
                                    self.chk_et_ust_dahil, _("Et aralığı"))
            m.update(kriter=self.cmb_kriter.currentData(),
                     alt=self._sayi(self.ed_alt, _("Alt sınır")),
                     ust=self._sayi(self.ed_ust, _("Üst sınır")),
                     birim=self._birim(), cap_aralik=cap, et_aralik=et)
            for a, ed, ad in (("eksi", self.ed_eksi, _("Eksi tolerans")),
                              ("arti", self.ed_arti, _("Artı tolerans"))):
                if (v := self._sayi(ed, ad)) is not None:
                    m[a] = v
            if self.chk_carpan.isChecked():
                carpan = self._sayi(self.ed_carpan, _("Çarpan"))
                if carpan is None:
                    raise S.SartnameHatasi(_("Çarpan için standart değerin katını (oran) girin."))
                m["carpan"] = carpan
            if self.cmb_bos_uc.isEnabled() and self.cmb_bos_uc.currentData() != "standart":
                m["bos_uc"] = self.cmb_bos_uc.currentData()
            for a, d in (("cap_dahil", cap_d), ("et_dahil", et_d)):
                if d is not None:
                    m[a] = d
            kalite = [q.strip() for q in self.ed_kalite.text().split(",") if q.strip()]
            if kalite:
                m["kalite"] = kalite
            aciklama = _tr_en(self.ed_aciklama_tr, self.ed_aciklama_en)
            if aciklama["tr"] or aciklama["en"]:
                m["metin"] = aciklama
        elif tur == "metin":
            m.update(sutun=self.cmb_sutun.currentData(),
                     metin=_tr_en(self.ed_metin_tr, self.ed_metin_en))
        elif tur == "ek_satir":
            yb = _tr_en(*self.ek["yeni_bolum"])
            m.update(satir={a: _tr_en(*self.ek[a]) for a in S.SATIR_ALANLARI},
                     yeni_bolum=yb if yb["tr"] or yb["en"] else None,
                     etki=self.cmb_etki.currentData())
        else:
            m.update(gerekce=_tr_en(self.ed_gerekce_tr, self.ed_gerekce_en))
        if self._korunan[0] == tur:
            m.update({a: v for a, v in self._korunan[1].items() if a not in birak})
        S.madde_dogrula(m, self._grup_idleri, tam=True, katalog=katalog)
        return m

    def _birim(self):
        """Seçilen birim; çarpanlı maddede boş (V-5c4-27). Eski kayıttaki açık eşdeğer (mpa → MPa,
        mg/m2 → mg/m²) kanonik yazımına çevrilir; tanınmayan eski birim olduğu gibi kalır
        (katalog denetimi anlaşılır hata verir)."""
        if self.chk_carpan.isChecked():
            return ""
        yazilan = self.cmb_birim.currentData() or ""
        kriter = self.cmb_kriter.currentData()
        return (KK.birim_esle(kriter, yazilan) if kriter in SAYISAL_KRITERLER else None) or yazilan

    def _gizli_birakilarak(self):
        """O-3: geçersizleşen gizli E1 alanları bırakılınca madde geçerli oluyorsa (madde, bırakılanlar);
        yalnız gerçekten geçersiz olanlar bırakılır (her biri tek tek geri denenir). Olmuyorsa None."""
        if self._korunan[0] != self.cmb_tur.currentData():
            return None
        birak = [a for a in _GIZLI_ALAN_ADLARI if a in self._korunan[1]]
        try:
            m = self.madde(katalog=self._katalog, birak=birak)
        except S.SartnameHatasi:
            return None
        for a in list(birak):
            try:
                m = self.madde(katalog=self._katalog, birak=[b for b in birak if b != a])
                birak.remove(a)
            except S.SartnameHatasi:
                pass
        return (m, birak) if birak else None

    def _tamam(self):
        try:
            m = self.madde(katalog=self._katalog)
        except S.SartnameHatasi as e:
            self.lbl_hata.setText(str(e))
            birakilan = self._gizli_birakilarak()
            if birakilan is None or not self.soru(
                    _("Geçersiz kalan alan"),
                    _("{hata}\n\nPencerede görünmeyen şu alanlar yeni birim / çarpan / kriterle geçersiz: "
                      "{alanlar}.\nBu alanlar bırakılıp madde kaydedilsin mi?").format(
                        hata=e, alanlar=", ".join(_(_GIZLI_ALAN_ADLARI[a]) for a in birakilan[1]))):
                return                               # Hayır: pencere açık kalır
            m = birakilan[0]
        carpan = m.get("carpan")
        if carpan is not None and carpan >= CARPAN_UYARI_SINIRI and not self.soru(
                _("Büyük çarpan"),
                _("Çarpan {c}: değer standart değerin {c} katı olur (standart değer × %{y}).\n"
                  "Çarpan oran olarak yazılır; standart değerin yarısı için 0,5 yazın.\n\n"
                  "Bu çarpanla kaydedilsin mi?").format(c=_sayi_metni(carpan),
                                                        y=_yuzde_metni(carpan))):
            return                                   # Hayır: pencere açık kalır, düzeltilir
        self.sonuc = m
        self.accept()


# ── grup penceresi ───────────────────────────────────────────────────
class GrupDialog(QDialog):
    """İsteğe bağlı madde grupları (B2): ekle, adlandır (TR/EN), sil. Maddede kullanılan grup
    silinmez."""

    def __init__(self, gruplar, maddeler, parent=None):
        super().__init__(parent)
        self.setWindowTitle(_("Gruplar"))
        self.setMinimumWidth(520)
        self._kullanilan = {m.get("grup") for m in maddeler if m.get("grup")}
        self._idler = {g["id"] for g in gruplar}
        self.sonuc = None
        L = QVBoxLayout(self)
        L.addWidget(QLabel(_("İsteğe bağlı maddeler gruplanır; siparişte grup başına tek soru "
                             "sorulur. Zorunlu maddeler gruba girmez.")))
        self.tablo = QTableWidget(0, 2)
        self.tablo.setHorizontalHeaderLabels([_("Grup adı (TR)"), _("Grup adı (EN)")])
        self.tablo.verticalHeader().setVisible(False)
        self.tablo.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tablo.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        L.addWidget(self.tablo)
        sat = QHBoxLayout()
        b_ekle = QPushButton(_("+  Grup ekle")); b_ekle.setObjectName("btn_ghost")
        b_sil = QPushButton(_("Grubu sil")); b_sil.setObjectName("btn_ghost")
        b_ekle.clicked.connect(lambda: self.ekle())
        b_sil.clicked.connect(lambda: self.sil())
        sat.addWidget(b_ekle); sat.addWidget(b_sil); sat.addStretch()
        L.addLayout(sat)
        self.lbl_hata = _hata_etiketi()
        L.addWidget(self.lbl_hata)
        L.addLayout(_tamam_vazgec(self))
        for g in gruplar:
            self._satir(g["id"], g["ad"]["tr"], g["ad"]["en"])

    def _satir(self, gid, tr, en):
        r = self.tablo.rowCount()
        self.tablo.insertRow(r)
        it = QTableWidgetItem(tr); it.setData(Qt.ItemDataRole.UserRole, gid)
        self.tablo.setItem(r, 0, it)
        self.tablo.setItem(r, 1, QTableWidgetItem(en))

    def ekle(self, tr="", en=""):
        n = 1
        while f"g{n}" in self._idler:
            n += 1
        self._idler.add(f"g{n}")
        self._satir(f"g{n}", tr, en)
        self.tablo.setCurrentCell(self.tablo.rowCount() - 1, 0)

    def sil(self, r=None):
        r = self.tablo.currentRow() if r is None else r
        if r < 0:
            self.lbl_hata.setText(_("Önce tablodan bir grup seçin."))
            return False
        if self.tablo.item(r, 0).data(Qt.ItemDataRole.UserRole) in self._kullanilan:
            self.lbl_hata.setText(_("Bu grup maddelerde kullanılıyor; önce o maddelerin grubunu "
                                    "değiştirin."))
            return False
        self.tablo.removeRow(r)
        self.lbl_hata.setText("")
        return True

    def gruplar(self):
        out = []
        for r in range(self.tablo.rowCount()):
            tr, en = self.tablo.item(r, 0).text().strip(), self.tablo.item(r, 1).text().strip()
            if not tr:
                raise S.SartnameHatasi(_("Satır {d}: grup adı (TR) boş olamaz.").format(d=r + 1))
            out.append({"id": self.tablo.item(r, 0).data(Qt.ItemDataRole.UserRole),
                        "ad": {"tr": tr, "en": en}})
        return out

    def _tamam(self):
        try:
            self.sonuc = self.gruplar()
        except S.SartnameHatasi as e:
            self.lbl_hata.setText(str(e))
            return
        self.accept()


# ── düzenleyici ──────────────────────────────────────────────────────
class SartnamePage(QWidget):
    def __init__(self, mesaj=None, rol=None, on_kaydet=None, on_listeye_don=None,
                 on_duzelt=None, girdi=None, musteriler=None, on_musteri_ata=None):
        """musteriler(): müşteri kart id → kart (2026-12-07; verilmezse müşteri satırı gizli, kayıttaki
        musteri_id olduğu gibi kalır). on_musteri_ata(musteri_id): müşterisiz kaydın ailesine atama."""
        super().__init__()
        self._musteriler, self.on_musteri_ata = musteriler, on_musteri_ata
        self._yeni_kayit = True
        self._mesaj = mesaj or (lambda tur, b, m: _varsayilan_mesaj(self, tur, b, m))
        self.girdi = girdi or self._qt_girdi
        self.rol = rol                    # None = kullanıcısız (araç/test): tam yetki
        self.on_kaydet, self.on_listeye_don, self.on_duzelt = on_kaydet, on_listeye_don, on_duzelt
        self.madde_penceresi = self._qt_madde
        self.grup_penceresi = self._qt_gruplar
        self.klasor_sec = lambda: QFileDialog.getExistingDirectory(self, _("Kaynak klasör"))
        self.degisti = False
        self.salt_okunur = False
        self._duzeltme = False            # kilitli kayıt, Yönetici gerekçeyle düzeltiyor (B6)
        self._yukleniyor = False
        self._taban = S.kayit_kur("", "")
        self._gruplar, self._maddeler = [], []
        self._build()
        self.kaydi_yukle(None)

    # ── varsayılan pencereler ──
    def _qt_girdi(self, baslik, etiket, varsayilan=""):
        metin, ok = QInputDialog.getText(self, baslik, etiket, text=varsayilan)
        return metin if ok else None

    def _qt_madde(self, madde, gruplar, yeni_id):
        d = MaddeDialog(madde, gruplar, self, yeni_id=yeni_id or "m1", katalog=not self._duzeltme)
        return d.sonuc if d.exec() == QDialog.DialogCode.Accepted else None

    def _qt_gruplar(self, gruplar, maddeler):
        d = GrupDialog(gruplar, maddeler, self)
        return d.sonuc if d.exec() == QDialog.DialogCode.Accepted else None

    def _yazabilir(self):
        return self.rol is None or kimlik.yetkili(self.rol, kimlik.DUZENLEYICI)

    # ── arayüz ──
    def _build(self):
        L = QVBoxLayout(self); L.setContentsMargins(24, 20, 24, 16); L.setSpacing(10)
        L.addWidget(page_header(_("Şartnameler"),
                                _("Müşteri şartnamesinin maddeleri: sayısal sınırlar, metin "
                                  "değişiklikleri, ek satırlar, uygulanmayan kontroller")))
        ust = QHBoxLayout()
        self.btn_liste = QPushButton(_("←  Listeye dön")); self.btn_liste.setObjectName("btn_ghost")
        self.btn_liste.clicked.connect(lambda: self.on_listeye_don and self.on_listeye_don())
        self.lbl_kayit = QLabel("")
        self.btn_duzelt = QPushButton(_("Gerekçeyle düzelt")); self.btn_duzelt.setObjectName("btn_ghost")
        self.btn_duzelt.setToolTip(_("Kilitli revizyondaki yanlışı düzeltir; gerekçe güvenlik "
                                     "kaydına geçer"))
        self.btn_duzelt.clicked.connect(self.duzelt_ac)
        self.btn_kaydet = QPushButton(_("Kaydet")); self.btn_kaydet.setObjectName("btn_primary")
        self.btn_kaydet.clicked.connect(self.kaydet)
        ust.addWidget(self.btn_liste); ust.addWidget(self.lbl_kayit); ust.addStretch()
        ust.addWidget(self.btn_duzelt); ust.addWidget(self.btn_kaydet)
        L.addLayout(ust)

        grid = QGridLayout(); grid.setHorizontalSpacing(10); grid.setVerticalSpacing(6)
        self.alanlar = {}
        for ad, etiket in ALANLAR:
            ed = QLineEdit(); ed.setPlaceholderText(_(etiket))
            ed.textChanged.connect(self._degisti)
            self.alanlar[ad] = ed
        self.cmb_tur = QComboBox()
        for kod, ad in TURLER:
            self.cmb_tur.addItem(_(ad), kod)
        self.cmb_tur.currentIndexChanged.connect(self._degisti)
        self.btn_gozat = QPushButton(_("Gözat…")); self.btn_gozat.setObjectName("btn_ghost")
        self.btn_gozat.clicked.connect(self._klasor_gozat)
        klasor = QHBoxLayout(); klasor.addWidget(self.alanlar["kaynak_klasor"], 1)
        klasor.addWidget(self.btn_gozat)
        # (etiket, alan, satır, sütun, genişlik)
        for etiket, w, r, c, gen in (
                (N_("Kurum"), self.alanlar["kurum"], 0, 0, 1),
                (N_("Şartname adı"), self.alanlar["ad"], 0, 1, 2),
                (N_("Tür"), self.cmb_tur, 0, 3, 1),
                (N_("No"), self.alanlar["no"], 0, 4, 1),
                (N_("Rev"), self.alanlar["rev"], 0, 5, 1),
                (N_("Yayım tarihi"), self.alanlar["yayim_tarihi"], 2, 0, 1),
                (N_("Kaynak klasör"), klasor, 2, 1, 2),
                (N_("Not"), self.alanlar["not"], 2, 3, 3)):
            grid.addWidget(QLabel(_(etiket)), r, c, 1, gen)
            if isinstance(w, QHBoxLayout):
                grid.addLayout(w, r + 1, c, 1, gen)
            else:
                grid.addWidget(w, r + 1, c, 1, gen)
        L.addLayout(grid)

        # müşteri (2026-12-07): her şartname tek bir müşteriye aittir
        sat = QHBoxLayout()
        self.lbl_musteri = QLabel(_("Müşteri"))
        self.cmb_musteri = QComboBox(); self.cmb_musteri.setMinimumWidth(260)
        self.cmb_musteri.currentIndexChanged.connect(self._degisti)
        self.btn_musteri_ata = QPushButton(_("Müşteriyi ata")); self.btn_musteri_ata.setObjectName("btn_ghost")
        self.btn_musteri_ata.setToolTip(_("Müşterisiz şartnamenin bütün revizyonlarını seçili "
                                          "müşteriye bağlar"))
        self.btn_musteri_ata.clicked.connect(self.musteri_ata)
        self.lbl_musteri_uyari = QLabel(_("⚠ Bu şartnamenin müşterisi yok; hiçbir siparişte "
                                          "seçilemez. Müşteriyi seçip «Müşteriyi ata»ya basın."))
        self.lbl_musteri_uyari.setWordWrap(True)
        self.lbl_musteri_uyari.setStyleSheet(f"color: {theme.t('danger_text')};")
        for w in (self.lbl_musteri, self.cmb_musteri, self.btn_musteri_ata):
            sat.addWidget(w)
        sat.addWidget(self.lbl_musteri_uyari, 1)
        L.addLayout(sat)

        tb = QHBoxLayout()
        tb.addWidget(QLabel(_("Maddeler")))
        tb.addStretch()
        self.btn_madde_ekle = QPushButton(_("+  Madde ekle")); self.btn_madde_ekle.setObjectName("btn_primary")
        self.btn_madde_duzenle = QPushButton(_("Düzenle"))
        self.btn_madde_sil = QPushButton(_("Sil"))
        self.btn_yukari = QPushButton(_("▲  Yukarı"))
        self.btn_asagi = QPushButton(_("▼  Aşağı"))
        self.btn_gruplar = QPushButton(_("Gruplar…"))
        self.btn_madde_ekle.clicked.connect(self.madde_ekle)
        self.btn_madde_duzenle.clicked.connect(lambda: self.madde_duzenle())
        self.btn_madde_sil.clicked.connect(lambda: self.madde_sil())
        self.btn_yukari.clicked.connect(lambda: self.tasi(-1))
        self.btn_asagi.clicked.connect(lambda: self.tasi(1))
        self.btn_gruplar.clicked.connect(self.gruplari_duzenle)
        self._madde_dugmeleri = (self.btn_madde_ekle, self.btn_madde_duzenle, self.btn_madde_sil,
                                 self.btn_yukari, self.btn_asagi, self.btn_gruplar)
        for b in self._madde_dugmeleri:
            if b is not self.btn_madde_ekle:
                b.setObjectName("btn_ghost")
            tb.addWidget(b)
        L.addLayout(tb)

        self.tablo = QTableWidget(0, len(TABLO_SUTUNLARI))
        self.tablo.setHorizontalHeaderLabels([_(x) for x in TABLO_SUTUNLARI])
        self.tablo.verticalHeader().setVisible(False)
        self.tablo.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tablo.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tablo.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        h = self.tablo.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.tablo.cellDoubleClicked.connect(
            lambda r, _c: self.madde_duzenle(r) if not self.salt_okunur else None)
        L.addWidget(self.tablo, 1)

    def _dugmeleri_ayarla(self):
        kilitli = S.kilitli(self._taban)
        yaz = self._yazabilir() and (not kilitli or self._duzeltme)
        self.salt_okunur = not yaz
        self.btn_liste.setVisible(self.on_listeye_don is not None)
        self.btn_kaydet.setVisible(yaz)
        self.btn_duzelt.setVisible(kilitli and not self._duzeltme
                                   and self.rol in (None, kimlik.YONETICI))
        for b in self._madde_dugmeleri:
            b.setVisible(yaz)
        self.btn_gozat.setVisible(yaz)
        for ad, ed in self.alanlar.items():   # düzeltmede kimlik alanları değişmez (yeni rev)
            ed.setReadOnly(not yaz or (kilitli and ad in ("kurum", "ad", "rev")))
        self.cmb_tur.setEnabled(yaz and not kilitli)
        musterili = self._musteriler is not None
        bagsiz = musterili and not self._yeni_kayit and self._taban["musteri_id"] is None
        for w in (self.lbl_musteri, self.cmb_musteri):
            w.setVisible(musterili)
        self.cmb_musteri.setEnabled((yaz and not kilitli) or (bagsiz and self._yazabilir()))
        self.btn_musteri_ata.setVisible(bagsiz and self._yazabilir()
                                        and self.on_musteri_ata is not None)
        self.lbl_musteri_uyari.setVisible(bagsiz)

    def _degisti(self, *__):
        if not self._yukleniyor:
            self.degisti = True

    def _tabloyu_doldur(self, sec=None):
        self.tablo.setRowCount(0)
        for m in self._maddeler:
            r = self.tablo.rowCount()
            self.tablo.insertRow(r)
            ozet = madde_ozeti(m, self._gruplar)
            for c, metin in enumerate(ozet):
                self.tablo.setItem(r, c, QTableWidgetItem(str(metin)))
            self.tablo.item(r, 3).setToolTip(madde_ipucu(m, ozet[3]))
        if sec is not None and 0 <= sec < self.tablo.rowCount():
            self.tablo.selectRow(sec)

    # ── kayıt ──
    def _musterileri_doldur(self, secili):
        """Aktif kartlar (ad sırası) + seçili kart pasif / yoksa da görünür; başta «seçilmedi»."""
        self.cmb_musteri.clear()
        if self._musteriler is None:
            return
        kartlar = self._musteriler()
        self.cmb_musteri.addItem(_("— müşteri seçin —"), None)
        for kid, k in sorted(kartlar.items(), key=lambda p: tr_fold(p[1]["ad"])):
            if k.get("durum") == "pasif" and kid != secili:
                continue
            self.cmb_musteri.addItem(_("{ad} (pasif)").format(ad=k["ad"]) if k.get("durum") == "pasif"
                                     else k["ad"], kid)
        if secili is not None and secili not in kartlar:
            self.cmb_musteri.addItem(_("(müşteri kartı {id} yok)").format(id=secili), secili)
        self.cmb_musteri.setCurrentIndex(max(0, self.cmb_musteri.findData(secili)))

    def _alanlari_doldur(self, alanlar, tur, gruplar, maddeler, musteri_id=None):
        for ad, ed in self.alanlar.items():
            ed.setText(alanlar[ad])
        self.cmb_tur.setCurrentIndex(self.cmb_tur.findData(tur))
        self._musterileri_doldur(musteri_id)
        self._gruplar, self._maddeler = copy.deepcopy(gruplar), copy.deepcopy(maddeler)
        self._tabloyu_doldur()

    def kaydi_yukle(self, veri):
        """veri None: yeni boş şartname."""
        self._yukleniyor = True
        try:
            self._taban = copy.deepcopy(veri) if veri is not None else S.kayit_kur("", "")
            self._yeni_kayit = veri is None
            self._duzeltme = False
            v = self._taban
            self._alanlari_doldur(v, v["tur"], v["gruplar"], v["maddeler"], v["musteri_id"])
        finally:
            self._yukleniyor = False
        self.lbl_kayit.setText(_("Yeni şartname") if veri is None else "{d}  ·  {d2}".format(
            d=S.kayit_adi(veri), d2=S.durum_metni(veri)))
        self._dugmeleri_ayarla()
        self.degisti = False

    def veri_oku(self):
        """Kayda gidecek hal: üst bilgiler + gruplar + maddeler; durum ve rev_sira korunur."""
        v = copy.deepcopy(self._taban)
        v.update({ad: ed.text().strip() for ad, ed in self.alanlar.items()})
        v.update(tur=self.cmb_tur.currentData(), gruplar=copy.deepcopy(self._gruplar),
                 maddeler=copy.deepcopy(self._maddeler))
        # müşterisiz mevcut kayıtta liste yalnız «Müşteriyi ata» içindir (bütün aile bağlanır);
        # kaydet müşteri atamaz
        if self._musteriler is not None and (self._yeni_kayit
                                             or self._taban["musteri_id"] is not None):
            v["musteri_id"] = self.cmb_musteri.currentData()
        return v

    def musteri_ata(self):
        """Müşterisiz kaydın ailesini seçili müşteriye bağlar (sekme veritabanına yazar)."""
        kid = self.cmb_musteri.currentData()
        if kid is None:
            self._mesaj("bilgi", _("Müşteri"), _("Önce listeden müşteriyi seçin."))
            return False
        return bool(self.on_musteri_ata and self.on_musteri_ata(kid))

    def duzelt_ac(self):
        if not (S.kilitli(self._taban) and self.rol in (None, kimlik.YONETICI)):
            return
        self._duzeltme = True
        self._dugmeleri_ayarla()

    def kaydet(self):
        if self.salt_okunur or self.on_kaydet is None:
            return False
        veri = self.veri_oku()
        if self._duzeltme:
            gerekce = self.girdi(_("Gerekçeyle düzelt"),
                                 _("Düzeltme gerekçesi (güvenlik kaydına geçer):"), "")
            if gerekce is None:
                return False
            ok = self.on_duzelt(veri, gerekce)
        else:
            ok = self.on_kaydet(veri)
        if ok:
            self.degisti = False
        return ok

    def _klasor_gozat(self):
        yol = self.klasor_sec()
        if yol:
            self.alanlar["kaynak_klasor"].setText(yol)

    # ── maddeler ──
    def _secili(self):
        r = self.tablo.currentRow()
        if r < 0 or r >= len(self._maddeler):
            self._mesaj("bilgi", _("Seçim yok"), _("Önce tablodan bir madde seçin."))
            return None
        return r

    def _yeni_id(self):
        idler, n = {m["id"] for m in self._maddeler}, 1
        while f"m{n}" in idler:
            n += 1
        return f"m{n}"

    def _maddeler_degisti(self, sec):
        self._tabloyu_doldur(sec)
        self.degisti = True

    def madde_ekle(self):
        m = self.madde_penceresi(None, self._gruplar, self._yeni_id())
        if m is not None:
            self._maddeler.append(m)
            self._maddeler_degisti(len(self._maddeler) - 1)

    def madde_duzenle(self, r=None):
        r = self._secili() if r is None else r
        if r is None:
            return
        m = self.madde_penceresi(copy.deepcopy(self._maddeler[r]), self._gruplar, None)
        if m is not None:
            self._maddeler[r] = m
            self._maddeler_degisti(r)

    def madde_sil(self, r=None):
        r = self._secili() if r is None else r
        if r is None or not self._mesaj("soru", _("Madde sil"),
                                        _("Seçili madde silinsin mi?")):
            return
        del self._maddeler[r]
        self._maddeler_degisti(min(r, len(self._maddeler) - 1))

    def tasi(self, yon):
        r = self._secili()
        if r is None:
            return
        j = r + yon
        if not 0 <= j < len(self._maddeler):
            return
        self._maddeler[r], self._maddeler[j] = self._maddeler[j], self._maddeler[r]
        self._maddeler_degisti(j)

    def gruplari_duzenle(self):
        g = self.grup_penceresi(copy.deepcopy(self._gruplar), self._maddeler)
        if g is not None:
            self._gruplar = g
            self._maddeler_degisti(self.tablo.currentRow())

    # ── tema / dil geçişinde durum taşıma ──
    def durum(self):
        return {"alanlar": {ad: ed.text() for ad, ed in self.alanlar.items()},
                "tur": self.cmb_tur.currentData(), "gruplar": copy.deepcopy(self._gruplar),
                "maddeler": copy.deepcopy(self._maddeler), "duzeltme": self._duzeltme,
                "musteri_id": self.cmb_musteri.currentData() if self._musteriler is not None
                else self._taban["musteri_id"]}

    def durumu_yukle(self, d):
        """kaydi_yukle'den sonra çağrılır (taban = açık kayıt)."""
        self._yukleniyor = True
        try:
            self._alanlari_doldur(d["alanlar"], d["tur"], d["gruplar"], d["maddeler"],
                                  d.get("musteri_id", self._taban["musteri_id"]))
        finally:
            self._yukleniyor = False
        self._duzeltme = d["duzeltme"] and S.kilitli(self._taban)
        self._dugmeleri_ayarla()
