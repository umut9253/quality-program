# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""app/sunucu.py: HTTPS tablet sunucusu — kullanıcı girişi, rol, yazma + çakışma, güvenlik.
Testler 127.0.0.1'de geçici veritabanıyla; TLS testi geçici sertifikayla (OpenSSL gerekir)."""
import http.client
import json
import os
import shutil
import sqlite3
import ssl
import threading
import time
import urllib.request

import pytest

from app import cihaz as CZ
from app import database
from app import kimlik as K
from app import sunucu

SIFRE = "Guclu-Sifre-1"
CIHAZ = "test-cihaz-anahtari-0001"      # ortam fiksturunde uc kullanici icin onayli (2026-11-26)
VERI = {
    "wps": [{"no": "WPS-001", "durum": "Aktif", "pqr": "PQR-001", "proses": "SAW",
             "detay": {"kaynakci": "Ömer"}}],
    "pqr": [{"no": "PQR-001", "test": "Geçti"}],
    "std": [{"no": "API 5L", "title": "Line Pipe", "org": "API", "status": "guncel"},
            {"no": "ISO 21809-1", "title": "External coatings İmalat", "org": "ISO",
             "status": "guncelleme"}],
    "cert": [{"no": "C1", "ad": "ISO 9001", "bitis": "2000-01-01"}],
}


