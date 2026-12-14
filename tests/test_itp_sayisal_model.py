# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Plan 5c-4a: sayısal sipariş kararı biçimi, Iz / BoruSonucu yeni alanları, görüntü geriye uyumu.
Motor 5c-4b'de (tests/test_itp_sayisal_motor.py)."""
import dataclasses
import json
from pathlib import Path

import pytest

from app.itp import goruntu, kayit, siparis_secim as SS
from app.itp.dokuman import Iz
from app.itp.hesap import BoruSonucu, SartnameDegeri
from app.itp.karar import SAYISAL_SUTUN
from app.itp.uygula import UygulamaHatasi, uygula

ESKI_GORUNTU = Path(__file__).parent / "veri" / "goruntu_5c4a_oncesi.json"


def _karar(**k):
    return dict({"kontrol": "et_kalinligi", "sutun": SAYISAL_SUTUN, "kriter": "et",
                 "kalem": {"D": 406.4, "t": 8.7, "grade": "X65M", "sinif": None},
                 "deger": {"eksi": 0.04, "birim": "mm"}, "kaynak": "siparis", "madde": None}, **k)


# ── sipariş kararı biçimi (§2.4) ──
@pytest.mark.parametrize("o", [
    _karar(),
    _karar(deger={"madde": [3, "m1"]}),                                   # şartname maddesi seçildi
    _karar(kontrol="charpy", kriter="charpy_govde_ort", deger={"alt": 40, "birim": "J"}),
    _karar(kontrol="ovalite", kriter="ovallik_uc", deger={"carpan": 0.5, "birim": ""}),
])
def test_sayisal_karar_gecerli(o):
    kayit._siparis_ozel_kontrol([o])


@pytest.mark.parametrize("o", [
    _karar(kriter="cap_govde"),                                           # başka kontrolün kriteri
    _karar(kontrol="charpy", kriter="charpy", deger={"alt": 40, "birim": "J"}),   # eski ad
    _karar(kalem={"D": 406.4, "t": 8.7}),
    _karar(kalem={"D": 406.4, "t": 8.7, "grade": "X65M"}),                # sınıfsız (V-5c4d-9)
    _karar(kalem={"D": -1, "t": 8.7, "grade": "X65M"}),
    _karar(kalem={"D": 406.4, "t": 8.7, "grade": ""}),
    _karar(deger={"eksi": 0.04, "birim": "inç"}),                         # katalog dışı birim
    _karar(deger={"alt": -0.04, "birim": "mm"}),                          # tolerans alt/üst değil
    _karar(deger={"eksi": -0.04, "birim": "mm"}),
    _karar(deger={"birim": "mm"}),                                        # değer yok
    _karar(deger={"eksi": 0.04, "birim": "mm", "et_aralik": [1, 2]}),     # aralık kararda olmaz
    _karar(deger={"madde": [3]}),
    _karar(deger={"madde": [True, "m1"]}),
    _karar(deger={"madde": [3, "m1"], "eksi": 0.1}),
    _karar(deger=None),
    _karar(madde=[3, "m1"]),
    _karar(kaynak="sartname"),
])
def test_sayisal_karar_bozuk(o):
    with pytest.raises(kayit.KayitHatasi):
        kayit._siparis_ozel_kontrol([o])


def test_temizle_sayisal_karari_da_siler():
    """V-5c2-7 emsali: «Sipariş kararlarını temizle» sayısal kararları da siler."""
    assert SS.ozel_temizle([_karar()], []) == [_karar()]
    assert SS.ozel_temizle([_karar()], [], kararlar_da=True) == []


def test_uygula_sayisal_karari_uygular():
    """5c-4b: sayısal karar artık reddedilmez; kancasız kurulan dokümanda değer eksik → program
    hatası (sessiz atlama yok)."""
    from app.itp import sayisal
    from app.itp.dokuman import Baslik, Kalem
    from app.itp.olustur import olustur
    b = Baslik("KP-1", "0", "B", "27.11.2026", "M", "P", "S", "QE", "QM", "GM")
    k = [Kalem(no=1, psl="PSL 2", grade="X65M", D=406.4, t=8.7, boy_m=12, miktar_m=650,
               amac="doğalgaz")]
    d = olustur("kp_ciplak", b, k, firma="F", sayisal=sayisal.hazirla([], {}, [_karar()]))
    assert uygula(d, [], {}, [_karar()]).sonuclar[0].et.eksi == 0.04
    with pytest.raises(UygulamaHatasi, match="program hatası"):
        uygula(olustur("kp_ciplak", b, k, firma="F"), [], {}, [_karar()])


# ── yeni dataclass alanları ve görüntü geriye uyumu (§2.5) ──
def test_yeni_alanlar_varsayilanli():
    assert Iz("Ş.1", "5.2", "kabul", "ek").kiyas == ""
    alan = {f.name: f for f in dataclasses.fields(BoruSonucu)}["sartname_degerleri"]
    assert alan.default == ()


