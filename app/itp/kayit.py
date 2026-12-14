# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""ITP/KP sipariş kaydı kuralları (Plan 5a). Qt'siz: masaüstü ve (5d) tablet aynı kodu kullanır.

Kayıt (veritabanı `itp` bölümü, JSON): no, rev, rev_sira, durum, baslik, sablon, kalemler,
onek_duzelt, siparis_ozel (5c), son_aktarim, goruntu, onay; isteğe bağlı sartnameler (5c-1:
[{"id": şartname kayıt id, "gruplar": [grup id]}], eksik = []) ve musteri_id (2026-11-17: müşteri
kartı kayıt id'si; eksik = eski kayıt) ve musteri_ozel_ad (V-M-31, 2026-11-20: kullanıcının AÇIKÇA
girdiği, kart adından farklı belge adı, ör. "KURUM_B / ABC İNŞAAT"; eksik = özel değil, belge adı kartı
izler). baslik.musteri = BELGEDEKİ ad: taslakta özel ad varsa o, yoksa kartın adı; kilitlide donmuştur.
- siparis_ozel (5c-1): {"kontrol", "sutun", "metin": {tr, en}, "kaynak": "siparis", "madde"}; madde
  None = hücre kararı (çakışma cevabı), [şartname id, madde id] = o maddenin çeviri cevabı.
  V-K-2b mandrel cevabı: {"kontrol": "kilavuzlu_bukme", "sutun": "mandrel", "kaynak": "siparis",
  "madde": None, "kalem": {"D", "t", "grade"}, "karar": "anlasma"|"hesap"|"deger", "deger": int|None}
  (metin yok; uygula'ya girmez, olustur'a karar.mandrel_kararlari ile iner).
- Durum: taslak → onayli (müşteri onayı) | revize ("Yeni rev"). Kaydetmek ve Excel'e aktarmak
  kilitlemez (K12). Kilitli kayıt düzenlenmez; Excel'i `goruntu`'dan üretilir.
