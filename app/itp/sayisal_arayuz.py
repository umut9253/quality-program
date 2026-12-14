# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Sayısal şartname maddesi arayüzünün Qt'siz yardımcıları (Plan 5c-4c).

Madde penceresi (sartname_page.MaddeDialog) ve sayısal çakışma penceresi (sayisal_dialog) yalnız
burayı çağırır: hangi alan hangi kriter türünde açık, "standart değer örneği" metni, sayı yazımının
okunan hâli, "kendi değerim" cevabının kaydı. Motor (sayisal.py) değişmez; karar biçimi
`sayisal.karar_yaz`ın yazdığıyla aynıdır.
"""
from app.dil import N_, _
from app.itp import kaplama as KAPL
from app.itp import kriter_katalog as KK
from app.itp import sayisal as SY
from app.itp.sartname import SartnameHatasi, sayi_oku, sayisal_deger_dogrula

TUR_ADI = {KK.TOLERANS: N_("Tolerans: nominale göre − / + sapma (dar bant sıkı)"),
           KK.MIN: N_("En az: alt sınır (büyük değer sıkı)"),
           KK.MAKS: N_("En çok: üst sınır (küçük değer sıkı)"),
           KK.ARALIK: N_("Aralık: alt ve üst sınır (dar aralık sıkı)"),
           KK.YONSUZ: N_("Yönsüz: değer yazılır, standartla kıyas yapılmaz")}
# «Kendi değerim» alanlarının adları (masaüstü pencere ve tablet soru paneli ortak; 5d-2)
ALAN_ADI = {"eksi": N_("Eksi tolerans (işaretsiz)"), "arti": N_("Artı tolerans (işaretsiz)"),
            "alt": N_("Alt sınır"), "ust": N_("Üst sınır")}


def deger_alanlari(kriter):
    """Kriter türünde girilebilen değer alanları (spec §4.1: türe uygun alanlar etkin).
    Yönsüzde `_ham` ust'u, yoksa alt'ı okur: iki alan da açık."""
    tur = KK.SAYISAL_KRITERLER[kriter]["tur"]
    return {KK.TOLERANS: ("eksi", "arti"), KK.MIN: ("alt",), KK.MAKS: ("ust",)}.get(
        tur, ("alt", "ust"))


def sayi_goster(x, dil):
    """Pencerede / ipucunda sayı: en çok 4 ondalık, binlik ayracı yok; TR virgül, EN nokta."""
    from app.itp.yer_tutucu import sayi
    return sayi(x, dil, 4)


def okunan_goster(x, dil):
    """Kullanıcının yazdığından okunan sayının gösterimi (sayi_goster); gösterim yuvarlamasının
    sınırını aşan değer (|x| ≥ 1e22, hesap._yuvarlanabilir ValueError) SartnameHatasi olur: pencereler
    kırmızı hata gösterir, slotta istisna uygulamayı kapatmaz (yeniden inceleme YENİ-ORTA-1)."""
    try:
        return sayi_goster(x, dil)
    except ValueError as e:
        raise SartnameHatasi(str(e)) from None


def sayi_oku_goster(metin, birim, dil):
    """Kullanıcının yazdığının okunan hâli ("= 1,5 mm", §3.6); boşsa ''. Geçersiz ya da belirsiz
    yazımda (sartname.sayi_oku) ya da gösterilemeyecek kadar büyük değerde SartnameHatasi: pencere
    hatayı gösterir."""
    if not (metin or "").strip():
        return ""
    return f"= {okunan_goster(sayi_oku(metin, dil), dil)} {birim}".rstrip()


def standart_ornegi(kriter, dil):
    """Standart değer örneği (salt okunur bilgi; spec §4.1): katalogdaki dayanak, kaplama
    kriterinde ISO 21809 / DIN 30670-1 KRITERLER satır(lar)ının kabul değeri (sınıfa göre). Boru
    kriterinde değer kalemin çap / et / kalitesine bağlı olduğundan hesap yapılmaz (kalem yok), değer
    uydurulmaz; DIN Tablo 3 toplam kalınlığı kalemin DN'ine bağlıdır (aynı nedenle hesaplanmaz).
    Boru: "API 5L 47 Table 11". Kaplama: "ISO 21809-1 Tablo 9: sınıf A: 125 – 400 µm"."""
    from app.itp.yer_tutucu import SablonHatasi, kriter_degeri
    tanim = KK.SAYISAL_KRITERLER[kriter]
    # V-P7-29 / V-P7-31: ISO 21809 / DIN 30670-1 dayanağı TR arayüzde "Tablo", EN'de "Table"
    tanim = dict(tanim, dayanak=KAPL.atif_dili(tanim["dayanak"], dil))
    yol = tanim["yol"]
    if isinstance(yol, tuple):
        degerler = []
        for r in KAPL.tum_kriterler():
            if (r[0], r[2], r[3]) == yol[1:]:
                try:
                    d = kriter_degeri(r, dil)
                except SablonHatasi:
                    continue
                degerler.append(d if r[1] == "tümü" else _("sınıf {s}: {d}").format(s=r[1], d=d))
        if degerler:
            return f"{tanim['dayanak']}: " + "; ".join(degerler)
    if yol == "kaplama_din_tablo3":
        return _("{d}: standart değer kalemin DN'ine ve kalınlık sınıfına (n / v) göre siparişte "
                 "hesaplanır.").format(d=tanim["dayanak"])
    if yol is None:
        return _("{d}: standartta bu programın okuyabildiği sayısal değer yok (kıyas yapılmaz).") \
            .format(d=tanim["dayanak"])
    return _("{d}: standart değer kalemin çap / et / kalitesine göre siparişte hesaplanır.") \
        .format(d=tanim["dayanak"])


def ozel_deger_yaz(siparis_ozel, soru, deger):
    """Çakışma sorusuna "kendi değerim" cevabı: deger {eksi/arti | alt/ust, birim} yeni madde
    kuralıyla (katalog) doğrulanır, birimi kanonik yazılır, siparis_ozel'e yazılır. Aynı kontrol +
    kriter + kalem anahtarının eski sayısal kararı atılır (karar_yaz'ın kuralı). SartnameHatasi:
    pencere gösterir. Yeni liste."""
    deger = dict(deger)
    kanonik = KK.birim_esle(soru.kriter, deger.get("birim"))
    if kanonik is not None:
        deger["birim"] = kanonik
    sayisal_deger_dogrula(soru.kontrol, soru.kriter, deger)
    liste = SY.karar_yaz(siparis_ozel, soru, 0)       # anahtarın eski kararını atar, aday 0 yazar
    liste[-1] = dict(liste[-1], deger=deger)         # değeri kullanıcının girdiğiyle değiştir
    return liste


__all__ = ["ALAN_ADI", "SartnameHatasi", "TUR_ADI", "deger_alanlari", "okunan_goster", "ozel_deger_yaz",
           "sayi_goster", "sayi_oku_goster", "standart_ornegi"]
