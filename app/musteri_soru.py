# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Benzer müşteri sorusu (V-M-2, 2026-11-20): Müşteriler penceresi ve ITP sekmesi (örnek siparişte
firma adıyla kart açma, V-M-6) aynı soruyu kullanır. Ayrı modül: Müşteriler penceresi modülü testlerde
sahtelenir (tests/_musteri_sahte.py), soru bundan etkilenmesin."""
from PySide6.QtWidgets import QMessageBox

from .dil import _


def uc_secim_kutusu(parent, baslik, metin, secenekler):
    """Üç düğmeli soru (V-M-2): secenekler [(anahtar, etiket)] sırasıyla kabul / eylem / red rolü;
    "vazgec" anahtarlı düğme Esc'tir. Döner: tıklanan anahtar (kapatılırsa "vazgec")."""
    kutu = QMessageBox(QMessageBox.Icon.Question, baslik, metin, parent=parent)
    roller = (QMessageBox.ButtonRole.AcceptRole, QMessageBox.ButtonRole.ActionRole,
              QMessageBox.ButtonRole.RejectRole)
    dugmeler = {kutu.addButton(etiket, rol): anahtar
                for (anahtar, etiket), rol in zip(secenekler, roller)}
    kutu.setEscapeButton(next(d for d, a in dugmeler.items() if a == "vazgec"))
    kutu.exec()
    return dugmeler.get(kutu.clickedButton(), "vazgec")


def benzer_karar(uc_secim, ad, eslesen, yeni_kart):
    """Aksan katlamalı eşleşen kart için "Aynı firma mı?" sorusu (V-M-2). uc_secim(baslik, metin,
    secenekler) → anahtar. Döner: "mevcut" | "yeni" | "vazgec"."""
    secenekler = [("mevcut", _("Mevcut kartı kullan")),
                  ("yeni", _("Yine de yeni kart aç") if yeni_kart else _("Yine de bu adla kaydet")),
                  ("vazgec", _("Vazgeç"))]
    metin = _("'{mevcut}' zaten kayıtlı. Aynı firma mı?").format(
        mevcut=", ".join(k["ad"] for __, k in eslesen))
    metin += "\n\n" + _("Girilen ad: '{ad}'").format(ad=ad)
    return uc_secim(_("Benzer müşteri"), metin, secenekler)
