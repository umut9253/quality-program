# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Yer tutucu, blok ve üretici kayıtları: Plan 1 sonuçlarını şablon metnine çevirir.

Karar C (2026-10-26): formül ifadeleri kalemler arasında gruplanır ("Items 1-4: <formül>");
somut mm değerleri her zaman kalem tablosudur (BLOKLAR). Plan 1'in Türkçe `metin`
alanları kopyalanmaz; metin sayısal alanlardan dile göre kurulur.
"""
import math
import re

from app.itp import hesap as H
from app.itp import kaplama as KAPL
from app.itp import kriter_katalog as KK
from app.itp.aralik import tek_satir
from app.itp.dokuman import Denetim, KalemTablosu, Metin, Not, Satir
from app.itp.hesap import basinc_yuvarla, excel_round
from app.itp.karar import mandrel_anahtari
from app.itp.kontrol import kaplama_kontrolu
from app.itp.veri import api5l_47 as API
from app.itp.veri import din30670 as DIN
from app.itp.veri import iso21809 as KAP
from app.dil import N_, _, etkin as _arayuz_dili


class SablonHatasi(Exception):
    """Şablonda tanımsız yer tutucu/blok/üretici ya da dile çevrilemeyen değer."""


ETIKET = {"en": ("Item", "Items"), "tr": ("Kalem", "Kalem")}
ANLASMA = {"en": "As agreed", "tr": "anlaşmaya bağlı"}
MIN = {"en": "min.", "tr": "min."}
MAKS = {"en": "max.", "tr": "maks."}
_ATIF_EN = (("şirket uygulaması", "company practice"), ("dipnot", "footnote"))

YER_TUTUCULAR = {}   # ad -> f(kalem, sonuc, dil) -> str
BLOKLAR = {}         # ad -> f(kalemler, sonuclar, dil, **ek) -> KalemTablosu
# Belge düzeyi ortamdan (olustur._Ortam alan adı) bloğa geçen ek kwargs; listede olmayan blok
# yalnız (kalemler, sonuclar, dil) alır.
BLOK_EK = {"test_basinci": ("basinc_iki_ondalik",),
           "mandrel": ("mandrel_kararlari", "notlar")}
URETECLER = {}       # ad -> f(bolum, kalemler, sonuclar, dil) -> tuple[Satir]
URETEC_EK = {"kaplama_kriterleri": ("ekstruzyon",)}   # üreticiye ortamdan geçen alanlar (BLOK_EK gibi)


def sayi(x, dil, basamak=2):
    """En çok `basamak` ondalık, sondaki sıfırlar atılır; EN nokta, TR virgül."""
    s = f"{excel_round(x, basamak):.{basamak}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    if s == "-0":
        s = "0"
    return s.replace(".", ",") if dil == "tr" else s


def _aralik(a, b):
    return str(a) if a == b else f"{a}-{b}"


def nolar_metni(nolar):
    """Artan kalem numaraları: ardışıklar aralık, diğerleri virgül ([1,2,3,5] → '1-3,5')."""
    parcalar, bas, onceki = [], nolar[0], nolar[0]
    for n in nolar[1:]:
        if n == onceki + 1:
            onceki = n
            continue
        parcalar.append(_aralik(bas, onceki))
        bas = onceki = n
    parcalar.append(_aralik(bas, onceki))
    return ",".join(parcalar)


def kalem_etiketi(nolar, dil):
    tekil, cogul = ETIKET[dil]
    return f"{tekil if len(nolar) == 1 else cogul} {nolar_metni(nolar)}"


def grupla(nolar, metinler, dil):
    """nolar[i] kaleminin metni metinler[i]. Tek kalem → önek yok; eşit metinler tek grupta."""
    if len(nolar) == 1:
        return metinler[0]
    gruplar = {}
    for n, m in zip(nolar, metinler):
        gruplar.setdefault(m, []).append(n)
    return " / ".join(f"{kalem_etiketi(ns, dil)}: {m}" for m, ns in gruplar.items())


def atif_dil(atif, dil):
    """Plan 1 atıflarındaki Türkçe kelimeleri EN dokümanda çevirir."""
    if dil == "en":
        for tr, en in _ATIF_EN:
            atif = atif.replace(tr, en)
    return atif


# --- Boru: formül yer tutucuları (gruplanır) ---------------------------------------

KAPLAMA_AD = {"en": {"çıplak": "Bare"}, "tr": {"çıplak": "Çıplak"}}
KIMYA_ELEMENTLERI = ("C", "Si", "Mn", "P", "S", "V", "Nb", "Ti", "Nb+V+Ti", "C+Nb",
                     "Cu", "Ni", "Cr", "Mo", "B", "CE(IIW)", "CE(Pcm)")
_YOK = "-"


def tol_formul(tol, sembol, dil):
    """(oran, sabit, maks) → '<oran>D (max. <maks> mm)' / '<sabit> mm'."""
    oran, sabit, maks = tol
    if oran > 0:
        s = f"{sayi(oran, dil, 4)}{sembol}"
        return f"{s} ({MAKS[dil]} {sayi(maks, dil)} mm)" if maks > 0 else s
    return f"{sayi(sabit, dil)} mm"


def _arti_eksi(arti, eksi):
    if arti == eksi:
        return f"±{arti}"
    # 5c-4b: «sınırsız» işaretsiz yazılır ("+sınırsız" değil)
    return " / ".join(x if x in SINIRSIZ.values() else f"{i}{x}"
                      for i, x in (("-", eksi), ("+", arti)))


# --- Plan 5c-4b: sayısal şartname değeri (BoruSonucu.sartname_degerleri) -----------------
SINIRSIZ = {"en": "no limit", "tr": "sınırsız"}


def _sd(sonuc, kriter):
    """Kaleme uygulanan şartname değeri (hesap.SartnameDegeri) ya da None."""
    return next((x for x in getattr(sonuc, "sartname_degerleri", ()) if x.kriter == kriter), None)


def _ham_formul(v, birim, dil):
    """Maddenin girildiği biçimde değer: %t / %D → oran formülü ("0.125t"), diğerleri birimiyle."""
    if birim in ("%t", "%D"):
        return f"{sayi(v / 100, dil, 4)}{birim[1]}"
    return f"{sayi(v, dil)} {birim}"


def _formul(sd, i, tol, sembol, dil, std, etkin=None):
    """Formül metninin bir tarafı (V-5c4-8 a: dokümanda yalnız şartname değeri). sd None ya da boş
    uç «standart kalır» → std (standart formül); çarpan → standart formül × çarpan. etkin: «standart
    kalır» uç standarttan farklıysa (Table 11 dipnot a: artı tolerans büyür) mm değeri yazılır."""
    if sd is None:
        return std
    birim, ham, c, bos_uc = sd.ifade
    if c is not None:
        return std if tol is None else tol_formul(tuple(x * c for x in tol), sembol, dil)
    if ham[i] is None:
        if bos_uc != "standart":
            return SINIRSIZ[dil]
        if etkin is not None and sd.standart[i] is not None and etkin != sd.standart[i]:
            return f"{sayi(etkin, dil)} mm"
        return std
    return _tavanli(_ham_formul(ham[i], birim, dil), sd, dil)


def _tavanli(metin, sd, dil):
    """Y-3 (karar 2026-12-09): formül maddesinin tavanı tol_formul kalıbıyla «… (maks. 15 mm)»."""
    return metin if sd.tavan is None else f"{metin} ({MAKS[dil]} {sayi(sd.tavan, dil)} mm)"


def _cap_formul(konum):
    def f(kalem, sonuc, dil):
        s = H.cap_satiri(kalem.D)
        sd = _sd(sonuc, f"cap_{konum}")
        if s["anlasmaya_bagli"]:
            if sd is None:
                return ANLASMA[dil]
            return _arti_eksi(_formul(sd, 1, None, "D", dil, ANLASMA[dil]),
                              _formul(sd, 0, None, "D", dil, ANLASMA[dil]))
        arti, eksi = s[f"{konum}_arti"], s[f"{konum}_eksi"]
        return _arti_eksi(_formul(sd, 1, arti, "D", dil, tol_formul(arti, "D", dil)),
                          _formul(sd, 0, eksi, "D", dil, tol_formul(eksi, "D", dil)))
    return f


def _oval_formul(konum):
    def f(kalem, sonuc, dil):
        s = H.cap_satiri(kalem.D)
        sd = _sd(sonuc, f"ovallik_{konum}")
        if s["anlasmaya_bagli"]:
            std = ANLASMA[dil]
        else:
            dt = s["oval_dt_maks"]
            if dt is not None and kalem.D / kalem.t > dt:
                std = f"{ANLASMA[dil]} (D/t > {sayi(dt, dil)})"
            else:
                tol = s[f"oval_{konum}"]
                return _formul(sd, 0, tol, "D", dil, tol_formul(tol, "D", dil))
        return _formul(sd, 0, None, "D", dil, std)
    return f


def _et_formul(kalem, sonuc, dil):
    s = H.t_satiri(API.ET, kalem.t, API.ATIF["ET"])
    sd = _sd(sonuc, "et")
    return _arti_eksi(_formul(sd, 1, s["arti"], "t", dil, tol_formul(s["arti"], "t", dil),
                              sonuc.et.arti),
                      _formul(sd, 0, s["eksi"], "t", dil, tol_formul(s["eksi"], "t", dil)))


def _mm_maks(alan):
    def f(kalem, sonuc, dil):
        return f"{MAKS[dil]} {sayi(getattr(sonuc, alan).deger, dil)} mm"
    return f


def _bead_uc(kalem, sonuc, dil):
    p, m = API.PARAMETRELER, MAKS[dil]
    ic, dis = sayi(sonuc.bead_uc_ic.deger, dil), sayi(sonuc.bead_uc_dis.deger, dil)
    b_ic, b_dis = sayi(p["bead_ic_uc_bolge_mm"], dil), sayi(p["bead_dis_uc_bolge_mm"], dil)
    if dil == "en":
        return (f"inside: {m} {ic} mm within {b_ic} mm of the pipe end; "
                f"outside: {m} {dis} mm within {b_dis} mm of the pipe end (if agreed)")
    return (f"iç: boru ucundan {b_ic} mm içinde {m} {ic} mm; "
            f"dış: boru ucundan {b_dis} mm içinde {m} {dis} mm ({ANLASMA[dil]})")


def _dogrusallik(kalem, sonuc, dil):
    """Uç değeri sonuçtan (şartname değeri uygulanmış olabilir); toplam: şartname %L / çarpan →
    oran metni, mm → mm metni (5c-4b)."""
    p = API.PARAMETRELER
    oran = p["dogrusallik_oran"] * 100
    uc, boy = sayi(sonuc.dogrusallik_uc.deger, dil), sayi(p["dogrusallik_uc_boy_m"], dil)
    sd = _sd(sonuc, "dogrusallik_toplam")
    mm = None
    if sd is not None:
        birim, ham, c, __ = sd.ifade
        if c is not None:
            oran *= c
        elif birim == "%L":
            oran = ham[0]
        else:
            mm = sayi(sd.uygulanan[0], dil)
    oran = sayi(oran, dil)
    oran_ek = _tavanli("", sd, dil) if sd is not None and mm is None else ""
    if dil == "en":
        toplam = (f"≤ {oran} % of pipe length{oran_ek}" if mm is None
                  else f"≤ {mm} mm over the pipe length")
        return f"{toplam}; ≤ {uc} mm over {boy} m at each pipe end"
    toplam = f"boru boyunun ≤ %{oran}'si{oran_ek}" if mm is None else f"boru boyunca ≤ {mm} mm"
    return f"{toplam}; her boru ucunda {boy} m'de ≤ {uc} mm"


YER_TUTUCULAR.update({
    "cap_govde_formul": _cap_formul("govde"),
    "cap_uc_formul": _cap_formul("uc"),
    "oval_govde_formul": _oval_formul("govde"),
    "oval_uc_formul": _oval_formul("uc"),
    "et_formul": _et_formul,
    "radyal_ofset": _mm_maks("radyal_ofset"),
    "bead_ic": _mm_maks("bead_ic"),
    "bead_dis": _mm_maks("bead_dis"),
    "bead_uc": _bead_uc,
    "dogrusallik": _dogrusallik,
    "boy": lambda kalem, sonuc, dil: f"{sayi(kalem.boy_m, dil)} m",
})


# --- Boru: bloklar (her zaman kalem tablosu) --------------------------------------

def _bos_taraf(sd, i, dil):
    """Değeri olmayan sınır: şartname «sınırsız» dediyse "-", değilse anlaşmaya bağlı (5c-4b)."""
    sinirsiz = sd is not None and sd.uygulanan[i] is None and sd.ifade[3] == "sinirsiz"
    return _YOK if sinirsiz else ANLASMA[dil]


def _min_max(nominal, tol, dil, sd=None):
    sinir = H.olcu_sinirlari(nominal, tol)
    if sinir is not None:
        return sayi(sinir[0], dil), sayi(sinir[1], dil)
    mn = _bos_taraf(sd, 0, dil) if tol.eksi is None else sayi(excel_round(nominal - tol.eksi), dil)
    mx = _bos_taraf(sd, 1, dil) if tol.arti is None else sayi(excel_round(nominal + tol.arti), dil)
    return mn, mx


def _tablo(basliklar, dil, satirlar):
    return KalemTablosu(basliklar[dil], tuple(satirlar))


def _sabit(x, dil, basamak=2):
    """Sabit ondalık + binlik ayırıcı: EN 21,216.00 / TR 21.216,00 (KURUM_AŞ KP "650,00")."""
    s = f"{excel_round(x, basamak):,.{basamak}f}"
    return s.translate(str.maketrans(",.", ".,")) if dil == "tr" else s


def _ebat(kalemler, sonuclar, dil):
    """Kalem listesi, KURUM_AŞ KP biçimi (kullanıcı 2026-11-03): uzunluk = sipariş miktarı,
    et ve uzunluk iki ondalık, kaplama büyük harf; boru boyu ayrı satırda (Boru boyu)."""
    ad = KAPLAMA_AD[dil]

    def kaplama(x):
        return ad.get(x, x).upper() if dil == "en" else ad.get(x, x).replace("i", "İ").upper()

    return _tablo({"en": ("Item", "OD (mm)", "WT (mm)", "Length (m)", "Steel Grade", "Lining",
                          "Coating"),
                   "tr": ("Kalem", "Dış Çap (mm)", "Et Kalınlığı (mm)", "Uzunluk (m)",
                          "Çelik Kalitesi", "İç Kaplama", "Dış Kaplama")}, dil,
                  ((str(k.no), sayi(k.D, dil), _sabit(k.t, dil), _sabit(k.miktar_m, dil),
                    f"{k.grade} {k.psl}", kaplama(k.ic_kaplama), kaplama(k.dis_kaplama))
                   for k in kalemler))


_OLCU_BASLIK = {"en": ("Min. (mm)", "Max. (mm)"), "tr": ("Min. (mm)", "Maks. (mm)")}


def _tekil(satirlar):
    """Kalem sırası korunarak aynı satırlar bir kez (Word ITP: nominal başına satır)."""
    return tuple(dict.fromkeys(satirlar))


def _olcu_tablosu(nom, dil, satirlar):
    return KalemTablosu((nom,) + _OLCU_BASLIK[dil], _tekil(satirlar))


def _cap(konum):
    def f(kalemler, sonuclar, dil):
        return _olcu_tablosu("Nom. D (mm)", dil, (
            (sayi(k.D, dil), *_min_max(k.D, getattr(r, f"cap_{konum}"), dil,
                                       _sd(r, f"cap_{konum}")))
            for k, r in zip(kalemler, sonuclar)))
    return f


def _cevre(sinir, dil, bos=None):
    return (bos or ANLASMA[dil]) if sinir is None else sayi(math.pi * sinir, dil)


def _cevre_govde(kalemler, sonuclar, dil):
    """Gövde çevresi = π × tabloda gösterilen çap sınırları (spec §4.4)."""
    satirlar = []
    for k, r in zip(kalemler, sonuclar):
        tol, sd = r.cap_govde, _sd(r, "cap_govde")
        mn = None if tol.eksi is None else excel_round(k.D - tol.eksi)
        mx = None if tol.arti is None else excel_round(k.D + tol.arti)
        satirlar.append((sayi(math.pi * k.D, dil), _cevre(mn, dil, _bos_taraf(sd, 0, dil)),
                         _cevre(mx, dil, _bos_taraf(sd, 1, dil))))
    return _olcu_tablosu("Nom. C (mm)", dil, satirlar)


def _et_min_max(kalemler, sonuclar, dil):
    return _olcu_tablosu("Nom. t (mm)", dil, (
        (sayi(k.t, dil), *_min_max(k.t, r.et, dil, _sd(r, "et")))
        for k, r in zip(kalemler, sonuclar)))


def _oval_mm(o, dil):
    return ANLASMA[dil] if o.mm is None else sayi(o.mm, dil)


def _ovallik_mm(kalemler, sonuclar, dil):
    return _tablo({"en": ("Item", "D (mm)", "Body max (mm)", "End max (mm)"),
                   "tr": ("Kalem", "D (mm)", "Gövde maks (mm)", "Uç maks (mm)")}, dil,
                  ((str(k.no), sayi(k.D, dil), _oval_mm(r.ovallik_govde, dil),
                    _oval_mm(r.ovallik_uc, dil)) for k, r in zip(kalemler, sonuclar)))


def _p_hucre(r, dil, iki_ondalik=False):
    """iki_ondalik False: tam sayı bar (V-K-1; yalnız yazımda yuvarlanır, karşılaştırma ham değerle)."""
    p = sayi(r.p_test.deger, dil) if iki_ondalik else sayi(basinc_yuvarla(r.p_test.deger), dil, 0)
    # 5c-4b: şartnamenin test basıncı sınırlama değildir; şartname tavanı (p_tavan) sınırlamadır
    if r.p_test.deger == r.p_hesap.deger or (_sd(r, "p_test") and r.p_test.metin != "p_tavan"):
        return p
    sinir = {"en": "limited acc. to", "tr": "sınırlandırıldı:"}[dil]
    return f"{p} ({sinir} {atif_dil(r.p_test.atif, dil)})"


def _test_basinci(kalemler, sonuclar, dil, basinc_iki_ondalik=False):
    return _tablo({"en": ("Item", "D (mm)", "t (mm)", "Grade", "SMYS (MPa)", "k", "P (bar)"),
                   "tr": ("Kalem", "D (mm)", "t (mm)", "Kalite", "SMYS (MPa)", "k", "P (bar)")},
                  dil,
                  ((str(k.no), sayi(k.D, dil), sayi(k.t, dil), k.grade,
                    sayi(r.malzeme["yield_min"], dil),
                    sayi(H.k_faktoru(k.amac, k.D, k.grade).deger, dil),
                    _p_hucre(r, dil, basinc_iki_ondalik))
                   for k, r in zip(kalemler, sonuclar)))


KIMYA_SUTUN = 7        # Element + 7 kalite = 8 alt sütun (kabul_izgara.ALT_SUTUN)
YUZDE_MAKS = {"en": "% max.", "tr": "% maks."}
RT = {"en": "Rt0.5", "tr": "Rt0,5"}
KAYNAK = {"en": "Weld", "tr": "Kaynak"}
UZAMA = {"en": "Elongation:", "tr": "Uzama:"}


def _kalite_gruplari(kalemler, sonuclar):
    """[((grade, psl), [(kalem, sonuc), ...]), ...] — ilk görülme sırasıyla."""
    gruplar = {}
    for k, r in zip(kalemler, sonuclar):
        gruplar.setdefault((k.grade, k.psl), []).append((k, r))
    return list(gruplar.items())


def _grup_adi(grade, psl, uyelar, dil):
    return f"{grade} {psl} ({kalem_etiketi([k.no for k, __ in uyelar], dil)})"


def _kimya(kalemler, sonuclar, dil):
    """Word ITP biçimi: Element | kalite sütunları; değeri olmayan element yazılmaz."""
    gruplar = _kalite_gruplari(kalemler, sonuclar)
    parcalar = []
    for i in range(0, len(gruplar), KIMYA_SUTUN):
        dilim = gruplar[i:i + KIMYA_SUTUN]
        kim = [uyelar[0][1].malzeme["kimya"] for __, uyelar in dilim]
        parcalar.append(KalemTablosu(
            ("Element",) + tuple(_grup_adi(g, p, u, dil) for (g, p), u in dilim),
            tuple((f"{YUZDE_MAKS[dil]} {e}",)
                  + tuple(_YOK if x[e] is None else sayi(x[e], dil, 3) for x in kim)
                  for e in KIMYA_ELEMENTLERI if any(x[e] is not None for x in kim))))
    if dil == "tr":                      # kimya_not yalnızca Türkçe (spec netleşen 5)
        parcalar += [Metin(f"{g} {p}: {u[0][1].malzeme['kimya_not']}")
                     for (g, p), u in gruplar if u[0][1].malzeme["kimya_not"]]
    return tuple(parcalar)


def _aralik_metni(mn, mx, dil):
    return f"{MIN[dil]} {sayi(mn, dil)}" if mx is None else f"{sayi(mn, dil)} - {sayi(mx, dil)}"


def _uzama_satiri(t, af, psl, dil):
    """PSL 2 hep bir ondalık (Word ITP, K6), PSL 1 tam yüzde."""
    a = sayi(af, dil, 0) if psl == "PSL 1" else f"{excel_round(af, 1):.1f}"
    a = a.replace(".", ",") if dil == "tr" else a
    return f"t = {sayi(t, dil)} mm: {MIN[dil]} {a} %" if dil == "en" else f"t = {sayi(t, dil)} için %{a}"


def _mekanik(kalemler, sonuclar, dil):
    """Word ITP biçimi: kalite grubu başına Rt0,5, Rm, Rt0,5/Rm, kaynak Rm, uzama (Af)."""
    out = []
    for (grade, psl), uyelar in _kalite_gruplari(kalemler, sonuclar):
        m = uyelar[0][1].malzeme
        out += [_grup_adi(grade, psl, uyelar, dil),
                f"{RT[dil]} = {_aralik_metni(m['yield_min'], m['yield_max'], dil)} N/mm²",
                f"Rm = {_aralik_metni(m['tensile_min'], m['tensile_max'], dil)} N/mm²"]
        rt = [r.rt_rm_maks.deger for __, r in uyelar]
        if any(x is not None for x in rt):       # sınırın uygulanmadığı çap aralığı (dipnot c)
            rt_m = [_YOK if x is None else f"{MAKS[dil]} {sayi(x, dil)}" for x in rt]
            out.append(f"{RT[dil]}/Rm: " + (rt_m[0] if len(set(rt_m)) == 1 else
                                            grupla([k.no for k, __ in uyelar], rt_m, dil)))
        if m["dikis_rm_min"] is not None:
            out.append(f"{KAYNAK[dil]}: Rm {MIN[dil]} {sayi(m['dikis_rm_min'], dil)} N/mm²")
        out.append(UZAMA[dil])
        for t in sorted({k.t for k, __ in uyelar}):
            af = (m["uzama_min"] if m["uzama_min"] is not None
                  else H.uzama_af(t, m["tensile_min"], psl).deger)
            out.append(_uzama_satiri(t, af, psl, dil))
    return tuple(Metin(x) for x in out)


_SIPARIS_TALEBI = {"en": "Order requirement", "tr": "Sipariş talebi"}
# kaplama.kalinlik_dayanagi → atıf; TR belgede "Tablo", EN'de "Table" (V-P7-29 kararı 2026-12-02)
_KALINLIK_ATIFI = {"iso_tablo2": KAPL.ATIF_KALINLIK,
                   "din_n": f"{KAPL.ATIF_DIN_KALINLIK} (n)",
                   "din_v": f"{KAPL.ATIF_DIN_KALINLIK} (v)"}


def _kalinlik_dayanak_metni(kalem, pm, dil):
    """Kalınlık tablosunun Dayanak hücresi (yalnız 3LPE / 3LPP kalemi: kalinlik_dayanagi FBE /
    çıplakta EslesmeHatasi verir; çağıran kaplama sınıfı olanları süzer)."""
    d = KAPL.kalinlik_dayanagi(kalem, pm)
    if d == "siparis":
        return _SIPARIS_TALEBI[dil]
    return KAPL.atif_dili(_KALINLIK_ATIFI[d], dil)


def _kaplama_kalinligi(kalemler, sonuclar, dil):
    kapli = [(k, r) for k, r in zip(kalemler, sonuclar) if k.kaplama_sinifi is not None]
    degerler = [(k, r, *KAPL.uygulanan_kalinlik(k, r)) for k, r in kapli]
    if (any(k.kaplama_kalinligi is not None for k, __ in kapli)
            or any(not isinstance(d, str) for __, __, __, d in degerler)):
        # mm girilmiş (2026-11-11): sınıf / Pm müşteriye gitmez; dayanak sipariş ya da standart
        # tablosu (ISO Tablo 2 / DIN Tablo 3 n·v); şartname değeri (5c-4d) varsa dayanak "Ş.n madde".
        # DIN kaleminde mm zorunlu: her zaman bu tablo (Plan 7)
        satirlar = []
        for k, r, mm, d in degerler:
            ad = (_kalinlik_dayanak_metni(k, r.pm, dil) if isinstance(d, str)
                  else f"{d.etiket} {d.kaynak}".strip() or _SIPARIS_TALEBI[dil])
            satirlar.append((str(k.no), k.dis_kaplama, sayi(mm, dil), ad))
        return _tablo({"en": ("Item", "Coating", "Min. total thickness (mm)", "Basis"),
                       "tr": ("Kalem", "Kaplama", "Min. toplam kalınlık (mm)", "Dayanak")},
                      dil, satirlar)
    return _tablo({"en": ("Item", "Coating", "Pm (kg/m)", "Class", "Min. total thickness (mm)"),
                   "tr": ("Kalem", "Kaplama", "Pm (kg/m)", "Sınıf", "Min. toplam kalınlık (mm)")},
                  dil,
                  ((str(k.no), k.dis_kaplama, sayi(r.pm, dil),
                    f"{k.kaplama_sinifi}{k.kalinlik_sinifi}",
                    sayi(KAPL.min_kalinlik(k.kaplama_sinifi, k.kalinlik_sinifi, r.pm).deger, dil))
                   for k, r in zip(kalemler, sonuclar) if k.kaplama_sinifi is not None))


# --- Plan 2b: CVN, mandrel, lot, kütle --------------------------------------------

def _atif_tr(atif, dil):
    """atif_dil + TR dokümanda 'Table' → 'Tablo' (Plan 2b atıfları veride İngilizce)."""
    atif = atif_dil(atif, dil)
    return atif.replace("Table", "Tablo") if dil == "tr" else atif


_NUMUNE_AD = {"en": {"Full": "Full size"}, "tr": {"Full": "Tam boy"}}
_GEREKMEZ = {"en": "Not required", "tr": "Gerekmez"}


def _charpy_satiri(k, c, dil):
    enerjiler = (c.govde_ort, c.govde_tekil, c.kaynak_ort, c.kaynak_tekil)
    if c.numune is None and all(x is None for x in enerjiler):
        neden = k.psl if k.psl != "PSL 2" else _atif_tr(API.ATIF["CVN_NUMUNE"], dil)
        return (str(k.no), f"{_GEREKMEZ[dil]} ({neden})") + (_YOK,) * 4
    if c.numune is None:          # 5c-4b: standart istemiyor, şartname değer veriyor (V-5c4-10)
        return (str(k.no), _YOK) + tuple(_YOK if x is None else sayi(x, dil) for x in enerjiler)
    return (str(k.no), _NUMUNE_AD[dil].get(c.numune, c.numune),
            sayi(c.govde_ort, dil), sayi(c.govde_tekil, dil),
            sayi(c.kaynak_ort, dil), sayi(c.kaynak_tekil, dil))


def _charpy(kalemler, sonuclar, dil):
    return _tablo({"en": ("Item", "Test piece size", "Body avg. min (J)", "Body individual min (J)",
                          "Weld/HAZ avg. min (J)", "Weld/HAZ individual min (J)"),
                   "tr": ("Kalem", "Numune boyutu", "Gövde ort. min (J)", "Gövde tekil min (J)",
                          "Kaynak/ITAB ort. min (J)", "Kaynak/ITAB tekil min (J)")}, dil,
                  (_charpy_satiri(k, r.charpy, dil) for k, r in zip(kalemler, sonuclar)))


class MandrelSorusu(Exception):
    """Mandrel çapı boru dış çapının iki katını aşıyor, sipariş kararı yok (V-K-2b/V-K-13). Düz
    Exception: HATALAR yutmasın; ekran (itp_page) sorar, cevap siparis_ozel'e yazılır. Kayıt/tablet yolunda
    UygulamaHatasi'na çevrilir."""

    def __init__(self, no, D, t, grade, agb_mm, agb_azaltilmis_mm):
        self.no, self.D, self.t, self.grade = no, D, t, grade
        self.agb_mm, self.agb_azaltilmis_mm = agb_mm, agb_azaltilmis_mm
        super().__init__(_("Kalem {no} ({D} × {t} mm, {grade}): Denklem (5)'e göre hesaplanan "
                           "kılavuzlu bükme mandrel çapı {agb} mm; bu, boru dış çapının ({D} mm) "
                           "iki katından büyük. Dokümana ne yazılsın?").format(
            no=no, D=sayi(D, _arayuz_dili(), 4), t=sayi(t, _arayuz_dili(), 4), grade=grade,
            agb=sayi(self.sinir, _arayuz_dili(), 4)))

    @property
    def sinir(self):
        """2D eşiğini aşan hesaplanan değerlerin en küçüğü: elle değer bunu aşamaz (API 5L
        10.2.4.6.2 "shall not be larger than ... Equation (5)")."""
        return min(x for x in (self.agb_mm, self.agb_azaltilmis_mm)
                   if x is not None and x > H.mandrel_esigi(self.D))