def test_eski_goruntu_okunur_yeni_alanlar_varsayilanla():
    ham = ESKI_GORUNTU.read_text(encoding="utf-8")
    assert "kiyas" not in ham and "sartname_degerleri" not in ham       # gerçekten eski biçim
    d = goruntu.oku(json.loads(ham))
    assert all(s.sartname_degerleri == () for s in d.sonuclar)
    izler = [i for b in d.bolumler for s in b.satirlar for i in s.izler]
    assert izler and all(i.kiyas == "" for i in izler)
    assert goruntu.oku(goruntu.yaz(d)) == d


def test_sartname_degeri_gidis_donus():
    d = goruntu.oku(json.loads(ESKI_GORUNTU.read_text(encoding="utf-8")))
    sd = SartnameDegeri("et", (0.87, 0.87), (0.04, None), "Ş.4", "Md. 5.2", "siki")
    s0 = dataclasses.replace(d.sonuclar[0], sartname_degerleri=(sd,))
    b0 = d.bolumler[0]
    satir = dataclasses.replace(b0.satirlar[0], izler=(Iz("Ş.4", "Md. 5.2", "kabul", "sayisal",
                                                          "-0,87 mm / +0,87 mm", "siki"),))
    yeni = dataclasses.replace(d, sonuclar=(s0,) + d.sonuclar[1:], bolumler=(
        dataclasses.replace(b0, satirlar=(satir,) + b0.satirlar[1:]),) + d.bolumler[1:])
    assert goruntu.oku(json.loads(json.dumps(goruntu.yaz(yeni)))) == yeni


def test_sayisal_etki_adi_var():
    assert "sayisal" in SS.ETKI_ADI


# ── bağımsız doğrulama 2026-11-27 (DÜŞÜK-2, DÜŞÜK-4) ──
@pytest.mark.parametrize("o", [
    _karar(kriter="cap_govde", deger={"madde": [3, "m1"]}),               # madde yolu: başka kontrolün kriteri
    _karar(kriter="charpy", deger={"madde": [3, "m1"]}),
    _karar(kriter="yok_boyle_kriter", deger={"madde": [3, "m1"]}),
    _karar(kriter=None, deger={"madde": [3, "m1"]}),
    _karar(kontrol="yok_boyle_kontrol", deger={"madde": [3, "m1"]}),
    _karar(kontrol=["et_kalinligi"]),                                     # hashlenemez: TypeError değil KayitHatasi
    _karar(kontrol={"a": 1}, deger={"madde": [3, "m1"]}),
    _karar(kriter=["et"]),
    _karar(kriter={"a": 1}, deger={"madde": [3, "m1"]}),
    _karar(fazla="x"),                                                    # tanınmayan fazla anahtar
    _karar(deger={"madde": [3, "m1"]}, ek=1),
])
def test_sayisal_karar_bozuk_ek(o):
    with pytest.raises(kayit.KayitHatasi):
        kayit._siparis_ozel_kontrol([o])


# ── ileri uyum: şartnamesiz görüntü eski sürüm programca da okunabilsin ──
_YENI_ALANLAR = {"Iz": {"kiyas"}, "BoruSonucu": {"sartname_degerleri"}}


def _eski_okuyucu_alanlari(ham):
    """407a298'deki goruntu.oku mantığı: tur(**alanlar) yalnız o sürümdeki alanlarla çağrılır;
    fazla alan TypeError (GoruntuHatasi) verirdi. Yeni alanlar o sürümde yoktu."""
    fazla = []

    def gez(x):
        if isinstance(x, list):
            for v in x:
                gez(v)
        elif isinstance(x, dict):
            if "__tur" in x:
                eski = {f.name for f in dataclasses.fields(goruntu._TURLER[x["__tur"]])} - \
                    _YENI_ALANLAR.get(x["__tur"], set())
                fazla.extend(f"{x['__tur']}.{k}" for k in x if k != "__tur" and k not in eski)
            for v in x.values():
                gez(v)
    gez(ham)
    return fazla


def test_sartnamesiz_goruntu_yeni_alanlari_yazmaz():
    d = goruntu.oku(json.loads(ESKI_GORUNTU.read_text(encoding="utf-8")))
    ham = json.loads(json.dumps(goruntu.yaz(d)))
    assert _eski_okuyucu_alanlari(ham) == []
    assert goruntu.oku(ham) == d                                         # gidiş-dönüş korunur


def test_sartnameli_goruntu_yeni_alanlari_yazar():
    d = goruntu.oku(json.loads(ESKI_GORUNTU.read_text(encoding="utf-8")))
    sd = SartnameDegeri("et", (0.87, 0.87), (0.04, None), "Ş.4", "Md. 5.2", "siki")
    s0 = dataclasses.replace(d.sonuclar[0], sartname_degerleri=(sd,))
    yeni = dataclasses.replace(d, sonuclar=(s0,) + d.sonuclar[1:])
    ham = json.loads(json.dumps(goruntu.yaz(yeni)))
    assert "BoruSonucu.sartname_degerleri" in _eski_okuyucu_alanlari(ham)
    assert goruntu.oku(ham) == yeni
