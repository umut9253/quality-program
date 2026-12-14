# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Kaplama kabul kriterleri — ISO 21809-1/-2 (app/itp/veri/iso21809.py) ve DIN 30670-1
(app/itp/veri/din30670.py; Plan 7)."""

from app.dil import N_, _, etkin
from app.sayi_yazim import SayiHatasi, sayi_oku, sayi_yaz
from app.itp.aralik import aralikta, tek_satir
from app.itp.dokuman import (DIN_30670, DIN_SINIFLARI, DIS_KAPLAMA_STANDARTLARI,
                             EKSTRUZYON_VARSAYILAN, EKSTRUZYON_YONTEMLERI, KAPLAMA_SINIFLARI)
from app.itp.hesap import Deger
from app.itp.veri import din30670 as DIN
from app.itp.veri import iso21809 as KAP

ATIF_KALINLIK = "ISO 21809-1 Table 2"
ATIF_DIN_KALINLIK = "DIN 30670-1 Tablo 3"
STANDARTLAR = (KAP.P1, KAP.P2, DIN.P)
# V-P7-6: yönteme özgü sayısal kriter → yöntem (DIN 30670-1 Tablo 5 soyulma)
EKSTRUZYON_KRITERI = {"d1_soyulma_hortum_20": "hortum", "d1_soyulma_sarma_20": "sarma"}
EKSTRUZYON_ADLARI = {"sarma": N_("sarma (side extrusion)"),
                     "hortum": N_("hortum (annular / crosshead extrusion)")}
_ATIF_STANDARTLARI = ("ISO 21809", "DIN 30670")


def atif_dili(atif, dil):
    """V-P7-29 / V-P7-31 (karar 2026-12-02): ISO 21809 / DIN 30670-1 atfı TR belge ve arayüzde
    "Tablo", EN'de "Table". Başka standardın atfı (API 5L vb.) değişmez."""
    if not atif.startswith(_ATIF_STANDARTLARI):
        return atif
    return atif.replace("Table", "Tablo") if dil == "tr" else atif.replace("Tablo", "Table")


def ekstruzyon_dogrula(yontem):
    """None → varsayılan (sarma); tanımsız yöntem ValueError."""
    from app.firma import ekstruzyon_dogrula as dogrula    # geç: firma bu paketi içe aktarıyor
    return EKSTRUZYON_VARSAYILAN if yontem is None else dogrula(yontem)


def ekstruzyon_disi(kriter, yontem):
    """KRITERLER kriter adı (TR) seçili yöntemin dışındaki bir ekstrüzyon yöntemine mi özgü
    ("Soyulma mukavemeti — hortum ekstrüzyonu ..."); V-P7-6."""
    return any(f"{y} ekstrüzyonu" in kriter for y in EKSTRUZYON_YONTEMLERI if y != yontem)


def standartlar(dis_kaplama):
    """Dış kaplamada seçilebilen kaplama standartları, ilki varsayılan (V-P7-1: ayrı sütun;
    birleşik "3LPE (DIN 30670-1)" seçeneği kalktı). Çıplakta ()."""
    return DIS_KAPLAMA_STANDARTLARI.get(dis_kaplama, ())


def varsayilan_standart(dis_kaplama):
    """Kaplama tipinden varsayılan standart: 3LPE / 3LPP ISO 21809-1, FBE ISO 21809-2; çıplak None."""
    return next(iter(standartlar(dis_kaplama)), None)


def min_kalinlik(sinif, kalinlik_sinifi, pm):
    """Pm (kg/m, yuvarlanmamış) aralığına göre min toplam kaplama kalınlığı (mm)."""
    s = tek_satir(KAP.KALINLIK,
                  lambda r: r[1] == sinif and r[2] == kalinlik_sinifi
                  and aralikta(pm, r[3], r[4] == "E", r[5], r[6] == "E"),
                  f"{ATIF_KALINLIK} {sinif}{kalinlik_sinifi} Pm={pm:.3f}")
    return Deger(s[7], s[8], ATIF_KALINLIK)


def din_kalinlik(kalinlik_sinifi, dn):
    """DIN 30670-1 Tablo 3: DN aralığına ve kalınlık sınıfına ("n" / "v") göre min toplam
    kaplama kalınlığı (mm). DN pozitif olmalı (tablonun ilk satırı "DN ≤ 100")."""
    s = tek_satir(DIN.KALINLIK,
                  lambda r: r[2] == kalinlik_sinifi and dn > 0
                  and aralikta(dn, r[3], r[4] == "E", r[5], r[6] == "E"),
                  f"{ATIF_DIN_KALINLIK} {kalinlik_sinifi} DN={dn}")
    return Deger(s[7], s[8], ATIF_DIN_KALINLIK)