def _mandrel_satiri(k, r, dil, karar, deger):
    """karar None: şüpheli değil. 2D eşiğini aşan Agb hücresi (ve B'si) karara göre yazılır."""
    m, t_maks = r.mandrel, API.PARAMETRELER["bukme_t_maks_mm"]
    pay = API.PARAMETRELER["bukme_aciklik_pay_mm"]

    def hucre(agb, b, tk):
        if agb is None:
            return _YOK, _YOK
        if karar is None or karar == "hesap" or agb <= H.mandrel_esigi(k.D):
            return sayi(agb, dil), sayi(b, dil)      # 5c-4b: şartname değeri (3t) ondalıklı olabilir
        if karar == "anlasma":
            return ANLASMA[dil], ANLASMA[dil]
        return str(deger), sayi(round(deger + 2 * tk + pay, 2), dil)
    tam = hucre(m.agb_mm, m.b_mm, k.t)
    azaltilmis = hucre(m.agb_azaltilmis_mm, m.b_azaltilmis_mm, t_maks)
    return (str(k.no), sayi(k.t, dil), k.grade, sayi(m.epsilon, dil, 4), *tam, *azaltilmis)


_KARAR_METNI = {"anlasma": N_("anlaşmaya bağlı yazıldı"),
                "hesap": N_("hesaplanan değer yazıldı"),
                "deger": N_("elle girilen değer ({deger} mm) yazıldı")}


