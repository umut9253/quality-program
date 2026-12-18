# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Tablet cihaz eşleme akışının DAVRANIŞ testleri (V-CE-22 D-6, kod partisi C, 2026-12-04).

app.js'teki gerçek işlevler (kaynaktan süslü parantez eşlenerek çıkarılır) node içinde sahte bir
DOM, sahte fetch, sahte zamanlayıcı ve sahte depo ile çalıştırılır; yeni araç kurulmaz (node, var olan
test_tablet_cihaz.py ile aynı şekilde). Kapsanan: giriş 202 → bekleme ekranı ve kod; 3 sn yoklama
(X-Bekleme, Bearer yok); onay → oturum; ret ve süre dolması → giriş ekranı; ağ kesintisinde yeniden
deneme; Vazgeç → sunucuya DELETE (D-4), yoklama durur, geç gelen yanıt yok sayılır; Yönetici paneli
(kendi talebinde düğme yok, onay isteği, 403 mesajı ve düğmelerin geri açılması).
Kapsanmayan: gerçek tarayıcı / WebView çizimi ve CSS (elle denenir)."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parent.parent / "tablet" / "web"
NODE = shutil.which("node") or r"C:\Program Files\nodejs\node.exe"
pytestmark = pytest.mark.skipif(not os.path.isfile(NODE) and not shutil.which("node"),
                                reason="node yok (gerçek tablette elle denenir)")

ISLEVLER = ("t", "el", "depo", "istek", "getir", "girisGoster", "girisYap", "oturumuKur", "base64url",
            "cihazAnahtari", "cihazAdiBul", "kodGoster", "beklemeBaslat", "beklemeDurdur", "beklemeYokla",
            "beklemeVazgec", "yoneticiMi", "seritGoster", "yoneticiYoklamaDurdur", "cihazTalepleriYokla",
            "cihazPaneli", "cihazKarar")

# Sahte ortam: işlevler bu kapsam içinde tanımlanır (setTimeout vb. node'un gerçeklerini gölgeler).
ORTAM = r"""
var DIL = "tr", KATALOG = {};
function yerel() { return "tr-TR"; }
function Oge(etiket) {
  this.tagName = etiket; this.children = []; this.hidden = false; this.textContent = ""; this.value = "";
  this.className = ""; this.disabled = false; this.onclick = null; this.type = "";
  var siniflar = this.siniflar = {};
  this.classList = { add: function (c) { siniflar[c] = true; }, remove: function (c) { delete siniflar[c]; } };
}
Oge.prototype.appendChild = function (c) { this.children.push(c); return c; };
Oge.prototype.focus = function () { kayit.odak = this.id; };
var ogeler = {};
var document = { body: new Oge("body"), documentElement: new Oge("html"),
  createElement: function (e) { return new Oge(e); },
  getElementById: function (id) {
    if (!ogeler[id]) { ogeler[id] = new Oge("div"); ogeler[id].id = id; }
    return ogeler[id];
  } };
function Depo() { var d = {}; return { getItem: function (k) { return k in d ? d[k] : null; },
  setItem: function (k, v) { d[k] = String(v); }, removeItem: function (k) { delete d[k]; } }; }
var sessionStorage = Depo(), localStorage = Depo();
var navigator = { userAgent: "Mozilla/5.0 (Linux; Android 13; SM-X200) AppleWebKit/537.36 Chrome/120.0 Safari/537.36" };
var zamanlayicilar = [];
function setTimeout(f, ms) { zamanlayicilar.push({ f: f, ms: ms, iptal: false, calisti: false }); return zamanlayicilar.length; }
function clearTimeout(no) { if (zamanlayicilar[no - 1]) zamanlayicilar[no - 1].iptal = true; }
function setInterval(f, ms) { return setTimeout(f, ms); }
function clearInterval(no) { clearTimeout(no); }
function bekleyenZamanlayicilar() { return zamanlayicilar.filter(function (z) { return !z.iptal && !z.calisti; }); }
function zamanlayicilariCalistir() {
  var z = bekleyenZamanlayicilar();
  z.forEach(function (x) { x.calisti = true; x.f(); });
  return z.length;
}
var istekler = [], yanitlar = [];
function fetch(yol, s) {
  istekler.push({ yol: yol, yontem: s.method, basliklar: s.headers, govde: s.body ? JSON.parse(s.body) : null });
  var y = yanitlar.length ? yanitlar.shift() : { kod: 200, v: {} };
  if (y === "ag") return Promise.reject(new TypeError("ag"));
  return Promise.resolve({ status: y.kod, json: function () { return Promise.resolve(y.v); } });
}
var kayit = { acilis: 0, kapandi: 0, panel: null, odak: null };
function acilisTamam() { kayit.acilis++; }
function oturumKapandi() { kayit.kapandi++; }
function katalogYukle() { return Promise.resolve(); }
function paneliAc(baslik, govde) { kayit.panel = govde; }
function bosalt() { var p = Promise.resolve(); for (var i = 0; i < 20; i++) p = p.then(function () { return new Promise(function (r) { setImmediate(r); }); }); return p; }
function hepsi(o, sonuc) { sonuc = sonuc || []; sonuc.push(o); (o.children || []).forEach(function (c) { hepsi(c, sonuc); }); return sonuc; }
function dugmeler(o) { return hepsi(o).filter(function (x) { return x.tagName === "button"; }); }
function metinler(o) { return hepsi(o).map(function (x) { return x.textContent; }).filter(Boolean); }
var bekleme = null;
var CIHAZ_ANAHTARI = null;
var yonetici = { zamanlayici: null };
var cevrimdisi = { acik: false, nesil: 0 };   // çevrimdışı kopya: test_tablet_cevrimdisi_js.py ayrıca sınar
function kayitSonrasi() {}
function cevrimdisiOturum() { return Promise.resolve(); }
"""