- Kilitlenen görüntü = son Excel aktarımı (müşteriye giden); hiç aktarılmamışsa o an üretilir.
- rev_sira: aynı doküman no içinde revizyon sırası (rev metni "A"/"01" olabilir; sıra sayısal).
"""
import collections.abc
import dataclasses
from datetime import date, datetime

from app import kimlik
from app.musteri import buyuk_harfle_baslat, kati_anahtar
from app.itp import denetim_kodu as DK, goruntu, kaplama as KAPL, sayisal
from app.itp.aralik import EslesmeHatasi
from app.itp.dokuman import Baslik, Dokuman, Kalem
from app.itp.karar import (MANDREL_SUTUN, SAYISAL_SUTUN, basinc_iki_ondalik,
                           mandrel_girdisi_gecerli, mandrel_kararlari, sayisal_kalem_gecerli)
from app.itp.kontrol import KONTROLLER
from app.itp.kriter_katalog import kriterleri
from app.itp.siparis_secim import DUZELTME_SUTUNLARI
from app.itp.sartname import SartnameHatasi, sayisal_deger_dogrula, yabanci_mesaji, yabanci_secim
from app.itp.olustur import olustur
from app.itp.uygula import CakismaSorusu, CeviriSorusu, UygulamaHatasi, uygula
from app.itp.yer_tutucu import MandrelSorusu, SablonHatasi
from app.search_utils import tr_fold
from app.dil import N_, _

TASLAK, ONAYLI, REVIZE = "taslak", "onayli", "revize"
KILITLI = (ONAYLI, REVIZE)
ALANLAR = ("no", "rev", "rev_sira", "durum", "baslik", "sablon", "kalemler", "onek_duzelt",
           "siparis_ozel", "son_aktarim", "goruntu", "onay")


class KayitHatasi(Exception):
    """Kural ihlali; mesaj kullanıcıya gösterilir."""


class YetkiYok(KayitHatasi):
    """Rol bu işleme yetmiyor (ör. kilitli revizyonu Yönetici dışında silmek). Masaüstünde diğer
    kural hataları gibi mesaj; tablet sunucusu 403 verir (Plan 5d-3)."""


OZEL_AD = "musteri_ozel_ad"
_KORU = object()


def kayit_kur(sablon, baslik, kalemler, onek_duzelt=False, sartnameler=None, siparis_ozel=None,
              musteri_id=None, musteri_ozel_ad=None):
    kayit = {"no": baslik.dokuman_no.strip(), "rev": baslik.rev.strip(), "rev_sira": 0,
            "durum": TASLAK, "baslik": dataclasses.asdict(baslik), "sablon": sablon,
            "kalemler": [dataclasses.asdict(k) for k in kalemler],
            "onek_duzelt": bool(onek_duzelt), "siparis_ozel": list(siparis_ozel or []),
            "sartnameler": list(sartnameler or []),
            "son_aktarim": None,
            "goruntu": None, "onay": None}
    if musteri_id is not None:   # isteğe bağlı üst alan: eski kayıtlarda yok
        kayit["musteri_id"] = musteri_id
    if musteri_ozel_ad:          # V-M-31: yalnız kullanıcı kart adından farklı ad girdiyse
        kayit[OZEL_AD] = musteri_ozel_ad
    return kayit


def kilitli(veri):
    return veri["durum"] in KILITLI


def girdileri_guncelle(veri, sablon, baslik, kalemler, onek_duzelt, sartnameler=None,
                       siparis_ozel=None, musteri_id=None, musteri_ozel_ad=_KORU):
    """sartnameler / siparis_ozel / musteri_id None: kayıttaki korunur (5c-2 ekranı verir).
    musteri_ozel_ad verilmezse kayıttaki korunur; None / "" verilirse kalkar (belge adı kartı izler)."""
    if kilitli(veri):
        raise KayitHatasi(_("Kayıt kilitli; düzenlenemez. Değişiklik için yeni rev açın."))
    yeni = kayit_kur(sablon, baslik, kalemler, onek_duzelt,
                     musteri_id=veri.get("musteri_id") if musteri_id is None else musteri_id,
                     musteri_ozel_ad=(veri.get(OZEL_AD) if musteri_ozel_ad is _KORU
                                      else musteri_ozel_ad))
    for alan in ("rev_sira", "son_aktarim"):
        yeni[alan] = veri[alan]
    yeni["siparis_ozel"] = veri["siparis_ozel"] if siparis_ozel is None else list(siparis_ozel)
    yeni["sartnameler"] = (veri.get("sartnameler", []) if sartnameler is None
                           else list(sartnameler))
    return yeni


def girdiler(veri):
    return (veri["sablon"], Baslik(**veri["baslik"]),
            tuple(Kalem(**k) for k in veri["kalemler"]), veri["onek_duzelt"])


def tutarlilik_kontrol(veri):
    """Veritabanına yazılan her ITP kaydı için (denetim BULGU-01): kilit yalnız onay / yeni rev
    akışından gelir; görüntüsüz kilitli kayıt açılınca çökerdi."""
    if not isinstance(veri, dict):
        raise KayitHatasi(_("Kayıt biçimi geçersiz."))
    eksik = [a for a in ALANLAR if a not in veri]
    if eksik:
        raise KayitHatasi(_("Kayıtta eksik alan: {d}").format(d=', '.join(eksik)))
    durum = veri["durum"]
    if durum not in (TASLAK,) + KILITLI:
        raise KayitHatasi(_("Bilinmeyen kayıt durumu: {durum!r}").format(durum=durum))
    if durum in KILITLI and not veri.get("goruntu"):
        raise KayitHatasi(_("Kilitli revizyonun anlık görüntüsü yok; kilit yalnız müşteri onayı "
                          "ya da «Yeni rev» ile konur."))
    if durum == ONAYLI and not veri.get("onay"):
        raise KayitHatasi(_("Onaylı revizyonda onay bilgisi yok."))
    _secim_kontrol(veri.get("sartnameler", []))
    _siparis_ozel_kontrol(veri["siparis_ozel"])
    kid = veri.get("musteri_id")
    if kid is not None and not _tam_sayi(kid):
        raise KayitHatasi(_("Müşteri kimliği tam sayı olmalı."))
    if OZEL_AD in veri:
        ozel = veri[OZEL_AD]
        if not (isinstance(ozel, str) and ozel.strip()):
            raise KayitHatasi(_("Belgedeki müşteri adı (özel ad) boş olmayan bir metin olmalı."))
        if kid is None:
            raise KayitHatasi(_("Belgedeki özel müşteri adı yalnız müşteri bağlantısıyla birlikte "
                                "saklanır."))


def belge_adi_ayir(girilen, kart_adi):
    """V-M-31: kullanıcının "Belgede müşteri adı ne yazsın?" cevabı. Boşluklar sadeleşir, her kelime
    büyük harfle başlar (`musteri.buyuk_harfle_baslat`, 2026-11-22); boş olamaz. Döner: (belge adı,
    özel ad | None): kart adından yalnız GERÇEK büyük/küçük harf çiftiyle (I↔ı, İ↔i; V-M-32
    2026-11-22 KATI karar, `musteri.kati_anahtar`) ya da hiç ayrılmıyorsa özel değildir (None; belge
    adı kartı izler, belgeye KART ADI yazılır). I/İ farkı ("DİŞ" / "DIŞ") özel ad sayılır."""
    if not isinstance(girilen, str):
        raise KayitHatasi(_("Belgedeki müşteri adı metin olmalı."))
    ad = buyuk_harfle_baslat(girilen)    # 2026-11-22: her kelime büyük harfle başlar
    if not ad:
        raise KayitHatasi(_("Belgedeki müşteri adı boş olamaz."))
    if kati_anahtar(ad) == kati_anahtar(kart_adi):
        return kart_adi, None
    return ad, ad


def belge_adi(veri, kart):
    """Taslakta belgeye yazılacak ad: özel ad varsa o, yoksa kartın (güncel) adı."""
    return veri.get(OZEL_AD) or kart["ad"]


def _kart_bul(veri, musteriler):
    kid = veri.get("musteri_id")
    if kid is None:
        raise KayitHatasi(_("Müşteri seçilmedi. Önce müşteri listesine ekleyin, sonra seçin."))
    if not isinstance(kid, collections.abc.Hashable):
        raise KayitHatasi(_("Kayıt bozuk: müşteri bağlantısı okunamıyor."))
    kart = musteriler.get(kid)
    if kart is None:
        raise KayitHatasi(_("Seçilen müşteri listede yok (silinmiş olabilir); müşteriyi yeniden seçin."))
    return kart


def _aktif_kart(veri, musteriler):
    """Karta bağlı, aktif olmalı (V-M-5: müşterisiz kayıt; V-M-9: pasif müşteri)."""
    kart = _kart_bul(veri, musteriler)
    if kart.get("durum") == "pasif":
        raise KayitHatasi(_("Müşteri '{ad}' pasif; önce müşteri listesinden etkinleştirin.").format(
            ad=kart["ad"]))
    return kart


def musteri_adini_esitle(veri, musteriler):
    """Kilitli kayıttan türeyen taslak (kopya, yeni rev) kartın GÜNCEL adını alır (Y-1): kilitli
    kayıtta ad kopyası donmuştur, kart adı sonradan düzeltilmiş / kart birleştirilmiş olabilir.
    Müşterisiz kayıt, kartı olmayan bağlantı ve pasif müşteri için anlaşılır KayitHatasi
    (V-M-5, V-M-9: bu kayıttan kopya / yeni rev açılamaz)."""
    kart = _aktif_kart(veri, musteriler)
    return dict(veri, baslik=dict(veri["baslik"], musteri=belge_adi(veri, kart)))   # V-M-31


def musteri_baglantisi_kontrol(veri):
    """Kayıt açılırken (C, 2026-11-20): müşteri bağlantısı sözlükte aranabilir mi? Hashlenemeyen
    `musteri_id` (elle bozulmuş kayıt) aramada TypeError verirdi; anlaşılır KayitHatasi."""
    if not isinstance(veri.get("musteri_id"), collections.abc.Hashable):
        raise KayitHatasi(_("Kayıt bozuk: müşteri bağlantısı okunamıyor."))


def musteri_gorunen(veri, musteriler):
    """V-M-14 (2026-11-20): ekranda (ITP listesi, kayıt ekranı, tablet) görünen müşteri adı =
    müşteri kartının GÜNCEL adı (`musteri_id` → kart). Döner: (ad, belgede) ; belgede = kayıttaki ad
    kopyası güncel addan FARKLIysa o kopya (kilitli belgede ad birleştirme / ad düzeltmesinden sonra
    eski kalır; S4), değilse None. Kart yoksa (müşterisiz kayıt, silinmiş kart) kayıttaki ad gösterilir.
    Kayıta, belgeye ya da görüntüye DOKUNMAZ. musteriler: id → kart (yalnız "ad" okunur)."""
    eski = veri["baslik"].get("musteri", "")
    kart = musteriler.get(veri.get("musteri_id"))
    if not isinstance(kart, dict) or not isinstance(kart.get("ad"), str) or kart["ad"] == eski:
        return eski, None
    return kart["ad"], eski


def musteri_metni(veri, musteriler):
    """`musteri_gorunen` tek metin olarak: "<kart adı> (belgede: <belge adı>)" ya da yalnız ad
    (V-M-14, V-M-31: taslakta özel belge adı da). V-M-28: belgedeki ad boşsa (müşterisiz onaylanıp
    O-2 ile sonradan bağlanan kayıt) "<kart adı> (belgede müşteri adı boş)". V-M-40 (2026-11-20):
    bağlarken sorulan sonraki revizyon adı (`musteri_ozel_ad`) varsa, yalnız belgede ad boşken,
    "<kart adı> (belgede müşteri adı boş; sonraki rev: <ad>)". Yalnız masaüstü metnidir; tablet
    (`musteri_gorunen`) bu belge dışı bilgiyi taşımaz."""
    ad, belgede = musteri_gorunen(veri, musteriler)
    if belgede is None:
        return ad
    if not (isinstance(belgede, str) and belgede.strip()):
        sonraki = veri.get(OZEL_AD)
        if isinstance(sonraki, str) and sonraki.strip():
            return _("{ad} (belgede müşteri adı boş; sonraki rev: {sonraki})").format(
                ad=ad, sonraki=sonraki)
        return _("{ad} (belgede müşteri adı boş)").format(ad=ad)
    return _("{ad} (belgede: {eski})").format(ad=ad, eski=belgede)


def _kart_ara(veri, musteriler):
    """Kart sözlüğünde güvenli arama: hashlenemeyen (bozuk) id ya da adı metin olmayan kart → None."""
    kid = veri.get("musteri_id")
    if musteriler is None or not isinstance(kid, collections.abc.Hashable):
        return None
    kart = musteriler.get(kid)
    return kart if isinstance(kart, dict) and isinstance(kart.get("ad"), str) else None


def iki_ondalik_adi(veri, musteriler):
    """V-K-1 / S1 KURUM_AŞ kuralının baktığı müşteri adı (V-M-31, 2026-11-20): belge adı serbestleşti
    ("KURUM_B / …"), bu yüzden müşterinin kimliği olan KART adı; kart bulunamazsa (müşterisiz eski kayıt,
    kart listesi verilmemiş, bozuk bağlantı) belgedeki ad (eski davranış). Özel ad yokken ikisi aynıdır."""
    kart = _kart_ara(veri, musteriler)
    return kart["ad"] if kart is not None else veri["baslik"].get("musteri", "")


def _belgede_ad_bos(veri):
    ad = veri["baslik"].get("musteri", "") if isinstance(veri.get("baslik"), dict) else ""
    return not (isinstance(ad, str) and ad.strip())


def musteri_baglanabilir(veri):
    """«Müşteri bağla…» bu kayda uygulanabilir mi: kilitli ve ya bağlantısız (O-2) ya da belgede
    müşteri adı boş (O-2 ile bağlanmış; O-2b yeniden bağlama)."""
    return kilitli(veri) and (veri.get("musteri_id") is None or _belgede_ad_bos(veri))


def musteri_bagla(veri, kart_id, musteriler, belge_adi, gerekce):
    """O-2 (2026-11-20): müşteri listesinden önce onaylanmış, müşterisiz KİLİTLİ kayda yalnız
    `musteri_id` eklenir; belge (baslik, goruntu, onay, son_aktarim) değişmez. O-2b: belgede müşteri
    adı BOŞ olan (O-2 ile bağlanmış) kilitli kaydın bağlantısı başka aktif karta taşınabilir; belgede
    adı DOLU kilitli kayıtta yeniden bağlama yok (yanlış kart mükerrerse birleştirme). V-M-28:
    `belge_adi` sonraki revizyon / kopyada belgeye yazılacak ad; kart adından farklıysa
    `musteri_ozel_ad` olarak (belge DIŞI alan) saklanır, aynıysa alan kalkar (kartı izler). V-M-29:
    gerekçe zorunlu (güvenlik olay kaydına yazılır). Hedef kart listede ve aktif olmalı. Yetki (yalnız
    Yönetici) ve yazma `Database.itp_musteri_bagla`'dadır. Döner: yeni kayıt (girdi değişmez)."""
    if not kilitli(veri):
        raise KayitHatasi(_("Müşteri bağlama yalnız onaylı / revize (kilitli) kayıt içindir; "
                            "taslakta müşteriyi kayıt ekranından seçin."))
    eski = veri.get("musteri_id")
    if eski is not None and not _belgede_ad_bos(veri):
        raise KayitHatasi(_("Belgede müşteri adı dolu olan kilitli kaydın müşteri bağlantısı "
                            "değiştirilemez (müşteriye giden belge bu adı taşır). Kart gerçekten "
                            "mükerrerse Müşteriler penceresindeki «Birleştir…» ile birleştirin."))
    if eski is not None and eski == kart_id:
        raise KayitHatasi(_("Kayıt zaten bu müşteri kartına bağlı."))
    if not (isinstance(gerekce, str) and gerekce.strip()):
        raise KayitHatasi(_("Müşteri bağlarken gerekçe zorunludur."))
    yeni = dict(veri, musteri_id=kart_id)
    kart = _aktif_kart(yeni, musteriler)
    ozel = belge_adi_ayir(belge_adi, kart["ad"])[1]
    yeni.pop(OZEL_AD, None)
    if ozel:
        yeni[OZEL_AD] = ozel
    return yeni