def _mandrel(kalemler, sonuclar, dil, mandrel_kararlari=None, notlar=None):
    t_maks = sayi(API.PARAMETRELER["bukme_t_maks_mm"], dil)
    satirlar = []
    for k, r in zip(kalemler, sonuclar):
        karar, deger = None, None
        if H.mandrel_supheli(k.D, r.mandrel):
            soru = MandrelSorusu(k.no, k.D, k.t, k.grade, r.mandrel.agb_mm,
                                 r.mandrel.agb_azaltilmis_mm)
            karar, deger = (mandrel_kararlari or {}).get(mandrel_anahtari(k.D, k.t, k.grade),
                                                         (None, None))
            if karar is None or (karar == "deger" and deger > soru.sinir):
                raise soru
            if notlar is not None:
                metin = _("Kalem {no} ({D} × {t} mm, {grade}): mandrel çapı Denklem (5)'e göre "
                          "{agb} mm (boru dış çapının iki katından büyük); sipariş kararı: {karar}.").format(
                    no=k.no, D=sayi(k.D, _arayuz_dili(), 4), t=sayi(k.t, _arayuz_dili(), 4),
                    grade=k.grade, agb=sayi(soru.sinir, _arayuz_dili(), 4),
                    karar=_(_KARAR_METNI[karar]).format(deger=deger))
                if not any(n.metin == metin for n in notlar):
                    notlar.append(Not("uyari", metin))
        satirlar.append(_mandrel_satiri(k, r, dil, karar, deger))
    return _tablo({"en": ("Item", "t (mm)", "Grade", "ε", "Agb full thickness (mm)",
                          "Die opening B full thickness (mm)",
                          f"Agb reduced thickness, t = {t_maks} mm (mm)",
                          f"Die opening B reduced thickness, t = {t_maks} mm (mm)"),
                   "tr": ("Kalem", "t (mm)", "Kalite", "ε", "Agb tam kalınlık (mm)",
                          "Çene açıklığı B tam kalınlık (mm)",
                          f"Agb azaltılmış kalınlık, t = {t_maks} mm (mm)",
                          f"Çene açıklığı B azaltılmış kalınlık, t = {t_maks} mm (mm)")}, dil,
                  satirlar)


