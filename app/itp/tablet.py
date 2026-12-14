# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Tablet için salt okunur ITP/KP görünümü (Plan 5d-1;
spec docs/superpowers/specs/2026-11-10-itp-plan5d1-tablet-salt-okunur-design.md).

Qt'siz ve sunucusuz: app/sunucu.py yalnız çağırır. Kayda yazmaz. Doküman masaüstüyle aynı
kuraldan gelir (kayit.dokuman_uret): kilitli revizyon anlık görüntüsünden, taslak yeniden
oluşturularak. Excel yalnız müşteriye gitmiş halden üretilir: kilitlide `goruntu`, taslakta
`son_aktarim` (V-5d1-3)."""
import re
import tempfile
from pathlib import Path

from app.itp import goruntu, kayit
from app.itp.aralik import EslesmeHatasi
from app.itp.dokuman import Dokuman, ElleGirilecek, KalemTablosu, Metin
from app.itp.excel import excel_yaz
from app.itp.olustur import SABLON_GORUNEN, SABLONLAR, sablon_modulu
from app.itp.onizleme import sayfa_modeli
from app.itp import denetim_kodu as DK
from app.itp.sartname import _SATIR_ADI
from app.itp.siparis_secim import (NOT_ADI, duzeltme_bul, duzeltme_sutunlari, hucre_metni, isaret,
                                   iz_metni, satir_hedefi, secim_ozeti)
from app.itp.uygula import UygulamaHatasi
from app.itp.yer_tutucu import SablonHatasi
from app.search_utils import matches_query
from app.dil import _

_GUVENSIZ = re.compile(r"[^A-Za-z0-9_.-]")


class ExcelYok(Exception):
    """İndirilebilecek (müşteriye gitmiş) Excel yok; mesaj kullanıcıya gösterilir."""


class KayitBozuk(Exception):
    """Kaydın alanı eksik ya da yanlış türde (veritabanı elle bozulmuş); mesaj gösterilir."""


_BOZUK = (KeyError, TypeError, AttributeError)   # eksik alan / yanlış tür


def _format(sablon):
    return sablon_modulu(sablon).FORMAT if sablon in SABLONLAR else ""


def ozet(k, musteriler=None):
    """Liste satırı. k: veritabanı kaydı + "_id". Büyük alanlar (goruntu, son_aktarim) gitmez.
    musteriler: id → {"ad"} (V-M-14): "musteri" kartın GÜNCEL adı, "musteri_belgede" kayıttaki ad
    kopyası güncel addan farklıysa o kopya ("" = fark yok). Müşteri kartının iletişim bilgisi ağa
    ÇIKMAZ (V-M-8): çağıran yalnız ad geçirir, buradan da yalnız ad alınır."""
    b = k["baslik"]
    if not isinstance(k["kalemler"], list):      # D-D2: metin / sözlük len'i olsa da bozuk
        raise TypeError("kalemler liste olmalı")       # iç istisna; kullanıcıya KayitBozuk gider
    ad, belgede = kayit.musteri_gorunen(k, musteriler or {})
    return {"_id": k["_id"], "no": k["no"], "rev": k["rev"], "rev_sira": k["rev_sira"],
            "durum": k["durum"], "durum_metni": kayit.durum_metni(k),
            "sablon": k["sablon"], "format": _format(k["sablon"]),
            "sablon_adi": _(SABLON_GORUNEN[k["sablon"]]) if k["sablon"] in SABLON_GORUNEN else k["sablon"],
            "musteri": ad, "musteri_belgede": belgede.strip() if isinstance(belgede, str) else (belgede or ""),
            "proje": b.get("proje", ""),
            "siparis_no": b.get("siparis_no", ""), "tarih": b.get("tarih", ""),
            "kalem_sayisi": len(k["kalemler"]),
            "excel": bool(k["goruntu"] if kayit.kilitli(k) else k["son_aktarim"])}


def _bozuk_ozet(k):
    return {"_id": k.get("_id"), "no": str(k.get("no") or "?"), "rev": str(k.get("rev") or ""),
            "rev_sira": 0, "durum": "bozuk", "durum_metni": _("Kayıt bozuk"), "sablon": "", "sablon_adi": "",
            "format": "", "musteri": "", "musteri_belgede": "", "proje": "", "siparis_no": "", "tarih": "",
            "kalem_sayisi": 0, "excel": False}


def liste(kayitlar, q="", musteriler=None):
    """Bozuk kayıt listeyi düşürmez: "bozuk" durumuyla görünür (doğrulama DÜŞÜK-1). Arama güncel
    ve belgedeki müşteri adını da kapsar."""
    out = []
    for k in kayitlar:
        try:
            out.append(ozet(k, musteriler))
        except _BOZUK:
            out.append(_bozuk_ozet(k))
    # str(): metin olmayan alanlı bozuk kayıt aramayı düşürmez (Antigravity 5d1-VK BULGU-04)
    return [o for o in out if matches_query(q, *(str(o[a]) for a in (
        "no", "rev", "musteri", "musteri_belgede", "proje", "siparis_no")))]


def _parca(p):
    if isinstance(p, Metin):
        return {"tur": "metin", "metin": p.metin}
    if isinstance(p, ElleGirilecek):
        return {"tur": "elle", "metin": p.etiket}
    if isinstance(p, KalemTablosu):
        return {"tur": "tablo", "basliklar": [str(x) for x in p.basliklar],
                "satirlar": [[str(x) for x in s] for s in p.satirlar]}
    raise TypeError(_("tanımsız kabul parçası {p!r}").format(p=p))


def _satir(d, bi, si, s, siparis_ozel, sutunlar):
    out = {"no": s.no, "isaret": isaret(s), "aktivite": s.aktivite,
           "karakteristik": s.karakteristik, "spec": s.spec, "sorumlu": s.sorumlu,
           "frekans": s.frekans, "kayit": s.kayit,
           "denetim": [s.denetim.firma, s.denetim.ucuncu_taraf, s.denetim.musteri],
           "uygulanmaz": s.uygulanmaz, "izler": [iz_metni(iz) for iz in s.izler],
           "kabul": [_parca(p) for p in s.kabul]}
    if siparis_ozel is not None and not s.uygulanmaz:   # V-ON-13: «Hücreyi düzelt» penceresinin verisi
        yer = satir_hedefi(d, bi, si)
        out["duzeltme"] = {
            c: {"ilk": hucre_metni(s, c),
                "mevcut": None if (o := duzeltme_bul(siparis_ozel, yer, c)) is None
                else o["metin"].get(d.dil, "")} for c in sutunlar}
    return out


def onizleme(d, siparis_ozel=None):
    """Dokuman → tablet önizlemesi (masaüstü ağacının karşılığı; V-5d1-5). siparis_ozel verilirse
    (düzenleyici, V-ON-13) her uygulanır satırda düzeltilebilir sütunların başlangıç metni ve önceki
    düzeltmesi; düzeltme sütunları (isteğin dilinde etiketle) ve denetim kodu ipucu da gelir."""
    sutunlar = duzeltme_sutunlari(d.format, d.kp_denetim_sutunlari)
    out = {
        "bolumler": [{"no": b.no, "baslik": b.baslik, "satirlar": [
            _satir(d, bi, si, s, siparis_ozel, sutunlar) for si, s in enumerate(b.satirlar)]}
            for bi, b in enumerate(d.bolumler)],
        "notlar": [{"tur": n.tur, "tur_adi": _(NOT_ADI.get(n.tur, n.tur)), "metin": n.metin}
                   for n in d.notlar],
        "elle": list(d.elle_girilecekler())}
    if siparis_ozel is not None:
        out["duzeltme_sutunlari"] = [[c, _(_SATIR_ADI[c])] for c in sutunlar]
        out["kod_ipucu"] = DK.ipucu()
        out["denetim_sutunlari"] = list(DK.DENETIM_SUTUNLARI)
    return out


def sayfalar(d, firma):
    """(sayfa önizlemesi, hata mesajı) — kod partisi I (V-5d2-7 = V-ON-14, V-ON-10, V-ON-2).
    Excel üretilemezse (görünmez karakter, firma adı, bozuk logo, içi bozuk görüntü) sayfalar None,
    mesaj gösterilir; istemci kart önizlemesini yine gösterir (sessiz boş yok)."""
    try:
        return sayfa_modeli(d, firma), None
    except ValueError as e:
        return None, str(e)
    except _BOZUK:
        return None, _("Kayıt ya da anlık görüntü bozuk; önizleme oluşturulamadı.")


def detay(k, firma_adi, sartname_kayitlari, musteriler=None, ekstruzyon=None, firma=None):
    """Özet + başlık, kalemler, şartname seçimi özeti, önizleme. Önizleme üretilemezse kayıt
    bilgileri yine döner; "onizleme" None, "onizleme_hatasi" gösterilecek mesaj (sessiz boş yok).
    firma (app.firma.Firma) verilirse en son sürümün sayfa önizlemesi de gelir (kod partisi I,
    V-5d2-7 = V-ON-14: taslakta güncel girdiler, kilitli revizyonda anlık görüntü)."""
    try:
        out = dict(ozet(k, musteriler), baslik=k["baslik"], kalemler=k["kalemler"],
                   sartnameler=secim_ozeti(k.get("sartnameler", []), sartname_kayitlari),
                   onizleme=None, onizleme_hatasi=None, sayfalar=None, sayfa_hatasi=None)
    except _BOZUK:
        raise KayitBozuk(_("Kayıt bozuk; masaüstü programdan kontrol edin.")) from None
    d = None
    try:
        d = kayit.dokuman_uret(k, firma_adi, sartname_kayitlari, musteriler, ekstruzyon)
        out["onizleme"] = onizleme(d)
    except (UygulamaHatasi, EslesmeHatasi, SablonHatasi, goruntu.GoruntuHatasi, ValueError) as e:
        out["onizleme_hatasi"] = str(e)
    except _BOZUK:        # eksik kalem / başlık alanı, içi bozuk görüntü (doğrulama DÜŞÜK-2)
        out["onizleme"] = None
        out["onizleme_hatasi"] = _("Kayıt ya da anlık görüntü bozuk; önizleme oluşturulamadı.")
    if firma is not None:
        if out["onizleme"] is None:
            out["sayfa_hatasi"] = out["onizleme_hatasi"]
        else:
            out["sayfalar"], out["sayfa_hatasi"] = sayfalar(d, firma)
    return out


def dosya_adi(k):
    """Doküman no + rev; yalnız [A-Za-z0-9_.-] (HTTP başlığına ve dosya sistemine güvenli)."""
    ad = (f"{_GUVENSIZ.sub('-', k['no'].strip())[:80]}"
          f"_Rev{_GUVENSIZ.sub('-', k['rev'].strip())[:20]}")
    return f"{ad.strip('.') or 'ITP'}.xlsx"


def excel(k, firma):
    """(dosya adı, .xlsx baytları). firma: app.firma.Firma (logo; eski görüntüde ad)."""
    bozuk = KayitBozuk(_("Kayıt bozuk; masaüstü programdan kontrol edin."))
    try:
        kilitli = kayit.kilitli(k)
        kaynak = k["goruntu"] if kilitli else k["son_aktarim"]
        ad = dosya_adi(k)
    except _BOZUK:
        raise bozuk from None
    if not kaynak and kilitli:
        raise ExcelYok(_("Kilitli revizyonun anlık görüntüsü yok; Excel üretilemez."))
    if not kaynak:
        raise ExcelYok(_("Bu taslak henüz Excel'e aktarılmamış. Tabletten yalnız müşteriye giden "
                         "son aktarım indirilir; önce masaüstü programdan Excel'e aktarın."))
    try:
        d = goruntu.oku(kaynak)
    except _BOZUK:          # {"__tur": [...]} gibi tür bozukluğu (Antigravity 5d1-VK BULGU-05)
        raise bozuk from None
    if not isinstance(d, Dokuman):
        raise goruntu.GoruntuHatasi(_("Kayıtlı anlık görüntü bozuk; Excel üretilemez."))
    with tempfile.TemporaryDirectory(prefix="kalite-itp-") as klasor:
        try:
            yol = excel_yaz(d, Path(klasor) / "cikti.xlsx", firma)
        except _BOZUK:          # türü Dokuman ama içi bozuk görüntü
            raise bozuk from None
        return ad, yol.read_bytes()
