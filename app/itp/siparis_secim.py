# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Sipariş ekranında şartname seçimi ve önizleme yardımcıları (Plan 5c-2).

Qt'siz: masaüstü ITP sayfası ve (5d) tablet aynı kodu kullanır. Seçim biçimi sipariş kaydının
`sartnameler` alanıdır: [{"id": şartname kayıt id, "gruplar": [grup id]}].
"""
from app.itp import denetim_kodu as DK
from app.itp import kriter_katalog as KK
from app.itp.sartname import _SATIR_ADI, YURURLUKTE
from app.itp.dokuman import KalemTablosu, Metin
from app.itp.sayisal import kiyas_birlestir
from app.itp.uygula import UygulamaHatasi, _ayir
from app.search_utils import tr_fold
from app.dil import N_, _

ETKI_ADI = {"ek": N_("ek şart"), "yerine": N_("yerine geçer"), "metin": N_("metin değişikliği"),
            "uygulanmaz": N_("uygulanmaz"), "yeni_satir": N_("şartnameden yeni satır"),
            "siparis": N_("sipariş kararı"), "sayisal": N_("sayısal değer")}
ISARET = {"yerine": "⇄", "metin": "⇄", "siparis": "⇄", "ek": "+", "yeni_satir": "★"}
UYGULANMAZ_ISARETI = "⊘"
NOT_ADI = {"karsiligi_yok": N_("karşılığı yok"), "yeni_rev_var": N_("yeni revizyon var"),
           "ezildi": N_("uygulanmadı"), "atif_kaybi": N_("atıf kaybı"),
           "uyari": N_("kontrol edin"), "zaten_var": N_("eklenmedi"),
           "aralik_disi": N_("aralık dışı")}
# Plan 5c-4b (K5, V-5c4-10/11/12): sayısal kıyasın önizleme işareti mevcut işaretin YANINA eklenir;
# eşit ve kıyassızda işaret yok, ipucunda yazar. Excel'de hiçbiri yok.
KIYAS_ISARETI = {"gevsek": "⚠", "karisik": "⚠", "siki": "✔"}
KIYAS_ADI = {"siki": N_("✔ sıkı"), "gevsek": N_("⚠ gevşek"),
             "karisik": N_("⚠ karışık (bir taraf gevşek)"), "esit": N_("standartla aynı"),
             "kiyassiz": N_("standartta sayısal değer yok")}
_ALFABE = "abcçdefgğhıijklmnoöprsştuüvyz"


def _sira(metin):
    """Türk alfabesi sırası (ç c ile d, ğ g ile h, ö o ile p, ş s ile t, ü u ile v arasında).
    tr_fold ı/i ve I/İ'yi aynı harfe katladığından ı ile i ayrılmaz (doğrulama D-5)."""
    return tuple(_ALFABE.index(c) if c in _ALFABE else 100 + ord(c) for c in tr_fold(metin.strip()))


def _aile(k):
    return tr_fold(k["kurum"].strip()), tr_fold(k["ad"].strip())


def _etiket(k):
    parcalar = [k["ad"].strip()] + ([k["no"].strip()] if k["no"].strip() else [])
    return f"{', '.join(parcalar)} Rev. {k['rev']}"


def secim_satirlari(kayitlar):
    """Seçim penceresinin satırları: yalnız yürürlükteki revizyonlar (B5), kurum / ad / rev_sira
    sırasıyla (V-5c2-3). yeni_rev: aynı ailede daha yeni yürürlükteki revizyon varsa "Rev. n"."""
    yururlukte = [(i, k) for i, k in kayitlar.items() if k["durum"] == YURURLUKTE]
    yururlukte.sort(key=lambda p: (_sira(p[1]["kurum"]), _sira(p[1]["ad"]), p[1]["rev_sira"]))
    satirlar = []
    for i, k in yururlukte:
        yeni = [r for __, r in yururlukte if _aile(r) == _aile(k) and r["rev_sira"] > k["rev_sira"]]
        son = max(yeni, key=lambda r: r["rev_sira"]) if yeni else None
        satirlar.append({"id": i, "etiket": _etiket(k), "tur": k["tur"],
                         "gruplar": [(g["id"], g["ad"]) for g in k["gruplar"]],
                         "yeni_rev": f"Rev. {son['rev']}" if son else ""})
    return satirlar


