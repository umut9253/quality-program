# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""app/database.py işlem içi ITP yazmaları (Plan 5d-2 §3.3): kurallar YAZMA işleminin içinde, taze
okunan listeyle (BEGIN IMMEDIATE); tablet ve masaüstü aynı yoldan yazar (V-5d2-6)."""
import dataclasses
import json

import pytest

from app import database
from app import musteri as M
from app.itp import kayit as R
from app.itp.dokuman import Baslik, Kalem

BASLIK = Baslik("KP-1", "0", "B", "01.12.2026", "ABC LTD.", "P", "S", "H", "I", "O")
KALEM = Kalem(no=1, psl="PSL 2", grade="X65M", D=406.4, t=8.7, boy_m=12, miktar_m=650,
              amac="doğalgaz")
FIRMA = "ÖRNEK FİRMA"


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(database, "DATA_FILE", str(tmp_path / "data" / "data.json"))
    monkeypatch.setattr(database, "BACKUP_DIR", str(tmp_path / "yedek"))
    d = database.Database()
    d.musteri_kid = d.add_musteri(M.kayit_kur("ABC LTD."))
    yield d
    d._c.close()


def kayit(db, no="KP-1"):
    return R.kayit_kur("kp_ciplak", dataclasses.replace(BASLIK, dokuman_no=no), [KALEM],
                       musteri_id=db.musteri_kid)


def baglanti():
    return database._baglan(database.db_yolu())


def satirlar(c, kid=None):
    q = "SELECT id, veri, surum FROM itp" + ("" if kid is None else f" WHERE id = {int(kid)}")
    return c.execute(q).fetchall()


def degisiklik(c):
    return c.execute("SELECT COUNT(*) FROM degisiklikler").fetchone()[0]


def test_ekle_tek_islem_ve_tek_degisiklik_satiri(db):
    c = baglanti()
    once = degisiklik(c)
    kid = database.itp_ekle_yaz(c, kayit(db), "ali", "tablet")
    assert json.loads(satirlar(c, kid)[0][1])["no"] == "KP-1"
    assert degisiklik(c) == once + 1
    assert c.execute("SELECT kaynak, kullanici, islem FROM degisiklikler ORDER BY id DESC "
                     "LIMIT 1").fetchone() == ("tablet", "ali", "ekle")


def test_ayni_no_iki_baglanti_ikincisi_reddedilir(db):
    c1, c2 = baglanti(), baglanti()
    database.itp_ekle_yaz(c1, kayit(db), "ali", "tablet")
    with pytest.raises(R.KayitHatasi):
        database.itp_ekle_yaz(c2, kayit(db), "veli", "tablet")
    assert len(satirlar(c2)) == 1


def test_ekle_kurallari_islem_icinde(db):
    c = baglanti()
    with pytest.raises(R.KayitHatasi):              # müşterisiz
        database.itp_ekle_yaz(c, dict(kayit(db), musteri_id=999), "ali", "tablet")
    with pytest.raises(R.KayitHatasi):              # taslak olmayan yeni kayıt
        database.itp_ekle_yaz(c, dict(kayit(db), rev_sira=1), "ali", "tablet")
    assert satirlar(c) == []


def test_masaustu_bayat_bellekle_ayni_no_eklenemez(db):
    """Bulgu 3: masaüstü belleği denetler; arada tablet aynı no'yu eklerse işlem içi denetim yakalar."""
    database.itp_ekle_yaz(baglanti(), kayit(db), "ali", "tablet")
    db.disaridan_degisti = lambda: False            # yoklama penceresini kaçırmış masaüstü
    with pytest.raises(R.KayitHatasi):
        db.add_itp(kayit(db))
    assert len(satirlar(db._c)) == 1


def test_guncelle_surum_cakismasi_409(db):
    kid = db.add_itp(kayit(db))
    c = baglanti()
    with pytest.raises(database.CakismaHatasi):
        database.itp_guncelle_yaz(c, kid, 5, lambda e: e, "ali", "tablet")
    with pytest.raises(database.CakismaHatasi):
        database.itp_guncelle_yaz(c, 999, 0, lambda e: e, "ali", "tablet")


