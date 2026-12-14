# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""3rd Party / müşteri (Company) denetim kodları (spec 2026-12-01 §4; V-3P-3/4).

Qt'siz. Kod kümesi excel.LEJANT_KODLAR ile aynıdır (testle sabit). Birleşik değer sabit sırayla
"/" ile yazılır ("W/R"; V-3P-4 kullanıcı kararı 2026-12-02; öncesi ", " idi); yüzdeli kod
"W x 10%" biçimindedir. Sipariş geneli varsayılan + KP sütun anahtarı: "denetim_ayar" girdisi
(V-3P-1 d, V-3P-6)."""
import re

from app.dil import _

DENETIM_SUTUNLARI = ("denetim_ucuncu", "denetim_musteri")
ALANLAR = {"denetim_ucuncu": "ucuncu_taraf", "denetim_musteri": "musteri"}
AYAR_SUTUN = "denetim_ayar"
AYRAC = "/"
ESKI_AYRAC = ", "      # V-3P-4 öncesi yazım: kaydedilmiş değer okunur, olduğu gibi basılır
KODLAR = ("H", "W", "SW", "R", "C", "I")
YUZDELI = ("W", "I")
_YUZDE = re.compile(r"(W|I) ?[X×] ?(?:(\d{1,3}) ?%|% ?(\d{1,3}))")


class KodHatasi(ValueError):
    pass


def ipucu():
    return _("Geçerli kodlar: {kodlar}. Birden çok kod eğik çizgiyle («W/R»); yüzde: «W x 10%».").format(
        kodlar=", ".join(KODLAR))


def normalle(metin):
    parcalar = [p.strip() for p in re.split(r"[,/;\n]", metin or "") if p.strip()]
    if not parcalar:
        raise KodHatasi(_("Denetim kodu boş."))
    bulunan = {}
    for p in parcalar:
        u = re.sub(r"\s+", " ", p.replace("İ", "I").upper())   # Türkçe klavye: "İ".upper() == "İ"
        if u in KODLAR:
            kod, yazim = u, u
        else:
            m = _YUZDE.fullmatch(u)
            if m is None:
                raise KodHatasi(_("Geçersiz denetim kodu: «{k}». Geçerli kodlar: {kodlar}; "
                                  "yüzde: «W x 10%».").format(k=p, kodlar=", ".join(KODLAR)))
            n = int(m.group(2) or m.group(3))
            if not 1 <= n <= 100:
                raise KodHatasi(_("Yüzde 1 ile 100 arasında olmalı: «{k}».").format(k=p))
            kod, yazim = m.group(1), f"{m.group(1)} x {n}%"
        if kod in bulunan:
            raise KodHatasi(_("«{k}» kodu birden çok kez yazılmış.").format(k=kod))
        bulunan[kod] = yazim
    return AYRAC.join(bulunan[k] for k in KODLAR if k in bulunan)


def gecerli(metin):
    if not isinstance(metin, str) or not metin:
        return False
    try:
        n = normalle(metin)
    except KodHatasi:
        return False
    return metin in (n, n.replace(AYRAC, ESKI_AYRAC))


def ayar_gecerli(o):
    """siparis_ozel'deki denetim_ayar girdisi: tam bu anahtarlar; kodlar "" ya da geçerli."""
    return (isinstance(o, dict) and o.get("sutun") == AYAR_SUTUN and o.get("madde") is None
            and o.get("kaynak") == "siparis"
            and set(o) == {"sutun", "kaynak", "madde", "ucuncu", "musteri", "kp_sutunlar"}
            and isinstance(o["kp_sutunlar"], bool)
            and all(isinstance(o[a], str) and (o[a] == "" or gecerli(o[a]))
                    for a in ("ucuncu", "musteri")))


def ayar_oku(siparis_ozel):
    """(3rd Party kodu, müşteri kodu, KP sütunları açık mı) ya da girdi yoksa None."""
    for o in siparis_ozel:
        if isinstance(o, dict) and o.get("sutun") == AYAR_SUTUN:
            return o["ucuncu"], o["musteri"], o["kp_sutunlar"]
    return None


def ayar_yaz(siparis_ozel, ucuncu, musteri, kp_sutunlar):
    """Girdiyi değiştirir (listeyi yeniden kurar); hepsi boş / kapalıysa girdi yazılmaz. Kodlar
    normalleşir; geçersiz kod KodHatasi."""
    ucuncu = normalle(ucuncu) if (ucuncu or "").strip() else ""
    musteri = normalle(musteri) if (musteri or "").strip() else ""
    kalan = [o for o in siparis_ozel if not (isinstance(o, dict) and o.get("sutun") == AYAR_SUTUN)]
    if ucuncu or musteri or kp_sutunlar:
        kalan.append({"sutun": AYAR_SUTUN, "kaynak": "siparis", "madde": None, "ucuncu": ucuncu,
                      "musteri": musteri, "kp_sutunlar": bool(kp_sutunlar)})
    return kalan
