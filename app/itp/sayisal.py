# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Sayısal şartname maddeleri motoru, boru kriterleri (Plan 5c-4b;
spec docs/superpowers/specs/2026-11-26-itp-plan5c4-sayisal-maddeler-design.md §3).

Qt'siz. İki aşama (§3.1): `coz` kalem başına hangi sayısal değerin uygulanacağını çözer ve
BoruSonucu'nu metin kurulmadan ÖNCE değiştirir (olustur'a `hazirla` ile kanca olarak iner; yer
tutucular / bloklar şartname değeriyle yazar). Sonra uygula aynı çözümü yeniden hesaplar, dokümanın
sonuçlarıyla karşılaştırır (değer uygulanmamışsa program hatası), notları ve satır izlerini yazar.

Kurallar (§3.2): seçili şartnamelerin zorunlu + seçili grup `sayisal` maddeleri; K10 çap / et /
kalite koşulu kalemin nominal D / t'sine ve kalitesine; katman sipariş 3 > özel 2 > genel 1 (üst
katman ezer, ezilene not); aynı katmanda farklı değer → SayisalCakismaSorusu (cevap siparis_ozel'e,
karar.SAYISAL_SUTUN); aynı şartnamede aynı kaleme iki madde → hata; birim dönüşümü yalnız katalog
çiftleri (kriter_katalog.standart_birime); çarpan × standart değer; standartta değer yoksa
uygulanır, kıyas "kiyassiz".

