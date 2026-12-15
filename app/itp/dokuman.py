# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""ITP / Kalite Planı doküman modeli (Plan 2).

Yalnızca veri taşır; şablon + kalemlerden kurulum app/itp/olustur.py'dedir.
Kabul kriteri hücresi parçalardan oluşur (Metin / KalemTablosu / ElleGirilecek) ki
Excel katmanı (Plan 3) metin ayrıştırmadan her türü ayrı biçimlendirebilsin.
"""
import math
from dataclasses import dataclass
from app.dil import _

PSL_DEGERLERI = ("PSL 1", "PSL 2")
AMACLAR = ("doğalgaz", "su")
DIS_KAPLAMALAR = ("çıplak", "3LPE", "3LPP", "FBE")
IC_KAPLAMALAR = ("çıplak",)          # iç kaplama (TS EN 10289) Plan 7
# ISO 21809-1 Table 1: PE → A (LDPE) / B (MDPE, HDPE); PP → C. FBE (ISO 21809-2) sınıfsız.
KAPLAMA_SINIFLARI = {"3LPE": ("A", "B"), "3LPP": ("C",)}
KALINLIK_SINIFLARI = (1, 2, 3)
KAPLAMA_KALINLIGI_MAKS_MM = 250      # kullanıcı kararı AG-1: PE ve beton için 250 mm yeter; BULGU-07
KAPLAMA_KALINLIGI_MIN_MM = 0.01      # tablo 2 ondalık gösterir; altı "0 mm" görünürdü (BULGU-13)
# Plan 7 / kod partisi G (V-5c4d-1 = V-P7-1): sipariş kaleminde ayrı "Kaplama standardı" alanı;
# kaplama verisi siparişte yazılan standarttan çekilir. Dış kaplama başına seçilebilenler, ilki
# varsayılan (yeni kalemde ve şema 12 göçünde yazılır). None = alanı olmayan eski kayıt / görüntü:
# varsayılanla aynı. DIN 30670-1 Tabelle 1 Umhüllungsart N/S; Tabelle 3 kalınlığı DN'e göre.
ISO_21809_1 = "ISO 21809-1"
ISO_21809_2 = "ISO 21809-2"
DIN_30670 = "DIN 30670-1"
DIS_KAPLAMA_STANDARTLARI = {"3LPE": (ISO_21809_1, DIN_30670), "3LPP": (ISO_21809_1,),
                            "FBE": (ISO_21809_2,)}
DIN_SINIFLARI = ("N", "S")
# 2026-12-15: formdaki «Üretim standardı» seçimi. Şimdilik tek veri (app/itp/veri/api5l_47.py); seçim
# kayda yazılmaz. Yeni üretim standardı verisi gelince buraya eklenir, kayıt alanı + göç o zaman.
URETIM_STANDARTLARI = ("API 5L",)
URETIM_ETIKETI = {"API 5L": "API 5L (47. baskı)"}   # ekranda _() ile
EPOKSI_KAPLAMALAR = ("FBE",)                          # AG-1: µm + kat kat (V-P7-11)
KAT_SAYISI_MAKS = 5                                   # arayüz sınırı, standart değeri değil (V-P7-13)
KAT_KALINLIGI_MAKS_UM = 2000                          # arayüz sınırı (V-P7-13)
KAT_KALINLIGI_MIN_UM = 1                              # arayüz sınırı (V-P7-28 kararı 2026-12-02: 1 µm)
DN_MAKS = 4000                                        # arayüz sınırı (V-P7-2)
# V-P7-6 (karar 2026-12-02): firma ekstrüzyon yöntemi (ayar); sarma = side extrusion / Wickel,
# hortum = annular / crosshead / Schlauch. KP / ITP'de yalnız seçili yöntemin soyulma satırı.
EKSTRUZYON_YONTEMLERI = ("sarma", "hortum")
EKSTRUZYON_VARSAYILAN = "sarma"


@dataclass(frozen=True)
class Baslik:
    dokuman_no: str
    rev: str
    idc: str
    tarih: str
    musteri: str
    proje: str
    siparis_no: str
    hazirlayan: str
    inceleyen: str
    onaylayan: str


@dataclass(frozen=True)
class Kalem:
    no: int
    psl: str            # "PSL 1" | "PSL 2"
    grade: str          # "X52M"
    D: float            # dış çap, mm
    t: float            # et kalınlığı, mm
    boy_m: float        # boru boyu, m
    miktar_m: float     # sipariş miktarı, m
    amac: str           # "doğalgaz" | "su"
    dis_kaplama: str = "çıplak"
    ic_kaplama: str = "çıplak"
    kaplama_sinifi: str | None = None     # ISO 21809-1 A/B/C
    kalinlik_sinifi: int | None = None    # ISO 21809-1 Table 2: 1/2/3 (eski kayıtlar)
    kaplama_kalinligi: float | None = None   # min toplam kalınlık, mm (2026-11-11'den beri)
    dis_kaplama_standardi: str | None = None  # DIS_KAPLAMA_STANDARTLARI; None = eski kayıt (varsayılan)
    dn: int | None = None                     # DIN 30670-1 Tabelle 3 Nennweite (yalnız DIN kaleminde)
    kat_kalinliklari_um: tuple | None = None  # epoksi (FBE) kat başına en az kalınlık, µm (AG-1)

    def __post_init__(self):
        if self.psl not in PSL_DEGERLERI:
            raise ValueError(_("Kalem {no}: psl '{psl}' desteklenmiyor {PSL_DEGERLERI}").format(no=self.no, psl=self.psl, PSL_DEGERLERI=PSL_DEGERLERI))
        if self.amac not in AMACLAR:
            raise ValueError(_("Kalem {no}: amaç '{amac}' desteklenmiyor {AMACLAR}").format(no=self.no, amac=self.amac, AMACLAR=AMACLAR))
        # etiketler GUI hata mesajlarıyla aynı (itp_page._sayi: "D", "t", "boy", "miktar")
        for alan, etiket in (("D", "D"), ("t", "t"), ("boy_m", "boy"), ("miktar_m", "miktar")):
            if not getattr(self, alan) > 0:
                raise ValueError(_("Kalem {no}: {etiket} pozitif olmalı ({d})").format(no=self.no, etiket=etiket, d=getattr(self, alan)))
        if self.dis_kaplama not in DIS_KAPLAMALAR:
            raise ValueError(_("Kalem {no}: dış kaplama '{dis_kaplama}' desteklenmiyor {DIS_KAPLAMALAR}").format(no=self.no, dis_kaplama=self.dis_kaplama, DIS_KAPLAMALAR=DIS_KAPLAMALAR))
        if self.ic_kaplama not in IC_KAPLAMALAR:
            raise ValueError(_("Kalem {no}: iç kaplama '{ic_kaplama}' desteklenmiyor {IC_KAPLAMALAR}").format(no=self.no, ic_kaplama=self.ic_kaplama, IC_KAPLAMALAR=IC_KAPLAMALAR))
        katlar = self.kat_kalinliklari_um
        if isinstance(katlar, list):       # JSON kaydından list gelir; frozen + hash için tuple
            katlar = tuple(katlar)
            object.__setattr__(self, "kat_kalinliklari_um", katlar)
        s = self.dis_kaplama_standardi
        if s is not None and s not in DIS_KAPLAMA_STANDARTLARI.get(self.dis_kaplama, ()):
            raise ValueError(_("Kalem {no}: {dis_kaplama} için kaplama standardı '{s}' desteklenmiyor").format(no=self.no, dis_kaplama=self.dis_kaplama, s=s))
        if katlar is not None:
            if self.dis_kaplama not in EPOKSI_KAPLAMALAR:
                raise ValueError(_("Kalem {no}: kat kalınlıkları (µm) yalnız {EPOKSI_KAPLAMALAR} kaleminde verilir").format(no=self.no, EPOKSI_KAPLAMALAR=", ".join(EPOKSI_KAPLAMALAR)))
            if not isinstance(katlar, tuple):
                raise ValueError(_("Kalem {no}: kat kalınlıkları (µm) liste olarak verilmeli ({k})").format(no=self.no, k=katlar))
            if not 1 <= len(katlar) <= KAT_SAYISI_MAKS:
                raise ValueError(_("Kalem {no}: kat sayısı 1 ile {maks} arasında olmalı ({k})").format(no=self.no, maks=KAT_SAYISI_MAKS, k=katlar))
            for k in katlar:
                if (isinstance(k, bool) or not isinstance(k, (int, float)) or not math.isfinite(k)
                        or not KAT_KALINLIGI_MIN_UM <= k <= KAT_KALINLIGI_MAKS_UM):
                    raise ValueError(_("Kalem {no}: kat kalınlığı en az {min}, en çok {maks} µm sayı olmalı ({k})").format(no=self.no, min=KAT_KALINLIGI_MIN_UM, maks=KAT_KALINLIGI_MAKS_UM, k=k))
        siniflar = KAPLAMA_SINIFLARI.get(self.dis_kaplama)
        if s == DIN_30670:
            # Tabelle 3 sınıfı (n / v / özel) mm olarak girilir; eski kalınlık sınıfı alanı yok
            siniflar = DIN_SINIFLARI
            if self.kaplama_kalinligi is None:
                raise ValueError(_("Kalem {no}: {s} kaleminde kaplama kalınlığı (mm) zorunlu").format(no=self.no, s=s))
            dn = self.dn
            if isinstance(dn, bool) or not isinstance(dn, int) or not 1 <= dn <= DN_MAKS:
                raise ValueError(_("Kalem {no}: DN 1 ile {maks} arasında tam sayı olmalı ({dn})").format(no=self.no, maks=DN_MAKS, dn=dn))
        elif self.dn is not None:
            raise ValueError(_("Kalem {no}: DN yalnız {s} kaleminde verilir").format(no=self.no, s=DIN_30670))
        if siniflar is None:
            if (self.kaplama_sinifi is not None or self.kalinlik_sinifi is not None
                    or self.kaplama_kalinligi is not None):
                raise ValueError(_("Kalem {no}: {dis_kaplama} için kaplama/kalınlık sınıfı verilmez").format(no=self.no, dis_kaplama=self.dis_kaplama))
            return
        if self.kaplama_sinifi not in siniflar:
            raise ValueError(_("Kalem {no}: {dis_kaplama} için kaplama sınıfı {siniflar} olmalı").format(no=self.no, dis_kaplama=self.dis_kaplama, siniflar=siniflar))
        if self.kaplama_kalinligi is not None:
            if self.kalinlik_sinifi is not None:
                raise ValueError(_("Kalem {no}: kaplama kalınlığı (mm) ile kalınlık sınıfı ikisi birden verilmez").format(no=self.no))
            k = self.kaplama_kalinligi
            if isinstance(k, bool) or not isinstance(k, (int, float)) or not (k > 0 and math.isfinite(k)):
                raise ValueError(_("Kalem {no}: kaplama kalınlığı pozitif sayı olmalı ({k})").format(no=self.no, k=k))
            if k < KAPLAMA_KALINLIGI_MIN_MM:
                raise ValueError(_("Kalem {no}: kaplama kalınlığı en az {min} mm olmalı ({k})").format(no=self.no, min=KAPLAMA_KALINLIGI_MIN_MM, k=k))
            if k > KAPLAMA_KALINLIGI_MAKS_MM:
                raise ValueError(_("Kalem {no}: kaplama kalınlığı en çok {maks} mm olabilir ({k})").format(no=self.no, maks=KAPLAMA_KALINLIGI_MAKS_MM, k=k))
        elif self.kalinlik_sinifi not in KALINLIK_SINIFLARI:
            raise ValueError(_("Kalem {no}: kalınlık sınıfı {KALINLIK_SINIFLARI} olmalı").format(no=self.no, KALINLIK_SINIFLARI=KALINLIK_SINIFLARI))


@dataclass(frozen=True)
class Sartname:
    no: int
    metin: str


@dataclass(frozen=True)
class Metin:
    metin: str


@dataclass(frozen=True)
class KalemTablosu:
    basliklar: tuple
    satirlar: tuple


@dataclass(frozen=True)
class ElleGirilecek:
    etiket: str


@dataclass(frozen=True)
class Denetim:
    firma: str
    ucuncu_taraf: str = ""
    musteri: str = ""


@dataclass(frozen=True)
class Iz:
    """Bir şartname maddesinin (ya da sipariş kararının) satıra etkisi (Plan 5c-1); önizlemede
    gösterilir, Excel'e yansımaz."""
    sartname: str        # "Ş.4" / "Spec. 7"; sipariş kararında ""
    kaynak: str          # şartname madde no
    sutun: str           # kabul / frekans / ...; satır düzeyindeki etkide ""
    etki: str            # ek / yerine / metin / uygulanmaz / yeni_satir / siparis / sayisal
    standart: str = ""   # yerine geçilen standart metin (sayısalda standart değerin metni)
    kiyas: str = ""      # sayısal kıyas (kriter_katalog.KIYASLAR; Plan 5c-4); eski görüntülerde yok