def _lot(kalem, sonuc, dil):
    lot = sonuc.lot
    if lot.deger is None:                    # PSL 1: test birimi tanımı, sayısal sınır yok (V-2b-5)
        atif = _atif_tr(lot.atif, dil)
        if dil == "en":
            return (f"test unit of pipe with the same cold-expansion ratio (Spec. 1 Para. {atif}); "
                    f"no numerical limit")
        return f"aynı soğuk genişletme oranlı borulardan test birimi (Ş.1 Madde {atif}); sayısal sınır yok"
    n = sayi(lot.deger, dil)
    if dil == "en":
        return f"{MAKS[dil]} {n} pipes per test unit (same cold-expansion ratio)"
    return f"test birimi başına {MAKS[dil]} {n} boru (aynı soğuk genişletme oranı)"


def _yuzde(x, dil):
    """Standart yazımı gibi en az bir ondalık."""
    s = sayi(x, dil)
    ayrac = "," if dil == "tr" else "."
    return s if ayrac in s else f"{s}{ayrac}0"


def _kutle(kalem, sonuc, dil):
    t = sonuc.kutle

    def taraf(isaret, x):                    # «sınırsız» işaretsiz ve % siz (5c-4b)
        if x is None:
            return SINIRSIZ[dil]
        return f"{isaret}{_yuzde(x, dil)} %" if dil == "en" else f"{isaret}%{_yuzde(x, dil)}"
    s = f"{taraf('+', t.arti)} / {taraf('-', t.eksi)}"
    if t.metin:                              # özel hafif boyut (Table 9)
        oh = _atif_tr(API.ATIF["OZEL_HAFIF"], dil)
        s += f" (special light size, {oh})" if dil == "en" else f" (özel hafif boyut, {oh})"
    return s


