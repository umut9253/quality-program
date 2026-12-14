# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Public README için ekran görüntüleri (QUALITY PROGRAM kökünden:
`python tools/readme_ekran_goruntuleri.py [hedef-klasor]`; varsayılan hedef tools/public_kopya/ekran).

Tekrar üretilebilir ve güvenli: gerçek veriye, kayıt defterine ve ağa dokunmaz.
- Veritabanı: geçici klasörde (tempfile) kurulur; database.DATA_DIR/BACKUP_DIR oraya yönlendirilir.
- QSettings: tests/conftest.py'deki gibi (kuruluş, uygulama) kurucusu INI biçimine çevrilir ve yol
  geçici klasöre verilir (Windows kayıt defteri HKCU\\Software\\KaliteYS'e yazılmaz). Yalıtım
  doğrulanmadan hiçbir pencere kurulmaz.
- Gemini/ağ: STDPage.auto_check_standards ve oto_kontrol_zamanlayici devre dışı (tests/test_arayuz_hizi.py).
- Veri tamamen kurgusaldır (aşağıdaki sabitler): gerçek kurum/kişi/belge numarası, şartname metni ve
  standart tablo değeri YOKTUR. ITP ekranında belge önizlemesi (standart değeri taşıyabilir) hiç
  üretilmez: kayıt "Oluştur"a basılmadan açılır.
- Arayüz dili İngilizce, oturum kurgusal "admin" / "J. Smith" (Yönetici), gerçek MainWindow."""
import atexit
import os
import shutil
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")   # piksel ölçeksiz

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

from PySide6 import QtCore  # noqa: E402

# ── QSettings yalıtımı: uygulama modülleri içe aktarılmadan ÖNCE (tests/conftest.py ile aynı) ──
_Gercek = QtCore.QSettings


class _GeciciAyarlar(_Gercek):
    def __init__(self, *a, **k):
        if len(a) in (1, 2) and all(isinstance(x, str) for x in a) and not k:
            super().__init__(_Gercek.Format.IniFormat, _Gercek.Scope.UserScope, *a)
        else:
            super().__init__(*a, **k)


_AYAR_KLASORU = tempfile.mkdtemp(prefix="kys_readme_ayar_")
atexit.register(shutil.rmtree, _AYAR_KLASORU, ignore_errors=True)
QtCore.QSettings = _GeciciAyarlar
_GeciciAyarlar.setDefaultFormat(_Gercek.Format.IniFormat)
_GeciciAyarlar.setPath(_Gercek.Format.IniFormat, _Gercek.Scope.UserScope, _AYAR_KLASORU)

from PySide6.QtGui import QFontDatabase  # noqa: E402
from PySide6.QtWidgets import QApplication, QSplitter  # noqa: E402

from app import database, dil, kimlik, theme  # noqa: E402
from app.itp import kayit as itp_kayit  # noqa: E402
from app.itp import sartname as sartname_kural  # noqa: E402
from app.itp.dokuman import Baslik, Kalem  # noqa: E402
from app import musteri as musteri_kural  # noqa: E402

VARSAYILAN_DIZIN = KOK / "tools" / "public_kopya" / "ekran"
GENISLIK, YUKSEKLIK = 1440, 900
GENISLIK_ITP = 1920   # ITP formu 1600'de düğme metnini kesiyor («Denetim kodları…» eklendi)
GENISLIK_TABLO = 1920   # tablolu sayfalar 1440'ta hücre metnini «…» ile kısaltıyor (2026-12-14)
FIRMA = "Example Pipe Co."
KULLANICI, AD_SOYAD, SIFRE = "admin", "J. Smith", "Readme-Demo-2026"
ACME = "ACME Gas Inc."
NORTHWIND = "Northwind Energy Ltd."
GLOBEX = "Globex Utilities Corp."
SARTNAME_AD = "ACME-PS-01 Line Pipe Specification"


def _gun(n):
    """Bugünden n gün sonrası (ISO) — sertifika durumları tarihten bağımsız kalsın."""
    return (date.today() + timedelta(days=n)).isoformat()


def _yazi_tipleri():
    """Offscreen platformda sistem yazı tipi yok (kutucuk çıkar): Windows yazı tiplerini yükler."""
    kok = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    for ad in ("segoeui.ttf", "segoeuib.ttf", "seguiemj.ttf", "seguisym.ttf",
                "msyh.ttc"):   # msyh: tam genişlikli "＋" (düğme etiketleri) için yedek
        if (kok / ad).exists():
            QFontDatabase.addApplicationFont(str(kok / ad))


# ── kurgusal veri ────────────────────────────────────────────────────────────────────────────
def _pqr(no, tarih, proses, dolgu, test, pwht="Yok", onisitma="Yok"):
    return {"no": no, "rev": "00", "tarih": tarih, "proses": proses, "metal": "P-1", "dolgu": dolgu,
            "onisitma": onisitma, "pwht": pwht, "akim": "90-110", "voltaj": "22-24",
            "hiz": "120-160", "polarite": "DCEP", "test": test, "lab": "Example Test Lab",
            "notlar": "Sample record"}


def _wps(no, tarih, pqr, proses, dolgu, poz, durum="Aktif", pwht="Yok"):
    return {"no": no, "rev": "00", "tarih": tarih, "pqr": pqr, "proses": proses, "metal": "P-1",
            "dolgu": dolgu, "pozisyon": poz, "onisitma": "Yok", "pwht": pwht, "akim": "90-110",
            "voltaj": "22-24", "hiz": "120-160", "polarite": "DCEP", "durum": durum, "notlar": ""}


def _std(no, org, baslik, benim, son, durum, kontrol=""):
    return {"no": no, "org": org, "title": baslik, "myVer": benim, "year": "", "lastVer": son,
            "manualLastVer": "", "lastCheck": kontrol, "status": durum, "notlar": ""}


def _cert(no, ad, kapsam, tarih, bitis_gun):
    return {"no": no, "ad": ad, "org": "Example CB", "kapsam": kapsam,
            "tarih": tarih, "bitis": _gun(bitis_gun), "notlar": ""}


def kurgusal_kaynak():
    """WPS / PQR / standart / sertifika (ilk kurulumda örnek veri yerine yüklenir)."""
    son = (date.today() - timedelta(days=3)).isoformat()
    return {
        "pqr": [_pqr("PQR-101", "2024-02-12", "GTAW", "ER70S-6", "Geçti"),
                _pqr("PQR-102", "2024-05-20", "SMAW", "E7018", "Geçti"),
                _pqr("PQR-103", "2024-09-03", "SAW", "EM12K", "Geçti", pwht="Var"),
                _pqr("PQR-104", "2025-03-18", "GMAW", "ER70S-6", "Geçti"),
                _pqr("PQR-105", "2026-10-30", "FCAW", "E71T-1", "Beklemede")],
        "wps": [_wps("WPS-201", "2024-03-01", "PQR-101", "GTAW", "ER70S-6", "1G"),
                _wps("WPS-202", "2024-03-01", "PQR-101", "GTAW", "ER70S-6", "5G"),
                _wps("WPS-203", "2024-06-10", "PQR-102", "SMAW", "E7018", "2G"),
                _wps("WPS-204", "2024-09-25", "PQR-103", "SAW", "EM12K", "1G", pwht="Var"),
                _wps("WPS-205", "2025-04-02", "PQR-104", "GMAW", "ER70S-6", "3G",
                     durum="Revizyon Bekliyor"),
                _wps("WPS-206", "2023-01-15", "PQR-102", "SMAW", "E7018", "4G", durum="İptal")],
        "std": [
            _std("API 5L", "API", "Specification for Line Pipe", "46th Ed.", "47th Ed.",
                 "guncelleme", son),
            _std("API 1104", "API", "Welding of Pipelines and Related Facilities", "22nd Ed.",
                 "22nd Ed.", "guncel", son),
            _std("API Q1", "API", "Specification for Quality Management System Requirements",
                 "10th Ed.", "10th Ed.", "guncel", son),
            _std("ISO 3183", "ISO", "Steel pipe for pipeline transportation systems", "2019",
                 "2019", "guncel", son),
            _std("ISO 21809-1", "ISO", "External coatings for buried or submerged pipelines",
                 "2018", "2018", "guncel", son),
            _std("ISO 9001", "ISO", "Quality management systems - Requirements", "2015", "2026",
                 "guncelleme", son),
            _std("ASTM A370", "ASTM", "Mechanical Testing of Steel Products", "2024", "",
                 "kontrol"),
            _std("ISO 10893-3", "ISO", "Non-destructive testing of steel tubes", "2020", "",
                 "manuel"),
            _std("ISO 11666", "ISO", "Non-destructive testing of welds - Ultrasonic testing", "2018",
                 "", "hata", son),
            _std("ISO 3834-2", "ISO", "Quality requirements for fusion welding of metallic materials",
                 "2021", "2021", "guncel", son),
            _std("ISO 9606-1", "ISO", "Qualification testing of welders - Fusion welding", "2017",
                 "2017", "guncel", son),
            _std("ISO 15614-1", "ISO", "Specification and qualification of welding procedures",
                 "2017", "2017", "guncel", son),
            _std("ISO 14001", "ISO", "Environmental management systems", "2015", "2026",
                 "guncelleme", son),
            _std("ASME IX", "ASME", "Welding, Brazing, and Fusing Qualifications", "2023", "2025",
                 "guncelleme", son),
            _std("ASME B31.8", "ASME", "Gas Transmission and Distribution Piping Systems", "2022",
                 "2022", "guncel", son),
            _std("AWS D1.1", "AWS", "Structural Welding Code - Steel", "2020", "2020", "guncel",
                 son),
            _std("EN 10204", "EN", "Metallic products - Types of inspection documents", "2004",
                 "2004", "guncel", son),
            _std("ISO 17025", "ISO", "General requirements for the competence of testing laboratories",
                 "2017", "2017", "guncel", son),
            _std("ISO 45001", "ISO", "Occupational health and safety management systems", "2018",
                 "2018", "guncel", son),
        ],
        "cert": [
            _cert("EX-QMS-001", "ISO 9001", "Line pipe manufacturing and coating", "2023-04-01", 210),
            _cert("EX-API-002", "API Q1", "Line pipe manufacturing", "2024-01-15", 340),
            _cert("EX-WLD-003", "ISO 3834-2", "Fusion welding of pipe", "2024-06-01", 41),
            _cert("EX-ENV-004", "ISO 14001", "Environmental management", "2023-02-10", 28),
            _cert("EX-HSE-005", "ISO 45001", "Occupational health and safety", "2023-02-10", 55),
            _cert("EX-LAB-006", "ISO 17025", "Mechanical testing laboratory", "2022-09-01", -12),
            _cert("EX-WLR-007", "ISO 9606-1", "Welder qualification register", "2021-11-20", -75),
            _cert("EX-CTG-008", "ISO 21809-1", "External coating application", "2025-05-05", 480),
        ],
    }


def _baslik(no, musteri, proje, siparis, tarih):
    return Baslik(no, "0", "B", tarih, musteri, proje, siparis, "J. Smith", "A. Brown",
                  "R. Taylor")


def _kalem(no, psl, grade, D, t, miktar, kaplama="çıplak", **kw):
    return Kalem(no=no, psl=psl, grade=grade, D=D, t=t, boy_m=12, miktar_m=miktar,
                 amac="doğalgaz", dis_kaplama=kaplama, **kw)


KALEMLER_ACME = [
    _kalem(1, "PSL 2", "X60M", 508.0, 9.5, 1200),
    _kalem(2, "PSL 2", "X60M", 406.4, 8.0, 800, "3LPE", kaplama_sinifi="B", kaplama_kalinligi=2.5),
    _kalem(3, "PSL 2", "X65M", 323.9, 7.1, 600, "3LPE", kaplama_sinifi="B", kaplama_kalinligi=2.5),
    _kalem(4, "PSL 1", "B", 219.1, 6.4, 300),
]
KALEMLER_NORTHWIND = [_kalem(1, "PSL 2", "X52M", 273.1, 6.4, 450),
                      _kalem(2, "PSL 1", "B", 168.3, 5.6, 150)]


def _tr_en(tr, en):
    return {"tr": tr, "en": en}


def _sartname_kaydi(musteri_id):
    k = sartname_kural.kayit_kur(ACME, SARTNAME_AD, musteri_id=musteri_id)
    k.update(no="ACME-PS-01", rev="A", yayim_tarihi="2026-03-01",
             **{"not": "Fictional sample clauses for illustration."})
    k["gruplar"] = [{"id": "g1", "ad": _tr_en("Opsiyonel: üçüncü taraf gözetimi",
                                                  "Optional: third-party witnessing")}]
    k["maddeler"] = [
        {"id": "m1", "kontrol": "bobin_kabul", "grup": "", "kaynak": "4.1", "tur": "metin",
         "sutun": "kayit", "metin": _tr_en("Bobin kabul kayıtları proje süresince saklanır.",
                         "Coil receipt records are kept for the life of the project.")},
        {"id": "m2", "kontrol": "kaynak_wps", "grup": "", "kaynak": "5.2", "tur": "metin",
         "sutun": "kabul", "metin": _tr_en("Yalnız tedarikçinin nitelendirdiği WPS geçerlidir.",
                         "Only WPS qualified by the supplier and accepted by ACME apply.")},
        {"id": "m3", "kontrol": "ndt_dogrulama", "grup": "g1", "kaynak": "6.3", "tur": "metin",
         "sutun": "denetim", "metin": _tr_en("Müşteri temsilcisi NDT doğrulamasına katılabilir.",
                         "Customer representative may witness NDT verification.")},
    ]
    return k


def _veritabani_kur(db):
    """Müşteri kartları, şartname ve ITP kayıtları (kural katmanlarından geçerek) + firma + oturum."""
    db.firma_kaydet(FIRMA, None, db.firma())
    kartlar = {}
    for ad, yetkili, tel, eposta, adres, aile in (
            (ACME, "A. Brown", "+1 555 0100", "procurement@acme.example",
             "100 Example Street, Springfield", True),
            (NORTHWIND, "M. Jones", "+1 555 0142", "quality@northwind.example",
             "42 Sample Avenue, Riverton", False),
            (GLOBEX, "", "", "", "", False)):
        varsayilan = [{"kurum": ACME, "ad": SARTNAME_AD}] if aile else []
        kartlar[ad] = db.add_musteri(musteri_kural.kayit_kur(
            ad, varsayilan, yetkili=yetkili, telefon=tel, eposta=eposta, adres=adres))
    pasif = db.get_musteri()[db.indeks("musteri", kartlar[GLOBEX])]
    db.update_musteri(db.indeks("musteri", kartlar[GLOBEX]), dict(pasif, durum=musteri_kural.PASIF))

    # şartname: taslak eklenir, yürürlüğe alınır (kilitli kayıt yalnız bu yoldan oluşur)
    db.add_sartname(_sartname_kaydi(kartlar[ACME]))
    taslak2 = sartname_kural.kayit_kur(NORTHWIND, "NW-QS-07 Quality Supplement",
                                       musteri_id=kartlar[NORTHWIND])
    taslak2["no"] = "NW-QS-07"
    db.add_sartname(taslak2)
    i = db.indeks("sartname", db._ids["sartname"][0])
    db.update_sartname(i, sartname_kural.yururluge_al(db.get_sartname()[i]))

    # ITP: ACME taslak, Northwind taslağı onaylanır (onay görüntüsü yalnız geçici veritabanında)
    firma = db.firma().ad
    for no, ad, proje, siparis, tarih, kalemler in (
            ("ITP-DEMO-001", ACME, "Example Gas Pipeline Project", "PO-1001", "12.11.2026",
             KALEMLER_ACME),
            ("ITP-DEMO-002", NORTHWIND, "Sample Water Transfer Line", "PO-2002", "05.11.2026",
             KALEMLER_NORTHWIND)):
        veri = itp_kayit.kayit_kur("itp_en", _baslik(no, ad, proje, siparis, tarih), kalemler,
                                   musteri_id=kartlar[ad])
        db.add_itp(veri)
    j = db.indeks("itp", db._ids["itp"][1])
    taslak = db.get_itp()[j]
    onayli = itp_kayit.onayla(taslak, "08.11.2026", "Fictional approval", AD_SOYAD, firma,
                              db.sartname_sozlugu(), db.musteri_sozlugu())
    db.update_itp(j, onayli)

    # oturum (giriş penceresi atlanır); arayüz dili kullanıcının dili
    kimlik.kullanici_ekle(db._c, KULLANICI, SIFRE, kimlik.YONETICI, AD_SOYAD)
    kid = db._c.execute("SELECT id FROM kullanicilar WHERE ad = ?", (KULLANICI,)).fetchone()[0]
    kimlik.dil_ayarla(db._c, kid, "en")
    db.kullanici = kimlik.giris(db._c, KULLANICI, SIFRE)


# ── yalıtım denetimi ─────────────────────────────────────────────────────────────────────────
def _yalitim_dogrula(gecici):
    from app import main_window
    s = main_window.QSettings("KaliteYS", "WPS_PQR")
    if s.format() != _Gercek.Format.IniFormat or not os.path.abspath(s.fileName()).startswith(
            os.path.abspath(_AYAR_KLASORU)):
        raise RuntimeError(f"QSettings yalıtılamadı (kayıt defterine yazılabilir): {s.fileName()}")
    if not os.path.abspath(database.db_yolu()).startswith(os.path.abspath(gecici)):
        raise RuntimeError(f"Veritabanı geçici klasörde değil: {database.db_yolu()}")


def _kaydet(widget, yol):
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    if not widget.grab().save(str(yol)):
        raise OSError(f"PNG yazılamadı: {yol}")
    print(yol)
    return yol


def goruntuleri_al(dizin, hizli=False):
    """Geçici DB + geçici ayarlarla gerçek MainWindow'u kurar, PNG'leri yazar; yol listesi döner.
    hizli=True: yalnız ilk görüntü (test için)."""
    dizin = Path(dizin)
    gecici = tempfile.mkdtemp(prefix="kys_readme_veri_")
    onceki_tema = theme.current()
    eski = (database.DATA_DIR, database.DATA_FILE, database.BACKUP_DIR,
            database.Database.__dict__["_kaynak_oku"])   # staticmethod nesnesi olduğu gibi geri konur
    try:
        database.DATA_DIR = os.path.join(gecici, "data")
        database.DATA_FILE = os.path.join(database.DATA_DIR, "data.json")   # yok: taşıma yapılmaz
        database.BACKUP_DIR = os.path.join(gecici, "yedek")
        database.Database._kaynak_oku = staticmethod(
            lambda: {**{b: [] for b in database.SECTIONS}, **kurgusal_kaynak()})
        app = QApplication.instance() or QApplication(sys.argv)
        _yazi_tipleri()
        _yalitim_dogrula(gecici)
        from app import pages
        eski_oto = pages.STDPage.auto_check_standards
        pages.STDPage.auto_check_standards = lambda self: None   # Gemini/ağ çağrısı yok
        try:
            return _cek(app, dizin, hizli)
        finally:
            pages.STDPage.auto_check_standards = eski_oto
    finally:
        (database.DATA_DIR, database.DATA_FILE, database.BACKUP_DIR,
         database.Database._kaynak_oku) = eski
        shutil.rmtree(gecici, ignore_errors=True)
        dil.ayarla("tr")
        theme.set_theme(onceki_tema)


def _cek(app, dizin, hizli):
    from app.main_window import MainWindow
    from app.musteri_page import MusterilerDialog
    db = database.Database()
    _veritabani_kur(db)
    _GeciciAyarlar("KaliteYS", "WPS_PQR").setValue("theme", "dark")
    w = MainWindow(db)
    w.daily_timer.stop()
    w.oto_kontrol_zamanlayici.stop()
    w.dis_degisiklik_zamanlayici.stop()
    w.bos_kilit_zamanlayici.stop()
    yollar = []

    def cek(ad, indeks, genislik=GENISLIK):
        w.stacked.setCurrentIndex(indeks)
        w.resize(genislik, YUKSEKLIK)
        w.show()
        for _ in range(3):
            app.processEvents()
        yollar.append(_kaydet(w, dizin / ad))

    try:
        cek("01-home-dark.png", 0)
        if hizli:
            return yollar
        cek("02-wps.png", 1, GENISLIK_TABLO)
        cek("03-standards.png", 3)
        cek("04-certificates.png", 4)

        # ITP: kayıt açılır ama "Oluştur"a basılmaz (belge önizlemesi standart değeri taşıyabilir)
        sekme = w.itp_page
        sira = sekme._satir_indeks[0]
        sekme.ac(sira, olustur=False)
        for bolme in sekme.editor.findChildren(QSplitter):
            bolme.setSizes([560, 60])
        for alan in sekme.editor.alanlar.values():
            alan.setCursorPosition(0)   # uzun ad başından görünsün (imleç sonda kalınca sol kesilir)
        cek("05-itp-order.png", 5, GENISLIK_ITP)
        sekme.listeye_don()

        w.sartname_page.refresh()
        cek("06-specifications.png", 6, GENISLIK_TABLO)

        d = MusterilerDialog(db, w)   # başlıklar kullanım yerinde çevrilir (09c8f19 ile düzeldi)
        d.resize(1600, 520)
        d.show()
        for _ in range(3):
            app.processEvents()
        yollar.append(_kaydet(d, dizin / "07-customers.png"))
        d.close()

        w.resize(GENISLIK, YUKSEKLIK)
        w.toggle_theme()   # pencere açık temada yeniden kurulur
        cek("01-home-light.png", 0)
    finally:
        w.close()
    return yollar


def main(dizin=None):
    return goruntuleri_al(Path(dizin) if dizin else VARSAYILAN_DIZIN)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