@dataclass(frozen=True)
class Not:
    """Dokümana uygulanamayan madde ya da bilgi (Plan 5c-1): karsiligi_yok / yeni_rev_var / ezildi."""
    tur: str
    metin: str


@dataclass(frozen=True)
class Satir:
    no: str
    aktivite: str
    spec: str
    sorumlu: str
    karakteristik: str
    frekans: str
    kayit: str
    denetim: Denetim
    kabul: tuple
    kontrol: str = ""        # ortak kontrol anahtarı (Plan 5c-1; olustur yazar)
    uygulanmaz: str = ""     # doluysa şartname gerekçesi; Excel'de satır yer almaz (K9)
    izler: tuple = ()        # Iz kayıtları


@dataclass(frozen=True)
class Bolum:
    no: str
    baslik: str
    satirlar: tuple


@dataclass(frozen=True)
class Dokuman:
    format: str          # "ITP" | "KP"
    dil: str             # "en" | "tr"
    sablon: str
    baslik: Baslik
    kalemler: tuple
    sonuclar: tuple      # Plan 1 BoruSonucu, kalemlerle aynı sıra
    sartnameler: tuple
    bolumler: tuple
    firma: str | None = None   # belgeyi üreten firma adı (2026-11-02); eski görüntülerde yok
    notlar: tuple = ()         # Not kayıtları (Plan 5c-1)
    kp_denetim_sutunlari: bool = False   # KP: 3rd Party + müşteri denetimi sütunları basılır (V-3P-6)
    # V-P7-6: belgeyi etkileyen ekstrüzyon yöntemi; yalnız DIN 30670-1 kalemi varsa (soyulma
    # satırı yönteme göre); diğer belgelerde ve eski görüntülerde None
    ekstruzyon: str | None = None

    def elle_girilecekler(self):
        """Dokümandaki ELLE GİRİLECEK etiketleri; tekrarsız, ilk görünme sırasıyla
        (Plan 2b'nin doldurulacak ayrı alanlar listesi)."""
        return tuple(dict.fromkeys(p.etiket for b in self.bolumler for s in b.satirlar
                                   for p in s.kabul if isinstance(p, ElleGirilecek)))
