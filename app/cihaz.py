# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Tablet cihaz eşleme (spec 2026-11-26). Qt'siz: masaüstü (Cihazlar sayfası, onay penceresi) ve
tablet sunucusu aynı kuralları kullanır; tablo `cihazlar` (kimlik.sema_kur, şema 9).

- Eşleme = (kullanıcı, cihaz anahtarının SHA-256 özeti). Anahtarı tablet üretir ve saklar; sunucuya
  yalnız girişte gelir, veritabanına düz metin yazılmaz (bekleme jetonu da yalnız özetle).
- Doğru şifreden sonra: onaylı ve son 30 günde kullanılmış eşleme → oturum açılır; aksi halde talep
  (`bekliyor`) açılır: 6 haneli kod + 10 dk geçerli bekleme jetonu. Kullanıcı başına en çok 5 bekleyen
  talep (en eskisi silinir).
- Talep seli (V-CE-18, varsayım 2026-11-26): kullanıcı başına yeni talep (yeni kod) en erken
  TALEP_ARALIGI_SN arayla; daha erken doğru şifreli girişte aynı cihazın bekleyen talebi aynen döner (aynı
  kod ve süre, yeni bekleme jetonu; masaüstünde yeni pencere açılmaz), başka cihaz bekletilir. Reddedilen
  (kullanıcı, cihaz) RET_BEKLEME_SN boyunca yeni talep açamaz.
- Onay / ret yalnız Yönetici (yetki çağıranda denetlenir; kimlik.py düzeni); talep hâlâ bekliyor, süresi
  dolmamış ve kod aynıysa yazılır. Tüm yazmalar tek işlemde, `BEGIN IMMEDIATE` altında (iki Yönetici aynı
  anda karar verirse yalnız biri yazar).
- Tablet API'siyle karar veren Yönetici kendi talebine karar veremez (V-CE-17, varsayım 2026-11-26):
  kendi yeni cihazını yalnız masaüstünden (ya da başka bir Yönetici) onaylar.
- Kaldırma: eşleme ve o cihazın oturumları (`oturumlar.cihaz = "cihaz:<id>"`) silinir.
- Her talep / karar / kaldırma güvenlik kaydına (`kimlik._olay`) düşer; anahtar ve jeton yazılmaz.