YER_TUTUCULAR.update({"lot": _lot, "kutle": _kutle})


# 5c-4b: şablonun sabit standart cümlesi bloğa taşındı (şartnamesiz siparişte metin birebir aynı);
# kaleme şartname değeri uygulandıysa o kalem için şartname değeri yazılır (V-5c4-19).
_TUTMA = {"en": "Holding time: min. 5 s for D <= 457 mm, min. 10 s for D > 457 mm.",
          "tr": "Tutma süresi: D ≤ 457 mm için en az 5 s, D > 457 mm için en az 10 s."}
_TUTMA_SARTNAME = {"en": "Holding time: min. {s} s.", "tr": "Tutma süresi: en az {s} s."}
_CVN_SICAKLIK = {"en": "Test temperature 0 °C unless a lower temperature is agreed.",
                 "tr": "Test sıcaklığı 0 °C; anlaşılırsa daha düşük bir test sıcaklığı "
                       "kullanılabilir."}
_CVN_SICAKLIK_SARTNAME = {"en": "Test temperature: {s} °C.", "tr": "Test sıcaklığı: {s} °C."}


def _sartname_cumlesi(kriter, standart, sartname):
    def f(kalemler, sonuclar, dil):
        sdler = [_sd(r, kriter) for r in sonuclar]
        if not any(sdler):
            return Metin(standart[dil])
        return Metin(grupla([k.no for k in kalemler],
                            [standart[dil] if sd is None
                             else sartname[dil].format(s=sayi(sd.uygulanan[0], dil))
                             for sd in sdler], dil))
    return f