def _din_mi(kalem):
    return kalem.dis_kaplama_standardi == DIN_30670


def toplam_kalinlik(kalem, pm):
    """(min toplam kalınlık mm, sipariş değeri mi). Eski kayıt: kalınlık sınıfından (Tablo 2).
    mm girilmişse o değer; Tablo 2 sınıf 1 değerine eşit değilse dayanağı sipariştir.
    DIN kalemi: mm, Tablo 3 n değerine eşit değilse dayanağı sipariştir (v de sipariş; V-P7-3)."""
    if _din_mi(kalem):
        return kalem.kaplama_kalinligi, kalem.kaplama_kalinligi != din_kalinlik("n", kalem.dn).deger
    if kalem.kaplama_kalinligi is None:
        return min_kalinlik(kalem.kaplama_sinifi, kalem.kalinlik_sinifi, pm).deger, False
    alt = min_kalinlik(kalem.kaplama_sinifi, 1, pm).deger
    return kalem.kaplama_kalinligi, kalem.kaplama_kalinligi != alt


def kalinlik_dayanagi(kalem, pm):
    """Kalınlık tablosundaki dayanak: "iso_tablo2" | "din_n" | "din_v" | "siparis"."""
    if _din_mi(kalem):
        mm = kalem.kaplama_kalinligi
        for ks in ("n", "v"):
            if mm == din_kalinlik(ks, kalem.dn).deger:
                return "din_" + ks
        return "siparis"
    return "siparis" if toplam_kalinlik(kalem, pm)[1] else "iso_tablo2"


def standart_alti(kalem, pm):
    """Girilen mm standardın en düşük değerinin (ISO Tablo 2 sınıf 1 / DIN Tablo 3 n) altındaysa
    (alt, atıf); değilse None. Engellemez, arayüz uyarır (kullanıcı kararı 2026-11-11)."""
    if kalem.kaplama_kalinligi is None:
        return None
    if _din_mi(kalem):
        alt, atif = din_kalinlik("n", kalem.dn).deger, f"{ATIF_DIN_KALINLIK} (n)"
    else:
        alt, atif = min_kalinlik(kalem.kaplama_sinifi, 1, pm).deger, "ISO 21809-1 Tablo 2"
    return (alt, atif) if kalem.kaplama_kalinligi < alt else None


def kalinlik_uyarilari(kalemler, sonuclar, dil=None):
    """Standardın en düşük değerinin altındaki kalınlıklar (engellemez; masaüstü ve tablet aynı
    metin; Plan 7 G10): sınıflı kaplamada girilen mm (ISO 21809-1 Tablo 2 sınıf 1 / DIN 30670-1
    Tablo 3 n), epoksi kaleminde kat toplamı µm (ISO 21809-2 Tablo 4 alt değeri). Döner: satırlar."""
    dil = dil or etkin()

    def s(x):
        return sayi_yaz(round(x, 4), dil)
    out = []
    for k, r in zip(kalemler, sonuclar):
        if (alt := standart_alti(k, r.pm)) is not None:
            out.append(_("Kalem {no}: {mm} mm (standart en az {alt} mm — {atif})").format(
                no=k.no, mm=s(k.kaplama_kalinligi), alt=s(alt[0]), atif=atif_dili(alt[1], dil)))
        katlar = epoksi_katlari(k)
        if katlar is not None and sum(katlar) < (ea := epoksi_standart_alt()):
            out.append(_("Kalem {no}: epoksi kat toplamı {um} µm (standart en az {alt} µm — "
                         "{atif})").format(no=k.no, um=s(sum(katlar)), alt=s(ea),
                                           atif=atif_dili(f"{KAP.P2} Table 4", dil)))
    return out


def kalem_standardi(kalem):
    """Kalemin dış kaplama standardı: kalemde yazılı olan (kod partisi G); alanı olmayan eski
    kayıtta kaplama tipinin varsayılanı (3LPE / 3LPP ISO 21809-1, FBE ISO 21809-2; çıplak None)."""
    if kalem.dis_kaplama_standardi is not None:
        return kalem.dis_kaplama_standardi
    return varsayilan_standart(kalem.dis_kaplama)


