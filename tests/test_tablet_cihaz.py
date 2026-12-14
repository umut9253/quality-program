# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Tablet arayüzü cihaz eşleme (spec 2026-11-26 §1, §4.2, §6): saf JS yardımcıları node ile
(cihaz anahtarı base64url, kod biçimi, cihaz adı), app.js sözdizimi (`node --check`), giriş akışının
cihaz anahtarını göndermesi, 202 bekleme görünümü ve Yönetici şeridi. Gerçek tarayıcı denemesi elle
(Puppeteer) yapılır; bu testler yapıyı ve saf mantığı korur."""
import base64
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from app import cihaz as CZ

WEB = Path(__file__).resolve().parent.parent / "tablet" / "web"
NODE = shutil.which("node") or r"C:\Program Files\nodejs\node.exe"
node_gerekli = pytest.mark.skipif(not os.path.isfile(NODE) and not shutil.which("node"),
                                  reason="node yok")


def _js():
    return (WEB / "app.js").read_text(encoding="utf-8")


def _fonksiyon(ad):
    """app.js'ten `function ad(...) {...}` kaynağını süslü parantez eşleyerek çıkarır."""
    js = _js()
    bas = js.index(f"function {ad}(")
    i = js.index("{", bas)
    derin = 0
    while True:
        derin += (js[i] == "{") - (js[i] == "}")
        i += 1
        if derin == 0:
            return js[bas:i]


def _node(*fonksiyonlar, ifade):
    kod = "\n".join(_fonksiyon(f) for f in fonksiyonlar) + f"\nprocess.stdout.write(JSON.stringify({ifade}));"
    r = subprocess.run([NODE, "-e", kod], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@node_gerekli
def test_app_js_sozdizimi():
    r = subprocess.run([NODE, "--check", str(WEB / "app.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr


@node_gerekli
def test_kod_goster():
    assert _node("kodGoster", ifade='[kodGoster("482913"), kodGoster("007000"), kodGoster("12")]') == [
        "482 913", "007 000", "12"]


@node_gerekli
def test_base64url_python_ile_ayni_ve_sunucu_bicimine_uyar():
    sonuc = _node("base64url", ifade="base64url(Uint8Array.from({length: 32}, (_, i) => i * 7 + 250))")
    beklenen = base64.urlsafe_b64encode(bytes((i * 7 + 250) % 256 for i in range(32))).rstrip(b"=")
    assert sonuc == beklenen.decode() and len(sonuc) == 43 and CZ.anahtar_gecerli(sonuc)


@node_gerekli
@pytest.mark.parametrize("ua, beklenen", [
    ("Mozilla/5.0 (Linux; Android 13; SM-X200) AppleWebKit/537.36 (KHTML, like Gecko) "
     "Chrome/120.0 Safari/537.36", "Android · SM-X200 · Chrome"),
    ("Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 "
     "Mobile Safari/537.36", "Android · Chrome"),
    ("Mozilla/5.0 (Linux; Android 12; Lenovo TB-X606F; wv) AppleWebKit/537.36 (KHTML, like Gecko) "
     "Version/4.0 Chrome/119.0 Safari/537.36", "Android · Lenovo TB-X606F · WebView"),
    ("Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
     "Version/17.0 Mobile/15E148 Safari/604.1", "iOS · Safari"),
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
     "Chrome/120.0 Safari/537.36 Edg/120.0", "Windows · Edge"),
    ("", "?"),
])
def test_cihaz_adi_bul(ua, beklenen):
    assert _node("cihazAdiBul", ifade=f"cihazAdiBul({json.dumps(ua)})") == beklenen


def test_giris_cihaz_anahtari_ve_adini_gonderir():
    js = _js()
    assert "cihaz: cihazAnahtari(), cihaz_adi: cihazAdiBul(navigator.userAgent)" in js
    assert 'localStorage.setItem("cihaz_anahtari"' in js and "crypto.getRandomValues" in js
    assert 'g.durum === "onay_bekliyor"' in js


def test_bekleme_yoklamasi_x_bekleme_ile():
    js = _js()
    f = _fonksiyon("beklemeYokla")
    assert '"/api/cihaz/bekleme"' in f and '"X-Bekleme"' in f and "3000" in f
    assert 'r.durum === "onayli"' in f and 'r.durum === "reddedildi"' in f
    assert "beklemeDurdur()" in _fonksiyon("girisGoster")          # giriş ekranı yoklamayı durdurur
    assert 'getElementById("bekleme-vazgec").onclick' in js


def test_yonetici_seridi_ve_paneli():
    js = _js()
    assert '"/api/cihazlar"' in _fonksiyon("cihazTalepleriYokla")
    assert "30000" in _fonksiyon("yoneticiYoklamaBaslat")
    assert 'k.rol === "yonetici"' in _fonksiyon("yoneticiMi")
    panel = _fonksiyon("cihazKarar")
    assert '"/api/cihazlar/"' in panel and "{ kod: talep.kod }" in panel
    for f in ("oturumKapandi", "cikisYap"):
        assert "yoneticiYoklamaDurdur()" in _fonksiyon(f), f


def test_index_html_bekleme_ve_serit_ogeleri():
    h = (WEB / "index.html").read_text(encoding="utf-8")
    for kimlik in ('id="giris-bekleme"', 'id="bekleme-kod"', 'id="bekleme-mesaj"',
                   'id="bekleme-vazgec"', 'id="cihaz-serit"'):
        assert kimlik in h, kimlik

def test_kendi_talebinde_dugme_yerine_masaustu_notu():
    """V-CE-17 (b): Yönetici kendi talebini tablette görür ama onay / ret düğmesi yoktur."""
    f = _fonksiyon("cihazPaneli")
    assert "talep.kendi" in f
    assert 't("Kendi cihazınız: bu talebi masaüstü programından onaylayın.")' in f