Kaplama kriterleri (Plan 5c-4d): standart değer iso21809 KRITERLER satırından (kalemin kaplama
standardı ve sınıfı; Table 2 toplam kalınlığı kaplama.toplam_kalinlik), değer yalnız
SartnameDegeri olarak taşınır (BoruSonucu alanı yok); KP kaplama üreticisi ve ITP kaplama yer
tutucuları oradan yazar. Kalemin dış kaplaması kriterin standardı değilse madde o kaleme uygulanmaz
(not); siparişte girilen toplam kalınlık (Table 2'den farklı) şartnameyi ezer (K1, not).
Plan 7: DIN 30670-1 (`d1_*`; toplam kalınlık Tablo 3, v / özel mm sipariş sayılır) ve FBE kat
kalınlıkları girilmiş kalemde `k2_kalinlik` de sipariş tarafından ezilir (kaplama.siparis_ezer).
"""
import dataclasses
import math

from app.itp import kaplama as KAPL
from app.itp import kriter_katalog as KK
from app.itp.dokuman import Not
from app.itp.hesap import (Deger, Mandrel, Ovallik, SartnameDegeri, Tolerans, _cvn_j,
                            _en_yakin_j, excel_round)
from app.itp.karar import SAYISAL_SUTUN, sayisal_anahtari, sayisal_kalem_gecerli, sinif_anahtarli
from app.itp.kontrol import kontrol_adi
from app.itp.sartname import SartnameHatasi, madde_dogrula, sayisal_deger_dogrula
from app.itp.uygula import (KATMAN, SIPARIS, UygulamaHatasi, _M, _secim_dogrula,
                            sartname_etiketi, uygulanmaz_gecerli)
from app.itp.veri import api5l_47 as API
from app.itp.veri import din30670 as DIN
from app.itp.veri import iso21809 as KAP
from app.dil import _, etkin as _arayuz_dili

TAVAN = "p_tavan"          # p_test.metin işareti: test basıncı şartname tavanıyla sınırlandı


class SayisalCakismaSorusu(Exception):
    """Aynı katmanda iki şartname aynı kriter + kaleme farklı değer veriyor (K2; V-5c4-7 c: sıkı olan
    varsayılan). Düz Exception (MandrelSorusu emsali): ekran sorar, cevap `karar_yaz` ile
    siparis_ozel'e; kayıt / tablet yolunda UygulamaHatasi'na çevrilir.
    adaylar: ({"etiket", "kaynak", "madde": [şartname id, madde id], "metin", "kiyas"}, ...)."""

    def __init__(self, kontrol, kriter, kalem, adaylar, varsayilan):
        self.kontrol, self.kriter = kontrol, kriter
        self.no = kalem.no
        self.kalem = {"D": kalem.D, "t": kalem.t, "grade": kalem.grade,   # V-5c4d-9 (2026-12-09):
                      "sinif": _anahtar_sinifi(kriter, kalem)}     # sınıf yalnız kaplama kriterinde
        self.adaylar, self.varsayilan = tuple(adaylar), varsayilan
        super().__init__(_("«{k}» / {kr}, Kalem {no}: şartnameler farklı değer veriyor: {a}").format(
            k=kontrol_adi(kontrol), kr=kriter_adi(kriter), no=kalem.no,
            a="; ".join(f"{a['etiket']} {a['kaynak']}".strip() + f": {a['metin']}"
                           for a in self.adaylar)))


def kriter_adi(kriter):
    return _(KK.SAYISAL_KRITERLER[kriter]["ad"])


def _anahtar_sinifi(kriter, kalem):
    """Karar anahtarının sınıf ögesi (V-5c4d-9, karar 2026-12-09 «yalnız kaplama»): kaplama
    kriterinde kalemin kaplama sınıfı, boru kriterinde None."""
    return kalem.kaplama_sinifi if sinif_anahtarli(kriter) else None


def karar_kapsami(soru):
    """Çakışma sorusunda kararın hangi kalemlere uygulanacağı (masaüstü penceresi ve tablet)."""
    if sinif_anahtarli(soru.kriter) and soru.kalem["sinif"] is not None:
        return _("Karar aynı çap / et / kalitede ve {s} kaplama sınıfındaki kalemlere uygulanır."
                 ).format(s=soru.kalem["sinif"])
    if sinif_anahtarli(soru.kriter):
        return _("Karar aynı çap / et / kalitedeki sınıfsız kaplamalı kalemlere uygulanır.")
    return _("Karar aynı çap / et / kalitedeki tüm kalemlere uygulanır (kaplama sınıfından "
             "bağımsız).")


def kiyas_birlestir(kiyaslar):
    """Kalem / taraf kıyaslarından tek sonuç (§3.3): gevşek ile sıkı birlikte → karisik."""
    s = set(kiyaslar) - {"", "kiyassiz"}
    if "karisik" in s or {"siki", "gevsek"} <= s:
        return "karisik"
    for k in ("gevsek", "siki", "esit"):
        if k in s:
            return k
    return "kiyassiz"


def kiyasla(tur, standart, uygulanan, bos_uc="standart", kesin=(False, False)):
    """K5 (§3.3): standart birimde, gösterim duyarlığına (0,01) yuvarlanmış değerlerle. Tolerans ve
    maks: küçük sıkı; min: büyük sıkı; aralık (5c-4d): alt uç büyük, üst uç küçük sıkı; yönsüz: kıyas
    yok. Boş uç «standart kalır» kıyasa girmez; tolerans / aralık «sınırsız» boş ucu gevşektir.
    kesin (V-5c4d-13 / V-5c4e-6): (standart kesin mi, uygulanan kesin mi); eşit değerde kesin sınır
    (> / <) kesin olmayandan (≥ / ≤) sıkıdır."""
    if tur == KK.YONSUZ:
        return "kiyassiz"
    sonuc = []
    for i, (s, u) in enumerate(zip(standart, uygulanan)):
        if u is None:
            if bos_uc == "sinirsiz" and tur in (KK.TOLERANS, KK.ARALIK) and s is not None:
                sonuc.append("gevsek")
            continue
        if s is None:
            continue
        a, b = excel_round(u, 2), excel_round(s, 2)
        if a == b:
            k_std, k_u = kesin
            sonuc.append("esit" if k_std == k_u else ("siki" if k_u else "gevsek"))
        elif (a > b) == (tur == KK.MIN or (tur == KK.ARALIK and i == 0)):
            sonuc.append("siki")
        else:
            sonuc.append("gevsek")
    return kiyas_birlestir(sonuc)


def kaplama_standardi(kriter):
    """Kaplama kriterinin standardı (ISO 21809-1 / -2, DIN 30670-1); boru kriterinde None."""
    yol = KK.SAYISAL_KRITERLER[kriter]["yol"]
    if yol == "kaplama_tablo2":
        return KAP.P1
    if yol == "kaplama_din_tablo3":
        return DIN.P
    return yol[1] if isinstance(yol, tuple) else None


def _tanim(kriter):
    return KK.SAYISAL_KRITERLER[kriter]


def standart_degeri(kriter, r, k=None):
    """BoruSonucu'ndaki standart değer, standart birimde: tolerans (eksi, artı), mandrel (tam,
    azaltılmış), diğerleri (değer,); standartta yoksa None. Kaplama (5c-4d; k kalem): KRITERLER
    satırı kalemin sınıfına göre, aralık (alt, üst) / min-maks (değer,); Table 2 / DIN Tablo 3
    (mm,)."""
    yol = _tanim(kriter)["yol"]
    if yol is None:
        return (None,)
    if yol in ("kaplama_tablo2", "kaplama_din_tablo3"):
        return (KAPL.toplam_kalinlik(k, r.pm)[0],)
    if isinstance(yol, tuple):
        from app.itp.yer_tutucu import _sinif, kriter_satiri
        s = kriter_satiri(yol[1], _sinif(k, yol[1]), yol[2], yol[3])
        return (s[7], s[8]) if s[6] == "aralık" else (s[7],)
    if kriter == "mandrel":
        return (r.mandrel.agb_mm, r.mandrel.agb_azaltilmis_mm)
    alan, __, alt = yol.partition(".")
    x = getattr(r, alan)
    if not alt:
        return (x.eksi, x.arti)
    return (getattr(x, alt),)


_CVN_TABLO = {"charpy_govde_ort": ("CVN_GOVDE", False), "charpy_govde_tekil": ("CVN_GOVDE", True),
              "charpy_kaynak_ort": ("CVN_KAYNAK", False), "charpy_kaynak_tekil": ("CVN_KAYNAK", True)}


def _kiyas_standardi(kriter, k, r):
    """Kıyas ve uygulanan değerin standardı. Charpy enerjisi (V-5c4-36): BoruSonucu alanları alt boy
    numuneye ölçekli (9.8.1.1); şartname J değeri tam boy sayılır, kıyas Table 8 tam boy değerle."""
    if kriter not in _CVN_TABLO or r.charpy.oran is None:
        return standart_degeri(kriter, r, k)
    tablo, tekil = _CVN_TABLO[kriter]
    j = float(_cvn_j(getattr(API, tablo), k.D, r.malzeme["yield_min"], API.ATIF[tablo])["j"])
    return (excel_round(API.PARAMETRELER["cvn_tekil_oran"] * j, 2) if tekil else j,)


def _tabanlar(k, r):
    smys = r.malzeme["yield_min"]
    return {"t": k.t, "D": k.D, "L": k.boy_m * 1000, "P100": 20 * smys * k.t / k.D}


def _ham(m, tur):
    if tur == KK.TOLERANS:
        return (m.get("eksi"), m.get("arti"))
    if tur == KK.MIN:
        return (m.get("alt"),)
    if tur == KK.MAKS:
        return (m.get("ust"),)
    if tur == KK.ARALIK:
        return (m.get("alt"), m.get("ust"))
    return (m.get("ust") if m.get("ust") is not None else m.get("alt"),)     # yönsüz (p_tavan)


def _uygulanan(m, kriter, std, k, r):
    """Maddenin şart koştuğu değer, standart birimde; boş uç None. Çarpanlıda standart değeri
    olmayan taraf None; hiçbir taraf hesaplanamıyorsa None döner (uygulanamaz)."""
    c = m.get("carpan")
    if c is not None:
        u = tuple(None if s is None else s * c for s in std)
        return None if all(x is None for x in u) else u
    tanim = _tanim(kriter)
    ham = _ham(m, tanim["tur"])
    if kriter == "mandrel":           # ×t: azaltılmış kalınlık numunesinde t = bukme_t_maks (19 mm)
        katsayi, taban = tanim["birimler"][m["birim"]]
        tam = ham[0] * katsayi * (k.t if taban == "t" else 1.0)
        t_maks = API.PARAMETRELER["bukme_t_maks_mm"]
        # V-5c4e-8: yalnız tam kalınlık numunesi (KURUM_B Md. 7.2.3.3, EN ISO 5173): azaltılmış taraf
        # maddeden değer almaz, standart kalır
        az = (None if std[1] is None or m.get("yalniz_tam_kalinlik")
              else ham[0] * katsayi * (t_maks if taban == "t" else 1.0))
        u = (tam, az)
    else:
        tab = _tabanlar(k, r)
        u = tuple(None if v is None else KK.standart_birime(v, m["birim"], kriter, tab) for v in ham)
    tavan = m.get("tavan")            # V-5c4e-7: formül + tavan ("0,125 × t, en çok 3,2 mm")
    return u if tavan is None else tuple(None if x is None else min(x, tavan) for x in u)


def dipnot_a(kriter, u, std):
    """API 5L 47 Table 11 dipnot a (iki ajanla PDF'e karşı doğrulandı, docs/denetim/
    KRITER-KATALOGU-PDF-DOGRULAMA-2026-11-27.md): sipariş et eksi toleransını standarttan küçük
    verirse artı tolerans bant genişliği korunacak kadar büyür. Döner: kıyas ve «standart kalır» artı
    ucu için standart (eksi, artı). V-5c4-29 (karar 2026-12-04): şartname artıyı da verirse dipnot a
    uygulanmaz; değerler olduğu gibi, kıyas orijinal standartla. Kütle: kutle_artisi (9.14.2)."""
    if (kriter == "et" and u[0] is not None and u[1] is None and None not in std
            and excel_round(u[0], 2) < excel_round(std[0], 2)):
        return std[0], excel_round(std[1] + std[0] - u[0], 2)
    return std


def kutle_artisi(et_sd, t):
    """API 5L 47 9.14.2 (V-5c4-29, karar 2026-12-04 a; üç bağımsız okuma uyumlu: docs/denetim/
    2026-12-07-9-14-2-dogrulama.md): sipariş et eksi toleransını Table 11'den küçük verirse kütle artı
    toleransı, eksi toleransındaki azalma kadar (t'nin yüzdesi olarak) YÜZDE PUANI büyür (0,1t →
    0,05t: +%10 → +%15; t = 20 mm, 1,5 → 1,0 mm: +%2,5 puan). Şartnamenin et artısını verip
    vermemesine bağlı değil. et_sd: kaleme uygulanan et SartnameDegeri ya da None. Döner: puan."""
    if et_sd is None:
        return 0.0
    u, s = et_sd.uygulanan[0], et_sd.standart[0]
    if u is None or s is None or excel_round(u, 2) >= excel_round(s, 2):
        return 0.0
    return excel_round((s - u) / t * 100, 2)


def _buyumus_standart(kriter, u, std, kutle_artis=0.0):
    """Kıyas ve «standart kalır» uç için standart: et → Table 11 dipnot a; kütle → 9.14.2 (madde artı
    ucunu vermiyorsa artı uca kutle_artis puanı eklenir)."""
    if kriter == "kutle":
        if kutle_artis and u[1] is None and std[1] is not None:
            return std[0], excel_round(std[1] + kutle_artis, 2)
        return std
    return dipnot_a(kriter, u, std)


def _standart_kesin(kriter, k):
    """V-5c4d-13: kalemin standart satırı kesin sınırlı mı (> / <; iso21809.KESIN, PDF'e karşı üç
    okuma). Yalnız kaplama KRITERLER satırından okunan kriterde olabilir."""
    yol = _tanim(kriter)["yol"]
    if not isinstance(yol, tuple):
        return False
    from app.itp.yer_tutucu import _sinif, kriter_satiri
    return tuple(kriter_satiri(yol[1], _sinif(k, yol[1]), yol[2], yol[3])[:4]) in KAP.KESIN


def _madde_kesin(m, std_kesin):
    """Maddenin sınırı kesin mi: çarpanlıda standardın kesinliği, doğrudan değerde maddenin `kesin`i."""
    return std_kesin if m.get("carpan") is not None else bool(m.get("kesin"))


def _etkin(u, std, bos_uc):
    return tuple(x if x is not None else (s if bos_uc == "standart" else None)
                 for x, s in zip(u, std))


def _yuvarla(t):
    return tuple(None if x is None else excel_round(x, 2) for x in t)


def deger_metni(kriter, degerler, dil=None):
    """Değerin kısa metni (not, soru, ipucu): tolerans "-0,04 / +0,87 mm"; diğerleri "3,2 mm"."""
    from app.itp.yer_tutucu import sayi
    dil = dil or _arayuz_dili()
    birim = _tanim(kriter)["birim"]
    b = "" if birim == "—" else f" {birim}"

    def s(x):
        return "—" if x is None else sayi(x, dil)
    if all(x is None for x in degerler):
        return _("standartta değer yok")
    if _tanim(kriter)["tur"] == KK.TOLERANS:
        return f"-{s(degerler[0])} / +{s(degerler[1])}{b}"
    if _tanim(kriter)["tur"] == KK.ARALIK:
        return f"{s(degerler[0])} – {s(degerler[1])}{b}"
    return " / ".join(s(x) for x in degerler if x is not None) + b


def _ifade(m):
    c = m.get("carpan")
    if c is not None:
        return ("carpan", (), c, m.get("bos_uc", "standart"))
    return (m["birim"], _ham(m, _tanim(m["kriter"])["tur"]), None, m.get("bos_uc", "standart"))


def _yerlestir(r, k, sd, etkin, atif):
    """Şartname değerini BoruSonucu alanına yazar (standart atfı korunur; §3.4)."""
    kriter = sd.kriter
    yol = _tanim(kriter)["yol"]
    if kaplama_standardi(kriter) is not None:        # kaplama: yalnız SartnameDegeri (5c-4d)
        return r
    if kriter == "p_tavan":
        if r.p_test.deger is not None and r.p_test.deger > etkin[0]:
            return dataclasses.replace(r, p_test=Deger(etkin[0], TAVAN, atif))
        return r
    if yol is None:                                  # hidro_sure: yalnız SartnameDegeri (blok okur)
        return r
    if kriter == "mandrel":
        m, pay = r.mandrel, API.PARAMETRELER["bukme_aciklik_pay_mm"]
        t_maks = API.PARAMETRELER["bukme_t_maks_mm"]
        b_az = None if etkin[1] is None else round(etkin[1] + 2 * t_maks + pay, 2)
        return dataclasses.replace(r, mandrel=Mandrel(
            etkin[0], etkin[1], m.epsilon, round(etkin[0] + 2 * k.t + pay, 2), b_az, "", m.atif))
    alan, __, alt = yol.partition(".")
    x = getattr(r, alan)
    if not alt:                                      # Tolerans
        # V-5c4-37: bir uç standartta kaldıysa standart metni (kütle: Table 9 özel hafif) korunur
        __, ham, c, bos_uc = sd.ifade
        koru = c is None and bos_uc == "standart" and None in ham
        yeni = Tolerans(etkin[1], etkin[0], x.metin if koru else "", x.atif)
    elif isinstance(x, Ovallik):
        birim, ham, c, __ = sd.ifade
        yuzde = (ham[0] if birim == "%D" else
                 (x.yuzde * c if c is not None and x.yuzde is not None else None))
        yeni = Ovallik(yuzde, etkin[0], "", x.atif)
    elif isinstance(x, Deger):
        yeni = Deger(etkin[0], "", x.atif)
    elif kriter in _CVN_TABLO and x.oran is not None:
        # V-5c4-36: tam boy J → alt boy (9.8.1.1, hesap.charpy ile aynı kural); ortalama verilince
        # tekil 9.8.1.2 ile yeniden türetilir (tekil maddesi katalog sırasıyla sonra gelip ezer)
        if alt.endswith("_ort"):
            ort = _en_yakin_j(etkin[0] * x.oran)
            tekil = excel_round(API.PARAMETRELER["cvn_tekil_oran"] * ort, 2)
            yeni = dataclasses.replace(x, **{alt: ort, alt[:-4] + "_tekil": tekil})
        else:
            yeni = dataclasses.replace(x, **{alt: excel_round(etkin[0] * x.oran, 2)})
    else:                                            # Charpy alt alanı (sıcaklık; CVN istenmiyor)
        yeni = dataclasses.replace(x, **{alt: etkin[0]})
    return dataclasses.replace(r, **{alan: yeni})


class _Notlar:
    """Kalem başına notlar tek notta toplanır: aynı metin → "Kalem 1-3"."""

    def __init__(self):
        self._n = {}

    def ekle(self, tur, sablon, no):
        self._n.setdefault((tur, sablon), []).append(no)

    def liste(self):
        from app.itp.yer_tutucu import kalem_etiketi
        dil = _arayuz_dili()
        out = []
        for (tur, sablon), nolar in self._n.items():
            nolar = sorted(set(nolar))
            # replace: madde no / kaynak metni süslü parantez içerebilir (format bozulmasın)
            out.append(Not(tur, sablon.replace("{kalem}", kalem_etiketi(nolar, dil))))
        return out


def _kapsar(m, k):
    """K10 (§3.2-2; V-5c4-5 açık uç + dahil bayrakları; V-5c4-4 kalite listesi)."""
    for alan, x in (("cap", k.D), ("et", k.t)):
        aralik = m.get(f"{alan}_aralik")
        if aralik is None:
            continue
        alt, ust = aralik
        alt_d, ust_d = m.get(f"{alan}_dahil") or [True, True]
        if alt is not None and not (x > alt or (alt_d and x == alt)):
            return False
        if ust is not None and not (x < ust or (ust_d and x == ust)):
            return False
    kalite = m.get("kalite")
    return kalite is None or k.grade.strip().casefold() in {q.casefold() for q in kalite}


def _kanonik_birim(m, yer):
    """Motor birim eşlemesi yapmaz (kriter_katalog.standart_birime; p5c4a ORTA-A): kayıttaki birim
    katalogdaki yazımla aynı olmalı. Girişte eşlenmemiş eski kayıt → anlaşılır hata (KeyError değil)."""
    if m.get("carpan") is not None:
        return
    izinli = _tanim(m["kriter"])["birimler"]
    if m.get("birim") not in izinli:
        oneri = KK.birim_esle(m["kriter"], m.get("birim"))
        raise UygulamaHatasi(_("{yer}: birim '{b}' kanonik yazımda değil (izinli: {izinli}){o}; "
                               "Şartnameler sayfasında maddeyi açıp kaydedin (kilitliyse Yönetici "
                               "gerekçeyle).").format(
            yer=yer, b=m.get("birim"), izinli=", ".join(izinli),
            o=_(" — «{d}» olmalı").format(d=oneri) if oneri else ""))


# V-KP-34 (2026-12-07): k1_sicak_su kod partisi F'ye kadar yönsüzdü (arayüz alt ve üst kutusu
# sunuyordu); şimdi «en çok» türünde. Eski madde / sipariş kararında yalnız «alt» varsa yalnız okumada
# (doküman üretimi) üst sınır okunur ve ⚠ not yazılır; kayıt yeniden yazılmaz. Alt + üst birlikteyse
# hata sürer; yeni girdi (madde penceresi, yürürlüğe alma, karar kaydı) yine yalnız üst kabul eder.
_ESKI_ALT_UST = frozenset({"k1_sicak_su"})
_ESKI_ALT = "_eski_alt_okundu"        # yalnız bellekte (doğrulamadan sonra eklenir, kayda yazılmaz)


def _eski_alt_ust(d, kriter):
    """→ (okunacak sözlük, dönüştürüldü mü). Girdi sözlüğü değişmez."""
    if kriter in _ESKI_ALT_UST and d.get("alt") is not None and d.get("ust") is None:
        yeni = {a: v for a, v in d.items() if a != "alt"}
        yeni["ust"] = d["alt"]
        return yeni, True
    return d, False


def _madde_denetle(m, grup_idleri, k):
    try:
        madde_dogrula(m, grup_idleri, tam=True, katalog=True)
    except SartnameHatasi as e:
        raise UygulamaHatasi(_("{ad}: sayısal madde uygulanamıyor: {e} Şartnameler sayfasında "
                               "düzeltin (kilitliyse Yönetici gerekçeyle).")
                             .format(ad=k["ad"], e=e)) from None
    _kanonik_birim(m, f"{k['ad']} {m['kaynak']}")


def _karar_denetle(o):
    kriter, kontrol = o.get("kriter"), o.get("kontrol")
    if not (kriter in KK.SAYISAL_KRITERLER and _tanim(kriter)["kontrol"] == kontrol
            and sayisal_kalem_gecerli(o.get("kalem")) and isinstance(o.get("deger"), dict)):
        raise UygulamaHatasi(_("Siparişe özel sayısal karar bozuk (kayıt elle değiştirilmiş olabilir); "
                               "«Sipariş kararlarını temizle» ile silip yeniden cevaplayın."))
    if o["kalem"]["sinif"] is not None and not sinif_anahtarli(kriter):
        # karar 2026-12-09 (kp-k0): boru kriteri kararı sınıfsızdır; sınıflı boru kararı (G ile K0
        # arası geliştirme dalında yazılmış) sessizce birleştirilmez: A ve B farklı değer taşıyabilir
        raise UygulamaHatasi(_("«{ad}» sipariş kararı kaplama sınıfına göre ({s}) kaydedilmiş; boru "
                               "kriterinde karar sınıftan bağımsızdır. «Sipariş kararlarını temizle» "
                               "ile silip yeniden cevaplayın.").format(ad=kriter_adi(kriter),
                                                                        s=o["kalem"]["sinif"]))
    if "madde" not in o["deger"]:
        try:
            sayisal_deger_dogrula(kontrol, kriter, o["deger"])
        except SartnameHatasi as e:
            raise UygulamaHatasi(_("Siparişe özel sayısal karar geçersiz: {e}").format(e=e)) from None
        _kanonik_birim(dict(o["deger"], kriter=kriter), _("Sipariş kararı"))


def _siki_aday(tur, etkinler):
    """Çakışmada varsayılan aday (V-5c4-7 c), ETKİN değerlerle (dipnot a uygulanmış, «standart kalır»
    ucu standartla dolu; «sınırsız» en gevşek): taraf taraf baskın aday varsa o, yoksa toplam bant
    genişliği küçük olan (eşitse eksi tarafı sıkı olan). Küçük değer sıkı; MIN'de büyük. Aralık
    (5c-4d, V-5c4d-6/11): alt uç büyük, üst uç küçük sıkı; skor (-alt, üst), toplamı aralık genişliği
    (en dar aralık); eşit genişlikte alt ucu büyük olan."""
    if tur == KK.YONSUZ:
        return 0
    def ters(j):                            # büyük değeri sıkı olan uç: MIN, aralığın alt ucu
        return tur == KK.MIN or (tur == KK.ARALIK and j == 0)
    skor = [tuple(math.inf if x is None else (-x if ters(j) else x) for j, x in enumerate(e))
            for e in etkinler]
    for i, a in enumerate(skor):
        if all(all(x <= y for x, y in zip(a, b)) for b in skor):
            return i
    sira = [(sum(a), a) for a in skor]      # eşit bantta sıkı eksi (ilk taraf) öne geçer
    return sira.index(min(sira))


def _birlesim_adayi(kriter, std, etkinler, adaylar, varsayilan):
    """V-5c4d-6 / V-5c4d-11 (karar 2026-12-02): aralık çakışmasında varsayılan aday EN UÇLAR
    birleşimi (en küçük alt – en büyük üst; 50–100 ve 60–110 → 50–110), kontrol için ⚠. Birleşim bir
    adaya eşitse o aday; değilse kendi değeriyle yeni aday eklenir (karar_yaz onu sipariş kararına
    `birlesim` işaretiyle yazar). «Sınırsız» uç (etkin None) birleşimde de sınırsız; iki uç da
    sınırsız kalırsa birleşim yazılamaz, eski varsayılan kalır. Döner: varsayılan aday sırası."""
    alt, ust = [e[0] for e in etkinler], [e[1] for e in etkinler]
    b = (None if None in alt else min(alt), None if None in ust else max(ust))
    for i, e in enumerate(etkinler):
        if _yuvarla(e) == _yuvarla(b):
            return i
    if b == (None, None):
        return varsayilan
    deger = {"alt": b[0], "ust": b[1], "birim": _tanim(kriter)["birim"]}
    if any(x is None and s is not None for x, s in zip(b, std)):
        deger["bos_uc"] = "sinirsiz"
    adaylar.append({"etiket": "", "kaynak": _("en uçlar birleşimi, kontrol edin ⚠"), "madde": None,
                    "deger": deger, "metin": deger_metni(kriter, b),
                    "kiyas": kiyasla(KK.ARALIK, std, b, deger.get("bos_uc", "standart"))})
    return len(adaylar) - 1


def _tavan_denetle(sd, etkin, k, r0, notlar):
    """V-5c4-30 (karar 2026-12-02 b): şartname tavanı test basıncını kırpar (şartname ezer); tavan
    API 5L'in istediği test basıncının (standart sonuç) altındaysa bilgi notu ve ⚠ (kıyas «gevşek»)."""
    api = r0.p_test.deger
    if api is None or excel_round(etkin[0], 2) >= excel_round(api, 2):
        return sd
    notlar.ekle("uyari", _("{atif}: «{ad}» {{kalem}}: tavan ({x}) API 5L'in istediği test basıncının "
                           "({y}) altında; test basıncı tavanla sınırlandı, kontrol edin.").format(
        atif=f"{sd.etiket} {sd.kaynak}".strip() or _("Sipariş kararı"), ad=kriter_adi("p_tavan"),
        x=deger_metni("p_tavan", (etkin[0],)), y=deger_metni("p_tavan", (api,))), k.no)
    return dataclasses.replace(sd, kiyas="gevsek")


