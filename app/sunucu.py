# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Tablet sunucusu: bu bilgisayardaki ana veritabanını (data/kalite.db, SQLite) yerel ağa
HTTPS üzerinden açar ve tablet arayüzünü (tablet/web/) sunar.

Çalıştırma (QUALITY PROGRAM kökünden): `python -m app.sunucu`
- HTTPS (TLS ≥ 1.2): sertifika ilk çalıştırmada data/tls/ altında üretilir (Git ile gelen
  OpenSSL); APK yalnız bu sertifikaya güvenir (parmak izi derlemede gömülür).
- Kimlik: POST /api/giris (kullanıcı adı + şifre + cihaz anahtarı, app/kimlik.py; kademeli kilit
  cihaz+hesap) → onaylı cihazda oturum jetonu; diğer tüm /api istekleri `Authorization: Bearer <jeton>`
  ister.
- Cihaz eşleme (spec 2026-11-26, app/cihaz.py): yeni / 30 gün kullanılmamış / reddedilmiş cihazda giriş
  202 + onay kodu + bekleme jetonu döner; tablet GET /api/cihaz/bekleme (`X-Bekleme`) ile durumu sorar.
  Onayı Yönetici verir: masaüstünde ya da onaylı başka tabletten GET /api/cihazlar,
  POST /api/cihazlar/<id>/onayla|reddet {kod} (kod uyuşmazsa 409; Yönetici kendi talebinde 403, V-CE-17;
  talebi açan tabletten 403, V-CE-27). Tablette Vazgeç: DELETE /api/cihaz/bekleme (`X-Bekleme`) talebi
  iptal eder (V-CE-22 D-4).
  60 sn içinde ikinci talep / ret sonrası 15 dk: 429 + kalan_sn (V-CE-18).
- Yazma: POST /api/{bölüm}, PUT/DELETE /api/{bölüm}/{id} — en az Düzenleyici rolü; her
  yazma değişiklik kaydıyla tek işlemde; eski sürümle yazma 409 (iyimser kilit).
- ITP / Kalite Planı: okuma (Plan 5d-1) GET /api/itp (liste), /api/itp/{id} (bilgi + önizleme),
  /api/itp/{id}/excel (müşteriye giden Excel; en az Düzenleyici). Düzenleme (Plan 5d-2, en az
  Düzenleyici; Okuyucuya soru da sorulmaz): GET /api/itp/secenekler, /api/itp/{id}/form;
  POST /api/itp/olustur (durumsuz soru döngüsü), POST /api/itp/duzelt {form, hedef, sutun, metin, yok}
  (hedefli hücre düzeltmesi, V-ON-13; kaydetmez), POST /api/itp, PUT /api/itp/{id} (surum; form soru
  sormadan oluşturulamıyorsa 409, V-5d2-10). Müşteriye aktarım (POST /api/itp/{id}/aktar) yalnız PC'den:
  403 (V-5d2-7). Kurallar app/itp/duzenleme.py; yazma database.itp_ekle_yaz /
  itp_guncelle_yaz ile işlem içinde taze okumayla. Onay / yeni rev / kopya / silme (Plan 5d-3, en az
  Düzenleyici): POST /api/itp/{id}/onay
  {surum, tarih, not, cevap?} (aktarim_farki sorusu durumsuz), /yeni-rev {surum, rev?} (rev sayısal
  değilse 400 + gerekli: "rev"), /kopya {no}; DELETE /api/itp/{id} {surum} (JSON gövde) yalnız taslak;
  kilitli revizyon silme yalnız PC'den: 403 (V-5d3-2). Yazma database.itp_guncelle_yaz / itp_rev_yaz /
  itp_ekle_yaz / itp_sil_yaz.
- Arayüz dosyaları (HTML/JS/CSS) veri içermez, girişsiz sunulur (beyaz liste).
- Dil (spec 2026-11-25): her istek `dil.istek_dili` içinde, jetonlu isteklerde kullanıcının
  `kullanicilar.dil` değeriyle; jetonsuzda `X-Dil` başlığıyla (geçersizse Türkçe) çalışır. Süreç
  dili değişmez: iki tabletteki farklı dilli kullanıcılar birbirine sızmaz. Kayda yazılan seçmeli
  değerler Türkçe kalır; yalnız gösterim çevrilir. GET /api/katalog arayüz çeviri sözlüğünü verir.
