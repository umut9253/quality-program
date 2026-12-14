# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Sayısal çakışma penceresi (Plan 5c-4c, spec §4.2): aynı katmanda iki şartname aynı kriter + kaleme
farklı değer veriyor. Adaylar (şartname, madde, değer, kıyas işaretiyle; sıkı olan seçili) ve
«Kendi değerim» (sayı + birim; kriter türüne göre eksi/artı ya da alt/üst). 5c-2 çakışma
diyaloğunun kalıbı: sonuc = aday indeksi (int) | {değer} | None (vazgeçildi → doküman oluşmaz).

Kural ve metinler app/itp/sayisal_arayuz.py + sartname.py'dedir (Qt'siz); burada yalnız girdi ve
gösterim vardır. Cevabın siparişe yazılması: sayisal.karar_yaz / sayisal_arayuz.ozel_deger_yaz.
"""
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel,
                             QLineEdit, QPushButton, QRadioButton, QVBoxLayout)

from . import dil, theme
from .dil import _
from .itp import kriter_katalog as KK
from .itp import sartname as S
from .itp import sayisal_arayuz as SA
from .itp.kontrol import kontrol_adi
from .itp.siparis_secim import KIYAS_ADI, KIYAS_ISARETI
from .itp.sayisal import karar_kapsami, kriter_adi

_ALAN_ADI = SA.ALAN_ADI     # Qt'siz modülde (tablet soru paneli de kullanır; 5d-2)


class SayisalCakismaDialog(QDialog):
    def __init__(self, soru, parent=None):
        super().__init__(parent)
        self._soru = soru
        self.sonuc = None
        self.setWindowTitle(_("Sayısal değer çakışması"))
        self.setMinimumWidth(620)
        k = soru.kalem
        L = QVBoxLayout(self)
        self.lbl_soru = QLabel(_(
            "«{kontrol}» / {kriter}, Kalem {no} (Ø {D} × {t} mm, {grade}): şartnameler farklı "
            "değer veriyor. Hangisi geçerli olsun?").format(
                kontrol=kontrol_adi(soru.kontrol), kriter=kriter_adi(soru.kriter),
                no=soru.no, D=SA.sayi_goster(k["D"], dil.etkin()),
                t=SA.sayi_goster(k["t"], dil.etkin()), grade=k["grade"]))
        self.lbl_soru.setWordWrap(True)
        L.addWidget(self.lbl_soru)
        # V-5c4d-9 (karar 2026-12-09): kararın kapsamı (boru kriteri sınıftan bağımsız, kaplama sınıf başına)
        self.lbl_kapsam = QLabel(karar_kapsami(soru))
        self.lbl_kapsam.setWordWrap(True)
        L.addWidget(self.lbl_kapsam)
        self.lbl_standart = QLabel(_("Standart değer örneği: {d}").format(
            d=SA.standart_ornegi(soru.kriter, dil.etkin())))
        self.lbl_standart.setWordWrap(True)
        self.lbl_standart.setStyleSheet(f"color: {theme.t('text_muted')};")
        L.addWidget(self.lbl_standart)
        self.grup = QButtonGroup(self)
        self.radyolar = []
        for i, a in enumerate(soru.adaylar):
            isaret = KIYAS_ISARETI.get(a["kiyas"], "")
            r = QRadioButton(f"{isaret} {a['etiket']} {a['kaynak']}: {a['metin']}".strip())
            if a["kiyas"] in KIYAS_ADI:
                r.setToolTip(_(KIYAS_ADI[a["kiyas"]]))
            r.setChecked(i == soru.varsayilan)
            self.grup.addButton(r)
            self.radyolar.append(r)
            L.addWidget(r)
        self.rad_kendi = QRadioButton(_("Kendi değerim (yalnız bu kalem için):"))
        self.grup.addButton(self.rad_kendi)
        L.addWidget(self.rad_kendi)
        form = QFormLayout()
        self._alanlar = {a: QLineEdit() for a in ("eksi", "arti", "alt", "ust")}
        for a, ed in self._alanlar.items():
            form.addRow(_(_ALAN_ADI[a]), ed)
        self.ed_eksi, self.ed_arti = self._alanlar["eksi"], self._alanlar["arti"]
        self.ed_alt, self.ed_ust = self._alanlar["alt"], self._alanlar["ust"]
        self.cmb_birim = QComboBox()
        for b in KK.SAYISAL_KRITERLER[soru.kriter]["birimler"]:
            self.cmb_birim.addItem(b, b)
        form.addRow(_("Birim"), self.cmb_birim)
        L.addLayout(form)
        # V-5c4c-5: yazılan sayının okunan hâli canlı ("Eksi tolerans = 1500 mm"; bağımsız inceleme ORTA-1)
        self.lbl_okunan = QLabel(); self.lbl_okunan.setWordWrap(True)
        L.addWidget(self.lbl_okunan)
        for ed in self._alanlar.values():
            ed.textChanged.connect(self._okunan_guncelle)
        self.cmb_birim.currentIndexChanged.connect(self._okunan_guncelle)
        self.lbl_hata = QLabel(); self.lbl_hata.setWordWrap(True)
        self.lbl_hata.setStyleSheet(f"color: {theme.t('danger_text')};")
        L.addWidget(self.lbl_hata)
        sat = QHBoxLayout(); sat.addStretch()
        tamam = QPushButton(_("Tamam")); tamam.setObjectName("btn_primary")
        vazgec = QPushButton(_("Vazgeç")); vazgec.setObjectName("btn_ghost")
        tamam.clicked.connect(self._tamam); vazgec.clicked.connect(self.reject)
        sat.addWidget(vazgec); sat.addWidget(tamam)
        L.addLayout(sat)
        self.rad_kendi.toggled.connect(self._kendi_durumu)
        self._kendi_durumu()

    def _kendi_durumu(self, *__):
        """«Kendi değerim» seçiliyken yalnız kriter türüne uygun alanlar ve birim açık."""
        kendi = self.rad_kendi.isChecked()
        izinli = set(SA.deger_alanlari(self._soru.kriter))
        for a, ed in self._alanlar.items():
            ed.setEnabled(kendi and a in izinli)
        self.cmb_birim.setEnabled(kendi)

    def _okunan_guncelle(self, *__):
        """Kriter türünün alanlarındaki yazımın okunan hâli; okunamayan yazım kırmızı hata (Tamam'ı
        ise _deger reddeder)."""
        birim = self.cmb_birim.currentData() or ""
        parcalar = []
        try:
            for a in SA.deger_alanlari(self._soru.kriter):
                ad = _(_ALAN_ADI[a])
                try:
                    g = SA.sayi_oku_goster(self._alanlar[a].text(), birim, dil.etkin())
                except S.SartnameHatasi as e:
                    raise S.SartnameHatasi(f"{ad}: {e}") from None
                if g:
                    parcalar.append(f"{ad} {g}")
            self.lbl_okunan.setStyleSheet("")
            self.lbl_okunan.setText(" · ".join(parcalar))
        except S.SartnameHatasi as e:
            self.lbl_okunan.setStyleSheet(f"color: {theme.t('danger_text')};")
            self.lbl_okunan.setText(str(e))

    def _deger(self):
        """Girilen kendi değer; geçersizse SartnameHatasi (yeni madde kuralıyla aynı denetim)."""
        deger = {}
        for a in SA.deger_alanlari(self._soru.kriter):
            ed = self._alanlar[a]
            if ed.text().strip():
                try:
                    deger[a] = S.sayi_oku(ed.text())
                except S.SartnameHatasi as e:
                    raise S.SartnameHatasi(f"{_(_ALAN_ADI[a])}: {e}") from None
        deger["birim"] = self.cmb_birim.currentData()
        SA.ozel_deger_yaz([], self._soru, deger)      # yazmadan doğrular (SartnameHatasi)
        return deger

    def _tamam(self):
        if self.rad_kendi.isChecked():
            try:
                self.sonuc = self._deger()
            except S.SartnameHatasi as e:
                self.lbl_hata.setText(str(e))
                return
        else:
            self.sonuc = next(i for i, r in enumerate(self.radyolar) if r.isChecked())
        self.accept()
