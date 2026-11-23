# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Müşteri kartı kuralları (2026-11-17). Qt'siz: masaüstü, tablet sunucusu ve testler aynı kodu
kullanır; müşteri kuralları tek yerde burada.

Kayıt (veritabanı `musteri` bölümü, JSON): ad (tam unvan, zorunlu, tekil), varsayilan_sartnameler
([{"kurum", "ad"}] = şartname AİLESİ; revizyon id'si değil, yeni revizyon yürürlüğe girince kart
eskimez), iletişim alanları (V-M-1, 2026-11-20: yetkili, telefon, eposta, adres; hepsi isteğe
bağlı metin, belgeye girmez), durum ("aktif" | "pasif").
ITP kaydı karta `musteri_id` ile bağlanır (bkz. app/itp/kayit.py musteri_kontrol).
"""
import re
import unicodedata

from app import kimlik
from app.dil import _
from app.search_utils import tr_fold

AKTIF, PASIF = "aktif", "pasif"
DURUMLAR = (AKTIF, PASIF)
ILETISIM_ALANLARI = ("yetkili", "telefon", "eposta", "adres")   # isteğe bağlı; belgeye girmez


class MusteriHatasi(Exception):
    """Kural ihlali; mesaj kullanıcıya gösterilir."""


def ad_duzelt(ad):
    """Baş/son boşluk kırpılır, iç boşluklar teke iner."""
    return " ".join(str(ad).split())


_KELIME_AYRACI = re.compile(r"[^ /\-(.&]+")           # kelime = ayraçsız dizi (boşluk / - ( . &)
_BAGLACLAR = frozenset(("ve", "ile", "veya"))         # tamamı küçük yazılmışsa ve ilk kelime değilse küçük kalır
_TR_BUYUT = {"i": "İ", "ı": "I"}                      # str.upper() "i"yi "I" yapar: YANLIŞ


def _karisik_harfli(sozcuk):
    """Boşlukla ayrılan BÜTÜN sözcük karışık harfli mi: ilk harfi küçük ve sonrasında büyük harf var
    ("iTEP", "eBay", "e-Fatura", "iTEP-test"). Kullanıcı kararı 2026-11-22: bu sözcüğe dokunulmaz."""
    harfler = [c for c in sozcuk if c.isalpha()]
    return bool(harfler) and harfler[0].islower() and any(c.isupper() for c in harfler[1:])


_PARCA_AYRACI = " /(.&"                                # tireli koşular bu ayraçlar arasındaki parçada aranır
_BAGLAC_NOKTALAMA = ",;:!?()[]\"'"                       # bağlaç denetiminde kelimenin kenarından soyulur


def _parca_korunur(metin, bas, son):
    """Kelime [bas:son) karışık harfli bir PARÇANIN içinde mi (A-D1, 2026-11-23): parça = "/", ".", "(",
    "&" ve boşluk arasındaki dizi; içinde, kelimeyi kapsayan bitişik tireli koşulardan (kelime kendisi
    dahil) biri karışık harfliyse korunur ("Abc-iTEP", "Abc/e-Fatura", "Abc-e-Fatura")."""
    p0 = max(metin.rfind(c, 0, bas) for c in _PARCA_AYRACI) + 1
    p1 = min((i for i in (metin.find(c, son) for c in _PARCA_AYRACI) if i >= 0), default=len(metin))
    parcalar = metin[p0:p1].split("-")
    k = metin.count("-", p0, bas)                         # kelimenin tireli parçalar içindeki sırası
    return any(_karisik_harfli("-".join(parcalar[a:b]))
               for a in range(k + 1) for b in range(k + 1, len(parcalar) + 1))


def _kelime_baslat(m):
    kelime = m.group(0)
    metin = m.string
    ilk_kelime = not any(c.isalnum() for c in metin[:m.start()])
    if not ilk_kelime and kelime.strip(_BAGLAC_NOKTALAMA) in _BAGLACLAR:
        return kelime
    sozcuk = metin[metin.rfind(" ", 0, m.start()) + 1:(metin.find(" ", m.end()) + 1 or len(metin) + 1) - 1]
    if _karisik_harfli(sozcuk) or _parca_korunur(metin, m.start(), m.end()):
        return kelime
    for n, h in enumerate(kelime):
        if h.isalnum():                       # rakamla başlayan kelimeye dokunulmaz
            if not h.isalpha():
                return kelime
            ust = h.upper()
            if h in _TR_BUYUT:
                b = _TR_BUYUT[h]
            elif len(ust) == 1 and ust.lower() == h:
                b = ust
            else:
                b = h                         # "µ", "ς", "ſ": büyütülünce küçültülünce dönmeyen harf
            return kelime[:n] + b + kelime[n + 1:]
    return kelime


def buyuk_harfle_baslat(ad):
    """Kullanıcı kararı 2026-11-22: girilen adlarda (kart adı, belgedeki ad, sonraki rev adı) her
    kelimenin İLK HARFİ büyür, kelimenin geri kalanına dokunulmaz ("KURUM_AŞ A.Ş." aynen kalır). Önce
    `ad_duzelt`. Kelime başı: boşluk, "/", "-", "(", "." ve "&" sonrası. Türkçe: i→İ, ı→I.
    "ve" / "ile" / "veya" kelimenin tamamı küçükse ve adın ilk kelimesi değilse küçük kalır; rakamla
    başlayan kelimeye dokunulmaz. Boşlukla ayrılan BÜTÜN sözcük karışık harfliyse (ilk harfi küçük,
    sonrasında büyük harf: "iTEP", "eBay", "e-Fatura") o sözcüğe hiç dokunulmaz; "/", ".", "(", "&" ile ayrılan parçanın içindeki karışık harfli tireli koşu da korunur ("Abc-iTEP", "Abc/e-Fatura"); bağlaç noktalama yanındayken de küçük kalır ("demir ve, çelik", "(ve)"); büyütülüp küçültülünce kendine dönmeyen harf ("µ") korunur. Yalnız YENİ girişte uygulanır (eski kayıt / göç değişmez)."""
    ad = unicodedata.normalize("NFC", ad_duzelt(ad)).replace("i\u0307", "i").replace("İ\u0307", "İ")   # A-O3: "i̇stanbul" tek İ olur
    return _KELIME_AYRACI.sub(_kelime_baslat, ad)


def kati_anahtar(ad):
    """V-M-32 (2026-11-22) belge adı karşılaştırması: yalnız GERÇEK büyük/küçük harf çiftleri eşit
    (Türkçe küçültme I→ı, İ→i; sonra lower) + boşluk sadeleştirme. "DİŞ" ile "DIŞ" farklıdır.
    Kart tekilliği `anahtar` olarak kalır (tr_fold: I/İ eşdeğer)."""
    ad = unicodedata.normalize("NFC", ad_duzelt(ad)).replace("İ\u0307", "İ").replace("i\u0307", "i")   # AGM-19: ayrık nokta tek harfe iner
    return ad.replace("I", "ı").replace("İ", "i").lower()


def anahtar(ad):
    """Tekillik anahtarı: NFC + tr_fold + boşluk sadeleştirme (A-O3: NFD "KURUM_AŞ" = NFC "KURUM_AŞ"; ad_duzelt'e NFC
    eklenmez: eski NFD kayıt tutarlilik_kontrol'de bozuk sayılıp kilitlenirdi) (ş→s katlaması YOK: "KURUM_AŞ" ve "KURUM_AS"
    ayrı kart olabilir, V-M-2)."""
    return tr_fold(unicodedata.normalize("NFC", ad_duzelt(ad)))


_AKSAN = str.maketrans("şğüöç", "sguoc")


def aksan_anahtar(ad):
    """V-M-2 (2026-11-20): `anahtar` + Türkçe aksan katlaması (ş→s, ğ→g, ü→u, ö→o, ç→c; ı/İ→i
    tr_fold'da; `karar._katla` deseni). YALNIZ "aynı firma mı?" sorusu içindir; kesin tekillik
    `anahtar`dır ("KURUM_AŞ" ve "KURUM_AS" ayrı kart olarak eklenebilir)."""
    return tr_fold(unicodedata.normalize("NFC", ad_duzelt(ad))).translate(_AKSAN)


# D-7 (2026-11-20): sondaki şirket türü ekleri (aksan katlanmış, noktasız, küçük harf; token
# dizisi). TEK yer burası. Yalnız SONDA atılır (ortadaki "AS" ad gövdesidir); gövde kelimeleri asla
# atılmaz. Uzun diziler önce denenir.
SIRKET_EKLERI = (
    ("sanayi", "ve", "ticaret"), ("san", "ve", "tic"), ("sanayi", "ticaret"), ("san", "tic"),
    ("anonim", "sirketi"), ("limited", "sirketi"),
    ("as",), ("ao",), ("ltd",), ("sti",), ("limited",), ("anonim",), ("sirketi",),
    ("sanayi",), ("ticaret",), ("san",), ("tic",),
)


def benzer_anahtar(ad):
    """V-M-2 / D-7: "aynı firma mı?" anahtarı = `aksan_anahtar` + noktalama / tire / virgül yok
    sayılır + SONDAKİ şirket ekleri (`SIRKET_EKLERI`) atılır. Nokta boşluk sayılır, ardışık tek
    harfler birleşir ("A.Ş." / "A Ş" → "as"). V-M-25 (2026-11-20): bir ek atıldıktan sonra sonda kalan
    "ve" de atılır ("Demir Tic. ve San." → "demir"); ad gövdesindeki "ve" korunur ("Demir ve Çelik"). Şirket eki tek harfler birleşmeden ÖNCE atılır (A-O2: "X A.Ş." = "X", "3 M A.Ş." = "3M"); sonda kalan "ve" her zaman atılır (A-D2: "ve Ticaret", "A.Ş. ve" → None). Ad tamamen eklerden /
    noktalamadan oluşuyorsa None (boş anahtar üretilmez; eşleşme yapılmaz). YALNIZ soruyu tetikler; kesin tekillik `anahtar`dır."""
    # "&": tek harfler arasında kısaltmanın parçası ("A&B" / "A & B" / "A. & B." → "AB"), aksi halde "ve"
    ad = re.sub(r"\b(\w)\.?\s*&\s*(?=\w\b)", r"\1", ad).replace("&", " ve ")
    kelimeler = re.sub(r"[\W_]+", " ", aksan_anahtar(ad)).split()
    # A-O2 (2026-11-23): şirket eki, tek harfler BİRLEŞMEDEN önce sondan atılır ("X A.Ş." → "x",
    # "3 M A.Ş." → "3m", "J. P. A.Ş." → "jp"); "A.Ş." hem "as" sözcüğü hem "a","s" harf koşusu olabilir
    while True:
        while kelimeler and kelimeler[-1] == "ve":       # A-D2: sonda kalan bağlaç ("A.Ş. ve", "ve Ticaret")
            kelimeler.pop()
        for ek in SIRKET_EKLERI:
            harfler = tuple(ek[0]) if len(ek) == 1 else None      # tek sözcüklü ek harf koşusu da olabilir
            for aday in (ek, harfler):
                if aday and tuple(kelimeler[-len(aday):]) == aday and len(kelimeler) >= len(aday):
                    del kelimeler[-len(aday):]
                    break
            else:
                continue
            break
        else:
            break
    tek, cikti = [], []
    for k in kelimeler + [""]:          # "" nöbetçisi: sondaki tek harf koşusunu kapatır
        if len(k) == 1:
            tek.append(k)
            continue
        cikti.extend(["".join(tek)] if len(tek) > 1 else tek)
        tek = []
        if k:
            cikti.append(k)
    return " ".join(cikti) or None


def benzer_kartlar(ad, musteriler, haric=None):
    """Benzer anahtarı (`benzer_anahtar`: aksan + noktalama + sondaki şirket eki katlı) `ad` ile aynı,
    kesin anahtarı FARKLI kartlar: [(id, kart)] (id sırasıyla; pasif kartlar dahil). musteriler:
    id → kart. haric: sayılmayacak kart id'si (ad değiştirilen kartın kendisi). Ad yalnız eklerden
    oluşuyorsa (anahtar None) eşleşme yok. Kesin aynı ad `ekle_kontrol` / `guncelle_kontrol`
    hatasıdır; çağıran önce onları çalıştırır, soru yalnız o denetimleri geçen ad için sorulur."""
    hedef, kesin = benzer_anahtar(ad), anahtar(ad)
    if hedef is None:
        return []
    return [(i, k) for i, k in sorted(musteriler.items())
            if i != haric and benzer_anahtar(k["ad"]) == hedef and anahtar(k["ad"]) != kesin]


def aktiflestirme_sorulur(kart, rol):
    """V-M-17 (2026-11-20 değişikliği): V-M-2 sorusunda "Mevcut kartı kullan" denen kart PASİFSE
    program "Aktifleştirilsin mi?" diye sorar; soru yalnız kullanıcının müşteri düzenleme yetkisi
    (DUZENLEYICI ve üstü; rol None = oturumsuz / testler) varsa sorulur, yetkisizde eski bilgi kutusu
    kalır. Evet → kart aktif yapılır (mevcut `update_musteri` yolu), Hayır → hiçbir şey seçilmez."""
    return kart.get("durum") == PASIF and (rol is None or kimlik.yetkili(rol, kimlik.DUZENLEYICI))


def aktiflestirme_sorusu(kart):
    return _("'{ad}' pasif. Aktifleştirilsin mi?").format(ad=kart["ad"])


def _aile(k):
    return tr_fold(k["kurum"].strip()), tr_fold(k["ad"].strip())


def kayit_kur(ad, varsayilan_sartnameler=(), *, yetkili="", telefon="", eposta="", adres=""):
    """İletişim alanlarının baş/son boşluğu kırpılır (adresin iç satırları korunur)."""
    return {"ad": unicodedata.normalize("NFC", ad_duzelt(ad)),
            "varsayilan_sartnameler": [{"kurum": k["kurum"].strip(), "ad": k["ad"].strip()}
                                       for k in varsayilan_sartnameler],
            "yetkili": yetkili.strip(), "telefon": telefon.strip(), "eposta": eposta.strip(),
            "adres": adres.strip(), "durum": AKTIF}


def tutarlilik_kontrol(veri):
    """Veritabanına yazılan her müşteri kaydı için: alan türleri, ad dolu ve düzeltilmiş, durum
    geçerli, varsayılan şartname listesi biçimi (aynı aile iki kez olamaz)."""
    if not isinstance(veri, dict):
        raise MusteriHatasi(_("Müşteri kaydı biçimi geçersiz."))
    ad = veri.get("ad")
    if not isinstance(ad, str) or not ad_duzelt(ad):
        raise MusteriHatasi(_("Müşteri adı boş olamaz."))
    if ad != ad_duzelt(ad):
        raise MusteriHatasi(_("Müşteri adı düzeltilmemiş (baş/son ya da çift boşluk)."))
    if veri.get("durum") not in DURUMLAR:
        raise MusteriHatasi(_("Bilinmeyen müşteri durumu: {durum!r}").format(durum=veri.get("durum")))
    if not all(isinstance(veri.get(a), str) for a in ILETISIM_ALANLARI):
        raise MusteriHatasi(_("İletişim alanları (yetkili kişi, telefon, e-posta, adres) metin "
                              "olmalı."))
    if veri["eposta"] and "@" not in veri["eposta"]:   # yalnız basit denetim (V-M-1)
        raise MusteriHatasi(_("E-posta adresi geçersiz ('@' yok): {e}").format(e=veri["eposta"]))
    liste = veri.get("varsayilan_sartnameler")
    if not (isinstance(liste, list) and all(
            isinstance(k, dict) and isinstance(k.get("kurum"), str) and k["kurum"].strip()
            and isinstance(k.get("ad"), str) and k["ad"].strip() for k in liste)):
        raise MusteriHatasi(_("Varsayılan şartname listesi biçimi geçersiz."))
    aileler = [_aile(k) for k in liste]
    if len(set(aileler)) != len(aileler):
        raise MusteriHatasi(_("Varsayılan şartname listesinde aynı şartname iki kez var."))


def _tekil_kontrol(kayitlar, veri, haric=None):
    hedef = anahtar(veri["ad"])
    for i, r in enumerate(kayitlar):
        if i != haric and anahtar(r["ad"]) == hedef:
            raise MusteriHatasi(_("{ad} müşterisi zaten kayıtlı.").format(ad=veri["ad"]))


def ekle_kontrol(kayitlar, veri):
    tutarlilik_kontrol(veri)
    _tekil_kontrol(kayitlar, veri)


def guncelle_kontrol(kayitlar, j, veri):
    tutarlilik_kontrol(veri)
    _tekil_kontrol(kayitlar, veri, haric=j)


def kullanim_sayisi(kid, itp_kayitlari):
    return sum(1 for r in itp_kayitlari if isinstance(r, dict) and r.get("musteri_id") == kid)


def sil_kontrol(kid, itp_kayitlari):
    """Herhangi bir ITP kaydı (taslak ya da kilitli) karta bağlıysa silinmez; pasife alınır."""
    n = kullanim_sayisi(kid, itp_kayitlari)
    if n:
        raise MusteriHatasi(_("{n} ITP kaydında kullanılıyor; silinemez, pasife alın.").format(n=n))


def birlestir_plani(kaynak_id, hedef_id, musteriler, itp_kayitlari):
    """Elle birleştirme (V-M-4): kaynak kart hedefe birleşir. musteriler: id → kart. Kurallar:
    kart kendisiyle birleşmez; iki kart da listede olmalı; hedef aktif olmalı (kaynak pasif
    olabilir). Döner: {"taslak": [ITP indeksi], "kilitli": [ITP indeksi]} = kaynağa bağlı kayıtlar
    (taslakta ad kopyası hedefin adını alır, kilitlide yalnız bağlantı değişir)."""
    from app.itp.kayit import TASLAK   # geç: ITP motoru yalnız gerektiğinde yüklensin
    if kaynak_id == hedef_id:
        raise MusteriHatasi(_("Bir müşteri kartı kendisiyle birleştirilemez."))
    if kaynak_id not in musteriler or hedef_id not in musteriler:
        raise MusteriHatasi(_("Birleştirilecek müşteri kartı listede yok (silinmiş olabilir); "
                              "listeyi yenileyip yeniden seçin."))
    if musteriler[hedef_id]["durum"] != AKTIF:
        raise MusteriHatasi(_("Hedef kart ({ad}) pasif; birleştirmeden önce etkinleştirin.").format(
            ad=musteriler[hedef_id]["ad"]))
    plan = {"taslak": [], "kilitli": []}
    for i, r in enumerate(itp_kayitlari):
        if isinstance(r, dict) and r.get("musteri_id") == kaynak_id:
            plan["taslak" if r.get("durum") == TASLAK else "kilitli"].append(i)
    return plan


def goc_plani(itp_kayitlari):
    """Eski ITP kayıtlarındaki serbest metin adlardan kart planı (saf; şema 8 göçü).
    Kayıtlar verilen sırada gezilir. Döner: {"kartlar": [{"ad", "indeksler": [kayıt indeksi]}],
    "bos": [indeks], "okunamayan": [indeks]}. Grup anahtarı `anahtar`; kart adı = gruptaki ilk
    kaydın (düzeltilmiş) yazımı. Zaten `musteri_id` taşıyan kayıt planlanmaz."""
    kartlar, bos, okunamayan, grup = [], [], [], {}
    for i, r in enumerate(itp_kayitlari):
        if isinstance(r, dict) and "musteri_id" in r:
            continue
        b = r.get("baslik") if isinstance(r, dict) else None
        if not isinstance(b, dict):
            okunamayan.append(i)
            continue
        m = b.get("musteri", "")
        if not isinstance(m, str):
            okunamayan.append(i)
            continue
        ad = ad_duzelt(m)
        if not ad:
            bos.append(i)
            continue
        k = anahtar(ad)
        if k not in grup:
            grup[k] = {"ad": ad, "indeksler": []}
            kartlar.append(grup[k])
        grup[k]["indeksler"].append(i)
    return {"kartlar": kartlar, "bos": bos, "okunamayan": okunamayan}


def varsayilan_secim(musteri, sartname_kayitlari):
    """Kartın varsayılan şartname ailelerinden ITP seçimi. sartname_kayitlari: id → kayıt.
    Her aile için yürürlükteki en yüksek rev_sira'lı revizyon. Döner: (secim, bulunamayanlar);
    secim = [{"id", "gruplar": []}] (karttaki sıra), bulunamayanlar = yürürlükte revizyonu
    olmayan [{"kurum", "ad"}]."""
    from app.itp.sartname import YURURLUKTE   # geç: ITP motoru yalnız gerektiğinde yüklensin
    secim, yok = [], []
    for k in musteri.get("varsayilan_sartnameler", []):
        adaylar = [(i, r) for i, r in sartname_kayitlari.items()
                   if r["durum"] == YURURLUKTE and _aile(r) == _aile(k)]
        if not adaylar:
            yok.append({"kurum": k["kurum"], "ad": k["ad"]})
            continue
        secim.append({"id": max(adaylar, key=lambda p: p[1]["rev_sira"])[0], "gruplar": []})
    return secim, yok