Kod partisi C (2026-12-04, kullanıcı kararları 2026-12-02):
- V-CE-15: Yönetici kendi talebini yalnız masaüstünden onaylar (tablet API'sinde KendiTalebi).
- V-CE-27: talebi açan cihazdan (kararı verenin oturum cihazının anahtar özeti talebinkine eşit)
  karar verilemez (AyniCihaz). Tablet kararı, kararı verenin kendi onaylı cihazı belirlenemezse yazılmaz.
- V-CE-22 D-5: karar yazılmadan önce kararı verenin GÜNCEL rolü kilit altında okunur (etkin, kalıcı
  kilitsiz Yönetici değilse KararYetkisiYok); masaüstünde rol düşünce yetki anında düşer.
- V-CE-22 D-3: tablette 202 alan giriş "giris" değil "giris_onay_bekliyor"; 429 "giris_bekletildi";
  "giris" yalnız oturum gerçekten açılınca (onaylı cihaz ya da onaydan sonra yoklama) yazılır.
- V-CE-22 D-4: tablette Vazgeç → bekleme_iptal (talep düşer; talep aralığı sıfırlanmaz).
- V-CE-28: giris_sonrasi kilit altında şifre özetini (ve hesabın etkin / kilitsiz olduğunu) yeniden
  karşılaştırır; arada şifre sıfırlandıysa GirisGecersiz.
- V-CE-29: kullanıcının cihaz satırlarındaki gelecekteki zaman damgaları (saat geri alınmış) şimdiye
  kırpılır ve kalıcı yazılır: ret beklemesi / talep aralığı RET_BEKLEME_SN / TALEP_ARALIGI_SN'yi aşmaz.
"""
import hashlib
import hmac
import re
import secrets
import time

from . import kimlik as K
from .dil import _

BEKLIYOR, ONAYLI, REDDEDILDI = "bekliyor", "onayli", "reddedildi"
ONAY_OMRU = 30 * 86400          # sn: bu süre kullanılmayan onaylı cihaz yeniden onay ister
BEKLEME_SN = 600                # sn: talebin (bekleme jetonunun) ömrü
EN_FAZLA_TALEP = 5              # kullanıcı başına bekleyen talep
AD_SINIRI = 80                  # tabletin kendi tanımı (ör. "Android · Chrome")
TALEP_ARALIGI_SN = 60           # sn: kullanıcı başına iki yeni talep arası en az (V-CE-18 a)
RET_BEKLEME_SN = 15 * 60        # sn: reddedilen (kullanıcı, cihaz) bu süre yeni talep açamaz (V-CE-18 b)
_ANAHTAR = re.compile(r"[A-Za-z0-9_-]{16,128}")   # base64url


class CihazHatasi(K.KimlikHatasi):
    """Cihaz eşleme işlemi yapılamadı (anlamlı mesajla)."""


class TalepYok(CihazHatasi):
    pass


class TalepSuresiDoldu(CihazHatasi):
    pass


class KodUyusmuyor(CihazHatasi):
    pass


class TalepBekle(CihazHatasi):
    """Yeni talep şimdilik açılamaz (V-CE-18). kalan_sn: yeniden denemeye kalan süre."""

    def __init__(self, mesaj, kalan_sn):
        super().__init__(mesaj)
        self.kalan_sn = kalan_sn


class KendiTalebi(CihazHatasi):
    """Yönetici kendi talebine tablet API'siyle karar veremez (V-CE-15)."""


class KararYetkisiYok(CihazHatasi):
    """Kararı veren şu anda etkin bir Yönetici değil ya da (tablette) kendi onaylı cihazı yok (D-5)."""


class AyniCihaz(KararYetkisiYok):
    """Talep, kararı vermeye çalışan cihazın kendisinden açılmış (V-CE-27)."""


class GirisGecersiz(CihazHatasi):
    """Şifre doğrulamasından sonra şifre değişti / hesap devre dışı ya da kilitli (V-CE-28)."""


class KararVerilmis(CihazHatasi):
    """Başka bir Yönetici önce karar verdi. durum: 'onayli' / 'reddedildi'."""

    def __init__(self, mesaj, durum):
        super().__init__(mesaj)
        self.durum = durum


def anahtar_gecerli(anahtar):
    return isinstance(anahtar, str) and _ANAHTAR.fullmatch(anahtar) is not None


def _ozet(deger):
    return hashlib.sha256(deger.encode("utf-8")).hexdigest()


def oturum_etiketi(cihaz_id):
    return f"cihaz:{cihaz_id}"


def kod_goster(kod):
    """"482913" → "482 913" (iki ekranda karşılaştırması kolay)."""
    return f"{kod[:3]} {kod[3:]}" if len(kod) == 6 else kod


# Cihaz adında izinli karakterler (harf ve rakamlar ayrıca): < > & " ' ` yok. Ad masaüstünde Qt
# metinlerine girer; etiket karakteri taşırsa QMessageBox metni zengin metin sanar (UNC <img> ile
# Yöneticinin Windows kimlik özeti sızabilir; doğrulama Y-1, 2026-11-26).
AD_IZINLI = set(" .,-_()/·:+#")


def _ad_temizle(ad):
    ad = "".join(ch for ch in (ad if isinstance(ad, str) else "") if ch.isalnum() or ch in AD_IZINLI)
    return " ".join(ad.split())[:AD_SINIRI]


def _taze(son_kullanim, onay_zamani, simdi):
    son = son_kullanim if son_kullanim is not None else onay_zamani
    return son is not None and simdi - son < ONAY_OMRU


def _gelecegi_kirp(c, kullanici_id, simdi):
    """V-CE-29: saat geri alınmışsa bu kullanıcının cihaz satırlarındaki gelecekteki zaman damgaları
    şimdiye kırpılır (kalıcı). Yoksa ret beklemesi / talep aralığı saat ileri gelene kadar uzardı.
    MIN(NULL, x) = NULL: boş damga boş kalır. bekleme_bitis tasarım gereği gelecektedir: en çok
    simdi + BEKLEME_SN'ye kırpılır (talep geri alınmış saatte 10 dk'dan uzun açık kalmasın)."""
    sinir = simdi + BEKLEME_SN
    c.execute("UPDATE cihazlar SET olusturma = MIN(olusturma, ?), onay_zamani = MIN(onay_zamani, ?), "
              "son_kullanim = MIN(son_kullanim, ?), bekleme_bitis = MIN(bekleme_bitis, ?) "
              "WHERE kullanici_id = ? AND (olusturma > ? OR onay_zamani > ? OR son_kullanim > ? "
              "OR bekleme_bitis > ?)", (simdi,) * 3 + (sinir, kullanici_id) + (simdi,) * 3 + (sinir,))


def giris_sonrasi(c, kullanici, anahtar, cihaz_adi, ip, simdi=None):
    """Doğru şifreyle giriş yapmış kullanıcının cihazı (kullanici: kimlik.giris'in döndürdüğü nesne;
    şifre özeti taşır). Döner: (ONAYLI, oturum jetonu) ya da (BEKLIYOR, {kod, bekleme, gecerlilik_sn}).
    TalepBekle / GirisGecersiz: güvenlik olayı yine de yazılır (işlem commit edilir, sonra yükselir)."""
    if not anahtar_gecerli(anahtar):
        raise CihazHatasi(_("Tablet uygulaması güncel değil (cihaz bilgisi yok). Sayfayı yenileyin "
                            "ya da tablet uygulamasını güncelleyin."))
    simdi = time.time() if simdi is None else simdi
    with c:
        c.execute("BEGIN IMMEDIATE")
        sonuc = _giris_karari(c, kullanici, _ozet(anahtar), _ad_temizle(cihaz_adi), ip, simdi)
    if isinstance(sonuc, CihazHatasi):
        raise sonuc
    return sonuc


def _giris_karari(c, kullanici, ozet, ad, ip, simdi):
    """giris_sonrasi'nın işlem içi gövdesi: reddi istisna NESNESİ olarak döndürür (olay commit olsun)."""
    # V-CE-28: doğrulamada görülen şifre özeti hâlâ geçerli mi; hesap hâlâ etkin ve kilitsiz mi
    h = c.execute("SELECT sifre_ozet FROM kullanicilar WHERE id = ? AND aktif = 1 AND kalici_kilit = 0",
                  (kullanici.id,)).fetchone()
    if not kullanici.sifre_ozet or h is None or not hmac.compare_digest(h[0], kullanici.sifre_ozet):
        K._olay(c, "giris_iptal", kullanici.ad, ip,
                ayrinti="şifre doğrulamasından sonra şifre / hesap durumu değişti", simdi=simdi)
        return GirisGecersiz(_("Şifreniz ya da hesap durumunuz az önce değişti; yeniden giriş yapın."))
    _gelecegi_kirp(c, kullanici.id, simdi)
    r = c.execute("SELECT id, durum, son_kullanim, onay_zamani, kod, bekleme_ozet, bekleme_bitis "
                  "FROM cihazlar WHERE kullanici_id = ? AND cihaz_ozet = ?",
                  (kullanici.id, ozet)).fetchone()
    if r and r[1] == ONAYLI and _taze(r[2], r[3], simdi):
        # D-2: bu cihazın eski bekleme jetonu (onaydan sonra yoklanmamış) ikinci oturum açamasın
        c.execute("UPDATE cihazlar SET son_kullanim = ?, ip = ?, ad = ?, bekleme_ozet = NULL, "
                  "bekleme_bitis = NULL WHERE id = ?", (simdi, ip, ad, r[0]))
        K._olay(c, "giris", kullanici.ad, ip, ayrinti=f"cihaz #{r[0]}", simdi=simdi)
        return ONAYLI, K._oturum_ekle(c, kullanici.id, oturum_etiketi(r[0]), simdi)
    if r and r[1] == REDDEDILDI and r[3] is not None and simdi - r[3] < RET_BEKLEME_SN:
        kalan = RET_BEKLEME_SN - (simdi - r[3])
        K._olay(c, "giris_bekletildi", kullanici.ad, ip, ayrinti=f"#{r[0]} ret beklemesi", simdi=simdi)
        return TalepBekle(_("Bu cihazın onay talebi reddedildi; {sure} sonra yeniden deneyin ya da "
                            "Yöneticinize başvurun.").format(sure=K._sure_metni(kalan)), kalan)
    # V-CE-18 (a): kullanıcının SON talep açılışından (durumu ne olursa olsun: bekliyor, onaylı,
    # reddedildi) TALEP_ARALIGI_SN geçmediyse yeni kod yok. Anahtar istemcide üretildiği için
    # yalnız bekleyenleri saymak, ret sonrası anahtar değiştirip hemen talep açmaya izin veriyordu
    # (doğrulama ORTA-1, 2026-11-27).
    son = c.execute("SELECT MAX(olusturma) FROM cihazlar WHERE kullanici_id = ?",
                    (kullanici.id,)).fetchone()[0]
    if son is not None and simdi - son < TALEP_ARALIGI_SN:
        if r and r[1] == BEKLIYOR and r[5] is not None and r[6] > simdi:
            bekleme = secrets.token_urlsafe(32)   # aynı talep, aynı kod; eski jeton geçersiz
            c.execute("UPDATE cihazlar SET bekleme_ozet = ?, ip = ?, ad = ? WHERE id = ?",
                      (_ozet(bekleme), ip, ad, r[0]))
            K._olay(c, "giris_onay_bekliyor", kullanici.ad, ip, ayrinti=f"#{r[0]} {ad}", simdi=simdi)
            return BEKLIYOR, {"kod": r[4], "bekleme": bekleme,
                              "gecerlilik_sn": int(r[6] - simdi + 0.999)}
        kalan = TALEP_ARALIGI_SN - (simdi - son)
        K._olay(c, "giris_bekletildi", kullanici.ad, ip, ayrinti="talep aralığı", simdi=simdi)
        if r and r[1] == BEKLIYOR and r[5] is None:   # bu cihazın talebi tablette iptal edilmiş (D-4)
            return TalepBekle(_("Talebinizi iptal ettiniz; {sure} sonra yeniden deneyin.").format(
                sure=K._sure_metni(kalan)), kalan)
        return TalepBekle(_("Az önce başka bir cihazdan onay talebi açıldı; yeni talep için {sure} "
                            "bekleyin.").format(sure=K._sure_metni(kalan)), kalan)
    kod = f"{secrets.randbelow(10 ** 6):06d}"
    bekleme = secrets.token_urlsafe(32)
    alanlar = (BEKLIYOR, kod, _ozet(bekleme), simdi + BEKLEME_SN, ip, ad, simdi)
    if r:
        c.execute("UPDATE cihazlar SET durum = ?, kod = ?, bekleme_ozet = ?, bekleme_bitis = ?, "
                  "ip = ?, ad = ?, olusturma = ?, onay_zamani = NULL, onaylayan = '' "
                  "WHERE id = ?", alanlar + (r[0],))
        cid = r[0]
    else:
        cid = c.execute("INSERT INTO cihazlar (durum, kod, bekleme_ozet, bekleme_bitis, ip, ad, "
                        "olusturma, kullanici_id, cihaz_ozet) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        alanlar + (kullanici.id, ozet)).lastrowid
    c.execute("DELETE FROM cihazlar WHERE id IN (SELECT id FROM cihazlar WHERE kullanici_id = ? "
              "AND durum = ? ORDER BY olusturma DESC, id DESC LIMIT -1 OFFSET ?)",
              (kullanici.id, BEKLIYOR, EN_FAZLA_TALEP))
    K._olay(c, "giris_onay_bekliyor", kullanici.ad, ip, ayrinti=f"#{cid} {ad}", simdi=simdi)
    K._olay(c, "cihaz_onay_talebi", kullanici.ad, ip, ayrinti=f"#{cid} {ad}", simdi=simdi)
    return BEKLIYOR, {"kod": kod, "bekleme": bekleme, "gecerlilik_sn": BEKLEME_SN}


def bekleme_sorgula(c, bekleme, simdi=None):
    """Bekleme jetonuyla talebin durumu: {"durum": "bekliyor"} | {"durum": "reddedildi"} |
    {"durum": "onayli", "jeton", "kullanici"}; süresi dolmuş / bilinmeyen / kullanıcı pasif → None.
    Karar okunduktan sonra jeton silinir (tek kullanımlık)."""
    if not isinstance(bekleme, str) or not bekleme:
        return None
    simdi = time.time() if simdi is None else simdi
    sorgu = ("SELECT id, kullanici_id, durum, ip FROM cihazlar WHERE bekleme_ozet = ? "
             "AND bekleme_bitis > ?")
    ozet = _ozet(bekleme)
    r = c.execute(sorgu, (ozet, simdi)).fetchone()
    if r is None or r[2] == BEKLIYOR:   # yoklama yazma kilidi almasın (3 sn'de bir)
        return {"durum": BEKLIYOR} if r else None
    with c:
        c.execute("BEGIN IMMEDIATE")
        r = c.execute(sorgu, (ozet, simdi)).fetchone()   # kilit altında taze: iki yoklama tek oturum
        if r is None:
            return None
        if r[2] == BEKLIYOR:
            return {"durum": BEKLIYOR}
        c.execute("UPDATE cihazlar SET bekleme_ozet = NULL, bekleme_bitis = NULL WHERE id = ?", (r[0],))
        if r[2] != ONAYLI:
            return {"durum": REDDEDILDI}
        k = c.execute("SELECT id, ad, ad_soyad, rol FROM kullanicilar WHERE id = ? AND aktif = 1 "
                      "AND kalici_kilit = 0", (r[1],)).fetchone()
        if k is None:
            return None
        c.execute("UPDATE cihazlar SET son_kullanim = ? WHERE id = ?", (simdi, r[0]))
        jeton = K._oturum_ekle(c, k[0], oturum_etiketi(r[0]), simdi)
        # D-3: oturum burada açılır; başarılı giriş olayı da burada (onaydan sonra)
        K._olay(c, "giris", k[1], r[3], ayrinti=f"cihaz #{r[0]} (onaydan sonra)", simdi=simdi)
    return {"durum": ONAYLI, "jeton": jeton, "kullanici": K.Kullanici(*k)}


def _yonetici_id(c, yapan):
    """yapan (kullanıcı adı) şu anda etkin, kalıcı kilitsiz Yönetici ise id'si; değilse None."""
    if not isinstance(yapan, str) or not yapan:
        return None
    r = c.execute("SELECT id FROM kullanicilar WHERE ad = ? AND rol = ? AND aktif = 1 "
                  "AND kalici_kilit = 0", (yapan, K.YONETICI)).fetchone()
    return r[0] if r else None


def karar_yetkisi(c, yapan):
    """D-5: yapan şu anda cihaz kararı verebilir mi (güncel rol; masaüstü onay penceresi de sorar)."""
    return _yonetici_id(c, yapan) is not None


def _tablet_cihaz_ozeti(c, etiket, yapan_id, simdi):
    """Tablet kararını verenin oturum cihazı: kendisine ait, onaylı ve taze eşlemenin anahtar özeti;
    belirlenemezse None (reddet varsayılan)."""
    if not isinstance(etiket, str) or not etiket.startswith("cihaz:"):
        return None
    no = etiket[len("cihaz:"):]
    if not (no.isascii() and no.isdigit() and len(no) <= 18):
        return None
    r = c.execute("SELECT cihaz_ozet, kullanici_id, durum, son_kullanim, onay_zamani FROM cihazlar "
                  "WHERE id = ?", (int(no),)).fetchone()
    if r is None or r[1] != yapan_id or r[2] != ONAYLI or not _taze(r[3], r[4], simdi):
        return None
    return r[0]


def karar_ver(c, cihaz_id, kod, onay, yapan, simdi=None, kaynak="", tablet_yapan_id=None,
              tablet_cihaz=None):
    """Bekleyen talebi onaylar / reddeder. Talep o anda hâlâ bekliyor, süresi dolmamış ve kod aynıysa
    yazılır; aksi halde CihazHatasi alt sınıfı.
    yapan: kararı verenin kullanıcı adı; işlem kilidi altında GÜNCEL rolü okunur, etkin Yönetici
    değilse KararYetkisiYok (D-5; masaüstünde rol düşünce yetki anında düşer).
    tablet_yapan_id / tablet_cihaz: karar tablet API'sinden geliyorsa kararı verenin id'si ve oturum
    cihaz etiketi ("cihaz:<id>"). Kendi talebiyse KendiTalebi (V-CE-15/17); talep aynı cihazdan
    açılmışsa AyniCihaz (V-CE-27); kendi onaylı cihazı belirlenemezse KararYetkisiYok. Masaüstü None
    geçer."""
    simdi = time.time() if simdi is None else simdi
    hata = None
    with c:
        c.execute("BEGIN IMMEDIATE")
        try:
            _karar_yaz(c, cihaz_id, kod, onay, yapan, simdi, kaynak, tablet_yapan_id, tablet_cihaz)
        except (KendiTalebi, KararYetkisiYok) as e:
            # DÜŞÜK-2 (bağımsız inceleme): reddedilen karar denemesi güvenlik kaydına; henüz yazma
            # yapılmadı, yalnız olay commit edilir, sonra yükselir
            t = c.execute("SELECT k.ad, c.ip FROM cihazlar c JOIN kullanicilar k "
                          "ON k.id = c.kullanici_id WHERE c.id = ?", (cihaz_id,)).fetchone()
            K._olay(c, "cihaz_karar_reddedildi", t[0] if t else "", t[1] if t else "",
                    yapan=yapan if isinstance(yapan, str) else "",
                    ayrinti=f"#{cihaz_id} {getattr(e, 'neden', '')}" + (f" ({kaynak})" if kaynak else ""),
                    simdi=simdi)
            hata = e
    if hata is not None:
        raise hata


def _ret(sinif, mesaj, neden):
    """Reddedilen karar istisnası; neden güvenlik kaydına yazılır (çevrilmez)."""
    e = sinif(mesaj)
    e.neden = neden
    return e


def _karar_yaz(c, cihaz_id, kod, onay, yapan, simdi, kaynak, tablet_yapan_id, tablet_cihaz):
    """karar_ver'in işlem içi gövdesi (BEGIN IMMEDIATE altında)."""
    yapan_id = _yonetici_id(c, yapan)
    if yapan_id is None or (tablet_yapan_id is not None and yapan_id != tablet_yapan_id):
        raise _ret(KararYetkisiYok, _("Cihaz onayını yalnız Yönetici verebilir (rolünüz değişmiş "
                                      "olabilir; programa yeniden giriş yapın)."),
                   "yetki yok (etkin Yönetici değil)")
    tablet_ozet = None
    if tablet_yapan_id is not None:
        tablet_ozet = _tablet_cihaz_ozeti(c, tablet_cihaz, yapan_id, simdi)
        if tablet_ozet is None:
            raise _ret(KararYetkisiYok, _("Bu tabletin onayı doğrulanamadı; cihaz kararı verilemez. "
                                          "Yeniden giriş yapın."), "tablet cihazı doğrulanamadı")
    r = c.execute("SELECT c.durum, c.kod, c.bekleme_ozet, c.bekleme_bitis, k.ad, c.ad, c.ip, "
                  "c.kullanici_id, c.cihaz_ozet FROM cihazlar c JOIN kullanicilar k "
                  "ON k.id = c.kullanici_id WHERE c.id = ?", (cihaz_id,)).fetchone()
    if r is None:
        raise TalepYok(_("Talep bulunamadı (kaldırılmış ya da daha yeni bir talep açılmış olabilir)."))
    if tablet_yapan_id is not None and r[7] == tablet_yapan_id:
        raise _ret(KendiTalebi, _("Kendi cihazınızın talebine tabletten karar veremezsiniz: masaüstü "
                                  "programından onaylayın."), "kendi talebi (tablet)")
    if tablet_ozet is not None and hmac.compare_digest(tablet_ozet, r[8]):
        raise _ret(AyniCihaz, _("Talep bu tabletten açılmış: aynı cihazdan onaylanamaz. Masaüstünden "
                                "ya da başka bir Yönetici tabletinden karar verin."),
                   "aynı cihaz (talebi açan tablet)")
    if r[0] == ONAYLI:
        raise KararVerilmis(_("Bu cihaz zaten onaylandı."), ONAYLI)
    if r[0] == REDDEDILDI:
        raise KararVerilmis(_("Bu cihaz zaten reddedildi."), REDDEDILDI)
    if r[2] is None or r[3] is None or r[3] <= simdi:
        raise TalepSuresiDoldu(_("Talebin süresi doldu; tablette yeniden giriş yapılmalı."))
    if not hmac.compare_digest(str(kod).replace(" ", ""), r[1]):
        raise KodUyusmuyor(_("Kod uyuşmuyor: talep yenilenmiş olabilir. Listeyi yenileyip "
                             "tablette görünen kodu yeniden karşılaştırın."))
    durum = ONAYLI if onay else REDDEDILDI
    c.execute("UPDATE cihazlar SET durum = ?, onay_zamani = ?, onaylayan = ?, kod = '' WHERE id = ?",
              (durum, simdi, yapan or "", cihaz_id))   # D-1: kod yalnız bekleyen talepte
    K._olay(c, "cihaz_onaylandi" if onay else "cihaz_reddedildi", r[4], r[6], yapan=yapan,
            ayrinti=f"#{cihaz_id} {r[5]}" + (f" ({kaynak})" if kaynak else ""), simdi=simdi)


def bekleme_iptal(c, bekleme, ip, simdi=None):
    """D-4: tablette Vazgeç. Bekleme jetonunun talebi düşer (jeton ve kod silinir; durum 'bekliyor'
    kalır ve süresi dolmuş görünür). Talep aralığı (olusturma) sıfırlanmaz: iptal-yeniden aç seli yok.
    Onaylanmış ama yoklanmamış talepte onay kalır, yalnız jeton düşer (oturum açılmaz).
    Döner: iptal edildiyse True; jeton bilinmiyor / süresi dolmuşsa False."""
    if not isinstance(bekleme, str) or not bekleme:
        return False
    simdi = time.time() if simdi is None else simdi
    with c:
        c.execute("BEGIN IMMEDIATE")
        r = c.execute("SELECT c.id, c.durum, c.ad, k.ad FROM cihazlar c JOIN kullanicilar k "
                      "ON k.id = c.kullanici_id WHERE c.bekleme_ozet = ? AND c.bekleme_bitis > ?",
                      (_ozet(bekleme), simdi)).fetchone()
        if r is None:
            return False
        c.execute("UPDATE cihazlar SET bekleme_ozet = NULL, bekleme_bitis = NULL, "
                  "kod = CASE WHEN durum = ? THEN '' ELSE kod END WHERE id = ?", (BEKLIYOR, r[0]))
        K._olay(c, "cihaz_talep_iptal", r[3], ip, ayrinti=f"#{r[0]} {r[2]} (tablette vazgeçildi)",
                simdi=simdi)
    return True


def kaldir(c, cihaz_id, yapan, simdi=None):
    """Eşlemeyi ve o cihazın açık oturumlarını siler (tablet sonraki istekte giriş ekranına düşer).
    yapan: güncel rolü kilit altında okunur; etkin Yönetici değilse KararYetkisiYok (DÜŞÜK-1)."""
    with c:
        c.execute("BEGIN IMMEDIATE")
        if _yonetici_id(c, yapan) is None:
            raise KararYetkisiYok(_("Cihazı yalnız Yönetici kaldırabilir (rolünüz değişmiş olabilir; "
                                    "programa yeniden giriş yapın)."))
        r = c.execute("SELECT k.ad, c.ad, c.ip FROM cihazlar c JOIN kullanicilar k "
                      "ON k.id = c.kullanici_id WHERE c.id = ?", (cihaz_id,)).fetchone()
        if r is None:
            raise TalepYok(_("Cihaz bulunamadı (başka bir oturumda kaldırılmış olabilir)."))
        c.execute("DELETE FROM cihazlar WHERE id = ?", (cihaz_id,))
        c.execute("DELETE FROM oturumlar WHERE cihaz = ?", (oturum_etiketi(cihaz_id),))
        K._olay(c, "cihaz_kaldirildi", r[0], r[2], yapan=yapan, ayrinti=f"#{cihaz_id} {r[1]}",
                simdi=simdi)


_SUTUNLAR = ("SELECT c.id, k.ad, k.ad_soyad, k.rol, c.ad, c.durum, c.kod, c.bekleme_ozet, "
             "c.bekleme_bitis, c.ip, c.olusturma, c.onay_zamani, c.onaylayan, c.son_kullanim, "
             "c.kullanici_id "
             "FROM cihazlar c JOIN kullanicilar k ON k.id = c.kullanici_id ")


def _sozluk(r, simdi):
    gecerli = r[7] is not None and r[8] is not None and r[8] > simdi
    durum = r[5]
    if durum == BEKLIYOR and not gecerli:
        durum = "talep_suresi_doldu"
    elif durum == ONAYLI and not _taze(r[13], r[11], simdi):
        durum = "suresi_doldu"
    return {"id": r[0], "kullanici": r[1], "ad_soyad": r[2], "rol": r[3], "ad": _ad_temizle(r[4]),
            "durum": durum, "kod": r[6] if durum == BEKLIYOR else "", "ip": r[9],
            "olusturma": r[10], "onay_zamani": r[11], "onaylayan": r[12], "son_kullanim": r[13],
            "kullanici_id": r[14]}


def bekleyenler(c, simdi=None):
    """Onay bekleyen, süresi dolmamış talepler (eskiden yeniye)."""
    simdi = time.time() if simdi is None else simdi
    return [_sozluk(r, simdi) for r in c.execute(
        _SUTUNLAR + "WHERE c.durum = ? AND c.bekleme_ozet IS NOT NULL AND c.bekleme_bitis > ? "
        "ORDER BY c.olusturma, c.id", (BEKLIYOR, simdi))]


def liste(c, simdi=None):
    """Tüm eşlemeler (Cihazlar sayfası): bekleyenler önce, sonra kullanıcı adına göre."""
    simdi = time.time() if simdi is None else simdi
    sonuc = [_sozluk(r, simdi) for r in c.execute(_SUTUNLAR + "ORDER BY k.ad, c.olusturma DESC")]
    return sorted(sonuc, key=lambda s: s["durum"] != BEKLIYOR)
