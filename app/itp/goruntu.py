# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Oluşturulmuş dokümanın JSON anlık görüntüsü (Plan 5a).

Kilitli revizyon bu görüntüden Excel'e aktarılır: sonradan standart verisi ya da kod
değişse de müşteriye gidenin aynısı çıkar. Gidiş-dönüş birebirdir (test): tuple → JSON
dizisi; list ve dict etiketlenir ({"__liste": ...}, {"__sozluk": ...}); dataclass'lar tür
adıyla ({"__tur": "Satir", ...}). Yalnız dokuman/hesap modüllerindeki türler kabul edilir.
"""
import dataclasses

from app.itp import dokuman, hesap
from app.dil import _


# Eski görüntülerdeki Denetim alan adı şema 10 göçüyle (app/database.py) "firma" olur. Eksik
# Dokuman.firma (şema 6 öncesi) varsayılanla None olur.


# Sonradan eklenen varsayılanlı alanlar: değer varsayılana eşitse YAZILMAZ (okuyunca varsayılan
# gelir, gidiş-dönüş eşit kalır); böylece şartnamesiz yeni görüntüyü alanı bilmeyen eski sürüm
# program da okur (Plan 5c-4a: Iz.kiyas, BoruSonucu.sartname_degerleri; Plan 7: Kalem DIN / kat).
YENI_ALANLAR = {"Dokuman": {"kp_denetim_sutunlari": False,    # kod partisi H (2026-12-07)
                             "ekstruzyon": None},               # kod partisi G (V-P7-6)
                "Iz": {"kiyas": ""}, "BoruSonucu": {"sartname_degerleri": ()},
                "SartnameDegeri": {"kesin": False,                   # kod partisi E1 (2026-12-07)
                                   "tavan": None},                   # Y-3 (2026-12-09)
                "Kalem": {"dis_kaplama_standardi": None, "dn": None, "kat_kalinliklari_um": None}}


class GoruntuHatasi(Exception):
    """Görüntüye çevrilemeyen ya da tanınmayan değer."""


_TURLER = {t.__name__: t for m in (dokuman, hesap) for t in vars(m).values()
           if isinstance(t, type) and dataclasses.is_dataclass(t)}


def yaz(x):
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        ad = type(x).__name__
        if _TURLER.get(ad) is not type(x):
            raise GoruntuHatasi(_("Görüntüye yazılamayan tür: {ad}").format(ad=ad))
        yeni = YENI_ALANLAR.get(ad, {})
        return {"__tur": ad, **{f.name: yaz(getattr(x, f.name)) for f in dataclasses.fields(x)
                                if not (f.name in yeni and getattr(x, f.name) == yeni[f.name])}}
    if isinstance(x, tuple):
        return [yaz(v) for v in x]
    if isinstance(x, list):
        return {"__liste": [yaz(v) for v in x]}
    if isinstance(x, dict):
        if not all(isinstance(k, str) for k in x):
            raise GoruntuHatasi(_("Sözlük anahtarları metin olmalı."))
        return {"__sozluk": {k: yaz(v) for k, v in x.items()}}
    if x is None or isinstance(x, (str, bool, int, float)):
        return x
    raise GoruntuHatasi(_("Görüntüye yazılamayan değer: {name__}").format(name__=type(x).__name__))


def oku(x):
    if isinstance(x, list):
        return tuple(oku(v) for v in x)
    if isinstance(x, dict):
        if "__liste" in x:
            if not isinstance(x["__liste"], list):
                raise GoruntuHatasi(_("Bozuk görüntü: liste bekleniyordu."))
            return [oku(v) for v in x["__liste"]]
        if "__sozluk" in x:
            if not isinstance(x["__sozluk"], dict):
                raise GoruntuHatasi(_("Bozuk görüntü: sözlük bekleniyordu."))
            return {k: oku(v) for k, v in x["__sozluk"].items()}
        tur = _TURLER.get(x.get("__tur"))
        if tur is None:
            raise GoruntuHatasi(_("Tanınmayan görüntü türü: {d!r}").format(d=x.get('__tur')))
        alanlar = {k: oku(v) for k, v in x.items() if k != "__tur"}
        try:
            return tur(**alanlar)
        except TypeError as e:   # eksik / fazla alan
            raise GoruntuHatasi(_("Bozuk görüntü verisi ({name__}): {e}").format(name__=tur.__name__, e=e)) from None
    return x