def test_guncelle_yap_taze_kayitla_cagrilir_ve_doner(db):
    kid = db.add_itp(kayit(db))
    c = baglanti()
    gorulen = []

    def yap(eski):
        gorulen.append(eski)
        return dict(eski, baslik=dict(eski["baslik"], proje="Yeni"))
    surum, yeni = database.itp_guncelle_yaz(c, kid, 0, yap, "ali", "tablet")
    assert surum == 1 and gorulen[0]["baslik"]["proje"] == "P"
    assert json.loads(satirlar(c, kid)[0][1])["baslik"]["proje"] == "Yeni" == yeni["baslik"]["proje"]


def test_kilitli_kayda_yazma_reddedilir(db):
    kid = db.add_itp(kayit(db))
    j = db.indeks("itp", kid)
    db.update_itp(j, R.onayla(db.get_itp()[j], "01.12.2026", "", "ali", FIRMA),
                  anahtar=db.anahtar("itp", j))
    c = baglanti()
    once = (satirlar(c), degisiklik(c))
    with pytest.raises(R.KayitHatasi):
        database.itp_guncelle_yaz(c, kid, 1, lambda e: dict(e, durum=R.TASLAK, goruntu=None,
                                                             onay=None), "ali", "tablet")
    assert (satirlar(c), degisiklik(c)) == once


def test_musteri_arada_pasiflesirse_yazma_yok(db):
    kid = db.add_itp(kayit(db))
    j = db.indeks("musteri", db.musteri_kid)
    db.update_musteri(j, dict(db.get_musteri()[j], durum="pasif"))
    c = baglanti()
    once = (satirlar(c), degisiklik(c))
    with pytest.raises(R.KayitHatasi, match="pasif"):
        database.itp_guncelle_yaz(c, kid, 0, lambda e: e, "ali", "tablet")
    assert (satirlar(c), degisiklik(c)) == once


def test_yap_hatasinda_hicbir_sey_yazilmaz(db):
    kid = db.add_itp(kayit(db))
    c = baglanti()
    once = (satirlar(c), degisiklik(c))

    def yap(eski):
        raise R.KayitHatasi("olmaz")
    with pytest.raises(R.KayitHatasi):
        database.itp_guncelle_yaz(c, kid, 0, yap, "ali", "tablet")
    assert (satirlar(c), degisiklik(c)) == once
    assert database.itp_guncelle_yaz(c, kid, 0, lambda e: e, "ali", "tablet")[0] == 1   # kilit kalmadı


def test_masaustu_update_itp_islem_ici_yoldan(db):
    kid = db.add_itp(kayit(db))
    j = db.indeks("itp", kid)
    db.update_itp(j, dict(db.get_itp()[j], baslik=dict(db.get_itp()[j]["baslik"], proje="Q")),
                  anahtar=db.anahtar("itp", j))
    assert db.anahtar("itp", j) == (kid, 1) and db.get_itp()[j]["baslik"]["proje"] == "Q"
    with pytest.raises(database.CakismaHatasi):      # eski anahtarla yazma
        db.update_itp(j, db.get_itp()[j], anahtar=(kid, 0))


def _izle(c):
    komutlar = []
    c.set_trace_callback(lambda k: komutlar.append(k.strip().upper()))
    return komutlar


def _immediate_ilk_okumadan_once(komutlar):
    ilk_select = next(i for i, k in enumerate(komutlar) if k.startswith("SELECT"))
    ilk_begin = next(i for i, k in enumerate(komutlar) if k.startswith("BEGIN"))
    return komutlar[ilk_begin] == "BEGIN IMMEDIATE" and ilk_begin < ilk_select


