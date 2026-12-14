# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Kod partisi B (V-5c4-25, V-5c4c-5, V-5c4c-2, V-P7-30, V-KP-1): TR virgül ondalık / nokta binlik,
EN nokta ondalık / virgül binlik; tek okuyucu app/sayi_yazim.py, JS eşi tablet/web/app.js sayiOku."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from app import dil
from app.itp import kaplama as KAPL
from app.itp import sartname as S
from app.sayi_yazim import SayiHatasi, sayi_oku, sayi_yaz

TR_GECERLI = [("1.500", 1500), ("1,5", 1.5), ("2,500", 2.5), ("1.234,5", 1234.5), ("1.234.567", 1234567),
              ("-1.500", -1500), ("\u22121,5", -1.5), ("+3,25", 3.25), ("12", 12), ("0,5", 0.5), (",5", 0.5),
              ("  1.000 ", 1000), ("100.000,25", 100000.25), ("0", 0)]
TR_HATA = ["1.5", "12.34", "1.50", "1.2345", ".5", "1.", "1,2,3", "1,5,", "abc", "", "  ", "1 500", "1.23.456",
           "1,234.5", "0.500", "01.500", "--1", "1e3", "nan", "inf", "1.5,5", "1,", "-", "١٢",
           "1" * 400,                       # float taşması (inf): sonlu değil, hata (D1)
           "\x8512", "\x1c12", "12\x1f"]    # Python isspace ama JS trim değil: ikisi de hata (D4)
EN_GECERLI = [("1,500", 1500), ("1.5", 1.5), ("2.500", 2.5), ("1,234.5", 1234.5), ("1,234,567", 1234567),
              ("-1,500", -1500), ("\u22121.5", -1.5), ("12", 12), (".5", 0.5), ("0.5", 0.5)]
EN_HATA = ["1,5", "12,34", "1,50", "1,2345", ",5", "1,", "1.2.3", "1.234,5", "0,500", "abc", "", "1e3"]


@pytest.mark.parametrize("metin,beklenen", TR_GECERLI)
def test_tr_gecerli(metin, beklenen):
    assert sayi_oku(metin, "tr") == beklenen


@pytest.mark.parametrize("metin", TR_HATA)
def test_tr_hata(metin):
    with pytest.raises(SayiHatasi):
        sayi_oku(metin, "tr")


@pytest.mark.parametrize("metin,beklenen", EN_GECERLI)
def test_en_gecerli(metin, beklenen):
    assert sayi_oku(metin, "en") == beklenen


@pytest.mark.parametrize("metin", EN_HATA)
def test_en_hata(metin):
    with pytest.raises(SayiHatasi):
        sayi_oku(metin, "en")


@pytest.mark.parametrize("metin", ["\ufeff12", "12\ufeff", "\u00a012\u3000", "\u202f12\u2028", "\t12\n"])
def test_bosluk_js_trim_ile_ayni(metin):
    """D4: baştaki / sondaki boşluk kümesi JS String.trim ile aynı (U+FEFF dahil); JS eşi aynı tabloyla."""
    assert sayi_oku(metin, "tr") == 12 and sayi_oku(metin, "en") == 12


def test_dil_verilmezse_arayuz_dili(monkeypatch):
    monkeypatch.setattr(dil, "_etkin", "en")
    assert sayi_oku("1,500") == 1500
    monkeypatch.setattr(dil, "_etkin", "tr")
    assert sayi_oku("1,5") == 1.5


def test_hata_mesaji_kurali_soyler(monkeypatch):
    with pytest.raises(SayiHatasi, match="virgül"):
        sayi_oku("1.5", "tr")
    with pytest.raises(SayiHatasi, match="nokta"):
        sayi_oku("1,5", "en")


@pytest.mark.parametrize("x", [1234.5, 0.04, 1500, 114.3, 1e-5, 1e16, -2.5, 0, 219.1, 1234567.125, 62.5])
@pytest.mark.parametrize("d", ["tr", "en"])
def test_gidis_donus(x, d):
    assert sayi_oku(sayi_yaz(x, d), d) == x


def test_yazim_bicimi():
    assert sayi_yaz(1234.5, "tr") == "1234,5" and sayi_yaz(1234.5, "en") == "1234.5"
    assert sayi_yaz(1e-5, "tr") == "0,00001"


@pytest.mark.parametrize("d", ["tr", "en"])
def test_d5_eksi_sifir_isaretsiz(d):
    """D-5 (2026-12-09 denetim): -0,0 "0" yazılır (sayisal_arayuz.sayi_goster ve JS sayiGoster gibi)."""
    from app.itp.sayisal_arayuz import sayi_goster
    assert sayi_yaz(-0.0, d) == "0" == sayi_goster(-0.0, d)
    assert sayi_oku(sayi_yaz(-0.0, d), d) == 0


# ── sartname.sayi_oku (SartnameHatasi) ──
def test_sartname_sayi_oku_dile_gore():
    assert S.sayi_oku("1.500", "tr") == 1500 and S.sayi_oku("1,500", "en") == 1500
    with pytest.raises(S.SartnameHatasi):
        S.sayi_oku("1.5", "tr")


# ── kat_oku (V-P7-30) ──
@pytest.mark.parametrize("metin,d,beklenen", [("1.000", "tr", (1000.0,)), ("50 + 300", "tr", (50.0, 300.0)),
                                              ("62,5", "tr", (62.5,)), ("1.000 + 250,5", "tr", (1000.0, 250.5)),
                                              ("1,000", "en", (1000.0,)), ("62.5 + 300", "en", (62.5, 300.0))])
def test_kat_oku(metin, d, beklenen):
    assert KAPL.kat_oku(metin, d) == beklenen


@pytest.mark.parametrize("metin,d", [("1.5", "tr"), ("50 + 1.5", "tr"), ("1,5", "en"), ("50 +", "tr"), ("a", "tr")])
def test_kat_oku_hata(metin, d):
    with pytest.raises(ValueError):
        KAPL.kat_oku(metin, d)


@pytest.mark.parametrize("d", ["tr", "en"])
def test_kat_gidis_donus(d):
    katlar = (62.5, 1000.0, 300.0)
    assert KAPL.kat_oku(KAPL.kat_metni(katlar, d), d) == katlar


# ── JS eşi ──
JS = (Path(__file__).resolve().parent.parent / "tablet" / "web" / "app.js").read_text(encoding="utf-8")


def _js_sonuclari(girdiler):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node yok (gerçek tablette elle denenir)")
    m = re.search(r"^function sayiOku\(.*?^}", JS, re.S | re.M)
    assert m
    kod = (m.group(0) + "\nvar g = " + json.dumps(girdiler)
           + ";\nprocess.stdout.write(JSON.stringify(g.map(function (x) { return sayiOku(x[0], x[1]); })));")
    r = subprocess.run([node, "-e", kod], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_js_sayi_oku_python_ile_ayni():
    girdiler = ([[m, "tr"] for m, __ in TR_GECERLI] + [[m, "tr"] for m in TR_HATA if m != "١٢"]
                + [[m, d] for m in ("\ufeff12", "12\ufeff", "\u00a012\u3000", "\u202f12\u2028", "\t12\n")
                   for d in ("tr", "en")]
                + [[m, "en"] for m, __ in EN_GECERLI] + [[m, "en"] for m in EN_HATA])
    beklenen = []
    for m, d in girdiler:
        try:
            beklenen.append(sayi_oku(m, d))
        except SayiHatasi:
            beklenen.append(None)
    assert _js_sonuclari(girdiler) == beklenen