BLOKLAR.update({
    "tutma_suresi": _sartname_cumlesi("hidro_sure", _TUTMA, _TUTMA_SARTNAME),
    "cvn_sicaklik": _sartname_cumlesi("charpy_sicaklik", _CVN_SICAKLIK, _CVN_SICAKLIK_SARTNAME),
    "charpy": _charpy,
    "mandrel": _mandrel,
    "ebat": _ebat,
    "cap_govde": _cap("govde"),
    "cap_uc": _cap("uc"),
    "cevre_govde": _cevre_govde,
    "et_min_max": _et_min_max,
    "ovallik_mm": _ovallik_mm,
    "test_basinci": _test_basinci,
    "kimya": _kimya,
    "mekanik": _mekanik,
    "kaplama_kalinligi": _kaplama_kalinligi,
})


# --- Kaplama (ISO 21809) ----------------------------------------------------------

KAPLAMA_ASAMALARI = ("yüzey hazırlığı", "uygulanmış kaplama", "tamir")
_YS, _UK = "yüzey hazırlığı", "uygulanmış kaplama"
P1, P2 = KAP.P1, KAP.P2

# Yer tutucu adı → (standart, aşama, kriter). ITP (EN) şablonu yalnızca sayısal kriterleri
# bu adlarla çeker; aşama anahtarın parçasıdır (ISO 21809-2'de kriter adları tekrarlanır).
KAPLAMA_YT = {
    "k1_iletkenlik": (P1, _YS, "Aşındırıcının suda çözünür kirliliği (iletkenlik)"),
    "k1_tuz": (P1, _YS, "Kumlama sonrası çözünür tuz"),
    "k1_puruzluluk": (P1, _YS, "Kumlanmış yüzey pürüzlülüğü"),
    "k1_fbe_kalinlik": (P1, _UK, "Epoksi kalınlığı — FBE"),
    "k1_epoksi_sivi": (P1, _UK, "Epoksi kalınlığı — sıvı epoksi"),             # V-5c4d-8 b
    "k1_yapistirici": (P1, _UK, "Yapıştırıcı kalınlığı"),
    "k1_kur": (P1, _UK, "Kür derecesi (ΔTg)"),
    "k1_darbe": (P1, _UK, "Darbe dayanımı"),
    "k1_soyulma_23": (P1, _UK, "Soyulma mukavemeti"),
    "k1_soyulma_yuksek": (P1, _UK, "Soyulma mukavemeti @ yüksek sıcaklık"),
    "k1_indentasyon_23": (P1, _UK, "Indentasyon"),
    "k1_indentasyon_tasarim": (P1, _UK, "Indentasyon @ maks. tasarım sıcaklığı"),
    "k1_uzama": (P1, _UK, "PE/PP kopmada uzama"),
    "k1_katodik_65": (P1, _UK, "Katodik ayrılma"),
    "k1_katodik_23": (P1, _UK, "Katodik ayrılma"),  # V-5c4d-8 b
    "k1_katodik_isletme": (P1, _UK, "Katodik ayrılma"),
    "k1_sicak_su": (P1, _UK, "Sıcak su daldırma direnci"),
    "k1_sicak_su_ort": (P1, _UK, "Sıcak su daldırma direnci — ortalama"),
    "k1_mfr": (P1, _UK, "Ürün kararlılığı — uygulama sırasında (ΔMFR)"),
    "k2_iletkenlik": (P2, _YS, "Aşındırıcının suda çözünür kirliliği (iletkenlik)"),
    "k2_tuz": (P2, _YS, "Kumlama sonrası çözünür tuz"),
    "k2_puruzluluk": (P2, _YS, "Kumlanmış yüzey pürüzlülüğü"),
    "k2_kalinlik": (P2, _UK, "Kaplama kalınlığı"),
    "k2_darbe": (P2, _UK, "Darbe"),
    "k2_katodik_65": (P2, _UK, "Katodik ayrılma"),
    "k2_katodik_28_65": (P2, _UK, "Katodik ayrılma"),  # V-5c4d-8 b
    "k2_katodik_28_tasarim": (P2, _UK, "Katodik ayrılma"),
    "k2_arayuz": (P2, _UK, "Arayüz kirliliği"),
    "k2_sureklilik": (P2, _UK, "Süreklilik — test gerilimi"),
    # DIN 30670-1 (Plan 7 G8; kriter_katalog d1_* ile aynı yollar, toplam kalınlık blokta)
    "d1_tuz": (DIN.P, _YS, "Kumlama sonrası çözünür tuz"),
    "d1_puruzluluk": (DIN.P, _YS, "Kumlanmış yüzey pürüzlülüğü"),
    "d1_epoksi_kalinlik": (DIN.P, _UK, "Epoksi kalınlığı — astar"),
    "d1_yapistirici": (DIN.P, _UK, "Yapıştırıcı kalınlığı"),
    "d1_katodik_65": (DIN.P, _UK, "Katodik ayrılma"),
    "d1_soyulma_hortum_20": (DIN.P, _UK, "Soyulma mukavemeti — hortum ekstrüzyonu"),
    "d1_soyulma_sarma_20": (DIN.P, _UK, "Soyulma mukavemeti — sarma ekstrüzyonu"),
    "d1_darbe": (DIN.P, _UK, "Darbe dayanımı"),
    "d1_indentasyon_23": (DIN.P, _UK, "Indentasyon"),
    "d1_indentasyon_tasarim": (DIN.P, _UK, "Indentasyon @ maks. tasarım sıcaklığı"),
    "d1_uzama": (DIN.P, _UK, "PE kopmada uzama"),
    "d1_mfr": (DIN.P, _UK, "Ürün kararlılığı (ΔMFR)"),
}