def test_ekle_begin_immediate_ilk_okumadan_once(db):
    """Doğrulama DÜŞÜK-1: taze okuma ile yazma arasında başka bağlantı yazamasın (RESERVED kilit
    okumadan ÖNCE alınır; ertelenmiş BEGIN okuma sonrası yükseltmede kilitlenmeye düşer)."""
    c = baglanti()
    komutlar = _izle(c)
    database.itp_ekle_yaz(c, kayit(db), "ali", "tablet")
    assert _immediate_ilk_okumadan_once(komutlar), komutlar


def test_guncelle_begin_immediate_ilk_okumadan_once(db):
    kid = db.add_itp(kayit(db))
    c = baglanti()
    komutlar = _izle(c)
    database.itp_guncelle_yaz(c, kid, 0, lambda e: e, "ali", "tablet")
    assert _immediate_ilk_okumadan_once(komutlar), komutlar


# ── Plan 5d-3 §3.3: yeni rev ve silme işlem içinde, taze okumayla ──
def _onayla(db, kid):
    j = db.indeks("itp", kid)
    db.update_itp(j, R.onayla(db.get_itp()[j], "01.12.2026", "", "ali", FIRMA),
                  anahtar=db.anahtar("itp", j))


def _rev(db, kid, rev=None):
    j = db.indeks("itp", kid)
    return R.yeni_rev(db.get_itp(), db.get_itp()[j], rev, firma=FIRMA,
                      musteriler=db.musteri_sozlugu())


def _son_degisiklikler(c, n):
    return c.execute("SELECT kaynak, kullanici, islem FROM degisiklikler ORDER BY id DESC LIMIT ?",
                     (n,)).fetchall()


def guvenlik(c):
    return c.execute("SELECT olay, kullanici, ip, yapan, ayrinti FROM guvenlik ORDER BY id").fetchall()


def test_rev_yaz_taslak_kaynak_kilitlenir_yeni_taslak_tek_islem(db):
    kid = db.add_itp(kayit(db))
    eski, yeni = _rev(db, kid)
    c = baglanti()
    once = degisiklik(c)
    yid = database.itp_rev_yaz(c, kid, 0, eski, yeni, "ali", "tablet")
    assert json.loads(satirlar(c, kid)[0][1])["durum"] == R.REVIZE
    v = json.loads(satirlar(c, yid)[0][1])
    assert (v["rev"], v["rev_sira"], v["durum"]) == ("1", 1, R.TASLAK)
    assert degisiklik(c) == once + 2
    assert _son_degisiklikler(c, 2) == [("tablet", "ali", "ekle"), ("tablet", "ali", "guncelle")]


def test_rev_yaz_kilitli_kaynak_dokunulmaz(db):
    kid = db.add_itp(kayit(db))
    _onayla(db, kid)
    eski, yeni = _rev(db, kid)
    assert eski is None
    c = baglanti()
    once = satirlar(c, kid)
    database.itp_rev_yaz(c, kid, 1, None, yeni, "ali", "tablet")
    assert satirlar(c, kid) == once and len(satirlar(c)) == 2


def test_rev_yaz_surum_farki_hicbir_sey_yazilmaz(db):
    kid = db.add_itp(kayit(db))
    eski, yeni = _rev(db, kid)
    c = baglanti()
    once = (satirlar(c), degisiklik(c))
    with pytest.raises(database.CakismaHatasi):
        database.itp_rev_yaz(c, kid, 3, eski, yeni, "ali", "tablet")
    assert (satirlar(c), degisiklik(c)) == once


def test_rev_yaz_kilitli_kaynak_bayat_surum_cakisma(db):
    """Doğrulama DÜŞÜK-2: kilitli kaynak yazılmasa da sürümü işlem içinde denetlenir (arada başka
    cihaz kaydı değiştirdiyse — örn. müşteri bağlama — bayat görüntüyle rev açılmaz)."""
    kid = db.add_itp(kayit(db))
    _onayla(db, kid)
    __, yeni = _rev(db, kid)
    c = baglanti()
    veri = json.loads(satirlar(c, kid)[0][1])
    database.kayit_guncelle(c, "itp", kid, veri, 1, "veli", "masaustu")   # sürüm 1'den 2'ye
    once = (satirlar(c), degisiklik(c))
    with pytest.raises(database.CakismaHatasi):
        database.itp_rev_yaz(c, kid, 1, None, yeni, "ali", "tablet")
    assert (satirlar(c), degisiklik(c)) == once