def _kutle_notu(artis, arti, no, notlar):
    from app.itp.yer_tutucu import sayi
    dil = _arayuz_dili()
    notlar.ekle("uyari", _("«{ad}» {{kalem}}: et eksi toleransı standarttan küçük olduğu için kütle "
                           "artı toleransı API 5L 9.14.2'ye göre {p} yüzde puanı büyütüldü (+%{x}).")
                .format(ad=kriter_adi("kutle"), p=sayi(artis, dil), x=sayi(arti, dil)), no)


def _charpy_denetle(r, sdler, no, notlar):
    """V-5c4d-12 (karar 2026-12-02): şartname Charpy değeri uygulanan kalemde tekil en az değer
    ortalama en az değerin üstündeyse ⚠ not ("şartnameyi kontrol edin"); değerler değişmez."""
    for yer in ("govde", "kaynak"):
        if not any(x.kriter in (f"charpy_{yer}_ort", f"charpy_{yer}_tekil") for x in sdler):
            continue
        ort, tekil = getattr(r.charpy, f"{yer}_ort"), getattr(r.charpy, f"{yer}_tekil")
        if ort is not None and tekil is not None and tekil > ort:
            notlar.ekle("uyari", _("«{ad}» {{kalem}}: tekil en az değer ({t}) ortalama en az değerden "
                                   "({o}) büyük; şartnameyi kontrol edin.").format(
                ad=kriter_adi(f"charpy_{yer}_tekil"), t=deger_metni(f"charpy_{yer}_tekil", (tekil,)),
                o=deger_metni(f"charpy_{yer}_ort", (ort,))), no)


