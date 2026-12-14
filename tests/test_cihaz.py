# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""app/cihaz.py: tablet cihaz eşleme (spec 2026-11-26) — talep, onay/ret, kaldırma, 30 gün,
5 talep sınırı, bekleme jetonu, yalnız özet saklama, iki Yönetici yarışı. Qt'siz."""
import sqlite3
import threading

import pytest

from app import cihaz as CZ
from app import kimlik as K

SIFRE = "Guclu-Sifre-1"
T0 = 1_000_000.0
ANAHTAR = "A" * 43
ANAHTAR2 = "B" * 43


@pytest.fixture
def c(tmp_path):
    c = sqlite3.connect(str(tmp_path / "k.db"))
    K.sema_kur(c)
    c.commit()
    K.kullanici_ekle(c, "admin", SIFRE, K.YONETICI, yapan=None)
    K.kullanici_ekle(c, "admin2", SIFRE, K.YONETICI, yapan=None)
    K.kullanici_ekle(c, "ali", SIFRE, K.DUZENLEYICI, yapan="admin")
    return c


def kul(c, ad="ali"):
    return K.giris(c, ad, SIFRE, ip="10.0.0.5", simdi=T0)


def talep(c, ad="ali", anahtar=ANAHTAR, simdi=T0, cihaz_adi="Android · Chrome"):
    return CZ.giris_sonrasi(c, kul(c, ad), anahtar, cihaz_adi, "10.0.0.5", simdi=simdi)


def cid(c, ad="ali", anahtar=ANAHTAR):
    return c.execute("SELECT c.id FROM cihazlar c JOIN kullanicilar k ON k.id = c.kullanici_id "
                     "WHERE k.ad = ? AND c.cihaz_ozet = ?", (ad, CZ._ozet(anahtar))).fetchone()[0]


def olaylar(c):
    return [r[0] for r in c.execute("SELECT olay FROM guvenlik ORDER BY id")]


def onayla(c, ad="ali", anahtar=ANAHTAR, simdi=T0):
    durum, s = talep(c, ad, anahtar, simdi=simdi)
    assert durum == CZ.BEKLIYOR
    CZ.karar_ver(c, cid(c, ad, anahtar), s["kod"], True, "admin", simdi=simdi)
    return s


# ── anahtar biçimi ──────────────────────────────────────────────────
@pytest.mark.parametrize("a, gecerli", [("A" * 16, True), ("a-_9" * 32, True), ("A" * 15, False),
                                        ("A" * 129, False), ("A" * 20 + "=", False), (None, False),
                                        (12345678901234567, False), ("Ç" * 20, False)])
def test_anahtar_bicimi(a, gecerli):
    assert CZ.anahtar_gecerli(a) is gecerli


# ── talep ───────────────────────────────────────────────────────────
def test_yeni_cihaz_talep_olusur_kod_ve_bekleme(c):
    durum, s = talep(c)
    assert durum == CZ.BEKLIYOR
    assert len(s["kod"]) == 6 and s["kod"].isdigit() and s["gecerlilik_sn"] == 600
    assert len(s["bekleme"]) >= 40
    r = c.execute("SELECT durum, kod, ad, ip, bekleme_bitis FROM cihazlar").fetchone()
    assert r == ("bekliyor", s["kod"], "Android · Chrome", "10.0.0.5", T0 + 600)
    assert olaylar(c)[-1] == "cihaz_onay_talebi"
    assert c.execute("SELECT COUNT(*) FROM oturumlar").fetchone()[0] == 0


def test_anahtar_ve_bekleme_jetonu_duz_metin_saklanmaz(c):
    __, s = talep(c)
    dokum = "\n".join(c.iterdump())
    assert ANAHTAR not in dokum and s["bekleme"] not in dokum
    assert CZ._ozet(ANAHTAR) in dokum


def test_yanlis_sifrede_talep_olusmaz(c):
    with pytest.raises(K.GirisHatasi):
        K.giris(c, "ali", "yanlis-sifre", ip="10.0.0.5", simdi=T0)
    assert c.execute("SELECT COUNT(*) FROM cihazlar").fetchone()[0] == 0


def test_bicimsiz_anahtar_hata(c):
    with pytest.raises(CZ.CihazHatasi):
        CZ.giris_sonrasi(c, kul(c), "kisa", "", "10.0.0.5", simdi=T0)
    assert c.execute("SELECT COUNT(*) FROM cihazlar").fetchone()[0] == 0


def test_cihaz_adi_kirpilir_ve_kontrol_karakteri_atilir(c):
    talep(c, cihaz_adi="x\n\x00" + "y" * 200)
    ad = c.execute("SELECT ad FROM cihazlar").fetchone()[0]
    assert len(ad) == CZ.AD_SINIRI and "\n" not in ad and "\x00" not in ad


def test_onayli_cihaz_dogrudan_oturum_acar_ve_son_kullanim_guncellenir(c):
    onayla(c)
    durum, jeton = talep(c, simdi=T0 + 100)
    assert durum == CZ.ONAYLI
    assert K.oturum_dogrula(c, jeton, simdi=T0 + 101).ad == "ali"
    assert c.execute("SELECT cihaz FROM oturumlar").fetchone()[0] == f"cihaz:{cid(c)}"
    assert c.execute("SELECT son_kullanim FROM cihazlar").fetchone()[0] == T0 + 100


def test_ayni_tablete_ikinci_kullanici_ayri_esleme(c):
    onayla(c, "ali")
    durum, __ = talep(c, "admin")                 # K3: Yönetici dahil herkesin yeni cihazı onay ister
    assert durum == CZ.BEKLIYOR
    assert c.execute("SELECT COUNT(*) FROM cihazlar").fetchone()[0] == 2


def test_otuz_gun_kullanilmayan_cihaz_yeniden_onay_ister(c):
    onayla(c)
    assert talep(c, simdi=T0 + 29 * 86400)[0] == CZ.ONAYLI      # son_kullanim yenilendi
    assert talep(c, simdi=T0 + 58 * 86400)[0] == CZ.ONAYLI
    durum, __ = talep(c, simdi=T0 + 89 * 86400)                  # 31 gün sonra
    assert durum == CZ.BEKLIYOR
    assert [s["durum"] for s in CZ.liste(c, simdi=T0 + 89 * 86400)] == ["bekliyor"]


def test_liste_otuz_gunu_gecmis_onayliyi_suresi_doldu_gosterir(c):
    onayla(c)
    assert [s["durum"] for s in CZ.liste(c, simdi=T0 + 10)] == ["onayli"]
    assert [s["durum"] for s in CZ.liste(c, simdi=T0 + 31 * 86400)] == ["suresi_doldu"]
    assert c.execute("SELECT COUNT(*) FROM cihazlar").fetchone()[0] == 1   # silinmez


def test_bes_talep_siniri_en_eski_silinir(c):
    kodlar = []
    for i in range(6):
        kodlar.append(talep(c, anahtar=f"{i}" * 20, simdi=T0 + 60 * i)[1]["kod"])   # V-CE-18: 60 sn ara
    kalan = [r[0] for r in c.execute("SELECT olusturma FROM cihazlar WHERE durum = 'bekliyor' "
                                     "ORDER BY olusturma")]
    assert kalan == [T0 + 60 * i for i in range(1, 6)]


def test_bes_talep_siniri_onayli_cihazlari_silmez(c):
    onayla(c)
    for i in range(6):
        talep(c, anahtar=f"{i}" * 20, simdi=T0 + 60 * (i + 1) + 1)   # 60 sn aralık (V-CE-18 a)
    assert c.execute("SELECT COUNT(*) FROM cihazlar WHERE durum = 'onayli'").fetchone()[0] == 1


