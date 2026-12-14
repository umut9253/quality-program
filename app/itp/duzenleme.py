# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Tablette ITP / KP düzenlemenin Qt'siz çekirdeği (Plan 5d-2; spec
docs/superpowers/specs/2026-11-26-itp-plan5d2-5d3-tablette-itp-design.md §2).

Masaüstü akışının (Oluştur → sorular → siparis_ozel → Kaydet) sunucusuz, Qt'siz karşılığı. Sunucu
yalnız çağırır; masaüstü çakışma / çeviri cevabının yazma kuralını buradan alır
(`sartname_cevabi_yaz`, tek kaynak). Motor (olustur / uygula / sayisal) DEĞİŞMEZ: sorular istisna
olarak yükselmeye devam eder; burada her istisna tek bir `Soru`ya çevrilir.

Form (tablet ↔ sunucu sözleşmesi, §2.1): sablon, baslik (musteri YOK: sunucu kart + belge adından
üretir), musteri_id, belge_adi, kalemler (sayılar METİN; ayrıştırma `kalem_oku`), onek_duzelt,
sartnameler, kararlari_temizle, siparis_ozel, sayi_dili. İstemci durum / rev_sira / son_aktarim /
goruntu / onay GÖNDEREMEZ (400; sessiz yok sayma yok).

sayi_dili ("tr" | "en"): formdaki sayı metinlerinin (kalemler ve «Kendi değerim» cevabı) yazıldığı dil
(bağımsız inceleme YÜKSEK-2): tablet arayüz dili, kullanıcının sunucudaki kayıtlı dilinden farklı
olabilir (dil masaüstünde değiştirilmişse). form_uret bu dille yazar ve alanı forma koyar; tablet
gönderirken aynısını yollar. Alan yoksa (eski istemci) istek dili (kullanıcının kayıtlı dili) esastır.