"""
import contextlib
import hashlib
import json
import mimetypes
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import traceback
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from . import cihaz
from . import config as C
from . import database
from . import firma as firma_ayar
from . import kimlik
from .dil import DILLER, N_, _, deger, istek_dili
from .dil_en import EN
from .ozet import ozet
from .search_utils import matches_query

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARAYUZ = os.path.join(KOK, "tablet", "web")
APK_YOLU = os.path.join(KOK, "tablet", "android", "cikti", "KaliteYS.apk")   # tools/apk_derle.py
TLS_KLASOR = os.path.join(KOK, "data", "tls")                     # git dışı
PORT = 8765
EN_FAZLA_GOVDE = 1_000_000          # bayt; daha büyük istek 413
# kod partisi I (2026-12-09): müşteriye aktarım (V-5d2-7) ve kilitli revizyon silme (V-5d3-2) yalnız PC'den
AKTARIM_PC = N_("Müşteriye aktarım (Excel'e aktar) yalnız masaüstü programdan yapılır.")
KILITLI_SIL_PC = N_("Kilitli revizyon yalnız masaüstü programdan silinir (Yönetici + gerekçe).")
ISTEK_ZAMAN_ASIMI = 20              # sn; el sıkışma + istek okuma
BOLUMLER = ("wps", "pqr", "std", "cert")
DOSYA_ADI = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*")   # tablet/web/ içindeki dosya adları
# bölüm → aramada bakılan alanlar
ARAMA_ALANLARI = {
    "wps": ("no", "proses", "metal", "dolgu", "pqr", "durum"),
    "pqr": ("no", "proses", "metal", "dolgu", "lab", "test"),
    "std": ("no", "title", "org"),
    "cert": ("no", "ad", "org", "kapsam", "folder_no"),
}
STD_DURUMLARI = [["guncel", N_("Güncel")], ["guncelleme", N_("Güncelleme Var")],
                 ["manuel", N_("Manuel Kontrol")], ["hata", N_("Kontrol Hatası")],
                 ["kontrol", N_("Kontrol Edilmedi")]]
EK_DETAY = dict(title=N_("Başlık"), org=N_("Kuruluş"), myVer=N_("Elimdeki Sürüm"),
                lastVer=N_("Son Sürüm"), manualLastVer=N_("Son Sürüm (elle)"),
                lastCheck=N_("Son Kontrol"), status=N_("Durum"), ad=N_("Sertifika / Standart"),
                kapsam=N_("Kapsam"), bitis=N_("Bitiş"), folder_no=N_("Klasör No"),
                notlar=N_("Notlar"), year=N_("Yayın Yılı"))


def etiketler():
    """Arayüz etiketleri, İSTEĞİN dilinde (çağıran istek_dili içinde olmalı). "_" ile başlayan
    sütunlar masaüstünde hesaplanır (Bağlı WPS, Kalan, Durum); tablet kendi hesaplar ya da göstermez.
    secenekler: [değer, etiket] — DEĞER Türkçe kalır (kayda gider), yalnız ETİKET çevrilir."""
    def sec(degerler):
        return [[d, deger(d)] for d in degerler]
    return {
        "sutunlar": {b: [[_(baslik), a] for baslik, a, __ in sutunlar]
                     for b, sutunlar in (("wps", C.COLS_WPS), ("pqr", C.COLS_PQR),
                                         ("std", C.COLS_STD), ("cert", C.COLS_CERT))},
        "detay": {a: _(e) for a, e in dict(C.DETAIL_LABELS, **EK_DETAY).items()},
        "uyari_gun": C.CERT_UYARI_GUN,
        # düzenleme formunda seçim listeleri: "bölüm.alan" → [[değer, etiket]...] (masaüstüyle aynı)
        "secenekler": {
            "wps.durum": sec(C.DURUMLAR),
            "wps.proses": sec(C.PROSESLER),
            "wps.pozisyon": sec(C.POZISYONLAR),
            "pqr.test": sec(C.TEST_SEC),
            "pqr.proses": sec(C.PROSESLER),
            "std.status": [[k, _(e)] for k, e in STD_DURUMLARI],
        },
        "tarih_alanlari": ["tarih", "bitis", "lastCheck"],
    }


OKUNAMADI = N_("Veritabanı okunamadı; ayrıntı sunucu penceresinde.")
# Girişler sırayla işlenir: her deneme scrypt ile ~16 MB bellek ister; paralel giriş seli
# sunucuyu tüketemez (kilit doğruluğu ayrıca kimlik.giris içinde işlemle sağlanır).
_GIRIS_SIRASI = threading.Lock()
# Masaüstü alanları metin bekler; iç içe nesne yalnız bu anahtarlarda (WPS/PQR ayrıntı, şema).
IC_ICE = ("detay", "diagram")
GUVENLIK_BASLIKLARI = (
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "no-referrer"),
    ("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; "
                                "img-src 'self' data:; frame-ancestors 'none'; form-action 'none'; "
                                "base-uri 'none'; require-trusted-types-for 'script'"),
    ("Cache-Control", "no-store"),
)


class _IstekHatasi(Exception):
    def __init__(self, kod, mesaj, **ek):   # ek: yanıta eklenen alanlar (ör. gerekli="rev")
        super().__init__(mesaj)
        self.kod, self.ek = kod, ek


class _Ikili:
    """JSON olmayan yanıt (indirilen dosya). ad yalnız [A-Za-z0-9_.-] olmalı (başlığa girer)."""
    def __init__(self, ad, govde, tur):
        if not DOSYA_ADI.fullmatch(ad):
            raise ValueError(f"güvensiz dosya adı: {ad!r}")
        self.ad, self.govde, self.tur = ad, govde, tur


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _isleyici():
    class Isleyici(BaseHTTPRequestHandler):
        server_version = "KaliteYS"   # sürüm bilgisi sızdırma
        sys_version = ""
        timeout = ISTEK_ZAMAN_ASIMI

        def log_message(self, *a):   # konsolu her istekte doldurma
            pass

        # ── yanıt ───────────────────────────────────────────────────
        def _gonder(self, kod, govde, tur, ek_basliklar=()):
            try:
                self.send_response(kod)
                self.send_header("Content-Type", tur)
                self.send_header("Content-Length", str(len(govde)))
                for ad, deger in ek_basliklar:
                    self.send_header(ad, deger)
                for ad, deger in GUVENLIK_BASLIKLARI:
                    self.send_header(ad, deger)
                self.end_headers()
                self.wfile.write(govde)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass   # tablet bağlantıyı erken kapattı (sayfa yenileme vb.): sessiz geç

        def _json(self, kod, nesne):
            self._gonder(kod, json.dumps(nesne, ensure_ascii=False).encode("utf-8"),
                         "application/json; charset=utf-8")

        # ── istek ───────────────────────────────────────────────────
        def _govde(self):
            if self.headers.get("Transfer-Encoding"):   # chunked gövde okunmaz: {} sayılmasın
                raise _IstekHatasi(411, _("Content-Length gerekli."))
            try:
                uzunluk = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise _IstekHatasi(400, _("Geçersiz Content-Length."))
            if uzunluk < 0:
                raise _IstekHatasi(400, _("Geçersiz Content-Length."))
            if uzunluk > EN_FAZLA_GOVDE:   # V-5d2-11: kalem sayısı sınırı yok; yalnız bu teknik sınır
                raise _IstekHatasi(413, _("İstek çok büyük (en çok {kb} KB). ITP / KP'de kalem sayısını "
                                          "azaltın ya da kaydı masaüstü programda düzenleyin.")
                                   .format(kb=EN_FAZLA_GOVDE // 1000))
            if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                raise _IstekHatasi(415, _("İstek JSON olmalı (Content-Type: application/json)."))
            try:
                g = json.loads(self.rfile.read(uzunluk) or b"{}")
            except (ValueError, UnicodeDecodeError):
                raise _IstekHatasi(400, _("Geçersiz JSON."))
            if not isinstance(g, dict):
                raise _IstekHatasi(400, _("İstek gövdesi bir nesne olmalı."))
            return g

        def _jeton(self):
            a = self.headers.get("Authorization", "")
            return a[7:].strip() if a.startswith("Bearer ") else ""

        def _baslik_dili(self):
            """Jetonsuz isteğin dili: X-Dil başlığı; yok ya da geçersizse Türkçe."""
            d = (self.headers.get("X-Dil") or "").strip().lower()
            return d if d in DILLER else "tr"

        def _dil_coz(self, c):
            """Geçerli oturum varsa kullanıcının kayıtlı dili (X-Dil'e bakılmaz), yoksa başlık."""
            k = kimlik.oturum_dogrula(c, self._jeton())
            return kimlik.dil_oku(c, k.id) if k else self._baslik_dili()

        def do_GET(self):
            u = urlparse(self.path)
            if u.path.startswith("/api/"):
                return self._api("GET", u)
            if u.path == "/indir/KaliteYS.apk":   # tablete kurulum: tarayıcıdan indirilir
                return self._apk()
            self._dosya(unquote(u.path))

        def do_POST(self):
            self._api("POST", urlparse(self.path))

        def do_PATCH(self):                # 501 HTML yerine JSON 405 (BULGU-12)
            self._api("PATCH", urlparse(self.path))

        def do_PUT(self):
            self._api("PUT", urlparse(self.path))

        def do_DELETE(self):
            self._api("DELETE", urlparse(self.path))

        # ── API ─────────────────────────────────────────────────────
        def _api(self, yontem, u):
            yol = self.server.veri_yolu
            with istek_dili(self._baslik_dili()):   # veritabanına varmadan: X-Dil başlığı
                if not u.path.startswith("/api/"):
                    return self._json(404, {"hata": _("bilinmeyen adres")})
                if not os.path.exists(yol):
                    return self._json(500, {"hata": _("Veritabanı bulunamadı — önce masaüstü "
                                                      "programı açın.")})
                try:
                    c = database._baglan(yol)
                except Exception as e:
                    print(f"Veritabanı açılamadı: {e}", file=sys.stderr)
                    return self._json(500, {"hata": _(OKUNAMADI)})
                # O-1 (2026-11-26): masaüstü veritabanını başka bir sürüme yükselttiyse bu süreç eski
                # kuralları işletmesin (ör. cihaz onayını atlamasın): yeniden başlatılana kadar hizmet yok
                try:
                    surum = c.execute("PRAGMA user_version").fetchone()[0]
                except Exception:
                    surum = None
                if surum != database.SEMA_SURUMU:
                    c.close()
                    print(f"Veritabanı şema sürümü {surum}, bu sunucu {database.SEMA_SURUMU}: "
                          "tablet sunucusunu kapatıp yeniden açın.", file=sys.stderr)
                    return self._json(503, {"hata": _("Program güncellendi: bilgisayarda tablet "
                                                      "sunucusunu kapatıp yeniden açın.")})
            try:
                d = self._dil_coz(c)
            except Exception:       # okunamayan kimlik tablosu: ayrıntı aşağıda raporlanır
                d = self._baslik_dili()
            with istek_dili(d):
                try:
                    kod, nesne = self._yonlendir(c, yontem, u)
                except _IstekHatasi as e:
                    kod, nesne = e.kod, dict(e.ek, hata=str(e))
                except database.CakismaHatasi as e:   # sürüm çakışması: istemci güncel hali yükler
                    kod, nesne = 409, {"hata": str(e), "cakisma": "surum"}
                except database.YetkiHatasi as e:
                    kod, nesne = 403, {"hata": str(e)}
                except database.VeritabaniHatasi as e:
                    kod, nesne = 400, {"hata": str(e)}
                except Exception as e:   # DB kilitli/bozuk vb.: ayrıntı konsolda, tablete genel mesaj
                    print(f"Veritabanı hatası: {e!r}", file=sys.stderr)
                    kod, nesne = 500, {"hata": _(OKUNAMADI)}
                finally:
                    c.close()
            if isinstance(nesne, _Ikili):
                return self._gonder(kod, nesne.govde, nesne.tur, (
                    ("Content-Disposition", f'attachment; filename="{nesne.ad}"'),))
            self._json(kod, nesne)

        def _yonlendir(self, c, yontem, u):
            parca = [p for p in u.path[len("/api/"):].split("/") if p]
            ip = self.client_address[0]
            if parca == ["giris"]:
                if yontem != "POST":
                    raise _IstekHatasi(405, _("Giriş için POST kullanın."))
                g = self._govde()
                anahtar = g.get("cihaz")
                # şifreden ÖNCE: eski istemci / bozuk istek scrypt'e ve kilit sayacına hiç varmaz
                if not cihaz.anahtar_gecerli(anahtar):
                    raise _IstekHatasi(400, _("Tablet uygulaması güncel değil (cihaz bilgisi yok). "
                                              "Sayfayı yenileyin ya da tablet uygulamasını güncelleyin."))
                try:
                    with _GIRIS_SIRASI:
                        # D-3: başarılı giriş olayını cihaz kararı yazar (202 / 429 "giris" sayılmaz)
                        k = kimlik.giris(c, str(g.get("ad", "")), str(g.get("sifre", "")), ip=ip,
                                         olay_yaz=False)
                except kimlik.GirisHatasi as e:
                    kilitli = e.kalan_sn is None or e.kalan_sn > 0
                    return (429 if kilitli else 401), {"hata": str(e), "kalan_sn": e.kalan_sn}
                try:
                    durum, sonuc = cihaz.giris_sonrasi(c, k, anahtar, g.get("cihaz_adi"), ip)
                except cihaz.TalepBekle as e:
                    return 429, {"hata": str(e), "kalan_sn": int(e.kalan_sn + 0.999)}
                except cihaz.GirisGecersiz as e:     # V-CE-28: arada şifre sıfırlandı / hesap kapandı
                    return 401, {"hata": str(e), "kalan_sn": 0}
                if durum == cihaz.ONAYLI:
                    return 200, {"jeton": sonuc, "kullanici": _kullanici_json(k)}
                return 202, dict(sonuc, durum="onay_bekliyor")
            if parca == ["cihaz", "bekleme"]:      # jetonsuz: yalnız X-Bekleme (Bearer değil)
                if yontem == "DELETE":             # D-4: tablette Vazgeç talebi iptal eder
                    if not cihaz.bekleme_iptal(c, self.headers.get("X-Bekleme") or "", ip):
                        return 410, {"hata": _("Onay talebinin süresi doldu ya da talep geçersiz; "
                                               "yeniden giriş yapın.")}
                    return 200, {"tamam": True}
                if yontem != "GET":
                    raise _IstekHatasi(405, _("Onay durumu için GET kullanın."))
                r = cihaz.bekleme_sorgula(c, self.headers.get("X-Bekleme") or "")
                if r is None:
                    return 410, {"hata": _("Onay talebinin süresi doldu ya da talep geçersiz; "
                                           "yeniden giriş yapın.")}
                if r["durum"] == cihaz.ONAYLI:
                    return 200, {"durum": r["durum"], "jeton": r["jeton"],
                                 "kullanici": _kullanici_json(r["kullanici"])}
                return 200, r

            k = kimlik.oturum_dogrula(c, self._jeton())
            if yontem == "GET" and parca == ["katalog"]:
                # jetonlu: kullanıcının dili; jetonsuz (giriş ekranı): yalnız açık ?dil= (V-TE-5)
                d = kimlik.dil_oku(c, k.id) if k else parse_qs(u.query).get("dil", [""])[0]
                if d in DILLER:
                    return 200, {"dil": d, "katalog": EN if d == "en" else {}}
            if k is None:
                return 401, {"hata": _("Oturum yok ya da süresi doldu; yeniden giriş yapın.")}
            if parca == ["cikis"] and yontem == "POST":
                kimlik.oturum_kapat(c, self._jeton())
                return 200, {"tamam": True}
            if yontem == "GET" and parca == ["ben"]:
                return 200, dict(_kullanici_json(k), dil=kimlik.dil_oku(c, k.id))
            if parca == ["ben", "dil"]:        # kişisel ayar: her rol kendi dilini değiştirir
                if yontem != "PUT":
                    raise _IstekHatasi(405, _("Dil değiştirmek için PUT kullanın."))
                yeni = self._govde().get("dil")
                if not isinstance(yeni, str) or yeni not in DILLER:
                    raise _IstekHatasi(400, _("Bilinmeyen dil: {dil!r}").format(dil=yeni))
                kimlik.dil_ayarla(c, k.id, yeni)   # masaüstündeki toggle_dil gibi: olay kaydı yok
                return 200, {"dil": yeni}
            if parca and parca[0] == "cihazlar":
                return self._cihazlar(c, yontem, parca[1:], k)
            if yontem == "GET" and parca == ["etiketler"]:
                return 200, etiketler()
            if yontem == "GET" and parca == ["ozet"]:
                veri = database.tum_veri(self.server.veri_yolu)
                return 200, ozet(*(veri.get(b, []) for b in BOLUMLER), bugun=date.today(),
                                 uyari_gun=C.CERT_UYARI_GUN)
            if parca and parca[0] == "itp":
                return self._itp(c, yontem, parca[1:], u, k)
            if not parca or parca[0] not in BOLUMLER:
                raise _IstekHatasi(404, _("bilinmeyen adres"))
            b = parca[0]
            if len(parca) == 1 and yontem == "GET":
                q = parse_qs(u.query).get("q", [""])[0]
                kayitlar = [r for r in database.bolum_kayitlari(self.server.veri_yolu, b)
                            if matches_query(q, *(str(r.get(a) or "")
                                                  for a in ARAMA_ALANLARI[b]))]
                return 200, {"kayitlar": kayitlar,
                             "duzenleyebilir": kimlik.yetkili(k.rol, kimlik.DUZENLEYICI)}
            if not kimlik.yetkili(k.rol, kimlik.DUZENLEYICI):
                raise database.YetkiHatasi(
                    _("'{ad}' kullanıcısının rolü ({d}) kayıt değiştirmeye yetmiyor.")
                    .format(ad=k.ad, d=_(kimlik.ROL_ADI[k.rol])))
            if len(parca) == 1 and yontem == "POST":
                veri = _veri(self._govde())
                return 201, {"id": database.kayit_ekle(c, b, veri, k.ad, "tablet")}
            if (len(parca) == 2 and parca[1].isascii() and parca[1].isdigit()   # D-2: _itp gibi
                    and len(parca[1]) <= 18):
                kid = int(parca[1])
                if yontem == "PUT":
                    g = self._govde()
                    surum = _surum(g.get("surum"))
                    return 200, {"surum": database.kayit_guncelle(c, b, kid, _veri(g), surum,
                                                                  k.ad, "tablet")}
                if yontem == "DELETE":
                    surum = _surum(parse_qs(u.query).get("surum", [None])[0])
                    database.kayit_sil(c, b, kid, surum, k.ad, "tablet")
                    return 200, {"tamam": True}
            raise _IstekHatasi(404, _("bilinmeyen adres"))

        def _cihazlar(self, c, yontem, parca, k):
            """Cihaz onayı (spec 2026-11-26 §4.2): yalnız Yönetici. Liste + onayla / reddet {kod}."""
            if not (parca == [] or (len(parca) == 2 and parca[1] in ("onayla", "reddet")
                                    and parca[0].isascii() and parca[0].isdigit()
                                    and len(parca[0]) <= 18)):
                raise _IstekHatasi(404, _("bilinmeyen adres"))
            if k.rol != kimlik.YONETICI:
                raise database.YetkiHatasi(_("Cihaz onayını yalnız Yönetici verebilir."))
            if not parca:
                if yontem != "GET":
                    raise _IstekHatasi(405, _("Cihaz listesi için GET kullanın."))
                return 200, {"bekleyenler": [_talep_json(t, k) for t in cihaz.bekleyenler(c)],
                             "cihazlar": [_talep_json(t, k) for t in cihaz.liste(c)]}
            if yontem != "POST":
                raise _IstekHatasi(405, _("Onay / ret için POST kullanın."))
            kod = self._govde().get("kod")
            onay = parca[1] == "onayla"
            try:
                cihaz.karar_ver(c, int(parca[0]), kod if isinstance(kod, str) else "", onay, k.ad,
                                kaynak=f"tablet {self.client_address[0]}", tablet_yapan_id=k.id,
                                tablet_cihaz=kimlik.oturum_cihazi(c, self._jeton()))
            except (cihaz.KendiTalebi, cihaz.KararYetkisiYok) as e:   # V-CE-15/27, D-5
                raise database.YetkiHatasi(str(e))
            except cihaz.TalepYok as e:
                raise _IstekHatasi(404, str(e))
            except cihaz.TalepSuresiDoldu as e:
                raise _IstekHatasi(410, str(e))
            except (cihaz.KodUyusmuyor, cihaz.KararVerilmis) as e:
                raise _IstekHatasi(409, str(e))
            return 200, {"durum": cihaz.ONAYLI if onay else cihaz.REDDEDILDI}

        def _itp(self, c, yontem, parca, u, k):
            """ITP / KP. Okuma (Plan 5d-1): liste, bilgi + önizleme, müşteriye giden Excel; kurallar
            app/itp/tablet.py. Düzenleme (Plan 5d-2, en az Düzenleyici): secenekler, {id}/form,
            olustur (durumsuz soru döngüsü), POST yeni, PUT {id}, {id}/aktar; kurallar
            app/itp/duzenleme.py, yazma database.itp_*_yaz ile işlem içinde taze okumayla."""
            from .itp import duzenleme as DZ, goruntu, tablet   # geç: ITP motoru gerektiğinde yüklensin
            from .itp import kayit as R
            from .itp.aralik import EslesmeHatasi
            from .itp.uygula import UygulamaHatasi
            from .itp.yer_tutucu import SablonHatasi
            sabit = parca[:1] in (["secenekler"], ["olustur"], ["duzelt"])
            # isascii + uzunluk: "²".isdigit() True ama int() hata verir; dev sayı int sınırını aşar
            if (len(parca) > (1 if sabit else 2)
                    or (not sabit and len(parca) == 2 and parca[1] not in (
                        "excel", "form", "aktar", "onay", "yeni-rev", "kopya"))
                    or (parca and not sabit and not (
                        parca[0].isascii() and parca[0].isdigit() and len(parca[0]) <= 18))):
                raise _IstekHatasi(404, _("bilinmeyen adres"))
            uc = (parca[0] if sabit else parca[1] if len(parca) == 2
                  else "kayit" if parca else "liste")
            izinli = {"liste": ("GET", "POST"), "kayit": ("GET", "PUT", "DELETE"), "excel": ("GET",),
                      "secenekler": ("GET",), "form": ("GET",), "olustur": ("POST",),
                      "duzelt": ("POST",),
                      "aktar": ("POST",), "onay": ("POST",), "yeni-rev": ("POST",),
                      "kopya": ("POST",)}[uc]
            if yontem not in izinli:
                raise _IstekHatasi(405, _("Bu ITP adresi {y} yöntemini kabul etmez.").format(y=yontem))
            if yontem == "DELETE" and u.query:   # sürüm ve gerekçe JSON gövdede (URL / günlüğe girmez)
                raise _IstekHatasi(400, _("Silme bilgileri (sürüm, gerekçe) istek gövdesinde gönderilir."))
            if yontem != "GET" or uc in ("secenekler", "form"):
                if not kimlik.yetkili(k.rol, kimlik.DUZENLEYICI):   # Okuyucuya soru da sorulmaz
                    raise database.YetkiHatasi(
                        _("'{ad}' kullanıcısının rolü ({d}) kayıt değiştirmeye yetmiyor.")
                        .format(ad=k.ad, d=_(kimlik.ROL_ADI[k.rol])))
                try:
                    return self._itp_duzenle(c, yontem, uc, parca, k, u)
                except R.YetkiYok as e:                  # 5d-3: kilitli silme yalnız Yönetici
                    raise database.YetkiHatasi(str(e))
                except (DZ.SoruDegisti, DZ.SoruDesteklenmiyor, DZ.KilitliHatasi,
                        DZ.OnDenetimHatasi) as e:
                    raise _IstekHatasi(409, str(e))
                except DZ.RevGerekli as e:               # 5d-3: rev sayısal değil, istemci sorar
                    raise _IstekHatasi(400, str(e), gerekli="rev")
                except (R.KayitHatasi, UygulamaHatasi, EslesmeHatasi, SablonHatasi, ValueError) as e:
                    raise _IstekHatasi(400, str(e))
            yol = self.server.veri_yolu
            indirebilir = kimlik.yetkili(k.rol, kimlik.DUZENLEYICI)
            kayitlar = database.bolum_kayitlari(yol, "itp")
            # V-M-14: güncel kart adı için YALNIZ ad (kimlik → ad); iletişim bilgisi ağa çıkmaz (V-M-8)
            musteriler = {r["_id"]: {"ad": r["ad"]} for r in database.bolum_kayitlari(yol, "musteri")
                          if isinstance(r.get("ad"), str)}
            if not parca:
                q = parse_qs(u.query).get("q", [""])[0]
                return 200, {"kayitlar": tablet.liste(kayitlar, q, musteriler),
                             "indirebilir": indirebilir}
            kayit = next((r for r in kayitlar if r["_id"] == int(parca[0])), None)
            if kayit is None:
                raise _IstekHatasi(404, _("Kayıt bulunamadı; başka bir cihazda silinmiş olabilir."))
            firma = firma_ayar.oku(c)
            if len(parca) == 1:
                sartnameler = {r["_id"]: r for r in database.bolum_kayitlari(yol, "sartname")}
                try:
                    return 200, dict(tablet.detay(kayit, firma.ad, sartnameler, musteriler,
                                                  firma.ekstruzyon, firma=firma),
                                     indirebilir=indirebilir, surum=kayit["_surum"],
                                     **_itp_rev_bilgisi(kayitlar, kayit))
                except tablet.KayitBozuk as e:
                    raise _IstekHatasi(409, str(e))
            if not indirebilir:
                raise database.YetkiHatasi(
                    _("'{ad}' kullanıcısının rolü ({d}) Excel indirmeye yetmiyor.")
                    .format(ad=k.ad, d=_(kimlik.ROL_ADI[k.rol])))
            try:
                ad, govde = tablet.excel(kayit, firma)
            except (tablet.ExcelYok, tablet.KayitBozuk) as e:
                raise _IstekHatasi(409, str(e))
            except (goruntu.GoruntuHatasi, ValueError) as e:   # bozuk görüntü, firma adı / logo
                raise _IstekHatasi(409, str(e))
            return 200, _Ikili(ad, govde, XLSX)

        def _itp_duzenle(self, c, yontem, uc, parca, k, u):
            """Plan 5d-2 uçları (yetki çağıranda denetlendi). Ağır hesap (doküman, Excel) yazma
            işleminin DIŞINDA; işlem içinde yalnız taze okuma + sürüm + kural + yazma (§3.1)."""
            from .itp import duzenleme as DZ, tablet
            yol = self.server.veri_yolu
            kartlar = {r["_id"]: r for r in database.bolum_kayitlari(yol, "musteri")}
            sartnameler = {r["_id"]: r for r in database.bolum_kayitlari(yol, "sartname")}
            if uc == "secenekler":
                return 200, _itp_secenekler(kartlar, sartnameler)
            if uc == "olustur":
                g = _alanlar(self._govde(), ("form", "cevap", "sorulan"))
                girdi = DZ.form_oku(g.get("form"), kartlar, sartnameler)
                f = firma_ayar.oku(c)
                ortam = DZ.Ortam(f.ad, sartnameler, kartlar, f.ekstruzyon)
                try:
                    s = DZ.hazirla(girdi, ortam, cevap=g.get("cevap"), sorulan=g.get("sorulan") or [])
                except DZ.SoruGerekli as e:
                    return 200, {"durum": "soru", "soru": e.soru.json(),
                                 "siparis_ozel": list(e.siparis_ozel), "onek_duzelt": e.onek_duzelt}
                sayfalar, sayfa_hatasi = tablet.sayfalar(s.dokuman, f)   # kod partisi I: sayfa önizlemesi
                return 200, {"durum": "tamam", "onizleme": tablet.onizleme(s.dokuman, s.siparis_ozel),
                             "sayfalar": sayfalar, "sayfa_hatasi": sayfa_hatasi,
                             "siparis_ozel": list(s.siparis_ozel), "onek_duzelt": s.onek_duzelt,
                             "uyarilar": list(s.uyarilar)}
            if uc == "duzelt":     # V-ON-13: hedefli hücre düzeltmesi (kaydetmez; yeni siparis_ozel döner)
                g = _alanlar(self._govde(), ("form", "hedef", "sutun", "metin", "yok"))
                girdi = DZ.form_oku(g.get("form"), kartlar, sartnameler)
                return 200, {"siparis_ozel": DZ.duzelt(
                    girdi, self._itp_ortami(c, kartlar, sartnameler), g.get("hedef"), g.get("sutun"),
                    g.get("metin"), g.get("yok", False))}
            if uc == "aktar":      # V-5d2-7: müşteriye aktarım yalnız PC'den (eski istemci de 403 alır)
                raise database.YetkiHatasi(_(AKTARIM_PC))
            if uc == "liste":                                  # POST: yeni taslak
                g = _alanlar(self._govde(), ("form",))
                girdi = DZ.form_oku(g.get("form"), kartlar, sartnameler)
                DZ.kaydet_denetimi(girdi, self._itp_ortami(c, kartlar, sartnameler))   # V-5d2-10
                veri = DZ.kayit_kur(girdi)
                return 201, {"id": database.itp_ekle_yaz(c, veri, k.ad, "tablet"), "surum": 0}
            kid = int(parca[0])
            tum = database.bolum_kayitlari(yol, "itp")
            kayit = next((r for r in tum if r["_id"] == kid), None)
            if kayit is None:
                raise _IstekHatasi(404, _("Kayıt bulunamadı; başka bir cihazda silinmiş olabilir."))
            if (uc == "kayit" and yontem == "DELETE") or uc in ("onay", "yeni-rev", "kopya"):
                return self._itp_islem(c, yontem, uc, kid, kayit, tum, kartlar, sartnameler, k)
            if uc == "form":
                # ?sayi_dili=tr|en: tablet arayüz dili (kayıtlı dilden farklı olabilir; YÜKSEK-2).
                # Yoksa (eski istemci) istek dili; boş / tekrarlı / başka değer 400.
                sd = parse_qs(u.query, keep_blank_values=True).get("sayi_dili")
                if sd is not None:
                    if len(sd) != 1:
                        raise DZ.FormHatasi(_("'{a}' alanı geçersiz: yalnız tr ya da en.").format(
                            a="sayi_dili"))
                    sd = DZ.sayi_dili_dogrula(sd[0])
                return 200, dict(DZ.form_uret(kayit, kartlar, sd), surum=kayit["_surum"])
            if uc == "kayit":                                  # PUT: taslağı güncelle
                g = _alanlar(self._govde(), ("form", "surum"))
                surum = _surum(g.get("surum"))
                girdi = DZ.form_oku(g.get("form"), kartlar, sartnameler)
                DZ.kaydet_denetimi(girdi, self._itp_ortami(c, kartlar, sartnameler))   # V-5d2-10
                yeni, __ = database.itp_guncelle_yaz(
                    c, kid, surum, lambda eski: DZ.taslak_guncelle(eski, girdi), k.ad, "tablet")
                return 200, {"surum": yeni}
            raise _IstekHatasi(404, _("bilinmeyen adres"))   # uç listesi _itp'de; buraya gelinmez

        def _itp_ortami(self, c, kartlar, sartnameler):
            from .itp import duzenleme as DZ
            f = firma_ayar.oku(c)
            return DZ.Ortam(f.ad, sartnameler, kartlar, f.ekstruzyon)

        def _itp_islem(self, c, yontem, uc, kid, kayit, tum, kartlar, sartnameler, k):
            """Plan 5d-3: onay, yeni rev, kopya, silme. Kurallar masaüstüyle ortak (app/itp/kayit.py;
            istek doğrulama app/itp/duzenleme.py); kilit görüntüsü (ağır) işlem DIŞINDA okunan
            kayıttan, yazma işlem İÇİNDE sürüm + kurallar taze listeyle yeniden denetlenerek."""
            from .itp import duzenleme as DZ, kayit as R
            with _bozuksa_409():
                veri = _meta_siz(kayit)
                kayitlar = [_meta_siz(r) for r in tum]
            f = firma_ayar.oku(c)
            ortam = DZ.Ortam(f.ad, sartnameler, kartlar, f.ekstruzyon)
            if uc == "kopya":                     # kaynak değişmez: sürüm istenmez (§3.2)
                g = _alanlar(self._govde(), ("no",))
                with _bozuksa_409():
                    yeni = DZ.kopya_hazirla(kayitlar, veri, g.get("no"), ortam)
                return 201, {"id": database.itp_ekle_yaz(c, yeni, k.ad, "tablet"), "surum": 0}
            g = _alanlar(self._govde(), {"onay": ("surum", "tarih", "not", "cevap"),
                                         "yeni-rev": ("surum", "rev"),
                                         "kayit": ("surum", "gerekce")}[uc])
            surum = _surum(g.get("surum"))
            if kayit["_surum"] != surum:          # kilit görüntüsü okunan kayıttan: sürüm aynı olmalı
                raise database.CakismaHatasi(_("Kayıt siz düzenlerken başka bir cihazda değiştirildi; "
                                               "güncel hali yüklendi, değişikliğinizi tekrar yapın."))
            if uc == "kayit":                     # DELETE: yalnız taslak (Düzenleyici+)
                with _bozuksa_409():
                    kilitli = R.kilitli(veri)
                if kilitli:                       # V-5d3-2: kilitli silme yalnız PC'den (Yönetici de 403)
                    raise database.YetkiHatasi(_(KILITLI_SIL_PC))
                with _bozuksa_409():
                    gerekce = DZ.sil_gerekcesi(veri, g.get("gerekce"))
                database.itp_sil_yaz(c, kid, surum, k.rol, gerekce, k.ad, "tablet",
                                     ip=self.client_address[0])
                return 200, {"tamam": True}
            if uc == "onay":
                try:
                    with _bozuksa_409():
                        onayli = DZ.onay_hazirla(veri, kid, surum, g.get("tarih"), g.get("not"), k.ad,
                                                 ortam, cevap=g.get("cevap"))
                except DZ.SoruGerekli as e:       # V-K-4: aktarımdan sonra değişti; hiçbir şey yazılmadı
                    return 200, {"durum": "soru", "soru": e.soru.json()}
                try:
                    yeni, __ = database.itp_guncelle_yaz(c, kid, surum, lambda eski: onayli, k.ad,
                                                         "tablet")
                except R.KayitHatasi as e:        # işlem içi kural (örn. müşteri arada pasifleşti):
                    raise DZ.OnDenetimHatasi(str(e)) from None   # ön denetimle aynı 409 (DÜŞÜK-4)
                return 200, {"surum": yeni}
            with _bozuksa_409():
                eski, yeni = DZ.yeni_rev_hazirla(kayitlar, veri, g.get("rev"), ortam)
            return 201, {"id": database.itp_rev_yaz(c, kid, surum, eski, yeni, k.ad, "tablet"),
                         "surum": 0}

        # ── dosyalar ────────────────────────────────────────────────
        def _apk(self):
            if not os.path.isfile(APK_YOLU):
                return self._gonder(404, "APK henüz derlenmedi: python tools/apk_derle.py"
                                    .encode("utf-8"), "text/plain; charset=utf-8")
            with open(APK_YOLU, "rb") as f:
                self._gonder(200, f.read(), "application/vnd.android.package-archive")

        def _dosya(self, yol):
            ad = "index.html" if yol in ("", "/") else yol[1:]
            # Beyaz liste: tablet/web/ düz klasör; ad yalnız [A-Za-z0-9_.-], noktayla başlamaz.
            # Böylece "\\host\pay" (UNC → SMB/NTLM), "C:/..", "..\" dosya sistemine hiç sorulmaz
            tam = os.path.join(ARAYUZ, ad)
            if not DOSYA_ADI.fullmatch(ad) or not os.path.isfile(tam):
                return self._gonder(404, b"bulunamadi", "text/plain; charset=utf-8")
            tur = mimetypes.guess_type(tam)[0] or "application/octet-stream"
            if tur.startswith("text/") or tur.endswith("javascript"):
                tur += "; charset=utf-8"
            with open(tam, "rb") as f:
                self._gonder(200, f.read(), tur)

    return Isleyici


def _kullanici_json(k):
    return {"ad": k.ad, "ad_soyad": k.ad_soyad, "rol": k.rol, "rol_adi": kimlik.ROL_ADI[k.rol],
            "duzenleyebilir": kimlik.yetkili(k.rol, kimlik.DUZENLEYICI)}


def _talep_json(t, k):
    """Tablete giden cihaz satırı: özet / bekleme jetonu yok; rol adı isteğin dilinde. kendi: isteyen
    Yöneticinin kendi talebi (tablette onay düğmesi yerine masaüstü notu, V-CE-17)."""
    return {"id": t["id"], "kullanici": t["kullanici"], "ad_soyad": t["ad_soyad"],
            "rol_adi": _(kimlik.ROL_ADI.get(t["rol"], t["rol"])), "ad": t["ad"], "durum": t["durum"],
            "kod": t["kod"], "ip": t["ip"], "olusturma": t["olusturma"],
            "son_kullanim": t["son_kullanim"], "kendi": t["kullanici_id"] == k.id}


@contextlib.contextmanager
def _bozuksa_409():
    """Elle bozulmuş kayıt (eksik / yanlış türde alan) okuma / hazırlamada: 500 değil 409. Yalnız
    bu bölüm sarılır; yazma katmanındaki beklenmeyen hata genel 500 yolunu izler (5d-3 DÜŞÜK-1)."""
    try:
        yield
    except (KeyError, TypeError, AttributeError):
        traceback.print_exc(file=sys.stderr)
        raise _IstekHatasi(409, _("Kayıt bozuk; masaüstü programdan kontrol edin.")) from None


def _meta_siz(kayit):
    """Veritabanı satırından kayıt verisi (_id / _surum meta alanları çıkar)."""
    return {a: x for a, x in kayit.items() if not a.startswith("_")}


def _itp_rev_bilgisi(kayitlar, kayit):
    """Tablet detay düğmeleri (5d-3): en son revizyon mu (Yeni rev), yeni rev'de rev sorulur mu.
    Bozuk kayıtta False (düğme gizlenir; sunucu yine denetler)."""
    from .itp import kayit as R
    try:
        return {"en_yuksek": R.en_yuksek_mi(kayitlar, kayit), "rev_sorulur": R.rev_sorulur(kayit)}
    except (KeyError, TypeError, AttributeError, ValueError):
        return {"en_yuksek": False, "rev_sorulur": False}


def _alanlar(g, izinli):
    """Gövdenin üst alanları yalnız izinli olanlar (bilinmeyen alan 400; sessiz yok sayma yok)."""
    fazla = sorted(str(a) for a in g if a not in izinli)
    if fazla:
        raise _IstekHatasi(400, _("İstekte bilinmeyen alan: {a}").format(a=", ".join(fazla)))
    return g


def _itp_secenekler(kartlar, sartnameler):
    """Tablet ITP formunun seçim listeleri (5d-2 §3.2). Değerler Türkçe / sabit (kayda gider),
    etiketler isteğin dilinde. Müşteriden YALNIZ id, ad, durum, varsayılan şartname seçimi (V-M-8).
    Şartname satırı musteri_id taşır: tablet listeyi seçili müşteriye süzer; varsayılan öneri yalnız
    o müşterinin şartnamelerinden (2026-12-07, V-5d2-23; sunucu ayrıca form_oku'da 400 verir)."""
    from . import musteri as musteri_kural
    from .itp import kaplama as KAPL
    from .itp.dokuman import (AMACLAR, DIS_KAPLAMALAR, EPOKSI_KAPLAMALAR, IC_KAPLAMALAR,
                              KAPLAMA_SINIFLARI, PSL_DEGERLERI, URETIM_ETIKETI, URETIM_STANDARTLARI)
    from .itp.olustur import SABLON_GORUNEN, SABLONLAR, sablon_modulu
    from .itp.sartname import musteri_suz
    from .itp.siparis_secim import secim_satirlari
    from .itp.veri.api5l_47 import MALZEME

    def sec(degerler):
        return [[d, deger(d)] for d in degerler]
    return {
        "sablonlar": [{"id": s, "ad": _(SABLON_GORUNEN[s]), "format": sablon_modulu(s).FORMAT,
                       "dil": sablon_modulu(s).DIL} for s in SABLONLAR],
        "uretim_standartlari": [[u, _(URETIM_ETIKETI[u])] for u in URETIM_STANDARTLARI],
        "psl": sec(PSL_DEGERLERI),
        "kaliteler": {p: [m["grade"] for m in MALZEME if m["psl"] == p] for p in PSL_DEGERLERI},
        "amaclar": sec(AMACLAR), "dis_kaplamalar": sec(DIS_KAPLAMALAR),
        "ic_kaplamalar": sec(IC_KAPLAMALAR),
        "kaplama_siniflari": {d: list(s) for d, s in KAPLAMA_SINIFLARI.items()},
        # kod partisi G (V-P7-1): dış kaplama → standartlar (ilki varsayılan); "dış|standart" →
        # sınıflar (sınıfsızda anahtar yok); epoksi kaleminde kat kalınlıkları µm
        "kaplama_standartlari": {d: list(KAPL.standartlar(d)) for d in DIS_KAPLAMALAR},
        "standart_siniflari": {f"{d}|{s}": list(KAPL.siniflar(d, s)) for d in DIS_KAPLAMALAR
                               for s in KAPL.standartlar(d) if KAPL.siniflar(d, s)},
        "epoksi_kaplamalar": list(EPOKSI_KAPLAMALAR),
        "musteriler": [{"id": i, "ad": r["ad"], "durum": r.get("durum", "aktif"),
                        "varsayilan": musteri_kural.varsayilan_secim(
                            r, musteri_suz(sartnameler, i))[0]}
                       for i, r in kartlar.items() if isinstance(r.get("ad"), str)],
        "sartnameler": [dict(s, musteri_id=sartnameler[s["id"]].get("musteri_id"))
                        for s in secim_satirlari(sartnameler)],
    }


def _veri(g):
    v = g.get("veri")
    if not isinstance(v, dict):
        raise _IstekHatasi(400, _("'veri' alanı bir nesne olmalı."))
    v = {a: d for a, d in v.items() if not str(a).startswith("_")}   # _id/_surum meta değil
    for a, d in v.items():
        if not (isinstance(d, dict) if a in IC_ICE else (d is None or isinstance(d, str))):
            raise _IstekHatasi(400, _("'{a}' alanı geçersiz türde.").format(a=a))
    if not (v.get("no") or "").strip():
        raise _IstekHatasi(400, _("Kayıt numarası (No) boş olamaz."))
    return v


def _surum(s):
    try:
        return int(s)
    except (TypeError, ValueError):
        raise _IstekHatasi(400, _("Kayıt sürümü (surum) eksik ya da geçersiz."))


class _Sunucu(ThreadingHTTPServer):
    daemon_threads = True
    tls = None          # ssl.SSLContext; None = düz HTTP (yalnız testler)
    veri_yolu = None

    def finish_request(self, request, client_address):
        # TLS el sıkışması bağlantının kendi iş parçacığında ve süre sınırıyla: yavaş/kötü
        # niyetli tek bağlantı kabul döngüsünü (diğer tabletleri) bekletemez
        request.settimeout(ISTEK_ZAMAN_ASIMI)
        if self.tls is not None:
            request = self.tls.wrap_socket(request, server_side=True)
        super().finish_request(request, client_address)

    def handle_error(self, request, client_address):
        # Tablet bağlantıyı erken kapattı (yenileme, uyku), TLS'siz/bozuk el sıkışma, zaman
        # aşımı: konsola traceback basma (Antigravity BULGU-05); diğer hatalar raporlanır
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError,
                                          ConnectionAbortedError, ssl.SSLError,
                                          socket.timeout)):
            return
        super().handle_error(request, client_address)