def secim_kontrol(secim, kayitlar):
    """Pencereden dönen seçim: aynı ailenin iki revizyonu birlikte seçilemez (motorla aynı kural)."""
    gorulen = set()
    for s in secim:
        k = kayitlar.get(s["id"])
        if k is None:
            continue
        if _aile(k) in gorulen:
            raise UygulamaHatasi(_("{ad}: aynı şartnamenin iki revizyonu birlikte seçilemez.")
                                 .format(ad=k["ad"]))
        gorulen.add(_aile(k))


def ozel_temizle(siparis_ozel, secim, kararlar_da=False):
    """Seçimden çıkarılan şartnamenin çeviri cevapları atılır; hücre kararları (madde None)
    yalnız kararlar_da ise (V-5c2-7)."""
    secili = {s["id"] for s in secim}
    return [o for o in siparis_ozel
            if (o.get("madde") is None and not kararlar_da)
            or o.get("sutun") == DK.AYAR_SUTUN          # sipariş geneli denetim ayarı hücre kararı değil
            or (o.get("madde") is not None and o["madde"][0] in secili)]


def secim_ozeti(secim, kayitlar):
    parcalar = []
    for s in secim:
        k = kayitlar.get(s["id"])
        if k is None:
            parcalar.append(_("(kayıt {id} bulunamadı)").format(id=s["id"]))
            continue
        metin = f"{k['ad']} Rev. {k['rev']}"
        if s["gruplar"]:
            metin += " " + _("(+{n} grup)").format(n=len(s["gruplar"]))
        parcalar.append(metin)
    return "; ".join(parcalar)


def iz_metni(iz):
    """Önizleme ipucu satırı: "Ş.4 Md. 5.2 — kabul kriteri: yerine geçer · standart: …"."""
    kim = f"{iz.sartname} {iz.kaynak}".strip() or _("Sipariş kararı")
    ne = _(ETKI_ADI.get(iz.etki, iz.etki))
    if iz.etki == "sayisal" and iz.sutun in KK.SAYISAL_KRITERLER:     # 5c-4b: sütun = kriter
        ne = f"{_(KK.SAYISAL_KRITERLER[iz.sutun]['ad'])}: {ne}"
        if iz.kiyas in KIYAS_ADI:
            ne += f", {_(KIYAS_ADI[iz.kiyas])}"
    elif iz.sutun in _SATIR_ADI:
        ne = f"{_(_SATIR_ADI[iz.sutun])}: {ne}"
    metin = f"{kim} — {ne}"
    if iz.standart:
        std = iz.standart if len(iz.standart) <= 200 else iz.standart[:199] + "…"
        metin += " · " + _("standart: {s}").format(s=std)
    return metin


def isaret(satir):
    """Satırın önizleme işareti (V-5c2-8): uygulanmaz önce, sonra en güçlü etki."""
    if satir.uygulanmaz:
        return UYGULANMAZ_ISARETI
    etkiler = {iz.etki for iz in satir.izler}
    temel = next((ISARET[e] for e in ("yeni_satir", "yerine", "metin", "siparis", "ek")
                  if e in etkiler), "")
    kiyas = [iz.kiyas for iz in satir.izler if iz.etki == "sayisal"]
    if not kiyas:
        return temel
    return temel + KIYAS_ISARETI.get(kiyas_birlestir(kiyas), "")


# ── önizlemede düzeltme (Plan 5c-3) ─────────────────────────────────
# karakteristik düzeltilmez: satır hedefinin anahtarıdır (5c-3 doğrulama YÜKSEK-1, V-5c3-7). Kod partisi I
# (V-ON-13): masaüstü «Hücreyi düzelt» ve tablet sunucusu ortak kullanır (Qt'siz; önce app/itp_page.py'deydi)
DUZELTME_SUTUNLARI = ("kabul", "frekans", "sorumlu", "kayit", "denetim", "denetim_ucuncu",
                      "denetim_musteri")


