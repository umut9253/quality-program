# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Belge düzeyi kararlar (Qt'siz): sipariş seçimi / başlıktan türeyen, kalemden bağımsız yazım
kuralları. Bloklara `olustur._Ortam` ile taşınır."""
import math
import unicodedata

from app.search_utils import tr_fold
from app.dil import _

# V-K-1 (2026-11-16): bu kurumlarda test basıncı iki ondalık bar yazılır; diğerlerinde tam sayı bar
# (API 5L 10.2.6.4: en yakın 0,1 MPa = 1 bar).
IKI_ONDALIK_KURUMLAR = ("KURUM_AŞ",)


def _katla(ad):
    """tr_fold + ş→s: tr_fold ş'yi katlamaz, kullanıcı kararı "KURUM_AŞ"/"KURUM_AS" eşdeğer ister."""
    return tr_fold(unicodedata.normalize("NFC", (ad or "").strip())).replace("ş", "s")   # BULGU-16


def _iki_ondalik_kurum(ad):
    return _katla(ad) in {_katla(k) for k in IKI_ONDALIK_KURUMLAR}


def _iki_ondalik_musteri(ad):
    """G2/S1: müşteri adı tam unvan girilir; ad kurum adıyla BAŞLIYOR ve hemen ardından harf/rakam
    gelmiyorsa eşleşir ("KURUM_AŞ A.Ş." evet; "KURUM_AŞLI", "KURUM_AŞ2", "ABC KURUM_AŞ" hayır)."""
    a = _katla(ad)
    for k in IKI_ONDALIK_KURUMLAR:
        k = _katla(k)
        if a.startswith(k) and not a[len(k):len(k) + 1].isalnum():
            return True
    return False


def basinc_iki_ondalik(secim, kayitlar, musteri=None):
    """Test basıncı iki ondalık mı yazılsın? Seçili şartnamelerden birinin kurumu ya da başlıktaki
    müşteri IKI_ONDALIK_KURUMLAR'dan biriyse (şartname kurumu: tam eşitlik; müşteri adı: önek kuralı). secim: [{"id", ...}];
    kayitlar: şartname kayıt id → kayıt; silinmiş (kayıtlarda olmayan) id yok sayılır."""
    if _iki_ondalik_musteri(musteri):
        return True
    return any(_iki_ondalik_kurum(kayitlar[s["id"]].get("kurum"))
               for s in (secim or ()) if kayitlar and s["id"] in kayitlar)


# V-K-2b/V-K-13: mandrel çapı boru dış çapının iki katını aşarsa kullanıcı kararı siparis_ozel'de saklanır:
# {"kontrol": "kilavuzlu_bukme", "sutun": "mandrel", "kaynak": "siparis", "madde": None,
#  "kalem": {"D", "t", "grade"}, "karar": "anlasma" | "hesap" | "deger", "deger": int | None}
MANDREL_SUTUN = "mandrel"
# Plan 5c-4 (§2.4): aynı katmanda çakışan sayısal şartname değerinin cevabı. Biçim:
# {"kontrol", "sutun": "sayisal", "kriter", "kalem": {"D", "t", "grade", "sinif"}, "deger": {alt / ust /
#  eksi / arti / carpan, birim} | {"madde": [şartname id, madde id]}, "kaynak": "siparis", "madde": None}
# "sinif" = kalemin kaplama sınıfı (A / B / C / N / S; sınıfsız kaplamada None): V-5c4d-9 kararı
# (2026-12-02) anahtara eklendi. Karar 2026-12-09 (kullanıcı, «yalnız kaplama»): sınıf YALNIZ kaplama
# kriterinde anahtardadır (sinif_anahtarli); API 5L boru kriterinde "sinif" her zaman None (aynı
# D / t / kalitedeki A ve B kalemi tek kararı paylaşır). Şema 12 göçü: sinif_gocu.
SAYISAL_SUTUN = "sayisal"
MANDREL_KARARLARI = ("anlasma", "hesap", "deger")


def mandrel_anahtari(D, t, grade):
    """JSON'dan dönen 219 / 219.0 aynı anahtar olsun."""
    return float(D), float(t), grade


class MandrelKarariHatasi(ValueError):
    """siparis_ozel'deki mandrel girdisi bozuk (elle değiştirilmiş kayıt); ValueError: ekranda
    HATALAR, tablette ValueError kolu yakalar (Antigravity 5d1-VK BULGU-03/10)."""


def _tam_sayi(x):
    return isinstance(x, int) and not isinstance(x, bool)


def kalem_anahtari_gecerli(k):
    """Kalem anahtarı (D, t, kalite): mandrel ve sayısal kararlar aynı kuralı kullanır."""
    pozitif = lambda x: (isinstance(x, (int, float)) and not isinstance(x, bool)   # noqa: E731
                         and math.isfinite(x) and x > 0)
    return (isinstance(k, dict) and pozitif(k.get("D")) and pozitif(k.get("t"))
            and isinstance(k.get("grade"), str) and bool(k["grade"]))


def sayisal_kalem_gecerli(k):
    """Sayısal kararın kalem anahtarı (D, t, kalite, sınıf; V-5c4d-9): sinif None ya da boş
    olmayan metin, alan zorunlu (göçten sonra her kararda var)."""
    return (kalem_anahtari_gecerli(k) and "sinif" in k
            and (k["sinif"] is None or (isinstance(k["sinif"], str) and bool(k["sinif"]))))


