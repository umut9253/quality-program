# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Tablet cihaz onayı, masaüstü (spec 2026-11-26 §4.1, §5): kipli olmayan onay penceresi ve
Cihazlar sayfası (YÖNETİM, stacked 10). Yalnız Yönetici oturumunda kurulur (main_window);
kurallar app/cihaz.py'de (Qt'siz)."""
import html
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from . import cihaz as CZ
from . import kimlik as K
from .dil import N_, _
from .widgets import page_header
from .yonetim_sayfalari import _doldur, _tablo


def _soru(ebeveyn, baslik, metin):
    """Evet / Hayır sorusu DÜZ METİN kipinde: kullanıcı adı ya da cihaz adı < > içerse de Qt metni
    zengin metin (HTML) sanmaz (UNC <img> ile kimlik sızıntısı; doğrulama Y-1 / DÜŞÜK-1, 2026-11-26)."""
    k = QMessageBox(QMessageBox.Icon.Question, baslik, metin,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, ebeveyn)
    k.setTextFormat(Qt.TextFormat.PlainText)
    return k.exec() == QMessageBox.StandardButton.Yes

DURUM_ADI = {CZ.BEKLIYOR: N_("Onay bekliyor"), "talep_suresi_doldu": N_("Talep süresi doldu"),
             CZ.ONAYLI: N_("Onaylı"), "suresi_doldu": N_("Süresi doldu (30 gün)"),
             CZ.REDDEDILDI: N_("Reddedildi")}
KAYNAK = "masaüstü"     # güvenlik kaydında kararın verildiği yer (ayrıntı alanı; çevrilmez)


def _zaman(t):
    return datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M") if t else "—"


def _yapan(db):
    return db.kullanici.ad if db.kullanici else "sistem"


class CihazOnayDialog(QDialog):
    """Bekleyen talep için kipli olmayan pencere: [Onayla] [Reddet] [Sonra]. Karar, talep o anda hâlâ
    bekliyor ve kod aynıysa yazılır (başka Yönetici önce karar verdiyse mesaj). bitti(): Cihazlar
    sayfasını tazeler."""

    def __init__(self, db, talep, parent=None, bitti=None):
        super().__init__(parent)
        self.db, self.talep, self._bitti = db, talep, bitti or (lambda: None)
        self.setModal(False)
        self.setWindowTitle(_("Yeni cihaz onayı"))
        self.setMinimumWidth(480)
        e = html.escape   # cihaz adı tabletten gelir: zengin metin olarak yorumlanmasın
        rol = _(K.ROL_ADI.get(talep["rol"], talep["rol"]))
        metin = (_("<b>{ad}</b> ({rol}) yeni bir cihazdan giriş yapmak istiyor.").format(
                     ad=e(talep["kullanici"]), rol=e(rol))
                 + "<br>" + _("Cihaz: {cihaz} · {ip} · {zaman}").format(
                     cihaz=e(talep["ad"] or "—"), ip=e(talep["ip"]), zaman=_zaman(talep["olusturma"]))
                 + "<br><br>" + _("<b>Tablette görünen kod: {kod}</b> — kod tablettekiyle aynı mı?").format(
                     kod=CZ.kod_goster(talep["kod"])))
        L = QVBoxLayout(self)
        self.lbl_metin = QLabel(metin)
        self.lbl_metin.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_metin.setWordWrap(True)
        L.addWidget(self.lbl_metin)
        h = QHBoxLayout(); h.addStretch()
        self.btn_sonra = QPushButton(_("Sonra")); self.btn_sonra.setObjectName("btn_ghost")
        self.btn_reddet = QPushButton(_("Reddet")); self.btn_reddet.setObjectName("btn_ghost")
        self.btn_onayla = QPushButton(_("Onayla")); self.btn_onayla.setObjectName("btn_primary")
        self.btn_sonra.clicked.connect(self.close)
        self.btn_reddet.clicked.connect(lambda: self._karar(False))
        self.btn_onayla.clicked.connect(lambda: self._karar(True))
        for b in (self.btn_sonra, self.btn_reddet, self.btn_onayla):
            h.addWidget(b)
        L.addLayout(h)

    def _karar(self, onay):
        try:
            CZ.karar_ver(self.db._c, self.talep["id"], self.talep["kod"], onay, _yapan(self.db),
                         kaynak=KAYNAK)
        except CZ.CihazHatasi as e:
            QMessageBox.information(self, _("Cihaz onayı"), str(e))
        self.close()
        self._bitti()


class CihazlarPage(QWidget):
    SUTUNLAR = (N_("Kullanıcı"), N_("Cihaz adı"), N_("Durum"), N_("Kod"), N_("Son IP"),
                N_("Son kullanım"), N_("Onaylayan"), N_("Onay zamanı"))

    def __init__(self, db):
        super().__init__()
        self.db = db
        L = QVBoxLayout(self); L.setContentsMargins(24, 20, 24, 16); L.setSpacing(10)
        L.addWidget(page_header(_("Cihazlar"), _("Tablet cihaz eşlemeleri: onay bekleyen talepler ve "
                                                 "onaylı cihazlar (30 gün kullanılmayan yeniden onay ister)")))
        tb = QHBoxLayout()
        for metin, fn, ad in ((_("Onayla"), self.onayla, "btn_primary"),
                              (_("Reddet"), self.reddet, "btn_ghost"),
                              (_("Kaldır…"), self.kaldir, "btn_ghost"),
                              (_("Yenile"), self.refresh, "btn_ghost")):
            b = QPushButton(metin); b.setObjectName(ad); b.clicked.connect(fn); tb.addWidget(b)
        tb.addStretch(); L.addLayout(tb)
        self.table = _tablo([_(x) for x in self.SUTUNLAR]); L.addWidget(self.table)
        self.refresh()

    def refresh(self):
        self._v = CZ.liste(self.db._c)
        _doldur(self.table, [(t["kullanici"], t["ad"] or "—", _(DURUM_ADI.get(t["durum"], t["durum"])),
                              CZ.kod_goster(t["kod"]) if t["kod"] else "—", t["ip"] or "—",
                              _zaman(t["son_kullanim"]), t["onaylayan"] or "—", _zaman(t["onay_zamani"]))
                             for t in self._v])

    def _secili(self):
        r = self.table.currentRow()
        if r < 0 or r >= len(self._v):
            QMessageBox.information(self, _("Cihazlar"), _("Önce tablodan bir cihaz seçin."))
            return None
        return self._v[r]

    def _bekleyen(self):
        t = self._secili()
        if t and t["durum"] != CZ.BEKLIYOR:
            QMessageBox.information(self, _("Cihazlar"),
                                    _("Yalnız onay bekleyen talepler onaylanabilir ya da reddedilebilir."))
            return None
        return t

    def _karar(self, t, onay):
        try:
            CZ.karar_ver(self.db._c, t["id"], t["kod"], onay, _yapan(self.db), kaynak=KAYNAK)
        except CZ.CihazHatasi as e:
            QMessageBox.information(self, _("Cihazlar"), str(e))
        self.refresh()

    def onayla(self):
        t = self._bekleyen()
        if t and _soru(self, _("Cihaz onayı"), _(
                "{kullanici} — {cihaz}\nTablette görünen kod: {kod}\nKod tablettekiyle aynıysa onaylayın. "
                "Onaylansın mı?").format(kullanici=t["kullanici"], cihaz=t["ad"] or "—",
                                         kod=CZ.kod_goster(t["kod"]))):
            self._karar(t, True)

    def reddet(self):
        t = self._bekleyen()
        if t:
            self._karar(t, False)

    def kaldir(self):
        t = self._secili()
        if not t or not _soru(self, _("Cihazı kaldır"), _(
                "{kullanici} kullanıcısının '{cihaz}' cihazı kaldırılsın mı? Bu cihazdaki açık oturum "
                "kapanır; cihaz bir sonraki girişte yeniden onay ister.").format(
                    kullanici=t["kullanici"], cihaz=t["ad"] or "—")):
            return
        try:
            CZ.kaldir(self.db._c, t["id"], _yapan(self.db))
        except CZ.CihazHatasi as e:
            QMessageBox.information(self, _("Cihazlar"), str(e))
        self.refresh()