Soru döngüsü DURUMSUZDUR (V-5d2-2 a): form ve o turun siparis_ozel'i her istekte gelir; cevap aynı
isteğe eklenir. Sunucu yarım oturum tutmaz.
"""
import copy
import dataclasses
import math
import re
import sys
import traceback

from app import dil
from app.dil import N_, _
from app.itp import denetim_kodu as DK
from app.itp import goruntu
from app.itp import kaplama as KAPL
from app.itp import kayit as R
from app.itp import kriter_katalog as KK
from app.itp import sayisal as SY
from app.itp import sayisal_arayuz as SA
from app.itp.dokuman import DN_MAKS, Baslik, Kalem
from app.itp.hesap import pm as boru_pm
from app.itp.karar import (basinc_iki_ondalik, mandrel_anahtari, mandrel_karari_yaz,
                           mandrel_kararlari)
from app.itp.kontrol import kontrol_adi
from app.itp.olustur import SABLONLAR, NumaraOnekiHatasi, olustur, sablon_modulu
from app.itp.sartname import SartnameHatasi, sayi_oku, yabanci_mesaji, yabanci_secim
from app.sayi_yazim import kural, sayi_yaz
from app.itp.siparis_secim import (KIYAS_ISARETI, DuzeltmeHatasi, duzeltme_bul, duzeltme_girdileri_kontrol,
                                   duzeltme_sonucu,
                                   duzeltme_sutunlari, duzeltme_yaz, hucre_metni, ozel_temizle,
                                   satir_hedefi, secim_kontrol)
from app.itp.aralik import EslesmeHatasi
from app.itp.uygula import CakismaSorusu, CeviriSorusu, UygulamaHatasi, uygula
from app.itp.yer_tutucu import MandrelSorusu, SablonHatasi, sayi

BASLIK_ALANLARI = tuple(f.name for f in dataclasses.fields(Baslik) if f.name != "musteri")
KALEM_ALANLARI = ("no", "psl", "grade", "D", "t", "boy_m", "miktar_m", "amac", "dis_kaplama",
                  "ic_kaplama", "kaplama_sinifi", "kaplama_kalinligi",
                  # kod partisi G (V-P7-1, Plan 7 G10): masaüstü sütunlarıyla aynı
                  "dis_kaplama_standardi", "dn", "kat_kalinliklari")
FORM_ALANLARI = ("sablon", "baslik", "musteri_id", "belge_adi", "kalemler", "onek_duzelt",
                 "sartnameler", "kararlari_temizle", "siparis_ozel", "sayi_dili")
YASAK_ALANLAR = ("durum", "rev_sira", "son_aktarim", "goruntu", "onay")
# V-5d2-11 (kod partisi I, 2026-12-09): sabit kalem sınırı yok; yalnız sunucunun istek boyutu sınırı
# (app/sunucu.py EN_FAZLA_GOVDE, aşılırsa anlaşılır 413)


class FormHatasi(ValueError):
    """Form yapısı geçersiz (istemci hatası); mesaj kullanıcıya gösterilir (400)."""


class CevapHatasi(ValueError):
    """Soru cevabı geçersiz (listede olmayan seçenek, boş metin, sınır dışı sayı); 400."""


class SoruDegisti(Exception):
    """Gelen cevap şimdi sorulan soruya ait değil (form ya da kayıt değişti); 409."""


class SoruDesteklenmiyor(Exception):
    """Motor işleyicisi olmayan bir soru yükseltti (program hatası); 409, sessiz değil."""


class KilitliHatasi(R.KayitHatasi):
    """Kayıt artık taslak değil (bu arada onaylandı / revize edildi); tablette 409."""


KILITLI = N_("Kayıt onaylandı / revize edildi; artık düzenlenemez.")


class OnDenetimHatasi(Exception):
    """Kaydın ya da bağlı verinin durumu işleme izin vermiyor (müşterisiz / pasif müşteri, cevapsız
    soru, kilit görüntüsü üretilemez); tablette 409, hiçbir şey yazılmaz (Plan 5d-3)."""


class RevGerekli(FormHatasi):
    """Rev sayısal değil: yeni rev istemciden istenir (tablette 400 + gerekli: "rev")."""


class SoruGerekli(Exception):
    """Döngü bir soruda durdu: istemci cevaplayıp aynı formu (bu siparis_ozel ile) yeniden gönderir."""

    def __init__(self, soru, siparis_ozel, onek_duzelt):
        super().__init__(soru.metin)
        self.soru, self.siparis_ozel, self.onek_duzelt = soru, tuple(siparis_ozel), onek_duzelt


@dataclasses.dataclass(frozen=True)
class Girdi:
    sablon: str
    baslik: Baslik
    kalemler: tuple
    onek_duzelt: bool
    secim: tuple
    siparis_ozel: tuple
    musteri_id: int
    ozel_ad: str | None
    # formdaki sayı metinlerinin dili; None: istek dili (eski istemci). Okuma bilgisidir, içerik değil:
    # eşitliğe girmez (aynı değerler farklı yazımla gelmiş olabilir)
    sayi_dili: str | None = dataclasses.field(default=None, compare=False)


@dataclasses.dataclass(frozen=True)
class Ortam:
    firma: str              # firma adı (ayarlar)
    sartnameler: dict       # şartname kayıt id → kayıt
    musteriler: dict        # müşteri kart id → kart (yalnız ad + durum okunur)
    ekstruzyon: str | None = None   # firma ekstrüzyon yöntemi (V-P7-6; None → varsayılan)


@dataclasses.dataclass(frozen=True)
class Sonuc:
    dokuman: object
    siparis_ozel: tuple
    onek_duzelt: bool
    uyarilar: tuple


@dataclasses.dataclass(frozen=True)
class Soru:
    tur: str                 # cakisma | ceviri | mandrel | numara_oneki | sayisal_cakisma
    anahtar: tuple           # kararlı kimlik (yalnız metin); JSON'da liste
    baslik: str              # isteğin dilinde
    metin: str
    secenekler: tuple = ()   # ((id, etiket), ...)
    serbest: dict | None = None    # {"tur": metin|tam_sayi|sayi_birim, "secenek", "etiket", ...}
    varsayilan: str | None = None  # önceden seçili seçenek
    belge_dili: str | None = None  # metin cevabının yazılacağı dil (belge dili)
    ek: str = ""             # ek bilgi satırı (ör. standart değer örneği)

    def json(self):
        return {"tur": self.tur, "anahtar": list(self.anahtar), "baslik": self.baslik,
                "metin": self.metin, "ek": self.ek, "varsayilan": self.varsayilan,
                "secenekler": [{"id": i, "etiket": e} for i, e in self.secenekler],
                "serbest": self.serbest, "belge_dili": self.belge_dili}


# ── form ayrıştırma ─────────────────────────────────────────────────
def _tam_sayi(x):
    return isinstance(x, int) and not isinstance(x, bool)


def sayi_dili_dogrula(x):
    """İstemcinin bildirdiği sayı yazım dili: yalnız "tr" / "en"; değilse FormHatasi (400)."""
    if not isinstance(x, str) or x not in dil.DILLER:
        raise FormHatasi(_("'{a}' alanı geçersiz: yalnız tr ya da en.").format(a="sayi_dili"))
    return x


def kalem_oku(sira, a, sayi_dili=None):
    """Tablet kalem satırı → Kalem. Kural ve mesajlar masaüstü `kalemleri_oku` ile aynı (sayı yazımı
    app/sayi_yazim.py: TR virgül ondalık / nokta binlik, EN tersi; `sayi_dili` verilmezse istek dili;
    boş / sayı değil / tam sayı değil). Boş kaplama kalınlığı + sınıf: ISO 21809-1 Tablo 2 sınıf 1
    değeri (masaüstünün "oto" hücresi; V-5d2-9 a)."""
    if not isinstance(a, dict):
        raise FormHatasi(_("Satır {d}: kalem bir nesne olmalı.").format(d=sira))
    fazla = sorted(str(x) for x in set(a) - set(KALEM_ALANLARI))
    if fazla:
        raise FormHatasi(_("Satır {d}: bilinmeyen kalem alanı: {a}").format(d=sira, a=", ".join(fazla)))

    def metin(alan, varsayilan=""):
        x = a.get(alan, varsayilan)
        if x is None:
            return ""
        if isinstance(x, bool) or not isinstance(x, (str, int, float)):
            raise FormHatasi(_("Satır {d}: '{a}' alanı geçersiz türde.").format(d=sira, a=alan))
        return x if isinstance(x, str) else format(x, ".15g")

    def sayi_(alan, ad):
        ham = a.get(alan)
        if isinstance(ham, (int, float)) and not isinstance(ham, bool):   # JSON sayısı: dil kuralı yok
            if not math.isfinite(ham):
                raise ValueError(_("Satır {d}: {ad} sayı değil ('{metin}')").format(d=sira, ad=ad, metin=ham))
            return float(ham)
        m = metin(alan).strip()
        if not m:
            raise ValueError(_("Satır {d}: {ad} boş").format(d=sira, ad=ad))
        try:
            return sayi_oku(m, sayi_dili)    # formun yazıldığı dil (yoksa istek dili)
        except SartnameHatasi:
            raise ValueError(_("Satır {d}: {ad} sayı değil ('{metin}'). {kural}").format(
                d=sira, ad=ad, metin=m, kural=kural(sayi_dili))) from None

    no_metni = metin("no").strip()
    try:
        no = int(no_metni)
    except ValueError:
        raise ValueError(_("Satır {d}: kalem no tam sayı olmalı ('{no_metni}')").format(
            d=sira, no_metni=no_metni)) from None
    D, t = sayi_("D", "D"), sayi_("t", "t")
    dis = metin("dis_kaplama", "çıplak")
    # standart gönderilmezse (eski istemci) dış kaplamanın varsayılanı açıkça yazılır (masaüstü gibi)
    std = metin("dis_kaplama_standardi").strip() or KAPL.varsayilan_standart(dis)
    sinif = metin("kaplama_sinifi") or None
    dn = None
    if metin("dn").strip():
        x = sayi_("dn", "DN")
        if not float(x).is_integer():
            raise ValueError(_("Satır {d}: DN tam sayı olmalı ('{metin}')").format(
                d=sira, metin=metin("dn").strip()))
        dn = int(x)
    try:
        katlar = KAPL.kat_oku(metin("kat_kalinliklari"), sayi_dili)
    except ValueError as e:
        raise ValueError(_("Satır {d}: kaplama kalınlığı: {e}").format(d=sira, e=e)) from None
    kalinlik = None
    if metin("kaplama_kalinligi").strip():
        kalinlik = sayi_("kaplama_kalinligi", _("kaplama kalınlığı"))
    elif (std == KAPL.DIN_30670 and sinif in (KAPL.siniflar(dis, std) or ()) and dn is not None
          and 1 <= dn <= DN_MAKS):                     # masaüstü "oto": Tablo 3 n değeri
        kalinlik = KAPL.din_kalinlik("n", dn).deger
    elif (std != KAPL.DIN_30670 and sinif is not None
          and sinif in KAPL.KAPLAMA_SINIFLARI.get(dis, ()) and D > 0 and t > 0):
        kalinlik = KAPL.min_kalinlik(sinif, 1, boru_pm(D, t)).deger
    return Kalem(no=no, psl=metin("psl"), grade=metin("grade"), D=D, t=t,
                 boy_m=sayi_("boy_m", "boy"), miktar_m=sayi_("miktar_m", "miktar"),
                 amac=metin("amac"), dis_kaplama=dis, ic_kaplama=metin("ic_kaplama", "çıplak"),
                 kaplama_sinifi=sinif, kaplama_kalinligi=kalinlik, dis_kaplama_standardi=std,
                 dn=dn, kat_kalinliklari_um=katlar)


def form_oku(form, kartlar, sartnameler):
    """Tablet formu → Girdi. kartlar: müşteri kart id → kart; sartnameler: id → kayıt.
    kararlari_temizle bir kez `true` gelir (V-5c2-7); her okumada seçimden çıkan şartnamenin çeviri
    cevapları atılır (`ozel_temizle`, masaüstünün seçim anındaki davranışı)."""
    if not isinstance(form, dict):
        raise FormHatasi(_("Form bir nesne olmalı."))
    for alan in YASAK_ALANLAR:
        if alan in form:
            raise FormHatasi(_("'{a}' alanı tabletten gönderilemez (kayıt durumu yalnız "
                               "onay / yeni rev akışıyla değişir).").format(a=alan))
    fazla = sorted(str(x) for x in set(form) - set(FORM_ALANLARI))
    if fazla:
        raise FormHatasi(_("Bilinmeyen form alanı: {a}").format(a=", ".join(fazla)))
    sablon = form.get("sablon")
    if sablon not in SABLONLAR:
        raise FormHatasi(_("Bilinmeyen şablon: {s!r}").format(s=sablon))
    b = form.get("baslik")
    if not isinstance(b, dict) or set(b) - set(BASLIK_ALANLARI) or not all(
            isinstance(x, str) for x in b.values()):
        raise FormHatasi(_("Başlık alanları geçersiz (müşteri adı belge adından üretilir)."))
    for alan in ("onek_duzelt", "kararlari_temizle"):
        if not isinstance(form.get(alan, False), bool):
            raise FormHatasi(_("'{a}' alanı geçersiz türde.").format(a=alan))
    sayi_dili = sayi_dili_dogrula(form["sayi_dili"]) if "sayi_dili" in form else None
    kid = form.get("musteri_id")
    if kid is not None and not _tam_sayi(kid):
        raise FormHatasi(_("Müşteri kimliği tam sayı olmalı."))
    kart = R._kart_bul({"musteri_id": kid}, kartlar)
    belge = form.get("belge_adi")
    if belge is not None and not isinstance(belge, str):
        raise FormHatasi(_("'{a}' alanı geçersiz türde.").format(a="belge_adi"))
    belge_adi, ozel = (R.belge_adi_ayir(belge, kart["ad"]) if belge and belge.strip()
                       else (kart["ad"], None))
    kalemler = form.get("kalemler")
    if not isinstance(kalemler, list) or not kalemler:
        raise FormHatasi(_("Kalem listesi en az bir kalem içermeli."))
    secim = form.get("sartnameler", [])
    R._secim_kontrol(secim)
    oz = form.get("siparis_ozel", [])
    R._siparis_ozel_kontrol(oz)
    secim_kontrol(secim, sartnameler)
    if adlar := yabanci_secim(secim, sartnameler, kid):   # 2026-12-07 (V-5d2-23): sunucu 400
        raise FormHatasi(yabanci_mesaji(adlar))
    oz = ozel_temizle(oz, secim, form.get("kararlari_temizle", False))
    return Girdi(sablon=sablon,
                 baslik=Baslik(musteri=belge_adi,
                               **{a: b.get(a, "").strip() for a in BASLIK_ALANLARI}),
                 kalemler=tuple(kalem_oku(i + 1, k, sayi_dili) for i, k in enumerate(kalemler)),
                 onek_duzelt=form.get("onek_duzelt", False),
                 secim=tuple(copy.deepcopy(secim)), siparis_ozel=tuple(copy.deepcopy(oz)),
                 musteri_id=kid, ozel_ad=ozel, sayi_dili=sayi_dili)


def _ayarlar(oz):
    return [o for o in oz if isinstance(o, dict) and o.get("sutun") == DK.AYAR_SUTUN]


AYAR_HATA = N_("Sipariş geneli denetim kodları tablette eklenemez ya da değiştirilemez; masaüstünde "
               "«Denetim kodları…» ile düzeltin.")


def _duzeltme_kontrol(yeni, eski):
    """Hücre düzeltmesinin içerik kuralı kayıt yolunda da (`duzelt` ile ortak; denetim ORTA-1)."""
    try:
        duzeltme_girdileri_kontrol(yeni, eski)
    except DuzeltmeHatasi as e:
        raise FormHatasi(str(e)) from None


def kayit_kur(g):
    """Yeni taslak kaydı. Hedefli hücre düzeltmeleri (V-ON-13) gelebilir; yapısı form_oku'da
    (kayit._siparis_ozel_kontrol) denetlendi. Sipariş geneli denetim ayarı masaüstü işi (V-KP-44)."""
    if _ayarlar(g.siparis_ozel):
        raise FormHatasi(_(AYAR_HATA))
    _duzeltme_kontrol(g.siparis_ozel, [])
    return R.kayit_kur(g.sablon, g.baslik, g.kalemler, g.onek_duzelt,
                       sartnameler=list(g.secim), siparis_ozel=list(g.siparis_ozel),
                       musteri_id=g.musteri_id, musteri_ozel_ad=g.ozel_ad)


def taslak_guncelle(eski, g):
    """Taslağı formla günceller (saf; yazma işleminin İÇİNDE taze kayıtla çağrılır). Kod partisi I
    (V-ON-13): hedefli hücre düzeltmeleri tablette eklenir / değişir / silinir (eski alt küme kuralı
    V-5d2-18 kalktı; yapı form_oku'da denetlendi, metin kuralı `duzelt` ile masaüstüyle ortak).
    Sipariş geneli denetim ayarı değişemez (masaüstü işi). Kilitli kayıt KayitHatasi."""
    if R.kilitli(eski):
        raise KilitliHatasi(_(KILITLI))
    if _ayarlar(g.siparis_ozel) != _ayarlar(eski["siparis_ozel"]):   # sipariş geneli ayar: masaüstü işi
        raise FormHatasi(_(AYAR_HATA))
    _duzeltme_kontrol(g.siparis_ozel, eski["siparis_ozel"])
    return R.girdileri_guncelle(eski, g.sablon, g.baslik, g.kalemler, g.onek_duzelt,
                                sartnameler=list(g.secim), siparis_ozel=list(g.siparis_ozel),
                                musteri_id=g.musteri_id, musteri_ozel_ad=g.ozel_ad)


def form_uret(veri, kartlar, sayi_dili=None):
    """Kayıt → tablet formu (GET /api/itp/{id}/form). Eski `kalinlik_sinifi` kalemleri mm'ye çevrilir
    (masaüstü `_kalinlik_hucresi`); belge adı kartın güncel adıyla tazelenir (`ad_tazelendi`).
    kalinlik_oto: kalem başına sınıf 1 değeri (yer tutucu metni; sınıfsızda ""). Sayılar `sayi_dili`
    yazımıyla (verilmezse istek dili; sayi_oku ile gidiş-dönüş aynı değer), dil formda `sayi_dili`."""
    try:
        if R.kilitli(veri):          # durum alanı eksik kayıt da bozuk sayılır (500 değil)
            raise KilitliHatasi(_(KILITLI))
        return _form_uret(veri, kartlar, sayi_dili or dil.etkin())
    except (KeyError, TypeError, AttributeError):   # elle bozulmuş kayıt: 500 değil, anlamlı hata
        traceback.print_exc(file=sys.stderr)        # gerçek programlama hatası iz bırakır
        raise R.KayitHatasi(_("Kayıt bozuk; masaüstü programdan kontrol edin.")) from None


def _form_uret(veri, kartlar, sayi_dili):
    def _sayi_metni(x):
        return sayi_yaz(x, sayi_dili)

    R.musteri_baglantisi_kontrol(veri)
    b = veri["baslik"]
    kart = kartlar.get(veri.get("musteri_id"))
    belge = R.belge_adi(veri, kart) if kart is not None else b.get("musteri", "")
    kalemler, oto = [], []
    for k in veri["kalemler"]:
        kal = Kalem(**k)
        mm = otom = None
        if kal.kaplama_sinifi is not None:
            pm = boru_pm(kal.D, kal.t)
            mm = KAPL.toplam_kalinlik(kal, pm)[0]
            otom = (KAPL.din_kalinlik("n", kal.dn).deger if KAPL.kalem_standardi(kal) == KAPL.DIN_30670
                    else KAPL.min_kalinlik(kal.kaplama_sinifi, 1, pm).deger)
        katlar = KAPL.epoksi_katlari(kal)
        kalemler.append({"no": str(kal.no), "psl": kal.psl, "grade": kal.grade,
                         "D": _sayi_metni(kal.D), "t": _sayi_metni(kal.t),
                         "boy_m": _sayi_metni(kal.boy_m), "miktar_m": _sayi_metni(kal.miktar_m),
                         "amac": kal.amac, "dis_kaplama": kal.dis_kaplama,
                         "ic_kaplama": kal.ic_kaplama, "kaplama_sinifi": kal.kaplama_sinifi,
                         "kaplama_kalinligi": "" if mm is None else _sayi_metni(mm),
                         "dis_kaplama_standardi": KAPL.kalem_standardi(kal),
                         "dn": "" if kal.dn is None else str(kal.dn),
                         "kat_kalinliklari": "" if katlar is None else KAPL.kat_metni(katlar,
                                                                                      sayi_dili)})
        oto.append("" if otom is None else _sayi_metni(otom))
    return {"sablon": veri["sablon"], "baslik": {a: b.get(a, "") for a in BASLIK_ALANLARI},
            "musteri_id": veri.get("musteri_id"), "belge_adi": belge, "kalemler": kalemler,
            "onek_duzelt": veri["onek_duzelt"], "sartnameler": veri.get("sartnameler", []),
            "kararlari_temizle": False, "siparis_ozel": veri["siparis_ozel"],
            "ad_tazelendi": kart is not None and belge != b.get("musteri"), "kalinlik_oto": oto,
            "sayi_dili": sayi_dili}


# ── cevap yazma (masaüstü ve tablet ortak) ──────────────────────────
def sartname_cevabi_yaz(siparis_ozel, soru, cevap, belge_dili):
    """Çakışma / çeviri cevabını siparis_ozel'e yazar (5c-2 kuralları; masaüstü
    `ITPPage._sartname_uygula`'dan devralındı). Girdiye dokunmaz; yeni liste.
    - Çeviri, madde == [None, ""]: sipariş kararının eksik dili (hedefliyse o satırın) karara (O-1).
    - Çakışma: aynı hücrenin eski kararı atılır (BULGU-02); yedek satır kaynağı `tasinan` (O-2b).
    - Çeviri: aynı madde + sütunun cevabı varsa ona yazılır (BULGU-03), yoksa yeni girdi."""
    oz = copy.deepcopy(list(siparis_ozel))
    diger = "en" if belge_dili == "tr" else "tr"
    madde = soru.madde if isinstance(soru, CeviriSorusu) else None
    if madde == [None, ""]:
        hedef = getattr(soru, "hedef", None)
        return [dict(o, metin=dict(o["metin"], **{belge_dili: cevap}))
                if (o.get("madde") is None and o["kontrol"] == soru.kontrol
                    and o["sutun"] == soru.sutun
                    and ((o.get("satir"), o.get("sira")) == hedef if hedef
                         else "satir" not in o)) else o for o in oz]
    if madde is None:
        oz = [o for o in oz if not (o.get("madde") is None and "satir" not in o
                                    and o["kontrol"] == soru.kontrol and o["sutun"] == soru.sutun)]
    else:
        var = next((o for o in oz if o.get("madde") == madde and o["sutun"] == soru.sutun), None)
        if var is not None:
            var["metin"] = dict(var["metin"], **{belge_dili: cevap})
            return oz
    yeni = {"kontrol": soru.kontrol, "sutun": soru.sutun, "metin": {belge_dili: cevap, diger: ""},
            "kaynak": "siparis", "madde": madde}
    if madde is None and getattr(soru, "tasinan", ()):
        yeni["tasinan"] = list(soru.tasinan)
    oz.append(yeni)
    return oz


# ── soru işleyicileri ───────────────────────────────────────────────
@dataclasses.dataclass
class _Durum:
    oz: list
    onek: bool
    sayi_dili: str | None = None    # «Kendi değerim» sayılarının yazıldığı dil (formdaki)


_ADAY = re.compile(r"a(\d{1,4})")


def _aday(c, n):
    m = _ADAY.fullmatch(c.get("secim") or "") if isinstance(c.get("secim"), str) else None
    if m is None or int(m.group(1)) >= n:
        raise CevapHatasi(_("Geçersiz cevap seçeneği."))
    return int(m.group(1))


def _serbest_metin(c):
    v = c.get("serbest")
    if not isinstance(v, str) or not v.strip():
        raise CevapHatasi(_("Cevap metni boş olamaz."))
    return v.strip()


def _cakisma_kur(e, belge_dili):
    return Soru("cakisma", ("cakisma", e.kontrol, e.sutun, str(getattr(e, "hedef", None))),
                _("Şartnameler çelişiyor"), str(e),
                tuple((f"a{i}", f"{et} {kay}: {x}") for i, (et, kay, x) in enumerate(e.adaylar))
                + (("kendi", _("Kendi metnim…")),),
                {"tur": "metin", "secenek": "kendi", "etiket": _("Bu siparişte yazılacak metin:"),
                 "varsayilan": ""}, "a0", belge_dili)


def _cakisma_yaz(e, soru, c, durum, belge_dili):
    metin = (_serbest_metin(c) if c.get("secim") == "kendi"
             else e.adaylar[_aday(c, len(e.adaylar))][2])
    durum.oz = sartname_cevabi_yaz(durum.oz, e, metin, belge_dili)


def _ceviri_kur(e, belge_dili):
    return Soru("ceviri", ("ceviri", e.kontrol, e.sutun, str(e.madde), str(getattr(e, "hedef", None))),
                _("Eksik çeviri"), str(e), (),
                {"tur": "metin", "secenek": None, "etiket": _("Bu dokümanın dilindeki metin:"),
                 "varsayilan": e.diger}, None, belge_dili)


def _ceviri_yaz(e, soru, c, durum, belge_dili):
    if c.get("secim") is not None:
        raise CevapHatasi(_("Geçersiz cevap seçeneği."))
    durum.oz = sartname_cevabi_yaz(durum.oz, e, _serbest_metin(c), belge_dili)


def _mandrel_kur(e, belge_dili):
    agb = sayi(e.sinir, dil.etkin(), 4)
    return Soru("mandrel", ("mandrel",) + tuple(str(x) for x in mandrel_anahtari(e.D, e.t, e.grade)),
                _("Mandrel çapı"), str(e),
                (("anlasma", _("«Anlaşmaya bağlı» yaz")),
                 ("hesap", _("Hesaplanan değeri yaz ({agb} mm)").format(agb=agb)),
                 ("deger", _("Değeri elle gir (en çok {agb} mm)…").format(agb=agb))),
                {"tur": "tam_sayi", "secenek": "deger", "en_az": 1, "en_cok": e.sinir,
                 "etiket": _("Mandrel çapı (mm; en çok {agb}, API 5L 10.2.4.6.2):").format(agb=agb)},
                "anlasma")


def _mandrel_yaz(e, soru, c, durum, belge_dili):
    secim = c.get("secim")
    if secim in ("anlasma", "hesap"):
        deger = None
    elif secim == "deger":
        deger = c.get("serbest")
        if not (_tam_sayi(deger) and 1 <= deger <= e.sinir):
            raise CevapHatasi(_("Mandrel çapı 1 ile {agb} arasında tam sayı olmalı.").format(
                agb=sayi(e.sinir, dil.etkin(), 4)))
    else:
        raise CevapHatasi(_("Geçersiz cevap seçeneği."))
    durum.oz = mandrel_karari_yaz(durum.oz, e.D, e.t, e.grade, secim, deger)


def _numara_kur(e, belge_dili):
    return Soru("numara_oneki", ("numara_oneki",), _("Numara uyumsuzluğu"),
                _("Şablonda satır numarası bulunduğu bölüme uymuyor:\n\n") + "\n".join(e.sorunlar)
                + _("\n\nNumaralar bulundukları bölüme göre düzeltilsin mi?"),
                (("evet", _("Evet")),), None, "evet")


def _numara_yaz(e, soru, c, durum, belge_dili):
    if c.get("secim") != "evet":
        raise CevapHatasi(_("Geçersiz cevap seçeneği."))
    durum.onek = True


def _sayisal_kur(e, belge_dili):
    k = e.kalem
    etkin = dil.etkin()
    return Soru(
        "sayisal_cakisma", ("sayisal_cakisma", e.kontrol, e.kriter, str(e.no)),
        _("Sayısal değer çakışması"),
        _("«{kontrol}» / {kriter}, Kalem {no} (Ø {D} × {t} mm, {grade}): şartnameler farklı "
          "değer veriyor. Hangisi geçerli olsun?").format(
              kontrol=kontrol_adi(e.kontrol), kriter=SY.kriter_adi(e.kriter), no=e.no,
              D=SA.sayi_goster(k["D"], etkin), t=SA.sayi_goster(k["t"], etkin), grade=k["grade"])
        + " " + SY.karar_kapsami(e),          # V-5c4d-9 (karar 2026-12-09): kararın kapsamı
        tuple((f"a{i}", f"{KIYAS_ISARETI.get(a['kiyas'], '')} {a['etiket']} {a['kaynak']}: "
                        f"{a['metin']}".strip()) for i, a in enumerate(e.adaylar))
        + (("kendi", _("Kendi değerim (yalnız bu kalem için):")),),
        {"tur": "sayi_birim", "secenek": "kendi", "alanlar": list(SA.deger_alanlari(e.kriter)),
         "alan_adlari": {a: _(ad) for a, ad in SA.ALAN_ADI.items()},
         "birimler": list(KK.SAYISAL_KRITERLER[e.kriter]["birimler"])},
        f"a{e.varsayilan}", None,
        _("Standart değer örneği: {d}").format(d=SA.standart_ornegi(e.kriter, etkin)))


def _sayisal_yaz(e, soru, c, durum, belge_dili):
    if c.get("secim") != "kendi":
        durum.oz = SY.karar_yaz(durum.oz, e, _aday(c, len(e.adaylar)))
        return
    v = c.get("serbest")
    izinli = set(SA.deger_alanlari(e.kriter))
    if not (isinstance(v, dict) and set(v) <= izinli | {"birim"}
            and all(isinstance(x, str) for x in v.values())):
        raise CevapHatasi(_("Kendi değer alanları geçersiz."))
    deger = {}
    try:
        for a in sorted(izinli):
            if v.get(a, "").strip():
                deger[a] = sayi_oku(v[a], durum.sayi_dili)   # formun yazıldığı dil (yoksa istek dili)
        deger["birim"] = v.get("birim", "")
        durum.oz = SA.ozel_deger_yaz(durum.oz, e, deger)
    except SartnameHatasi as h:
        raise CevapHatasi(str(h)) from None


@dataclasses.dataclass(frozen=True)
class Isleyici:
    kur: object     # (istisna, belge_dili) -> Soru
    yaz: object     # (istisna, soru, cevap, _Durum, belge_dili) -> None; geçersiz cevapta CevapHatasi


ISLEYICILER = {
    CakismaSorusu: Isleyici(_cakisma_kur, _cakisma_yaz),
    CeviriSorusu: Isleyici(_ceviri_kur, _ceviri_yaz),
    MandrelSorusu: Isleyici(_mandrel_kur, _mandrel_yaz),
    NumaraOnekiHatasi: Isleyici(_numara_kur, _numara_yaz),
    SY.SayisalCakismaSorusu: Isleyici(_sayisal_kur, _sayisal_yaz),
}
SORU_SINIFLARI = tuple(ISLEYICILER)


def _anahtar(x):
    if not (isinstance(x, list) and x and all(isinstance(p, str) for p in x)):
        raise CevapHatasi(_("Cevap biçimi geçersiz."))
    return tuple(x)


YENIDEN_GELDI = N_("Aynı soru cevaplandıktan sonra yeniden geldi ({s}); işlem durduruldu. Bu bir "
                   "program hatasıdır, lütfen bildirin.")


def hazirla(g, ortam, cevap=None, sorulan=()):
    """Oluştur döngüsü (masaüstü `ITPPage.olustur` ile aynı sıra: olustur → mandrel / numara öneki /
    sayısal soruları → uygula → çakışma / çeviri soruları). Girdinin kopyası üzerinde çalışır.
    cevap: {"anahtar": [...], "secim"?, "serbest"?} — yalnız ŞİMDİ sorulan sorunun anahtarıyla
    uygulanır (eski cevap SoruDegisti). sorulan: istemcinin bu turda önceden cevapladığı anahtarlar;
    biri yeniden gelirse program hatası (sonsuz istek döngüsü olmaz).
    Döner: Sonuc; soru kalırsa SoruGerekli (o ana kadarki siparis_ozel ve onek_duzelt ile)."""
    beklenen = None
    if cevap is not None:
        if not (isinstance(cevap, dict) and set(cevap) <= {"anahtar", "secim", "serbest"}):
            raise CevapHatasi(_("Cevap biçimi geçersiz."))
        beklenen = _anahtar(cevap.get("anahtar"))
    if not isinstance(sorulan, (list, tuple)):
        raise CevapHatasi(_("Cevap biçimi geçersiz."))
    gorulen = {_anahtar(list(a)) if isinstance(a, (list, tuple)) else _anahtar(a) for a in sorulan}
    durum = _Durum(copy.deepcopy(list(g.siparis_ozel)), g.onek_duzelt, g.sayi_dili)
    belge_dili = sablon_modulu(g.sablon).DIL
    secim = copy.deepcopy(list(g.secim))
    ad = R.iki_ondalik_adi({"musteri_id": g.musteri_id, "baslik": {"musteri": g.baslik.musteri}},
                           ortam.musteriler)
    iki = basinc_iki_ondalik(secim, ortam.sartnameler, ad)
    while True:
        try:
            d = olustur(g.sablon, g.baslik, g.kalemler, onek_duzelt=durum.onek, firma=ortam.firma,
                        ekstruzyon=ortam.ekstruzyon, basinc_iki_ondalik=iki, mandrel_kararlari=mandrel_kararlari(durum.oz),
                        sayisal=SY.hazirla(secim, ortam.sartnameler, durum.oz))
            if secim or durum.oz:
                d = uygula(d, secim, ortam.sartnameler, durum.oz)
            break
        except SORU_SINIFLARI as e:
            isleyici = ISLEYICILER.get(type(e))
            if isleyici is None:
                raise SoruDesteklenmiyor(_("Bu soru tablette henüz sorulamıyor; kaydı masaüstünde "
                                           "açıp «Oluştur»da cevaplayın.")) from None
            soru = isleyici.kur(e, belge_dili)
            if soru.anahtar in gorulen:
                raise UygulamaHatasi(_(YENIDEN_GELDI).format(s=e)) from None
            if beklenen is None:
                raise SoruGerekli(soru, durum.oz, durum.onek) from None
            if beklenen != soru.anahtar:
                raise SoruDegisti(_("Soru değişti (form ya da kayıt değişmiş olabilir); «Oluştur»a "
                                    "yeniden basın.")) from None
            isleyici.yaz(e, soru, cevap, durum, belge_dili)
            gorulen.add(soru.anahtar)
            beklenen = None
    if beklenen is not None:
        raise SoruDegisti(_("Soru değişti (form ya da kayıt değişmiş olabilir); «Oluştur»a "
                            "yeniden basın."))
    return Sonuc(d, tuple(durum.oz), durum.onek, tuple(_uyarilar(g, d, ortam)))


OLUSTUR_GEREK = N_("Kaydetmeden önce «Oluştur»a basıp soruları cevaplayın (cevaplanmamış soru: {s}).")


def kaydet_denetimi(g, ortam):
    """V-5d2-10 (kod partisi I): Kaydet için önce Oluştur şart. İstemci Oluştur'u atlasa da (eski
    app.js) form soru sormadan oluşturulamıyorsa yazılmaz: cevaplanmamış soru OnDenetimHatasi (409),
    üretim hatası (geçersiz kalite, şablon vb.) olduğu gibi yükselir (400). Masaüstü karşılığı
    `ITPPage.kaydet` (doküman yoksa önce Oluştur)."""
    try:
        hazirla(g, ortam)
    except SoruGerekli as e:
        raise OnDenetimHatasi(_(OLUSTUR_GEREK).format(s=e.soru.baslik)) from None


def duzelt(g, ortam, hedef, sutun, metin, yok=False):
    """V-ON-13: tablette hedefli hücre düzeltmesi (masaüstü `ITPPage.hucre_duzelt` ile aynı kural:
    satir_hedefi, duzeltme_bul / duzeltme_yaz, duzeltme_sonucu). hedef: [bölüm, satır] — formun soru
    sormadan oluşturulan dokümanında (tabletin son önizlemesi). metin None: düzeltmeyi kaldır; yok:
    «Denetim yok». Saf: kayda yazmaz. Döner: yeni siparis_ozel (istemci forma koyup yeniden Oluşturur;
    kaydetme Kaydet'te). Geçersiz istek FormHatasi (400); cevaplanmamış soru OnDenetimHatasi (409)."""
    if not (isinstance(hedef, list) and len(hedef) == 2 and all(_tam_sayi(x) for x in hedef)):
        raise FormHatasi(_("Düzeltilecek satır geçersiz."))
    if not isinstance(sutun, str) or not isinstance(yok, bool) or not (
            metin is None or isinstance(metin, str)):
        raise FormHatasi(_("Düzeltme bilgisi geçersiz."))
    try:
        s = hazirla(g, ortam)
    except SoruGerekli as e:
        raise OnDenetimHatasi(_(OLUSTUR_GEREK).format(s=e.soru.baslik)) from None
    d = s.dokuman
    bi, si = hedef
    if not (0 <= bi < len(d.bolumler) and 0 <= si < len(d.bolumler[bi].satirlar)):
        raise FormHatasi(_("Düzeltilecek satır bulunamadı; «Oluştur»a yeniden basın."))
    satir = d.bolumler[bi].satirlar[si]
    if satir.uygulanmaz:                              # masaüstüyle aynı (Antigravity 5c-3 BULGU-01)
        raise FormHatasi(_("Uygulanmaz satır düzeltilemez."))
    if sutun not in duzeltme_sutunlari(d.format, d.kp_denetim_sutunlari):
        raise FormHatasi(_("Bu sütun düzeltilemez: {s}").format(s=sutun))
    oz, yer = list(s.siparis_ozel), satir_hedefi(d, bi, si)
    if metin is None and not yok:
        return duzeltme_yaz(oz, yer, sutun, d.dil, None)
    o = duzeltme_bul(oz, yer, sutun)
    mevcut = o["metin"].get(d.dil, "") if o is not None else None
    try:
        yeni = duzeltme_sonucu(sutun, metin or "", hucre_metni(satir, sutun) if mevcut is None
                               else mevcut, yok=yok, zaten_yok=mevcut == "")
    except DuzeltmeHatasi as e:
        raise FormHatasi(str(e)) from None
    return oz if yeni is None else duzeltme_yaz(oz, yer, sutun, d.dil, yeni)


def _uyarilar(g, d, ortam):
    """Engellemez (masaüstüyle aynı): kaplama kalınlığı sınıf 1 altı, pasif müşteri (D-4)."""
    out = kalinlik_uyarisi(d)
    kart = ortam.musteriler.get(g.musteri_id)
    if isinstance(kart, dict) and kart.get("durum") == "pasif":
        out.append(_("Müşteri pasif; kaydetmek için aktif bir müşteri seçin."))
    return out


def kalinlik_uyarisi(d):
    """Girilen kaplama kalınlığı standardın en düşük değerinin altındaysa uyarı metni (masaüstü
    `ITPPage.olustur` ile aynı; engellemez). Döner: [] ya da [metin]."""
    out = []
    dusuk = KAPL.kalinlik_uyarilari(d.kalemler, d.sonuclar, dil.etkin())
    if dusuk:   # Plan 7 G10: DIN (Tablo 3 n) ve epoksi kat toplamı da
        out.append(_("Girilen kaplama kalınlığı standardın en düşük değerinin altında:\n\n{d}"
                     "\n\nDoküman girilen değerle oluşturuldu.").format(d="\n".join(dusuk)))
    return out


# ── onay, yeni rev, kopya, silme (Plan 5d-3 §5) ─────────────────────
# Kurallar kayit.py'de (masaüstü de onları çağırır); burada yalnız tablet isteğinin doğrulanması ve
# hataların sınıflanması. Yazma database.itp_guncelle_yaz / itp_rev_yaz / itp_ekle_yaz / itp_sil_yaz.
_URETIM_HATALARI = (UygulamaHatasi, EslesmeHatasi, SablonHatasi, goruntu.GoruntuHatasi)


def _metin(x, alan, bos_olur=True):
    if x is None and bos_olur:
        return ""
    if not isinstance(x, str):
        raise FormHatasi(_("'{a}' alanı geçersiz türde.").format(a=alan))
    return x


def _musteri_hazir(denetim, veri, ortam):
    """Masaüstü `ITPSekme._musteri_hazir` ile aynı ön denetim; hata kaydın durumundandır (409)."""
    try:
        return denetim(veri, ortam.musteriler)
    except R.KayitHatasi as e:
        raise OnDenetimHatasi(str(e)) from None


def aktarim_farki_sorusu(kid, surum):
    """V-K-4: onaydan önce "aktarımdan sonra değişti" sorusu (masaüstüyle aynı metin). Anahtar kayıt
    ve sürümle bağlı: başka kaydın ya da eski sürümün cevabı geçmez."""
    return Soru("aktarim_farki", ("aktarim_farki", str(kid), str(surum)), _("Müşteri onayı"),
                _(R.AKTARIM_FARKI), (("evet", _("Evet")),), None, "evet")


def _aktarim_farki_cevabi(cevap, soru):
    """cevap None: yok. Biçim hatası CevapHatasi (400); başka soruya ait SoruDegisti (409)."""
    if cevap is None:
        return False
    if not (isinstance(cevap, dict) and set(cevap) <= {"anahtar", "secim"}):
        raise CevapHatasi(_("Cevap biçimi geçersiz."))
    if _anahtar(cevap.get("anahtar")) != soru.anahtar:
        raise SoruDegisti(_("Soru değişti (kayıt değişmiş olabilir); işlemi yeniden başlatın."))
    if cevap.get("secim") != "evet":
        raise CevapHatasi(_("Geçersiz cevap seçeneği."))
    return True


def onay_hazirla(veri, kid, surum, tarih, not_, kim, ortam, cevap=None):
    """Müşteri onayı (masaüstü `ITPSekme.onayla` ile aynı kurallar): yalnız taslak (KilitliHatasi);
    tarih GG.AA.YYYY; müşteri kuralı (OnDenetimHatasi); doküman son Excel aktarımından farklıysa
    `aktarim_farki` sorusu (cevapsız: SoruGerekli). Kilit görüntüsü son aktarım ya da o an üretilen
    doküman (üretilemezse OnDenetimHatasi). Saf: girdiye dokunmaz. Döner: onaylanmış kayıt."""
    tarih = _metin(tarih, "tarih", bos_olur=False)
    not_ = _metin(not_, "not")
    if R.kilitli(veri):
        raise KilitliHatasi(_("Yalnız taslak revizyon onaylanabilir."))
    soru = aktarim_farki_sorusu(kid, surum)
    evet = _aktarim_farki_cevabi(cevap, soru)
    tarih = R.onay_tarihi_kontrol(tarih)
    _musteri_hazir(R.musteri_kontrol, veri, ortam)
    if not evet and R.aktarimdan_sonra_degisti(veri, ortam.firma, ortam.sartnameler,
                                               ortam.musteriler, ortam.ekstruzyon):
        raise SoruGerekli(soru, veri["siparis_ozel"], veri["onek_duzelt"])
    try:
        return R.onayla(veri, tarih, not_, kim, ortam.firma, ortam.sartnameler, ortam.musteriler,
                        ortam.ekstruzyon)
    except _URETIM_HATALARI as e:
        raise OnDenetimHatasi(str(e)) from None


def yeni_rev_hazirla(kayitlar, veri, rev, ortam):
    """«Yeni rev» (masaüstü `ITPSekme.yeni_rev` ile aynı): müşteri hazır mı (OnDenetimHatasi), en son
    revizyon mu (KayitHatasi), rev sayısal değilse istemciden (RevGerekli), sayısalsa otomatik
    (elle verilirse FormHatasi; masaüstü de sormaz). Döner: (eski, yeni) — eski None: kilitli kaynak.
    Yazma ve kuralların taze listeyle yinelenmesi `database.itp_rev_yaz`."""
    rev = _metin(rev, "rev").strip()
    _musteri_hazir(R.musteri_adini_esitle, veri, ortam)
    if not R.en_yuksek_mi(kayitlar, veri):
        raise R.KayitHatasi(_("Yeni rev yalnız en son revizyondan açılır."))
    if R.rev_sorulur(veri) and not rev:
        raise RevGerekli(_("Rev '{rev}' sayısal değil; yeni rev'i girin.").format(rev=veri["rev"]))
    if not R.rev_sorulur(veri) and rev:
        raise FormHatasi(_("Rev sayısal; yeni rev otomatik verilir (elle girilmez)."))
    try:
        return R.yeni_rev(kayitlar, veri, rev or None, firma=ortam.firma,
                          sartname_kayitlari=ortam.sartnameler, musteriler=ortam.musteriler,
                          ekstruzyon=ortam.ekstruzyon)
    except _URETIM_HATALARI as e:
        raise OnDenetimHatasi(str(e)) from None


def kopya_hazirla(kayitlar, veri, no, ortam):
    """Kopya (masaüstü `ITPSekme.kopyala` ile aynı): müşteri hazır mı (OnDenetimHatasi), yeni no boş
    değil ve yok (KayitHatasi). Kaynak değişmez. Döner: yeni taslak."""
    no = _metin(no, "no", bos_olur=False)
    _musteri_hazir(R.musteri_adini_esitle, veri, ortam)
    return R.kopyala(kayitlar, veri, no, ortam.musteriler)


def sil_gerekcesi(veri, gerekce):
    """Silme gerekçesi yalnız kilitli revizyonda (zorunluluğu ve rol `kayit.sil_kontrol`'de, işlem
    içinde). Taslakta gönderilirse 400: sessiz yok sayma yok."""
    gerekce = _metin(gerekce, "gerekce")
    if gerekce.strip() and not R.kilitli(veri):
        raise FormHatasi(_("Taslak silinirken gerekçe gönderilmez."))
    return gerekce
