# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Kullanıcının yazdığı sayının tek okuyucusu ve yazıcısı (V-5c4-25, V-5c4c-2, V-P7-30, V-KP-1).

Türkçe arayüz: virgül ondalık, nokta binlik ("1.500" = 1500, "1,5" = 1,5, "1.234,5" = 1234,5).
İngilizce arayüz: nokta ondalık, virgül binlik (V-KP-1 varsayımı). Binlik ayracı yalnız tam 3 haneli
gruplardan önce yazılabilir; bozuk gruplama ("1.5", "12.34", "1.2345") hatadır. Bu modül yalnız
`app.dil`e bağlıdır (döngüsel içe aktarma olmasın diye sartname / kaplama / duzenleme buradan okur).

Sınırlar: float aralığını aşan yazım ("1" × 400 → inf) hatadır; çok büyük sonlu değerler (ör. 1e300)
okunur, sınır denetimi çağıranın işidir. 15'ten çok anlamlı basamaklı yazım float duyarlığına
yuvarlanarak okunur; sayi_yaz 15 anlamlı basamak yazdığından böyle bir değerin yazımı kullanıcının
yazdığından farklı olabilir (değer kayıttaki float'tır)."""
import math
import re
from decimal import Decimal

from app.dil import _, etkin


class SayiHatasi(ValueError):
    """Yazım sayı olarak okunamadı (mesaj kullanıcıya gösterilir)."""


_GOVDE = re.compile(r"\d+(?:[.,]\d+)*|[.,]\d+", re.ASCII)
_ISARET = "+-\u2212"
# Baştaki / sondaki boşluk: JS String.prototype.trim kümesiyle aynı (tablet sayiOku; U+FEFF dahil,
# Python'un isspace saydığı \x1c-\x1f / \x85 hariç: onlar iki tarafta da hatadır)
_BOSLUK = "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a" \
          "\u2028\u2029\u202f\u205f\u3000\ufeff"


def _ayraclar(dil):
    return (",", ".") if (dil or etkin()) == "tr" else (".", ",")


def kural(dil=None):
    """Dilin sayı yazım kuralı (hata iletilerinde ve ipuçlarında)."""
    if (dil or etkin()) == "tr":
        return _("Ondalık ayracı virgül, binlik ayracı nokta; nokta yalnız tam 3 haneli gruptan önce "
                 "yazılır (ör. 1.234,5).")
    return _("Ondalık ayracı nokta, binlik ayracı virgül; virgül yalnız tam 3 haneli gruptan önce "
             "yazılır (ör. 1,234.5).")


def _hata(metin, dil):
    return SayiHatasi(_("'{d}' sayı olarak okunamadı: {kural}").format(d=metin, kural=kural(dil)))


def _tam_kisim(s, binlik):
    """Tam kısım: ayraçsız rakamlar ya da 1-3 haneli (sıfırla başlamayan) ilk grup + tam 3 haneli
    gruplar. Boş (ör. ",5") yalnız ondalıklı yazımda gelir."""
    if re.fullmatch(r"\d*", s, re.ASCII):
        return s
    gruplar = s.split(binlik)
    if (re.fullmatch(r"[1-9]\d{0,2}", gruplar[0], re.ASCII)
            and all(re.fullmatch(r"\d{3}", g, re.ASCII) for g in gruplar[1:])):
        return "".join(gruplar)
    return None


def sayi_oku(metin, dil=None):
    """Yazılan sayı → float; geçersizse SayiHatasi. `dil` verilmezse arayüz dili."""
    ondalik, binlik = _ayraclar(dil)
    t = metin.strip(_BOSLUK) if isinstance(metin, str) else ""
    isaret = ""
    if t[:1] and t[0] in _ISARET:
        isaret = "-" if t[0] in "-\u2212" else ""
        t = t[1:]
    if not _GOVDE.fullmatch(t) or t.count(ondalik) > 1:
        raise _hata(metin, dil)
    tam, __, kesir = t.partition(ondalik)
    tam = _tam_kisim(tam, binlik)
    if tam is None or (ondalik in t and not kesir) or (not tam and not kesir):
        raise _hata(metin, dil)
    if binlik in kesir:
        raise _hata(metin, dil)
    x = float(isaret + (tam or "0") + ("." + kesir if kesir else ""))
    if not math.isfinite(x):
        raise _hata(metin, dil)
    return x


def sayi_yaz(x, dil=None):
    """Kayıttaki sayının alandaki yazımı: 15 anlamlı basamak, binlik ayracı yok (gidiş-dönüş aynı
    değeri verir: 15 anlamlı basamağa kadar; daha uzun değer, ör. hesaplanmış 1/3, yuvarlanır);
    TR virgül, EN nokta. Çok büyük değer üstelsiz yazılır (1e300 → 301 haneli metin); float sınırındaki
    değer (≈1,8e308) yukarı yuvarlanınca okunamaz (sayi_oku hata verir; gerçek ölçülerde oluşmaz)."""
    s = format(x + 0.0, ".15g")       # D-5: -0,0 + 0,0 = 0,0 → "0" (sayi_goster / JS ile aynı)
    if "e" in s:
        s = format(Decimal(s), "f")
    return s.replace(".", ",") if (dil or etkin()) == "tr" else s