def test_reddedilen_yeniden_talep_acabilir(c):
    __, s = talep(c)
    CZ.karar_ver(c, cid(c), s["kod"], False, "admin", simdi=T0)
    durum, s2 = talep(c, simdi=T0 + CZ.RET_BEKLEME_SN)          # V-CE-18 (b): 15 dk sonra
    assert durum == CZ.BEKLIYOR and c.execute("SELECT durum FROM cihazlar").fetchone()[0] == "bekliyor"
    assert olaylar(c).count("cihaz_onay_talebi") == 2


# ── bekleme ucu ─────────────────────────────────────────────────────
def test_bekleme_bekliyor_sonra_onayli_oturum_bir_kez(c):
    __, s = talep(c)
    assert CZ.bekleme_sorgula(c, s["bekleme"], simdi=T0 + 1) == {"durum": "bekliyor"}
    CZ.karar_ver(c, cid(c), s["kod"], True, "admin", simdi=T0 + 2)
    r = CZ.bekleme_sorgula(c, s["bekleme"], simdi=T0 + 3)
    assert r["durum"] == "onayli" and r["kullanici"].ad == "ali"
    assert K.oturum_dogrula(c, r["jeton"], simdi=T0 + 4).ad == "ali"
    assert CZ.bekleme_sorgula(c, s["bekleme"], simdi=T0 + 5) is None      # jeton tek kullanımlık


def test_bekleme_reddedildi_bir_kez_sonra_none(c):
    __, s = talep(c)
    CZ.karar_ver(c, cid(c), s["kod"], False, "admin", simdi=T0 + 1)
    assert CZ.bekleme_sorgula(c, s["bekleme"], simdi=T0 + 2) == {"durum": "reddedildi"}
    assert CZ.bekleme_sorgula(c, s["bekleme"], simdi=T0 + 3) is None
    assert c.execute("SELECT COUNT(*) FROM oturumlar").fetchone()[0] == 0


@pytest.mark.parametrize("jeton", ["", None, "uydurma", 5])
def test_bekleme_bilinmeyen_none(c, jeton):
    talep(c)
    assert CZ.bekleme_sorgula(c, jeton, simdi=T0 + 1) is None


def test_bekleme_suresi_dolunca_none_ve_onaylanamaz(c):
    __, s = talep(c)
    assert CZ.bekleme_sorgula(c, s["bekleme"], simdi=T0 + 601) is None
    with pytest.raises(CZ.TalepSuresiDoldu):
        CZ.karar_ver(c, cid(c), s["kod"], True, "admin", simdi=T0 + 601)
    assert CZ.bekleyenler(c, simdi=T0 + 601) == []
    assert [x["durum"] for x in CZ.liste(c, simdi=T0 + 601)] == ["talep_suresi_doldu"]


def test_pasif_kullanicida_onay_oturum_acmaz(c):
    __, s = talep(c)
    CZ.karar_ver(c, cid(c), s["kod"], True, "admin", simdi=T0 + 1)
    c.execute("UPDATE kullanicilar SET aktif = 0 WHERE ad = 'ali'")
    c.commit()
    assert CZ.bekleme_sorgula(c, s["bekleme"], simdi=T0 + 2) is None
    assert c.execute("SELECT COUNT(*) FROM oturumlar").fetchone()[0] == 0


def test_kalici_kilitli_kullanicida_onay_oturum_acmaz(c):
    __, s = talep(c)
    CZ.karar_ver(c, cid(c), s["kod"], True, "admin", simdi=T0 + 1)
    c.execute("UPDATE kullanicilar SET kalici_kilit = 1 WHERE ad = 'ali'")
    c.commit()
    assert CZ.bekleme_sorgula(c, s["bekleme"], simdi=T0 + 2) is None


def test_sifre_sifirlaninca_bekleyen_talebin_jetonu_gecersiz(c):
    __, s = talep(c)
    K.sifre_sifirla(c, "ali", "Yeni-Sifre-123", yapan="admin")
    assert CZ.bekleme_sorgula(c, s["bekleme"], simdi=T0 + 1) is None
    with pytest.raises(CZ.TalepSuresiDoldu):
        CZ.karar_ver(c, cid(c), s["kod"], True, "admin", simdi=T0 + 1)


# ── karar ───────────────────────────────────────────────────────────
def test_onay_yazar_olay_ve_alanlar(c):
    __, s = talep(c)
    CZ.karar_ver(c, cid(c), s["kod"], True, "admin", simdi=T0 + 7, kaynak="masaüstü")
    r = c.execute("SELECT durum, onay_zamani, onaylayan FROM cihazlar").fetchone()
    assert r == ("onayli", T0 + 7, "admin")
    assert olaylar(c)[-1] == "cihaz_onaylandi"


def test_ret_olay(c):
    __, s = talep(c)
    CZ.karar_ver(c, cid(c), s["kod"], False, "admin", simdi=T0 + 7)
    assert c.execute("SELECT durum, onaylayan FROM cihazlar").fetchone() == ("reddedildi", "admin")
    assert olaylar(c)[-1] == "cihaz_reddedildi"


def test_kod_uyusmazligi_yazmaz(c):
    __, s = talep(c)
    yanlis = "000000" if s["kod"] != "000000" else "111111"
    with pytest.raises(CZ.KodUyusmuyor):
        CZ.karar_ver(c, cid(c), yanlis, True, "admin", simdi=T0 + 1)
    assert c.execute("SELECT durum FROM cihazlar").fetchone()[0] == "bekliyor"


def test_yeniden_talepte_eski_kodla_onay_olmaz(c):
    __, s1 = talep(c)
    __, s2 = talep(c, simdi=T0 + CZ.TALEP_ARALIGI_SN)
    if s1["kod"] == s2["kod"]:
        pytest.skip("rastgele kod çakıştı")
    with pytest.raises(CZ.KodUyusmuyor):
        CZ.karar_ver(c, cid(c), s1["kod"], True, "admin", simdi=T0 + 6)


def test_karar_verilmis_talep_ikinci_kez_yazilmaz(c):
    __, s = talep(c)
    CZ.karar_ver(c, cid(c), s["kod"], True, "admin", simdi=T0 + 1)
    with pytest.raises(CZ.KararVerilmis) as h:
        CZ.karar_ver(c, cid(c), s["kod"], False, "admin2", simdi=T0 + 2)
    assert h.value.durum == "onayli"
    assert c.execute("SELECT durum, onaylayan FROM cihazlar").fetchone() == ("onayli", "admin")


def test_olmayan_talep(c):
    with pytest.raises(CZ.TalepYok):
        CZ.karar_ver(c, 999, "123456", True, "admin", simdi=T0)


def test_iki_yonetici_yarisi_tek_karar(c, tmp_path):
    __, s = talep(c)
    hedef = cid(c)
    sonuc, engel = [], threading.Barrier(2)

    def karar(onay, yapan):
        b = sqlite3.connect(str(tmp_path / "k.db"), timeout=5)
        engel.wait()
        try:
            CZ.karar_ver(b, hedef, s["kod"], onay, yapan, simdi=T0 + 1)
            sonuc.append(("tamam", yapan))
        except CZ.KararVerilmis:
            sonuc.append(("zaten", yapan))
        finally:
            b.close()
    ts = [threading.Thread(target=karar, args=a) for a in ((True, "admin"), (False, "admin2"))]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert sorted(x[0] for x in sonuc) == ["tamam", "zaten"]
    kazanan = next(y for x, y in sonuc if x == "tamam")
    assert c.execute("SELECT onaylayan FROM cihazlar").fetchone()[0] == kazanan
    assert sum(o in ("cihaz_onaylandi", "cihaz_reddedildi") for o in olaylar(c)) == 1