def _sinif(kalem, standart):
    """Kriter süzme sınıfı: ISO 21809-1 (A/B/C) ve DIN 30670-1 (N/S) kalemin sınıfı; diğerinde
    "tümü"."""
    return kalem.kaplama_sinifi if standart in (P1, DIN.P) else "tümü"


def kriter_satiri(standart, sinif, asama, kriter):
    return tek_satir(KAPL.kriterler(standart, sinif),
                     lambda r: r[2] == asama and r[3] == kriter,
                     f"{standart} sınıf {sinif} {asama} '{kriter}'")


def kriter_degeri(r, dil, kesin=None):
    """KRITERLER satırının kabul değeri. Metin kriterleri yalnızca TR (veri Türkçe). kesin (V-5c4d-13):
    en az / en çok sınırı kesin ise "> 5 J/mm" / "< 20 mg/m²"; None → satırın kendisi
    (iso21809.KESIN)."""
    yon, d1, d2, birim = r[6], r[7], r[8], r[4]
    b = "" if birim == "—" else f" {birim}"
    if kesin is None:
        kesin = tuple(r[:4]) in KAP.KESIN
    if yon == "min":
        s = f"{'>' if kesin else MIN[dil]} {sayi(d1, dil)}{b}"
    elif yon == "maks":
        s = f"{'<' if kesin else MAKS[dil]} {sayi(d1, dil)}{b}"
    elif yon == "aralık":
        s = f"{sayi(d1, dil)} – {sayi(d2, dil)}{b}"
    elif yon == "metin" and d1 is not None:
        # ayar değeri (ISO 21809-2 10.3.2.1 "5 V/µm"; V-5c4-24): yönsüz sayı, min / maks yazılmaz
        s = f"{sayi(d1, dil)}{b}"
    elif yon == "metin" and dil == "tr":
        return r[9]
    else:
        raise SablonHatasi(_("{d} '{d2}': '{yon}' kriteri {dil} dilinde sayıya çevrilemez").format(d=r[0], d2=r[3], yon=yon, dil=dil))
    if dil == "tr" and r[9]:
        s += f" ({r[9]})"
    return s


# (standart, aşama, kriter) → sayısal kriter adı (kriter_katalog; = KAPLAMA_YT anahtarı)
KAPLAMA_KRITERI = {t["yol"][1:]: ad for ad, t in KK.SAYISAL_KRITERLER.items()
                   if isinstance(t["yol"], tuple)}


