# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Kod partisi G (2026-12-08): sipariş kalemine ayrı "Kaplama standardı" alanı (V-5c4d-1 = V-P7-1),
sayısal karar anahtarına kaplama sınıfı (V-5c4d-9), şema 12 göçü, DIN 30670-1 referans satırı
yalnız DIN kalemi varsa (V-P7-9 b), epoksi kat alt sınırı 1 µm (V-P7-28). Testler geçici klasörde."""
import dataclasses
import json
import sqlite3
from contextlib import closing

import pytest

from app import database
from app.itp import goruntu, kaplama as KAPL, kayit as R, sayisal as SY
from app.itp.dokuman import Baslik, Kalem, Metin
from app.itp.karar import SAYISAL_SUTUN, sayisal_kalem_gecerli, sinif_gocu
from app.itp.olustur import olustur
from app.itp.uygula import uygula
from app.itp.veri import din30670 as DIN
from app.itp.veri import iso21809 as KAP

FIRMA = "ÖRNEK FİRMA"
BASLIK = Baslik("KP-1", "0", "B", "01.12.2026", "M", "P", "S", "QE", "QM", "GM")
P1, P2, PD = KAP.P1, KAP.P2, DIN.P


def kalem(no=1, **kw):
    v = dict(no=no, psl="PSL 2", grade="X52M", D=323.9, t=7.9, boy_m=12, miktar_m=100,
             amac="doğalgaz")
    v.update(kw)
    return Kalem(**v)


def pe(no=1, sinif="B", std=None, **kw):
    return kalem(no, dis_kaplama="3LPE", kaplama_sinifi=sinif, kaplama_kalinligi=2.5,
                 dis_kaplama_standardi=std, **kw)


def din(no=1, sinif="N", mm=2.2, dn=300):
    return kalem(no, dis_kaplama="3LPE", dis_kaplama_standardi=PD, kaplama_sinifi=sinif,
                 kaplama_kalinligi=mm, dn=dn)


# ── Kalem: standart açıkça yazılır (varsayılan kaplama tipinden) ─────────────────────────────
@pytest.mark.parametrize("dis, std", [("3LPE", P1), ("3LPE", PD), ("3LPP", P1), ("FBE", P2)])
def test_gecerli_standart_ciftleri(dis, std):
    sinif = {"3LPE": "N" if std == PD else "B", "3LPP": "C"}.get(dis)
    kw = dict(kaplama_sinifi=sinif, kaplama_kalinligi=2.5) if sinif else {}
    if std == PD:
        kw["dn"] = 300
    assert kalem(dis_kaplama=dis, dis_kaplama_standardi=std, **kw).dis_kaplama_standardi == std


@pytest.mark.parametrize("dis, std", [("3LPE", P2), ("3LPP", PD), ("3LPP", P2), ("FBE", P1),
                                      ("FBE", PD), ("çıplak", P1), ("3LPE", "ISO 21809")])
def test_gecersiz_standart_ciftleri(dis, std):
    sinif = {"3LPE": "B", "3LPP": "C"}.get(dis)
    kw = dict(kaplama_sinifi=sinif, kaplama_kalinligi=2.5) if sinif else {}
    with pytest.raises(ValueError, match="kaplama standardı"):
        kalem(dis_kaplama=dis, dis_kaplama_standardi=std, **kw)


def test_varsayilan_ve_secilebilir_standartlar():
    assert [KAPL.varsayilan_standart(d) for d in ("çıplak", "3LPE", "3LPP", "FBE")] == \
        [None, P1, P1, P2]
    assert KAPL.standartlar("3LPE") == (P1, PD)
    assert KAPL.standartlar("3LPP") == (P1,) and KAPL.standartlar("FBE") == (P2,)
    assert KAPL.standartlar("çıplak") == ()


def test_acik_iso_standardi_varsayilanla_ayni_davranir():
    assert KAPL.siniflar("3LPE", P1) == KAPL.siniflar("3LPE", None) == ("A", "B")
    assert KAPL.siniflar("3LPP", P1) == ("C",)
    assert KAPL.siniflar("FBE", P2) is None and KAPL.siniflar("3LPE", PD) == ("N", "S")
    assert KAPL.kalem_standardi(pe(std=P1)) == KAPL.kalem_standardi(pe()) == P1
    fbe = kalem(dis_kaplama="FBE", dis_kaplama_standardi=P2)
    assert KAPL.kalem_standardi(fbe) == P2


@pytest.mark.parametrize("sablon", ["itp_en", "kp_kaplama"])
def test_acik_standartli_kalemin_belgesi_varsayilanli_kalemle_ayni(sablon):
    eski = [pe(1), kalem(2, dis_kaplama="FBE")]
    yeni = [pe(1, std=P1), kalem(2, dis_kaplama="FBE", dis_kaplama_standardi=P2)]
    a = olustur(sablon, BASLIK, eski, firma=FIRMA)
    b = olustur(sablon, BASLIK, yeni, firma=FIRMA)
    assert dataclasses.replace(a, kalemler=()) == dataclasses.replace(b, kalemler=())


def test_eski_goruntuyle_aktarim_farki_yok():
    """Göçle kalemlere açık standart yazılır; son aktarım görüntüsünde alan yok (None): Excel'e
    giren içerik aynı olduğundan «aktarımdan sonra değişti» denmez."""
    v = R.kayit_kur("kp_kaplama", BASLIK, [pe(1)])
    v = R.aktarim_kaydi(v, R.dokuman_uret(v, FIRMA))
    v["kalemler"][0]["dis_kaplama_standardi"] = P1
    assert R.aktarimdan_sonra_degisti(v, FIRMA) is False
    v["kalemler"][0]["kaplama_kalinligi"] = 3.0
    assert R.aktarimdan_sonra_degisti(v, FIRMA) is True


@pytest.mark.parametrize("kat", [0.5, 0.99])
def test_epoksi_kat_alt_siniri_1_um(kat):
    with pytest.raises(ValueError, match="kat kalınlığı en az 1"):
        kalem(dis_kaplama="FBE", kat_kalinliklari_um=(kat,))
    assert kalem(dis_kaplama="FBE", kat_kalinliklari_um=(1, 2000)).kat_kalinliklari_um == (1, 2000)


# ── sayısal karar anahtarı (D, t, kalite, sınıf) ─────────────────────────────────────────────
def karar(sinif="__yok__", kriter="k1_darbe", kontrol="kaplama_darbe", alt=9.0, birim="J/mm"):
    k = {"D": 323.9, "t": 7.9, "grade": "X52M"}
    if sinif != "__yok__":
        k["sinif"] = sinif
    return {"kontrol": kontrol, "sutun": SAYISAL_SUTUN, "kriter": kriter, "kalem": k,
            "deger": {"alt": alt, "birim": birim}, "kaynak": "siparis", "madde": None}


def uret(kalemler, ozel, sablon="kp_kaplama"):
    d = olustur(sablon, BASLIK, list(kalemler), firma=FIRMA, sayisal=SY.hazirla([], {}, ozel))
    return uygula(d, [], {}, ozel)


def sd(d, i, kriter):
    return next((x for x in d.sonuclar[i].sartname_degerleri if x.kriter == kriter), None)


def test_karar_sinifa_gore_ayrilir():
    d = uret([pe(1, "A"), pe(2, "B")], [karar("A")])
    assert sd(d, 0, "k1_darbe").uygulanan == (9.0,)
    assert sd(d, 1, "k1_darbe") is None                     # B kaleminde standart değer


def test_sayisal_karar_anahtari_sinifsiz_gecersiz():
    assert sayisal_kalem_gecerli(karar("A")["kalem"])
    assert sayisal_kalem_gecerli(karar(None)["kalem"])
    for k in (karar()["kalem"], dict(karar("A")["kalem"], sinif=""),
              dict(karar("A")["kalem"], sinif=3)):
        assert not sayisal_kalem_gecerli(k)
    v = R.kayit_kur("kp_kaplama", BASLIK, [pe(1, "A")], siparis_ozel=[karar()])
    with pytest.raises(R.KayitHatasi, match="Siparişe özel"):
        R.tutarlilik_kontrol(v)
    R.tutarlilik_kontrol(dict(v, siparis_ozel=[karar("A")]))


def test_cakisma_sorusu_ve_karar_yaz_sinifli():
    def kayit_(i, alt):
        from app.itp import sartname as S
        m = {"id": f"m{i}", "kontrol": "kaplama_darbe", "grup": "", "kaynak": "5", "tur": "sayisal",
             "kriter": "k1_darbe", "birim": "J/mm", "alt": alt}
        v = dict(S.kayit_kur("K", f"Ş{i}", "genel"), rev="1", durum=S.YURURLUKTE, maddeler=[m])
        S.tutarlilik_kontrol(v, katalog=True)
        return v
    kayitlar = {1: kayit_(1, 8), 2: kayit_(2, 10)}
    secim = [{"id": 1, "gruplar": []}, {"id": 2, "gruplar": []}]
    with pytest.raises(SY.SayisalCakismaSorusu) as e:
        olustur("kp_kaplama", BASLIK, [pe(1, "A"), pe(2, "B")], firma=FIRMA,
                sayisal=SY.hazirla(secim, kayitlar, []))
    assert e.value.kalem == {"D": 323.9, "t": 7.9, "grade": "X52M", "sinif": "A"}
    ozel = SY.karar_yaz([], e.value, 0)
    assert ozel[0]["kalem"]["sinif"] == "A"
    with pytest.raises(SY.SayisalCakismaSorusu) as e2:   # B kalemi ayrı sorulur
        olustur("kp_kaplama", BASLIK, [pe(1, "A"), pe(2, "B")], firma=FIRMA,
                sayisal=SY.hazirla(secim, kayitlar, ozel))
    assert e2.value.kalem["sinif"] == "B"
    ozel = SY.karar_yaz(ozel, e2.value, 1)
    assert [o["kalem"]["sinif"] for o in ozel] == ["A", "B"]
    assert SY.karar_yaz(ozel, e2.value, 0)[-1]["deger"] == {"madde": [1, "m1"]}
    assert len(SY.karar_yaz(ozel, e2.value, 0)) == 2         # aynı anahtarın eski kararı atılır


def _kalemler(*kalemler):
    return [dataclasses.asdict(k) for k in kalemler]


def test_sinif_gocu_her_sinifa_kopyalar_sira_korunur():
    mandrel = {"kontrol": "kilavuzlu_bukme", "sutun": "mandrel", "kaynak": "siparis", "madde": None,
               "kalem": {"D": 323.9, "t": 7.9, "grade": "X52M"}, "karar": "hesap", "deger": None}
    eski = [mandrel, karar(), karar(kriter="k1_uzama", kontrol="kaplama_uzama", birim="%")]
    yeni = sinif_gocu(eski, _kalemler(pe(1, "B"), pe(2, "A"), pe(3, "B")))
    assert yeni[0] is mandrel                                       # mandrel anahtarı değişmez
    assert [(o["kriter"], o["kalem"].get("sinif")) for o in yeni[1:]] == [
        ("k1_darbe", "B"), ("k1_darbe", "A"), ("k1_uzama", "B"), ("k1_uzama", "A")]
    assert all(o["deger"] == eski[1]["deger"] for o in yeni[1:3])
    assert sinif_gocu(yeni, _kalemler(pe(1, "B"), pe(2, "A"))) == yeni      # tekrar: aynı


def test_sinif_gocu_sinifsiz_ve_eslesmeyen():
    fbe = kalem(dis_kaplama="FBE")
    yeni = sinif_gocu([karar()], _kalemler(fbe))
    assert yeni[0]["kalem"] == {"D": 323.9, "t": 7.9, "grade": "X52M", "sinif": None}
    baska = kalem(D=219.1, dis_kaplama="FBE")
    yeni = sinif_gocu([karar()], _kalemler(baska))             # eşleşen kalem yok: kayıp yok
    assert len(yeni) == 1 and yeni[0]["kalem"]["sinif"] is None
    int_d = dict(karar(), kalem={"D": 219, "t": 6.4, "grade": "X52M"})
    yeni = sinif_gocu([int_d], _kalemler(kalem(D=219.0, t=6.4, dis_kaplama="3LPE",
                                               kaplama_sinifi="A", kaplama_kalinligi=2.5)))
    assert yeni[0]["kalem"]["sinif"] == "A"                    # 219 / 219.0 aynı anahtar


# ── şema 12 göçü ─────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def klasor(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(database, "DATA_FILE", str(tmp_path / "data" / "data.json"))
    monkeypatch.setattr(database, "BACKUP_DIR", str(tmp_path / "yedek"))
    return tmp_path


def _sema11_yap(klasor, metinler, denetimsiz=False):
    database.Database()._c.close()
    with closing(sqlite3.connect(klasor / "data" / "kalite.db")) as c:
        if denetimsiz:
            c.execute("DROP TABLE itp")
            c.execute("CREATE TABLE itp (id INTEGER PRIMARY KEY, sira INTEGER NOT NULL, "
                      "veri TEXT NOT NULL, surum INTEGER NOT NULL DEFAULT 0, no TEXT)")
        for i, m in enumerate(metinler, start=1):
            c.execute("INSERT INTO itp (id, sira, veri) VALUES (?, ?, ?)", (i, i, m))
        c.execute("PRAGMA user_version = 11")
        c.commit()


def _satirlar(c):
    return c.execute("SELECT id, veri, surum FROM itp ORDER BY id").fetchall()


def _eski_taslak():
    """Şema 11 taslağı: kalemde standart alanı yok (eski kayıt), sayısal karar sınıfsız."""
    v = R.kayit_kur("kp_kaplama", BASLIK, [pe(1, "A"), pe(2, "B"), din(3),
                                           kalem(4, dis_kaplama="FBE"), kalem(5)],
                    siparis_ozel=[karar()])
    for k in v["kalemler"]:
        if k["dis_kaplama_standardi"] is None:
            del k["dis_kaplama_standardi"]
    return v


def test_sema12_gocu_standart_ve_sinif_anahtari_yedekli_idempotent(klasor):
    taslak = _eski_taslak()
    kilitli = R.onayla(dict(_eski_taslak(), no="KP-2", siparis_ozel=[]), "01.12.2026", "", "x",
                       FIRMA)
    kilitli["siparis_ozel"] = [karar()]                    # kilitli kaydın girdileri de göçer
    temiz = R.kayit_kur("kp_ciplak", dataclasses.replace(BASLIK, dokuman_no="KP-3"), [kalem(1)])
    metinler = [json.dumps(x, ensure_ascii=False) for x in (taslak, kilitli, temiz)]
    _sema11_yap(klasor, metinler)
    db = database.Database()
    c = db._c
    assert c.execute("PRAGMA user_version").fetchone()[0] == database.SEMA_SURUMU == 12
    t, k, z = db.get_itp()
    assert [x.get("dis_kaplama_standardi") for x in t["kalemler"]] == [P1, P1, PD, P2, None]
    # aynı D / t / kalitedeki her sınıf: A, B, DIN N, FBE ve çıplak (None)
    assert [o["kalem"]["sinif"] for o in t["siparis_ozel"]] == ["A", "B", "N", None]
    assert [o["kalem"]["sinif"] for o in k["siparis_ozel"]] == ["A", "B", "N", None]
    assert k["goruntu"] == kilitli["goruntu"] and k["son_aktarim"] == kilitli["son_aktarim"]
    assert k["durum"] == "onayli"
    assert z == temiz and _satirlar(c)[2] == (3, metinler[2], 0)   # değişmeyene dokunulmaz
    assert c.execute("SELECT kullanici, kaynak, bolum, kayit_id, islem FROM degisiklikler "
                     "ORDER BY id").fetchall() == [("sistem", "goc", "itp", 1, "guncelle"),
                                                   ("sistem", "goc", "itp", 2, "guncelle")]
    yedek = list((klasor / "yedek").glob("kalite_SEMA11_YEDEK_*.db"))
    assert len(yedek) == 1
    with closing(sqlite3.connect(yedek[0])) as y:
        assert [m for __, m, __ in _satirlar(y)] == metinler
    # kilitli belge: göç öncesi ve sonrası aynı doküman
    assert R.dokuman_uret(k, "BAŞKA") == R.dokuman_uret(kilitli, "BAŞKA")
    # taslak: göçten sonra karar iki sınıfa da uygulanır (eski davranış: tek karar iki kaleme)
    d = R.dokuman_uret(t, FIRMA)
    assert sd(d, 0, "k1_darbe").uygulanan == sd(d, 1, "k1_darbe").uygulanan == (9.0,)
    assert database._kaplama_standardi_gocu(c) == 0
    c.close()
    db2 = database.Database()
    assert db2._c.execute("SELECT COUNT(*) FROM degisiklikler").fetchone()[0] == 2
    db2._c.close()


def test_sema12_gocu_bozuk_json_anlasilir_hata_dosya_degismez(klasor):
    _sema11_yap(klasor, ['{"no": "KP-1", bozuk'], denetimsiz=True)
    with pytest.raises(database.VeritabaniHatasi, match=r"ITP kaydı 1 okunamadı.*şema 12"):
        database.Database()
    with closing(sqlite3.connect(klasor / "data" / "kalite.db")) as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == 11
        assert _satirlar(c) == [(1, '{"no": "KP-1", bozuk', 0)]


@pytest.mark.parametrize("bozuk", [[1], {"no": "X", "kalemler": "a", "siparis_ozel": []},
                                   {"no": "X", "kalemler": [3], "siparis_ozel": []}])
def test_sema12_gocu_bicimsiz_kayit_hatasi_kaydi_soyler(klasor, bozuk):
    _sema11_yap(klasor, [json.dumps(bozuk)])
    with pytest.raises(database.VeritabaniHatasi, match="ITP kaydı 1"):
        database.Database()


# ── V-P7-9 (b): DIN 30670-1 referans satırı yalnız siparişte DIN kalemi varsa ─────────────────
@pytest.mark.parametrize("sablon, n", [("itp_en", 6), ("kp_kaplama", 5)])
def test_din_referansi_yalniz_din_kaleminde(sablon, n):
    d = olustur(sablon, BASLIK, [pe(1)], firma=FIRMA)
    assert len(d.sartnameler) == n and not any("DIN 30670" in s.metin for s in d.sartnameler)
    d = olustur(sablon, BASLIK, [pe(1), din(2)], firma=FIRMA)
    assert len(d.sartnameler) == n + 1 and "DIN 30670-1" in d.sartnameler[-1].metin


def test_kosullu_referans_sonda_olmali():
    from types import SimpleNamespace
    from app.itp.yer_tutucu import SablonHatasi
    s = SimpleNamespace(AD="t", FORMAT="ITP", DIL="en", BOLUMLER=[],
                        SARTNAMELER=["A", "B", "C"],
                        KOSULLU_SARTNAMELER={2: "kaplama_standardi=DIN 30670-1"})
    with pytest.raises(SablonHatasi, match="listenin sonunda"):
        olustur(s, BASLIK, [pe(1)], firma=FIRMA)


def test_musteri_sartnamesi_etiketi_din_yoksa_kaymaz():
    from app.itp import sartname as S
    m = {"id": "m1", "kontrol": "kaplama_darbe", "grup": "", "kaynak": "5.2", "tur": "sayisal",
         "kriter": "k1_darbe", "birim": "J/mm", "alt": 9}
    v = dict(S.kayit_kur("K", "Ş", "genel"), rev="1", durum=S.YURURLUKTE, maddeler=[m])
    secim = [{"id": 1, "gruplar": []}]
    for kalemler, etiket in (([pe(1)], "Ş.6"), ([pe(1), din(2)], "Ş.7")):
        d = olustur("kp_kaplama", BASLIK, kalemler, firma=FIRMA,
                    sayisal=SY.hazirla(secim, {1: v}, []))
        d = uygula(d, secim, {1: v}, [])
        assert d.sartnameler[-1].no == int(etiket[2:])          # müşteri şartnamesi son satır
        s = next(s for b in d.bolumler for s in b.satirlar if s.izler)
        assert any(f"{etiket} 5.2" in p.metin for p in s.kabul if isinstance(p, Metin))
