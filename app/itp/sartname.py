# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Şartname kütüphanesi kuralları (Plan 5b). Qt'siz: masaüstü ve (5d) tablet aynı kodu kullanır.

Kayıt (veritabanı `sartname` bölümü, JSON; bir kayıt = bir revizyon): kurum, ad, tur (genel /
ozel = özel teknik), no, rev, rev_sira, yayim_tarihi, kaynak_klasor, not, durum, gruplar, maddeler.
- Durum: taslak → yururlukte ("Yürürlüğe al") | revize ("Yeni rev"). Kilitli kayıt düzenlenmez;
  yanlış maddeyi yalnız Yönetici gerekçeyle düzeltir (kilitli_duzelt_kontrol, B6).
- Aile = aynı kurum + ad; revizyon zinciri rev_sira ile yalnız "Yeni rev"den büyür.
- Madde türleri: sayisal / metin / ek_satir / uygulanmaz; hedef `kontrol` ortak kontrol
  listesinden (app/itp/kontrol.py). grup "" = zorunlu, dolu = isteğe bağlı grubun id'si (B1, B2).
- ek_satir "etki": "ek" (standart metnin arkasına) | "yerine" (standart kabulün yerine);
  eksik = "ek" (Plan 5c-1 C3).
- sayisal (Plan 5c-4a; kriter anlamı app/itp/kriter_katalog.py): kriter, birim; değer türe göre
  alt (min) / ust (maks) / alt+ust (aralık) / eksi+arti (tolerans, ikisi de pozitif: V-5c4-15 b) ya
  da carpan (standart değerin katı, V-5c4-3); isteğe bağlı bos_uc ("standart" | "sinirsiz"),
  cap_aralik / et_aralik ([en az | None, en çok | None]; açık uç) + cap_dahil / et_dahil
  ([bool, bool], eksik = ikisi dahil; V-5c4-5), kalite (kalite listesi, V-5c4-4 b), metin {tr, en}.
  Kod partisi E1: kesin (bool; kaplama en az / en çok kesin sınırı, V-5c4e-6), tavan (formül +
  tavan, standart birimde, V-5c4e-7), yalniz_tam_kalinlik (bool; mandrel, V-5c4e-8).
  Yapı denetimi (her yazma) eski maddeyi (serbest birim, alt/üst tolerans) reddetmez (§2.5);
  katalog=True (yürürlüğe alma, 5c-4c madde penceresi) birimi ve tür–alan uyumunu da denetler.