def coz(kalemler, sonuclar, secim, kayitlar, siparis_ozel, dil, n0):
    """→ (yeni sonuçlar, notlar). sonuclar: standart BoruSonucu'lar (kalemlerle aynı sıra);
    n0: şablonun sabit şartname sayısı (etiket Ş.n = n0 + seçim sırası; uygula ile aynı)."""
    adaylar, katmanlar = [], {}       # katmanlar: kontrol → ([uygulanmaz], [diğer sayısal olmayan])
    for i, (sid, k, gruplar) in enumerate(_secim_dogrula(secim or [], kayitlar), 1):
        etiket = sartname_etiketi(n0 + i, dil)
        gids = [g["id"] for g in k["gruplar"]]
        for m in k["maddeler"]:
            if m.get("grup") and m["grup"] not in gruplar:
                continue
            if m.get("tur") != "sayisal":
                katmanlar.setdefault(m.get("kontrol"), ([], []))[
                    m.get("tur") != "uygulanmaz"].append(KATMAN[k["tur"]])
                continue
            m, eski = _eski_alt_ust(m, m.get("kriter"))
            _madde_denetle(m, gids, k)
            if eski:
                m = dict(m, **{_ESKI_ALT: True})
            adaylar.append(_M(KATMAN[k["tur"]], sid, etiket, m))
    kararlar = [o for o in siparis_ozel if isinstance(o, dict) and o.get("sutun") == SAYISAL_SUTUN]
    if not adaylar and not kararlar:
        return tuple(sonuclar), []
    for i, o in enumerate(kararlar):
        deger, eski = (_eski_alt_ust(o["deger"], o.get("kriter")) if isinstance(o.get("deger"), dict)
                       else (None, False))
        if eski:
            o = dict(o, deger=deger)
        _karar_denetle(o)
        if eski:
            kararlar[i] = dict(o, deger=dict(deger, **{_ESKI_ALT: True}))
    iptal = _iptal_kontroller(katmanlar, adaylar, kararlar, siparis_ozel, kalemler)
    adaylar = [m for m in adaylar if m.madde["kontrol"] not in iptal]
    kararlar = [o for o in kararlar if o["kontrol"] not in iptal]
    if not adaylar and not kararlar:
        return tuple(sonuclar), []
    notlar = _Notlar()
    yeni = []
    for k, r in zip(kalemler, sonuclar):
        r0 = r                                # standart sonuç (V-5c4-30: API test basıncı)
        kalem_kararlari = {o["kriter"]: o for o in kararlar          # V-5c4d-9 (2026-12-09): sınıf
                           if _karar_anahtari(o) == sayisal_anahtari(   # yalnız kaplama kriterinde
                               k.D, k.t, k.grade, _anahtar_sinifi(o["kriter"], k))}
        kriterler = [kr for kr in KK.SAYISAL_KRITERLER
                     if kr in kalem_kararlari or any(m.madde["kriter"] == kr for m in adaylar)]
        sdler, artis = [], 0.0
        for kriter in kriterler:              # katalog sırası: p_test p_tavan'dan, et kütleden önce
            sd = _kriter_coz(kriter, k, r, [m for m in adaylar if m.madde["kriter"] == kriter],
                             kalem_kararlari.get(kriter), notlar, artis)
            if sd is None:
                continue
            sd, etkin, atif = sd
            if kriter == "p_tavan":
                sd = _tavan_denetle(sd, etkin, k, r0, notlar)
            r = _yerlestir(r, k, sd, etkin, atif)
            sdler.append(sd)
            if kriter == "et":
                artis = kutle_artisi(sd, k.t)
        if artis and r.kutle.arti is not None and not any(x.kriter == "kutle" for x in sdler):
            arti = excel_round(r.kutle.arti + artis, 2)       # 9.14.2: kütle maddesi yoksa da büyür
            r = dataclasses.replace(r, kutle=dataclasses.replace(r.kutle, arti=arti))
            _kutle_notu(artis, arti, k.no, notlar)
        _charpy_denetle(r, sdler, k.no, notlar)
        yeni.append(dataclasses.replace(r, sartname_degerleri=tuple(sdler)) if sdler else r)
    return tuple(yeni), notlar.liste()


