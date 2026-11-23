# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Kaplama kabul kriterleri — ISO 21809-1/-2 (app/itp/veri/iso21809.py)."""
from app.itp.aralik import aralikta, tek_satir
from app.itp.hesap import Deger
from app.itp.veri import iso21809 as KAP

ATIF_KALINLIK = "ISO 21809-1 Table 2"


def min_kalinlik(sinif, kalinlik_sinifi, pm):
    """Pm (kg/m, yuvarlanmamış) aralığına göre min toplam kaplama kalınlığı (mm)."""
    s = tek_satir(KAP.KALINLIK,
                  lambda r: r[1] == sinif and r[2] == kalinlik_sinifi
                  and aralikta(pm, r[3], r[4] == "E", r[5], r[6] == "E"),
                  f"{ATIF_KALINLIK} {sinif}{kalinlik_sinifi} Pm={pm:.3f}")
    return Deger(s[7], s[8], ATIF_KALINLIK)


def toplam_kalinlik(kalem, pm):
    """(min toplam kalınlık mm, sipariş değeri mi). Eski kayıt: kalınlık sınıfından (Tablo 2).
    mm girilmişse o değer; Tablo 2 sınıf 1 değerine eşit değilse dayanağı sipariştir."""
    if kalem.kaplama_kalinligi is None:
        return min_kalinlik(kalem.kaplama_sinifi, kalem.kalinlik_sinifi, pm).deger, False
    alt = min_kalinlik(kalem.kaplama_sinifi, 1, pm).deger
    return kalem.kaplama_kalinligi, kalem.kaplama_kalinligi != alt


def sinif1_alti(kalem, pm):
    """Girilen mm, Tablo 2 sınıf 1 (en düşük) değerinin altındaysa o değer; değilse None."""
    if kalem.kaplama_kalinligi is None:
        return None
    alt = min_kalinlik(kalem.kaplama_sinifi, 1, pm).deger
    return alt if kalem.kaplama_kalinligi < alt else None


def kriterler(standart, sinif):
    """Standart + sınıfa uyan kriter satırları, kaynak sırasıyla ('tümü' her sınıfa dahil)."""
    return [r for r in KAP.KRITERLER if r[0] == standart and r[1] in (sinif, "tümü")]