def duzeltme_sutunlari(format, kp_sutunlari=False):
    """KP Excel'inde müşteri (Company) denetim sütunu varsayılan yok: KP'de seçenek gösterilmez;
    sipariş başına «Denetim kodları…» ile iki sütun eklenmişse (kp_sutunlari) gösterilir (V-3P-6)."""
    return tuple(s for s in DUZELTME_SUTUNLARI
                 if not (format == "KP" and s == "denetim_musteri" and not kp_sutunlari))


class DuzeltmeHatasi(ValueError):
    """Hücre düzeltmesi geçersiz; mesaj kullanıcıya gösterilir (masaüstü pencere, tablet 400)."""


TABLO_YER_TUTUCU = N_("Metinde «[tablo]» yer tutucusu var: tablo bu metinle değişir. Yer tutucuyu "
                      "silip yerine yazılacak metni girin.")


def duzeltme_sonucu(sutun, metin, ilk, yok=False, zaten_yok=False):
    """«Hücreyi düzelt» kuralı (masaüstü HucreDuzeltDialog ve tablet sunucusu ortak; V-ON-13).
    metin: yazılan; ilk: başlangıç metni (bu hücrenin önceki düzeltmesi, yoksa hucre_metni);
    yok: «Denetim yok» işaretli (yalnız denetim kodu sütunları); zaten_yok: hücrede açık boş istisna
    zaten var. Döner: None (değişiklik yok, düzeltme yazılmaz) ya da yazılacak metin ("" = «Denetim
    yok»; denetim kodu V-3P-4 tek biçime çevrilir). Geçersizde DuzeltmeHatasi."""
    denetim = sutun in DK.DENETIM_SUTUNLARI
    if yok:
        if not denetim:
            raise DuzeltmeHatasi(_("«Denetim yok» yalnız 3rd Party ve müşteri denetimi sütunlarında "
                                   "seçilir."))
        return None if zaten_yok else ""
    metin = metin.strip()
    if metin and denetim:
        try:
            metin = DK.normalle(metin)              # V-3P-3/4: lejant kodları, tek biçim
        except DK.KodHatasi as e:
            raise DuzeltmeHatasi(str(e)) from None
    if metin == ilk.strip():                        # değişiklik yok: düzeltme yazılmaz (ORTA-3)
        return None
    duzeltme_metni_kontrol(metin)
    return metin


def duzeltme_metni_kontrol(metin):
    """Düzeltme metninin içerik kuralı (tek yer: `duzeltme_sonucu` ve tablet kayıt yolu ortak):
    kırpılmış metin boş olamaz, «[tablo]» yer tutucusu içeremez. Geçersizde DuzeltmeHatasi."""
    metin = metin.strip()
    if not metin:
        raise DuzeltmeHatasi(_("Metin boş. Düzeltmeyi silmek için «Düzeltmeyi kaldır»."))
    if "[tablo]" in metin or "[table]" in metin:    # D-1: belge dili arayüz dilinden bağımsız
        raise DuzeltmeHatasi(_(TABLO_YER_TUTUCU))


def duzeltme_girdileri_kontrol(yeni, eski):
    """Kayıt yolunda (tablet PUT / POST) hedefli hücre düzeltmelerinin içerik kuralı: eski kayıtta
    OLMAYAN ya da değişen girdiler `duzeltme_metni_kontrol`den geçer (en az bir dilde metin);
    açık «Denetim yok» (yok: True) ve eskiden beri kayıtlı değişmemiş girdiler muaf (eski
    kayıtlar açılıp kaydedilebilmeli). Yapı kayit._siparis_ozel_kontrol'de denetlenmiştir."""
    for o in yeni:
        if (o.get("madde") is not None or "satir" not in o or o.get("sutun") not in DUZELTME_SUTUNLARI
                or o.get("yok") is True or o in eski):
            continue
        metinler = [m for m in o["metin"].values() if m.strip()]
        if not metinler:
            duzeltme_metni_kontrol("")
        for m in metinler:
            duzeltme_metni_kontrol(m)


