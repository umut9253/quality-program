# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Public README için TABLET ekran görüntüleri (QUALITY PROGRAM kökünden:
`python tools/tablet_ekran_goruntuleri.py [hedef-klasor]`; varsayılan tools/public_kopya/ekran).

Tekrar üretilebilir ve güvenli: gerçek veriye, kayıt defterine ve ağa dokunmaz.
- Veritabanı geçici klasörde; kurgusal veri tools/readme_ekran_goruntuleri.py'den (aynı kayıtlar,
  kopyalanmaz). Yönetici "admin" / "J. Smith" (dili İngilizce) için cihaz app/cihaz.py ile onaylanır.
- Tablet sunucusu (app/sunucu.py) bu süreçte, 127.0.0.1'de rastgele portta, testlerdeki gibi düz
  HTTP ile açılır (tests/test_sunucu.py `ortam`): gerçek TLS anahtarı / sunucu ayarı kullanılmaz.
- Tarayıcı: kurulu Microsoft Edge (yoksa Chrome) headless, geçici profil; Chrome DevTools Protocol
  websocket-client ile sürülür. Giriş formu gerçek akışla doldurulur (cihaz anahtarı localStorage'a).
- ITP önizlemesi standart değeri ve şablon metni taşır (public depoda ikisi de yok): bu kısımlar
  görüntü alınmadan önce sayfaya eklenen stille bulanıklaştırılır (_BULANIK_CSS).
Bitişte sunucu, tarayıcı ve geçici klasörler kapatılır / silinir; hata anlamlı mesajla çıkar."""
import base64
import contextlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
sys.path.insert(0, str(KOK / "tools"))

import readme_ekran_goruntuleri as R  # noqa: E402  (kurgusal veri ve oturum)

from app import cihaz as CZ  # noqa: E402
from app import database, kimlik, sunucu  # noqa: E402
from app.dil_en import EN  # noqa: E402

VARSAYILAN_DIZIN = R.VARSAYILAN_DIZIN
YATAY, DIKEY = (1280, 800), (800, 1280)
CIHAZ = "readme-tablet-cihaz-anahtari-0001"      # kurgusal cihaz anahtarı (base64url karakterleri)
EDITOR, EDITOR_AD, EDITOR_CIHAZ = "abrown", "A. Brown", "readme-tablet-cihaz-anahtari-0002"
TARAYICILAR = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
               r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
               r"C:\Program Files\Google\Chrome\Application\chrome.exe",
               r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"]
# Standart / şablon içeriği public depoda yok (tools/public_kopya/iskelet): önizlemede bu içeriği taşıyan
# yerler görüntüden önce bulanıklaştırılır. Sayfa önizlemesinde ilk iki sayfa (belge bilgisi, sipariş
# kalemleri: kurgusal) açık; sonraki sayfalarda (ITP planı) kalın başlık hücreleri dışında her hücre;
# satır kartlarında kabul metni / tablosu / iz / künye; hücre düzeltme formunun metin kutusu.
_BULANIK_CSS = (".itp-sayfa:nth-of-type(n+3) td:not([style*='font-weight']), .itp-metin, .itp-tablo, "
                ".itp-iz, .itp-kunye, .itp-elle, .itp-islem textarea { filter: blur(3px); }")


class AracHatasi(RuntimeError):
    pass


# ── geçici veritabanı ───────────────────────────────────────────────────────────────────────
@contextlib.contextmanager
def gecici_veritabani():
    """(db, gecici_klasör): readme verisiyle kurulu geçici DB; çıkışta yollar geri, klasör silinir."""
    gecici = tempfile.mkdtemp(prefix="kys_tablet_veri_")
    eski = (database.DATA_DIR, database.DATA_FILE, database.BACKUP_DIR,
            database.Database.__dict__["_kaynak_oku"])
    db = None
    try:
        database.DATA_DIR = os.path.join(gecici, "data")
        database.DATA_FILE = os.path.join(database.DATA_DIR, "data.json")   # yok: taşıma yapılmaz
        database.BACKUP_DIR = os.path.join(gecici, "yedek")
        database.Database._kaynak_oku = staticmethod(
            lambda: {**{b: [] for b in database.SECTIONS}, **R.kurgusal_kaynak()})
        db = database.Database()
        R._veritabani_kur(db)
        _cihaz_onayla(db, R.KULLANICI, R.SIFRE, CIHAZ)
        yield db, gecici
    finally:
        if db is not None:
            db._c.close()
        (database.DATA_DIR, database.DATA_FILE, database.BACKUP_DIR,
         database.Database._kaynak_oku) = eski
        shutil.rmtree(gecici, ignore_errors=True)


def _cihaz_onayla(db, ad, sifre, anahtar):
    """tests/test_sunucu.py cihaz_onayla kalıbı: talep + Yönetici onayı (app/cihaz.py kuralları)."""
    k = kimlik.giris(db._c, ad, sifre, olay_yaz=False)
    durum, s = CZ.giris_sonrasi(db._c, k, anahtar, "Android · Example Tab · WebView", "10.0.0.21")
    if durum == CZ.BEKLIYOR:
        cid = db._c.execute("SELECT id FROM cihazlar WHERE bekleme_ozet = ?",
                            (CZ._ozet(s["bekleme"]),)).fetchone()[0]
        CZ.karar_ver(db._c, cid, s["kod"], True, R.KULLANICI)
    db._c.execute("DELETE FROM oturumlar")
    db._c.commit()


def cihaz_talebi_ac(db):
    """Düzenleyici A. Brown yeni tabletten giriş yapmış gibi: Yönetici onayı bekleyen talep."""
    kimlik.kullanici_ekle(db._c, EDITOR, R.SIFRE, kimlik.DUZENLEYICI, EDITOR_AD)
    k = kimlik.giris(db._c, EDITOR, R.SIFRE, olay_yaz=False)
    durum, _ = CZ.giris_sonrasi(db._c, k, EDITOR_CIHAZ, "Android · Example Tab S · Chrome",
                                "10.0.0.37")
    db._c.commit()
    if durum != CZ.BEKLIYOR:
        raise AracHatasi(f"Cihaz talebi açılamadı (durum: {durum})")


# ── tarayıcı (Chrome DevTools Protocol) ─────────────────────────────────────────────────────
def tarayici_bul():
    for yol in TARAYICILAR:
        if os.path.isfile(yol):
            return yol
    raise AracHatasi("Microsoft Edge ya da Google Chrome bulunamadı: " + "; ".join(TARAYICILAR))


def _bos_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Sayfa:
    """Tek sekmeye CDP komutu gönderir (yanıtı id ile bekler; olaylar atlanır)."""

    def __init__(self, ws_adresi):
        import websocket   # websocket-client (kurulu paket)
        self.ws = websocket.create_connection(ws_adresi, timeout=60, suppress_origin=True)
        self.n = 0

    def __call__(self, yontem, **parametre):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": yontem, "params": parametre}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get("id") == self.n:
                if "error" in m:
                    raise AracHatasi(f"{yontem}: {m['error']}")
                return m.get("result", {})

    def js(self, ifade):
        r = self("Runtime.evaluate", expression=ifade, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise AracHatasi(f"Sayfada JS hatası: {r['exceptionDetails'].get('exception', r)}\n{ifade}")
        return r["result"].get("value")

    def bekle(self, kosul, ne, sure=30):
        """DOM koşulu (JS ifadesi) doğru olana dek; olmazsa sayfadaki hata metniyle çıkar."""
        son = time.monotonic() + sure
        while time.monotonic() < son:
            if self.js(f"!!({kosul})"):
                return
            time.sleep(0.1)
        ekran = self.js("(document.querySelector('.hata-kutu, .form-mesaj:not(:empty)') || {})"
                        ".textContent || ''")
        raise AracHatasi(f"Zaman aşımı ({sure} sn): {ne}. Sayfadaki ileti: {ekran!r}")

    def boyut(self, olcu):
        self("Emulation.setDeviceMetricsOverride", width=olcu[0], height=olcu[1],
             deviceScaleFactor=1, mobile=False,
             screenOrientation={"type": "landscapePrimary" if olcu[0] > olcu[1]
                                else "portraitPrimary", "angle": 0 if olcu[0] > olcu[1] else 90})

    def kaydet(self, yol):
        self.js("document.fonts.ready.then(() => new Promise(r => requestAnimationFrame("
                "() => requestAnimationFrame(r))))")
        veri = self("Page.captureScreenshot", format="png")["data"]
        yol = Path(yol)
        yol.parent.mkdir(parents=True, exist_ok=True)
        yol.write_bytes(base64.b64decode(veri))
        print(yol)
        return yol


@contextlib.contextmanager
def tarayici():
    """Headless Edge/Chrome, geçici profil; çıkışta süreç kapanır, profil silinir."""
    port, profil = _bos_port(), tempfile.mkdtemp(prefix="kys_tablet_profil_")
    surec = subprocess.Popen(
        [tarayici_bul(), "--headless=new", f"--remote-debugging-port={port}",
         f"--user-data-dir={profil}", "--ignore-certificate-errors", "--no-first-run",
         "--no-default-browser-check", "--disable-extensions", "--hide-scrollbars",
         "--force-color-profile=srgb", "--lang=en-US", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    sayfa = None
    try:
        son = time.monotonic() + 30
        ws = None
        while ws is None:
            if surec.poll() is not None:
                raise AracHatasi(f"Tarayıcı açılır açılmaz kapandı (çıkış {surec.returncode})")
            if time.monotonic() > son:
                raise AracHatasi("Tarayıcının hata ayıklama portu 30 sn içinde açılmadı")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as y:
                    ws = next((h["webSocketDebuggerUrl"] for h in json.load(y)
                               if h.get("type") == "page"), None)
            except OSError:
                pass
            if ws is None:
                time.sleep(0.2)
        sayfa = Sayfa(ws)
        sayfa("Emulation.setEmulatedMedia",
              features=[{"name": "prefers-color-scheme", "value": "dark"}])
        yield sayfa
    finally:
        if sayfa is not None:
            with contextlib.suppress(Exception):
                sayfa("Browser.close")
            sayfa.ws.close()
        try:
            surec.wait(10)
        except subprocess.TimeoutExpired:
            surec.kill()
            surec.wait(10)
        for _ in range(20):   # Windows: kapanan süreç profil dosyalarını kısa süre tutar
            shutil.rmtree(profil, ignore_errors=True)
            if not os.path.exists(profil):
                break
            time.sleep(0.25)


@contextlib.contextmanager
def tablet_sunucusu(db):
    srv = sunucu.kur(database.db_yolu(), "127.0.0.1", 0)
    is_parcacigi = threading.Thread(target=srv.serve_forever, daemon=True)
    is_parcacigi.start()
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}"
    finally:
        srv.shutdown()
        srv.server_close()
        is_parcacigi.join(10)


# ── ekranlar ────────────────────────────────────────────────────────────────────────────────
ICERIK_HAZIR = ("document.querySelector('#icerik').children.length && "
                "!document.querySelector('#icerik .yukleniyor')")
PANEL_HAZIR = ("document.getElementById('perde').open && "
               "!document.querySelector('#panel-govde .yukleniyor')")


def _m(metin):
    """Arayüzdeki İngilizce düğme metni (app/dil_en.py katalogu), JS dizesi olarak."""
    return json.dumps(EN[metin])


def _bolum(s, ad, ne):
    s.js(f"location.hash = '#{ad}'")
    s.bekle(f"location.hash === '#{ad}' && document.querySelector("
            f"'.menu-dugme[data-bolum={ad}][aria-current=page]') && {ICERIK_HAZIR}", ne)


def _cek(s, adres, dizin, db):
    yollar = []
    s.boyut(YATAY)
    s("Page.navigate", url=adres + "/")
    s.bekle("document.readyState === 'complete'", "ilk sayfa yüklemesi")
    s.js(f"localStorage.setItem('cihaz_anahtari', '{CIHAZ}'); localStorage.setItem('dil_son', 'en');"
         "localStorage.setItem('itp_gorunum', 'form'); sessionStorage.clear()")
    s("Page.reload")
    s.bekle("document.readyState === 'complete' && !document.getElementById('giris').hidden && "
            "document.documentElement.lang === 'en' && "
            f"document.getElementById('giris-dugme').textContent === {_m('Giriş yap')}",
            "İngilizce giriş ekranı")
    s.js(f"document.getElementById('giris-ad').value = {json.dumps(R.KULLANICI)};"
         f"document.getElementById('giris-sifre').value = {json.dumps(R.SIFRE)};"
         "document.activeElement.blur()")
    yollar.append(s.kaydet(dizin / "08-tablet-login.png"))

    s.js("document.getElementById('giris-formu').requestSubmit()")
    s.bekle(f"document.getElementById('giris').hidden && {ICERIK_HAZIR} && "
            "document.getElementById('kullanici').textContent.indexOf('J. Smith') === 0",
            "girişten sonra ana sayfa")
    yollar.append(s.kaydet(dizin / "09-tablet-home.png"))

    _bolum(s, "wps", "WPS listesi")
    s.bekle("document.querySelectorAll('#icerik .kayit').length >= 5", "WPS kayıtları")
    yollar.append(s.kaydet(dizin / "10-tablet-wps.png"))

    # kayıt ayrıntısı: sertifika (WPS ayrıntısında «Yok» değeri tablette çevrilmeden görünür)
    _bolum(s, "cert", "sertifika listesi")
    s.js("Array.from(document.querySelectorAll('#icerik .kayit'))"
         ".find(b => b.textContent.indexOf('EX-WLD-003') === 0).click()")
    s.bekle(PANEL_HAZIR + " && document.querySelector('#panel-govde dl')", "sertifika ayrıntısı")
    yollar.append(s.kaydet(dizin / "11-tablet-certificate-detail.png"))
    s.js("paneliKapat()")

    _bolum(s, "itp", "ITP listesi")
    s.bekle("document.querySelectorAll('#icerik .kayit').length === 2", "ITP kayıtları")
    yollar.append(s.kaydet(dizin / "12-tablet-itp-list.png"))

    # ACME taslağı: düzenleyici açılır, «Oluştur» (kurgusal sipariş soru sormadan oluşmalı)
    # CSP satır içi <style>'ı engeller; CSSOM ile sayfanın kendi stil sayfasına kural eklenir
    s.js("const ss = document.styleSheets[0]; ss.insertRule(" + json.dumps(_BULANIK_CSS) +
         ", ss.cssRules.length)")
    s.js("Array.from(document.querySelectorAll('#icerik .kayit'))"
         ".find(b => b.textContent.indexOf('ITP-DEMO-001') === 0).click()")
    s.bekle(PANEL_HAZIR + " && document.querySelector('.itp-detay .islem-cubugu')", "ITP ayrıntısı")
    s.js("Array.from(document.querySelectorAll('.itp-detay .islem-cubugu button'))"
         f".find(b => b.textContent === {_m('Düzenle')}).click()")
    s.bekle(PANEL_HAZIR + " && document.querySelector('.itp-duzen .itp-yapiskan')", "ITP düzenleyici")
    s.js("Array.from(document.querySelectorAll('.itp-yapiskan button'))"
         f".find(b => b.textContent === {_m('Oluştur')}).click()")
    s.bekle("!document.querySelector('.itp-yapiskan button').disabled && "
            f"document.querySelector('.itp-duzen > .form-mesaj').textContent !== {_m('Oluşturuluyor…')}",
            "ITP «Oluştur» yanıtı", sure=60)
    if not s.js("document.querySelectorAll('.itp-sayfa-tablo').length >= 3"):
        raise AracHatasi("ITP önizlemesi oluşmadı: " + s.js(
            "(document.querySelector('.itp-duzen') || {}).innerText || ''")[:600])
    s.bekle("getComputedStyle(document.querySelector('.itp-metin')).filter.indexOf('blur') === 0",
            "önizleme bulanıklığı uygulandı")
    yollar.append(s.kaydet(dizin / "13-tablet-itp-editor.png"))

    # dikey: Form / Önizleme geçişi (Önizleme seçili)
    s.boyut(DIKEY)
    s.bekle("getComputedStyle(document.querySelector('.itp-gorunum-cubugu')).display !== 'none'",
            "dikey görünüm geçiş çubuğu")
    s.js("Array.from(document.querySelectorAll('.itp-gorunum-cubugu button'))"
         f".find(b => b.textContent === {_m('Önizleme')}).click()")
    s.bekle("document.querySelector('.itp-duzen').getAttribute('data-gorunum') === 'onizleme' && "
            "getComputedStyle(document.querySelector('.itp-form-panesi')).display === 'none'",
            "dikey önizleme")
    yollar.append(s.kaydet(dizin / "14-tablet-itp-portrait.png"))

    # hücre düzeltme formu (önizleme satır kartında «Hücreyi düzelt»; dikeyde tam genişlik)
    s.js("Array.from(document.querySelectorAll('.itp-satir .islem-cubugu button'))"
         f".find(x => x.textContent === {_m('Hücreyi düzelt')}).click()")
    s.bekle("document.querySelector('.itp-islem textarea')", "hücre düzeltme formu")
    s.js("document.querySelector('.itp-islem').scrollIntoView({block: 'center'})")
    yollar.append(s.kaydet(dizin / "15-tablet-itp-correct-cell.png"))
    s.boyut(YATAY)
    s.js("paneliKapat()")

    # Yönetici: bekleyen cihaz talebi (şerit + onay paneli)
    cihaz_talebi_ac(db)
    s.js("cihazTalepleriYokla().then(() => cihazPaneli())")
    s.bekle(PANEL_HAZIR + " && document.querySelector('.cihaz-talep .onay-kodu') && "
            "!document.getElementById('cihaz-serit').hidden", "cihaz onay paneli")
    yollar.append(s.kaydet(dizin / "16-tablet-device-approval.png"))

    # ── çevrimdışı salt okunur okuma ──────────────────────────────────────────────────────────
    # Keystore köprüsü (window.Erisim) tarayıcıda yok; çevrimdışı arayüz kabuğu (şerit, salt okunur
    # menü, giriş kartı) yüklü sayfanın üzerine uygulanır — kullanıcının gördüğü ekranın birebir
    # aynısı, kripto/çözme taklidi gerektirmez. Gösterilen veriler yine kurgusaldır.
    ESITLEME = "new Date(2026, 11, 18, 15, 0).getTime()"   # sabit "son eşitleme": tekrar üretilebilir
    s.js("paneliKapat(); document.getElementById('cihaz-serit').hidden = true")
    _bolum(s, "ana", "çevrimdışı öncesi ana sayfa")
    s.js("cevrimdisi.acik = true;"
         "['dil', 'yenile', 'esitle'].forEach(function (id) { document.getElementById(id).hidden = true; });"
         "document.getElementById('baglan').hidden = false;"
         "document.getElementById('baglanti').textContent = t('Çevrimdışı');"
         "var sr = document.getElementById('cevrimdisi-serit');"
         f"sr.textContent = t('Çevrimdışı — son eşitleme: {{zaman}}', {{ zaman: zamanYaz({ESITLEME}) }});"
         "sr.hidden = false")
    s.bekle("!document.getElementById('cevrimdisi-serit').hidden", "çevrimdışı şerit")
    yollar.append(s.kaydet(dizin / "18-tablet-offline-home.png"))

    # çevrimdışı giriş kartı: oturum temizlenip sayfa yeniden yüklenir (giriş ekranı gelir),
    # form yerine kart gösterilir
    s.js("sessionStorage.clear()")
    s("Page.reload")
    s.bekle("document.readyState === 'complete' && !document.getElementById('giris').hidden && "
            "document.documentElement.lang === 'en'", "çevrimdışı giriş için giriş ekranı")
    s.js("document.getElementById('giris-formu').hidden = true;"
         "document.getElementById('giris-cevrimdisi').hidden = false;"
         "document.getElementById('cevrimdisi-bilgi').textContent = "
         f"t('{{ad}} · son eşitleme: {{zaman}}', {{ ad: 'J. Smith', zaman: zamanYaz({ESITLEME}) }});"
         "document.getElementById('cevrimdisi-ac').hidden = false")
    s.bekle("!document.getElementById('giris-cevrimdisi').hidden", "çevrimdışı giriş kartı")
    yollar.append(s.kaydet(dizin / "17-tablet-offline-login.png"))
    return yollar


def goruntuleri_al(dizin):
    dizin = Path(dizin)
    with gecici_veritabani() as (db, _), tablet_sunucusu(db) as adres, tarayici() as s:
        return _cek(s, adres, dizin, db)


def main(dizin=None):
    try:
        return goruntuleri_al(Path(dizin) if dizin else VARSAYILAN_DIZIN)
    except AracHatasi as h:
        sys.exit(f"HATA: {h}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
