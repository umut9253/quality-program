# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Firma kimliği (ad + logo): kalite.db `ayarlar` tablosu (şema 6, 2026-11-02).

Her firma kendi kurulumunu kullanır; firma adı ve logo yerel veritabanında durur, yedeğe
girer, yalnız Yönetici değiştirir (spec F1). Qt'siz: masaüstü ve tablet sunucusu aynı kodu
kullanır. Firma adı boşsa belge üretilmez (F4); logo isteğe bağlıdır.

Firma üretim yöntemleri (V-P7-6 kararı 2026-12-02): aynı tabloda `uretim_yontemleri` kaydı
(JSON, ör. {"ekstruzyon": "sarma"}); kayıt yoksa varsayılan (sarma). Şema değişmez.
"""
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from .dil import N_, _
from .itp.dokuman import EKSTRUZYON_VARSAYILAN, EKSTRUZYON_YONTEMLERI

LOGO_EN_BUYUK = 1_000_000   # bayt
AD_YOK = N_("Firma adı ayarlanmamış. Yönetici: YÖNETİM → Firma Bilgileri.")
_IMZALAR = ((b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpeg"))


@dataclass(frozen=True)
class Firma:
    ad: str
    logo: bytes | None = None
    ekstruzyon: str = EKSTRUZYON_VARSAYILAN   # V-P7-6: firmanın ekstrüzyon yöntemi (sarma / hortum)


def ad_dogrula(ad):
    """Belgeye girecek firma adı; boşsa ValueError (sessiz yer tutucu yok)."""
    ad = (ad or "").strip()
    if not ad:
        raise ValueError(_(AD_YOK))
    return ad


def logo_turu(veri):
    if len(veri) > LOGO_EN_BUYUK:
        raise ValueError(_("Logo en çok {d} KB olabilir ({d2} KB).").format(d=LOGO_EN_BUYUK // 1000, d2=len(veri) // 1000))
    for imza, tur in _IMZALAR:
        if veri.startswith(imza):
            return tur
    raise ValueError(_("Logo PNG ya da JPEG olmalı."))


def sema_kur(c):
    c.execute("CREATE TABLE IF NOT EXISTS ayarlar (anahtar TEXT PRIMARY KEY, deger BLOB)")


def ekstruzyon_dogrula(yontem):
    if yontem not in EKSTRUZYON_YONTEMLERI:
        raise ValueError(_("Ekstrüzyon yöntemi tanımsız: {y} (seçenekler: {s})").format(
            y=yontem, s=", ".join(EKSTRUZYON_YONTEMLERI)))
    return yontem


def _uretim_oku(deger):
    """`uretim_yontemleri` kaydı → ekstrüzyon yöntemi; kayıt yoksa varsayılan. Bozuksa anlaşılır
    hata (sessiz varsayılan yok: belge yanlış yöntemle üretilmesin)."""
    if deger is None:
        return EKSTRUZYON_VARSAYILAN
    try:
        u = json.loads(deger)
        return ekstruzyon_dogrula(u["ekstruzyon"])
    except (ValueError, TypeError, KeyError) as e:
        raise ValueError(_("Firma üretim yöntemleri kaydı okunamadı ({e}). Yönetici: YÖNETİM → "
                           "Firma Bilgileri'nden yeniden kaydedin.").format(e=e)) from None


def oku_gevsek(c):
    """(Firma, uyarı): `uretim_yontemleri` bozuksa yöntem varsayılana düşer ve uyarı metni döner
    (yoksa None). Yalnız düzeltme yolu (Firma Bilgileri sayfası, `yaz`) içindir; belge üretimi
    `oku` kullanır ve bozukta hata alır."""
    d = dict(c.execute("SELECT anahtar, deger FROM ayarlar WHERE anahtar IN "
                       "('firma_adi', 'firma_logo', 'uretim_yontemleri')").fetchall())
    logo = d.get("firma_logo")
    uyari = None
    try:
        yontem = _uretim_oku(d.get("uretim_yontemleri"))
    except ValueError as e:
        yontem, uyari = EKSTRUZYON_VARSAYILAN, str(e)
    return Firma(d.get("firma_adi") or "", bytes(logo) if logo else None, yontem), uyari


def oku(c):
    f, uyari = oku_gevsek(c)
    if uyari:
        raise ValueError(uyari)
    return f


def _ozet(f, uretim=False):
    """Değişiklik kaydı: logonun baytı değil, boyutu ve özeti. uretim: üretim yöntemi değiştiyse
    o da yazılır (değişmediyse kayıt eski biçimde kalır)."""
    o = {"firma_adi": f.ad, "firma_logo": None if f.logo is None else
         {"bayt": len(f.logo), "sha256": hashlib.sha256(f.logo).hexdigest()}}
    if uretim:
        o["uretim_yontemleri"] = {"ekstruzyon": f.ekstruzyon}
    return o


def yaz(c, ad, logo, beklenen, kim, kaynak, ekstruzyon=None):
    """Tek işlem: okunan değer `beklenen` değilse (başka oturum değiştirdi) CakismaHatasi.
    ekstruzyon None → kayıtlı yöntem korunur."""
    from .database import CakismaHatasi   # geç: database bu modülü içe aktarıyor
    ad = (ad or "").strip()
    if logo is not None:
        logo_turu(logo)
    if ekstruzyon is not None:
        ekstruzyon_dogrula(ekstruzyon)
    with c:
        c.execute("BEGIN IMMEDIATE")
        once, bozuk = oku_gevsek(c)     # bozuk üretim kaydı yazmayı engellemez: yazma onu düzeltir
        if once != beklenen:
            raise CakismaHatasi(_("Firma bilgileri siz düzenlerken başka bir oturumda "
                                "değiştirildi; güncel hali yüklendi."))
        yeni = Firma(ad, logo, once.ekstruzyon if ekstruzyon is None else ekstruzyon)
        tamir = bool(bozuk) and ekstruzyon is not None   # bozuk kayıt geçerli yöntemle yeniden yazılır
        if yeni == once and not tamir:
            return
        c.execute("INSERT OR REPLACE INTO ayarlar VALUES ('firma_adi', ?)", (ad,))
        c.execute("INSERT OR REPLACE INTO ayarlar VALUES ('firma_logo', ?)", (logo,))
        if yeni.ekstruzyon != once.ekstruzyon or tamir:   # varsayılan kurulumda kayıt yazılmaz
            c.execute("INSERT OR REPLACE INTO ayarlar VALUES ('uretim_yontemleri', ?)",
                      (json.dumps({"ekstruzyon": yeni.ekstruzyon}),))
        c.execute("INSERT INTO degisiklikler (zaman, kullanici, kaynak, bolum, kayit_id, "
                  "kayit_no, islem, once, sonra) VALUES (?, ?, ?, 'ayarlar', 0, "
                  "'Firma bilgileri', 'guncelle', ?, ?)",
                  (datetime.now().isoformat(timespec="seconds"), kim, kaynak,
                   json.dumps(_ozet(once, yeni.ekstruzyon != once.ekstruzyon), ensure_ascii=False),
                   json.dumps(_ozet(yeni, yeni.ekstruzyon != once.ekstruzyon),
                              ensure_ascii=False)))