def test_rev_yaz_kurallar_taze_listeyle(db):
    """Kilitli kaynakta sürüm değişmez: arada başka cihaz rev açtıysa yalnız taze liste yakalar."""
    kid = db.add_itp(kayit(db))
    _onayla(db, kid)
    __, yeni = _rev(db, kid)
    database.itp_rev_yaz(baglanti(), kid, 1, None, yeni, "veli", "tablet")
    c = baglanti()
    once = (satirlar(c), degisiklik(c))
    with pytest.raises(R.KayitHatasi):
        database.itp_rev_yaz(c, kid, 1, None, yeni, "ali", "tablet")
    assert (satirlar(c), degisiklik(c)) == once


def test_rev_yaz_bolunmez_ikinci_adim_duserse_kaynak_kilitlenmez(db, monkeypatch):
    kid = db.add_itp(kayit(db))
    eski, yeni = _rev(db, kid)
    c = baglanti()
    once = (satirlar(c), degisiklik(c))

    def bozuk(*a, **k):
        raise database.sqlite3.OperationalError("disk dolu")
    monkeypatch.setattr(database, "_ekle_ic", bozuk)
    with pytest.raises(database.VeritabaniHatasi):
        database.itp_rev_yaz(c, kid, 0, eski, yeni, "ali", "tablet")
    assert (satirlar(c), degisiklik(c)) == once


def test_rev_yaz_musteri_arada_pasiflesirse_yazma_yok(db):
    kid = db.add_itp(kayit(db))
    eski, yeni = _rev(db, kid)
    j = db.indeks("musteri", db.musteri_kid)
    db.update_musteri(j, dict(db.get_musteri()[j], durum="pasif"))
    c = baglanti()
    once = (satirlar(c), degisiklik(c))
    with pytest.raises(R.KayitHatasi, match="pasif"):
        database.itp_rev_yaz(c, kid, 0, eski, yeni, "ali", "tablet")
    assert (satirlar(c), degisiklik(c)) == once


def test_rev_yaz_ve_sil_begin_immediate_ilk_okumadan_once(db):
    kid = db.add_itp(kayit(db))
    eski, yeni = _rev(db, kid)
    c = baglanti()
    komutlar = _izle(c)
    yid = database.itp_rev_yaz(c, kid, 0, eski, yeni, "ali", "tablet")
    assert _immediate_ilk_okumadan_once(komutlar), komutlar
    c2 = baglanti()
    komutlar = _izle(c2)
    database.itp_sil_yaz(c2, yid, 0, "duzenleyici", "", "ali", "tablet", ip="1.2.3.4")
    assert _immediate_ilk_okumadan_once(komutlar), komutlar


def test_sil_taslak_tek_degisiklik_olay_yok(db):
    kid = db.add_itp(kayit(db))
    c = baglanti()
    once = (degisiklik(c), guvenlik(c))
    database.itp_sil_yaz(c, kid, 0, "duzenleyici", "", "ali", "tablet", ip="1.2.3.4")
    assert satirlar(c, kid) == [] and degisiklik(c) == once[0] + 1
    assert _son_degisiklikler(c, 1) == [("tablet", "ali", "sil")] and guvenlik(c) == once[1]


@pytest.mark.parametrize("rol, gerekce, hata", [
    ("duzenleyici", "neden", R.YetkiYok), ("okuyucu", "neden", R.YetkiYok),
    ("yonetici", "   ", R.KayitHatasi)])