- musteri_id (kullanıcı kararı 2026-12-07, V-5c4c-10 / V-5d2-23): her şartname tek bir müşteriye
  aittir (müşteri kartı id'si); siparişte yalnız siparişin müşterisinin şartnameleri seçilebilir.
  None = müşterisiz (yalnız şema 11 göçünden kalan eski kayıt): hiçbir siparişte seçilemez, kütüphane
  listesinde ⚠ ile görünür, «Müşteriyi ata» ile bütün ailesi bir karta bağlanır. Müşteri ailenin
  özelliğidir: yeni rev / gerekçeli düzeltme değiştiremez; tek revizyonlu taslakta değişebilir.
"""
import math

from app import kimlik
from app.itp.kontrol import KONTROLLER
from app.itp import kriter_katalog as KK
from app.itp.hesap import YUVARLAMA_SINIRI
from app.search_utils import tr_fold
from app.dil import N_, _
from app.sayi_yazim import SayiHatasi
from app.sayi_yazim import sayi_oku as _sayi_oku

TASLAK, YURURLUKTE, REVIZE = "taslak", "yururlukte", "revize"
KILITLI = (YURURLUKTE, REVIZE)
TURLER = ("genel", "ozel")
MADDE_TURLERI = ("sayisal", "metin", "ek_satir", "uygulanmaz")
SUTUNLAR = ("karakteristik", "kabul", "frekans", "kayit", "denetim")
SATIR_ALANLARI = ("aktivite", "karakteristik", "kabul", "frekans", "sorumlu", "kayit", "denetim")
ETKILER = ("ek", "yerine")      # ek_satir (Plan 5c-1 C3)
_SATIR_ADI = {"aktivite": N_("aktivite"), "karakteristik": N_("karakteristik"),
              "kabul": N_("kabul kriteri"), "frekans": N_("frekans"), "sorumlu": N_("sorumlu"),
              "kayit": N_("kayıt"), "denetim": N_("denetim"),
              "denetim_ucuncu": N_("3rd Party denetimi"), "denetim_musteri": N_("müşteri denetimi")}
ALANLAR = ("kurum", "ad", "tur", "no", "rev", "rev_sira", "yayim_tarihi", "kaynak_klasor", "not",
           "durum", "gruplar", "maddeler", "musteri_id")
_METIN_ALANLARI = ("kurum", "ad", "no", "rev", "yayim_tarihi", "kaynak_klasor", "not")


class SartnameHatasi(Exception):
    """Kural ihlali; mesaj kullanıcıya gösterilir."""


def kayit_kur(kurum, ad, tur="genel", musteri_id=None):
    return {"kurum": kurum.strip(), "ad": ad.strip(), "tur": tur, "no": "", "rev": "0",
            "rev_sira": 0, "yayim_tarihi": "", "kaynak_klasor": "", "not": "", "durum": TASLAK,
            "gruplar": [], "maddeler": [], "musteri_id": musteri_id}


def kilitli(veri):
    return veri["durum"] in KILITLI


def kayit_adi(veri):
    return f"{veri['kurum']} / {veri['ad']} Rev.{veri['rev']}"


def _aile(veri):
    return tr_fold(veri["kurum"].strip()), tr_fold(veri["ad"].strip())


def kaydet_kontrol(kayitlar, veri, haric=None, aile=True):
    """aile: aynı kurum + ad'lı başka kayıt varken yeni kayıt / ad değişikliği reddedilir
    (yeni revizyon yalnız «Yeni rev»le; yeni_rev aile=False verir)."""
    if not veri["kurum"].strip():
        raise SartnameHatasi(_("Kurum boş olamaz."))
    if not veri["ad"].strip():
        raise SartnameHatasi(_("Şartname adı boş olamaz."))
    if kilitli(veri):
        raise SartnameHatasi(_("Kayıt kilitli; kaydedilemez."))
    tekillik_kontrol(kayitlar, veri, haric, aile)


def tekillik_kontrol(kayitlar, veri, haric=None, aile=True):
    """Kurum + ad + rev tekil; aile=True ise başka kayıt aynı aileye giremez."""
    hedef = _aile(veri) + (tr_fold(veri["rev"].strip()),)
    for i, r in enumerate(kayitlar):
        if i != haric and _aile(r) + (tr_fold(r["rev"].strip()),) == hedef:
            raise SartnameHatasi(_("{d} zaten var.").format(d=kayit_adi(veri)))
    if not aile:
        return
    ayni_aile = haric is not None and _aile(kayitlar[haric]) == _aile(veri)
    if not ayni_aile and any(i != haric and _aile(r) == _aile(veri)
                             for i, r in enumerate(kayitlar)):
        raise SartnameHatasi(_("{d} / {d2} zaten var; yeni revizyon için «Yeni rev»i kullanın.").format(d=veri['kurum'], d2=veri['ad']))


def _metin(x, yer, tam):
    if not (isinstance(x, dict) and isinstance(x.get("tr"), str)
            and isinstance(x.get("en"), str)):
        raise SartnameHatasi(_("{yer}: TR/EN metin alanı geçersiz.").format(yer=yer))
    if tam and not x["tr"].strip():
        raise SartnameHatasi(_("{yer}: TR metin boş.").format(yer=yer))


def _sayi_ya_da_bos(x):
    """Sayı (bool değil, sonlu) ya da None. Y-4: yuvarlanamayacak kadar büyük sayı (|x| ≥ 1e22,
    hesap.YUVARLAMA_SINIRI; belge üretiminde yer_tutucu.sayi hata verirdi) kayıtta reddedilir."""
    if x is None:
        return True
    if not (isinstance(x, (int, float)) and not isinstance(x, bool)
            and not (isinstance(x, float) and not math.isfinite(x))):
        return False
    if not abs(x) < YUVARLAMA_SINIRI:
        raise SartnameHatasi(_("Sayı sonsuz, geçersiz ya da çok büyük; yuvarlanamaz ({x}).")
                             .format(x=x))
    return True


def _aralik(x, dahil, yer):
    """Çap / et aralığı; kullanıcı kararı 2026-11-02: sınır kesin pozitif. 5c-4a (V-5c4-5): bir uç
    boş (None = açık uç) olabilir, ikisi birden değil; dahil = [alt dahil, üst dahil] (eksik = dahil)."""
    if x is None:
        if dahil is not None:
            raise SartnameHatasi(_("{yer}: aralık yokken dahil bayrağı verilemez.").format(yer=yer))
        return
    if not (isinstance(x, list) and len(x) == 2 and all(_sayi_ya_da_bos(v) for v in x)
            and any(v is not None for v in x) and all(v is None or v > 0 for v in x)
            and (None in x or x[0] <= x[1])):
        raise SartnameHatasi(_("{yer}: aralık [en az, en çok] olmalı.").format(yer=yer))
    if dahil is not None and not (isinstance(dahil, list) and len(dahil) == 2
                                  and all(isinstance(b, bool) for b in dahil)):
        raise SartnameHatasi(_("{yer}: dahil bayrağı [alt, üst] doğru/yanlış olmalı.").format(yer=yer))


def sayi_oku(metin, dil=None):
    """Kullanıcının yazdığı sayı (V-5c4-25): TR virgül ondalık / nokta binlik ("1.500" = 1500,
    "2,500" = 2,5, "1.234,5" = 1234,5); EN tersi (V-KP-1). Binlik ayracı yalnız tam 3 haneli
    gruptan önce yazılır, bozuk gruplama ("1.5", "12.34") hatadır. Okuyucu app/sayi_yazim.py'dedir.
    `dil` verilmezse arayüz dili. Döner: float."""
    try:
        return _sayi_oku(metin, dil)
    except SayiHatasi as h:
        raise SartnameHatasi(str(h)) from None


_DEGER_ALANLARI = ("alt", "ust", "eksi", "arti")


def _sayisal_dogrula(m, yer, tam, katalog):
    kriter = m.get("kriter")
    if kriter not in KK.kriterleri(m["kontrol"], eski=True):
        raise SartnameHatasi(_("{yer}: '{d}' kontrolünde '{d2}' sayısal kriteri yok.").format(yer=yer, d=m['kontrol'], d2=kriter))
    tanim = KK.SAYISAL_KRITERLER[kriter]
    alt, ust = m.get("alt"), m.get("ust")
    if not (_sayi_ya_da_bos(alt) and _sayi_ya_da_bos(ust)
            and isinstance(m.get("birim"), str)):
        raise SartnameHatasi(_("{yer}: alt/üst sayı ya da boş, birim metin olmalı.").format(yer=yer))
    if alt is not None and ust is not None and alt > ust:
        raise SartnameHatasi(_("{yer}: alt sınır üst sınırdan büyük.").format(yer=yer))
    for a, ad in (("eksi", N_("eksi tolerans")), ("arti", N_("artı tolerans"))):
        v = m.get(a)
        if not (_sayi_ya_da_bos(v) and (v is None or v >= 0)):
            raise SartnameHatasi(_("{yer}: {ad} boş ya da sıfır/pozitif sayı olmalı (işaretsiz "
                                   "girilir).").format(yer=yer, ad=_(ad)))
        if v is not None and tanim["tur"] != KK.TOLERANS:
            raise SartnameHatasi(_("{yer}: eksi/artı yalnız tolerans türündeki kriterde girilir.")
                                 .format(yer=yer))
    carpan = m.get("carpan")
    if carpan is not None:
        if not (_sayi_ya_da_bos(carpan) and carpan > 0):
            raise SartnameHatasi(_("{yer}: çarpan pozitif sayı olmalı.").format(yer=yer))
        if any(m.get(a) is not None for a in _DEGER_ALANLARI):
            raise SartnameHatasi(_("{yer}: çarpan ile değer birlikte girilmez; birini seçin.")
                                 .format(yer=yer))
    _ek_alanlar(m, kriter, tanim, yer)
    if m.get("bos_uc", KK.BOS_UCLAR[0]) not in KK.BOS_UCLAR:
        raise SartnameHatasi(_("{yer}: boş uç «standart kalır» ya da «sınırsız» olmalı.").format(yer=yer))
    _aralik(m.get("cap_aralik"), m.get("cap_dahil"), _("{yer} çap").format(yer=yer))
    _aralik(m.get("et_aralik"), m.get("et_dahil"), _("{yer} et").format(yer=yer))
    kalite = m.get("kalite")
    if kalite is not None and not (
            isinstance(kalite, list) and kalite
            and all(isinstance(k, str) and k and k.strip() == k for k in kalite)
            and len(set(kalite)) == len(kalite)):
        raise SartnameHatasi(_("{yer}: kalite listesi boş olmayan, tekrarsız kalite adları olmalı.")
                             .format(yer=yer))
    if m.get("metin") is not None:
        _metin(m["metin"], yer, False)
    if tam and carpan is None and all(m.get(a) is None for a in _DEGER_ALANLARI):
        if tanim["tur"] == KK.TOLERANS:
            raise SartnameHatasi(_("{yer}: eksi ya da artı toleranstan en az biri girilmeli.")
                                 .format(yer=yer))
        raise SartnameHatasi(_("{yer}: alt ya da üst sınırdan en az biri girilmeli.").format(yer=yer))
    if katalog:
        _katalog_dogrula(m, tanim, yer)


def _ek_alanlar(m, kriter, tanim, yer):
    """Kod partisi E1 alanları (yeni; eski kayıtta yok, her yazmada denetlenir)."""
    kesin, tavan, tam = m.get("kesin"), m.get("tavan"), m.get("yalniz_tam_kalinlik")
    if kesin is not None and not isinstance(kesin, bool):
        raise SartnameHatasi(_("{yer}: kesin sınır işareti doğru/yanlış olmalı.").format(yer=yer))
    if kesin and not (KK.kesin_olabilir(kriter) and m.get("carpan") is None):
        raise SartnameHatasi(_("{yer}: kesin sınır (> / <) yalnız kaplama kriterinin en az / en çok "
                               "değerinde, çarpansız girilir.").format(yer=yer))
    if tavan is not None:
        if not (_sayi_ya_da_bos(tavan) and tavan > 0):
            raise SartnameHatasi(_("{yer}: tavan pozitif sayı olmalı.").format(yer=yer))
        if not (KK.tavan_olabilir(kriter, m.get("birim")) and m.get("carpan") is None):
            raise SartnameHatasi(_("{yer}: tavan («en çok … {b}») yalnız formül birimli (ör. %t) "
                                   "en çok değerinde, çarpansız girilir.")
                                 .format(yer=yer, b=tanim["birim"]))
    if tam is not None and not isinstance(tam, bool):
        raise SartnameHatasi(_("{yer}: yalnız tam kalınlık işareti doğru/yanlış olmalı.").format(yer=yer))
    if tam and kriter != "mandrel":
        raise SartnameHatasi(_("{yer}: «yalnız tam kalınlık» yalnız mandrel kriterinde girilir.")
                             .format(yer=yer))


def _kesisir(a, b):
    """İki (aralık, dahil) boyutu bir ortak değere izin veriyor mu: aralık None = sınırsız; bir uç None
    = açık uç; dahil eksikse [True, True] (sayisal._kapsar ile aynı kural)."""
    def uclar(x):
        aralik, dahil = x
        if aralik is None:
            return -math.inf, True, math.inf, True
        ad, ud = dahil or (True, True)
        return (-math.inf if aralik[0] is None else aralik[0], ad,
                math.inf if aralik[1] is None else aralik[1], ud)
    a1, ad1, u1, ud1 = uclar(a)
    a2, ad2, u2, ud2 = uclar(b)
    alt, alt_d = (a1, ad1) if a1 > a2 else (a2, ad2) if a2 > a1 else (a1, ad1 and ad2)
    ust, ust_d = (u1, ud1) if u1 < u2 else (u2, ud2) if u2 < u1 else (u1, ud1 and ud2)
    return alt < ust or (alt == ust and alt_d and ust_d)


def _madde_kesisir(m, n):
    kalite = [m.get("kalite"), n.get("kalite")]
    if None not in kalite and not ({q.casefold() for q in kalite[0]}
                                   & {q.casefold() for q in kalite[1]}):
        return False
    return all(_kesisir((m.get(f"{a}_aralik"), m.get(f"{a}_dahil")),
                        (n.get(f"{a}_aralik"), n.get(f"{a}_dahil"))) for a in ("cap", "et"))


def aralik_cakisma_kontrol(maddeler):
    """Aynı şartnamede aynı sayısal kriterin iki maddesi çap / et / kalite aralığıyla aynı kaleme
    uyabiliyorsa hata (spec §3.2-5; motor da `sayisal._kriter_coz`'da aynı şartnamenin iki maddesini
    reddeder). Gruplar bağımsız seçilebildiğinden grup ayrımı yapılmaz. Yalnız yürürlüğe almada
    (katalog=True) çağrılır."""
    sayisallar = [m for m in maddeler if m.get("tur") == "sayisal"]
    for i, m in enumerate(sayisallar):
        for n in sayisallar[i + 1:]:
            if m["kriter"] == n["kriter"] and _madde_kesisir(m, n):
                ad = KK.SAYISAL_KRITERLER[m["kriter"]]["ad"]
                raise SartnameHatasi(_("«{ad}» için {a} ve {b} maddeleri aynı kalemlere uyabilir: "
                                       "çap / et / kalite aralıkları çakışmamalı.")
                                     .format(ad=_(ad), a=m.get("kaynak") or m["id"],
                                             b=n.get("kaynak") or n["id"]))


def _katalog_dogrula(m, tanim, yer):
    """Yeni madde kuralı: eski ad yok, birim katalogda, değer alanı kriter türüne uygun."""
    if tanim["eski"]:
        raise SartnameHatasi(_("{yer}: '{d}' eski kriter adı; yeni maddede seçilmez (ör. Charpy "
                               "için gövde / kaynak, ortalama / tekil).").format(yer=yer, d=m["kriter"]))
    if not (m.get("carpan") is not None and m["birim"] == "") and KK.birim_esle(m["kriter"], m["birim"]) is None:
        raise SartnameHatasi(_("{yer}: birim '{d}' bu kriterde kullanılamaz; izinli: {izinli}.")
                             .format(yer=yer, d=m["birim"], izinli=", ".join(tanim["birimler"])))
    kanonik = KK.birim_esle(m["kriter"], m["birim"])
    if kanonik is not None and kanonik != m["birim"]:   # kayda yalnız kanonik yazım (motor eşleme yapmaz)
        raise SartnameHatasi(_("{yer}: birim '{d}' yerine '{k}' yazın.")
                             .format(yer=yer, d=m["birim"], k=kanonik))
    tur, dolu = tanim["tur"], {a for a in _DEGER_ALANLARI if m.get(a) is not None}
    if tur == KK.TOLERANS and dolu & {"alt", "ust"}:
        raise SartnameHatasi(_("{yer}: tolerans kriterinde değer eksi / artı tolerans olarak girilir "
                               "(alt / üst eski biçim).").format(yer=yer))
    if tur == KK.MIN and "ust" in dolu:
        raise SartnameHatasi(_("{yer}: bu kriter «en az» türünde; yalnız alt sınır girilir.").format(yer=yer))
    if tur == KK.MAKS and "alt" in dolu:
        raise SartnameHatasi(_("{yer}: bu kriter «en çok» türünde; yalnız üst sınır girilir.").format(yer=yer))


# bos_uc: V-5c4d-6 en uçlar birleşimi adayının «sınırsız» ucu (kod partisi E1)
_KARAR_ALANLARI = frozenset(_DEGER_ALANLARI + ("carpan", "birim", "bos_uc"))


def sayisal_deger_dogrula(kontrol, kriter, deger):
    """Siparişe özel sayısal karar değeri (5c-4 §2.4): yeni madde kuralıyla (katalog) aynı; aralık,
    kalite, boş uç gibi koşullar kararda olmaz (karar tek kaleme verilir)."""
    if kontrol not in KONTROLLER:
        raise SartnameHatasi(_("Bilinmeyen kontrol '{d}'.").format(d=kontrol))
    if not (isinstance(deger, dict) and set(deger) <= _KARAR_ALANLARI):
        raise SartnameHatasi(_("Sayısal karar değeri biçimi geçersiz."))
    m = dict(deger, kontrol=kontrol, kriter=kriter)
    _sayisal_dogrula(m, _("Sipariş kararı"), tam=True, katalog=True)


def madde_dogrula(m, grup_idleri, tam=False, katalog=False):
    """Yapı her yazmada denetlenir; tam=True (yürürlüğe alma / kilitli kayıt) içerik de dolu;
    katalog=True (yürürlüğe alma, madde penceresi) sayısal maddede birim / tür uyumu da (5c-4a)."""
    if not isinstance(m, dict):
        raise SartnameHatasi(_("Madde biçimi geçersiz."))
    yer = _("Madde {d}").format(d=m.get('kaynak') or m.get('id') or '?')
    for a in ("id", "kontrol", "grup", "kaynak", "tur"):
        if not isinstance(m.get(a), str):
            raise SartnameHatasi(_("{yer}: '{a}' alanı eksik.").format(yer=yer, a=a))
    if not m["id"]:
        raise SartnameHatasi(_("{yer}: id boş.").format(yer=yer))
    if m["kontrol"] not in KONTROLLER:
        raise SartnameHatasi(_("{yer}: bilinmeyen kontrol '{d}'.").format(yer=yer, d=m['kontrol']))
    if m["grup"] and m["grup"] not in grup_idleri:
        raise SartnameHatasi(_("{yer}: tanımsız grup '{d}'.").format(yer=yer, d=m['grup']))
    tur = m["tur"]
    if tur == "sayisal":
        _sayisal_dogrula(m, yer, tam, katalog)
    elif tur == "metin":
        if m.get("sutun") not in SUTUNLAR:
            raise SartnameHatasi(_("{yer}: değişen sütun {SUTUNLAR} olmalı.").format(yer=yer, SUTUNLAR=SUTUNLAR))
        _metin(m.get("metin"), yer, tam)
    elif tur == "ek_satir":
        satir = m.get("satir")
        if not isinstance(satir, dict):
            raise SartnameHatasi(_("{yer}: ek satır TR/EN metin alanı geçersiz.").format(yer=yer))
        for a in SATIR_ALANLARI:
            _metin(satir.get(a), _("{yer} {alan}").format(yer=yer, alan=_(_SATIR_ADI[a])),
                   tam and a in ("karakteristik", "kabul"))   # Antigravity BULGU-02
        if m.get("yeni_bolum") is not None:
            _metin(m["yeni_bolum"], _("{yer} yeni bölüm").format(yer=yer), tam)
        if m.get("etki", "ek") not in ETKILER:
            raise SartnameHatasi(_("{yer}: etki «Ek şart» ya da «Yerine geçer» olmalı.").format(yer=yer))
    elif tur == "uygulanmaz":
        _metin(m.get("gerekce"), _("{yer} gerekçe").format(yer=yer), tam)
    else:
        raise SartnameHatasi(_("{yer}: bilinmeyen madde türü '{tur}'.").format(yer=yer, tur=tur))


def tutarlilik_kontrol(veri, katalog=False):
    """Veritabanına yazılan her şartname kaydı (5a denetim BULGU-01 dersi): biçim, durum,
    gruplar, madde yapısı; kilitli kayıtta içerik de tam (yürürlüğe alma koşulu korunur).
    katalog=True yalnız yürürlüğe almada: eski kilitli kayıtlar yazılabilir kalır (5c-4a §2.5)."""
    if not isinstance(veri, dict):
        raise SartnameHatasi(_("Kayıt biçimi geçersiz."))
    eksik = [a for a in ALANLAR if a not in veri]
    if eksik:
        raise SartnameHatasi(_("Kayıtta eksik alan: {d}").format(d=', '.join(eksik)))
    if veri["durum"] not in (TASLAK,) + KILITLI:
        raise SartnameHatasi(_("Bilinmeyen kayıt durumu: {d!r}").format(d=veri['durum']))
    if veri["tur"] not in TURLER:
        raise SartnameHatasi(_("Bilinmeyen şartname türü: {d!r}").format(d=veri['tur']))
    for a in _METIN_ALANLARI:
        if not isinstance(veri[a], str):
            raise SartnameHatasi(_("'{a}' alanı metin olmalı.").format(a=a))
    if not isinstance(veri["rev_sira"], int) or isinstance(veri["rev_sira"], bool):
        raise SartnameHatasi(_("rev_sira tam sayı olmalı."))
    kid = veri["musteri_id"]
    if kid is not None and not (isinstance(kid, int) and not isinstance(kid, bool) and kid > 0):
        raise SartnameHatasi(_("Müşteri kimliği pozitif tam sayı olmalı."))
    if not (isinstance(veri["gruplar"], list) and isinstance(veri["maddeler"], list)):
        raise SartnameHatasi(_("Gruplar ve maddeler liste olmalı."))
    tam = kilitli(veri)
    if tam and not (veri["ad"].strip() and veri["rev"].strip()):
        raise SartnameHatasi(_("Kilitli şartnamede ad ve rev boş olamaz."))
    if tam and not veri["maddeler"]:
        raise SartnameHatasi(_("Kilitli şartnamede en az bir madde olmalı."))
    idler = []
    for g in veri["gruplar"]:
        if not (isinstance(g, dict) and isinstance(g.get("id"), str) and g["id"]):
            raise SartnameHatasi(_("Grup biçimi geçersiz."))
        _metin(g.get("ad"), _("Grup {d}").format(d=g['id']), tam)
        idler.append(g["id"])
    if len(set(idler)) != len(idler):
        raise SartnameHatasi(_("Grup id'leri tekrar ediyor."))
    midler = []
    for m in veri["maddeler"]:
        madde_dogrula(m, idler, tam=tam, katalog=katalog)
        midler.append(m["id"])
    if len(set(midler)) != len(midler):
        raise SartnameHatasi(_("Madde id'leri tekrar ediyor."))
    if katalog:
        aralik_cakisma_kontrol(veri["maddeler"])


def yururluge_al(veri):
    if veri["durum"] != TASLAK:
        raise SartnameHatasi(_("Yalnız taslak revizyon yürürlüğe alınabilir."))
    if not veri["ad"].strip() or not veri["rev"].strip():
        raise SartnameHatasi(_("Şartname adı ve rev boş olamaz."))
    if not veri["maddeler"]:
        raise SartnameHatasi(_("Yürürlüğe almak için en az bir madde olmalı."))
    yeni = dict(veri, durum=YURURLUKTE)
    tutarlilik_kontrol(yeni, katalog=True)
    return yeni


def en_yuksek_mi(kayitlar, veri):
    siralar = [r["rev_sira"] for r in kayitlar if _aile(r) == _aile(veri)]
    if not siralar:
        raise SartnameHatasi(_("{d} / {d2} kayıtlarda yok; liste yenilenmiş olabilir.").format(d=veri['kurum'], d2=veri['ad']))
    return veri["rev_sira"] == max(siralar)


def _sonraki_rev(rev):
    r = rev.strip()
    if not r.isdigit():
        raise SartnameHatasi(_("Rev '{rev}' sayısal değil; yeni rev'i girin.").format(rev=rev))
    return str(int(r) + 1).zfill(len(r))


def yeni_rev(kayitlar, veri, yeni_rev=None):
    """Kaynak taslaksa revize olur (kilitlenir); zaten kilitliyse dokunulmaz (eski None)."""
    if not en_yuksek_mi(kayitlar, veri):
        raise SartnameHatasi(_("Yeni rev yalnız en son revizyondan açılır."))
    rev = (yeni_rev or "").strip() or _sonraki_rev(veri["rev"])
    yeni = dict(veri, rev=rev, rev_sira=veri["rev_sira"] + 1, durum=TASLAK)
    kaydet_kontrol(kayitlar, yeni, aile=False)
    eski = None if kilitli(veri) else dict(veri, durum=REVIZE)
    return eski, yeni


def ekle_kontrol(kayitlar, veri):
    """Veritabanı katmanı (5d: tablet de bu yoldan yazacak): yeni kayıt yalnız taslak."""
    if veri["durum"] != TASLAK:
        raise SartnameHatasi(_("Yeni şartname yalnız taslak olarak eklenir."))
    if veri["rev_sira"] != 0:
        raise SartnameHatasi(_("Yeni şartname rev_sira=0 ile başlar; sıra yalnız «Yeni rev»le artar."))
    tekillik_kontrol(kayitlar, veri)


def guncelle_kontrol(kayitlar, j, veri):
    """Taslak → taslak ya da yürürlükte; revize yalnız «Yeni rev»le."""
    if kilitli(kayitlar[j]):
        raise SartnameHatasi(_("Şartname kilitli; düzenlenemez. Değişiklik için yeni rev açın."))
    if veri["durum"] == REVIZE:
        raise SartnameHatasi(_("Revize durumu yalnız «Yeni rev»le verilir."))
    if veri["rev_sira"] != kayitlar[j]["rev_sira"]:
        raise SartnameHatasi(_("Revizyon sırası değiştirilemez."))
    if _aile(veri) != _aile(kayitlar[j]) and sum(_aile(r) == _aile(kayitlar[j])
                                                 for r in kayitlar) > 1:
        raise SartnameHatasi(_("Başka revizyonu olan şartnamenin kurum/adı değiştirilemez "
                             "(revizyon zinciri bölünür)."))
    if veri["tur"] != kayitlar[j]["tur"] and sum(_aile(r) == _aile(kayitlar[j])
                                                  for r in kayitlar) > 1:
        raise SartnameHatasi(_("Başka revizyonu olan şartnamenin türü değiştirilemez."))
    if veri["musteri_id"] != kayitlar[j]["musteri_id"] and sum(
            _aile(r) == _aile(kayitlar[j]) for r in kayitlar) > 1:
        raise SartnameHatasi(_("Başka revizyonu olan şartnamenin müşterisi değiştirilemez "
                               "(müşteri bütün ailenindir)."))
    tekillik_kontrol(kayitlar, veri, haric=j)


def yeni_rev_kontrol(kayitlar, j, eski, yeni):
    """Kaynak taslaksa eski = kaynağın revize hali; kaynak kilitliyse eski None (dokunulmaz).
    Yeni kayıt aynı ailede taslak."""
    kaynak = kayitlar[j]
    if eski is not None and kilitli(kaynak):
        raise SartnameHatasi(_("Şartname kilitli; düzenlenemez. Değişiklik için yeni rev açın."))
    if eski is None and not kilitli(kaynak):
        raise SartnameHatasi(_("Taslak kaynak yeni rev'de revize olarak kilitlenmeli."))
    if eski is not None and eski["durum"] != REVIZE:
        raise SartnameHatasi(_("Kaynak yeni rev'de revize olur."))
    if eski is not None and eski != dict(kaynak, durum=REVIZE):    # Antigravity 5b-1 BULGU-01
        raise SartnameHatasi(_("Yeni rev'de kaynak olduğu gibi kilitlenir; kimliği ve içeriği "
                             "değişmez."))
    if not en_yuksek_mi(kayitlar, kaynak):
        raise SartnameHatasi(_("Yeni rev yalnız en son revizyondan açılır."))
    if (yeni["durum"] != TASLAK or _aile(yeni) != _aile(kaynak)
            or yeni["rev_sira"] != kaynak["rev_sira"] + 1):
        raise SartnameHatasi(_("Yeni rev aynı şartnamenin bir sonraki taslağı olmalı."))
    if yeni["tur"] != kaynak["tur"]:
        raise SartnameHatasi(_("Yeni rev kaynağın türünü taşır; tür değiştirilemez."))
    if yeni["musteri_id"] != kaynak["musteri_id"]:
        raise SartnameHatasi(_("Yeni rev kaynağın müşterisini taşır; müşteri değiştirilemez."))
    tekillik_kontrol(kayitlar, yeni, aile=False)


def kopyala(kayitlar, veri, yeni_ad):
    ad = yeni_ad.strip()
    if not ad:
        raise SartnameHatasi(_("Şartname adı boş olamaz."))
    yeni = dict(veri, ad=ad, rev="0", rev_sira=0, durum=TASLAK)
    if any(_aile(r) == _aile(yeni) for r in kayitlar):
        raise SartnameHatasi(_("{d} / {ad} zaten var; yeni revizyon için «Yeni rev»i kullanın.").format(d=veri['kurum'], ad=ad))
    return yeni


def sil_kontrol(veri, rol, gerekce):
    if veri["durum"] == TASLAK:
        if rol is not None and not kimlik.yetkili(rol, kimlik.DUZENLEYICI):
            raise SartnameHatasi(_("Taslağı silmeye yetkiniz yok."))
        return
    if rol is not None and rol != kimlik.YONETICI:
        raise SartnameHatasi(_("Kilitli şartnameyi yalnız yönetici silebilir."))
    if not gerekce.strip():
        raise SartnameHatasi(_("Kilitli şartname silinirken gerekçe zorunludur."))


def kilitli_duzelt_kontrol(eski, yeni, rol, gerekce):
    """B6: kilitli revizyondaki yanlış maddeyi yalnız Yönetici gerekçeyle düzeltir. Kimlik alanları
    ve durum değişmez (değişiklik gerekiyorsa yeni rev); içerik tam olmalı."""
    if not kilitli(eski):
        raise SartnameHatasi(_("Taslak kayıt normal kaydedilir; düzeltme yalnız kilitli kayıtta."))
    if rol is not None and rol != kimlik.YONETICI:
        raise SartnameHatasi(_("Kilitli şartnameyi yalnız yönetici düzeltebilir."))
    if not gerekce.strip():
        raise SartnameHatasi(_("Düzeltme gerekçesi zorunludur."))
    for a in ("kurum", "ad", "tur", "rev", "rev_sira", "durum", "musteri_id"):
        if yeni.get(a) != eski[a]:
            raise SartnameHatasi(_("Kilitli kayıtta '{a}' değiştirilemez; yeni rev açın.").format(a=a))
    tutarlilik_kontrol(yeni)


# ── müşteri bağı (kullanıcı kararı 2026-12-07; V-5c4c-10 / V-5d2-23) ──
def musteri_kontrol(veri, musteriler, zorunlu=False):
    """musteriler: kart id → kart. Bağlı kaydın kartı var olmalı; zorunlu=True (şartname formunda
    kaydetme) müşterisiz kayda izin vermez. Veritabanı katmanı zorunlu=False çağırır: göçten kalan
    müşterisiz kayıt yazılabilir kalır (yeni rev, kopya, araçla içe aktarma)."""
    kid = veri["musteri_id"]
    if kid is None:
        if zorunlu:
            raise SartnameHatasi(_("Şartnamenin müşterisini seçin: her şartname tek bir müşteriye "
                                   "aittir ve yalnız o müşterinin siparişlerinde seçilebilir."))
        return
    if kid not in musteriler:
        raise SartnameHatasi(_("Seçilen müşteri kartı yok (silinmiş ya da birleştirilmiş olabilir); "
                               "müşteriyi yeniden seçin."))


def musteri_ata_plani(kayitlar, j, musteri_id, musteriler):
    """«Müşteriyi ata»: kayitlar[j]'nin AİLESİNİN tüm revizyonları (kilitli olanlar dahil; belge
    içeriği değişmez, yalnız bağ eklenir) musteri_id'ye bağlanır. Yalnız müşterisiz aile atanır;
    bağlı ailenin müşterisi buradan değişmez. Döner: aile kayıtlarının indeksleri."""
    if musteri_id not in musteriler:
        raise SartnameHatasi(_("Seçilen müşteri kartı yok (silinmiş ya da birleştirilmiş olabilir); "
                               "müşteriyi yeniden seçin."))
    aile = [i for i, r in enumerate(kayitlar) if _aile(r) == _aile(kayitlar[j])]
    bagli = next((kayitlar[i]["musteri_id"] for i in aile
                  if kayitlar[i]["musteri_id"] is not None), None)
    if bagli is not None:
        ad = musteriler.get(bagli, {}).get("ad", str(bagli))
        raise SartnameHatasi(_("{d} zaten {ad} müşterisine ait; müşteri yalnız müşterisiz "
                               "şartnameye atanır.").format(d=kayit_adi(kayitlar[j]), ad=ad))
    return aile


def musteri_goc_plani(kayitlar, kartlar):
    """Şema 11 göçü (saf; kullanıcı kararı 2026-12-07 «kart listesinden»): musteri_id alanı OLMAYAN
    her kayıt için (indeks, musteri_id | None). Aile (kurum + ad, tr_fold) tam olarak BİR kartın
    varsayilan_sartnameler listesinde geçiyorsa o kart; hiçbirinde ya da birden çokta geçiyorsa None
    (müşterisiz; ada bakıp tahmin yapılmaz). kartlar: kart id → kart. Alanı olan kayıt planlanmaz."""
    sahipler = {}
    for kid, kart in kartlar.items():
        for k in kart.get("varsayilan_sartnameler", []):
            sahipler.setdefault(_aile(k), set()).add(kid)
    plan = []
    for i, r in enumerate(kayitlar):
        if "musteri_id" in r:
            continue
        s = sahipler.get(_aile(r), set())
        plan.append((i, next(iter(s)) if len(s) == 1 else None))
    return plan


def musteri_suz(kayitlar, musteri_id):
    """id → kayıt sözlüğünden yalnız musteri_id'nin şartnameleri; müşteri yoksa (None) boş."""
    if musteri_id is None:
        return {}
    return {i: r for i, r in kayitlar.items() if r.get("musteri_id") == musteri_id}


def yabanci_secim(secim, kayitlar, musteri_id):
    """Sipariş seçiminde siparişin müşterisine ait OLMAYAN (başka müşterinin ya da müşterisiz)
    şartnamelerin adları, seçim sırasıyla. Kütüphanede olmayan id atlanır (ayrıca bildirilir)."""
    kendi = musteri_suz(kayitlar, musteri_id)
    return [kayit_adi(kayitlar[s["id"]]) for s in secim
            if s["id"] in kayitlar and s["id"] not in kendi]


def yabanci_mesaji(adlar):
    """Yabancı şartname uyarısı / ret metni (masaüstü, tablet, veritabanı aynı metin)."""
    return _("Bu siparişin müşterisine ait olmayan şartname seçili: {liste}. Seçimden çıkarın; "
             "kayıt bu haliyle kaydedilemez.").format(liste="; ".join(adlar))


def durum_metni(veri):
    if veri["durum"] == YURURLUKTE:
        return _("🔒 Yürürlükte")
    if veri["durum"] == REVIZE:
        return _("🔒 Revize edildi")
    return _("Taslak")


def tur_metni(veri):
    return _("Özel teknik") if veri["tur"] == "ozel" else _("Genel")
