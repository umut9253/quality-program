# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Kod partisi I (2026-12-09), masaüstü: V-5d2-10 Kaydet için önce Oluştur şart. Önizleme güncel
değilse (doküman yok) Kaydet önce Oluştur'u çalıştırır; Oluştur başarısız / vazgeçilirse kaydetmez."""
from app.itp.uygula import UygulamaHatasi
from test_itp_sekme import Cevaplar, _modal_yama, app, db, sekme  # noqa: F401  (fikstürler)


def test_kaydet_once_olusturur(app, db):
    """V-KP-74 kararı (2026-12-09, kp-k0) «Önce önizleme göster»: güncel önizleme yoksa Kaydet
    Oluştur'u çalıştırıp önizlemeyi gösterir, KAYDETMEZ; ikinci Kaydet kaydeder."""
    s, c = sekme(db)
    s.yeni()
    s.editor.ornek_yukle("kurum_as")
    s.editor.alanlar["dokuman_no"].setText("QP-1")          # değişiklik: önizleme geçersiz
    assert s.editor.dokuman is None
    assert not s.editor.kaydet()
    assert s.editor.dokuman is not None and s.editor.tree.topLevelItemCount() > 0
    assert db.get_itp() == [] and s.editor.degisti
    assert c.mesajlar == [] and "yeniden «Kaydet»" in s.editor.lbl_durum.text()   # pencere yok
    assert s.editor.kaydet()
    assert db.get_itp()[0]["no"] == "QP-1"


def test_olusturulamazsa_kaydedilmez(app, db, monkeypatch):
    s, c = sekme(db)
    s.yeni()
    s.editor.ornek_yukle("kurum_as")
    s.editor.alanlar["dokuman_no"].setText("QP-1")

    def bozuk(*a, **k):
        raise UygulamaHatasi("soru cevaplanmadı")
    monkeypatch.setattr(s.editor, "_olustur_cevapli", bozuk)
    assert not s.editor.kaydet()
    assert db.get_itp() == [] and s.editor.degisti
    assert c.mesajlar[-1][0] == "hata" and "soru cevaplanmadı" in c.mesajlar[-1][2]


def test_guncel_onizlemede_yeniden_olusturmaz(app, db, monkeypatch):
    s, _ = sekme(db)
    s.yeni()
    s.editor.ornek_yukle("kurum_as")
    s.editor.alanlar["dokuman_no"].setText("QP-1")
    assert s.editor.olustur() is not None
    sayac = []
    gercek = s.editor.olustur
    monkeypatch.setattr(s.editor, "olustur", lambda: sayac.append(1) or gercek())
    assert s.editor.kaydet() and sayac == []