def musteri_kontrol(veri, musteriler):
    """Müşteri kuralı (2026-11-17; V-M-5 ve V-M-9: 2026-11-20): taslak kaydedilirken, ONAYLANIRKEN,
    yeni eklenen / türetilen kayıtta. musteriler: kart id → kart kaydı. Müşterisiz (eski) kayıt
    açılır / okunur ama bu denetimi geçemez; pasif müşterinin kaydı da geçemez (eski "zaten ona
    bağlıysa kabul" istisnası kalktı)."""
    kart = _aktif_kart(veri, musteriler)
    ozel = veri.get(OZEL_AD)
    if ozel and veri["baslik"].get("musteri") != ozel:
        raise KayitHatasi(_("Kayıttaki müşteri adı belgedeki özel müşteri adıyla uyuşmuyor ({ad}); "
                            "müşteriyi yeniden seçin.").format(ad=ozel))
    if not ozel and veri["baslik"].get("musteri") != kart["ad"]:
        raise KayitHatasi(_("Kayıttaki müşteri adı kartın adıyla uyuşmuyor ({ad}); müşteriyi "
                            "yeniden seçin.").format(ad=kart["ad"]))


def sartname_musteri_kontrol(veri, sartname_kayitlari):
    """Kullanıcı kararı 2026-12-07 (V-5c4c-10 / V-5d2-23): siparişte yalnız siparişin müşterisinin
    şartnameleri seçili olabilir; başka müşterinin ya da müşterisiz şartnamesi seçiliyse kayıt
    yazılmaz (adları mesajda). sartname_kayitlari: id → kayıt. Taslak yazmalarında (kaydet, aktarım,
    onay, yeni / kopya kayıt) veritabanı katmanı çağırır; kilitli kayıt ve yeni rev denetlenmez."""
    adlar = yabanci_secim(veri.get("sartnameler", []), sartname_kayitlari, veri.get("musteri_id"))
    if adlar:
        raise KayitHatasi(yabanci_mesaji(adlar))


