# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Tablet çevrimdışı kopya (spec 2026-12-15-tablet-cevrimdisi-okuma-design.md): app.js davranış testleri.

app.js'teki gerçek işlevler (sütun 0'daki `function ad(`, süslü parantez eşlenerek) node içinde sahte
DOM, sahte fetch, sahte Erisim (Android köprüsü) ve bellekte sahte kopya deposuyla çalıştırılır.
Şifreleme gerçek: node'un WebCrypto'su, CompressionStream / DecompressionStream'i (node 18+; bu PC'de
26.13.1). Kapsanmayan: gerçek IndexedDB, Android Keystore ve kilit ekranı (cihaz yoklaması + elle test)."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parent.parent
JS = (KOK / "tablet" / "web" / "app.js").read_text(encoding="utf-8")
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node yok (gerçek tablette elle denenir)")


def _islev(ad):
    """Sütun 0'daki `function ad(` tanımı; süslü parantez eşlenir (tek satırlık işlevler dahil)."""
    m = re.search(r"^function %s\(" % ad, JS, re.M)
    assert m, ad
    i, derin = JS.index("{", m.start()), 0
    while True:
        derin += (JS[i] == "{") - (JS[i] == "}")
        i += 1
        if derin == 0:
            return JS[m.start():i]


def _degisken(ad):
    m = re.search(r"^var %s = [^\n]*" % ad, JS, re.M)
    assert m, ad
    return m.group(0)


DEGISKENLER = ("CEVRIMDISI_SURUM", "KOPYA_SINIR", "KOPYA_OMUR", "KOPYA_DEPO", "cevrimdisi", "erisimBekleyen",
               "ESITLEME_YOLLARI", "bekleme")

TEMEL = ("t", "depo", "kopya", "apkYeni", "cevrimdisiDestekli", "kopyaDeposu", "kopyaOku", "kopyaYaz",
         "kopyaSil", "katalogSakla", "saatGordu", "kopyaDurumu", "b64", "b64Coz", "dekUret", "akis",
         "kopyaAAD", "sifrele", "coz", "erisimSonucu", "anahtarAc")

# Sahte ortam. Çıkarılan gerçek işlevler bundan SONRA tanımlanır: aynı adlı taslak varsa gerçeği kazanır.
ORTAM = r"""
var window = globalThis;
var DIL = "tr", KATALOG = {};
function yerel() { return "tr-TR"; }
function Oge(etiket) {
  this.tagName = etiket; this.children = []; this.hidden = false; this.textContent = ""; this.value = "";
  this.disabled = false; this.onclick = null;
  var s = this.siniflar = {};
  this.classList = { add: function (c) { s[c] = true; }, remove: function (c) { delete s[c]; } };
}
Oge.prototype.appendChild = function (c) { this.children.push(c); return c; };
Oge.prototype.replaceChildren = function () { this.children = []; };
Oge.prototype.focus = function () {};
var ogeler = {};
var document = { body: new Oge("body"), documentElement: new Oge("html"),
  createElement: function (e) { return new Oge(e); },
  getElementById: function (id) { return ogeler[id] || (ogeler[id] = new Oge("div")); },
  querySelectorAll: function () { return []; } };
function Depo() { var d = {}; return { getItem: function (k) { return k in d ? d[k] : null; },
  setItem: function (k, v) { d[k] = String(v); }, removeItem: function (k) { delete d[k]; } }; }
var sessionStorage = Depo(), localStorage = Depo();
var indexedDB = {};
var olaylar = [], bellek = {}, yazmaHatasi = false;
var SAHTE_DEPO = {
  oku: function (a) { return Promise.resolve(bellek[a]); },
  yaz: function (a, v) { olaylar.push("yaz:" + a); if (yazmaHatasi) return Promise.reject(new Error("dolu"));
    bellek[a] = v; return Promise.resolve(); },
  sil: function (a) { olaylar.push("sil:" + a); delete bellek[a]; return Promise.resolve(); } };
var erisimDurumu = "tamam", kilit = true, kopyadanYuklendi = false;
globalThis.Erisim = {
  cevrimdisi: function () { return kopyadanYuklendi; },
  kilitVar: function () { return kilit; },
  anahtarSar: function (dek) { return "SARILI:" + dek; },
  anahtarAc: function (s) {
    olaylar.push("kilitEkrani");
    var d = erisimDurumu;
    setImmediate(function () {
      erisimSonucu(JSON.stringify(d === "tamam" ? { durum: "tamam", dek: s.slice(7) } : { durum: d }));
    });
  },
  ayarlar: function () {} };
var yanitlar = {}, bekleyenAc = null;
function fetch(yol, s) {
  s = s || {};
  olaylar.push((s.method || "GET") + " " + yol);
  var q = yanitlar[yol], y = q && q.length ? q.shift() : { kod: 200, v: {} };
  if (y === "ag") return Promise.reject(new TypeError("ag"));
  if (y === "asili") return new Promise(function (ok, red) {
    if (s.signal) s.signal.addEventListener("abort", function () { red(new Error("abort")); }); });
  if (y === "bekle") return new Promise(function (ok) {
    bekleyenAc = function () { ok({ status: 200, json: function () { return Promise.resolve({}); } }); }; });
  return Promise.resolve({ status: y.kod, json: function () { return Promise.resolve(JSON.parse(JSON.stringify(y.v))); } });
}
var zamanlayicilar = [];
function setTimeout(f, ms) { zamanlayicilar.push({ f: f, ms: ms }); return zamanlayicilar.length; }
function clearTimeout(n) { if (zamanlayicilar[n - 1]) zamanlayicilar[n - 1].f = function () {}; }
var kayit = { goster: 0, yoklama: 0, oturumKapandi: 0, reload: 0, dil: null, esitle: 0 };
var location = { host: "h", hash: "", reload: function () { kayit.reload++; } };
var durum = { onbellek: {}, etiketler: null }, icerik = new Oge("main");
function statikYaz() {}
function dilUygula(d, k) { kayit.dil = d; DIL = d; KATALOG = k || {}; }
function dilOku() { return "tr"; }
function katalogYukle() { return Promise.resolve(); }
function kullaniciGoster() {}
function goster() { kayit.goster++; }
function yenile() { location.reload(); }
function yoneticiYoklamaBaslat() { kayit.yoklama++; }
function yoneticiYoklamaDurdur() {}
function seritGoster() {}
function beklemeDurdur() {}
function oturumKapandi() { kayit.oturumKapandi++; }
function bosalt() {
  var p = Promise.resolve();
  for (var i = 0; i < 40; i++) p = p.then(function () { return new Promise(function (r) { setImmediate(r); }); });
  return p;
}
"""


