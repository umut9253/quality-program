# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Kod partisi G (V-P7-1, Plan 7 G10): tablet ITP formu kaplama standardı, DN ve epoksi kat
kalınlıklarını masaüstüyle aynı kuralla taşır; sunucu seçenekleri ve form gidiş-dönüşü."""
import re
from pathlib import Path

import pytest

from app import dil
from app.itp import duzenleme as DZ, kaplama as KAPL, kayit as R
from app.itp.dokuman import DIN_SINIFLARI
from app.sayi_yazim import sayi_yaz

KARTLAR = {7: {"ad": "ÖRNEK MÜHENDİSLİK LTD.", "durum": "aktif"}}
DIN = "DIN 30670-1"
JS = Path(__file__).resolve().parents[1] / "tablet" / "web" / "app.js"


def kalem(**kw):
    k = {"no": "1", "psl": "PSL 2", "grade": "X52M", "D": "323,9", "t": "7,9", "boy_m": "12",
         "miktar_m": "100", "amac": "su", "dis_kaplama": "çıplak", "ic_kaplama": "çıplak",
         "kaplama_sinifi": None, "kaplama_kalinligi": ""}
    k.update(kw)
    return k


def form(kalemler):
    return {"sablon": "kp_kaplama",
            "baslik": {"dokuman_no": "KP-1", "rev": "0", "idc": "B", "tarih": "01.12.2026",
                       "proje": "P", "siparis_no": "S", "hazirlayan": "H", "inceleyen": "I",
                       "onaylayan": "O"},
            "musteri_id": 7, "belge_adi": "ÖRNEK MÜHENDİSLİK LTD.", "kalemler": kalemler,
            "onek_duzelt": False, "sartnameler": [], "kararlari_temizle": False,
            "siparis_ozel": []}


def test_kalem_oku_standart_dn_kat():
    k = DZ.kalem_oku(1, kalem(dis_kaplama="3LPE", dis_kaplama_standardi=DIN,
                              kaplama_sinifi="N", dn="300", kaplama_kalinligi=""))
    assert (k.dis_kaplama_standardi, k.dn, k.kaplama_kalinligi) == (
        DIN, 300, KAPL.din_kalinlik("n", 300).deger)          # boş = Tablo 3 n (masaüstü oto)
    k = DZ.kalem_oku(1, kalem(dis_kaplama="FBE", kat_kalinliklari="62,5 + 300"), "tr")
    assert (k.dis_kaplama_standardi, k.kat_kalinliklari_um) == ("ISO 21809-2", (62.5, 300.0))
    # standart gönderilmezse (eski istemci) varsayılan açıkça yazılır
    assert DZ.kalem_oku(1, kalem(dis_kaplama="3LPE", kaplama_sinifi="B")).dis_kaplama_standardi \
        == "ISO 21809-1"
    assert DZ.kalem_oku(1, kalem()).dis_kaplama_standardi is None


@pytest.mark.parametrize("alan, deger, mesaj", [
    ("dn", "300,5", "Satır 1: DN tam sayı"),
    ("dn", "abc", "Satır 1: DN"),
    ("kat_kalinliklari", "50 + x", "Satır 1: kaplama kalınlığı"),
])
def test_kalem_oku_hatalari(alan, deger, mesaj):
    k = kalem(dis_kaplama="3LPE", dis_kaplama_standardi=DIN, kaplama_sinifi="N", dn="300",
              kaplama_kalinligi="2,5")
    if alan == "kat_kalinliklari":
        k = kalem(dis_kaplama="FBE")
    k[alan] = deger
    with pytest.raises(ValueError, match=mesaj):
        DZ.kalem_oku(1, k, "tr")


def test_form_gidis_donus_din_ve_fbe():
    f = form([kalem(dis_kaplama="3LPE", dis_kaplama_standardi=DIN, kaplama_sinifi="S", dn="300",
                    kaplama_kalinligi="2,9"),
              kalem(no="2", dis_kaplama="FBE", kat_kalinliklari="50 + 300")])
    g = DZ.form_oku(f, KARTLAR, {})
    v = DZ.kayit_kur(g)
    R.tutarlilik_kontrol(v)
    geri = DZ.form_uret(v, KARTLAR, sayi_dili="tr")
    k0, k1 = geri["kalemler"]
    assert (k0["dis_kaplama_standardi"], k0["dn"], k0["kaplama_kalinligi"]) == (DIN, "300", "2,9")
    assert k1["kat_kalinliklari"] == "50 + 300" and k1["dis_kaplama_standardi"] == "ISO 21809-2"
    assert geri["kalinlik_oto"][0] == sayi_yaz(KAPL.din_kalinlik("n", 300).deger, "tr")
    assert DZ.form_oku({a: geri[a] for a in DZ.FORM_ALANLARI if a in geri}, KARTLAR, {}) == g


def test_kalinlik_uyarisi_genel():
    g = DZ.form_oku(form([kalem(dis_kaplama="3LPE", dis_kaplama_standardi=DIN,
                                kaplama_sinifi="N", dn="300", kaplama_kalinligi="1,9")]),
                    KARTLAR, {})
    s = DZ.hazirla(g, DZ.Ortam("ÖRNEK FİRMA", {}, KARTLAR))
    assert any("DIN 30670-1 Tablo 3 (n)" in u for u in s.uyarilar)


def test_sunucu_secenekleri_standart_ve_sinif():
    from app.sunucu import _itp_secenekler
    s = _itp_secenekler({}, {})
    assert s["kaplama_standartlari"] == {d: list(KAPL.standartlar(d))
                                         for d in ("çıplak", "3LPE", "3LPP", "FBE")}
    assert s["standart_siniflari"]["3LPE|" + DIN] == list(DIN_SINIFLARI)
    assert s["standart_siniflari"]["3LPE|ISO 21809-1"] == list(KAPL.siniflar("3LPE", "ISO 21809-1"))
    assert "FBE|ISO 21809-2" not in s["standart_siniflari"]
    assert s["epoksi_kaplamalar"] == ["FBE"]


def test_app_js_yeni_alanlar_es5():
    js = JS.read_text(encoding="utf-8")
    for alan in ("dis_kaplama_standardi", "kat_kalinliklari", "standart_siniflari",
                 "kaplama_standartlari", "epoksi_kaplamalar"):
        assert alan in js, alan
    assert not re.search(r"=>|\blet\b|\bconst\b|`", js)