OZEL_SUTUNLAR = ("karakteristik", "kabul", "frekans", "sorumlu", "kayit", "denetim")
CEVIRI_SUTUNLARI = OZEL_SUTUNLAR + ("aktivite", "gerekce", "yeni_bolum")


def _tam_sayi(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _secim_kontrol(sec):
    """5c-1: [{"id": şartname kayıt id, "gruplar": [grup id]}]."""
    if not (isinstance(sec, list) and all(
            isinstance(s, dict) and _tam_sayi(s.get("id")) and isinstance(s.get("gruplar"), list)
            and all(isinstance(g, str) for g in s["gruplar"]) for s in sec)):
        raise KayitHatasi(_("Şartname seçimi biçimi geçersiz."))


_SAYISAL_KARAR_ANAHTARLARI = {"kontrol", "sutun", "kriter", "kalem", "deger", "kaynak", "madde"}


def _sayisal_karar_gecerli(o):
    """5c-4 §2.4 (karar.SAYISAL_SUTUN): değer ya kendi sayısı ya da seçilen şartname maddesi."""
    d = o.get("deger")
    # V-5c4d-6: en uçlar birleşimi kararı `birlesim: True` taşır (motor ⚠ not yazar)
    birlesim = (set(o) == _SAYISAL_KARAR_ANAHTARLARI | {"birlesim"} and o["birlesim"] is True
                and isinstance(d, dict) and "madde" not in d)
    if not ((set(o) == _SAYISAL_KARAR_ANAHTARLARI or birlesim) and o.get("kaynak") == "siparis"
            and o.get("madde") is None and isinstance(o.get("kontrol"), str)
            and isinstance(o.get("kriter"), str)
            and sayisal_kalem_gecerli(o.get("kalem")) and isinstance(d, dict)):
        return False
    if "madde" in d:
        m = d["madde"]
        return (set(d) == {"madde"} and isinstance(m, list) and len(m) == 2 and _tam_sayi(m[0])
                and isinstance(m[1], str) and bool(m[1])
                and o.get("kriter") in kriterleri(o.get("kontrol")))
    try:
        sayisal_deger_dogrula(o.get("kontrol"), o.get("kriter"), d)
    except SartnameHatasi:
        return False
    return o.get("kriter") in kriterleri(o.get("kontrol"))


def _siparis_ozel_kontrol(oz):
    """5c-1: hücre kararı ("madde": None; sütun OZEL_SUTUNLAR) ya da çeviri cevabı
    ("madde": [şartname id, madde id]; sütun CEVIRI_SUTUNLARI). denetim_ucuncu / denetim_musteri
    yalnız hedefli kararda, iki dilde aynı geçerli kodla."""


    def gecerli(o):
        if not isinstance(o, dict):
            return False
        if o.get("sutun") == MANDREL_SUTUN:
            return mandrel_girdisi_gecerli(o)
        if o.get("sutun") == DK.AYAR_SUTUN:           # sipariş geneli denetim ayarı (V-3P-1 d)
            return DK.ayar_gecerli(o)
        if o.get("sutun") == SAYISAL_SUTUN:
            return _sayisal_karar_gecerli(o)
        m = o.get("madde")
        metin = o.get("metin")
        hedefli = "satir" in o or "sira" in o          # 5c-3: satır düzeltmesi
        if hedefli and not (m is None and isinstance(o.get("satir"), str)
                            and _tam_sayi(o.get("sira")) and o["sira"] >= 0):
            return False
        if o.get("sutun") in DK.DENETIM_SUTUNLARI:     # 3rd party / müşteri kodu (V-3P-12)
            yok = o.get("yok") is True      # açık boş istisna: yalnız bu biçimde boş kod kabul
            return (hedefli and m is None and "tasinan" not in o
                    and ("yok" not in o or yok)
                    and o.get("kontrol") in KONTROLLER and o.get("kaynak") == "siparis"
                    and isinstance(metin, dict) and metin.get("tr") == metin.get("en")
                    and (metin.get("tr") == "" if yok else DK.gecerli(metin.get("tr"))))
        if "yok" in o:                                # açık boş istisna yalnız denetim kodu sütunlarında
            return False
        t = o.get("tasinan")                          # yedek satır çelişkisinin kaynağı (O-2b)
        if "tasinan" in o and not (m is None and not hedefli and isinstance(t, list) and t
                                   and all(k in KONTROLLER for k in t)):
            return False
        return (o.get("kontrol") in KONTROLLER and o.get("kaynak") == "siparis"
                and isinstance(metin, dict)
                and all(isinstance(metin.get(d), str) for d in ("tr", "en"))
                # O-1: hedefli düzeltme yalnız düzeltme sütunlarında (karakteristik hedefin anahtarı)
                and (o.get("sutun") in (DUZELTME_SUTUNLARI if hedefli else OZEL_SUTUNLAR)
                     if m is None else
                     isinstance(m, list) and len(m) == 2 and _tam_sayi(m[0])
                     and isinstance(m[1], str) and o.get("sutun") in CEVIRI_SUTUNLARI))
    if not (isinstance(oz, list) and all(gecerli(o) for o in oz)
            and sum(1 for o in oz if o.get("sutun") == DK.AYAR_SUTUN) <= 1):   # ayar_oku ilkini alır
        raise KayitHatasi(_("Siparişe özel değer biçimi geçersiz."))


def dokuman_uret(veri, firma, sartname_kayitlari=None, musteriler=None, ekstruzyon=None):
    """firma: ayardaki firma adı; yalnız taslak yeniden oluşturulurken kullanılır (kilitli
    belge görüntüsündeki adla kalır). ekstruzyon: firma ayarındaki ekstrüzyon yöntemi (V-P7-6;
    None → varsayılan); firma adı gibi yalnız taslakta kullanılır. sartname_kayitlari: şartname kayıt id → kayıt (5c-1); seçim
    varken verilmezse UygulamaHatasi (sessiz atlama yok). musteriler: kart id → kart (yalnız "ad");
    KURUM_AŞ iki ondalık kuralı kart adına bakar (`iki_ondalik_adi`)."""
    if kilitli(veri):
        d = goruntu.oku(veri["goruntu"])
        if not isinstance(d, Dokuman):
            raise goruntu.GoruntuHatasi(_("Kilitli revizyonun anlık görüntüsü yok ya da bozuk; "
                                        "Excel üretilemez."))
        return d
    sablon, baslik, kalemler, onek = girdiler(veri)
    if veri.get("sartnameler") and sartname_kayitlari is None:
        raise UygulamaHatasi(_("Şartname kayıtları verilmedi; şartnameli doküman üretilemez "
                               "(program hatası)."))
    try:
        d = olustur(sablon, baslik, kalemler, onek_duzelt=onek, firma=firma, ekstruzyon=ekstruzyon,
                    basinc_iki_ondalik=basinc_iki_ondalik(veri.get("sartnameler"),
                                                          sartname_kayitlari,
                                                          iki_ondalik_adi(veri, musteriler)),
                    mandrel_kararlari=mandrel_kararlari(veri["siparis_ozel"]),
                    sayisal=sayisal.hazirla(veri.get("sartnameler"), sartname_kayitlari,
                                            veri["siparis_ozel"]))
    except MandrelSorusu as e:                   # soru yalnız ekranda sorulur (V-K-2b)
        raise UygulamaHatasi(_("Cevaplanmamış mandrel sorusu var ({s}); kaydı açıp «Oluştur»da "
                               "cevaplayın.").format(s=e)) from None
    except sayisal.SayisalCakismaSorusu as e:    # 5c-4b: soru yalnız ekranda sorulur
        raise UygulamaHatasi(_("Cevaplanmamış şartname sorusu var ({s}); kaydı açıp «Oluştur»da "
                               "cevaplayın.").format(s=e)) from None
    try:
        return uygula(d, veri.get("sartnameler", []), sartname_kayitlari or {},
                      veri["siparis_ozel"])
    except (CakismaSorusu, CeviriSorusu) as e:   # soru yalnız ekranda sorulur (5c-2 doğrulama Y-1)
        raise UygulamaHatasi(_("Cevaplanmamış şartname sorusu var ({s}); kaydı açıp «Oluştur»da "
                               "cevaplayın.").format(s=e)) from None


def _anahtar(no, rev):
    return tr_fold(no.strip()), tr_fold(rev.strip())


def kaydet_kontrol(kayitlar, veri, haric=None, aile=True):
    """aile: aynı doküman no'lu başka kayıt varken yeni kayıt / no değişikliği reddedilir
    (revizyon zinciri rev_sira ile yalnız «Yeni rev»den büyür; yeni_rev aile=False verir)."""
    if not veri["no"].strip():
        raise KayitHatasi(_("Doküman No boş olamaz."))
    if kilitli(veri):
        raise KayitHatasi(_("Kayıt kilitli; kaydedilemez."))
    hedef = _anahtar(veri["no"], veri["rev"])
    for i, r in enumerate(kayitlar):
        if i != haric and _anahtar(r["no"], r["rev"]) == hedef:
            raise KayitHatasi(_("{d} Rev.{d2} zaten var.").format(d=veri['no'], d2=veri['rev']))
    if not aile:
        return
    no = hedef[0]
    ayni_aile = haric is not None and tr_fold(kayitlar[haric]["no"].strip()) == no
    if not ayni_aile and any(i != haric and tr_fold(r["no"].strip()) == no
                             for i, r in enumerate(kayitlar)):
        raise KayitHatasi(_("{d} doküman no'su zaten var; yeni revizyon için «Yeni rev»i kullanın.").format(d=veri['no']))


def aktarim_kaydi(veri, dokuman):
    if kilitli(veri):
        raise KayitHatasi(_("Kilitli kaydın aktarımı kayda geçmez."))
    return dict(veri, son_aktarim=goruntu.yaz(dokuman))


def _kilit_goruntusu(veri, firma, sartname_kayitlari=None, musteriler=None, ekstruzyon=None):
    return veri["son_aktarim"] or goruntu.yaz(dokuman_uret(veri, firma, sartname_kayitlari,
                                                           musteriler, ekstruzyon))


def _excel_icerigi(d):
    """Dokümanın Excel'e giren kısmı: notlar ve satır izleri önizlemeye özgüdür ve arayüz diline
    göre yazılır (doğrulama ORTA-1); karşılaştırmaya girmez. Kalemin kaplama standardı etkin
    değeriyle karşılaştırılır: şema 12 göçü alanı açıkça yazar, eski aktarım görüntüsünde alan yok
    (None = varsayılan; kod partisi G) — aynı belgedir."""
    if not isinstance(d, Dokuman):
        raise goruntu.GoruntuHatasi(_("Kayıtlı anlık görüntü bozuk; Excel üretilemez."))
    kalemler = tuple(dataclasses.replace(k, dis_kaplama_standardi=KAPL.kalem_standardi(k))
                     for k in d.kalemler)
    return dataclasses.replace(d, kalemler=kalemler, notlar=(), bolumler=tuple(
        dataclasses.replace(b, satirlar=tuple(dataclasses.replace(s, izler=())
                                              for s in b.satirlar)) for b in d.bolumler))


# V-K-4: onaydan önce sorulan metin (masaüstü ve tablet aynı metni sorar; Plan 5d-3)
AKTARIM_FARKI = N_(
    "Bu kaydın bugün oluşturulan dokümanı son Excel aktarımından farklı (kayıt, seçili "
    "şartname, firma adı ya da standart verisi değişmiş olabilir). Onayda kilitlenen, "
    "müşteriye giden son Excel aktarımıdır; sonraki değişiklikler kilitli revizyona "
    "girmez.\n\n"
    "Değişiklikler müşteriye gittiyse önce kaydı açıp yeniden Excel'e aktarın.\n\n"
    "Yine de son aktarım kilitlenerek onaylansın mı?"
)


def aktarimdan_sonra_degisti(veri, firma, sartname_kayitlari=None, musteriler=None,
                             ekstruzyon=None):
    """Taslağın bugün oluşturulan dokümanı son Excel aktarımından farklı mı (2026-11-10)? Onayda
    kilitlenen görüntü son aktarımdır; sonraki değişiklik kilide girmez, ekran bunu onaydan önce
    sorar. Karşılaştırılan Excel'e giren içeriktir (kayıt, seçili şartname, firma adı ya da standart
    verisi değişince farklılaşır; arayüz dili değişince değil). Hiç aktarılmamış ya da kilitli
    kayıtta False; doküman üretilemiyorsa (cevapsız soru, silinmiş şartname, bozuk görüntü …) aynı
    olduğu gösterilemediği için True. Beklenmeyen hata gizlenmez (doğrulama DÜŞÜK-5)."""
    if kilitli(veri) or not veri["son_aktarim"]:
        return False
    try:
        return (_excel_icerigi(dokuman_uret(veri, firma, sartname_kayitlari, musteriler,
                                            ekstruzyon))
                != _excel_icerigi(goruntu.oku(veri["son_aktarim"])))
    except (UygulamaHatasi, EslesmeHatasi, SablonHatasi, goruntu.GoruntuHatasi, ValueError,
            TypeError):
        return True


def onay_tarihi_kontrol(tarih):
    """Onay tarihi GG.AA.YYYY (masaüstü ve tablet; Plan 5d-3). Döner: kırpılmış tarih."""
    try:
        datetime.strptime(tarih.strip(), "%d.%m.%Y")
    except ValueError:
        raise KayitHatasi(_("Onay tarihi GG.AA.YYYY olmalı ('{tarih}').").format(tarih=tarih)) from None
    return tarih.strip()


def onayla(veri, tarih, not_, kim, firma, sartname_kayitlari=None, musteriler=None,
           ekstruzyon=None):
    if veri["durum"] != TASLAK:
        raise KayitHatasi(_("Yalnız taslak revizyon onaylanabilir."))
    onay_tarihi_kontrol(tarih)
    return dict(veri, durum=ONAYLI,
                goruntu=_kilit_goruntusu(veri, firma, sartname_kayitlari, musteriler, ekstruzyon),
                onay={"tarih": tarih.strip(), "not": not_.strip(), "kaydeden": kim})


def en_yuksek_mi(kayitlar, veri):
    no = tr_fold(veri["no"].strip())
    return veri["rev_sira"] == max(r["rev_sira"] for r in kayitlar
                                   if tr_fold(r["no"].strip()) == no)


def rev_sorulur(veri):
    """Yeni rev'de kullanıcıdan rev istenir mi (rev sayısal değilse; masaüstü ve tablet)."""
    return not veri["rev"].strip().isdigit()


def _sonraki_rev(rev):
    r = rev.strip()
    if not r.isdigit():
        raise KayitHatasi(_("Rev '{rev}' sayısal değil; yeni rev'i girin.").format(rev=rev))
    return str(int(r) + 1).zfill(len(r))


def yeni_rev(kayitlar, veri, yeni_rev=None, *, firma, sartname_kayitlari=None, musteriler=None,
             ekstruzyon=None):
    """musteriler (kart id → kart) verilirse yeni taslak kartın güncel adını (özel ad varsa onu,
    V-M-31) alır (Y-1b); yazma yolundaki asıl denetim `Database.itp_yeni_rev` içindeki
    musteri_kontrol'dür."""
    # revize kaynak da olabilir: üstündeki taslak silinmişse en yüksek odur (numara sıkışmasın)
    if not en_yuksek_mi(kayitlar, veri):
        raise KayitHatasi(_("Yeni rev yalnız en son revizyondan açılır."))
    rev = (yeni_rev or "").strip() or _sonraki_rev(veri["rev"])
    yeni = dict(veri, rev=rev, rev_sira=veri["rev_sira"] + 1, durum=TASLAK,
                baslik=dict(veri["baslik"], rev=rev), son_aktarim=None, goruntu=None, onay=None)
    if musteriler is not None:
        yeni = musteri_adini_esitle(yeni, musteriler)
    kaydet_kontrol(kayitlar, yeni, aile=False)
    eski = None if kilitli(veri) else dict(
        veri, durum=REVIZE, goruntu=_kilit_goruntusu(veri, firma, sartname_kayitlari, musteriler,
                                                     ekstruzyon))
    return eski, yeni


def kilitlenen_kaynak_kontrol(kaynak, eski):
    """«Yeni rev»de taslak kaynak olduğu gibi revize olur (Antigravity 5b-1 BULGU-01): yalnız durum
    ve kilit görüntüsü eklenir; son aktarım varsa görüntü odur."""
    def icerik(v):
        return {a: x for a, x in v.items() if a not in ("durum", "goruntu")}
    if (icerik(eski) != icerik(kaynak) or eski["durum"] != REVIZE
            or (kaynak["son_aktarim"] and eski["goruntu"] != kaynak["son_aktarim"])):
        raise KayitHatasi(_("Yeni rev'de kaynak olduğu gibi kilitlenir; içeriği değişmez."))


def ekle_kontrol(kayitlar, veri):
    """Veritabanı katmanı (Antigravity BULGU-06; 5d: tablet de bu yoldan yazacak): yeni kayıt
    yalnız taslak ve rev_sira 0; no + rev tekil, var olan doküman no'su yalnız «Yeni rev»le büyür."""
    if veri["durum"] != TASLAK:
        raise KayitHatasi(_("Yeni kayıt yalnız taslak olarak eklenir."))
    if veri["rev_sira"] != 0:
        raise KayitHatasi(_("Yeni kayıt rev_sira=0 ile başlar; sıra yalnız «Yeni rev»le artar."))
    kaydet_kontrol(kayitlar, veri)


def guncelle_kontrol(kayitlar, j, veri):
    """Taslak → taslak (kaydet, aktarım) ya da onaylı (yalnız onay ve kilit görüntüsü eklenir);
    revize yalnız «Yeni rev»le."""
    eski = kayitlar[j]
    if kilitli(eski):
        raise KayitHatasi(_("Kayıt kilitli; düzenlenemez. Değişiklik için yeni rev açın."))
    if veri["durum"] == REVIZE:
        raise KayitHatasi(_("Revize durumu yalnız «Yeni rev»le verilir."))
    if veri["rev_sira"] != eski["rev_sira"]:
        raise KayitHatasi(_("Revizyon sırası değiştirilemez."))
    if veri["durum"] == ONAYLI:
        def icerik(v):
            return {a: x for a, x in v.items() if a not in ("durum", "goruntu", "onay")}
        if icerik(veri) != icerik(eski):
            raise KayitHatasi(_("Onay kaydın içeriğini değiştirmez; önce kaydedin."))
        if eski["son_aktarim"] and veri["goruntu"] != eski["son_aktarim"]:
            raise KayitHatasi(_("Onayda kilit görüntüsü son Excel aktarımıdır (müşteriye giden)."))
        return
    no = tr_fold(eski["no"].strip())
    if (tr_fold(veri["no"].strip()) != no
            and sum(tr_fold(r["no"].strip()) == no for r in kayitlar) > 1):
        raise KayitHatasi(_("Başka revizyonu olan dokümanın no'su değiştirilemez (revizyon zinciri "
                          "bölünür)."))
    kaydet_kontrol(kayitlar, veri, haric=j)


def yeni_rev_kontrol(kayitlar, j, eski, yeni):
    """Kaynak taslaksa eski = kaynağın revize hali; kilitliyse eski None (dokunulmaz). Yeni kayıt
    aynı doküman no'sunun bir sonraki taslağı (sartname.yeni_rev_kontrol ile aynı kurallar)."""
    kaynak = kayitlar[j]
    if eski is None and not kilitli(kaynak):
        raise KayitHatasi(_("Taslak kaynak yeni rev'de revize olarak kilitlenmeli."))
    if eski is not None:
        if kilitli(kaynak):
            raise KayitHatasi(_("Kayıt kilitli; düzenlenemez. Değişiklik için yeni rev açın."))
        kilitlenen_kaynak_kontrol(kaynak, eski)
    if not en_yuksek_mi(kayitlar, kaynak):
        raise KayitHatasi(_("Yeni rev yalnız en son revizyondan açılır."))
    if (yeni["durum"] != TASLAK or tr_fold(yeni["no"].strip()) != tr_fold(kaynak["no"].strip())
            or yeni["rev_sira"] != kaynak["rev_sira"] + 1):
        raise KayitHatasi(_("Yeni rev aynı dokümanın bir sonraki taslağı olmalı."))
    kaydet_kontrol(kayitlar, yeni, aile=False)


def kopyala(kayitlar, veri, yeni_no, musteriler=None):
    """musteriler (kart id → kart) verilirse kopya kartın güncel adını (özel ad varsa onu, V-M-31)
    alır (Y-1a); yazma yolundaki asıl denetim `Database.add_itp` içindeki musteri_kontrol'dür."""
    no = yeni_no.strip()
    if not no:
        raise KayitHatasi(_("Doküman No boş olamaz."))
    if any(tr_fold(r["no"].strip()) == tr_fold(no) for r in kayitlar):
        raise KayitHatasi(_("{no} doküman no'su zaten var; yeni revizyon için «Yeni rev»i kullanın.").format(no=no))
    baslik = dict(veri["baslik"], dokuman_no=no, rev="0",
                  tarih=date.today().strftime("%d.%m.%Y"))
    yeni = dict(veri, no=no, rev="0", rev_sira=0, durum=TASLAK, baslik=baslik,
                son_aktarim=None, goruntu=None, onay=None)
    return yeni if musteriler is None else musteri_adini_esitle(yeni, musteriler)


def sil_kontrol(veri, rol, gerekce):
    """rol None = sistem (testler, araçlar). Rol ihlali YetkiYok, eksik gerekçe KayitHatasi."""
    if veri["durum"] == TASLAK:
        if rol is not None and not kimlik.yetkili(rol, kimlik.DUZENLEYICI):
            raise YetkiYok(_("Taslağı silmeye yetkiniz yok."))
        return
    if rol is not None and rol != kimlik.YONETICI:
        raise YetkiYok(_("Kilitli revizyonu yalnız yönetici silebilir."))
    if not gerekce.strip():
        raise KayitHatasi(_("Kilitli revizyon silinirken gerekçe zorunludur."))


def durum_metni(veri):
    if veri["durum"] == ONAYLI:
        return _("🔒 Onaylı ({d})").format(d=veri['onay']['tarih'])
    if veri["durum"] == REVIZE:
        return _("🔒 Revize edildi")
    return _("Taslak")