def _js():
    return (WEB / "app.js").read_text(encoding="utf-8")


def _fonksiyon(js, ad):
    bas = js.index(f"function {ad}(")
    i = js.index("{", bas)
    derin = 0
    while True:
        derin += (js[i] == "{") - (js[i] == "}")
        i += 1
        if derin == 0:
            return js[bas:i]


def _baglama(js, oge):
    """app.js'te `document.getElementById("<oge>").onclick = ...;` satırı (gerçek bağlama)."""
    satir = next(s for s in js.splitlines() if f'getElementById("{oge}").onclick' in s)
    return satir.strip()


def _calistir(senaryo):
    js = _js()
    kod = ("(async function () {\n" + ORTAM + "\n".join(_fonksiyon(js, f) for f in ISLEVLER)
           + "\n" + _baglama(js, "bekleme-vazgec") + "\n" + senaryo
           + "\n})().then(function (r) { process.stdout.write(JSON.stringify(r)); },"
             " function (e) { process.stderr.write(String(e && e.stack || e)); process.exit(1); });")
    r = subprocess.run([NODE, "-e", kod], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


GIRIS_202 = r"""
  yanitlar.push({ kod: 202, v: { durum: "onay_bekliyor", kod: "482913", bekleme: "J1", gecerlilik_sn: 600 } });
  document.getElementById("giris-ad").value = "ali";
  document.getElementById("giris-sifre").value = "Gizli-Sifre-1";
  girisYap({ preventDefault: function () {} });
  await bosalt();
"""


def test_giris_202_bekleme_ekrani_ve_yoklama_onayla_oturum_acilir():
    r = _calistir(GIRIS_202 + r"""
  var sonuc = { giris: istekler[0], formGizli: ogeler["giris-formu"].hidden,
    beklemeGizli: ogeler["giris-bekleme"].hidden, kod: ogeler["bekleme-kod"].textContent,
    sifre: ogeler["giris-sifre"].value, dugme: ogeler["giris-dugme"].disabled,
    zaman: bekleyenZamanlayicilar().map(function (z) { return z.ms; }) };
  yanitlar.push({ kod: 200, v: { durum: "bekliyor" } });
  zamanlayicilariCalistir(); await bosalt();
  sonuc.yoklama = istekler[1];
  sonuc.zaman2 = bekleyenZamanlayicilar().length;
  yanitlar.push({ kod: 200, v: { durum: "onayli", jeton: "OT", kullanici: { ad: "ali", rol: "duzenleyici" } } });
  yanitlar.push({ kod: 200, v: { dil: "tr" } });
  zamanlayicilariCalistir(); await bosalt();
  sonuc.jeton = depo("jeton"); sonuc.acilis = kayit.acilis; sonuc.ben = istekler[3];
  sonuc.kalan = bekleyenZamanlayicilar().length; sonuc.bekleme = bekleme;
  return sonuc;
""")
    g = r["giris"]
    assert (g["yol"], g["yontem"]) == ("/api/giris", "POST")
    assert g["govde"]["ad"] == "ali" and g["govde"]["cihaz_adi"] == "Android · SM-X200 · Chrome"
    assert 16 <= len(g["govde"]["cihaz"]) <= 128 and "Authorization" not in g["basliklar"]
    assert r["formGizli"] is True and r["beklemeGizli"] is False and r["kod"] == "482 913"
    assert r["sifre"] == "" and r["dugme"] is False and r["zaman"] == [3000]
    y = r["yoklama"]
    assert (y["yol"], y["yontem"], y["basliklar"]["X-Bekleme"]) == ("/api/cihaz/bekleme", "GET", "J1")
    assert "Authorization" not in y["basliklar"] and r["zaman2"] == 1
    assert r["jeton"] == "OT" and r["acilis"] == 1 and r["ben"]["yol"] == "/api/ben"
    assert r["kalan"] == 0 and r["bekleme"] is None


def test_ret_giris_ekranina_doner_yoklama_durur():
    r = _calistir(GIRIS_202 + r"""
  yanitlar.push({ kod: 200, v: { durum: "reddedildi" } });
  zamanlayicilariCalistir(); await bosalt();
  return { form: ogeler["giris-formu"].hidden, bek: ogeler["giris-bekleme"].hidden,
           mesaj: ogeler["giris-mesaj"].textContent, kalan: bekleyenZamanlayicilar().length,
           acilis: kayit.acilis, jeton: depo("jeton") };
""")
    assert r["form"] is False and r["bek"] is True and "reddedildi" in r["mesaj"]
    assert r["kalan"] == 0 and r["acilis"] == 0 and r["jeton"] is None


def test_ag_kesintisinde_yeniden_dener_sure_dolunca_sunucu_mesaji():
    r = _calistir(GIRIS_202 + r"""
  yanitlar.push("ag");
  zamanlayicilariCalistir(); await bosalt();
  var sonuc = { mesaj1: ogeler["bekleme-mesaj"].textContent, kalan1: bekleyenZamanlayicilar().length,
                bek1: ogeler["giris-bekleme"].hidden };
  yanitlar.push({ kod: 410, v: { hata: "Onay talebinin süresi doldu; yeniden giriş yapın." } });
  zamanlayicilariCalistir(); await bosalt();
  sonuc.form = ogeler["giris-formu"].hidden; sonuc.mesaj2 = ogeler["giris-mesaj"].textContent;
  sonuc.kalan2 = bekleyenZamanlayicilar().length; sonuc.kapandi = kayit.kapandi;
  return sonuc;
""")
    assert "yeniden deneniyor" in r["mesaj1"] and r["kalan1"] == 1 and r["bek1"] is False
    assert r["form"] is False and "süresi doldu" in r["mesaj2"] and r["kalan2"] == 0
    assert r["kapandi"] == 0                     # 410 oturum kapanışı sayılmaz


def test_d4_vazgec_sunucuya_iptal_gonderir_yoklama_durur():
    r = _calistir(GIRIS_202 + r"""
  var once = istekler.length;
  ogeler["bekleme-vazgec"].onclick();
  await bosalt();
  var iptal = istekler[once];
  return { iptal: iptal, adet: istekler.length - once, form: ogeler["giris-formu"].hidden,
           bek: ogeler["giris-bekleme"].hidden, kalan: bekleyenZamanlayicilar().length,
           bekleme: bekleme, mesaj: ogeler["giris-mesaj"].textContent };
""")
    i = r["iptal"]
    assert (i["yol"], i["yontem"], i["basliklar"]["X-Bekleme"]) == ("/api/cihaz/bekleme", "DELETE", "J1")
    assert "Authorization" not in i["basliklar"] and r["adet"] == 1
    assert r["form"] is False and r["bek"] is True and r["kalan"] == 0 and r["bekleme"] is None
    assert r["mesaj"] == ""


def test_d4_vazgecten_sonra_gec_gelen_onay_yok_sayilir():
    r = _calistir(GIRIS_202 + r"""
  yanitlar.push({ kod: 200, v: { durum: "onayli", jeton: "OT", kullanici: { ad: "ali", rol: "duzenleyici" } } });
  zamanlayicilariCalistir();              // yoklama yolda
  ogeler["bekleme-vazgec"].onclick();     // yanıt gelmeden vazgeçildi
  await bosalt();
  return { jeton: depo("jeton"), acilis: kayit.acilis, form: ogeler["giris-formu"].hidden,
           yontemler: istekler.map(function (x) { return x.yontem + " " + x.yol; }) };
""")
    assert r["jeton"] is None and r["acilis"] == 0 and r["form"] is False
    assert "DELETE /api/cihaz/bekleme" in r["yontemler"]


def test_d4_vazgec_iptal_istegi_basarisizsa_da_giris_ekrani():
    r = _calistir(GIRIS_202 + r"""
  yanitlar.push("ag");
  ogeler["bekleme-vazgec"].onclick();
  await bosalt();
  var ikinci = istekler.length;
  ogeler["bekleme-vazgec"].onclick();     // bekleme yokken: istek gitmez
  await bosalt();
  return { form: ogeler["giris-formu"].hidden, kapandi: kayit.kapandi, ek: istekler.length - ikinci };
""")
    assert r["form"] is False and r["kapandi"] == 0 and r["ek"] == 0


PANEL = r"""
  depo("jeton", "YJ"); depo("kullanici", { ad: "admin", rol: "yonetici" });
  yanitlar.push({ kod: 200, v: { bekleyenler: [
    { id: 1, kullanici: "admin", ad_soyad: "", rol_adi: "Yönetici", ad: "Tablet", ip: "10.0.0.2",
      olusturma: 1700000000, kod: "111222", kendi: true },
    { id: 2, kullanici: "ali", ad_soyad: "Ali", rol_adi: "Düzenleyici", ad: "Tablet", ip: "10.0.0.3",
      olusturma: 1700000000, kod: "123456", kendi: false }], cihazlar: [] } });
  cihazPaneli(); await bosalt();
  var satirlar = kayit.panel.children.filter(function (x) { return x.className === "itp-satir cihaz-talep"; });
"""


def test_yonetici_paneli_kendi_talebinde_dugme_yok_digerinde_onay_istegi():
    r = _calistir(PANEL + r"""
  var sonuc = { adet: satirlar.length, kendiDugme: dugmeler(satirlar[0]).length,
                kendiMetin: metinler(satirlar[0]), digerDugme: dugmeler(satirlar[1]).map(function (d) { return d.textContent; }),
                serit: ogeler["cihaz-serit"].textContent };
  yanitlar.push({ kod: 200, v: { durum: "onayli" } });
  yanitlar.push({ kod: 200, v: { bekleyenler: [], cihazlar: [] } });
  dugmeler(satirlar[1])[0].onclick(); await bosalt();
  sonuc.onay = istekler[1];
  sonuc.yenilendi = istekler[2] && istekler[2].yol;
  return sonuc;
""")
    assert r["adet"] == 2 and r["kendiDugme"] == 0
    assert any("masaüstü" in m for m in r["kendiMetin"])
    assert r["digerDugme"] == ["Onayla", "Reddet"] and "2" in r["serit"]
    o = r["onay"]
    assert (o["yol"], o["yontem"], o["govde"]) == ("/api/cihazlar/2/onayla", "POST", {"kod": "123456"})
    assert o["basliklar"]["Authorization"] == "Bearer YJ" and r["yenilendi"] == "/api/cihazlar"


def test_yonetici_paneli_403_mesaji_gosterir_dugmeler_geri_acilir():
    r = _calistir(PANEL + r"""
  yanitlar.push({ kod: 403, v: { hata: "Talep bu tabletten açılmış: aynı cihazdan onaylanamaz." } });
  var d = dugmeler(satirlar[1]);
  d[1].onclick();
  var kilitli = d.map(function (x) { return x.disabled; });
  await bosalt();
  return { kilitli: kilitli, acik: d.map(function (x) { return x.disabled; }),
           mesaj: metinler(satirlar[1]).filter(function (m) { return m.indexOf("aynı cihaz") >= 0; }),
           ret: istekler[1].yol, kapandi: kayit.kapandi };
""")
    assert r["kilitli"] == [True, True] and r["acik"] == [False, False]
    assert r["mesaj"] and r["ret"] == "/api/cihazlar/2/reddet" and r["kapandi"] == 0