@pytest.fixture
def ortam(tmp_path, monkeypatch):
    """Geçici DB (VERI) + kullanıcılar + 127.0.0.1 düz HTTP sunucu (TLS ayrı testte)."""
    monkeypatch.setattr(database, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(database, "DATA_FILE", str(tmp_path / "data" / "data.json"))
    monkeypatch.setattr(database, "BACKUP_DIR", str(tmp_path / "yedek"))
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "data.json").write_text(json.dumps(VERI, ensure_ascii=False),
                                                 encoding="utf-8")
    db = database.Database()
    for ad, rol in (("admin", K.YONETICI), ("ali", K.DUZENLEYICI), ("ayse", K.OKUYUCU)):
        K.kullanici_ekle(db._c, ad, SIFRE, rol, yapan=None)
        cihaz_onayla(db, ad)
    srv = sunucu.kur(database.db_yolu(), "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"127.0.0.1:{srv.server_address[1]}", db
    srv.shutdown(); srv.server_close()


def cihaz_onayla(db, ad, anahtar=CIHAZ):
    """Testlerde onayli cihaz kurar: (kullanici, anahtar) eslemesi talep + Yonetici onayiyla."""
    k = K.giris(db._c, ad, SIFRE, olay_yaz=False)    # V-CE-28: cihaz kararı şifre özeti ister
    durum, s = CZ.giris_sonrasi(db._c, k, anahtar, "test", "127.0.0.1")
    if durum == CZ.BEKLIYOR:
        cid = db._c.execute("SELECT id FROM cihazlar WHERE bekleme_ozet = ?",
                            (CZ._ozet(s["bekleme"]),)).fetchone()[0]
        CZ.karar_ver(db._c, cid, s["kod"], True, "admin")
    # kurulum talebi 60 sn araligina (V-CE-18 a) sayilmasin: testler ayni kullaniciyla hemen yeni
    # cihaz denemesi yapar; aralik kuralinin kendisi test_cihaz.py'de sinanir
    db._c.execute("UPDATE cihazlar SET olusturma = olusturma - ? WHERE kullanici_id = ?",
                  (CZ.TALEP_ARALIGI_SN + 1, k.id))
    db._c.execute("DELETE FROM oturumlar")      # kurulumda acilan oturum testleri etkilemesin
    db._c.commit()


def iste(adres, yontem, yol, govde=None, jeton=None, basliklar=None):
    c = http.client.HTTPConnection(adres, timeout=5)
    h = dict(basliklar or {})
    if jeton:
        h["Authorization"] = f"Bearer {jeton}"
    veri = None
    if govde is not None:
        veri = json.dumps(govde).encode("utf-8")
        h.setdefault("Content-Type", "application/json")
    c.request(yontem, yol, body=veri, headers=h)
    r = c.getresponse()
    b = r.read()
    c.close()
    try:
        icerik = json.loads(b)
    except ValueError:
        icerik = b
    return r.status, dict(r.getheaders()), icerik


def giris(adres, ad="ali"):
    s, _, g = iste(adres, "POST", "/api/giris", {"ad": ad, "sifre": SIFRE, "cihaz": CIHAZ})
    assert s == 200, g
    return g["jeton"]


# ── giriş / oturum ──────────────────────────────────────────────────
def test_giris_dogru_jeton_ve_kullanici(ortam):
    adres, _ = ortam
    s, _, g = iste(adres, "POST", "/api/giris", {"ad": "ali", "sifre": SIFRE, "cihaz": CIHAZ})
    assert s == 200 and len(g["jeton"]) >= 40
    assert g["kullanici"] == {"ad": "ali", "ad_soyad": "", "rol": K.DUZENLEYICI,
                              "rol_adi": "Düzenleyici", "duzenleyebilir": True}


def test_yanlis_sifre_401_ayni_mesaj(ortam):
    adres, _ = ortam
    s1, _, a = iste(adres, "POST", "/api/giris", {"ad": "ali", "sifre": "yanlis", "cihaz": CIHAZ})
    s2, _, b = iste(adres, "POST", "/api/giris", {"ad": "yok", "sifre": "yanlis", "cihaz": CIHAZ})
    assert (s1, s2) == (401, 401) and a["hata"] == b["hata"]


def test_dorduncu_hatada_429_kilit(ortam):
    adres, _ = ortam
    for _ in range(3):
        assert iste(adres, "POST", "/api/giris", {"ad": "ali", "sifre": "x", "cihaz": CIHAZ})[0] == 401
    s, _, g = iste(adres, "POST", "/api/giris", {"ad": "ali", "sifre": "x", "cihaz": CIHAZ})
    assert s == 429 and 0 < g["kalan_sn"] <= 60
    s, _, g = iste(adres, "POST", "/api/giris", {"ad": "ali", "sifre": SIFRE, "cihaz": CIHAZ})
    assert s == 429                                   # kilit sürerken doğru şifre de olmaz


def test_paralel_hatali_girisler_kilitlenir(ortam):
    """Denetim YÜKSEK-1: paralel istekler kademeli kilidi atlatamamalı."""
    adres, db = ortam
    kodlar = []

    def dene():
        kodlar.append(iste(adres, "POST", "/api/giris", {"ad": "ali", "sifre": "x", "cihaz": CIHAZ})[0])

    ts = [threading.Thread(target=dene) for _ in range(12)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert sorted(kodlar) == [401] * 3 + [429] * 9
    assert db._c.execute("SELECT hatali FROM kullanicilar WHERE ad = 'ali'").fetchone()[0] == 4


def test_chunked_govde_411(ortam):
    """Antigravity BULGU-07: Content-Length'siz (chunked) gövde sessizce {} sayılıyordu."""
    adres, _ = ortam
    jeton = giris(adres)
    c = http.client.HTTPConnection(adres, timeout=5)
    c.request("POST", "/api/cert", body=iter([b'{"no": "CHUNK"}']), encode_chunked=True,
              headers={"Content-Type": "application/json", "Authorization": f"Bearer {jeton}"})
    r = c.getresponse()
    assert r.status == 411
    c.close()
    assert all(x["no"] != "CHUNK" for x in database.bolum_kayitlari(database.db_yolu(), "cert"))


def test_negatif_content_length_400(ortam):
    """Denetim ORTA-1: -1 sınırı aşıp EOF'a kadar okutuyordu."""
    adres, _ = ortam
    c = http.client.HTTPConnection(adres, timeout=5)
    c.putrequest("POST", "/api/giris")
    c.putheader("Content-Type", "application/json")
    c.putheader("Content-Length", "-1")
    c.endheaders()
    r = c.getresponse()
    assert r.status == 400
    c.close()


@pytest.mark.parametrize("jeton", [None, "uydurma-jeton"])
def test_oturumsuz_api_401(ortam, jeton):
    adres, _ = ortam
    for yol in ("/api/ozet", "/api/wps", "/api/etiketler", "/api/ben"):
        assert iste(adres, "GET", yol, jeton=jeton)[0] == 401


def test_jeton_adreste_gecmez(ortam):
    adres, _ = ortam
    j = giris(adres)
    assert iste(adres, "GET", f"/api/ozet?jeton={j}")[0] == 401


def test_cikis_oturumu_kapatir(ortam):
    adres, _ = ortam
    j = giris(adres)
    assert iste(adres, "GET", "/api/ben", jeton=j)[0] == 200
    assert iste(adres, "POST", "/api/cikis", {}, jeton=j)[0] == 200
    assert iste(adres, "GET", "/api/ben", jeton=j)[0] == 401


# ── okuma ───────────────────────────────────────────────────────────
def test_ozet(ortam):
    adres, _ = ortam
    s, _, o = iste(adres, "GET", "/api/ozet", jeton=giris(adres, "ayse"))
    assert s == 200 and o["kaynak"]["wps_toplam"] == 1 and o["dikkat"][0]["seviye"] == "kritik"


@pytest.mark.parametrize("bolum", ["wps", "pqr", "std", "cert"])
def test_liste_kimlikli(ortam, bolum):
    adres, _ = ortam
    s, _, g = iste(adres, "GET", f"/api/{bolum}", jeton=giris(adres, "ayse"))
    assert s == 200 and g["duzenleyebilir"] is False
    assert [{a: v for a, v in r.items() if not a.startswith("_")} for r in g["kayitlar"]] \
        == VERI[bolum]
    assert all(isinstance(r["_id"], int) and r["_surum"] == 0 for r in g["kayitlar"])


def test_arama_turkce_katlama(ortam):
    adres, _ = ortam
    _, _, g = iste(adres, "GET", "/api/std?q=imalat", jeton=giris(adres))
    assert [k["no"] for k in g["kayitlar"]] == ["ISO 21809-1"]


def test_etiketler_config_ile_ayni(ortam):
    from app import config as C
    adres, _ = ortam
    e = iste(adres, "GET", "/api/etiketler", jeton=giris(adres))[2]
    assert e["sutunlar"]["wps"][0] == ["WPS No", "no"]
    assert [a for _, a in e["sutunlar"]["std"]] == [k for _, k, _ in C.COLS_STD]
    assert e["secenekler"]["wps.durum"] == [[d, d] for d in C.DURUMLAR]


def test_masaustu_yazinca_tablet_hemen_gorur(ortam):
    adres, db = ortam
    db.add_wps({"no": "WPS-002", "durum": "Aktif"})
    _, _, o = iste(adres, "GET", "/api/ozet", jeton=giris(adres))
    assert o["kaynak"]["wps_toplam"] == 2


# ── yazma ───────────────────────────────────────────────────────────
def _ilk(adres, j, b="cert"):
    return iste(adres, "GET", f"/api/{b}", jeton=j)[2]["kayitlar"][0]


def test_okuyucu_yazamaz_403(ortam):
    adres, _ = ortam
    j = giris(adres, "ayse")
    r = _ilk(adres, j)
    assert iste(adres, "POST", "/api/cert", {"veri": {"no": "X"}}, jeton=j)[0] == 403
    assert iste(adres, "PUT", f"/api/cert/{r['_id']}", {"veri": r, "surum": 0}, jeton=j)[0] == 403
    assert iste(adres, "DELETE", f"/api/cert/{r['_id']}?surum=0", jeton=j)[0] == 403


def test_duzenleyici_ekler_gunceller_siler_ve_kayit_tutulur(ortam):
    adres, db = ortam
    j = giris(adres, "ali")
    s, _, g = iste(adres, "POST", "/api/cert", {"veri": {"no": "C2", "bitis": "2030-01-01"}},
                   jeton=j)
    assert s == 201
    r = _ilk(adres, j)
    s, _, g = iste(adres, "PUT", f"/api/cert/{r['_id']}",
                   {"veri": dict(r, ad="ISO 9001:2015"), "surum": r["_surum"]}, jeton=j)
    assert (s, g) == (200, {"surum": 1})
    assert iste(adres, "DELETE", f"/api/cert/{r['_id']}?surum=1", jeton=j)[0] == 200
    kayit = database.degisiklik_kayitlari(db._c)
    assert [(d["islem"], d["kullanici"], d["kaynak"]) for d in kayit] == [
        ("sil", "ali", "tablet"), ("guncelle", "ali", "tablet"), ("ekle", "ali", "tablet")]
    assert "_id" not in kayit[1]["sonra"] and kayit[1]["sonra"]["ad"] == "ISO 9001:2015"


def test_eski_surumle_yazma_409(ortam):
    adres, db = ortam
    j = giris(adres)
    r = _ilk(adres, j)
    db.update_cert(0, dict(VERI["cert"][0], ad="masaüstünde değişti"))   # araya masaüstü girer
    s, _, g = iste(adres, "PUT", f"/api/cert/{r['_id']}", {"veri": r, "surum": r["_surum"]},
                   jeton=j)
    assert s == 409 and "değiştirildi" in g["hata"]


@pytest.mark.parametrize("govde", [{"veri": "metin"}, {"veri": {"no": ""}}, {},
                                   {"veri": {"no": "X", "a": float("nan")}},
                                   # denetim ORTA-4: masaüstü alanları metin bekler
                                   {"veri": {"no": {"a": 1}}}, {"veri": {"no": "X", "tarih": 5}},
                                   {"veri": {"no": "X", "durum": ["a"]}},
                                   {"veri": {"no": "X", "detay": "metin"}}])
def test_gecersiz_govde_400(ortam, govde):
    adres, _ = ortam
    c = http.client.HTTPConnection(adres, timeout=5)
    c.request("POST", "/api/wps", body=json.dumps(govde, allow_nan=True).encode(),
              headers={"Authorization": f"Bearer {giris(adres)}",
                       "Content-Type": "application/json"})
    assert c.getresponse().status == 400


def test_json_olmayan_ve_buyuk_govde(ortam):
    adres, _ = ortam
    j = giris(adres)
    c = http.client.HTTPConnection(adres, timeout=5)
    c.request("POST", "/api/wps", body=b"no", headers={"Authorization": f"Bearer {j}",
                                                       "Content-Type": "text/plain"})
    assert c.getresponse().status == 415
    c = http.client.HTTPConnection(adres, timeout=5)
    c.putrequest("POST", "/api/wps")
    c.putheader("Authorization", f"Bearer {j}"); c.putheader("Content-Type", "application/json")
    c.putheader("Content-Length", str(sunucu.EN_FAZLA_GOVDE + 1)); c.endheaders()
    assert c.getresponse().status == 413


def test_bilinmeyen_bolum_ve_tablo_adi_enjeksiyonu_404(ortam):
    adres, _ = ortam
    j = giris(adres)
    assert iste(adres, "GET", "/api/sifre", jeton=j)[0] == 404
    assert iste(adres, "POST", "/api/wps%3B%20DROP%20TABLE%20wps", {"veri": {"no": "x"}},
                jeton=j)[0] == 404


# ── güvenlik başlıkları / statik dosyalar ───────────────────────────
def test_guvenlik_basliklari_ve_surum_gizli(ortam):
    adres, _ = ortam
    _, h, _ = iste(adres, "GET", "/")
    assert h["X-Content-Type-Options"] == "nosniff" and h["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in h["Content-Security-Policy"]
    assert "base-uri 'none'" in h["Content-Security-Policy"]
    assert "require-trusted-types-for 'script'" in h["Content-Security-Policy"]
    assert "Python" not in h["Server"] and "Access-Control-Allow-Origin" not in h


def test_arayuz_girissiz_sunulur(ortam):
    adres, _ = ortam
    s, h, g = iste(adres, "GET", "/")
    assert s == 200 and "text/html" in h["Content-Type"] and b"<html" in g.lower()
    assert iste(adres, "GET", "/app.js")[0] == 200


@pytest.mark.parametrize("yol", ["/..%2f..%2fdata.json", "/%5c%5chost%5cpaylasim%5cx",
                                 "/C:/Windows/win.ini", "/..%5c..%5cdata.json",
                                 "//host/paylasim/x", "/a%3ab", "/kalite.db"])
def test_arayuz_yol_kacisi_dosya_sistemine_dokunmadan_404(ortam, monkeypatch, yol):
    adres, _ = ortam
    cagri = []
    monkeypatch.setattr(sunucu.os.path, "realpath", lambda p, *a, **k: cagri.append(p) or p)
    assert iste(adres, "GET", yol)[0] == 404 and cagri == []


def test_apk_indirme(ortam, tmp_path, monkeypatch):
    adres, _ = ortam
    apk = tmp_path / "KaliteYS.apk"
    monkeypatch.setattr(sunucu, "APK_YOLU", str(apk))
    assert iste(adres, "GET", "/indir/KaliteYS.apk")[0] == 404
    apk.write_bytes(b"PK-apk")
    s, h, g = iste(adres, "GET", "/indir/KaliteYS.apk")
    assert s == 200 and h["Content-Type"] == "application/vnd.android.package-archive"


def test_veritabani_yoksa_anlamli_500(tmp_path):
    srv = sunucu.kur(str(tmp_path / "yok.db"), "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        s, _, g = iste(f"127.0.0.1:{srv.server_address[1]}", "POST", "/api/giris",
                       {"ad": "a", "sifre": "b", "cihaz": CIHAZ})
        assert s == 500 and "masaüstü programı" in g["hata"]
        assert "yok.db" not in g["hata"]       # denetim DÜŞÜK-1: dosya yolu dışarı sızmaz
    finally:
        srv.shutdown(); srv.server_close()


def test_istemci_baglantiyi_kesince_traceback_basilmaz(ortam, capsys):
    import socket
    import struct
    adres, _ = ortam
    host, port = adres.split(":")
    for _ in range(3):
        s = socket.create_connection((host, int(port)))
        s.sendall(b"GET /app.js HTTP/1.1\r\nHost: x\r\n\r\n")
        s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        s.close()                                           # RST: yanıt yazılırken kopar
    time.sleep(0.5)
    assert "Traceback" not in capsys.readouterr().err


# ── HTTPS ───────────────────────────────────────────────────────────
@pytest.mark.skipif(not (shutil.which("openssl") or os.path.exists(
    r"C:\Program Files\Git\usr\bin\openssl.exe")), reason="OpenSSL yok")
@pytest.mark.filterwarnings("ignore::DeprecationWarning")   # TLS 1.0/1.1 bilerek deneniyor
def test_https_sertifika_ve_parmak_izi(ortam, tmp_path, capsys):
    crt, key = sunucu.sertifika_hazirla(str(tmp_path / "tls"))
    assert sunucu.sertifika_hazirla(str(tmp_path / "tls")) == (crt, key)   # ikinci kez üretmez
    assert len(sunucu.parmak_izi(crt)) == 64
    srv = sunucu.kur(database.db_yolu(), "127.0.0.1", 0, tls=(crt, key))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    try:
        ctx = ssl.create_default_context(cafile=crt)          # yalnız bu sertifikaya güven
        c = http.client.HTTPSConnection("127.0.0.1", port, context=ctx, timeout=5)
        c.connect()
        assert c.sock.version() in ("TLSv1.2", "TLSv1.3")
        c.request("POST", "/api/giris", body=json.dumps({"ad": "ali", "sifre": SIFRE, "cihaz": CIHAZ}),
                  headers={"Content-Type": "application/json"})
        r = c.getresponse()
        assert r.status == 200
        with pytest.raises(Exception):                        # düz HTTP konuşulamaz
            urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=3)
        eski = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        eski.check_hostname = False
        eski.verify_mode = ssl.CERT_NONE
        eski.minimum_version = ssl.TLSVersion.TLSv1
        eski.maximum_version = ssl.TLSVersion.TLSv1_1
        with pytest.raises((ssl.SSLError, OSError)):          # TLS 1.1 reddedilir
            http.client.HTTPSConnection("127.0.0.1", port, context=eski,
                                        timeout=3).request("GET", "/")
        time.sleep(0.3)
        assert "Traceback" not in capsys.readouterr().err
    finally:
        srv.shutdown(); srv.server_close()


# ── ITP / KP: salt okunur (Plan 5d-1) ───────────────────────────────
import dataclasses  # noqa: E402
import importlib.util  # noqa: E402
import io  # noqa: E402
from pathlib import Path  # noqa: E402

import openpyxl  # noqa: E402

from app.itp import kayit as R  # noqa: E402

_YOL = Path(__file__).resolve().parent.parent / "tools" / "ornek_cikti.py"
_spec = importlib.util.spec_from_file_location("ornek_cikti", _YOL)
O = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(O)
FIRMA_ADI = "ÖRNEK FİRMA"


def musterili_kayit(db, baslik=None, kalemler=None):
    """Başlıktaki müşteri için kart (yoksa) açar; ITP kaydını musteri_id ile kurar (2026-11-17)."""
    from app import musteri as M
    baslik = baslik or O.KURUM_AS_BASLIK
    kid = next((i for i, r in db.musteri_sozlugu().items() if r["ad"] == baslik.musteri), None)
    if kid is None:
        kid = db.add_musteri(M.kayit_kur(baslik.musteri))
    return R.kayit_kur("kp_ciplak", baslik, O.KURUM_AS if kalemler is None else kalemler,
                       musteri_id=kid)


@pytest.fixture
def itp_ortam(ortam):
    """ortam + firma adı + üç ITP kaydı: 1 aktarılmamış taslak, 2 aktarılmış taslak, 3 onaylı."""
    adres, db = ortam
    db.firma_kaydet(FIRMA_ADI, None, beklenen=db.firma())

    def taslak(no):
        return musterili_kayit(db, dataclasses.replace(O.KURUM_AS_BASLIK, dokuman_no=no, rev="0"))

    def aktarilmis(no):
        v = taslak(no)
        return R.aktarim_kaydi(v, R.dokuman_uret(v, firma=FIRMA_ADI))
    idler = [db.add_itp(taslak("KP-TASLAK")), db.add_itp(aktarilmis("KP-AKTARILDI"))]
    kid = db.add_itp(aktarilmis("KP-ONAYLI"))
    j = db.indeks("itp", kid)
    db.update_itp(j, R.onayla(db.get_itp()[j], "05.11.2026", "yazı 1", "ali", FIRMA_ADI),
                  anahtar=db.anahtar("itp", j))
    return adres, db, idler + [kid]


def _degisiklik_sayisi(db):
    return db._c.execute("SELECT COUNT(*) FROM degisiklikler").fetchone()[0]


def test_itp_listesi_tum_roller_gorur_buyuk_alan_gitmez(itp_ortam):
    adres, db, idler = itp_ortam
    for ad, indirebilir in (("ayse", False), ("ali", True), ("admin", True)):
        s, _, g = iste(adres, "GET", "/api/itp", jeton=giris(adres, ad))
        assert s == 200 and g["indirebilir"] is indirebilir
        assert [k["_id"] for k in g["kayitlar"]] == idler
        assert [k["excel"] for k in g["kayitlar"]] == [False, True, True]
        assert all("goruntu" not in k and "son_aktarim" not in k for k in g["kayitlar"])
    s, _, g = iste(adres, "GET", "/api/itp?q=onayl%C4%B1", jeton=giris(adres))
    assert [k["no"] for k in g["kayitlar"]] == ["KP-ONAYLI"]


def test_itp_oturumsuz_401(itp_ortam):
    adres, __, idler = itp_ortam
    for yol in ("/api/itp", f"/api/itp/{idler[0]}", f"/api/itp/{idler[2]}/excel"):
        assert iste(adres, "GET", yol)[0] == 401


def test_itp_detay_ve_onizleme(itp_ortam):
    adres, __, idler = itp_ortam
    s, _, g = iste(adres, "GET", f"/api/itp/{idler[0]}", jeton=giris(adres, "ayse"))
    assert s == 200 and g["no"] == "KP-TASLAK" and g["onizleme_hatasi"] is None
    assert g["onizleme"]["bolumler"] and g["onizleme"]["bolumler"][0]["satirlar"]
    assert g["indirebilir"] is False
    assert iste(adres, "GET", "/api/itp/99999", jeton=giris(adres))[0] == 404
    assert iste(adres, "GET", "/api/itp/abc", jeton=giris(adres))[0] == 404


def test_itp_detay_firma_adi_yoksa_mesaj(ortam):
    adres, db = ortam
    kid = db.add_itp(musterili_kayit(db))
    s, _, g = iste(adres, "GET", f"/api/itp/{kid}", jeton=giris(adres))
    assert s == 200 and g["onizleme"] is None and "Firma adı" in g["onizleme_hatasi"]


def test_itp_excel_indirme(itp_ortam):
    adres, __, idler = itp_ortam
    for kid, ad in ((idler[1], "KP-AKTARILDI_Rev0.xlsx"), (idler[2], "KP-ONAYLI_Rev0.xlsx")):
        s, h, b = iste(adres, "GET", f"/api/itp/{kid}/excel", jeton=giris(adres))
        assert s == 200
        assert h["Content-Type"] == ("application/vnd.openxmlformats-officedocument."
                                     "spreadsheetml.sheet")
        assert h["Content-Disposition"] == f'attachment; filename="{ad}"'
        assert h["X-Content-Type-Options"] == "nosniff" and h["Cache-Control"] == "no-store"
        assert openpyxl.load_workbook(io.BytesIO(b)).sheetnames == ["Kalite Planı"]


def test_itp_excel_okuyucu_403_aktarilmamis_409(itp_ortam):
    adres, __, idler = itp_ortam
    s, _, g = iste(adres, "GET", f"/api/itp/{idler[2]}/excel", jeton=giris(adres, "ayse"))
    assert s == 403 and "hata" in g
    s, _, g = iste(adres, "GET", f"/api/itp/{idler[0]}/excel", jeton=giris(adres))
    assert s == 409 and "masaüstü" in g["hata"]
    assert iste(adres, "GET", "/api/itp/99999/excel", jeton=giris(adres))[0] == 404


# 5d-2: POST /api/itp ve PUT /api/itp/{id} artık yazar (tests/test_sunucu_itp_duzenleme.py);
# 5d-3: DELETE /api/itp/{id} (JSON gövde) tests/test_sunucu_itp_islem.py; diğer yöntemler 405
@pytest.mark.parametrize("yontem, yol", [("PATCH", "/api/itp/{id}"), ("PUT", "/api/itp"),
                                         ("DELETE", "/api/itp/{id}/excel"),
                                         ("POST", "/api/itp/{id}/excel")])
def test_itp_yazma_yontemleri_405_ve_kayit_degismez(itp_ortam, yontem, yol):
    adres, db, idler = itp_ortam
    once = (_degisiklik_sayisi(db), database.bolum_kayitlari(database.db_yolu(), "itp"))
    s, _, g = iste(adres, yontem, yol.format(id=idler[0]),
                   {"veri": {"no": "X"}, "surum": 1} if yontem != "DELETE" else None,
                   jeton=giris(adres, "admin"))
    assert s == 405 and "hata" in g
    assert (_degisiklik_sayisi(db), database.bolum_kayitlari(database.db_yolu(), "itp")) == once


def test_itp_okuma_veritabanina_yazmaz(itp_ortam):
    adres, db, idler = itp_ortam
    j = giris(adres)
    once = (_degisiklik_sayisi(db), database.bolum_kayitlari(database.db_yolu(), "itp"))
    for yol in ("/api/itp", f"/api/itp/{idler[0]}", f"/api/itp/{idler[2]}",
                f"/api/itp/{idler[2]}/excel"):
        assert iste(adres, "GET", yol, jeton=j)[0] == 200
    assert (_degisiklik_sayisi(db), database.bolum_kayitlari(database.db_yolu(), "itp")) == once


def test_sartname_tablete_acik_degil(itp_ortam):
    adres = itp_ortam[0]
    assert iste(adres, "GET", "/api/sartname", jeton=giris(adres, "admin"))[0] == 404


def test_itp_rakam_olmayan_ve_dev_id_404(itp_ortam):
    # doğrulama ajanı DÜŞÜK-3: "²".isdigit() True ama int("²") hata; 5000 basamak int sınırını aşar
    adres = itp_ortam[0]
    j = giris(adres)
    for yol in ("/api/itp/%C2%B2", "/api/itp/" + "9" * 5000, "/api/itp/%C2%B2/excel"):
        s, _, g = iste(adres, "GET", yol, jeton=j)
        assert s == 404, (yol[:30], s, g)


def test_d2_bolum_rakam_olmayan_ve_dev_id_404(itp_ortam):
    """D-2 (2026-12-09 denetim): /api/wps|pqr|std|cert/{id} yolu da _itp / _cihazlar gibi 404."""
    adres = itp_ortam[0]
    j = giris(adres, "admin")
    for b in ("wps", "pqr", "std", "cert"):
        for yol, yontem in ((f"/api/{b}/" + "9" * 5000, "PUT"), (f"/api/{b}/%C2%B2", "PUT"),
                            (f"/api/{b}/" + "9" * 5000 + "?surum=0", "DELETE")):
            s, _, g = iste(adres, yontem, yol, {"veri": {}, "surum": 0} if yontem == "PUT" else None,
                           jeton=j)
            assert s == 404, (yol[:30], s, g)


def test_itp_bozuk_kayit_listeyi_dusurmez(itp_ortam):
    # doğrulama ajanı DÜŞÜK-1: tek bozuk kayıt herkes için 500 veriyordu
    adres, db, idler = itp_ortam
    db._c.execute("INSERT INTO itp (sira, veri) VALUES (99, ?)",
                  (json.dumps({"no": "BOZUK", "rev": "0", "durum": "taslak"}),))
    db._c.commit()
    s, _, g = iste(adres, "GET", "/api/itp", jeton=giris(adres))
    assert s == 200 and [k["durum"] for k in g["kayitlar"]] == ["taslak", "taslak", "onayli", "bozuk"]
    bozuk = g["kayitlar"][-1]["_id"]
    s, _, g = iste(adres, "GET", f"/api/itp/{bozuk}", jeton=giris(adres))
    assert s == 409 and "bozuk" in g["hata"]
    s, _, g = iste(adres, "GET", f"/api/itp/{bozuk}/excel", jeton=giris(adres))
    assert s == 409 and "bozuk" in g["hata"]


def test_musteri_bolumu_tablete_acik_degil(itp_ortam):
    """Müşteri listesi (iletişim dahil) ağa çıkmaz: genel yazma/okuma uçları yalnız BOLUMLER."""
    adres, db, __ = itp_ortam
    assert db.get_musteri()                                  # kart var, ama:
    for yol in ("/api/musteri", "/api/musteri/1"):
        assert iste(adres, "GET", yol, jeton=giris(adres, "ayse"))[0] == 404
    assert "musteri" not in iste(adres, "GET", "/api/ozet", jeton=giris(adres))[2]


# ── Antigravity 5d1-VK raporu (2026-11-17) ──
def test_ag_vk04_arama_bozuk_alanli_kayit_500_vermez(itp_ortam):
    adres, db, idler = itp_ortam
    v = database.bolum_kayitlari(database.db_yolu(), "itp")[0]
    v.pop("_id"); v.pop("_surum")
    v["no"] = 12345
    v["baslik"] = dict(v["baslik"], musteri=999)
    db._c.execute("INSERT INTO itp (sira, veri) VALUES (99, ?)", (json.dumps(v),))
    db._c.commit()
    s, _, g = iste(adres, "GET", "/api/itp?q=KP", jeton=giris(adres))
    assert s == 200 and len(g["kayitlar"]) == 3 and iste(
        adres, "GET", "/api/itp?q=12345", jeton=giris(adres))[2]["kayitlar"][0]["no"] == 12345


def test_ag_vk05_bozuk_goruntu_turu_excel_409(itp_ortam):
    adres, db, idler = itp_ortam
    v = database.bolum_kayitlari(database.db_yolu(), "itp")[2]
    v.pop("_id"); v.pop("_surum")
    v["goruntu"] = {"__tur": ["Dokuman"]}
    db._c.execute("UPDATE itp SET veri = ? WHERE id = ?", (json.dumps(v), idler[2]))
    db._c.commit()
    s, _, g = iste(adres, "GET", f"/api/itp/{idler[2]}/excel", jeton=giris(adres))
    assert s == 409 and "bozuk" in g["hata"]


def test_ag_vk11_sozluk_olmayan_json_satiri_listeyi_dusurmez(itp_ortam):
    adres, db, idler = itp_ortam
    db._c.execute("INSERT INTO itp (sira, veri) VALUES (99, ?)", ("[1, 2]",))
    db._c.commit()
    s, _, g = iste(adres, "GET", "/api/itp", jeton=giris(adres))
    assert s == 200 and len(g["kayitlar"]) == 4 and g["kayitlar"][-1]["durum"] == "bozuk"


def test_ag_vk12_patch_json_405(itp_ortam):
    adres, db, idler = itp_ortam
    s, b, g = iste(adres, "PATCH", f"/api/itp/{idler[0]}", {"x": 1}, jeton=giris(adres, "admin"))
    assert s == 405 and "hata" in g and "json" in b.get("Content-Type", "")


def test_itp_tablet_kilitli_kayitta_guncel_kart_adi_ve_belgede_notu_iletisim_cikmaz(itp_ortam):
    """V-M-14: kart adı düzeltilince kilitli kayıt tablette güncel adla görünür; V-M-8: telefon /
    e-posta / adres ağa çıkmaz; kayıttaki ad kopyası (belge) değişmez."""
    from app import musteri as M
    adres, db, idler = itp_ortam
    kid = db.get_itp()[db.indeks("itp", idler[2])]["musteri_id"]
    j = db.indeks("musteri", kid)
    eski_ad = db.get_musteri()[j]["ad"]
    kart = dict(db.get_musteri()[j], ad="YENİ ÜNVAN A.Ş.", telefon="0555 000 11 22",
                eposta="gizli@ornek.test", adres="Gizli Cad. 1")
    db.update_musteri(j, kart, anahtar=db.anahtar("musteri", j))
    s, __, g = iste(adres, "GET", "/api/itp", jeton=giris(adres))
    onayli = next(k for k in g["kayitlar"] if k["_id"] == idler[2])
    taslak = next(k for k in g["kayitlar"] if k["_id"] == idler[0])
    assert onayli["musteri"] == "YENİ ÜNVAN A.Ş." and onayli["musteri_belgede"] == eski_ad
    assert taslak["musteri"] == "YENİ ÜNVAN A.Ş." and taslak["musteri_belgede"] == ""   # taslak ad tazelendi
    s, __, d = iste(adres, "GET", f"/api/itp/{idler[2]}", jeton=giris(adres))
    assert s == 200 and d["musteri"] == "YENİ ÜNVAN A.Ş." and d["musteri_belgede"] == eski_ad
    assert d["baslik"]["musteri"] == eski_ad                                     # S4: belge değişmez
    for yanit in (g, d):
        ham = json.dumps(yanit, default=str)
        assert "0555" not in ham and "gizli@" not in ham and "Gizli Cad" not in ham


def test_ek1_yasak_kontrol_karakteri_excel_409(ortam):
    """XML'de yasak karakterli başlık: tablet Excel'i 500 değil 409 + anlaşılır mesaj (Antigravity D-D1)."""
    adres, db = ortam
    db.firma_kaydet(FIRMA_ADI, None, beklenen=db.firma())
    v = musterili_kayit(db, dataclasses.replace(O.KURUM_AS_BASLIK, dokuman_no="A\x0bB", rev="0"))
    kid = db.add_itp(R.aktarim_kaydi(v, R.dokuman_uret(v, firma=FIRMA_ADI)))
    s, _, g = iste(adres, "GET", f"/api/itp/{kid}/excel", jeton=giris(adres))
    assert s == 409 and "görünmez karakter" in g["hata"]



# ── Tablet dili (spec 2026-11-25): istek dili kullanıcının dilinden gelir ─────
def _dil_ayarla(db, ad, d):
    kid = db._c.execute("SELECT id FROM kullanicilar WHERE ad = ?", (ad,)).fetchone()[0]
    K.dil_ayarla(db._c, kid, d)


@pytest.fixture
def dilli(ortam):
    """ortam + ali, ayse İngilizce; admin Türkçe. (adres, db)"""
    adres, db = ortam
    _dil_ayarla(db, "ali", "en")
    _dil_ayarla(db, "ayse", "en")
    return adres, db


def test_ben_dil_alani(dilli):
    adres, _ = dilli
    assert iste(adres, "GET", "/api/ben", jeton=giris(adres, "ali"))[2]["dil"] == "en"
    assert iste(adres, "GET", "/api/ben", jeton=giris(adres, "admin"))[2]["dil"] == "tr"


def test_etiketler_ingilizce_degerler_turkce(dilli):
    adres, _ = dilli
    from app import config as C
    e = iste(adres, "GET", "/api/etiketler", jeton=giris(adres, "ali"))[2]
    assert e["sutunlar"]["wps"][-1] == ["Status", "durum"]
    assert e["sutunlar"]["std"][1] == ["Title", "title"]
    assert e["detay"]["title"] == "Title" and e["detay"]["folder_no"] == "Folder No"
    # [değer, etiket]: değer Türkçe (kayda gider), etiket İngilizce
    assert e["secenekler"]["wps.durum"][0] == [C.DURUMLAR[0], "Active"]
    assert ["Revizyon Bekliyor", "Awaiting Revision"] in e["secenekler"]["wps.durum"]
    assert ["guncelleme", "Update Available"] in e["secenekler"]["std.status"]
    assert [d for d, _ in e["secenekler"]["wps.durum"]] == C.DURUMLAR
    assert e["secenekler"]["wps.proses"] == [[p, p] for p in C.PROSESLER]   # katalogda yok: aynen


def test_etiketler_turkce_kullanici_turkce(dilli):
    adres, _ = dilli
    e = iste(adres, "GET", "/api/etiketler", jeton=giris(adres, "admin"))[2]
    assert e["sutunlar"]["wps"][-1] == ["Durum", "durum"]
    assert e["secenekler"]["std.status"][1] == ["guncelleme", "Güncelleme Var"]


def test_yetki_hatasi_403_ingilizce_turkce(dilli):
    adres, db = dilli
    s, _, g = iste(adres, "POST", "/api/wps", {"veri": {"no": "X"}}, jeton=giris(adres, "ayse"))
    assert s == 403 and "does not allow changing records" in g["hata"] and "Reader" in g["hata"]
    _dil_ayarla(db, "ayse", "tr")
    s, _, g = iste(adres, "POST", "/api/wps", {"veri": {"no": "X"}}, jeton=giris(adres, "ayse"))
    assert s == 403 and "kayıt değiştirmeye yetmiyor" in g["hata"] and "Okuyucu" in g["hata"]


def test_cakisma_409_ingilizce(dilli):
    adres, _ = dilli
    j = giris(adres, "ali")
    kayit = iste(adres, "GET", "/api/wps", jeton=j)[2]["kayitlar"][0]
    ok = iste(adres, "PUT", f"/api/wps/{kayit['_id']}", {"veri": {"no": "WPS-001"}, "surum": 0}, jeton=j)
    assert ok[0] == 200
    s, _, g = iste(adres, "PUT", f"/api/wps/{kayit['_id']}", {"veri": {"no": "WPS-001"}, "surum": 0}, jeton=j)
    assert s == 409 and not any(ch in g["hata"] for ch in "çğışÇĞİŞ"), g["hata"]


def test_dogrulama_hatasi_400_ingilizce(dilli):
    adres, _ = dilli
    s, _, g = iste(adres, "POST", "/api/wps", {"veri": {"no": " "}}, jeton=giris(adres, "ali"))
    assert s == 400 and g["hata"] == "The record number (No) cannot be empty."


def test_ingilizce_kullanici_yazinca_secmeli_deger_turkce_kalir(dilli):
    """Spec §1: İngilizce kullanıcı formdaki seçeneği (etiket 'Active') seçer; arayüz değeri
    (Türkçe) gönderir ve kayda Türkçe değer yazılır, okuyunca da Türkçe döner."""
    adres, db = dilli
    j = giris(adres, "ali")
    e = iste(adres, "GET", "/api/etiketler", jeton=j)[2]
    deger = next(d for d, etiket in e["secenekler"]["wps.durum"] if etiket == "Active")
    s, _, _g = iste(adres, "POST", "/api/wps", {"veri": {"no": "WPS-EN-1", "durum": deger}}, jeton=j)
    assert s == 201
    db.yeniden_yukle()
    assert [w["durum"] for w in db.get_wps() if w["no"] == "WPS-EN-1"] == ["Aktif"]
    kayit = [k for k in iste(adres, "GET", "/api/wps", jeton=j)[2]["kayitlar"] if k["no"] == "WPS-EN-1"]
    assert kayit[0]["durum"] == "Aktif"


def test_iki_kullanici_karisik_istekte_dil_sizmaz(dilli):
    adres, _ = dilli
    ja, jt = giris(adres, "ali"), giris(adres, "admin")
    for _ in range(3):
        assert iste(adres, "GET", "/api/etiketler", jeton=ja)[2]["sutunlar"]["wps"][-1][0] == "Status"
        assert iste(adres, "GET", "/api/etiketler", jeton=jt)[2]["sutunlar"]["wps"][-1][0] == "Durum"


def test_paralel_istekler_dil_karismaz(dilli):
    adres, _ = dilli
    ja, jt = giris(adres, "ali"), giris(adres, "admin")
    sonuc = []

    def dene(jeton):
        for _ in range(8):
            sonuc.append((jeton, iste(adres, "GET", "/api/etiketler",
                                      jeton=jeton)[2]["sutunlar"]["wps"][-1][0]))
    ts = [threading.Thread(target=dene, args=(j,)) for j in (ja, jt, ja, jt)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert len(sonuc) == 32
    assert {(j == ja, d) for j, d in sonuc} == {(True, "Status"), (False, "Durum")}


def test_ozet_dikkat_ingilizce(dilli):
    adres, _ = dilli
    o = iste(adres, "GET", "/api/ozet", jeton=giris(adres, "ayse"))[2]
    assert o["dikkat"][0]["metin"].startswith("1 certificate(s) expired")
    t = iste(adres, "GET", "/api/ozet", jeton=giris(adres, "admin"))[2]
    assert t["dikkat"][0]["metin"].startswith("1 sertifikanın süresi dolmuş")


def test_jetonsuz_x_dil_giris_hatasi(dilli):
    adres, _ = dilli
    gov = {"ad": "ali", "sifre": "yanlis", "cihaz": CIHAZ}
    s, _, tr = iste(adres, "POST", "/api/giris", gov)
    s2, _, en = iste(adres, "POST", "/api/giris", gov, basliklar={"X-Dil": "en"})
    s3, _, kotu = iste(adres, "POST", "/api/giris", gov, basliklar={"X-Dil": "de"})
    assert (s, s2, s3) == (401, 401, 401)
    assert not any(ch in en["hata"] for ch in "çğışÇĞİŞ") and en["hata"] != tr["hata"]
    assert kotu["hata"] == tr["hata"]                       # geçersiz X-Dil: Türkçe
    # jetonsuz/geçersiz jetonlu istek de X-Dil'e uyar
    _, _, g = iste(adres, "GET", "/api/ben", basliklar={"X-Dil": "en"})
    assert g["hata"] == "No session or the session has expired; please log in again."
    _, _, g = iste(adres, "GET", "/api/ben", jeton="uydurma", basliklar={"X-Dil": "en"})
    assert g["hata"].startswith("No session")


def test_jetonlu_istekte_kullanici_dili_x_dilden_oncelikli(dilli):
    adres, _ = dilli
    e = iste(adres, "GET", "/api/etiketler", jeton=giris(adres, "admin"),
             basliklar={"X-Dil": "en"})[2]
    assert e["sutunlar"]["wps"][-1][0] == "Durum"           # admin Türkçe


def test_katalog_uc(dilli):
    adres, _ = dilli
    from app.dil_en import EN
    s, h, g = iste(adres, "GET", "/api/katalog", jeton=giris(adres, "ali"))
    assert s == 200 and g["dil"] == "en" and g["katalog"] == EN
    assert h.get("Cache-Control") == "no-store"
    s, _, g = iste(adres, "GET", "/api/katalog", jeton=giris(adres, "admin"))
    assert s == 200 and g == {"dil": "tr", "katalog": {}}
    # jetonsuz: yalnız açık ?dil=
    s, _, g = iste(adres, "GET", "/api/katalog?dil=en")
    assert s == 200 and g["dil"] == "en" and g["katalog"] == EN
    s, _, g = iste(adres, "GET", "/api/katalog?dil=tr")
    assert s == 200 and g == {"dil": "tr", "katalog": {}}
    assert iste(adres, "GET", "/api/katalog")[0] == 401
    assert iste(adres, "GET", "/api/katalog?dil=de")[0] == 401
    # jetonlu kullanıcı ?dil= ile başkasının dilini alamaz (kendi dili esas)
    _, _, g = iste(adres, "GET", "/api/katalog?dil=en", jeton=giris(adres, "admin"))
    assert g["dil"] == "tr"


def test_itp_arayuz_metinleri_ingilizce(itp_ortam):
    adres, db, idler = itp_ortam
    _dil_ayarla(db, "ali", "en")
    j = giris(adres, "ali")
    _, _, g = iste(adres, "GET", "/api/itp", jeton=j)
    assert [k["durum_metni"] for k in g["kayitlar"]][0] == "Draft"
    assert g["kayitlar"][2]["durum_metni"].startswith("🔒 Approved (")
    s, _, d = iste(adres, "GET", f"/api/itp/{idler[0]}", jeton=j)
    assert s == 200 and d["durum_metni"] == "Draft"
    s, _, d = iste(adres, "GET", f"/api/itp/{idler[0]}", jeton=giris(adres, "admin"))
    assert d["durum_metni"] == "Taslak"
    # excel: aktarılmamış taslak 409, İngilizce mesaj
    s, _, g = iste(adres, "GET", f"/api/itp/{idler[0]}/excel", jeton=j)
    assert s == 409 and "has not been exported" in g["hata"]
    s, _, g = iste(adres, "GET", f"/api/itp/{idler[0]}/excel", jeton=giris(adres, "admin"))
    assert s == 409 and "aktarılmamış" in g["hata"]


def test_itp_sablon_gorunen_adi_dile_gore(itp_ortam):
    """Tablet ITP ayrıntısı ham şablon anahtarı (kp_ciplak) yerine masaüstündeki görünen adı alır
    (önizlemede bulunan kusur, 2026-11-25)."""
    adres, db, idler = itp_ortam
    _dil_ayarla(db, "ali", "en")
    _, _, d = iste(adres, "GET", f"/api/itp/{idler[0]}", jeton=giris(adres, "ali"))
    assert d["sablon"] == "kp_ciplak" and d["sablon_adi"] == "Quality Plan – bare pipe (TR)"
    _, _, g = iste(adres, "GET", "/api/itp", jeton=giris(adres, "admin"))
    assert g["kayitlar"][0]["sablon_adi"] == "Kalite Planı – çıplak boru (TR)"


def test_std_ayrintisinda_yayin_yili_etiketi(ortam):
    """Standart kaydının 'year' alanı (masaüstünde 'Yayın Yılı') tablet ayrıntısında etiketli görünür."""
    adres, db = ortam
    _dil_ayarla(db, "ali", "en")
    assert iste(adres, "GET", "/api/etiketler", jeton=giris(adres, "ali"))[2]["detay"]["year"] == "Publication Year"
    assert iste(adres, "GET", "/api/etiketler", jeton=giris(adres, "admin"))[2]["detay"]["year"] == "Yayın Yılı"


def test_itp_excel_403_ve_404_ingilizce(itp_ortam):
    adres, db, idler = itp_ortam
    _dil_ayarla(db, "ayse", "en")
    s, _, g = iste(adres, "GET", f"/api/itp/{idler[1]}/excel", jeton=giris(adres, "ayse"))
    assert s == 403 and "does not allow downloading Excel" in g["hata"]
    s, _, g = iste(adres, "GET", "/api/itp/99999", jeton=giris(adres, "ayse"))
    assert s == 404 and not any(ch in g["hata"] for ch in "çğışÇĞİŞ")
    s, _, g = iste(adres, "POST", "/api/itp", {}, jeton=giris(adres, "ayse"))   # 5d-2: yazma 403
    assert s == 403 and not any(ch in g["hata"] for ch in "çğışÇĞİŞ")
    s, _, g = iste(adres, "PATCH", f"/api/itp/{idler[0]}", {}, jeton=giris(adres, "ayse"))
    assert s == 405 and "does not accept" in g["hata"]


# ── Tablet dil düğmesi: PUT /api/ben/dil (V-TE-1, karar 2026-11-25) ───────────
def _ben_dil_yaz(adres, jeton, dil):
    return iste(adres, "PUT", "/api/ben/dil", {"dil": dil}, jeton=jeton)


def test_dil_duzenle_tr_den_en_e_ve_geri(dilli):
    adres, db = dilli
    j = giris(adres, "admin")                               # admin Türkçe
    s, _, g = _ben_dil_yaz(adres, j, "en")
    assert s == 200 and g == {"dil": "en"}
    assert iste(adres, "GET", "/api/ben", jeton=j)[2]["dil"] == "en"
    # sonraki yanıt metinleri yeni dilde
    e = iste(adres, "GET", "/api/etiketler", jeton=j)[2]
    assert e["sutunlar"]["wps"][-1][0] == "Status"
    assert iste(adres, "GET", "/api/katalog", jeton=j)[2]["dil"] == "en"
    assert K.dil_oku(db._c, db._c.execute(
        "SELECT id FROM kullanicilar WHERE ad = 'admin'").fetchone()[0]) == "en"
    s, _, g = _ben_dil_yaz(adres, j, "tr")
    assert s == 200 and g == {"dil": "tr"}
    assert iste(adres, "GET", "/api/etiketler", jeton=j)[2]["sutunlar"]["wps"][-1][0] == "Durum"


def test_dil_okuyucu_da_degistirir_ve_baskasininki_degismez(dilli):
    adres, db = dilli
    jo = giris(adres, "ayse")                               # Okuyucu, İngilizce
    assert _ben_dil_yaz(adres, jo, "tr")[0] == 200
    assert iste(adres, "GET", "/api/ben", jeton=jo)[2]["dil"] == "tr"
    assert iste(adres, "GET", "/api/ben", jeton=giris(adres, "ali"))[2]["dil"] == "en"
    assert iste(adres, "GET", "/api/ben", jeton=giris(adres, "admin"))[2]["dil"] == "tr"


def test_dil_degisikligi_kayit_degistirmez_ve_olay_yazmaz(dilli):
    adres, db = dilli
    onceki = db._c.execute("SELECT COUNT(*) FROM degisiklikler").fetchone()[0]
    assert _ben_dil_yaz(adres, giris(adres, "ayse"), "tr")[0] == 200
    assert db._c.execute("SELECT COUNT(*) FROM degisiklikler").fetchone()[0] == onceki


def test_dil_jetonsuz_401_gecersiz_400(dilli):
    adres, _ = dilli
    assert _ben_dil_yaz(adres, None, "en")[0] == 401
    assert _ben_dil_yaz(adres, "uydurma", "en")[0] == 401
    j = giris(adres, "ali")                                 # İngilizce
    for kotu in ("de", "", None, 5, ["en"]):
        s, _, g = iste(adres, "PUT", "/api/ben/dil", {"dil": kotu}, jeton=j)
        assert s == 400 and "hata" in g
    assert iste(adres, "PUT", "/api/ben/dil", {}, jeton=j)[0] == 400
    assert iste(adres, "GET", "/api/ben", jeton=j)[2]["dil"] == "en"   # değişmedi


def test_dil_uc_yalniz_put(dilli):
    adres, _ = dilli
    j = giris(adres, "ali")
    assert iste(adres, "GET", "/api/ben/dil", jeton=j)[0] in (404, 405)
    assert iste(adres, "POST", "/api/ben/dil", {"dil": "tr"}, jeton=j)[0] in (404, 405)
    assert iste(adres, "GET", "/api/ben", jeton=j)[2]["dil"] == "en"


# ── Tablet cihaz esleme (spec 2026-11-26 §3-4) ───────────────────────
YENI = "yeni-tablet-anahtari-0002"


def _giris_ham(adres, ad="ali", anahtar=YENI, sifre=SIFRE, **ek):
    return iste(adres, "POST", "/api/giris", dict({"ad": ad, "sifre": sifre, "cihaz": anahtar,
                                                   "cihaz_adi": "Android tablet · Chrome"}, **ek))


def _bekleme(adres, jeton, basliklar=None):
    return iste(adres, "GET", "/api/cihaz/bekleme",
                basliklar=dict({"X-Bekleme": jeton} if jeton is not None else {}, **(basliklar or {})))


def _talep_sayisi(db):
    return db._c.execute("SELECT COUNT(*) FROM cihazlar WHERE durum = 'bekliyor'").fetchone()[0]


def _son_olay(db):
    return db._c.execute("SELECT olay FROM guvenlik ORDER BY id DESC").fetchone()[0]


@pytest.mark.parametrize("govde", [{"ad": "ali", "sifre": SIFRE},
                                   {"ad": "ali", "sifre": "yanlis"},
                                   {"ad": "ali", "sifre": SIFRE, "cihaz": "kisa"},
                                   {"ad": "ali", "sifre": SIFRE, "cihaz": 1234567890123456789},
                                   {"ad": "ali", "sifre": SIFRE, "cihaz": "a/b" * 10}])
def test_eski_istemci_ya_da_bicimsiz_cihaz_400(ortam, govde):
    adres, db = ortam
    s, _, g = iste(adres, "POST", "/api/giris", govde)
    assert s == 400 and "güncel" in g["hata"]
    assert db._c.execute("SELECT hatali FROM kullanicilar WHERE ad = 'ali'").fetchone()[0] == 0
    assert db._c.execute("SELECT COUNT(*) FROM oturumlar").fetchone()[0] == 0


def test_yeni_cihaz_202_jeton_vermez_talep_ve_olay(ortam):
    adres, db = ortam
    s, _, g = _giris_ham(adres)
    assert s == 202 and g["durum"] == "onay_bekliyor" and "jeton" not in g
    assert len(g["kod"]) == 6 and g["kod"].isdigit() and g["gecerlilik_sn"] == 600
    assert len(g["bekleme"]) >= 40 and _talep_sayisi(db) == 1
    ad = db._c.execute("SELECT ad FROM cihazlar WHERE durum = 'bekliyor'").fetchone()[0]
    assert ad == "Android tablet · Chrome" and _son_olay(db) == "cihaz_onay_talebi"


def test_yanlis_sifrede_talep_olusmaz_401(ortam):
    adres, db = ortam
    s, _, g = _giris_ham(adres, sifre="yanlis-sifre")
    assert s == 401 and _talep_sayisi(db) == 0


def test_onay_akisi_tablet_yonetici(ortam):
    adres, db = ortam
    __, __, t = _giris_ham(adres)
    assert _bekleme(adres, t["bekleme"])[2] == {"durum": "bekliyor"}
    ja = giris(adres, "admin")
    s, _, liste = iste(adres, "GET", "/api/cihazlar", jeton=ja)
    assert s == 200 and len(liste["bekleyenler"]) == 1
    b = liste["bekleyenler"][0]
    assert (b["kullanici"], b["kod"], b["ad"], b["rol_adi"], b["kendi"]) == (
        "ali", t["kod"], "Android tablet · Chrome", "Düzenleyici", False)
    assert "kullanici_id" not in b
    assert liste["cihazlar"] and all(x["durum"] in ("onayli", "bekliyor") for x in liste["cihazlar"])
    ham = json.dumps(liste)
    assert YENI not in ham and CZ._ozet(YENI) not in ham and "ozet" not in ham
    s, _, g = iste(adres, "POST", f"/api/cihazlar/{b['id']}/onayla", {"kod": t["kod"]}, jeton=ja)
    assert s == 200 and g["durum"] == "onayli" and _son_olay(db) == "cihaz_onaylandi"
    s, _, g = _bekleme(adres, t["bekleme"])
    assert s == 200 and g["durum"] == "onayli" and g["kullanici"]["ad"] == "ali"
    assert iste(adres, "GET", "/api/ben", jeton=g["jeton"])[2]["ad"] == "ali"
    oturum = db._c.execute("SELECT cihaz FROM oturumlar WHERE kullanici_id = (SELECT id FROM "
                           "kullanicilar WHERE ad = 'ali')").fetchone()[0]
    assert oturum == f"cihaz:{b['id']}"
    assert _bekleme(adres, t["bekleme"])[0] == 410                     # tek kullanımlık
    s, _, g = _giris_ham(adres)                                        # aynı cihaz: onay istemez
    assert s == 200 and "jeton" in g


def test_ret_akisi(ortam):
    adres, db = ortam
    __, __, t = _giris_ham(adres)
    ja = giris(adres, "admin")
    cid = iste(adres, "GET", "/api/cihazlar", jeton=ja)[2]["bekleyenler"][0]["id"]
    s, _, g = iste(adres, "POST", f"/api/cihazlar/{cid}/reddet", {"kod": t["kod"]}, jeton=ja)
    assert s == 200 and g["durum"] == "reddedildi" and _son_olay(db) == "cihaz_reddedildi"
    assert _bekleme(adres, t["bekleme"])[2] == {"durum": "reddedildi"}
    assert _bekleme(adres, t["bekleme"])[0] == 410
    s, _, g = _giris_ham(adres)                                        # V-CE-18 (b): 15 dk bekler
    assert s == 429 and "reddedildi" in g["hata"] and 0 < g["kalan_sn"] <= 900
    assert _talep_sayisi(db) == 0


@pytest.mark.parametrize("jeton", [None, "uydurma", ""])
def test_bekleme_bilinmeyen_410(ortam, jeton):
    adres, _ = ortam
    _giris_ham(adres)
    s, _, g = _bekleme(adres, jeton)
    assert s == 410 and "hata" in g


def test_bekleme_bearer_ile_sorulamaz(ortam):
    adres, _ = ortam
    __, __, t = _giris_ham(adres)
    assert iste(adres, "GET", "/api/cihaz/bekleme", jeton=t["bekleme"])[0] == 410


def test_bekleme_suresi_dolunca_410(ortam):
    adres, db = ortam
    __, __, t = _giris_ham(adres)
    db._c.execute("UPDATE cihazlar SET bekleme_bitis = 1 WHERE durum = 'bekliyor'")
    db._c.commit()
    assert _bekleme(adres, t["bekleme"])[0] == 410


def test_cihazlar_yonetici_disi_403(ortam):
    adres, db = ortam
    __, __, t = _giris_ham(adres, "ayse")
    cid = db._c.execute("SELECT id FROM cihazlar WHERE durum = 'bekliyor'").fetchone()[0]
    for ad in ("ali", "ayse"):
        j = giris(adres, ad)
        assert iste(adres, "GET", "/api/cihazlar", jeton=j)[0] == 403
        for islem in ("onayla", "reddet"):
            s, _, g = iste(adres, "POST", f"/api/cihazlar/{cid}/{islem}", {"kod": t["kod"]}, jeton=j)
            assert s == 403 and "hata" in g
    assert _talep_sayisi(db) == 1
    assert iste(adres, "GET", "/api/cihazlar")[0] == 401


def test_onay_kod_uyusmazligi_409_karar_verilmis_409_yok_404(ortam):
    adres, db = ortam
    __, __, t = _giris_ham(adres)
    ja = giris(adres, "admin")
    cid = iste(adres, "GET", "/api/cihazlar", jeton=ja)[2]["bekleyenler"][0]["id"]
    yanlis = "000000" if t["kod"] != "000000" else "111111"
    s, _, g = iste(adres, "POST", f"/api/cihazlar/{cid}/onayla", {"kod": yanlis}, jeton=ja)
    assert s == 409 and "Kod" in g["hata"] and _talep_sayisi(db) == 1
    assert iste(adres, "POST", f"/api/cihazlar/{cid}/onayla", {}, jeton=ja)[0] == 409
    assert iste(adres, "POST", f"/api/cihazlar/{cid}/onayla", {"kod": t["kod"]}, jeton=ja)[0] == 200
    s, _, g = iste(adres, "POST", f"/api/cihazlar/{cid}/reddet", {"kod": t["kod"]}, jeton=ja)
    assert s == 409 and "zaten" in g["hata"]
    assert iste(adres, "POST", "/api/cihazlar/99999/onayla", {"kod": "1"}, jeton=ja)[0] == 404
    for yol in ("/api/cihazlar/abc/onayla", "/api/cihazlar/%C2%B2/onayla",
                f"/api/cihazlar/{cid}/sil", f"/api/cihazlar/{cid}", "/api/cihazlar/" + "9" * 5000 + "/onayla"):
        assert iste(adres, "POST", yol, {"kod": "1"}, jeton=ja)[0] == 404, yol[:40]
    assert iste(adres, "GET", f"/api/cihazlar/{cid}/onayla", jeton=ja)[0] == 405
    assert iste(adres, "POST", "/api/cihazlar", {}, jeton=ja)[0] == 405


def test_kaldirilan_cihazin_oturumu_duser(ortam):
    adres, db = ortam
    j = giris(adres, "ali")
    assert iste(adres, "GET", "/api/ben", jeton=j)[0] == 200
    cid = db._c.execute("SELECT c.id FROM cihazlar c JOIN kullanicilar k ON k.id = c.kullanici_id "
                        "WHERE k.ad = 'ali'").fetchone()[0]
    CZ.kaldir(db._c, cid, "admin")
    assert iste(adres, "GET", "/api/ben", jeton=j)[0] == 401
    assert giris(adres, "admin")                                       # başka cihazlar etkilenmez
    assert _giris_ham(adres, "ali", CIHAZ)[0] == 202                   # yeniden onay ister


def test_pasif_kullanicida_onay_oturum_acmaz_410(ortam):
    adres, db = ortam
    __, __, t = _giris_ham(adres)
    ja = giris(adres, "admin")
    cid = iste(adres, "GET", "/api/cihazlar", jeton=ja)[2]["bekleyenler"][0]["id"]
    assert iste(adres, "POST", f"/api/cihazlar/{cid}/onayla", {"kod": t["kod"]}, jeton=ja)[0] == 200
    K.pasif_yap(db._c, "ali", yapan="admin")
    assert _bekleme(adres, t["bekleme"])[0] == 410


def test_bekleme_ve_eski_istemci_ingilizce_mesaj(dilli):
    adres, _ = dilli
    s, _, g = _bekleme(adres, "uydurma", {"X-Dil": "en"})
    assert s == 410 and not any(ch in g["hata"] for ch in "çğışÇĞİŞ")
    s, _, g = iste(adres, "POST", "/api/giris", {"ad": "ali", "sifre": SIFRE}, basliklar={"X-Dil": "en"})
    assert s == 400 and "update" in g["hata"]


def test_sema_surumu_farkliysa_503_yeniden_baslatin(ortam):
    """Doğrulama O-1 (2026-11-26): veritabanı başka bir program sürümüyle yükseltildiyse (ya da daha
    eskiyse) çalışan sunucu istek işlemez; eski kodla açık kalan sunucu cihaz onayını atlayamaz."""
    adres, db = ortam
    j = giris(adres, "ali")
    db._c.execute(f"PRAGMA user_version = {database.SEMA_SURUMU + 1}")
    s, _, g = iste(adres, "GET", "/api/ben", jeton=j)
    assert s == 503 and "yeniden" in g["hata"]
    s, _, g = iste(adres, "POST", "/api/giris", {"ad": "ali", "sifre": SIFRE, "cihaz": CIHAZ})
    assert s == 503
    db._c.execute(f"PRAGMA user_version = {database.SEMA_SURUMU}")
    assert iste(adres, "GET", "/api/ben", jeton=j)[0] == 200


def test_sema_surumu_okunamazsa_503(ortam, monkeypatch):
    """Doğrulama DÜŞÜK-2: PRAGMA user_version okunamazsa da güvenli taraf: hizmet yok (503)."""
    adres, db = ortam
    gercek = database._baglan

    class _Bag:
        def __init__(self, c):
            self._c = c

        def execute(self, sql, *a):
            if "user_version" in sql:
                raise sqlite3.DatabaseError("okunamadı")
            return self._c.execute(sql, *a)

        def __getattr__(self, ad):
            return getattr(self._c, ad)
    monkeypatch.setattr(database, "_baglan", lambda yol: _Bag(gercek(yol)))
    assert iste(adres, "GET", "/api/ben", jeton="x")[0] == 503


# ── Cihaz eşleme güvenlik varsayımları (V-CE-17/18/20, 2026-11-26) ────
def test_yonetici_kendi_talebini_tabletten_onaylayamaz_403(ortam):
    """V-CE-17 (b): Yönetici kendi yeni cihazını tablet API'siyle onaylayamaz / reddedemez."""
    adres, db = ortam
    __, __, t = _giris_ham(adres, "admin")
    ja = giris(adres, "admin")                                         # onaylı tabletinden
    b = iste(adres, "GET", "/api/cihazlar", jeton=ja)[2]["bekleyenler"][0]
    assert b["kullanici"] == "admin" and b["kendi"] is True
    for islem in ("onayla", "reddet"):
        s, _, g = iste(adres, "POST", f"/api/cihazlar/{b['id']}/{islem}", {"kod": t["kod"]}, jeton=ja)
        assert s == 403 and "masaüstü" in g["hata"]
    assert _talep_sayisi(db) == 1 and _son_olay(db) == "cihaz_karar_reddedildi"   # DÜŞÜK-2
    CZ.karar_ver(db._c, b["id"], t["kod"], True, "admin")              # masaüstünden onaylanır
    assert _bekleme(adres, t["bekleme"])[2]["durum"] == "onayli"


def test_altmis_sn_icinde_yeniden_giris_ayni_kod_baska_cihaz_429(ortam):
    """V-CE-18 (a): 60 sn içinde aynı cihaz aynı talebi (kodu) alır, başka cihaz bekler."""
    adres, db = ortam
    __, __, t1 = _giris_ham(adres)
    s, _, t2 = _giris_ham(adres)
    assert s == 202 and t2["kod"] == t1["kod"] and t2["bekleme"] != t1["bekleme"]
    assert _bekleme(adres, t1["bekleme"])[0] == 410 and _bekleme(adres, t2["bekleme"])[0] == 200
    assert _talep_sayisi(db) == 1
    s, _, g = _giris_ham(adres, anahtar="baska-tablet-anahtari-03")
    assert s == 429 and 0 < g["kalan_sn"] <= 60 and "sn" in g["hata"] and _talep_sayisi(db) == 1


def test_talep_bekle_ingilizce_mesaj(dilli):
    adres, _ = dilli
    _giris_ham(adres)
    s, _, g = iste(adres, "POST", "/api/giris", {"ad": "ali", "sifre": SIFRE, "cihaz": "baska-tablet-anahtari-03"},
                   basliklar={"X-Dil": "en"})
    assert s == 429 and "wait" in g["hata"] and not any(ch in g["hata"] for ch in "çğışÇĞİŞ")


def test_sifre_sifirlaninca_onayli_tablet_duser_yeniden_onay(ortam):
    """V-CE-20: Yönetici şifre sıfırlayınca o kullanıcının onaylı cihazları silinir; kendi
    değişikliğinde kalır."""
    adres, db = ortam
    j = giris(adres, "ali")
    K.sifre_sifirla(db._c, "ali", "Yeni-Sifre-123", yapan="admin")
    assert iste(adres, "GET", "/api/ben", jeton=j)[0] == 401
    s, _, g = iste(adres, "POST", "/api/giris", {"ad": "ali", "sifre": "Yeni-Sifre-123", "cihaz": CIHAZ})
    assert s == 202 and g["durum"] == "onay_bekliyor"
    assert giris(adres, "ayse")                                        # başkası etkilenmez
    K.sifre_degistir(db._c, "ayse", SIFRE, "Yeni-Sifre-456")
    s, _, g = iste(adres, "POST", "/api/giris", {"ad": "ayse", "sifre": "Yeni-Sifre-456", "cihaz": CIHAZ})
    assert s == 200 and "jeton" in g


# ── kod partisi C (2026-12-04): V-CE-22 D-3/D-4, V-CE-27, V-CE-28 ─────
def _olaylar_kullanici(db, ad):
    return [r[0] for r in db._c.execute("SELECT olay FROM guvenlik WHERE kullanici = ? ORDER BY id",
                                        (ad,))]


def _vazgec(adres, jeton):
    return iste(adres, "DELETE", "/api/cihaz/bekleme",
                basliklar={"X-Bekleme": jeton} if jeton is not None else {})


def test_d4_vazgec_sunucudaki_talebi_iptal_eder(ortam):
    adres, db = ortam
    __, __, t = _giris_ham(adres)
    s, _, g = _vazgec(adres, t["bekleme"])
    assert s == 200 and g == {"tamam": True} and _son_olay(db) == "cihaz_talep_iptal"
    assert _bekleme(adres, t["bekleme"])[0] == 410
    ja = giris(adres, "admin")
    assert iste(adres, "GET", "/api/cihazlar", jeton=ja)[2]["bekleyenler"] == []
    cid = db._c.execute("SELECT id FROM cihazlar WHERE durum = 'bekliyor'").fetchone()[0]
    s, _, g = iste(adres, "POST", f"/api/cihazlar/{cid}/onayla", {"kod": t["kod"]}, jeton=ja)
    assert s == 410                                                    # artık onaylanamaz
    assert _vazgec(adres, t["bekleme"])[0] == 410                      # ikinci kez
    for jeton in (None, "", "uydurma"):
        assert _vazgec(adres, jeton)[0] == 410
    assert iste(adres, "PUT", "/api/cihaz/bekleme", {}, basliklar={"X-Bekleme": "x"})[0] == 405


def test_d4_vazgec_bearer_jetonuyla_calismaz(ortam):
    adres, db = ortam
    __, __, t = _giris_ham(adres)
    assert iste(adres, "DELETE", "/api/cihaz/bekleme", jeton=t["bekleme"])[0] == 410
    assert _talep_sayisi(db) == 1 and _bekleme(adres, t["bekleme"])[2] == {"durum": "bekliyor"}


def test_d3_202_alan_giris_basarili_giris_yazilmaz(ortam):
    adres, db = ortam
    once = len(_olaylar_kullanici(db, "ali"))
    assert _giris_ham(adres)[0] == 202
    assert _olaylar_kullanici(db, "ali")[once:] == ["giris_onay_bekliyor", "cihaz_onay_talebi"]
    assert _giris_ham(adres, anahtar="baska-tablet-anahtari-03")[0] == 429
    assert _olaylar_kullanici(db, "ali")[-1] == "giris_bekletildi"
    assert "giris" not in _olaylar_kullanici(db, "ali")[once:]
    assert giris(adres, "ali") and _olaylar_kullanici(db, "ali")[-1] == "giris"   # onaylı cihaz
    assert _olaylar_kullanici(db, "ali")[once:].count("giris") == 1


def test_d3_onaydan_sonra_yoklamada_giris_olayi(ortam):
    adres, db = ortam
    __, __, t = _giris_ham(adres)
    CZ.karar_ver(db._c, db._c.execute("SELECT id FROM cihazlar WHERE durum = 'bekliyor'").fetchone()[0],
                 t["kod"], True, "admin")
    assert "giris" not in _olaylar_kullanici(db, "ali")[-3:]
    assert _bekleme(adres, t["bekleme"])[2]["durum"] == "onayli"
    assert _olaylar_kullanici(db, "ali")[-1] == "giris"


def test_v_ce_27_talebi_acan_tabletten_onaylanamaz_403(ortam):
    adres, db = ortam
    ali_cihaz = db._c.execute("SELECT c.id FROM cihazlar c JOIN kullanicilar k ON k.id = c.kullanici_id "
                              "WHERE k.ad = 'ali'").fetchone()[0]
    CZ.kaldir(db._c, ali_cihaz, "admin")
    s, _, t = _giris_ham(adres, "ali", CIHAZ)        # ali, admin'in onaylı tabletinden talep açar
    assert s == 202
    ja = giris(adres, "admin")                         # admin aynı tablette (CIHAZ)
    b = iste(adres, "GET", "/api/cihazlar", jeton=ja)[2]["bekleyenler"][0]
    for islem in ("onayla", "reddet"):
        s, _, g = iste(adres, "POST", f"/api/cihazlar/{b['id']}/{islem}", {"kod": t["kod"]}, jeton=ja)
        assert s == 403 and "aynı cihaz" in g["hata"]
    assert _talep_sayisi(db) == 1
    diger = "admin-ikinci-tablet-0001"
    cihaz_onayla(db, "admin", diger)
    s, _, g = iste(adres, "POST", "/api/giris", {"ad": "admin", "sifre": SIFRE, "cihaz": diger})
    assert s == 200
    s, _, g = iste(adres, "POST", f"/api/cihazlar/{b['id']}/onayla", {"kod": t["kod"]}, jeton=g["jeton"])
    assert s == 200 and g["durum"] == "onayli"


def test_v_ce_28_dogrulama_sonrasi_sifirlama_401_talep_yok(ortam, monkeypatch):
    """Şifre doğrulandıktan hemen sonra (cihaz kararından önce) Yönetici şifreyi sıfırlarsa: 401,
    talep açılmaz, olay 'giris_iptal'."""
    adres, db = ortam
    gercek = K.giris

    def araya_giren(c, *a, **k):
        kul = gercek(c, *a, **k)
        baska = sqlite3.connect(database.db_yolu(), timeout=5)   # masaüstü (ayrı bağlantı)
        try:
            K.sifre_sifirla(baska, "ali", "Yeni-Sifre-123", yapan="admin")
        finally:
            baska.close()
        return kul
    monkeypatch.setattr(sunucu.kimlik, "giris", araya_giren)
    s, _, g = _giris_ham(adres)
    assert s == 401 and "jeton" not in g and "bekleme" not in g and "yeniden" in g["hata"]
    assert _talep_sayisi(db) == 0 and _son_olay(db) == "giris_iptal"