def test_sil_kilitli_rol_ve_gerekce_islem_icinde(db, rol, gerekce, hata):
    kid = db.add_itp(kayit(db))
    _onayla(db, kid)
    c = baglanti()
    once = (satirlar(c), degisiklik(c), guvenlik(c))
    with pytest.raises(hata) as h:
        database.itp_sil_yaz(c, kid, 1, rol, gerekce, "ali", "tablet", ip="1.2.3.4")
    assert isinstance(h.value, R.YetkiYok) is (hata is R.YetkiYok)
    assert (satirlar(c), degisiklik(c), guvenlik(c)) == once


def test_sil_taslak_okuyucu_reddedilir(db):
    kid = db.add_itp(kayit(db))
    with pytest.raises(R.YetkiYok):
        database.itp_sil_yaz(baglanti(), kid, 0, "okuyucu", "", "ayse", "tablet")


def test_sil_kilitli_yonetici_olay_ip_li_ayni_islemde(db):
    kid = db.add_itp(kayit(db))
    _onayla(db, kid)
    c = baglanti()
    once = guvenlik(c)
    database.itp_sil_yaz(c, kid, 1, "yonetici", " müşteri iptal etti ", "admin", "tablet",
                         ip="10.0.0.5")
    assert satirlar(c, kid) == []
    assert guvenlik(c) == once + [("itp_kilitli_sil", "KP-1 Rev.0", "10.0.0.5", "admin",
                                   "müşteri iptal etti")]


def test_sil_kilitli_olay_yazilamazsa_silme_geri_alinir(db, monkeypatch):
    kid = db.add_itp(kayit(db))
    _onayla(db, kid)
    c = baglanti()
    once = (satirlar(c), degisiklik(c))

    def bozuk(*a, **k):
        raise database.sqlite3.OperationalError("olay yazılamadı")
    monkeypatch.setattr(database.kimlik, "_olay", bozuk)
    with pytest.raises(database.VeritabaniHatasi):
        database.itp_sil_yaz(c, kid, 1, "yonetici", "neden", "admin", "tablet", ip="1.1.1.1")
    assert (satirlar(c), degisiklik(c)) == once


def test_sil_surum_farki_409(db):
    kid = db.add_itp(kayit(db))
    with pytest.raises(database.CakismaHatasi):
        database.itp_sil_yaz(baglanti(), kid, 4, "duzenleyici", "", "ali", "tablet")
    assert len(satirlar(baglanti(), kid)) == 1


def test_masaustu_yeni_rev_bayat_bellekle_ikinci_rev_acilamaz(db):
    """V-5d2-6 tamamlandı: Database.itp_yeni_rev kuralları işlem içinde taze listeyle denetler."""
    kid = db.add_itp(kayit(db))
    _onayla(db, kid)
    __, yeni = _rev(db, kid)
    database.itp_rev_yaz(baglanti(), kid, 1, None, yeni, "veli", "tablet")   # tablet arada açtı
    db.disaridan_degisti = lambda: False            # yoklama penceresini kaçırmış masaüstü
    j = db.indeks("itp", kid)
    with pytest.raises(R.KayitHatasi):
        db.itp_yeni_rev(j, None, yeni, anahtar=(kid, 1))
    assert len(satirlar(db._c)) == 2


def test_masaustu_delete_itp_islem_ici_yoldan(db, monkeypatch):
    cagri = []
    asil = database.itp_sil_yaz
    monkeypatch.setattr(database, "itp_sil_yaz", lambda *a, **k: cagri.append(a) or asil(*a, **k))
    kid = db.add_itp(kayit(db))
    db.delete_itp(db.indeks("itp", kid), anahtar=(kid, 0))
    assert len(cagri) == 1 and db.get_itp() == [] and satirlar(db._c) == []
    kid = db.add_itp(kayit(db, "KP-2"))
    _onayla(db, kid)
    db.delete_itp(db.indeks("itp", kid), anahtar=(kid, 1), gerekce="iptal")
    assert len(cagri) == 2 and db.get_itp() == []
    assert guvenlik(db._c)[-1][:2] == ("itp_kilitli_sil", "KP-2 Rev.0")