def sayisal_anahtari(D, t, grade, sinif):
    """(D, t, kalite, sınıf); JSON'dan dönen 219 / 219.0 aynı anahtar olsun."""
    return mandrel_anahtari(D, t, grade) + (sinif,)


def sinif_anahtarli(kriter):
    """Kararın anahtarında kaplama sınıfı var mı (karar 2026-12-09): yalnız kaplama kriterinde.
    Tek kaynak sayisal.kaplama_standardi (kriter kataloğunun `yol`u); katalogda olmayan kriter
    False (okuma yolu zaten hata verir)."""
    from app.itp import kriter_katalog as KK
    from app.itp.sayisal import kaplama_standardi      # geç: sayisal bu modülü içe aktarır
    return kriter in KK.SAYISAL_KRITERLER and kaplama_standardi(kriter) is not None


def sinif_gocu(siparis_ozel, kalemler):
    """Şema 12 göçü (V-5c4d-9; karar 2026-12-09 «yalnız kaplama»): sinif alanı olmayan KAPLAMA
    kriteri kararı, (D, t, kalite) anahtarı eşleşen kalemlerin her sınıfına (kalem sırasıyla ilk
    görünüşe göre) AYNI değerle kopyalanır; eski davranış (tek karar o D / t / kalitedeki tüm
    kalemlere) korunur, karar kaybolmaz. Eşleşen kalem yoksa sinif None. BORU kriteri kararı tek
    kalır, sinif None. Diğer girdilere, sinif alanı olan ve kriteri katalogda olmayan kararlara
    dokunulmaz; tekrar çalıştırmak aynı listeyi verir. kalemler: kayıttaki kalem sözlükleri.
    Döner: yeni liste (değişmediyse aynı içerik)."""
    from app.itp import kriter_katalog as KK
    out = []
    for o in siparis_ozel:
        k = o.get("kalem") if isinstance(o, dict) else None
        if not (isinstance(o, dict) and o.get("sutun") == SAYISAL_SUTUN
                and kalem_anahtari_gecerli(k) and "sinif" not in k
                and o.get("kriter") in KK.SAYISAL_KRITERLER):
            out.append(o)                # bozuk girdi göçte değişmez (okuma yolu hata verir)
            continue
        if not sinif_anahtarli(o["kriter"]):
            out.append(dict(o, kalem=dict(k, sinif=None)))
            continue
        anahtar = mandrel_anahtari(k["D"], k["t"], k["grade"])
        siniflar = list(dict.fromkeys(
            x.get("kaplama_sinifi") for x in kalemler
            if isinstance(x, dict) and kalem_anahtari_gecerli(x)
            and mandrel_anahtari(x["D"], x["t"], x["grade"]) == anahtar)) or [None]
        out.extend(dict(o, kalem=dict(k, sinif=s)) for s in siniflar)
    return out


def mandrel_girdisi_gecerli(o):
    """Mandrel girdisi kuralı TEK yerde (kayıt doğrulaması ve okuma yolu): kalem D/t sonlu pozitif
    sayı, kalite boş olmayan metin; karar anlasma/hesap/deger; deger yalnız "deger"de ve pozitif tam
    sayı (bool değil), diğerlerinde None ya da yok."""
    if not isinstance(o, dict):
        return False
    karar, deger = o.get("karar"), o.get("deger")
    return (o.get("kontrol") == "kilavuzlu_bukme" and o.get("kaynak") == "siparis"
            and o.get("madde") is None and kalem_anahtari_gecerli(o.get("kalem"))
            and karar in MANDREL_KARARLARI
            and (_tam_sayi(deger) and deger > 0 if karar == "deger" else deger is None))


def mandrel_kararlari(siparis_ozel):
    """siparis_ozel → {(D, t, grade): (karar, deger)}; yalnız mandrel girdileri okunur. Bozuk girdi
    sessizce yazılmaz: MandrelKarariHatasi."""
    out = {}
    for o in siparis_ozel:
        if not (isinstance(o, dict) and o.get("sutun") == MANDREL_SUTUN):
            continue
        if not mandrel_girdisi_gecerli(o):
            raise MandrelKarariHatasi(_("Siparişe özel mandrel kararı bozuk (kayıt elle "
                                        "değiştirilmiş olabilir); kaydı masaüstü programdan "
                                        "kontrol edin."))
        k = o["kalem"]
        out[mandrel_anahtari(k["D"], k["t"], k["grade"])] = (o["karar"], o.get("deger"))
    return out


def mandrel_karari_yaz(siparis_ozel, D, t, grade, karar, deger):
    """Aynı (D, t, grade) anahtarının eski kararı atılır, diğer girdilere dokunulmaz; yeni liste."""
    anahtar = mandrel_anahtari(D, t, grade)
    def ayni(o):
        if not (isinstance(o, dict) and o.get("sutun") == MANDREL_SUTUN
                and mandrel_girdisi_gecerli(o)):
            return False                 # bozuk girdi anahtarı olmaz; dokunulmaz (okuma yolu hata verir)
        k = o["kalem"]
        return mandrel_anahtari(k["D"], k["t"], k["grade"]) == anahtar
    kalan = [o for o in siparis_ozel if not ayni(o)]
    return kalan + [{"kontrol": "kilavuzlu_bukme", "sutun": MANDREL_SUTUN, "kaynak": "siparis",
                     "madde": None, "kalem": {"D": D, "t": t, "grade": grade},
                     "karar": karar, "deger": deger}]