def _iptal_kontroller(katmanlar, adaylar, kararlar, siparis_ozel, kalemler):
    """Y-2 (2026-12-09; V-KP-91): uygulanmaz maddesi geçerli olan kontroller (katman kuralı
    `uygula.uygulanmaz_gecerli`, uygula ile tek kaynak). Bu kontrollerin sayısal maddeleri ve madde
    seçen kararları işlenmez (değer, et → kütle 9.14.2, çakışma sorusu yok). Uygulanmazı ezebilecek
    olanlar diğer katmana sayılır: hedefsiz sipariş hücre kararı, bir kaleme uyan doğrudan değerli
    sayısal karar ve uygulanmazdan üst katmanda olup bir kaleme uyan sayısal madde (uygula da yalnız
    bir kaleme uygulanan sayısal maddeyi katmana sayar)."""
    from app.itp.karar import MANDREL_SUTUN
    from app.itp.denetim_kodu import AYAR_SUTUN
    for o in siparis_ozel:
        if (isinstance(o, dict) and o.get("madde") is None and "satir" not in o
                and o.get("sutun") not in (SAYISAL_SUTUN, MANDREL_SUTUN, AYAR_SUTUN)):
            katmanlar.setdefault(o.get("kontrol"), ([], []))[1].append(SIPARIS)
    for o in kararlar:
        if "madde" not in o["deger"] and any(_karar_anahtari(o) == sayisal_anahtari(
                k.D, k.t, k.grade, _anahtar_sinifi(o["kriter"], k)) for k in kalemler):
            katmanlar.setdefault(o["kontrol"], ([], []))[1].append(SIPARIS)
    iptal = set()
    for kontrol, (uyg, diger) in katmanlar.items():
        if not uyg:
            continue
        ust = [m.katman for m in adaylar if m.madde["kontrol"] == kontrol and m.katman > max(uyg)
               and any(_kapsar(m.madde, k) for k in kalemler)]
        if uygulanmaz_gecerli(uyg, diger + ust):
            iptal.add(kontrol)
    return iptal