def tls_baglami(crt, key):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(crt, key)
    return ctx


def kur(veri_yolu=None, ev="0.0.0.0", port=PORT, tls=None):
    """Başlatılmamış sunucu (serve_forever çağıran başlatır). tls: (crt, key) yolları."""
    srv = _Sunucu((ev, port), _isleyici())
    srv.veri_yolu = veri_yolu or database.db_yolu()
    if tls:
        srv.tls = tls_baglami(*tls)
    return srv


# ── sertifika ───────────────────────────────────────────────────────
def _openssl():
    adaylar = [shutil.which("openssl")] + [
        os.path.join(os.environ.get(k, ""), "Git", alt, "openssl.exe")
        for k in ("ProgramFiles", "ProgramW6432", "LOCALAPPDATA")
        for alt in (r"usr\bin", r"mingw64\bin", r"ucrt64\bin")]
    for a in adaylar:
        if a and os.path.isfile(a):
            return a
    raise SystemExit("HATA: OpenSSL bulunamadı (Git for Windows ile gelir). Sertifika "
                     "üretilemedi; HTTPS olmadan sunucu başlatılmaz.")


def sertifika_hazirla(klasor=TLS_KLASOR):
    """data/tls/sunucu.crt + sunucu.key (yoksa üretir: EC P-256, 10 yıl). Döner: (crt, key)."""
    crt, key = os.path.join(klasor, "sunucu.crt"), os.path.join(klasor, "sunucu.key")
    if os.path.isfile(crt) and os.path.isfile(key):
        return crt, key
    os.makedirs(klasor, exist_ok=True)
    subprocess.run([_openssl(), "req", "-x509", "-newkey", "ec", "-pkeyopt",
                    "ec_paramgen_curve:prime256v1", "-nodes", "-days", "3650",
                    "-subj", "/CN=Kalite YS tablet sunucusu",
                    "-addext", f"subjectAltName=IP:{yerel_ip()},IP:127.0.0.1,DNS:localhost",
                    "-keyout", key, "-out", crt],
                   check=True, capture_output=True)
    return crt, key