def satir_hedefi(dokuman, bi, si):
    """Önizlemedeki satırın kalıcı hedefi (V-5c3-2): (kontrol, karakteristik, sıra). Karakteristik
    kalem etiketiyle birlikte (kalem silinince düzeltme başka kaleme kaymasın; doğrulama ORTA-1);
    sıra = aynı kontrol ve karakteristikteki satırlardan kaçıncısı (0'dan)."""
    hedef = dokuman.bolumler[bi].satirlar[si]
    kok = hedef.karakteristik
    sira = 0
    for b_i, b in enumerate(dokuman.bolumler):
        for s_i, s in enumerate(b.satirlar):
            if (b_i, s_i) == (bi, si):
                return hedef.kontrol, kok, sira
            if s.kontrol == hedef.kontrol and s.karakteristik == kok:
                sira += 1
    raise IndexError((bi, si))


def hucre_metni(satir, sutun):
    """Düzeltme penceresinin başlangıç metni; kabulde atıf parçası hariç (V-5c3-4)."""
    if sutun == "kabul":
        govde, __ = _ayir(satir.kabul)
        return "\n".join(p.metin if isinstance(p, Metin) else _("[tablo]")
                         if isinstance(p, KalemTablosu) else f"[{p.etiket}]" for p in govde)
    if sutun in DK.DENETIM_SUTUNLARI:
        return getattr(satir.denetim, DK.ALANLAR[sutun])
    return satir.denetim.firma if sutun == "denetim" else getattr(satir, sutun)


def denetim_ozeti(satir, format, kp_sutunlari=False):
    """Önizleme ağacının Denetim sütunu (V-3P-9): ITP "Firma · 3rd Party · Müşteri" (boş "—"),
    KP yalnız 3rd Party (KP Excel'inde yalnız o basılır); KP'de iki sütun eklenmişse (V-3P-6)
    "3rd Party · Müşteri"."""
    d = satir.denetim
    if format == "KP":
        if kp_sutunlari:
            return " · ".join(x or "—" for x in (d.ucuncu_taraf, d.musteri))
        return d.ucuncu_taraf
    return " · ".join(x or "—" for x in (d.firma, d.ucuncu_taraf, d.musteri))


def _ayni_hedef(o, hedef, sutun):
    return (o.get("madde") is None and o.get("satir") is not None and o["sutun"] == sutun
            and (o["kontrol"], o["satir"], o.get("sira")) == hedef)


def duzeltme_bul(siparis_ozel, hedef, sutun):
    return next((o for o in siparis_ozel if _ayni_hedef(o, hedef, sutun)), None)


def duzeltme_yaz(siparis_ozel, hedef, sutun, dil, metin):
    """Aynı hedef ve sütunun önceki düzeltmesi atılır; metin None ise yalnız silinir. Diğer dil
    boş bırakılır (değişen metnin eski çevirisi geçersiz; gerekirse sorulur); denetim kodu dil
    bağımsızdır, iki dile aynen yazılır (V-3P-7)."""
    kalan = [o for o in siparis_ozel if not _ayni_hedef(o, hedef, sutun)]
    if metin is None:
        return kalan
    kontrol, kok, sira = hedef
    diger = "en" if dil == "tr" else "tr"
    denetim = sutun in DK.DENETIM_SUTUNLARI
    diger_metin = metin if denetim else ""
    o = {"kontrol": kontrol, "sutun": sutun, "metin": {dil: metin, diger: diger_metin},
         "kaynak": "siparis", "madde": None, "satir": kok, "sira": sira}
    if denetim and metin == "":       # açık «Denetim yok»: varsayılanı uygulama (kullanıcı kararı 2026-12-07)
        o["yok"] = True
    return kalan + [o]