def _kriter_coz(kriter, k, r, ms, karar, notlar, kutle_artis=0.0):
    """Bir kalem + kriter için uygulanacak değer: (SartnameDegeri, etkin değer, atıf) ya da None.
    kutle_artis: kalemin et maddesinden gelen 9.14.2 puanı (kutle_artisi)."""
    tanim = _tanim(kriter)
    ad = kriter_adi(kriter)
    kstd = kaplama_standardi(kriter)
    if kstd is not None:                             # 5c-4d: kalemin kaplaması / sipariş kalınlığı
        neden = None
        if KAPL.kalem_standardi(k) != kstd:
            neden = ("aralik_disi", _("{atif}: «{ad}» maddesi {{kalem}} için uygulanmadı: kalemin "
                                      "dış kaplaması {std} değil."))
        elif KAPL.siparis_ezer(k, kriter, r.pm):
            neden = ("ezildi", _("{atif}: «{ad}» {{kalem}} için siparişte girilen kat kalınlıkları "
                                 "geçerli; madde uygulanmadı.") if kriter == "k2_kalinlik" else
                     _("{atif}: «{ad}» {{kalem}} için siparişte girilen toplam kaplama "
                       "kalınlığı geçerli; madde uygulanmadı."))
        if neden is not None:
            atiflar = [m.atif for m in ms]
            if karar is not None and not ms:      # doğrudan değerli sipariş kararı da sessiz kalmaz
                atiflar = [_("Sipariş kararı")]
            for atif in atiflar:
                notlar.ekle(neden[0], neden[1].format(atif=atif, ad=ad, std=kstd), k.no)
            return None
    std = _kiyas_standardi(kriter, k, r)
    std_kesin = _standart_kesin(kriter, k)
    uyan = [m for m in ms if _kapsar(m.madde, k)]
    # K10 notu şartname başına: o şartnamenin bu kritere hiçbir maddesi kaleme uymuyorsa (KURUM_AŞ
    # Tablo-4 boşluğu); maddelerinden biri uyuyorsa diğerlerinin aralık dışı olması olağandır
    for sid in dict.fromkeys(m.sid for m in ms):
        disarida = [m for m in ms if m.sid == sid]
        if not any(m in uyan for m in disarida):
            atif = f"{disarida[0].etiket} " + ", ".join(dict.fromkeys(m.kaynak for m in disarida))
            notlar.ekle("aralik_disi", _("{atif}: «{ad}» maddesi {{kalem}} aralığında (çap / et / "
                                         "kalite) değil; bu kaleme uygulanmadı.")
                        .format(atif=atif.strip(), ad=ad), k.no)
    sidler = [m.sid for m in uyan]
    for sid in set(sidler):
        if sidler.count(sid) > 1:
            ikiz = [m for m in uyan if m.sid == sid]
            raise UygulamaHatasi(_("{atif}: «{ad}» için aynı şartnamenin {n} maddesi Kalem {no}'e "
                                   "uyuyor ({x}); aralıklar çakışmamalı. Şartnameyi düzeltin.")
                                 .format(atif=ikiz[0].etiket, ad=ad, n=len(ikiz), no=k.no,
                                         x=", ".join(m.kaynak for m in ikiz)))
    secilen = None                                   # (madde sözlüğü, etiket, kaynak, madde ref)
    if karar is not None and "madde" not in karar["deger"]:
        secilen = (dict(karar["deger"], kriter=kriter), "", "", ())
        if karar.get("birlesim"):               # V-5c4d-6: en uçlar birleşimi seçildi → ⚠ not
            d = karar["deger"]
            notlar.ekle("uyari", _("«{ad}» {{kalem}}: şartnameler arası aralık çakışmasında en uçlar "
                                   "birleşimi ({d}) uygulandı; şartnameleri kontrol edin.").format(
                ad=ad, d=deger_metni(kriter, (d.get("alt"), d.get("ust")))), k.no)
        for m in uyan:
            notlar.ekle("ezildi", _("{atif}: «{ad}» {{kalem}} için sipariş kararı geçerli; madde "
                                    "uygulanmadı.").format(atif=m.atif, ad=ad), k.no)
    elif karar is not None:
        ref = karar["deger"]["madde"]
        m = next((m for m in uyan if [m.sid, m.madde["id"]] == ref), None)
        if m is None:                                 # V-5c4-28
            notlar.ekle("uyari", _("Sipariş kararı: «{ad}» {{kalem}} için seçilen madde (kayıt "
                                   "{sid}, {mid}) bu siparişin seçiminde ya da kalemin aralığında "
                                   "yok; karar uygulanmadı.").format(ad=ad, sid=ref[0], mid=ref[1]),
                        k.no)
        else:
            secilen = (m.madde, m.etiket, m.kaynak, (m.sid, m.madde["id"]))
            for x in uyan:
                if x is not m:
                    notlar.ekle("ezildi", _("{atif}: «{ad}» {{kalem}} için sipariş kararıyla "
                                            "seçilen değer geçerli; madde uygulanmadı.")
                                .format(atif=x.atif, ad=ad), k.no)
    if secilen is None and uyan:
        ust = max(m.katman for m in uyan)
        for m in uyan:
            if m.katman < ust:
                notlar.ekle("ezildi", _("{atif}: «{ad}» {{kalem}} için üst öncelikli değer geçerli; "
                                        "madde uygulanmadı.").format(atif=m.atif, ad=ad), k.no)
        ust_m = [m for m in uyan if m.katman == ust]
        degerler = []
        for m in ust_m:
            u = _uygulanan(m.madde, kriter, std, k, r)
            if u is None:
                notlar.ekle("karsiligi_yok", _("{atif}: «{ad}» {{kalem}}: standartta sayısal değer "
                                               "yok; çarpan uygulanamadı.")
                            .format(atif=m.atif, ad=ad), k.no)
                continue
            degerler.append((m, u, _etkin(u, _buyumus_standart(kriter, u, std, kutle_artis),
                                          m.madde.get("bos_uc", "standart")),
                             _madde_kesin(m.madde, std_kesin)))
        if len({(_yuvarla(e), ks) for __, __, e, ks in degerler}) > 1:
            secenekler = [{"etiket": m.etiket, "kaynak": m.kaynak, "madde": [m.sid, m.madde["id"]],
                           # O-4: kesin aday "< x" / "> x" (yalnız ≤ / ≥ farkı olan adaylar ayırt edilir)
                           "metin": (("< " if tanim["tur"] == KK.MAKS else "> ") if ks else "")
                                    + deger_metni(kriter, e),
                           "kiyas": kiyasla(tanim["tur"],
                                            _buyumus_standart(kriter, u, std, kutle_artis), u,
                                            m.madde.get("bos_uc", "standart"), (std_kesin, ks))}
                          for m, u, e, ks in degerler]
            etkinler = [e for __, __, e, __ in degerler]
            varsayilan = _siki_aday(tanim["tur"], etkinler)
            esler = [i for i, (__, __, e, ks) in enumerate(degerler)       # eşit değerde kesin sıkı
                     if ks and _yuvarla(e) == _yuvarla(etkinler[varsayilan])]
            if esler:
                varsayilan = esler[0]
            if tanim["tur"] == KK.ARALIK:
                varsayilan = _birlesim_adayi(kriter, std, etkinler, secenekler, varsayilan)
            raise SayisalCakismaSorusu(tanim["kontrol"], kriter, k, secenekler, varsayilan)
        if degerler:
            m = degerler[0][0]
            secilen = (m.madde, m.etiket, m.kaynak, (m.sid, m.madde["id"]))
    if secilen is None:
        return None
    madde, etiket, kaynak, ref = secilen
    u = _uygulanan(madde, kriter, std, k, r)
    if u is None:
        notlar.ekle("karsiligi_yok", _("{atif}: «{ad}» {{kalem}}: standartta sayısal değer yok; "
                                       "çarpan uygulanamadı.")
                    .format(atif=f"{etiket} {kaynak}".strip() or _("Sipariş kararı"), ad=ad), k.no)
        return None
    bos_uc = madde.get("bos_uc", "standart")
    std_a = _buyumus_standart(kriter, u, std, kutle_artis)
    if std_a != std and u[1] is None and bos_uc == "standart":
        if kriter == "kutle":
            _kutle_notu(kutle_artis, std_a[1], k.no, notlar)
        else:
            notlar.ekle("uyari", _("«{ad}» {{kalem}}: eksi tolerans standarttan küçük olduğu için "
                                   "artı tolerans API 5L Table 11 dipnot a'ya göre bant genişliği "
                                   "korunacak kadar büyütüldü.").format(ad=ad), k.no)
    kesin = _madde_kesin(madde, std_kesin)
    if madde.get(_ESKI_ALT):                         # V-KP-34
        notlar.ekle("uyari", _("{atif}: «{ad}» {{kalem}}: eski kayıt: alt sınır olarak girilmiş değer "
                               "üst sınır olarak okundu — şartnameyi kontrol edin.").format(
            atif=f"{etiket} {kaynak}".strip() or _("Sipariş kararı"), ad=ad), k.no)
    sd = SartnameDegeri(kriter, std, u, etiket, kaynak,
                        kiyasla(tanim["tur"], std_a, u, bos_uc, (std_kesin, kesin)),
                        _ifade(dict(madde, kriter=kriter)), ref, kesin, madde.get("tavan"))
    return sd, _etkin(u, std_a, bos_uc), f"{etiket} {kaynak}".strip() or _("Sipariş kararı")