def parmak_izi(crt):
    """Sertifikanın SHA-256 parmak izi (DER; küçük harf onaltılı) — APK buna sabitlenir."""
    with open(crt, encoding="ascii") as f:
        return hashlib.sha256(ssl.PEM_cert_to_DER_cert(f.read())).hexdigest()


def yerel_ip():
    """Tabletin bağlanacağı yerel ağ adresi (internete paket gitmez; UDP connect yalnız
    yönlendirme tablosundan arayüz seçer)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main():
    # Şema yükseltmesi (1/2 → 3, önce yedek) ve kullanıcı kontrolü: masaüstü hiç açılmadan
    # sunucu başlatılırsa kimlik tabloları olmazdı
    try:
        db = database.Database()
    except database.VeritabaniHatasi as e:
        raise SystemExit(f"HATA: {e}")
    kurulum = kimlik.kurulum_gerekli(db._c)
    db._c.close()
    if kurulum:
        raise SystemExit("HATA: Henüz kullanıcı yok. Önce masaüstü programını açıp yönetici "
                         "hesabını oluşturun, tablet kullanıcılarını Kullanıcılar sayfasından ekleyin.")
    crt, key = sertifika_hazirla()
    srv = kur(tls=(crt, key))
    iz = parmak_izi(crt)
    print("Kalite Yönetim Sistemi — tablet sunucusu (HTTPS)")
    print(f"  Tablette sunucu adresi : https://{yerel_ip()}:{PORT}")
    print(f"  Sertifika parmak izi   : {iz[:16]}…{iz[-16:]}")
    print(f"  Veri                   : {database.db_yolu()}")
    print("  Tablette kendi kullanıcı adınız ve şifrenizle giriş yapın. Yeni tablet ilk girişte")
    print("  Yönetici onayı ister (masaüstünde Yönetici oturumu ya da onaylı başka tablet).")
    print("Durdurmak için Ctrl+C")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