def siniflar(dis_kaplama, standart):
    """Kaplama sınıfı seçenekleri: ISO 21809-1 ("A","B") / ("C",), DIN ("N","S"); standart None
    (eski kayıt) varsayılan standardınki; sınıfsız ya da desteklenmeyen çift None."""
    if standart is None:
        standart = varsayilan_standart(dis_kaplama)
    if standart not in standartlar(dis_kaplama):
        return None
    if standart == DIN_30670:
        return DIN_SINIFLARI
    return KAPLAMA_SINIFLARI.get(dis_kaplama) if standart == KAP.P1 else None


def uygulanan_kalinlik(kalem, sonuc):
    """Dokümana yazılan min toplam kalınlık (mm) ve dayanağı (Plan 5c-4d): şartname değeri
    (`k1_toplam_kalinlik`; DIN kaleminde `d1_toplam_kalinlik`) varsa o ve SartnameDegeri; yoksa
    toplam_kalinlik ve "siparis" / "standart"."""
    kriter = "d1_toplam_kalinlik" if _din_mi(kalem) else "k1_toplam_kalinlik"
    sd = next((x for x in getattr(sonuc, "sartname_degerleri", ())
               if x.kriter == kriter), None)
    if sd is not None:
        return sd.uygulanan[0], sd
    mm, siparis = toplam_kalinlik(kalem, sonuc.pm)
    return mm, "siparis" if siparis else "standart"


def epoksi_katlari(kalem):
    """Epoksi (FBE) kat başına en az kalınlıklar (µm) ya da None (Kalem yalnız FBE'de izin verir)."""
    return kalem.kat_kalinliklari_um


def epoksi_standart_alt():
    """ISO 21809-2 Table 4 "Kaplama kalınlığı" alt değeri (µm), KRITERLER'den okunur."""
    s = tek_satir(kriterler(KAP.P2, "tümü"),
                  lambda r: r[2] == "uygulanmış kaplama" and r[3] == "Kaplama kalınlığı",
                  f"{KAP.P2} Kaplama kalınlığı")
    return s[7]


def siparis_ezer(kalem, kriter, pm):
    """Siparişte girilen değer şartname maddesini ezer mi: toplam kalınlık (ISO k1 / DIN d1)
    sipariş mm'si, ya da epoksi kat kalınlıkları girilmiş FBE kaleminde `k2_kalinlik`."""
    if kriter == "k2_kalinlik":
        return kalem_standardi(kalem) == KAP.P2 and epoksi_katlari(kalem) is not None
    if kriter in ("k1_toplam_kalinlik", "d1_toplam_kalinlik"):
        std = KAP.P1 if kriter == "k1_toplam_kalinlik" else DIN.P
        return kalem_standardi(kalem) == std and toplam_kalinlik(kalem, pm)[1]
    return False


def kat_oku(metin, dil=None):
    """Kat kalınlıkları metni (µm) → tuple; boş → None. "50 + 300", "50+300", "62,5" okunur
    (TR virgül ondalık / nokta binlik: "1.000" = 1000 µm; EN tersi; V-P7-30). Sınırlar Kalem
    doğrulamasındadır."""
    metin = metin.strip()
    if not metin:
        return None
    katlar = []
    for parca in metin.split("+"):
        try:
            x = sayi_oku(parca, dil)
        except SayiHatasi:
            raise ValueError(_("'{metin}' okunamadı: kat kalınlıklarını µm olarak '+' ile ayırın "
                               "(ör. 50 + 300)").format(metin=metin)) from None
        katlar.append(x)
    return tuple(katlar)


def kat_metni(katlar, dil=None):
    """Kat kalınlıkları gösterimi: "50 + 300"; TR ondalık virgül. Yuvarlamaz (kat_oku ile
    gidiş-dönüş aynı değeri verir)."""
    dil = dil or etkin()
    return " + ".join(sayi_yaz(k, dil) for k in katlar)


def tum_kriterler():
    """ISO 21809-1/-2 ve DIN 30670-1 kriter satırları, tek liste (kaynak sırası)."""
    return KAP.KRITERLER + DIN.KRITERLER


def kriterler(standart, sinif):
    """Standart + sınıfa uyan kriter satırları, kaynak sırasıyla ('tümü' her sınıfa dahil)."""
    return [r for r in tum_kriterler() if r[0] == standart and r[1] in (sinif, "tümü")]
