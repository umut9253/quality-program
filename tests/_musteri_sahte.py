# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""G4 testleri için sahte `app.musteri_page.MusterilerDialog` (G3 sözleşmesi:
`MusterilerDialog(db, parent=None, mesaj=None, mesaj_kutusu=None).exec()`; mesaj = bilgi satırı metni, mesaj_kutusu = hata/soru kutusu işlevi). Gerçek pencere modal olduğundan testte
asılı kalırdı; `sys.modules` yaması gerçek modül varken de çalışır; imza gerçek sınıfla
`tests/test_itp_sekme.py::test_g4_sahte_imza_gercekle_ayni` ile sınanır."""
import sys
import types


class UcSecim:
    """Enjekte edilen üç seçenekli soru (V-M-2): sırayla cevap; çağrıları kaydeder."""
    def __init__(self, *cevaplar):
        self.cevaplar, self.sorular = list(cevaplar), []

    def __call__(self, baslik, metin, secenekler):
        self.sorular.append((baslik, metin, [s for s, __ in secenekler]))
        return self.cevaplar.pop(0)


def yama(monkeypatch, eylem=None):
    """Sahte sınıfı kurar ve döner. `eylem(db)` varsa exec içinde çağrılır (ör. kart ekle/adlandır).
    `sinif.acilanlar`: her açılışın (db, mesaj, mesaj_kutusu) kaydı. monkeypatch.undo() yerine setitem kullanılır."""
    class MusterilerDialog:
        acilanlar = []
        secilen_id = None     # gerçek pencerede V-M-2 "Mevcut kartı kullan" sonucu

        def __init__(self, db, parent=None, mesaj=None, mesaj_kutusu=None):
            self.db, self.mesaj, self.mesaj_kutusu = db, mesaj, mesaj_kutusu
            type(self).acilanlar.append((db, mesaj, mesaj_kutusu))

        def exec(self):
            if type(self).eylem is not None:
                type(self).eylem(self.db)
            return 0

    MusterilerDialog.eylem = eylem
    modul = types.ModuleType("app.musteri_page")
    modul.MusterilerDialog = MusterilerDialog
    monkeypatch.setitem(sys.modules, "app.musteri_page", modul)
    return MusterilerDialog