# ── kaldırma ────────────────────────────────────────────────────────
def test_kaldirinca_oturumlar_silinir_ve_olay(c):
    onayla(c)
    __, jeton = talep(c, simdi=T0 + 1)
    onayla(c, "admin", ANAHTAR2)
    __, jeton2 = talep(c, "admin", ANAHTAR2, simdi=T0 + 1)
    CZ.kaldir(c, cid(c), "admin")
    assert K.oturum_dogrula(c, jeton, simdi=T0 + 2) is None
    assert K.oturum_dogrula(c, jeton2, simdi=T0 + 2).ad == "admin"    # başka cihaz etkilenmez
    assert c.execute("SELECT COUNT(*) FROM cihazlar").fetchone()[0] == 1
    assert olaylar(c)[-1] == "cihaz_kaldirildi"
    assert talep(c, simdi=T0 + 3)[0] == CZ.BEKLIYOR                  # yeniden onay ister


def test_kaldir_olmayan(c):
    with pytest.raises(CZ.TalepYok):
        CZ.kaldir(c, 999, "admin")


# ── listeler ────────────────────────────────────────────────────────
def test_bekleyenler_listesi(c):
    __, s = talep(c)
    talep(c, "admin", ANAHTAR2)
    b = CZ.bekleyenler(c, simdi=T0 + 1)
    assert [(x["kullanici"], x["rol"]) for x in b] == [("ali", K.DUZENLEYICI), ("admin", K.YONETICI)]
    assert b[0]["kod"] == s["kod"] and b[0]["ad"] == "Android · Chrome" and b[0]["ip"] == "10.0.0.5"
    assert "cihaz_ozet" not in b[0] and "bekleme_ozet" not in b[0]


def test_kod_bicimi():
    assert CZ.kod_goster("482913") == "482 913"


# ── şema 9 göçü (database) ──────────────────────────────────────────
from app import database  # noqa: E402