def _calistir(islevler, senaryo):
    kod = ("(async function () {\n" + ORTAM
           + "\n".join(_degisken(d) for d in DEGISKENLER) + "\n"
           + "\n".join(_islev(f) for f in islevler)
           + "\nKOPYA_DEPO = SAHTE_DEPO;\n" + senaryo
           + "\n})().then(function (r) { process.stdout.write(JSON.stringify(r === undefined ? null : r)); },"
             " function (e) { process.stderr.write(String(e && e.stack || JSON.stringify(e))); process.exit(1); });")
    r = subprocess.run([NODE, "-e", kod], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# ── Görev 4: saklama + şifreleme ─────────────────────────────────────────────
def test_sifrele_coz_gidis_donus_ve_her_yazista_yeni_iv():
    r = _calistir(TEMEL, r"""
  var dek = dekUret(), veri = { a: "Çalışma ğüşiöç", liste: [1, 2, 3] };
  var s1 = await sifrele(dek, "ali", veri), s2 = await sifrele(dek, "ali", veri);
  var geri = await coz(dek, { kullanici_adi: "ali", iv: s1.iv, sifreli: s1.sifreli });
  return { geri: geri, ivBoy: b64Coz(s1.iv).length, ayniIv: s1.iv === s2.iv, dekBoy: b64Coz(dek).length,
           acikMetinYok: new TextDecoder().decode(s1.sifreli).indexOf("liste") < 0 };
""")
    assert r == {"geri": {"a": "Çalışma ğüşiöç", "liste": [1, 2, 3]}, "ivBoy": 12, "ayniIv": False,
                 "dekBoy": 32, "acikMetinYok": True}


def test_baska_kullanici_yanlis_dek_ya_da_bozuk_veri_cozulemez():
    r = _calistir(TEMEL, r"""
  var dek = dekUret(), s = await sifrele(dek, "ali", { x: 1 }), sonuc = [];
  var denemeler = [[dek, "veli", s.sifreli], [dekUret(), "ali", s.sifreli], [dek, "ali", new Uint8Array(40).buffer],
                   ["gecersiz base64!", "ali", s.sifreli]];
  for (var i = 0; i < denemeler.length; i++) {
    var d = denemeler[i];
    try { await coz(d[0], { kullanici_adi: d[1], iv: s.iv, sifreli: d[2] }); sonuc.push("acildi"); }
    catch (h) { sonuc.push(h.tur); }
  }
  return sonuc;
""")
    assert r == ["bozuk", "bozuk", "bozuk", "bozuk"]


def test_sikismis_boyut_siniri_asilirsa_buyuk():
    r = _calistir(TEMEL, r"""
  KOPYA_SINIR = 10;
  try { await sifrele(dekUret(), "ali", { x: "a".repeat(1000) }); return "yazildi"; } catch (h) { return h.tur; }
""")
    assert r == "buyuk"
    assert "KOPYA_SINIR = 50 * 1024 * 1024" in _degisken("KOPYA_SINIR")


@pytest.mark.parametrize("durum", ["tamam", "iptal", "gecersiz", "kilitYok", "hata"])
def test_anahtar_ac_sonucu_java_geri_cagrisiyla_doner(durum):
    r = _calistir(TEMEL, "erisimDurumu = %s;\n  return await anahtarAc('SARILI:QUJD');" % json.dumps(durum))
    assert r == ({"durum": "tamam", "dek": "QUJD"} if durum == "tamam" else {"durum": durum})


@pytest.mark.parametrize("kayit, simdi, gorulen, beklenen", [
    (None, 0, 0, "yok"),
    ({"surum": 1, "zaman": 1000}, 1000 + 30 * 86400000, 0, "tamam"),
    ({"surum": 1, "zaman": 1000}, 1001 + 30 * 86400000, 0, "eski"),
    ({"surum": 1, "zaman": 10 ** 12}, 10 ** 12, 10 ** 12 + 5 * 60000, "tamam"),       # 5 dk saat kayması tolere
    ({"surum": 1, "zaman": 10 ** 12}, 10 ** 12, 10 ** 12 + 5 * 60000 + 1, "saat"),   # saat geri alınmış
    ({"surum": 2, "zaman": 1000}, 1000, 0, "surum"),
])
def test_kopya_durumu_30_gun_saat_geri_alma_surum(kayit, simdi, gorulen, beklenen):
    r = _calistir(TEMEL, "return kopyaDurumu(%s, %d, %d);" % (json.dumps(kayit), simdi, gorulen))
    assert r == beklenen


def test_gorulen_saat_yalniz_ileri_gider_katalog_sifresiz_saklanir():
    r = _calistir(TEMEL, r"""
  await saatGordu(500); await saatGordu(300);
  var a = bellek.saat;
  katalogSakla("en", { "Çıkış": "Log out" });
  await bosalt();
  return [a, bellek.katalog];
""")
    assert r == [500, {"dil": "en", "katalog": {"Çıkış": "Log out"}}]


def test_erisim_ya_da_akis_yoksa_destek_yok():
    r = _calistir(TEMEL, r"""
  var a = cevrimdisiDestekli();
  var e = globalThis.Erisim; delete globalThis.Erisim;
  var b = [apkYeni(), cevrimdisiDestekli()];
  globalThis.Erisim = e;
  var ds = globalThis.DecompressionStream; globalThis.DecompressionStream = undefined;
  var c = [apkYeni(), cevrimdisiDestekli()];
  globalThis.DecompressionStream = ds;
  return [a, b, c];
""")
    assert r == [True, [False, False], [True, False]]


def test_indexeddb_adi_ve_deposu():
    f = _islev("kopyaDeposu")
    assert 'indexedDB.open("kalite_cevrimdisi", 1)' in f and 'createObjectStore("kopya")' in f


def test_kilit_ekrani_acikken_ikinci_istek_hata_ilki_bozulmaz():
    # Java ikinci isteğe "hata" verir, ilkinin sonucu sonra gelir: tek bekleyen yuvası ilk sözü kaybetmemeli
    r = _calistir(TEMEL, r"""
  var a = anahtarAc('SARILI:QUJD'), b = anahtarAc('SARILI:RUZH');
  return [await a, await b, olaylar.filter(function (o) { return o === "kilitEkrani"; }).length];
""")
    assert r == [{"durum": "tamam", "dek": "QUJD"}, {"durum": "hata"}, 1]


# ── Görev 5: eşitleme ────────────────────────────────────────────────────────
ESITLEME = TEMEL + ("istek", "getir", "girisGoster", "oturumuKur", "acilisTamam", "cikisYap", "beklemeYokla",
                    "sirayla", "kopyaGetir", "itpKayitYollari", "kuyruk", "esitle", "kopyaKaydet", "esitlemeYaz",
                    "zamanYaz", "esitleBaslat", "cevrimdisiOturum", "kayitYollari", "kayitSonrasi", "kopyaKismi")

ESITLEME_YANITLARI = r"""
  yanitlar["/api/ben"] = [{ kod: 200, v: { ad: "ali", dil: "tr" } }];
  yanitlar["/api/itp"] = [{ kod: 200, v: { kayitlar: [{ _id: 1 }, { _id: 2 }, { _id: 3 }], indirebilir: true } }];
  yanitlar["/api/itp/1"] = [{ kod: 200, v: { _id: 1, no: "ITP-1", indirebilir: true } }];
  yanitlar["/api/itp/2"] = [{ kod: 404, v: { hata: "yok" } }];
  yanitlar["/api/itp/3"] = [{ kod: 409, v: { hata: "Kayıt bozuk" } }];
  depo("jeton", "J"); depo("kullanici", { ad: "ali", rol: "okuyucu" }); depo("dek", dekUret());
"""
GETLER = 'olaylar.filter(function (o) { return o.indexOf("GET ") === 0; })'


def test_esitleme_sirasi_404_duser_409_hata_saklanir_ilerleme():
    r = _calistir(ESITLEME, ESITLEME_YANITLARI + r"""
  var ilerleme = [];
  esitlemeYaz = function (m) { ilerleme.push(m); };
  var s = await esitleBaslat();
  var v = bellek.veri, acik = await coz(v.sarili_dek.slice(7), v);
  return { s: s, sira: %s, anahtarlar: Object.keys(acik.yanitlar).sort(), hata: acik.yanitlar["/api/itp/3"],
           kayit: { ad: v.kullanici_adi, surum: v.surum, sarili: v.sarili_dek.indexOf("SARILI:") === 0, nesil: v.nesil },
           anlik: { surum: acik.surum, dil: acik.dil, kullanici: acik.kullanici }, ilk: ilerleme[0],
           son: ilerleme[ilerleme.length - 1] };
""" % GETLER)
    assert r["s"] == "tamam"
    assert r["sira"] == ["GET /api/ben", "GET /api/etiketler", "GET /api/ozet", "GET /api/wps", "GET /api/pqr",
                         "GET /api/std", "GET /api/cert", "GET /api/itp", "GET /api/itp/1", "GET /api/itp/2",
                         "GET /api/itp/3"]
    assert "/api/itp/2" not in r["anahtarlar"] and "/api/itp/1" in r["anahtarlar"]
    assert r["hata"]["_hata"]["kod"] == 409 and r["hata"]["_hata"]["mesaj"] == "Kayıt bozuk"
    assert r["kayit"] == {"ad": "ali", "surum": 1, "sarili": True, "nesil": 0}
    assert r["anlik"] == {"surum": 1, "dil": "tr", "kullanici": {"ad": "ali", "rol": "okuyucu"}}
    assert r["ilk"] == "Eşitleniyor 1/8" and r["son"].startswith("Son eşitleme: ")


@pytest.mark.parametrize("bozan", ['"ag"', '{ kod: 500, v: {} }', '{ kod: 401, v: {} }'])
def test_ag_5xx_401_eslemeyi_iptal_eder_eski_kopya_aynen_kalir(bozan):
    r = _calistir(ESITLEME, ESITLEME_YANITLARI + r"""
  bellek.veri = { eski: true };
  yanitlar["/api/wps"] = [%s];
  var s = await esitleBaslat();
  return { s: s, veri: bellek.veri, yazma: olaylar.indexOf("yaz:veri"), mesaj: ogeler["esitleme"].textContent };
""" % bozan)
    assert r == {"s": "hata", "veri": {"eski": True}, "yazma": -1, "mesaj": "Son eşitleme başarısız"}


def test_cikis_eslemeyle_yarisirsa_veri_geri_gelmez_istek_de_atilmaz():
    r = _calistir(ESITLEME, ESITLEME_YANITLARI + r"""
  yanitlar["/api/ozet"] = ["bekle"];
  var p = esitleBaslat();
  await bosalt();
  await cikisYap();          // eşitleme /api/ozet yanıtını beklerken
  bekleyenAc();
  var s = await p;
  await bosalt();
  var i = olaylar.indexOf("POST /api/cikis");
  return { s: s, veri: bellek.veri === undefined,
           sonraGet: olaylar.slice(i).filter(function (o) { return o.indexOf("GET ") === 0; }).length };
""")
    assert r == {"s": "iptal", "veri": True, "sonraGet": 0}


def test_cikis_once_yerel_kopyayi_siler_sunucuyu_beklemez():
    r = _calistir(ESITLEME, r"""
  bellek.veri = { x: 1 }; depo("jeton", "J"); depo("dek", "D");
  yanitlar["/api/cikis"] = ["asili"];   // sunucu yanıt vermiyor
  await cikisYap();
  return { olaylar: olaylar, jeton: depo("jeton"), dek: depo("dek"), mesaj: ogeler["giris-mesaj"].textContent };
""")
    assert r["olaylar"][:2] == ["sil:veri", "POST /api/cikis"]
    assert r["jeton"] is None and r["dek"] is None and r["mesaj"] == "Çıkış yapıldı."


def test_cikista_kopya_silinemezse_giriste_bildirilir_cikis_surer():
    r = _calistir(ESITLEME, r"""
  bellek.veri = { x: 1 }; depo("jeton", "J");
  SAHTE_DEPO.sil = function () { return Promise.reject(new Error("kilitli")); };
  await cikisYap();
  return { jeton: depo("jeton"), post: olaylar.indexOf("POST /api/cikis") >= 0, mesaj: ogeler["giris-mesaj"].textContent };
""")
    assert r == {"jeton": None, "post": True, "mesaj": "Çıkış yapıldı. Çevrimdışı kopya silinemedi."}


def test_401_nesli_artirir_suren_esitleme_yazamaz_kaynak():
    assert "cevrimdisi.nesil++" in _islev("oturumKapandi")


def test_onceki_kullanici_kopyasi_silinemezse_bildirilir():
    r = _calistir(ESITLEME, r"""
  bellek.veri = { kullanici_adi: "veli" };
  SAHTE_DEPO.sil = function () { return Promise.reject(new Error("kilitli")); };
  await cevrimdisiOturum({ ad: "ali" });
  return { nesil: cevrimdisi.nesil, mesaj: ogeler["esitleme"].textContent };
""")
    assert r == {"nesil": 1, "mesaj": "Önceki kullanıcının çevrimdışı kopyası silinemedi."}


def test_cevrimdisi_baslarken_saat_yazilamazsa_seritte_bildirilir():
    r = _calistir(CEVRIMDISI, r"""
  SAHTE_DEPO.yaz = function () { return Promise.reject(new Error("dolu")); };
  cevrimdisiBasla({ yanitlar: {}, kullanici: { ad: "ali" }, zaman: Date.now() });
  await bosalt();
  return ogeler["cevrimdisi-serit"].textContent;
""")
    assert r.endswith(" Tablet saati kaydedilemedi.")


def test_401_kopyayi_silmez_kaynak():
    assert "kopyaSil" not in _islev("oturumKapandi")


def test_kilit_yoksa_kopya_yapilmaz_bildirilir():
    r = _calistir(ESITLEME, ESITLEME_YANITLARI + r"""
  kilit = false;
  return { s: await esitleBaslat(), istek: olaylar.length, veri: bellek.veri === undefined,
           mesaj: ogeler["esitleme"].textContent };
""")
    assert r == {"s": "kilitYok", "istek": 0, "veri": True, "mesaj": "Çevrimdışı kopya için tablete ekran kilidi koyun."}


def test_erisim_yoksa_eslenmez_ileti_de_yok():
    r = _calistir(ESITLEME, ESITLEME_YANITLARI + r"""
  delete globalThis.Erisim;
  return { s: await esitleBaslat(), istek: olaylar.length, mesaj: document.getElementById("esitleme").textContent };
""")
    assert r == {"s": "yok", "istek": 0, "mesaj": ""}


def test_desteklenmeyen_cihazda_bildirilir():
    r = _calistir(ESITLEME, ESITLEME_YANITLARI + r"""
  globalThis.CompressionStream = undefined;
  return { s: await esitleBaslat(), istek: olaylar.length, mesaj: ogeler["esitleme"].textContent };
""")
    assert r == {"s": "desteksiz", "istek": 0, "mesaj": "Bu cihazda çevrimdışı kopya desteklenmiyor."}


@pytest.mark.parametrize("bozma, mesaj", [
    ("yazmaHatasi = true;", "Eşitleme kaydedilemedi; eski kopya korunuyor."),
    ("KOPYA_SINIR = 10;", "Çevrimdışı kopya çok büyük (50 MB üstü); eşitlenmedi."),
])
def test_yazilamaz_ya_da_buyukse_eski_kopya_korunur(bozma, mesaj):
    r = _calistir(ESITLEME, ESITLEME_YANITLARI + r"""
  bellek.veri = { eski: true }; %s
  return { s: await esitleBaslat(), veri: bellek.veri, mesaj: ogeler["esitleme"].textContent };
""" % bozma)
    assert r == {"s": "hata", "veri": {"eski": True}, "mesaj": mesaj}


@pytest.mark.parametrize("yol, beklenen", [
    ("/api/wps/5?surum=3", ["/api/ozet", "/api/wps"]),
    ("/api/cert", ["/api/ozet", "/api/cert"]),
    ("/api/itp", ["/api/ozet", "/api/itp"]),
    ("/api/itp/7", ["/api/ozet", "/api/itp", "/api/itp/7"]),
    ("/api/itp/7/yeni-rev", ["/api/ozet", "/api/itp", "/api/itp/7"]),
    ("/api/itp/olustur", None), ("/api/itp/duzelt", None), ("/api/giris", None), ("/api/cikis", None),
    ("/api/ben/dil", None), ("/api/cihazlar/3/onayla", None), ("/api/cihaz/bekleme", None),
])
def test_kayit_yollari(yol, beklenen):
    assert _calistir(ESITLEME, "return kayitYollari(%s);" % json.dumps(yol)) == beklenen


def test_yenile_sonrasi_oturumdaki_dek_ile_kayit_sonrasi_kismi_tazeleme():
    r = _calistir(ESITLEME, ESITLEME_YANITLARI + r"""
  await esitleBaslat();
  // «Yenile»: sayfa belleği sıfırlanır; sessionStorage (jeton + DEK) kalır
  cevrimdisi = { acik: false, nesil: 0, veri: null, boyut: 0, sira: Promise.resolve() };
  olaylar = [];
  yanitlar["/api/itp"] = [{ kod: 200, v: { kayitlar: [{ _id: 1 }, { _id: 4 }] } }];
  yanitlar["/api/itp/1"] = [{ kod: 200, v: { _id: 1, no: "ITP-1 yeni" } }];
  yanitlar["/api/itp/4"] = [{ kod: 200, v: { _id: 4, no: "ITP-4" } }];
  await istek("POST", "/api/itp/1/onay", {});
  await cevrimdisi.sira;
  var v = bellek.veri, acik = await coz(v.sarili_dek.slice(7), v);
  return { getler: %s, no1: acik.yanitlar["/api/itp/1"].no,
           itp: Object.keys(acik.yanitlar).filter(function (a) { return a.indexOf("/api/itp/") === 0; }).sort() };
""" % GETLER)
    assert r["getler"] == ["GET /api/ozet", "GET /api/itp", "GET /api/itp/1", "GET /api/itp/4"]
    assert r["itp"] == ["/api/itp/1", "/api/itp/4"]          # 3 artık listede yok: düştü
    assert r["no1"] == "ITP-1 yeni"


def test_kullanici_degisince_eski_kopya_silinir_her_giriste_yeni_dek():
    r = _calistir(ESITLEME, r"""
  bellek.veri = { kullanici_adi: "veli" }; depo("dek", "ESKI");
  await cevrimdisiOturum({ ad: "ali" });
  var a = { silindi: bellek.veri === undefined, nesil: cevrimdisi.nesil, yeniDek: depo("dek") !== "ESKI" };
  bellek.veri = { kullanici_adi: "ali" };
  await cevrimdisiOturum({ ad: "ali" });
  a.ayniKullaniciKalir = bellek.veri !== undefined;
  return a;
""")
    assert r == {"silindi": True, "nesil": 1, "yeniDek": True, "ayniKullaniciKalir": True}


def test_202_cihaz_onayi_yolunda_giristen_sonra_esitleme_baslar():
    r = _calistir(ESITLEME, r"""
  var gercek = esitleBaslat;
  esitleBaslat = function () { kayit.esitle++; return gercek(); };
  bekleme = { jeton: "B", zamanlayici: null };
  yanitlar["/api/cihaz/bekleme"] = [{ kod: 200, v: { durum: "onayli", jeton: "OT", kullanici: { ad: "ali", rol: "okuyucu" } } }];
  yanitlar["/api/ben"] = [{ kod: 200, v: { ad: "ali", dil: "tr" } }];
  beklemeYokla();
  await bosalt();
  await cevrimdisi.sira;
  return { esitle: kayit.esitle, jeton: depo("jeton"), dek: !!depo("dek"), veri: !!bellek.veri };
""")
    assert r == {"esitle": 1, "jeton": "OT", "dek": True, "veri": True}


def test_dil_degisince_yeniden_eslenir_katalog_saklanir_kaynak():
    assert "esitleBaslat()" in _islev("dilDegistir") and "katalogSakla(r.dil, r.katalog)" in _islev("dilDegistir")
    assert "katalogSakla(r.dil, r.katalog)" in _islev("katalogYukle")
    assert "esitleBaslat()" in _islev("acilisTamam")
    assert 'getElementById("esitle").onclick' in JS


def test_gorulen_saat_yazilamazsa_sessiz_kalmaz():
    r = _calistir(ESITLEME, ESITLEME_YANITLARI + r"""
  var yaz = SAHTE_DEPO.yaz;
  SAHTE_DEPO.yaz = function (a, v) { return a === "saat" ? Promise.reject(new Error("dolu")) : yaz(a, v); };
  return { s: await esitleBaslat(), mesaj: ogeler["esitleme"].textContent };
""")
    assert r == {"s": "hata", "mesaj": "Son eşitleme başarısız"}




# ── Görev 6: çevrimdışı mod ──────────────────────────────────────────────────
CEVRIMDISI = ESITLEME + ("kopyadanGetir", "sunucuYoklamasi", "cevrimdisiMi", "acilis", "cevrimdisiGirisGoster",
                         "cevrimdisiAc", "cevrimdisiKapandi", "cevrimdisiBasla")

KOPYA_HAZIRLA = r"""
  var SIMDI = Date.now();
  async function kopyaHazirla(zaman) {
    var dek = dekUret();
    var s = await sifrele(dek, "ali", { surum: CEVRIMDISI_SURUM, zaman: zaman, dil: "tr",
      kullanici: { ad: "ali", rol: "yonetici", rol_adi: "Yönetici" },
      yanitlar: { "/api/wps": { kayitlar: [{ _id: 1, no: "W-1" }], duzenleyebilir: true },
                  "/api/itp/9": { _id: 9, indirebilir: true, durum: "taslak" },
                  "/api/itp/3": { _hata: { tur: "sunucu", kod: 409, mesaj: "Kayıt bozuk" } } } });
    bellek.veri = { kullanici_adi: "ali", sarili_dek: "SARILI:" + dek, iv: s.iv, sifreli: s.sifreli,
                    surum: CEVRIMDISI_SURUM, zaman: zaman, nesil: 0 };
    yanitlar["/api/katalog?dil=tr"] = ["ag", "ag", "ag"];   // varsayılan: sunucu yanıtsız
  }
"""


def test_kopyadan_acilis_kilit_ekrani_salt_okunur_getir_ve_gizlenenler():
    r = _calistir(CEVRIMDISI, KOPYA_HAZIRLA + r"""
  await kopyaHazirla(SIMDI - 1000);
  kopyadanYuklendi = true;
  await acilis();
  var ekran = { form: ogeler["giris-formu"].hidden, kart: ogeler["giris-cevrimdisi"].hidden,
                bilgi: ogeler["cevrimdisi-bilgi"].textContent, ac: ogeler["cevrimdisi-ac"].hidden };
  await cevrimdisiAc();
  var wps = await getir("/api/wps"), itp = await getir("/api/itp/9?x=1"), yok, bozuk;
  try { await getir("/api/pqr"); } catch (h) { yok = h.mesaj; }
  try { await getir("/api/itp/3"); } catch (h) { bozuk = h; }
  return { ekran: ekran, acik: cevrimdisi.acik, wps: wps, itp: itp, yok: yok, bozuk: bozuk,
           ag: olaylar.filter(function (o) { return /^(GET|POST|PUT|DELETE) /.test(o); }),
           kilitEkrani: olaylar.indexOf("kilitEkrani") >= 0, yoklama: kayit.yoklama, goster: kayit.goster,
           jeton: depo("jeton"), kullanici: depo("kullanici").ad,
           serit: [ogeler["cevrimdisi-serit"].hidden, ogeler["cevrimdisi-serit"].textContent],
           gizli: ["dil", "yenile", "esitle"].map(function (i) { return ogeler[i].hidden; }), baglan: ogeler["baglan"].hidden };
""")
    assert r["ekran"]["form"] is True and r["ekran"]["kart"] is False and r["ekran"]["ac"] is False
    assert r["ekran"]["bilgi"].startswith("ali · son eşitleme: ")
    assert r["acik"] is True and r["kilitEkrani"] is True
    assert r["wps"]["duzenleyebilir"] is False and r["wps"]["indirebilir"] is False
    assert r["wps"]["kayitlar"][0]["no"] == "W-1"
    assert r["itp"]["indirebilir"] is False and r["itp"]["duzenleyebilir"] is False   # sorgu dizgesi atılır
    assert r["yok"] == "Bu veri çevrimdışı kopyada yok."
    assert r["bozuk"]["kod"] == 409 and r["bozuk"]["mesaj"] == "Kayıt bozuk"
    assert r["ag"] == ["GET /api/katalog?dil=tr"]           # yalnız açılış yoklaması; çevrimdışında hiç istek yok
    assert r["yoklama"] == 0 and r["goster"] == 1           # Yönetici de olsa cihaz yoklaması başlamaz
    assert r["jeton"] is None and r["kullanici"] == "ali"
    assert r["serit"][0] is False and r["serit"][1].startswith("Çevrimdışı — son eşitleme: ")
    assert r["gizli"] == [True, True, True] and r["baglan"] is False


def test_acilis_yoklamasi_5_sn_kopya_yoksa_istek_yok():
    r = _calistir(CEVRIMDISI, KOPYA_HAZIRLA + r"""
  var a = await cevrimdisiMi();
  var istekYok = olaylar.length === 0;
  await kopyaHazirla(SIMDI);
  yanitlar["/api/katalog?dil=tr"] = ["asili"];
  var p = cevrimdisiMi();
  await bosalt();
  var ms = zamanlayicilar[0].ms;
  zamanlayicilar[0].f();                 // 5 sn doldu: AbortController keser
  var b = await p;
  yanitlar["/api/katalog?dil=tr"] = [{ kod: 200, v: {} }];
  var c = await cevrimdisiMi();          // sunucu yanıt verdi: çevrimiçi kalınır
  return [a, istekYok, ms, b, c];
""")
    assert r == [False, True, 5000, True, False]


def test_kopyadan_yuklense_de_sunucu_yanit_verirse_cevrimici_kalinir():
    # Kapı sonucu düzeltme 1: kabuk indirmesi zaman aşımına uğrasa da sunucu ulaşılabilir olabilir
    r = _calistir(CEVRIMDISI, KOPYA_HAZIRLA + r"""
  await kopyaHazirla(SIMDI);
  kopyadanYuklendi = true;
  yanitlar["/api/katalog?dil=tr"] = [{ kod: 200, v: {} }];
  await acilis();
  return { acik: cevrimdisi.acik, goster: kayit.goster,
           yoklama: olaylar.indexOf("GET /api/katalog?dil=tr") >= 0, kopya: bellek.veri !== undefined };
""")
    assert r == {"acik": False, "goster": 1, "yoklama": True, "kopya": True}


def test_katalog_saklanamazsa_sessiz_kalmaz():
    r = _calistir(CEVRIMDISI, r"""
  yazmaHatasi = true;
  katalogSakla("en", {});
  await bosalt();
  return ogeler["esitleme"].textContent;
""")
    assert r == "Çevrimdışı giriş ekranının dili kaydedilemedi."


@pytest.mark.parametrize("durum, mesaj, kopya_kalir", [
    ("iptal", "", True),
    ("gecersiz", "Tablet kilidi değişti; bağlanıp yeniden eşitleyin.", False),
    ("kilitYok", "Tablet kilidi değişti; bağlanıp yeniden eşitleyin.", False),
    ("hata", "Tablet kilidi açılamadı.", True),
])
def test_kilit_ekrani_iptal_gecersiz_anahtar_ayrimi(durum, mesaj, kopya_kalir):
    r = _calistir(CEVRIMDISI, KOPYA_HAZIRLA + r"""
  await kopyaHazirla(SIMDI);
  erisimDurumu = %s;
  await cevrimdisiAc();
  return { acik: cevrimdisi.acik, mesaj: ogeler["cevrimdisi-mesaj"].textContent, kopya: bellek.veri !== undefined,
           dugme: ogeler["cevrimdisi-ac"].disabled, goster: kayit.goster };
""" % json.dumps(durum))
    assert r == {"acik": False, "mesaj": mesaj, "kopya": kopya_kalir, "dugme": False, "goster": 0}


def test_dek_acilip_veri_acilamazsa_kopya_bozuk_silinir():
    r = _calistir(CEVRIMDISI, KOPYA_HAZIRLA + r"""
  await kopyaHazirla(SIMDI);
  bellek.veri.sarili_dek = "SARILI:" + dekUret();   // başka anahtar: AES-GCM doğrulaması tutmaz
  await cevrimdisiAc();
  return { acik: cevrimdisi.acik, mesaj: ogeler["cevrimdisi-mesaj"].textContent, kopya: bellek.veri !== undefined,
           ac: ogeler["cevrimdisi-ac"].hidden };
""")
    assert r == {"acik": False, "mesaj": "Kopya okunamadı; bağlanın.", "kopya": False, "ac": True}


def test_30_gunden_eski_kopya_acilmaz_silinir():
    r = _calistir(CEVRIMDISI, KOPYA_HAZIRLA + r"""
  await kopyaHazirla(SIMDI - 31 * 86400000);
  kopyadanYuklendi = true;
  await acilis();
  return { kopya: bellek.veri !== undefined, kart: ogeler["giris-cevrimdisi"].hidden,
           mesaj: ogeler["giris-mesaj"].textContent };
""")
    assert r["kopya"] is False and r["kart"] is True and r["mesaj"].startswith("Sunucuya ulaşılamıyor.")


def test_saat_geri_alinmissa_ya_da_surum_farkliysa_acilmaz():
    r = _calistir(CEVRIMDISI, KOPYA_HAZIRLA + r"""
  await kopyaHazirla(SIMDI - 1000);
  bellek.saat = SIMDI + 86400000;        // daha önce yarını görmüştük
  kopyadanYuklendi = true;
  await acilis();
  var a = [ogeler["cevrimdisi-ac"].hidden, ogeler["cevrimdisi-mesaj"].textContent, bellek.veri !== undefined];
  bellek.saat = 0; bellek.veri.surum = 99;
  await acilis();
  return [a, [ogeler["cevrimdisi-ac"].hidden, ogeler["cevrimdisi-mesaj"].textContent, bellek.veri !== undefined]];
""")
    assert r[0] == [True, "Tablet saati geri alınmış görünüyor; kopya açılmadı. Saati düzeltin ya da bağlanın.", True]
    assert r[1] == [True, "Bağlanıp yeniden eşitleyin.", True]


def test_cevrimdisi_giris_ekrani_sifresiz_katalogla_dogru_dilde():
    r = _calistir(CEVRIMDISI, KOPYA_HAZIRLA + r"""
  await kopyaHazirla(SIMDI);
  bellek.katalog = { dil: "en", katalog: {} };
  kopyadanYuklendi = true;
  await acilis();
  return [kayit.dil, olaylar.indexOf("kilitEkrani")];
""")
    assert r == ["en", -1]                  # şifre çözülmeden (kilit sorulmadan) dil uygulandı


def test_cevrimdisinde_cikis_kopyayi_siler_yeniden_yukler_sunucuya_gitmez():
    r = _calistir(CEVRIMDISI, KOPYA_HAZIRLA + r"""
  await kopyaHazirla(SIMDI);
  await cevrimdisiAc();
  await cikisYap();
  return { kopya: bellek.veri !== undefined, reload: kayit.reload,
           post: olaylar.filter(function (o) { return o.indexOf("POST ") === 0; }) };
""")
    assert r == {"kopya": False, "reload": 1, "post": []}


def test_kaynak_baglamalari_ve_html():
    assert 'if (!depo("jeton") && !cevrimdisi.acik)' in _islev("goster")
    assert "cevrimdisi.acik ? kopyadanGetir(yol)" in _islev("getir")
    assert 'getElementById("giris-cevrimdisi").hidden = true' in _islev("girisGoster")
    for bag in ('getElementById("cevrimdisi-ac").onclick = cevrimdisiAc;',
                'getElementById("cevrimdisi-dene").onclick = yenile;', 'getElementById("baglan").onclick = yenile;'):
        assert bag in JS, bag
    assert JS.rstrip().endswith("acilis();")
    html = (KOK / "tablet" / "web" / "index.html").read_text(encoding="utf-8")
    for kimlik in ("giris-cevrimdisi", "cevrimdisi-bilgi", "cevrimdisi-mesaj", "cevrimdisi-ac", "cevrimdisi-dene",
                   "cevrimdisi-serit", "baglan", "esitle", "esitleme"):
        assert f'id="{kimlik}"' in html, kimlik