def kaplama_degeri(r, sd, dil):
    """KRITERLER satırının kabul değeri; sd (Plan 5c-4d şartname değeri) varsa yalnız o (V-5c4-8 a).
    Boş uç «standart kalır» → standart değer; «sınırsız» → o uç yazılmaz (aralık tek uçlu olur).
    Satırın koşul metni (r[9], TR) korunur."""
    if sd is None:
        return kriter_degeri(r, dil)
    bos_uc = sd.ifade[3] if sd.ifade else "standart"
    e = tuple(u if u is not None else (s if bos_uc == "standart" else None)
              for u, s in zip(sd.uygulanan, sd.standart))
    if len(e) == 1:
        yon, d1, d2 = r[6], e[0], None
    elif None not in e:
        yon, d1, d2 = "aralık", e[0], e[1]
    else:
        yon, d1, d2 = ("min", e[0], None) if e[1] is None else ("maks", e[1], None)
    return kriter_degeri(r[:6] + (yon, d1, d2) + r[9:], dil, sd.kesin and len(e) == 1)


_KAT_METNI = {"en": ("coat {i} min. {x}", "total min. {x}", "min. {x}", "order"),
              "tr": ("{i}. kat en az {x}", "toplam en az {x}", "en az {x}", "sipariş")}


def epoksi_kat_metni(katlar, dil):
    """Siparişte girilen epoksi (FBE) kat kalınlıkları (µm): "1. kat en az 50 µm; 2. kat en az
    300 µm; toplam en az 350 µm (sipariş)"; tek kat "en az 350 µm (sipariş)" (spec §4.4)."""
    kat, toplam, tek, kaynak = _KAT_METNI[dil]

    def um(x):
        return f"{sayi(x, dil, 1)} µm"
    if len(katlar) == 1:
        return f"{tek.format(x=um(katlar[0]))} ({kaynak})"
    s = "; ".join([kat.format(i=i, x=um(x)) for i, x in enumerate(katlar, 1)]
                  + [toplam.format(x=um(sum(katlar)))])
    if dil == "en":                     # cümle başı: "Coat 1 ..."
        s = s[0].upper() + s[1:]
    return f"{s} ({kaynak})"


def _kabul_metni(kalem, std, asama, kriter, r, sd, dil):
    """Kalemin kriter kabul metni; ISO 21809-2 "Kaplama kalınlığı" (k2_kalinlik) satırında kalemde
    kat kalınlıkları girilmişse standart aralığı / şartname değeri yerine kat metni (sipariş ezer)."""
    if (std, asama, kriter) == KAPLAMA_YT["k2_kalinlik"]:
        katlar = KAPL.epoksi_katlari(kalem)
        if katlar is not None:
            return epoksi_kat_metni(katlar, dil)
    return kaplama_degeri(r, sd, dil)


def _kaplama_yt(ad, std, asama, kriter):
    def f(kalem, sonuc, dil):
        return _kabul_metni(kalem, std, asama, kriter,
                            kriter_satiri(std, _sinif(kalem, std), asama, kriter), _sd(sonuc, ad), dil)
    return f


for _ad, (_std, _asama, _kriter) in KAPLAMA_YT.items():
    YER_TUTUCULAR[_ad] = _kaplama_yt(_ad, _std, _asama, _kriter)


_SICAKLIK_DESENI = re.compile(r"@\s*≥\s*(\d+(?:[.,]\d+)?)\s*°C")


def _soyulma_yuksek_sicaklik(kalem, sonuc, dil):
    """Yüksek sıcaklıkta soyulma testinin sıcaklığı (ISO 21809-1 Table 7). Değer KRITERLER
    r[9]'dan regex ile alınır; r[9] başka dile sızmasın diye EN'de sayı yeniden yazılır."""
    r = kriter_satiri(P1, kalem.kaplama_sinifi, _UK, "Soyulma mukavemeti @ yüksek sıcaklık")
    if dil == "tr":
        return r[9]
    m = _SICAKLIK_DESENI.search(r[9])
    if m is None:
        raise SablonHatasi(_("{d} sınıf {kaplama_sinifi} '{d2}': sıcaklık deseni ('@ ≥ N °C') bulunamadı: {d3!r}").format(d=r[0], kaplama_sinifi=kalem.kaplama_sinifi, d2=r[3], d3=r[9]))
    n = m.group(1).replace(",", ".")
    s = f"at >= {n} °C"
    if "maks. işletme sıcaklığında" in r[9]:
        s += f" or at maximum operating temperature if above {n} °C"
    return s


YER_TUTUCULAR["k1_soyulma_yuksek_sicaklik"] = _soyulma_yuksek_sicaklik


def _kaplama_kriterleri(bolum, kalemler, sonuclar, dil, ekstruzyon=KAPL.EKSTRUZYON_VARSAYILAN):
    """KP kaplama bölümü: ISO 21809 KRITERLER'den satır satır (yalnızca TR). ekstruzyon (V-P7-6):
    firmanın ekstrüzyon yöntemi; diğer yönteme özgü satır (DIN soyulma) yazılmaz."""
    if dil != "tr":
        raise SablonHatasi(_("kaplama_kriterleri üreticisi yalnızca TR şablonda kullanılır "
                           "(ISO 21809 kriter metinleri Türkçe)"))
    std = bolum["standart"]
    sira = []
    for k in kalemler:
        for r in KAPL.kriterler(std, _sinif(k, std)):
            anahtar = (r[2], r[3])
            if (r[2] in KAPLAMA_ASAMALARI and r[6] != "tablo" and anahtar not in sira
                    and not KAPL.ekstruzyon_disi(r[3], ekstruzyon)):
                sira.append(anahtar)
    nolar = [k.no for k in kalemler]
    # no yalnız aşamanın ilk satırında: devam satırı Excel'de A sütununda birleşir
    # (KURUM_AŞ KP'da etiket aşama başına bir kez; Antigravity BULGU-01)
    satirlar, onceki, i = [], None, 0
    for asama, kriter in sira:
        rr = [kriter_satiri(std, _sinif(k, std), asama, kriter) for k in kalemler]
        ad = KAPLAMA_KRITERI.get((std, asama, kriter))
        sdler = [None if ad is None else _sd(r, ad) for r in sonuclar]
        yeni = asama != onceki
        i += yeni
        satirlar.append(Satir(
            no=f"{bolum['no']}.{i}" if yeni else "", aktivite=asama if yeni else "",
            spec=bolum["spec"], sorumlu=bolum["sorumlu"], karakteristik=kriter,
            frekans=rr[0][12], kayit=bolum["kayit"], denetim=Denetim(bolum["firma"]),
            kontrol=kaplama_kontrolu(asama, kriter),
            kabul=(Metin(grupla(nolar, [_kabul_metni(k, std, asama, kriter, r, x, dil)
                                        for k, r, x in zip(kalemler, rr, sdler)], dil)),
                   Metin(KAPL.atif_dili(f"{std} {rr[0][13]}", dil)))))
        onceki = asama
    return tuple(satirlar)


URETECLER["kaplama_kriterleri"] = _kaplama_kriterleri