def _karar_anahtari(o):
    """Kararın (ya da sorunun) kalem anahtarı (D, t, kalite, sınıf; V-5c4d-9)."""
    k = o["kalem"] if isinstance(o, dict) else o.kalem
    return sayisal_anahtari(k["D"], k["t"], k["grade"], k["sinif"])


def hazirla(secim, kayitlar, siparis_ozel):
    """olustur'un `sayisal` kancası: (kalemler, sonuclar, dil, n0) → yeni sonuçlar."""
    secim, ozel = list(secim or []), list(siparis_ozel or [])

    def kanca(kalemler, sonuclar, dil, n0):
        return coz(kalemler, sonuclar, secim, kayitlar or {}, ozel, dil, n0)[0]
    return kanca


def karar_yaz(siparis_ozel, soru, i):
    """Çakışma cevabı (aday i): aynı kontrol + kriter + kalem anahtarının eski sayısal kararı
    atılır; yeni liste. Maddesiz aday (V-5c4d-6 en uçlar birleşimi) kendi değeriyle ve `birlesim`
    işaretiyle yazılır (motor dokümana ⚠ not yazar)."""
    anahtar = _karar_anahtari(soru)

    def ayni(o):
        return (isinstance(o, dict) and o.get("sutun") == SAYISAL_SUTUN
                and o.get("kriter") == soru.kriter and sayisal_kalem_gecerli(o.get("kalem"))
                and _karar_anahtari(o) == anahtar)
    a = soru.adaylar[i]
    karar = {"kontrol": soru.kontrol, "sutun": SAYISAL_SUTUN, "kriter": soru.kriter,
             "kalem": dict(soru.kalem), "deger": {"madde": list(a["madde"])} if a["madde"] is not None
             else dict(a["deger"]), "kaynak": "siparis", "madde": None}
    if a["madde"] is None:
        karar["birlesim"] = True
    return [o for o in siparis_ozel if not ayni(o)] + [karar]