@pytest.fixture
def klasor(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(database, "DATA_FILE", str(tmp_path / "data" / "data.json"))
    monkeypatch.setattr(database, "BACKUP_DIR", str(tmp_path / "yedek"))
    return tmp_path


def sema8_yap(klasor, kullanici=True):
    """Şema 8 benzetimi: cihazlar tablosu yok; (isteğe bağlı) kullanıcı + açık tablet oturumu."""
    db = database.Database()
    if kullanici:
        K.kullanici_ekle(db._c, "ali", SIFRE, K.DUZENLEYICI, yapan=None)
        K.oturum_ac(db._c, K.giris(db._c, "ali", SIFRE, ip="10.0.0.5"), cihaz="tablet 10.0.0.5")
    db._c.execute("DROP TABLE cihazlar")
    db._c.execute("PRAGMA user_version = 8")
    db._c.commit()
    db._c.close()


def test_sema8_dosyasi_9a_yukseltilir_oturumlar_silinir_yedek_ozet_bir_kez(klasor):
    sema8_yap(klasor)
    db = database.Database()
    assert db._c.execute("PRAGMA user_version").fetchone()[0] == database.SEMA_SURUMU
    assert db._c.execute("SELECT COUNT(*) FROM oturumlar").fetchone()[0] == 0
    assert db._c.execute("SELECT COUNT(*) FROM cihazlar").fetchone()[0] == 0
    yedek = list((klasor / "yedek").glob("kalite_SEMA8_YEDEK_*.db"))
    assert len(yedek) == 1
    with sqlite3.connect(yedek[0]) as y:                      # yedek göçten önceki hal
        assert y.execute("SELECT COUNT(*) FROM oturumlar").fetchone()[0] == 1
    assert db.cihaz_goc_ozeti is True
    db._c.close()
    db2 = database.Database()
    assert db2.cihaz_goc_ozeti is False                       # ikinci açılış: özet yok
    db2._c.close()


def test_kullanicisiz_eski_dosyada_ozet_yok(klasor):
    sema8_yap(klasor, kullanici=False)
    db = database.Database()
    assert db._c.execute("PRAGMA user_version").fetchone()[0] == database.SEMA_SURUMU and db.cihaz_goc_ozeti is False
    db._c.close()


def test_taze_kurulumda_cihazlar_tablosu_ve_ozet_yok(klasor):
    db = database.Database()
    assert db._c.execute("PRAGMA user_version").fetchone()[0] == database.SEMA_SURUMU
    assert db._c.execute("SELECT COUNT(*) FROM cihazlar").fetchone()[0] == 0
    assert db.cihaz_goc_ozeti is False
    db._c.close()


def test_sema9_gocu_hata_verirse_geri_alinir(klasor, monkeypatch):
    sema8_yap(klasor)
    gercek = database._cihaz_gocu

    def bozuk(c):
        gercek(c)
        raise sqlite3.OperationalError("disk dolu")
    monkeypatch.setattr(database, "_cihaz_gocu", bozuk)
    with pytest.raises(database.VeritabaniHatasi):
        database.Database()
    with sqlite3.connect(klasor / "data" / "kalite.db") as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == 8
        assert c.execute("SELECT COUNT(*) FROM oturumlar").fetchone()[0] == 1


# ── doğrulama Y-1 / D-1 / D-2 (2026-11-26) ──────────────────────────
@pytest.mark.parametrize("kotu", ['<img src="file://192.168.1.99/s/a.png">', "<h1>KOD 111 111</h1>",
                                  "a&amp;b\"c'd`e<>", "x<b>y"])
def test_cihaz_adi_beyaz_liste_etiket_karakteri_saklanmaz(c, kotu):
    """Y-1: tabletten gelen ad Qt'de zengin metin sanılmasın: < > & " ' ` hiç saklanmaz."""
    talep(c, cihaz_adi=kotu)
    ad = c.execute("SELECT ad FROM cihazlar").fetchone()[0]
    assert not set(ad) & set("<>&\"'`")


def test_cihaz_adi_olagan_karakterler_korunur(c):
    talep(c, cihaz_adi="Android tablet · Chrome (Samsung SM-X200) v1.2/3_4")
    assert c.execute("SELECT ad FROM cihazlar").fetchone()[0] ==         "Android tablet · Chrome (Samsung SM-X200) v1.2/3_4"


def test_karardan_sonra_kod_silinir(c):
    """D-1: kod yalnız bekleyen talepte durur."""
    onayla(c)
    assert c.execute("SELECT kod FROM cihazlar").fetchone()[0] == ""


def test_onayli_cihazda_dogrudan_giriste_eski_bekleme_jetonu_silinir(c):
    """D-2: onaydan sonra yoklamadan önce yeniden giriş: eski bekleme jetonu ikinci oturum açamaz."""
    onayla(c)
    durum, jeton = CZ.giris_sonrasi(c, kul(c), ANAHTAR, "x", "1.2.3.4", simdi=T0 + 5)
    assert durum == CZ.ONAYLI
    assert c.execute("SELECT bekleme_ozet FROM cihazlar").fetchone()[0] is None


# ── V-CE-18 (varsayım 2026-11-26): talep seli ───────────────────────
def test_talep_araligi_ve_ret_beklemesi_sabitleri():
    assert CZ.TALEP_ARALIGI_SN == 60 and CZ.RET_BEKLEME_SN == 15 * 60


def test_altmis_sn_icinde_ayni_cihaz_ayni_talebi_alir(c):
    __, s1 = talep(c)
    durum, s2 = talep(c, simdi=T0 + 30)
    assert durum == CZ.BEKLIYOR and s2["kod"] == s1["kod"] and s2["bekleme"] != s1["bekleme"]
    assert s2["gecerlilik_sn"] == 570                         # süre uzamaz
    r = c.execute("SELECT COUNT(*), olusturma, bekleme_bitis FROM cihazlar").fetchone()
    assert r == (1, T0, T0 + 600)                             # aynı talep: masaüstünde yeni pencere yok
    assert olaylar(c).count("cihaz_onay_talebi") == 1
    assert CZ.bekleme_sorgula(c, s1["bekleme"], simdi=T0 + 31) is None     # eski jeton geçersiz
    assert CZ.bekleme_sorgula(c, s2["bekleme"], simdi=T0 + 31) == {"durum": "bekliyor"}
    CZ.karar_ver(c, cid(c), s1["kod"], True, "admin", simdi=T0 + 32)
    assert CZ.bekleme_sorgula(c, s2["bekleme"], simdi=T0 + 33)["durum"] == "onayli"


def test_altmis_sn_sonra_yeni_talep_acilir(c):
    talep(c)
    durum, __ = talep(c, simdi=T0 + 60)
    assert durum == CZ.BEKLIYOR
    assert c.execute("SELECT olusturma FROM cihazlar").fetchone()[0] == T0 + 60
    assert olaylar(c).count("cihaz_onay_talebi") == 2


def test_altmis_sn_icinde_baska_cihaz_talep_acamaz(c):
    talep(c)
    with pytest.raises(CZ.TalepBekle) as h:
        talep(c, anahtar=ANAHTAR2, simdi=T0 + 10)
    assert h.value.kalan_sn == 50 and "50 sn" in str(h.value)
    assert c.execute("SELECT COUNT(*) FROM cihazlar").fetchone()[0] == 1
    assert olaylar(c).count("cihaz_onay_talebi") == 1
    assert talep(c, anahtar=ANAHTAR2, simdi=T0 + 60)[0] == CZ.BEKLIYOR


def test_talep_araligi_kullanici_basina(c):
    talep(c)
    assert talep(c, "admin", ANAHTAR2, simdi=T0 + 1)[0] == CZ.BEKLIYOR


def test_onaylanan_ve_jetonu_dusen_talep_de_araliga_sayilir(c):
    """ORTA-1 (2026-11-27): 60 sn, talebin durumundan bağımsız (önceki davranış: onaylanan / jetonu
    düşen talep sayılmıyordu)."""
    onayla(c)
    with pytest.raises(CZ.TalepBekle):
        talep(c, anahtar=ANAHTAR2, simdi=T0 + 5)
    assert talep(c, anahtar=ANAHTAR2, simdi=T0 + 60)[0] == CZ.BEKLIYOR
    K.sifre_degistir(c, "ali", SIFRE, "Yeni-Sifre-123")      # V-CE-3: bekleyen jetonlar düşer
    with pytest.raises(CZ.TalepBekle):
        CZ.giris_sonrasi(c, K.giris(c, "ali", "Yeni-Sifre-123", simdi=T0 + 61), "C" * 43, "x",
                         "10.0.0.5", simdi=T0 + 61)
    durum, __ = CZ.giris_sonrasi(c, K.giris(c, "ali", "Yeni-Sifre-123", simdi=T0 + 120), "C" * 43, "x",
                                 "10.0.0.5", simdi=T0 + 120)
    assert durum == CZ.BEKLIYOR


def test_reddedilen_cihaz_15_dk_talep_acamaz(c):
    __, s = talep(c)
    CZ.karar_ver(c, cid(c), s["kod"], False, "admin", simdi=T0 + 100)
    with pytest.raises(CZ.TalepBekle) as h:
        talep(c, simdi=T0 + 160)
    assert h.value.kalan_sn == 840 and "14 dk" in str(h.value) and "reddedildi" in str(h.value)
    assert c.execute("SELECT durum FROM cihazlar").fetchone()[0] == "reddedildi"
    assert olaylar(c).count("cihaz_onay_talebi") == 1
    assert talep(c, simdi=T0 + 100 + 900)[0] == CZ.BEKLIYOR


def test_ret_beklemesi_yalniz_o_cihaz(c):
    __, s = talep(c)
    CZ.karar_ver(c, cid(c), s["kod"], False, "admin", simdi=T0 + 1)
    assert talep(c, anahtar=ANAHTAR2, simdi=T0 + 60)[0] == CZ.BEKLIYOR    # başka cihaz (60 sn sonra)
    assert talep(c, "admin", simdi=T0 + 3)[0] == CZ.BEKLIYOR              # aynı tablette başka kullanıcı


# ── V-CE-17 (varsayım 2026-11-26): kendi talebi tabletten onaylanamaz ──
def test_yonetici_kendi_talebine_tabletten_karar_veremez(c):
    onayla(c, "admin", ANAHTAR, simdi=T0 - 61)                         # admin'in onaylı tableti
    et = CZ.oturum_etiketi(cid(c, "admin", ANAHTAR))
    __, s = talep(c, "admin", ANAHTAR2)
    admin_id = c.execute("SELECT id FROM kullanicilar WHERE ad = 'admin'").fetchone()[0]
    for onay in (True, False):
        with pytest.raises(CZ.KendiTalebi) as h:
            CZ.karar_ver(c, cid(c, "admin", ANAHTAR2), s["kod"], onay, "admin", simdi=T0 + 1,
                         tablet_yapan_id=admin_id, tablet_cihaz=et)
        assert "masaüstü" in str(h.value)
    assert c.execute("SELECT durum FROM cihazlar WHERE id = ?",
                     (cid(c, "admin", ANAHTAR2),)).fetchone()[0] == "bekliyor"
    assert olaylar(c).count("cihaz_onaylandi") == 1 and "cihaz_reddedildi" not in olaylar(c)


def test_yonetici_kendi_talebini_masaustunden_ya_da_baska_yonetici_tabletten_onaylar(c):
    onayla(c, "admin2", "C" * 43, simdi=T0 - 61)                       # admin2'nin onaylı tableti
    et = CZ.oturum_etiketi(cid(c, "admin2", "C" * 43))
    __, s = talep(c, "admin", ANAHTAR2)
    admin2 = c.execute("SELECT id FROM kullanicilar WHERE ad = 'admin2'").fetchone()[0]
    CZ.karar_ver(c, cid(c, "admin", ANAHTAR2), s["kod"], True, "admin2", simdi=T0 + 1,
                 tablet_yapan_id=admin2, tablet_cihaz=et)
    __, s = talep(c, "admin", ANAHTAR, simdi=T0 + 61)
    CZ.karar_ver(c, cid(c, "admin", ANAHTAR), s["kod"], True, "admin", simdi=T0 + 62)  # masaüstü
    assert [r[0] for r in c.execute("SELECT durum FROM cihazlar")] == ["onayli"] * 3


def test_bekleyenlerde_kullanici_id(c):
    talep(c)
    ali = c.execute("SELECT id FROM kullanicilar WHERE ad = 'ali'").fetchone()[0]
    assert CZ.bekleyenler(c, simdi=T0 + 1)[0]["kullanici_id"] == ali


# ── V-CE-20 (varsayım 2026-11-26): şifre sıfırlama onaylı cihazları düşürür ──
def test_sifre_sifirlaninca_onayli_cihazlar_silinir_oturumlar_duser(c):
    onayla(c)
    __, jeton = talep(c, simdi=T0 + 1)
    onayla(c, "admin", ANAHTAR2, simdi=T0 + 2)
    __, s = talep(c, anahtar=ANAHTAR2, simdi=T0 + 61)                    # ali'nin bekleyen talebi
    K.sifre_sifirla(c, "ali", "Yeni-Sifre-123", yapan="admin")
    assert K.oturum_dogrula(c, jeton, simdi=T0 + 62) is None
    kalan = c.execute("SELECT k.ad, c.durum FROM cihazlar c JOIN kullanicilar k "
                      "ON k.id = c.kullanici_id ORDER BY c.id").fetchall()
    assert kalan == [("admin", "onayli"), ("ali", "bekliyor")]          # başkası etkilenmez
    r = c.execute("SELECT kullanici, yapan, ayrinti FROM guvenlik WHERE olay = 'cihaz_kaldirildi'"
                  ).fetchall()
    assert len(r) == 1 and r[0][:2] == ("ali", "admin") and "şifre sıfırlandı" in r[0][2]
    durum, __ = CZ.giris_sonrasi(c, K.giris(c, "ali", "Yeni-Sifre-123", simdi=T0 + 125), ANAHTAR, "x",
                                 "10.0.0.5", simdi=T0 + 125)
    assert durum == CZ.BEKLIYOR                                          # yeniden onay ister


def test_kendi_sifresini_degistirmek_onayli_cihazi_dusurmez(c):
    onayla(c)
    K.sifre_degistir(c, "ali", SIFRE, "Yeni-Sifre-123")
    assert c.execute("SELECT durum FROM cihazlar").fetchone()[0] == "onayli"
    durum, __ = CZ.giris_sonrasi(c, K.giris(c, "ali", "Yeni-Sifre-123", simdi=T0 + 5), ANAHTAR, "x",
                                 "10.0.0.5", simdi=T0 + 5)
    assert durum == CZ.ONAYLI
    assert "cihaz_kaldirildi" not in olaylar(c)


def test_ret_ya_da_onaydan_sonra_yeni_anahtarla_60_sn_dolmadan_talep_yok(c):
    """Doğrulama ORTA-1 (2026-11-27): cihaz anahtarı istemcide üretilir; ret sonrası anahtar
    değiştirilip hemen talep açılıyordu (masaüstüne sel). 60 sn, talebin durumundan bağımsız olarak
    kullanıcının son talep açılışından ölçülür."""
    __, s = talep(c)
    CZ.karar_ver(c, cid(c), s["kod"], False, "admin", simdi=T0 + 1)
    with pytest.raises(CZ.TalepBekle) as h:
        talep(c, anahtar=ANAHTAR2, simdi=T0 + 2)
    assert 57 <= h.value.kalan_sn <= 58
    assert talep(c, anahtar=ANAHTAR2, simdi=T0 + CZ.TALEP_ARALIGI_SN)[0] == CZ.BEKLIYOR
    # onaydan sonra da aynı kural
    __, s2 = talep(c, "admin", ANAHTAR2, simdi=T0)
    CZ.karar_ver(c, cid(c, "admin", ANAHTAR2), s2["kod"], True, "admin2", simdi=T0 + 1)
    with pytest.raises(CZ.TalepBekle):
        talep(c, "admin", "Z" * 43, simdi=T0 + 5)


# ── kod partisi C (2026-12-04): V-CE-15/22/27/28/29 ─────────────────
def _id(c, ad):
    return c.execute("SELECT id FROM kullanicilar WHERE ad = ?", (ad,)).fetchone()[0]


def _tablet(c, ad, anahtar, simdi):
    """ad kullanıcısının anahtar cihazı masaüstünden onaylanır; tablet oturum etiketi döner."""
    onayla(c, ad, anahtar, simdi=simdi)
    return CZ.oturum_etiketi(cid(c, ad, anahtar))


def _durum(c, ad="ali", anahtar=ANAHTAR):
    return c.execute("SELECT durum FROM cihazlar WHERE id = ?", (cid(c, ad, anahtar),)).fetchone()[0]


# V-CE-15: Yönetici kendi talebini yalnız masaüstünden onaylar (tablette onay da ret de yok)
def test_v_ce_15_kendi_talebi_tablette_red_masaustunde_onay(c):
    et = _tablet(c, "admin", ANAHTAR, T0)
    __, s = talep(c, "admin", ANAHTAR2, simdi=T0 + 61)
    for onay in (True, False):
        with pytest.raises(CZ.KendiTalebi):
            CZ.karar_ver(c, cid(c, "admin", ANAHTAR2), s["kod"], onay, "admin", simdi=T0 + 62,
                         tablet_yapan_id=_id(c, "admin"), tablet_cihaz=et)
    assert _durum(c, "admin", ANAHTAR2) == "bekliyor"
    CZ.karar_ver(c, cid(c, "admin", ANAHTAR2), s["kod"], True, "admin", simdi=T0 + 63)   # masaüstü
    assert _durum(c, "admin", ANAHTAR2) == "onayli"


# V-CE-27: talebi açan cihazdan (aynı cihaz anahtarı) talep onaylanamaz / reddedilemez
def test_v_ce_27_talebi_acan_cihazdan_karar_verilemez(c):
    et = _tablet(c, "admin2", ANAHTAR, T0)            # admin2'nin onaylı tableti: ANAHTAR
    __, s = talep(c, "ali", ANAHTAR, simdi=T0 + 1)     # ali aynı tabletten talep açar
    for onay in (True, False):
        with pytest.raises(CZ.AyniCihaz) as h:
            CZ.karar_ver(c, cid(c, "ali", ANAHTAR), s["kod"], onay, "admin2", simdi=T0 + 2,
                         tablet_yapan_id=_id(c, "admin2"), tablet_cihaz=et)
        assert "aynı cihaz" in str(h.value)
    assert _durum(c) == "bekliyor"
    assert "cihaz_onaylandi" not in olaylar(c)[-2:] and "cihaz_reddedildi" not in olaylar(c)
    et2 = _tablet(c, "admin2", ANAHTAR2, T0 + 61)      # başka tabletinden onaylar
    CZ.karar_ver(c, cid(c, "ali", ANAHTAR), s["kod"], True, "admin2", simdi=T0 + 62,
                 tablet_yapan_id=_id(c, "admin2"), tablet_cihaz=et2)
    assert _durum(c) == "onayli"


@pytest.mark.parametrize("etiket", [None, "", "cihaz:", "cihaz:999", "cihaz:abc", "yerel", "cihaz:-1"])
def test_v_ce_27_tablet_karari_gecerli_onayli_cihaz_ister(c, etiket):
    """Reddet varsayılan: tablet kararı, kararı verenin kendi onaylı cihazı belirlenemezse yazılmaz."""
    __, s = talep(c)
    with pytest.raises(CZ.KararYetkisiYok):
        CZ.karar_ver(c, cid(c), s["kod"], True, "admin2", simdi=T0 + 1,
                     tablet_yapan_id=_id(c, "admin2"), tablet_cihaz=etiket)
    assert _durum(c) == "bekliyor"


def test_v_ce_27_baskasinin_ya_da_onaysiz_cihaz_etiketi_gecmez(c):
    et_admin = _tablet(c, "admin", ANAHTAR2, T0)                       # admin'in cihazı
    __, s = talep(c, simdi=T0 + 1)
    with pytest.raises(CZ.KararYetkisiYok):                          # admin2 admin'in etiketiyle
        CZ.karar_ver(c, cid(c), s["kod"], True, "admin2", simdi=T0 + 2,
                     tablet_yapan_id=_id(c, "admin2"), tablet_cihaz=et_admin)
    __, s2 = talep(c, "admin2", "C" * 43, simdi=T0 + 3)              # admin2'nin bekleyen cihazı
    with pytest.raises(CZ.KararYetkisiYok):
        CZ.karar_ver(c, cid(c), s["kod"], True, "admin2", simdi=T0 + 4,
                     tablet_yapan_id=_id(c, "admin2"),
                     tablet_cihaz=CZ.oturum_etiketi(cid(c, "admin2", "C" * 43)))
    assert _durum(c) == "bekliyor"


# V-CE-22 D-5: rolü düşen / devre dışı / bilinmeyen kişi karar veremez (masaüstü de)
def test_d5_rolu_dusen_yonetici_masaustunden_karar_veremez(c):
    __, s = talep(c)
    K.rol_degistir(c, "admin2", K.DUZENLEYICI, yapan="admin")
    for onay in (True, False):
        with pytest.raises(CZ.KararYetkisiYok):
            CZ.karar_ver(c, cid(c), s["kod"], onay, "admin2", simdi=T0 + 1)
    assert _durum(c) == "bekliyor"


@pytest.mark.parametrize("yapan", ["sistem", "", None, "ali", "yok-boyle-biri"])
def test_d5_yonetici_olmayan_ya_da_bilinmeyen_yapan_reddedilir(c, yapan):
    __, s = talep(c)
    with pytest.raises(CZ.KararYetkisiYok):
        CZ.karar_ver(c, cid(c), s["kod"], True, yapan, simdi=T0 + 1)
    assert _durum(c) == "bekliyor"


def test_d5_devre_disi_ya_da_kalici_kilitli_yonetici_karar_veremez(c):
    __, s = talep(c)
    K.pasif_yap(c, "admin2", yapan="admin")
    with pytest.raises(CZ.KararYetkisiYok):
        CZ.karar_ver(c, cid(c), s["kod"], True, "admin2", simdi=T0 + 1)
    K.aktif_yap(c, "admin2", yapan="admin")
    c.execute("UPDATE kullanicilar SET kalici_kilit = 1 WHERE ad = 'admin2'")
    c.commit()
    with pytest.raises(CZ.KararYetkisiYok):
        CZ.karar_ver(c, cid(c), s["kod"], True, "admin2", simdi=T0 + 1)
    assert _durum(c) == "bekliyor"


def test_d5_tablet_yapan_id_ile_ad_uyusmazsa_reddedilir(c):
    et = _tablet(c, "admin2", ANAHTAR2, T0)
    __, s = talep(c, simdi=T0 + 1)
    with pytest.raises(CZ.KararYetkisiYok):
        CZ.karar_ver(c, cid(c), s["kod"], True, "admin", simdi=T0 + 2,
                     tablet_yapan_id=_id(c, "admin2"), tablet_cihaz=et)
    assert _durum(c) == "bekliyor"


def test_d5_karar_yetkisi_yardimcisi(c):
    assert CZ.karar_yetkisi(c, "admin") and not CZ.karar_yetkisi(c, "ali")
    assert not CZ.karar_yetkisi(c, "sistem") and not CZ.karar_yetkisi(c, None)
    K.rol_degistir(c, "admin2", K.OKUYUCU, yapan="admin")
    assert not CZ.karar_yetkisi(c, "admin2")


# V-CE-22 D-3: 202 alan (şifre doğru, cihaz onay bekliyor) giriş başarılı giriş olarak yazılmaz
def _sessiz_giris(c, ad="ali", simdi=T0):
    return K.giris(c, ad, SIFRE, ip="10.0.0.5", simdi=simdi, olay_yaz=False)


def test_d3_giris_olay_yaz_false_giris_olayi_yazmaz(c):
    once = len(olaylar(c))
    k = _sessiz_giris(c)
    assert k.ad == "ali" and len(olaylar(c)) == once


def test_d3_bekleyen_giris_ayri_olay_onaydan_sonra_giris(c):
    once = len(olaylar(c))
    durum, s = CZ.giris_sonrasi(c, _sessiz_giris(c), ANAHTAR, "x", "10.0.0.5", simdi=T0)
    assert durum == CZ.BEKLIYOR
    assert olaylar(c)[once:] == ["giris_onay_bekliyor", "cihaz_onay_talebi"]
    durum, __ = CZ.giris_sonrasi(c, _sessiz_giris(c, simdi=T0 + 5), ANAHTAR, "x", "10.0.0.5",
                                 simdi=T0 + 5)                        # aynı talep yeniden döner
    assert durum == CZ.BEKLIYOR and olaylar(c)[-1] == "giris_onay_bekliyor"
    CZ.karar_ver(c, cid(c), s["kod"], True, "admin", simdi=T0 + 6)
    assert "giris" not in olaylar(c)[once:]
    r = CZ.bekleme_sorgula(c, s["bekleme"], simdi=T0 + 6)
    assert r is None                                                  # eski jeton yenisiyle geçersiz


def test_d3_onaydan_sonra_oturum_acilinca_giris_olayi(c):
    once = len(olaylar(c))
    __, s = CZ.giris_sonrasi(c, _sessiz_giris(c), ANAHTAR, "x", "10.0.0.5", simdi=T0)
    CZ.karar_ver(c, cid(c), s["kod"], True, "admin", simdi=T0 + 1)
    r = CZ.bekleme_sorgula(c, s["bekleme"], simdi=T0 + 2)
    assert r["durum"] == CZ.ONAYLI
    yeni = c.execute("SELECT olay, kullanici, ip FROM guvenlik WHERE id > (SELECT MAX(id) - 1 FROM "
                     "guvenlik)").fetchall()
    assert yeni == [("giris", "ali", "10.0.0.5")]
    assert olaylar(c)[once:].count("giris") == 1
    durum, __ = CZ.giris_sonrasi(c, _sessiz_giris(c, simdi=T0 + 3), ANAHTAR, "x", "10.0.0.5",
                                 simdi=T0 + 3)                        # onaylı cihaz: doğrudan oturum
    assert durum == CZ.ONAYLI and olaylar(c)[-1] == "giris"


def test_d3_bekletilen_giris_ayri_olay_ve_kalici(c):
    __, s = CZ.giris_sonrasi(c, _sessiz_giris(c), ANAHTAR, "x", "10.0.0.5", simdi=T0)
    once = len(olaylar(c))
    with pytest.raises(CZ.TalepBekle):
        CZ.giris_sonrasi(c, _sessiz_giris(c, simdi=T0 + 2), ANAHTAR2, "x", "10.0.0.5", simdi=T0 + 2)
    assert olaylar(c)[once:] == ["giris_bekletildi"]                   # istisnaya rağmen yazıldı


# V-CE-22 D-4: tablette Vazgeç sunucudaki talebi iptal eder
def test_d4_bekleme_iptal_talebi_dusurur(c):
    __, s = talep(c)
    assert CZ.bekleme_iptal(c, s["bekleme"], "10.0.0.5", simdi=T0 + 5) is True
    assert CZ.bekleme_sorgula(c, s["bekleme"], simdi=T0 + 6) is None
    assert CZ.bekleyenler(c, simdi=T0 + 6) == []
    with pytest.raises(CZ.TalepSuresiDoldu):
        CZ.karar_ver(c, cid(c), s["kod"], True, "admin", simdi=T0 + 7)
    assert c.execute("SELECT kod, bekleme_ozet FROM cihazlar").fetchone() == ("", None)
    assert olaylar(c)[-1] == "cihaz_talep_iptal"
    assert CZ.bekleme_iptal(c, s["bekleme"], "10.0.0.5", simdi=T0 + 8) is False   # ikinci kez
    with pytest.raises(CZ.TalepBekle):                     # iptal talep aralığını sıfırlamaz (sel)
        talep(c, anahtar=ANAHTAR2, simdi=T0 + 10)
    durum, s2 = talep(c, simdi=T0 + CZ.TALEP_ARALIGI_SN)    # 60 sn sonra yeni talep, yeni kod
    assert durum == CZ.BEKLIYOR and s2["bekleme"] != s["bekleme"]


@pytest.mark.parametrize("jeton", [None, "", "uydurma", 123])
def test_d4_bilinmeyen_jetonla_iptal_bir_sey_yapmaz(c, jeton):
    __, s = talep(c)
    assert CZ.bekleme_iptal(c, jeton, "10.0.0.5", simdi=T0 + 1) is False
    assert len(CZ.bekleyenler(c, simdi=T0 + 1)) == 1


def test_d4_suresi_dolmus_talep_iptal_edilemez(c):
    __, s = talep(c)
    assert CZ.bekleme_iptal(c, s["bekleme"], "10.0.0.5", simdi=T0 + CZ.BEKLEME_SN + 1) is False


def test_d4_onaylanmis_ama_yoklanmamis_talepte_iptal_oturum_acmaz_onay_kalir(c):
    __, s = talep(c)
    CZ.karar_ver(c, cid(c), s["kod"], True, "admin", simdi=T0 + 1)
    assert CZ.bekleme_iptal(c, s["bekleme"], "10.0.0.5", simdi=T0 + 2) is True
    assert CZ.bekleme_sorgula(c, s["bekleme"], simdi=T0 + 3) is None
    assert c.execute("SELECT COUNT(*) FROM oturumlar").fetchone()[0] == 0
    assert _durum(c) == "onayli"


# V-CE-28: giris_sonrasi şifre özetini yeniden karşılaştırır
def test_v_ce_28_dogrulama_ile_karar_arasinda_sifirlama_talep_acmaz(c):
    k = kul(c)                                                       # eski şifreyle doğrulandı
    K.sifre_sifirla(c, "ali", "Yeni-Sifre-123", yapan="admin")
    with pytest.raises(CZ.GirisGecersiz):
        CZ.giris_sonrasi(c, k, ANAHTAR, "x", "10.0.0.5", simdi=T0 + 1)
    assert c.execute("SELECT COUNT(*) FROM cihazlar").fetchone()[0] == 0
    assert olaylar(c)[-1] == "giris_iptal"                             # istisnaya rağmen yazıldı


def test_v_ce_28_onayli_cihazda_da_oturum_acilmaz(c):
    onayla(c)
    k = kul(c)
    K.sifre_degistir(c, "ali", SIFRE, "Yeni-Sifre-123")
    with pytest.raises(CZ.GirisGecersiz):
        CZ.giris_sonrasi(c, k, ANAHTAR, "x", "10.0.0.5", simdi=T0 + 1)
    assert c.execute("SELECT COUNT(*) FROM oturumlar").fetchone()[0] == 0
    assert olaylar(c)[-1] == "giris_iptal"


def test_v_ce_28_arada_devre_disi_ya_da_kalici_kilit(c):
    k = kul(c)
    K.pasif_yap(c, "ali", yapan="admin")
    with pytest.raises(CZ.GirisGecersiz):
        CZ.giris_sonrasi(c, k, ANAHTAR, "x", "10.0.0.5", simdi=T0 + 1)
    K.aktif_yap(c, "ali", yapan="admin")
    k = kul(c)
    c.execute("UPDATE kullanicilar SET kalici_kilit = 1 WHERE ad = 'ali'")
    c.commit()
    with pytest.raises(CZ.GirisGecersiz):
        CZ.giris_sonrasi(c, k, ANAHTAR, "x", "10.0.0.5", simdi=T0 + 1)
    assert c.execute("SELECT COUNT(*) FROM cihazlar").fetchone()[0] == 0


def test_v_ce_28_sifre_ozeti_olmayan_kullanici_nesnesi_reddedilir(c):
    """Reddet varsayılan: şifre doğrulamasından gelmeyen Kullanici (özet yok) cihaz kararına giremez."""
    k = K.Kullanici(*c.execute("SELECT id, ad, ad_soyad, rol FROM kullanicilar WHERE ad = 'ali'"
                               ).fetchone())
    with pytest.raises(CZ.GirisGecersiz):
        CZ.giris_sonrasi(c, k, ANAHTAR, "x", "10.0.0.5", simdi=T0)


def test_v_ce_28_ozet_kullanici_nesnesinde_gorunmez(c):
    k = kul(c)
    assert k.sifre_ozet.startswith("scrypt$") and "scrypt" not in repr(k)
    assert k == K.Kullanici(k.id, k.ad, k.ad_soyad, k.rol)


# V-CE-29: sifre_sifirla BEGIN IMMEDIATE; ret beklemesi saat geri alınmasına dayanıklı
def test_v_ce_29_sifre_sifirla_yazma_kilidi_altinda_okur(c):
    komutlar = []
    c.set_trace_callback(komutlar.append)
    try:
        K.sifre_sifirla(c, "ali", "Yeni-Sifre-123", yapan="admin")
    finally:
        c.set_trace_callback(None)
    assert "BEGIN IMMEDIATE" in komutlar
    i = komutlar.index("BEGIN IMMEDIATE")
    assert any("FROM kullanicilar WHERE ad" in k for k in komutlar[i:])   # satır kilit altında okunur
    assert not any("FROM kullanicilar WHERE ad" in k for k in komutlar[:i])
    assert K.giris(c, "ali", "Yeni-Sifre-123").ad == "ali"


def test_v_ce_29_sifre_sifirla_hatasi_yazmaz(c):
    with pytest.raises(K.KimlikHatasi):
        K.sifre_sifirla(c, "yok", "Yeni-Sifre-123", yapan="admin")
    with pytest.raises(K.KimlikHatasi):
        K.sifre_sifirla(c, "ali", "kisa", yapan="admin")
    assert "sifre_sifirla" not in olaylar(c)
    assert not c.in_transaction


def test_v_ce_29_saat_geri_alinirsa_ret_beklemesi_uzamaz(c):
    __, s = talep(c)
    CZ.karar_ver(c, cid(c), s["kod"], False, "admin", simdi=T0 + 1)
    geri = T0 - 3600                                                   # saat 1 saat geri alındı
    with pytest.raises(CZ.TalepBekle) as h:
        talep(c, simdi=geri)
    assert 0 < h.value.kalan_sn <= CZ.RET_BEKLEME_SN
    with pytest.raises(CZ.TalepBekle):
        talep(c, simdi=geri + CZ.RET_BEKLEME_SN - 1)
    assert talep(c, simdi=geri + CZ.RET_BEKLEME_SN)[0] == CZ.BEKLIYOR   # 15 dk geri saatle de yeter


def test_v_ce_29_saat_geri_alinirsa_talep_araligi_uzamaz(c):
    talep(c)                                                          # T0'da talep
    geri = T0 - 3600
    with pytest.raises(CZ.TalepBekle) as h:
        talep(c, anahtar=ANAHTAR2, simdi=geri)
    assert 0 < h.value.kalan_sn <= CZ.TALEP_ARALIGI_SN
    assert talep(c, anahtar=ANAHTAR2, simdi=geri + CZ.TALEP_ARALIGI_SN)[0] == CZ.BEKLIYOR


def test_v_ce_29_gelecekteki_zaman_damgasi_simdiye_kirpilir_ve_kalici(c):
    onayla(c)
    ileri = T0 + 10 ** 7                                              # bozuk / ileri alınmış saat
    c.execute("UPDATE cihazlar SET olusturma = ?, onay_zamani = ?, son_kullanim = ?",
              (ileri, ileri, ileri))
    c.commit()
    with pytest.raises(CZ.TalepBekle) as h:                           # başka cihaz: talep aralığı
        talep(c, anahtar=ANAHTAR2, simdi=T0 + 61)
    assert 0 < h.value.kalan_sn <= CZ.TALEP_ARALIGI_SN
    olus, onay, son = c.execute("SELECT olusturma, onay_zamani, son_kullanim FROM cihazlar").fetchone()
    assert max(olus, onay, son) <= T0 + 61                            # istisnaya rağmen kalıcı
    assert talep(c, anahtar=ANAHTAR2, simdi=T0 + 61 + CZ.TALEP_ARALIGI_SN)[0] == CZ.BEKLIYOR


# ── kod partisi C düzeltme turu (bağımsız inceleme, 2026-12-04) ──────
def _ret_olaylari(c):
    return c.execute("SELECT kullanici, yapan, ayrinti FROM guvenlik WHERE olay = "
                     "'cihaz_karar_reddedildi' ORDER BY id").fetchall()


# DÜŞÜK-1: rolü düşen kişi cihaz kaldıramaz
def test_duzeltme_kaldir_rolu_dusen_yapamaz(c):
    onayla(c)
    K.rol_degistir(c, "admin2", K.DUZENLEYICI, yapan="admin")
    for yapan in ("admin2", "sistem", None, "ali"):
        with pytest.raises(CZ.KararYetkisiYok):
            CZ.kaldir(c, cid(c), yapan)
    assert _durum(c) == "onayli" and "cihaz_kaldirildi" not in olaylar(c)
    CZ.kaldir(c, cid(c), "admin")
    assert c.execute("SELECT COUNT(*) FROM cihazlar").fetchone()[0] == 0


# DÜŞÜK-2: reddedilen karar denemeleri güvenlik kaydına (istisnaya rağmen commit)
def test_duzeltme_yetkisiz_karar_denemesi_kaydedilir(c):
    __, s = talep(c)
    with pytest.raises(CZ.KararYetkisiYok):
        CZ.karar_ver(c, cid(c), s["kod"], True, "ali", simdi=T0 + 1)
    r = _ret_olaylari(c)
    assert len(r) == 1 and r[0][0] == "ali" and r[0][1] == "ali"
    assert f"#{cid(c)}" in r[0][2] and "yetki" in r[0][2]
    assert not c.in_transaction and _durum(c) == "bekliyor"


def test_duzeltme_kendi_talebi_ve_ayni_cihaz_denemesi_kaydedilir(c):
    et = _tablet(c, "admin", ANAHTAR, T0)
    __, s = talep(c, "admin", ANAHTAR2, simdi=T0 + 61)
    with pytest.raises(CZ.KendiTalebi):
        CZ.karar_ver(c, cid(c, "admin", ANAHTAR2), s["kod"], True, "admin", simdi=T0 + 62,
                     tablet_yapan_id=_id(c, "admin"), tablet_cihaz=et, kaynak="tablet 10.0.0.9")
    __, s2 = talep(c, "ali", ANAHTAR, simdi=T0 + 63)                   # admin'in tabletinden
    with pytest.raises(CZ.AyniCihaz):
        CZ.karar_ver(c, cid(c, "ali", ANAHTAR), s2["kod"], False, "admin", simdi=T0 + 64,
                     tablet_yapan_id=_id(c, "admin"), tablet_cihaz=et)
    with pytest.raises(CZ.KararYetkisiYok):                            # tablet cihazı doğrulanamadı
        CZ.karar_ver(c, cid(c, "ali", ANAHTAR), s2["kod"], True, "admin", simdi=T0 + 65,
                     tablet_yapan_id=_id(c, "admin"), tablet_cihaz="cihaz:999")
    r = _ret_olaylari(c)
    assert [x[0] for x in r] == ["admin", "ali", "ali"] and all(x[1] == "admin" for x in r)
    assert "kendi talebi" in r[0][2] and "tablet 10.0.0.9" in r[0][2]
    assert "aynı cihaz" in r[1][2] and "doğrulanamadı" in r[2][2]


def test_duzeltme_olmayan_talepte_yetkisiz_deneme_de_kaydedilir(c):
    with pytest.raises(CZ.KararYetkisiYok):
        CZ.karar_ver(c, 999, "123456", True, "ali", simdi=T0)
    r = _ret_olaylari(c)
    assert len(r) == 1 and r[0][0] == "" and "#999" in r[0][2]


def test_duzeltme_basarili_ya_da_kod_hatasi_ret_olayi_yazmaz(c):
    __, s = talep(c)
    with pytest.raises(CZ.KodUyusmuyor):
        CZ.karar_ver(c, cid(c), "000000" if s["kod"] != "000000" else "111111", True, "admin",
                     simdi=T0 + 1)
    CZ.karar_ver(c, cid(c), s["kod"], True, "admin", simdi=T0 + 2)
    assert _ret_olaylari(c) == []


# DÜŞÜK-3: gelecekteki bekleme_bitis de kırpılır (simdi + BEKLEME_SN'yi aşmaz)
def test_duzeltme_saat_geri_alinirsa_bekleme_bitis_kirpilir(c):
    __, s = talep(c)                                                  # T0'da: bitiş T0 + 600
    geri = T0 - 3600
    with pytest.raises(CZ.TalepBekle):
        talep(c, anahtar=ANAHTAR2, simdi=geri)                        # kırpma bu girişte kalıcı
    bitis = c.execute("SELECT bekleme_bitis FROM cihazlar WHERE id = ?", (cid(c),)).fetchone()[0]
    assert bitis <= geri + CZ.BEKLEME_SN
    assert CZ.bekleme_sorgula(c, s["bekleme"], simdi=geri + CZ.BEKLEME_SN + 1) is None


# DÜŞÜK-4: Vazgeç'ten sonra aynı cihazdan 60 sn içinde giriş: doğru mesaj
def test_duzeltme_vazgec_sonrasi_ayni_cihaz_mesaji(c):
    __, s = talep(c)
    CZ.bekleme_iptal(c, s["bekleme"], "10.0.0.5", simdi=T0 + 5)
    with pytest.raises(CZ.TalepBekle) as h:
        talep(c, simdi=T0 + 10)
    assert "iptal ettiniz" in str(h.value) and "başka bir cihaz" not in str(h.value)
    assert 49 <= h.value.kalan_sn <= 50
    with pytest.raises(CZ.TalepBekle) as h:                           # başka cihaz: eski mesaj
        talep(c, anahtar=ANAHTAR2, simdi=T0 + 10)
    assert "başka bir cihaz" in str(h.value)
