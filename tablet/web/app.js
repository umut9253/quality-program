/* © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved. */
/* Kalite Yönetim Sistemi — tablet arayüzü.
   Sunucu: bu bilgisayardaki app/sunucu.py (HTTPS). Kullanıcı adı + şifre ile giriş →
   oturum jetonu (sessionStorage; uygulama kapanınca silinir) → Authorization: Bearer.
   Düzenleme yetkisi sunucuda denetlenir; arayüz yalnız gösterir/gizler.
   Dil (spec 2026-11-25): kaynak metin Türkçe; t(metin) İngilizce katalogdan (/api/katalog)
   çevirir, N_(metin) yalnız anahtarı işaretler (kullanıldığı yerde t() çevirir). Kayda giden
   seçmeli değerler Türkçe kalır; yalnız gösterim çevrilir. */
"use strict";
var _YAPI = "38168058d0ded46903b0a0996107d45e";

function N_(s) { return s; }
var BOLUM_ADI = { ana: N_("Ana Sayfa"), wps: "WPS", pqr: "PQR", std: N_("Standartlar"), cert: N_("Sertifikalar"),
  itp: N_("ITP / Kalite Planı") };
var SEKME_BOLUM = { 1: "wps", 2: "pqr", 3: "std", 4: "cert" };   // ozet.SEKME ile aynı indeksler
var SEVIYE_ADI = { kritik: N_("Kritik"), uyari: N_("Uyarı"), bilgi: N_("Bilgi") };
var STD_DURUM = { guncel: [N_("Güncel"), "iyi"], guncelleme: [N_("Güncelleme Var"), "dikkatli"],
  manuel: [N_("Manuel Kontrol"), "turuncu"], hata: [N_("Kontrol Hatası"), "kotu"], kontrol: [N_("Kontrol Edilmedi"), ""] };
// anahtarlar kayıttaki (Türkçe) değerlerdir: karşılaştırma ve renk için, ekranda t() ile çevrilir
var WPS_DURUM = { "Aktif": "iyi", "Revizyon Bekliyor": "dikkatli", "İptal": "kotu" };
var PQR_TEST = { "Geçti": "iyi", "Beklemede": "dikkatli", "Başarısız": "kotu" };
var UZUN_ALANLAR = ["notlar", "title", "kapsam"];

var durum = { etiketler: null, onbellek: {}, yetki: {}, bolum: "ana", arama: {} };
var icerik = document.getElementById("icerik");

/* ── dil ─────────────────────────────────────────────────────── */
var DIL = "tr";
var KATALOG = {};
// t(metin, {ad: değer}): önce çeviri (yoksa kaynak metin), sonra {ad} yerine değer
function t(s, v) {
  var m = Object.prototype.hasOwnProperty.call(KATALOG, s) ? KATALOG[s] : s;
  if (v) m = m.replace(/\{(\w+)\}/g, function (x, a) { return v[a] !== undefined && v[a] !== null ? v[a] : x; });
  return m;
}
function yerel() { return DIL === "en" ? "en-GB" : "tr-TR"; }   // tarih/saat biçimi (kayıt tarihleri ISO kalır)
// Kayıt tarihlerinin GÖSTERİMİ (V-TE-3): kayıtta ISO kalır. tr: GG.AA.YYYY, en: 25 Nov 2026
// (ay adları sabit dizi: tarayıcı yerelinden bağımsız). ISO olmayan değer olduğu gibi gösterilir.
var AY_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function tarihGoster(v, dil) {
  var m = typeof v === "string" ? /^(\d{4})-(\d{2})-(\d{2})$/.exec(v) : null;
  if (!m) return v;
  var y = +m[1], a = +m[2], g = +m[3], d = new Date(Date.UTC(y, a - 1, g));
  if (d.getUTCFullYear() !== y || d.getUTCMonth() !== a - 1 || d.getUTCDate() !== g) return v;   // 2026-02-31 vb.
  return dil === "en" ? g + " " + AY_EN[a - 1] + " " + y : m[3] + "." + m[2] + "." + m[1];
}
// Kullanıcının yazdığı sayı (V-5c4-25 / V-KP-1): TR virgül ondalık + nokta binlik, EN tersi; binlik ayracı
// yalnız tam 3 haneli gruptan önce. Geçersizse null. app/sayi_yazim.py sayi_oku ile birebir aynı kural
// (tests/test_sayi_yazim.py aynı tabloyla ikisini karşılaştırır).
function sayiOku(metin, dil) {
  var ond = dil === "en" ? "." : ",", bin = dil === "en" ? "," : ".";
  var s = String(metin === null || metin === undefined ? "" : metin).trim(), eksi = "";
  if (s.length && "+-−".indexOf(s.charAt(0)) >= 0) { eksi = s.charAt(0) === "+" ? "" : "-"; s = s.slice(1); }
  if (!/^(?:\d+(?:[.,]\d+)*|[.,]\d+)$/.test(s) || s.split(ond).length > 2) return null;
  var i = s.indexOf(ond), tam = i < 0 ? s : s.slice(0, i), kesir = i < 0 ? "" : s.slice(i + 1);
  if (!/^\d*$/.test(tam)) {
    var g = tam.split(bin);
    if (!/^[1-9]\d{0,2}$/.test(g[0]) || !g.slice(1).every(function (x) { return /^\d{3}$/.test(x); })) return null;
    tam = g.join("");
  }
  if ((i >= 0 && !kesir) || (!tam && !kesir) || kesir.indexOf(bin) >= 0) return null;
  var x = Number(eksi + (tam || "0") + (kesir ? "." + kesir : ""));
  return isFinite(x) ? x : null;
}
// Okunan değer gösterimi, app/itp/sayisal_arayuz.py sayi_goster ile birebir: 15 anlamlı basamaktan 4 ondalığa
// yarımda sıfırdan uzağa (excel_round), sondaki sıfırlar atılır, binlik ayracı ve üstel gösterim yok; TR virgül.
// |x| >= 1e22 (Python'da yuvarlanamaz, ValueError) ya da sonlu değilse null.
function sayiGoster(x, dil) {
  if (!(Math.abs(x) < 1e22)) return null;
  var p = Math.abs(x).toPrecision(15), us = 0, i = p.indexOf("e");
  if (i >= 0) { us = +p.slice(i + 1); p = p.slice(0, i); }
  var nokta = p.indexOf("."), rak = p.replace(".", ""), tamUzun = (nokta < 0 ? p.length : nokta) + us;
  if (tamUzun < 1) { rak = new Array(2 - tamUzun).join("0") + rak; tamUzun = 1; }
  while (rak.length < tamUzun + 5) rak += "0";
  var kes = rak.slice(0, tamUzun + 4).split("").map(Number);
  if (+rak.charAt(tamUzun + 4) >= 5) {   // yarımda yukarı (büyüklükte): elde ile
    for (var j = kes.length - 1; j >= 0; j--) { if (kes[j] < 9) { kes[j]++; break; } kes[j] = 0; }
    if (j < 0) { kes.unshift(1); tamUzun++; }
  }
  var y = Number((x < 0 ? "-" : "") + kes.slice(0, tamUzun).join("") + "." + kes.slice(tamUzun).join(""));
  // Python f"{y:.4f}": y'nin ikili değerinin tam ondalık açılımı (1e21 üstünde toFixed üstel yazar)
  var s = Math.abs(y) >= 1e21 ? BigInt(y).toString() : y.toFixed(4).replace(/0+$/, "").replace(/\.$/, "");
  if (s === "-0") s = "0";
  return dil === "en" ? s : s.replace(".", ",");
}
function sayiKurali(dil) {   // hata iletisi: katalogdaki kural cümlesi (Python kural() ile aynı metinler)
  return (dil || DIL) === "en"
    ? t("Ondalık ayracı nokta, binlik ayracı virgül; virgül yalnız tam 3 haneli gruptan önce yazılır (ör. 1,234.5).")
    : t("Ondalık ayracı virgül, binlik ayracı nokta; nokta yalnız tam 3 haneli gruptan önce yazılır (ör. 1.234,5).");
}
function dilOku() {   // bu cihazda son kullanılan dil (V-TE-4); erişilemezse Türkçe
  try { var d = localStorage.getItem("dil_son"); return d === "en" ? "en" : "tr"; } catch (e) { return "tr"; }
}
function dilKaydet(d) { try { localStorage.setItem("dil_son", d); } catch (e) { /* özel pencere vb.: kaydedilmez */ } }
function markaYaz() {   // "Kalite Yönetim Sistemi": ilk sözcük üst satır, gerisi küçük alt satır
  var m = t("Kalite Yönetim Sistemi"), i = m.indexOf(" "), k = document.querySelector(".marka");
  if (!k) return;
  k.textContent = i < 0 ? m : m.slice(0, i);
  if (i >= 0) { k.appendChild(document.createElement("br")); k.appendChild(el("span", null, m.slice(i + 1))); }
}
function statikYaz() {   // index.html'deki sabit metinler
  Array.prototype.forEach.call(document.querySelectorAll("[data-t]"), function (e) {
    e.textContent = t(e.getAttribute("data-t"));
  });
  Array.prototype.forEach.call(document.querySelectorAll("[data-t-aria]"), function (e) {
    e.setAttribute("aria-label", t(e.getAttribute("data-t-aria")));
  });
  document.documentElement.lang = DIL;
  var dilAd = document.getElementById("dil-ad");
  if (dilAd) dilAd.textContent = DIL === "tr" ? "English" : "T\u00fcrk\u00e7e";   // dil adı her zaman kendi dilinde: katalog dışı
  markaYaz();
  kullaniciGoster();
}
function dilUygula(dil, katalog) {
  if (dil !== DIL) { durum.etiketler = null; durum.onbellek = {}; }   // etiketler ve ITP metinleri dile bağlı
  DIL = dil; KATALOG = katalog || {};
  dilKaydet(dil);
  statikYaz();
}
// Jetonlu isteğe sunucu kullanıcının kendi dilini verir; jetonsuzda ?dil= esas (giriş ekranı)
function katalogYukle(dil) {
  return getir("/api/katalog?dil=" + dil).then(function (r) { dilUygula(r.dil, r.katalog); katalogSakla(r.dil, r.katalog); },
    function () {
      DIL = "tr"; KATALOG = {}; statikYaz();   // katalog alınamadı: Türkçe kaynak metinle devam (kaydedilmez)
    });
}

/* ── yardımcılar ─────────────────────────────────────────────── */
function el(etiket, sinif, metin) {
  var e = document.createElement(etiket);
  if (sinif) e.className = sinif;
  if (metin !== undefined && metin !== null) e.textContent = metin;
  return e;
}
// app/search_utils.tr_fold ile aynı: İ/I/ı/i eşdeğer
function trFold(s) {
  return String(s || "").replace(/[İIı]/g, "i").toLowerCase().replace(/\u0307/g, "");
}
function eslesir(sorgu, alanlar) {
  var q = trFold(sorgu).split(/\s+/).filter(Boolean);
  if (!q.length) return true;
  var yigin = alanlar.map(trFold).join(" ");
  return q.every(function (x) { return yigin.indexOf(x) >= 0; });
}
function kalanGun(bitis) {
  if (!bitis) return null;
  var b = new Date(String(bitis).slice(0, 10) + "T00:00:00");
  if (isNaN(b)) return null;
  var bugun = new Date(); bugun.setHours(0, 0, 0, 0);
  return Math.round((b - bugun) / 86400000);
}
function depo(ad, deger) {   // sessionStorage: uygulama kapanınca jeton silinir
  try {
    if (deger === undefined) return JSON.parse(sessionStorage.getItem(ad) || "null");
    if (deger === null) sessionStorage.removeItem(ad); else sessionStorage.setItem(ad, JSON.stringify(deger));
  } catch (e) { return null; }
}

/* ── sunucu ──────────────────────────────────────────────────── */
function istek(yontem, yol, govde, ekBasliklar) {
  var h = { "Accept": "application/json", "X-Dil": DIL };   // X-Dil: jetonsuz isteklerin (giriş) mesaj dili
  Object.keys(ekBasliklar || {}).forEach(function (a) { h[a] = ekBasliklar[a]; });
  var j = depo("jeton");
  if (j) h["Authorization"] = "Bearer " + j;
  var s = { method: yontem, headers: h, cache: "no-store" };
  if (govde !== undefined) { h["Content-Type"] = "application/json"; s.body = JSON.stringify(govde); }
  return fetch(yol, s).then(function (r) {
    return r.json().then(function (v) { return { kod: r.status, v: v }; },
                         function () { return { kod: r.status, v: {} }; });
  }, function () { throw { tur: "ag" }; }).then(function (y) {
    if (y.kod === 401 && yol !== "/api/giris") { oturumKapandi(); throw { tur: "oturum" }; }
    if (y.kod >= 400) throw { tur: "sunucu", kod: y.kod, mesaj: y.v.hata, kalan: y.v.kalan_sn, cakisma: y.v.cakisma };
    if (yontem !== "GET") kayitSonrasi(yol);   // çevrimdışı kopyada yalnız ilgili yollar tazelenir
    return y.v;
  });
}
function getir(yol) { return cevrimdisi.acik ? kopyadanGetir(yol) : istek("GET", yol); }   // çevrimdışı: ağa gidilmez

/* ── giriş / oturum ──────────────────────────────────────────── */
function oturumKapandi() {
  yoneticiYoklamaDurdur();
  cevrimdisi.nesil++;   // süren eşitleme 401'den sonra kopya yazamaz
  depo("jeton", null); depo("kullanici", null);
  durum.onbellek = {}; durum.etiketler = null;
  durum.form = null; paneliKapat();   // açık panel girişin üstünde kalmasın (kayıp onayı sorulmaz)
  girisGoster(t("Oturumunuz kapandı ya da süresi doldu; yeniden giriş yapın."));
}

function girisGoster(mesaj) {
  beklemeDurdur();
  document.getElementById("giris-formu").hidden = false;
  document.getElementById("giris-bekleme").hidden = true;
  document.getElementById("giris-cevrimdisi").hidden = true;
  document.body.classList.add("girissiz");
  var kutu = document.getElementById("giris");
  kutu.hidden = false;
  document.getElementById("giris-mesaj").textContent = mesaj || "";
  document.getElementById("giris-sifre").value = "";
  document.getElementById("giris-ad").focus();
}

function girisYap(e) {
  e.preventDefault();
  var dugme = document.getElementById("giris-dugme");
  var mesaj = document.getElementById("giris-mesaj");
  dugme.disabled = true; mesaj.textContent = t("Giriş yapılıyor…");
  istek("POST", "/api/giris", { ad: document.getElementById("giris-ad").value,
                                sifre: document.getElementById("giris-sifre").value,
                                cihaz: cihazAnahtari(), cihaz_adi: cihazAdiBul(navigator.userAgent) })
    .then(function (g) {
      if (g.durum === "onay_bekliyor") { beklemeBaslat(g); return false; }   // 202: yeni cihaz, Yönetici onayı
      return oturumuKur(g).then(function () { return true; });
    }).then(function (acildi) {
      if (acildi) acilisTamam();
    }, function (h) {
      mesaj.textContent = h.tur === "ag" ? t("Sunucuya ulaşılamıyor. Bilgisayarda tablet sunucusunun açık ve tabletin aynı Wi-Fi ağında olduğunu kontrol edin.")
        : (h.mesaj || t("Giriş yapılamadı."));
      document.getElementById("giris-sifre").value = "";
    }).then(function () { dugme.disabled = false; });
}

// Oturum jetonu + kullanıcı saklanır; kullanıcının kayıtlı dili esas (V-TE-1): farklıysa katalog yeniden yüklenir
function oturumuKur(g) {
  depo("jeton", g.jeton); depo("kullanici", g.kullanici);
  var kopyaHazir = cevrimdisiOturum(g.kullanici);   // yeni DEK; başka kullanıcının kopyası silinir
  return getir("/api/ben").then(function (b) { return b.dil !== DIL ? katalogYukle(b.dil) : undefined; })
    .then(null, function () { /* dil alınamadı: mevcut dille devam */ })
    .then(function () { return kopyaHazir; });
}
function acilisTamam() {
  document.getElementById("giris").hidden = true;
  document.body.classList.remove("girissiz");
  kullaniciGoster(); goster(); yoneticiYoklamaBaslat();
  esitleBaslat();   // çevrimdışı kopya: her başarılı çevrimiçi girişte (cihaz onayıyla gelen dahil)
}

/* ── cihaz eşleme (spec 2026-11-26) ──────────────────────────────
   Cihaz anahtarı: 32 bayt rastgele, base64url; localStorage'da kalır (APK WebView'de kalıcı). Sunucu
   yalnız SHA-256 özetini saklar. Yeni cihazda giriş 202 + kod döner; tablet 3 sn'de bir bekleme
   jetonuyla (X-Bekleme) sorar. Yönetici için bekleyen talep şeridi + onay paneli (30 sn yoklama). */
function base64url(bytes) {
  var s = "";
  for (var i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
var CIHAZ_ANAHTARI = null;   // localStorage kullanılamazsa yalnız bu sayfa ömrü (her açılışta yeni onay)
function cihazAnahtari() {
  try {
    var a = localStorage.getItem("cihaz_anahtari");
    if (a && /^[A-Za-z0-9_-]{16,128}$/.test(a)) return a;
  } catch (e) { /* özel pencere vb. */ }
  if (!CIHAZ_ANAHTARI) {
    var b = new Uint8Array(32);
    crypto.getRandomValues(b);
    CIHAZ_ANAHTARI = base64url(b);
  }
  try { localStorage.setItem("cihaz_anahtari", CIHAZ_ANAHTARI); } catch (e) { /* kaydedilemedi */ }
  return CIHAZ_ANAHTARI;
}
// Masaüstündeki onay ekranında görünen cihaz tanımı (ör. "Android · SM-X200 · Chrome"); özel adlar, çevrilmez
function cihazAdiBul(ua) {
  ua = String(ua || "");
  var sistem = /Android/.test(ua) ? "Android" : /iPad|iPhone/.test(ua) ? "iOS" : /Windows/.test(ua) ? "Windows"
    : /Mac OS X/.test(ua) ? "macOS" : /Linux/.test(ua) ? "Linux" : "";
  var m = /Android [\d.]+; ([^;)]+)/.exec(ua), model = m && m[1].trim() !== "K" ? m[1].trim() : "";
  var tarayici = /Edg\//.test(ua) ? "Edge" : /Firefox\//.test(ua) ? "Firefox" : /; wv\)/.test(ua) ? "WebView"
    : /Chrome\//.test(ua) ? "Chrome" : /Safari\//.test(ua) ? "Safari" : "";
  return [sistem, model, tarayici].filter(Boolean).join(" \u00b7 ") || "?";
}
function kodGoster(k) { return String(k).replace(/^(\d{3})(\d{3})$/, "$1 $2"); }

var bekleme = null;   // { jeton, zamanlayici }: onay bekleyen giriş (jeton yalnız bellekte)
function beklemeBaslat(g) {
  beklemeDurdur();
  bekleme = { jeton: g.bekleme, zamanlayici: null };
  document.getElementById("giris-sifre").value = "";
  document.getElementById("giris-formu").hidden = true;
  document.getElementById("giris-bekleme").hidden = false;
  document.getElementById("bekleme-kod").textContent = kodGoster(g.kod);
  document.getElementById("bekleme-mesaj").textContent = "";
  bekleme.zamanlayici = setTimeout(beklemeYokla, 3000);
}
function beklemeDurdur() {
  if (bekleme && bekleme.zamanlayici) clearTimeout(bekleme.zamanlayici);
  bekleme = null;
}
// D-4 (V-CE-22): Vazgeç sunucudaki talebi de iptal eder (10 dk onaylanabilir kalmasın); yanıt beklenmez
function beklemeVazgec() {
  var b = bekleme;
  if (b) istek("DELETE", "/api/cihaz/bekleme", undefined, { "X-Bekleme": b.jeton }).then(null, function () {});
  girisGoster("");
}
function beklemeYokla() {
  var b = bekleme;
  if (!b) return;
  istek("GET", "/api/cihaz/bekleme", undefined, { "X-Bekleme": b.jeton }).then(function (r) {
    if (bekleme !== b) return;   // bu arada vazgeçildi
    if (r.durum === "onayli") {
      beklemeDurdur();
      return oturumuKur(r).then(acilisTamam);
    }
    if (r.durum === "reddedildi") {
      girisGoster(t("Cihaz onayı reddedildi. Yöneticinize başvurun."));
      return;
    }
    b.zamanlayici = setTimeout(beklemeYokla, 3000);
  }, function (h) {
    if (bekleme !== b) return;
    if (h && h.tur === "ag") {   // bağlantı kısa süre kesildi: beklemeye devam
      document.getElementById("bekleme-mesaj").textContent = t("Sunucuya ulaşılamıyor; yeniden deneniyor…");
      b.zamanlayici = setTimeout(beklemeYokla, 3000);
      return;
    }
    girisGoster((h && h.mesaj) || t("Onay talebinin süresi doldu; yeniden giriş yapın."));
  });
}

// Yönetici: bekleyen cihaz talepleri (sayfa açılışında ve 30 sn'de bir); onay paneli
var yonetici = { zamanlayici: null };
function yoneticiMi() { var k = depo("kullanici"); return !!(k && k.rol === "yonetici"); }
function yoneticiYoklamaBaslat() {
  yoneticiYoklamaDurdur();
  if (!yoneticiMi()) return;
  cihazTalepleriYokla();
  yonetici.zamanlayici = setInterval(cihazTalepleriYokla, 30000);
}
function yoneticiYoklamaDurdur() {
  if (yonetici.zamanlayici) clearInterval(yonetici.zamanlayici);
  yonetici.zamanlayici = null;
  seritGoster(0);
}
function seritGoster(n) {
  var s = document.getElementById("cihaz-serit");
  s.hidden = !n;
  s.textContent = n ? t("{n} cihaz onay bekliyor", { n: n }) : "";
}
function cihazTalepleriYokla() {
  if (!depo("jeton") || !yoneticiMi()) return Promise.resolve(null);
  return getir("/api/cihazlar").then(function (r) {
    seritGoster(r.bekleyenler.length);
    return r.bekleyenler;
  }, function (h) {
    if (h && h.kod === 403) yoneticiYoklamaDurdur();   // rol değişti
    return null;
  });
}
function cihazPaneli() {
  paneliAc(t("Cihaz onayı"), el("div", "yukleniyor", t("Yükleniyor…")));
  cihazTalepleriYokla().then(function (liste) {
    var g = el("div");
    if (liste === null) g.appendChild(el("p", "form-mesaj", t("Cihaz listesi alınamadı.")));
    else if (!liste.length) g.appendChild(el("p", null, t("Onay bekleyen cihaz yok.")));
    else g.appendChild(el("p", "alt-baslik", t("Kod, onay isteyen tablettekiyle aynıysa onaylayın.")));
    (liste || []).forEach(function (talep) {
      var s = el("div", "itp-satir cihaz-talep");
      s.appendChild(el("b", null, (talep.ad_soyad || talep.kullanici) + " (" + talep.rol_adi + ")"));
      s.appendChild(el("div", null, t("Cihaz: {cihaz} · {ip} · {zaman}", { cihaz: talep.ad || "—", ip: talep.ip,
        zaman: new Date(talep.olusturma * 1000).toLocaleString(yerel()) })));
      s.appendChild(el("div", "onay-kodu", kodGoster(talep.kod)));
      if (talep.kendi) {   // V-CE-17: Yönetici kendi yeni cihazını yalnız masaüstünden onaylar (sunucu 403)
        s.appendChild(el("p", "alt-baslik", t("Kendi cihazınız: bu talebi masaüstü programından onaylayın.")));
        g.appendChild(s);
        return;
      }
      var mesaj = el("p", "form-mesaj");
      var islem = el("div", "islem-cubugu");
      var onay = el("button", "birincil", t("Onayla")), ret = el("button", "tehlike", t("Reddet"));
      onay.onclick = function () { cihazKarar(talep, true, [onay, ret], mesaj); };
      ret.onclick = function () { cihazKarar(talep, false, [onay, ret], mesaj); };
      islem.appendChild(onay); islem.appendChild(ret);
      s.appendChild(islem); s.appendChild(mesaj);
      g.appendChild(s);
    });
    paneliAc(t("Cihaz onayı"), g);
  });
}
function cihazKarar(talep, onay, dugmeler, mesaj) {
  dugmeler.forEach(function (d) { d.disabled = true; });
  istek("POST", "/api/cihazlar/" + talep.id + (onay ? "/onayla" : "/reddet"), { kod: talep.kod })
    .then(function () { cihazPaneli(); }, function (h) {
      if (h && h.tur === "oturum") return;
      mesaj.textContent = h && h.tur === "ag" ? t("Sunucuya ulaşılamıyor.") : (h && h.mesaj) || t("İşlem yapılamadı.");
      dugmeler.forEach(function (d) { d.disabled = false; });
    });
}

function formDegisti(girdiler, ilkler) {   // saf: açılışta okunan değerlerden farklı alan var mı
  return Object.keys(girdiler).some(function (a) { return girdiler[a].value !== ilkler[a]; });
}
// Açık formda kaydedilmemiş değişiklik: WPS / PQR formu girdileri açılış değerleriyle karşılaştırır,
// ITP düzenleyicisi kendi degisti() işlevini verir (form durumu + bu oturumda verilen cevaplar; 5d-2).
function formKirli() {
  if (!durum.form) return false;
  return durum.form.degisti ? durum.form.degisti() : formDegisti(durum.form.girdiler, durum.form.ilkler);
}

// Kaydedilmemiş form değişikliği varken kullanıcıyı kaybettirecek eylemler önce sorar (V-TE-22).
// Değişiklik yoksa sormaz; Tamam -> true, İptal -> false.
function kaybiOnayla() {
  if (!formKirli()) return true;
  return window.confirm(t("Kaydedilmemiş değişiklikler kaybolacak. Devam edilsin mi?"));
}
// Sekme kapanırken / sayfa yenilenirken tarayıcının kendi uyarısı (yalnız değişiklik varken).
window.addEventListener("beforeunload", function (e) {
  if (formKirli()) { e.preventDefault(); e.returnValue = ""; }
});

// Dil düğmesi: kullanıcının kendi dili sunucuda değişir (masaüstünde de geçerli), katalog yenilenir.
// Hata olursa mevcut dil kalır (sunucu yazmadıysa hiçbir şey değişmedi; katalog alınamazsa sayfa yenilenir).
// Açık formda kaydedilmemiş değişiklik varsa dil değişmez, uyarı verilir (V-TE-17).
function dilDegistir() {
  if (formKirli()) {   // kaydedilmemiş yazı kaybolmasın
    window.alert(t("Önce değişiklikleri kaydedin ya da vazgeçin."));
    return;
  }
  var dugme = document.getElementById("dil"), yeni = DIL === "tr" ? "en" : "tr";
  dugme.disabled = true;
  istek("PUT", "/api/ben/dil", { dil: yeni }).then(function () {
    // anlık görüntü dile bağlı (durum adları sunucuda çevrilir): dil değişince yeniden eşitlenir
    return getir("/api/katalog").then(function (r) { dilUygula(r.dil, r.katalog); katalogSakla(r.dil, r.katalog); goster(); esitleBaslat(); },
      function () { location.reload(); });   // dil sunucuda değişti ama katalog alınamadı: açılış akışı dili yeniden kurar
  }, function (h) {
    if (h && h.tur === "oturum") return;
    window.alert(h && h.tur === "ag" ? t("Sunucuya ulaşılamıyor.") : (h && h.mesaj) || t("Dil değiştirilemedi."));
  }).then(function () { dugme.disabled = false; },
          function () { dugme.disabled = false; });   // dilUygula/goster hata atsa da düğme açılır
}

// Çıkış: çevrimdışı kopya ÖNCE yerelde silinir, sonra sunucuya bildirilir (yanıt beklenmez: ulaşılamayan
// sunucu çıkışı geciktirmez). Nesil artar: süren eşitleme kopyayı geri yazamaz.
function cikisYap() {
  yoneticiYoklamaDurdur();
  cevrimdisi.nesil++;
  var silinmedi = false;   // silinemezse çıkış yine sürer, kullanıcıya söylenir
  return (cevrimdisiDestekli() ? kopyaSil() : Promise.resolve()).then(null, function () { silinmedi = true; }).then(function () {
    if (cevrimdisi.acik) { location.reload(); return; }   // çevrimdışı: jeton yok, sunucuya gidilmez
    istek("POST", "/api/cikis", {}).then(null, function () {});
    depo("jeton", null); depo("kullanici", null); depo("dek", null);
    durum.onbellek = {}; durum.etiketler = null;
    icerik.replaceChildren();
    girisGoster(t("Çıkış yapıldı.") + (silinmedi ? " " + t("Çevrimdışı kopya silinemedi.") : ""));
  });
}

function kullaniciGoster() {
  var k = depo("kullanici");
  document.getElementById("kullanici").textContent = k ? (k.ad_soyad || k.ad) + " · " + t(k.rol_adi) : "";
}

/* ── hata / bağlantı ─────────────────────────────────────────── */
function hataGoster(h) {
  if (h && h.tur === "oturum") return;   // giriş ekranı zaten açıldı
  icerik.replaceChildren();
  var k = el("div", "hata-kutu");
  var mesaj = {
    ag: [t("Sunucuya ulaşılamıyor"),
      t("Bilgisayarda tablet sunucusunun açık olduğunu ve tabletin aynı Wi-Fi ağında olduğunu kontrol edin.")],
    sunucu: [t("Sunucu hatası"), (h && h.mesaj) || t("Sunucu bir hata döndürdü (kod {kod}).", { kod: h && h.kod })]
  }[h && h.tur] || [t("Beklenmeyen hata"), String(h)];
  k.appendChild(el("h2", null, mesaj[0]));
  k.appendChild(el("p", null, mesaj[1]));
  if (window.Erisim && window.Erisim.ayarlar) {
    var b = el("button", "birincil", t("Bağlantı ayarları"));
    b.onclick = function () { window.Erisim.ayarlar(); };
    k.appendChild(b);
  }
  icerik.appendChild(k);
  document.getElementById("baglanti").textContent = t("Bağlantı yok");
}

/* ── panel ───────────────────────────────────────────────────── */
var perde = document.getElementById("perde");
function paneliAc(baslik, govde) {
  document.getElementById("panel-baslik").textContent = baslik;
  var pg = document.getElementById("panel-govde");
  pg.replaceChildren(); pg.appendChild(govde);
  if (!perde.open) perde.showModal();   // yükleniyor → içerik akışında panel zaten açık olabilir
  durum.form = null;
  document.getElementById("kapat").focus();
}
function perdeTemizle() {   // ITP düzenleyicisi kayıt yaptıysa kapanınca listeyi tazeler (kapaninca); tek seferlik
  var f = durum.form; durum.form = null;
  if (f && f.kapaninca) f.kapaninca();
}
function paneliKapat() {
  if (perde.open) perde.close();
  perdeTemizle();
}
function perdeKapandi() { if (!perde.open) perdeTemizle(); }   // paneliKapat dışı yerel kapanış (ör. ikinci Escape): durumu eşitle
function escTusu(e) {
  if (e.key !== "Escape") return;
  if (perde.open) e.preventDefault();   // yerel kapanışı (close-watcher) engelle; kayıp onayından geçir
  paneliKapatIste();
}
function paneliKapatIste() { if (kaybiOnayla()) paneliKapat(); }   // kullanıcı eylemi: kaydedilmemiş değişiklik sorulur
document.getElementById("kapat").onclick = paneliKapatIste;
perde.addEventListener("cancel", function (e) { e.preventDefault(); });   // Escape: yerel kapanış değil, kayıp onayı
perde.addEventListener("close", perdeKapandi);
perde.addEventListener("click", function (e) { if (e.target === perde) paneliKapatIste(); });
document.addEventListener("keydown", escTusu);

/* ── ana sayfa ───────────────────────────────────────────────── */
function olcu(ad, deger, sinif) {
  var d = el("div", "olcu");
  d.appendChild(el("span", null, ad));
  d.appendChild(el("b", sinif || "", String(deger)));
  return d;
}
function altKart(baslik, buyuk, olculer) {
  var d = el("div");
  d.appendChild(el("h4", null, baslik));
  d.appendChild(el("div", "sayi-buyuk", String(buyuk)));
  olculer.forEach(function (o) { d.appendChild(o); });
  return d;
}
function grupKart(baslik, sol, sag, dugmeler) {
  var k = el("section", "kart");
  k.appendChild(el("h3", null, baslik));
  var ic = el("div", "kart-ic"); ic.appendChild(sol); ic.appendChild(sag); k.appendChild(ic);
  dugmeler.forEach(function (d) {
    var b = el("button", "kart-ac", d[0] + "  →");
    b.onclick = function () { git(d[1]); };
    k.appendChild(b); k.appendChild(document.createTextNode(" "));
  });
  return k;
}

function anaSayfa() {
  return getir("/api/ozet").then(function (o) {
    icerik.replaceChildren();
    var saat = new Date().getHours();
    icerik.appendChild(el("h1", null, saat < 12 ? t("Günaydın") : saat < 18 ? t("İyi günler") : t("İyi akşamlar")));
    var k = o.kaynak, b = o.belge;
    icerik.appendChild(el("p", "alt-baslik", new Date().toLocaleDateString(yerel(),
      { day: "numeric", month: "long", year: "numeric", weekday: "long" }) + "  •  " +
      t("{wps} WPS · {pqr} PQR · {std} standart · {cert} sertifika",
        { wps: k.wps_toplam, pqr: k.pqr_toplam, std: b.std_toplam, cert: b.cert_toplam })));

    icerik.appendChild(el("h2", "bolum", t("Dikkat gerektirenler")));
    var liste = el("div", "dikkat");
    if (!o.dikkat.length) liste.appendChild(el("div", "her-sey-yolunda", t("✓  Bekleyen iş yok, her şey güncel.")));
    o.dikkat.forEach(function (d) {
      var s = el("button", "dikkat-satir " + d.seviye);
      s.appendChild(el("span", "etiket", t(SEVIYE_ADI[d.seviye])));
      s.appendChild(el("span", null, d.metin));   // sunucudan, isteğin dilinde
      s.appendChild(el("span", "ok", "›"));
      s.onclick = function () { git(SEKME_BOLUM[d.sekme]); };
      liste.appendChild(s);
    });
    icerik.appendChild(liste);

    icerik.appendChild(el("h2", "bolum", t("Özet")));
    var gr = el("div", "gruplar");
    gr.appendChild(grupKart(t("Kaynak prosedürleri"),
      altKart("WPS", k.wps_toplam, [olcu(t("Aktif"), k.wps_aktif, "iyi"),
        olcu(t("Revizyon bekliyor"), k.wps_revizyon, k.wps_revizyon ? "dikkatli" : ""),
        olcu(t("İptal"), k.wps_iptal), olcu(t("PQR'si yok"), k.wps_pqrsiz, k.wps_pqrsiz ? "dikkatli" : "")]),
      altKart("PQR", k.pqr_toplam, [olcu(t("Geçti"), k.pqr_gecti, "iyi"),
        olcu(t("Bekliyor"), k.pqr_bekliyor, k.pqr_bekliyor ? "dikkatli" : ""),
        olcu(t("Başarısız"), k.pqr_basarisiz, k.pqr_basarisiz ? "kotu" : ""),
        olcu(t("WPS'e bağlı değil"), k.pqr_wpssiz)]),
      [[t("WPS listesi"), "wps"], [t("PQR listesi"), "pqr"]]));
    var yakin = b.cert_en_yakin ? t("{ad} ({d} gün)", { ad: b.cert_en_yakin[0], d: b.cert_en_yakin[1] }) : "—";
    gr.appendChild(grupKart(t("Belge takibi"),
      altKart(t("Standartlar"), b.std_toplam, [olcu(t("Güncel"), b.std_guncel, "iyi"),
        olcu(t("Güncelleme Var"), b.std_guncelleme, b.std_guncelleme ? "dikkatli" : ""),
        olcu(t("Manuel Kontrol Bekliyor"), b.std_kontrol), olcu(t("Son kontrol"), tarihGoster(b.std_son_kontrol, DIL) || "—")]),
      altKart(t("Sertifikalar"), b.cert_toplam, [olcu(t("Geçerli"), b.cert_gecerli, "iyi"),
        olcu(t("Yakında dolacak"), b.cert_yakinda, b.cert_yakinda ? "dikkatli" : ""),
        olcu(t("Süresi dolmuş"), b.cert_dolmus, b.cert_dolmus ? "kotu" : ""), olcu(t("En yakın"), yakin)]),
      [[t("Standartlar"), "std"], [t("Sertifikalar"), "cert"]]));
    icerik.appendChild(gr);
  });
}

/* ── listeler ────────────────────────────────────────────────── */
function rozet(bolum, k) {
  if (bolum === "wps") return [k.durum ? t(k.durum) : "—", WPS_DURUM[k.durum] || ""];
  if (bolum === "pqr") return [k.test ? t(k.test) : "—", PQR_TEST[k.test] || ""];
  if (bolum === "std") { var s = STD_DURUM[k.status] || STD_DURUM.kontrol; return [t(s[0]), s[1]]; }
  var kalan = kalanGun(k.bitis);
  if (kalan === null) return [t("Tarihsiz"), ""];
  if (kalan < 0) return [t("Süresi dolmuş"), "kotu"];
  if (kalan <= durum.etiketler.uyari_gun) return [t("{d} gün kaldı", { d: kalan }), "dikkatli"];
  return [t("Geçerli"), "iyi"];
}
function ozetMetni(bolum, k) {
  var p = { wps: [k.proses, k.metal, k.dolgu, k.pqr && t("PQR: {d}", { d: k.pqr })],
    pqr: [k.proses, k.metal, k.dolgu, k.lab],
    std: [k.title, k.org, k.myVer && t("Sürüm: {d}", { d: k.myVer })],
    cert: [k.ad, k.org, k.bitis && t("Bitiş: {d}", { d: tarihGoster(k.bitis, DIL) })] }[bolum];
  return p.filter(Boolean).join("  ·  ");
}
// V-TE-2: seçmeli alanlar hem kayıttaki Türkçe değerle hem ekrandaki çeviriyle bulunur
function aramaAlanlari(bolum, k) {
  return [k.no, ozetMetni(bolum, k), k.bitis, k.durum, k.durum && t(k.durum), k.test, k.test && t(k.test),
    k.kapsam, k.folder_no];
}

function listeYukle(bolum) {
  if (durum.onbellek[bolum]) return Promise.resolve(durum.onbellek[bolum]);
  return getir("/api/" + bolum).then(function (r) {
    durum.onbellek[bolum] = r.kayitlar; durum.yetki[bolum] = r.duzenleyebilir;
    return r.kayitlar;
  });
}

function listeSayfasi(bolum) {
  return listeYukle(bolum).then(function (kayitlar) {
    icerik.replaceChildren();
    icerik.appendChild(el("h1", null, t(BOLUM_ADI[bolum])));
    var cubuk = el("div", "arac-cubugu");
    var ara = el("input", "arama"); ara.type = "search";
    ara.placeholder = t("Ara (no, başlık, kuruluş, proses...)"); ara.value = durum.arama[bolum] || "";
    var adet = el("span", "adet");
    cubuk.appendChild(ara); cubuk.appendChild(adet);
    if (durum.yetki[bolum]) {
      var yeni = el("button", "birincil", t("+  Yeni kayıt"));
      yeni.onclick = function () { formAc(bolum, null); };
      cubuk.appendChild(yeni);
    }
    icerik.appendChild(cubuk);
    var liste = el("div", "liste");
    icerik.appendChild(liste);

    function ciz() {
      var q = ara.value; durum.arama[bolum] = q;
      var sonuc = kayitlar.filter(function (k) { return eslesir(q, aramaAlanlari(bolum, k)); });
      adet.textContent = t("{d} / {n} kayıt", { d: sonuc.length, n: kayitlar.length });
      var parca = document.createDocumentFragment();
      sonuc.forEach(function (k) {
        var s = el("button", "kayit");
        s.appendChild(el("span", "no", k.no || "—"));
        s.appendChild(el("span", "ozet", ozetMetni(bolum, k)));
        var r = rozet(bolum, k);
        s.appendChild(el("span", "rozet " + r[1], r[0]));
        s.onclick = function () { detay(bolum, k); };
        parca.appendChild(s);
      });
      liste.replaceChildren(); liste.appendChild(parca);
    }
    var zaman;
    ara.addEventListener("input", function () { clearTimeout(zaman); zaman = setTimeout(ciz, 120); });
    ciz();
  });
}

function degerYaz(dd, v) {
  if (Array.isArray(v)) {
    if (!v.length) { dd.textContent = "—"; return; }
    v.forEach(function (x) {
      dd.appendChild(el("div", null, typeof x === "object" && x !== null
        ? Object.keys(x).filter(function (a) { return x[a] !== "" && x[a] !== null; })
            .map(function (a) { return a + ": " + x[a]; }).join(" · ")
        : String(x)));
    });
  } else if (typeof v === "object" && v !== null) {
    dd.textContent = Object.keys(v).map(function (a) { return a + ": " + v[a]; }).join("\n");
  } else {
    dd.textContent = String(v);
  }
}
// Seçmeli alanın gösterimi: sunucunun (isteğin dilindeki) etiketi; listede yoksa değer aynen
function secmeliGoster(bolum, a, v) {
  var sec = durum.etiketler.secenekler[bolum + "." + a];
  if (!sec || typeof v !== "string") return v;
  var s = sec.filter(function (x) { return x[0] === v; })[0];
  return s ? s[1] : v;
}
function detay(bolum, k) {
  var g = el("div");
  if (durum.yetki[bolum]) {
    var islem = el("div", "islem-cubugu");
    var duz = el("button", "birincil", t("Düzenle"));
    duz.onclick = function () { formAc(bolum, k); };
    var sil = el("button", "tehlike", t("Sil"));
    sil.onclick = function () { kayitSil(bolum, k); };
    islem.appendChild(duz); islem.appendChild(sil);
    g.appendChild(islem);
  }
  var dl = el("dl");
  var etiket = durum.etiketler.detay;
  var r = rozet(bolum, k);
  var ust = el("div", "alan");
  ust.appendChild(el("dt", null, t("Durum"))); var dd0 = el("dd"); dd0.appendChild(el("span", "rozet " + r[1], r[0]));
  ust.appendChild(dd0); dl.appendChild(ust);
  Object.keys(k).forEach(function (a) {
    var v = k[a];
    if (a.charAt(0) === "_" || v === "" || v === null || v === undefined || (Array.isArray(v) && !v.length)) return;
    if (bolum === "std" && a === "status") return;   // durum yukarida rozet olarak var (tek ad)
    var satir = el("div", "alan");
    satir.appendChild(el("dt", null, etiket[a] || a));
    var dd = el("dd"); degerYaz(dd, durum.etiketler.tarih_alanlari.indexOf(a) >= 0 ? tarihGoster(v, DIL) : secmeliGoster(bolum, a, v)); satir.appendChild(dd);
    dl.appendChild(satir);
  });
  g.appendChild(dl);
  paneliAc((k.no || t("Kayıt")) + (k.rev ? "  Rev. " + k.rev : ""), g);
}

/* ── düzenleme formu ─────────────────────────────────────────── */
function formAlanlari(bolum, k) {
  // tablo sütunları (masaüstüyle aynı) + kaydın diğer düz metin alanları; iç içe veri
  // (paso tabloları vb.) formda gösterilmez ama kayıtta korunur
  var alanlar = [];
  durum.etiketler.sutunlar[bolum].forEach(function (s) {
    if (s[1].charAt(0) !== "_" && alanlar.indexOf(s[1]) < 0) alanlar.push(s[1]);
  });
  Object.keys(k || {}).forEach(function (a) {
    var v = k[a];
    if (a.charAt(0) !== "_" && alanlar.indexOf(a) < 0 && (typeof v === "string" || typeof v === "number"))
      alanlar.push(a);
  });
  if (alanlar.indexOf("notlar") < 0) alanlar.push("notlar");
  return alanlar;
}

function formAc(bolum, k, girilen) {   // girilen: 409 sonrası kullanıcının değiştirdiği alanlar
  var form = el("form", "duzen-formu");
  form.noValidate = true;
  var girdiler = {}, ilkler = {};
  formAlanlari(bolum, k).forEach(function (a) {
    var etiket = el("label", "form-alan");
    etiket.appendChild(el("span", null, durum.etiketler.detay[a] || a));
    var sec = durum.etiketler.secenekler[bolum + "." + a];
    var deger = k && k[a] !== undefined && k[a] !== null ? String(k[a]) : "";
    var g;
    if (sec) {
      g = el("select");
      g.appendChild(el("option", null, "—")).value = "";
      sec.forEach(function (s) { var o = el("option", null, s[1]); o.value = s[0]; g.appendChild(o); });
      if (deger && !sec.some(function (s) { return s[0] === deger; })) {
        var o = el("option", null, deger); o.value = deger; g.appendChild(o);   // listede yoksa koru
      }
      g.value = deger;
    } else if (UZUN_ALANLAR.indexOf(a) >= 0) {
      g = el("textarea"); g.rows = 3; g.value = deger;
    } else {
      g = el("input");
      g.type = durum.etiketler.tarih_alanlari.indexOf(a) >= 0 && (!deger || /^\d{4}-\d{2}-\d{2}$/.test(deger)) ? "date" : "text";
      g.value = deger;
    }
    if (a === "no") g.required = true;
    etiket.appendChild(g); form.appendChild(etiket);
    girdiler[a] = g;
    // fark tarayıcının gösterdiği değere göre (textarea \r\n → \n vb.): aksi halde dokunulmamış
    // alan "değişti" sayılıp öbür cihazın değişikliğini ezerdi
    ilkler[a] = g.value;
    if (girilen && girilen[a] !== undefined) {
      if (sec && !Array.prototype.some.call(g.options, function (o) { return o.value === girilen[a]; })) {
        var eklenen = el("option", null, girilen[a]); eklenen.value = girilen[a]; g.appendChild(eklenen);
      }
      g.value = girilen[a];
    }
  });
  var mesaj = el("p", "form-mesaj");
  form.appendChild(mesaj);
  var kaydet = el("button", "birincil", k ? t("Kaydet") : t("Ekle"));
  kaydet.type = "submit";
  form.appendChild(kaydet);
  form.onsubmit = function (e) {
    e.preventDefault();
    var veri = {};
    Object.keys(k || {}).forEach(function (a) { if (a.charAt(0) !== "_") veri[a] = k[a]; });   // iç içe alanlar korunur
    Object.keys(girdiler).forEach(function (a) { veri[a] = girdiler[a].value.trim(); });
    if (!veri.no) { mesaj.textContent = t("No alanı boş olamaz."); girdiler.no.focus(); return; }
    kaydet.disabled = true; mesaj.textContent = t("Kaydediliyor…");
    var p = k ? istek("PUT", "/api/" + bolum + "/" + k._id, { veri: veri, surum: k._surum })
              : istek("POST", "/api/" + bolum, { veri: veri });
    p.then(function () {
      paneliKapat(); durum.onbellek[bolum] = null; goster();
    }, function (h) {
      kaydet.disabled = false;
      if (h.tur === "oturum") return;
      if (h.kod === 409 && k) {
        // Eski sürümle yazılmaz: güncel kayıt yüklenir, yalnız kullanıcının değiştirdiği alanlar
        // forma taşınır (öbür cihazın değişikliği ezilmez, yazılanlar kaybolmaz; BULGU-13)
        var girilen = {};
        Object.keys(girdiler).forEach(function (a) {
          if (girdiler[a].value !== ilkler[a]) girilen[a] = girdiler[a].value;
        });
        durum.onbellek[bolum] = null;
        listeYukle(bolum).then(function (liste) {
          var guncel = liste.filter(function (x) { return x._id === k._id; })[0];
          goster();
          if (!guncel) {
            paneliKapat();
            window.alert(t("Kayıt başka cihazda silinmiş; değişiklikleriniz kaydedilmedi."));
            return;
          }
          formAc(bolum, guncel, girilen);
          window.alert((h.mesaj || t("Kayıt başka cihazda değiştirildi.")) + " " +
            t("Güncel kayıt yüklendi; değiştirdiğiniz alanlar korundu. Kontrol edip yeniden kaydedin."));
        }, function () {
          mesaj.textContent = t("Güncel kayıt alınamadı; bağlantıyı kontrol edip yeniden deneyin.");
        });
        return;
      }
      mesaj.textContent = h.tur === "ag" ? t("Sunucuya ulaşılamıyor; değişiklik kaydedilmedi.") : (h.mesaj || t("Kaydedilemedi."));
    });
  };
  paneliAc(k ? t("{no} — düzenle", { no: k.no }) : t("{ad} — yeni kayıt", { ad: t(BOLUM_ADI[bolum]) }), form);
  durum.form = { girdiler: girdiler, ilkler: ilkler };   // dil düğmesi kaydedilmemiş değişikliği buradan görür
  var ilk = girdiler.no; if (ilk) ilk.focus();
}

function kayitSil(bolum, k) {
  if (!window.confirm(k.no ? t("{no} silinsin mi? Bu işlem geri alınamaz (değişiklik kaydında kalır).", { no: k.no })
                           : t("Bu kayıt silinsin mi? Bu işlem geri alınamaz (değişiklik kaydında kalır)."))) return;
  istek("DELETE", "/api/" + bolum + "/" + k._id + "?surum=" + k._surum).then(function () {
    paneliKapat(); durum.onbellek[bolum] = null; goster();
  }, function (h) {
    if (h.tur === "oturum") return;
    window.alert(h.mesaj || t("Silinemedi."));
    durum.onbellek[bolum] = null; goster();
  });
}

/* ── ITP / Kalite Planı: salt okunur (Plan 5d-1) ─────────────── */
var ITP_DURUM = { taslak: "dikkatli", onayli: "iyi", revize: "", bozuk: "kotu" };
var ITP_BASLIK = [[N_("Müşteri"), "musteri"], [N_("Proje"), "proje"], [N_("Sipariş No"), "siparis_no"], [N_("Tarih"), "tarih"],
  ["IDC", "idc"], [N_("Hazırlayan"), "hazirlayan"], [N_("İnceleyen"), "inceleyen"], [N_("Onaylayan"), "onaylayan"]];

// V-M-14: müşterinin GÜNCEL kart adı; belgedeki ad farklıysa yanında not (belge değişmez)
function itpMusteri(k) {
  return k.musteri ? (k.musteri_belgede ? t("{ad} (belgede: {belge})", { ad: k.musteri, belge: k.musteri_belgede }) : k.musteri) : "";
}

function itpOzetMetni(k) {
  return [k.format, itpMusteri(k), k.proje, t("{d} kalem", { d: k.kalem_sayisi })].filter(Boolean).join("  ·  ");
}

function itpSayfasi() {
  return getir("/api/itp").then(function (r) {
    var kayitlar = r.kayitlar;
    icerik.replaceChildren();
    icerik.appendChild(el("h1", null, t(BOLUM_ADI.itp)));
    var cubuk = el("div", "arac-cubugu");
    var ara = el("input", "arama"); ara.type = "search";
    ara.placeholder = t("Ara (doküman no, müşteri, proje, sipariş no...)"); ara.value = durum.arama.itp || "";
    var adet = el("span", "adet");
    cubuk.appendChild(ara); cubuk.appendChild(adet);
    if (r.indirebilir) {   // Düzenleyici+ (5d-2); sunucu yine denetler
      var yeni = el("button", "birincil", t("+ Yeni ITP / KP"));
      yeni.onclick = function () { itpDuzenle(null); };
      cubuk.appendChild(yeni);
    }
    icerik.appendChild(cubuk);
    var liste = el("div", "liste");
    icerik.appendChild(liste);

    function ciz() {
      var q = ara.value; durum.arama.itp = q;
      var sonuc = kayitlar.filter(function (k) {
        return eslesir(q, [k.no, k.rev, k.musteri, k.musteri_belgede || "", k.proje, k.siparis_no]);
      });
      adet.textContent = t("{d} / {n} kayıt", { d: sonuc.length, n: kayitlar.length });
      var parca = document.createDocumentFragment();
      sonuc.forEach(function (k) {
        var s = el("button", "kayit");
        s.appendChild(el("span", "no", (k.no || "—") + "  Rev. " + k.rev));
        s.appendChild(el("span", "ozet", itpOzetMetni(k)));
        s.appendChild(el("span", "rozet " + (ITP_DURUM[k.durum] || ""), k.durum_metni));
        s.onclick = function () { itpDetay(k); };
        parca.appendChild(s);
      });
      liste.replaceChildren(); liste.appendChild(parca);
    }
    var zaman;
    ara.addEventListener("input", function () { clearTimeout(zaman); zaman = setTimeout(ciz, 120); });
    ciz();
  });
}

function itpAlan(dl, ad, deger) {
  if (deger === "" || deger === null || deger === undefined) return;
  var satir = el("div", "alan");
  satir.appendChild(el("dt", null, ad));
  satir.appendChild(el("dd", null, String(deger)));
  dl.appendChild(satir);
}

function itpTablo(basliklar, satirlar) {
  var sar = el("div", "itp-tablo-sar"), tablo = el("table", "itp-tablo");
  var ust = el("tr");
  basliklar.forEach(function (b) { ust.appendChild(el("th", null, b)); });
  tablo.appendChild(ust);
  satirlar.forEach(function (s) {
    var tr = el("tr");
    s.forEach(function (h) { tr.appendChild(el("td", null, h === null || h === undefined ? "" : String(h))); });
    tablo.appendChild(tr);
  });
  sar.appendChild(tablo);
  return sar;
}

function itpSatir(s, duzelt) {
  var kart = el("div", "itp-satir" + (s.uygulanmaz ? " soluk" : ""));
  var ust = el("div", "itp-satir-ust");
  if (s.isaret) ust.appendChild(el("span", "itp-isaret", s.isaret));
  if (s.no) ust.appendChild(el("span", "itp-no", s.no));
  ust.appendChild(el("span", "itp-ad", s.karakteristik || s.aktivite || "—"));
  kart.appendChild(ust);
  if (s.aktivite && s.karakteristik) kart.appendChild(el("div", "itp-aktivite", s.aktivite));
  if (s.uygulanmaz) kart.appendChild(el("div", "itp-uygulanmaz", t("Uygulanmaz: {d}", { d: s.uygulanmaz })));
  s.kabul.forEach(function (p) {
    if (p.tur === "tablo") kart.appendChild(itpTablo(p.basliklar, p.satirlar));
    else kart.appendChild(el("p", p.tur === "elle" ? "itp-elle" : "itp-metin",
      p.tur === "elle" ? t("ELLE GİRİLECEK: {d}", { d: p.metin }) : p.metin));
  });
  var kunye = [[t("Frekans"), s.frekans], [t("Sorumlu"), s.sorumlu], [t("Kayıt"), s.kayit], [t("Referans"), s.spec],
    [t("Firma denetimi"), s.denetim[0]], [t("3rd Party"), s.denetim[1]], [t("Müşteri denetimi"), s.denetim[2]]]
    .filter(function (x) { return x[1]; })
    .map(function (x) { return x[0] + ": " + x[1]; }).join("  ·  ");
  if (kunye) kart.appendChild(el("div", "itp-kunye", kunye));
  s.izler.forEach(function (iz) { kart.appendChild(el("div", "itp-iz", iz)); });
  if (duzelt && s.duzeltme) {   // V-ON-13: yalnız düzenleyicinin önizlemesinde, uygulanır satırda
    var kutu = el("div");
    var b = el("button", null, t("Hücreyi düzelt")); b.type = "button";
    kart.duzeltAc = function () { duzelt(kutu, s); };   // sayfa önizlemesinde satıra dokununca da (2026-12-15)
    b.onclick = kart.duzeltAc;
    var c = el("div", "islem-cubugu"); c.appendChild(b);
    kart.appendChild(c); kart.appendChild(kutu);
  }
  return kart;
}

// V-ON-13: masaüstü «Hücreyi düzelt» penceresinin tablet karşılığı (kart içi form). s: önizleme satırı
// (s.duzeltme[sütun] = { ilk, mevcut }; mevcut null = düzeltme yok, "" = «Denetim yok»); o: önizleme
// (düzeltme sütunları, denetim kodu ipucu). gonder(sütun, metin | null (kaldır), yok, mesaj) söz döner:
// true = uygulandı. Kural ve doğrulama sunucuda (masaüstüyle ortak: siparis_secim.duzeltme_sonucu).
function itpDuzeltFormu(kutu, s, o, gonder) {
  kutu.replaceChildren();
  var k = el("div", "kart itp-islem");
  k.appendChild(el("h3", null, t("Hücreyi düzelt")));
  var ls = el("label", "form-alan");
  var sec = el("select");
  o.duzeltme_sutunlari.forEach(function (c) { var x = el("option", null, c[1]); x.value = c[0]; sec.appendChild(x); });
  sec.value = o.duzeltme_sutunlari[0][0];
  ls.appendChild(sec); k.appendChild(ls);
  var lm = el("label", "form-alan");
  lm.appendChild(el("span", null, t("Metin")));
  var alan = el("textarea"); alan.rows = 3;
  lm.appendChild(alan); k.appendChild(lm);
  var yokSatir = el("label", "secim-satir");
  var yok = el("input"); yok.type = "checkbox";
  yokSatir.appendChild(yok); yokSatir.appendChild(el("span", null, t("Denetim yok (varsayılanı uygulama)")));
  k.appendChild(yokSatir);
  var ipucu = el("p", "itp-soru-ek", o.kod_ipucu || "");
  k.appendChild(ipucu);
  var m = el("p", "form-mesaj");
  var bt = el("button", "birincil", t("Uygula")); bt.type = "button";
  var bk = el("button", null, t("Düzeltmeyi kaldır")); bk.type = "button";
  var bv = el("button", null, t("Vazgeç")); bv.type = "button";
  function sutunDegisti() {
    var d = s.duzeltme[sec.value], denetim = o.denetim_sutunlari.indexOf(sec.value) >= 0;
    alan.value = d.mevcut !== null ? d.mevcut : d.ilk;
    yok.checked = denetim && d.mevcut === "";
    yokSatir.hidden = !denetim; ipucu.hidden = !denetim;
    alan.disabled = yok.checked; bk.hidden = d.mevcut === null; m.textContent = "";
  }
  function calistir(metin, yokMu) {
    bt.disabled = true; bk.disabled = true;
    m.className = "form-mesaj"; m.textContent = t("İşleniyor…");
    gonder(sec.value, metin, yokMu, m).then(function (oldu) {
      bt.disabled = false; bk.disabled = false;
      if (oldu) kutu.replaceChildren();
      else if (m.textContent === t("İşleniyor…")) m.textContent = "";
    });
  }
  sec.onchange = sutunDegisti;
  yok.onchange = function () { alan.disabled = yok.checked; };
  bt.onclick = function () { calistir(alan.value, !yokSatir.hidden && yok.checked); };
  bk.onclick = function () { calistir(null, false); };
  bv.onclick = function () { kutu.replaceChildren(); };
  var cb = el("div", "islem-cubugu"); cb.appendChild(bt); cb.appendChild(bk); cb.appendChild(bv);
  k.appendChild(m); k.appendChild(cb);
  kutu.appendChild(k);
  sutunDegisti();
  if (k.scrollIntoView) k.scrollIntoView({ block: "nearest" });
}

// döner: { "bölüm,satır": «Hücreyi düzelt» formunu açan işlev } (sayfa önizlemesi satır dokunuşu için)
function itpOnizleme(g, d, duzelt) {
  var ac = {};
  g.appendChild(el("h3", "itp-bolum", t("Önizleme")));
  if (!d.onizleme) {
    var hata = el("div", "hata-kutu");
    hata.appendChild(el("h2", null, t("Önizleme oluşturulamadı")));
    hata.appendChild(el("p", null, d.onizleme_hatasi || t("Bilinmeyen neden.")));
    g.appendChild(hata);
    return ac;
  }
  var o = d.onizleme;
  if (o.notlar.length) {
    var notlar = el("div", "itp-notlar");
    notlar.appendChild(el("b", null, t("Notlar ({d})", { d: o.notlar.length })));
    o.notlar.forEach(function (n) { notlar.appendChild(el("div", null, n.tur_adi + ": " + n.metin)); });
    g.appendChild(notlar);
  }
  if (o.elle.length) g.appendChild(el("div", "itp-elle", t("ELLE GİRİLECEK alanlar: {d}", { d: o.elle.join("; ") })));
  o.bolumler.forEach(function (b, bi) {
    g.appendChild(el("h3", "itp-bolum", b.no + ") " + b.baslik));
    b.satirlar.forEach(function (s, si) {
      var kart = itpSatir(s, duzelt && function (kutu, x) { duzelt(kutu, x, [bi, si], o); });
      if (kart.duzeltAc) ac[bi + "," + si] = kart.duzeltAc;
      g.appendChild(kart);
    });
  });
  return ac;
}

/* ── ITP sayfa önizlemesi (kod partisi I: V-5d2-7 = V-ON-14, V-ON-10, V-ON-2) ──────────
   Sunucunun Excel çalışma kitabından okuduğu hücre modeli (app/itp/onizleme.py) beyaz sayfa olarak
   çizilir: birleşim (rowSpan / colSpan), kalın, dolgu, hizalama, sütun genişliği; logo resmi (V-ON-2 b).
   Görünüm yaklaşık (satır yüksekliği, yazı boyutu, baskı ayarı yok). Veri DOM'a yalnız textContent
   ile; dolgu yalnız 6 haneli onaltılık, logo yalnız data:image URL olarak yazılır. */
var ITP_LOGO_URL = /^data:image\/(png|jpeg|gif|bmp);base64,[A-Za-z0-9+\/=]+$/;
// dokun(bölüm, satır): verilirse aktivite satırına dokununca çağrılır (sayfa.hedefler; 2026-12-15:
// önizlemeye dokununca «Hücreyi düzelt» açılır). Verilmezse (detay ekranı) satırlar tıklanmaz.
function itpSayfaCiz(sayfa, dokun) {
  var sar = el("div", "itp-sayfa");
  var tablo = el("table", "itp-sayfa-tablo");
  var cg = el("colgroup"), toplam = 0;
  sayfa.genislikler.forEach(function (gen) {
    var c = el("col"); c.style.width = gen + "px"; cg.appendChild(c); toplam += gen;
  });
  tablo.style.width = toplam + "px";
  tablo.appendChild(cg);
  var govde = el("tbody"), lg = sayfa.logo, hedef = {};
  if (dokun) (sayfa.hedefler || []).forEach(function (h) { for (var r = h[0]; r <= h[1]; r++) hedef[r] = h; });
  sayfa.satirlar.forEach(function (satir, i) {
    var tr = el("tr"), h = hedef[i + 1];
    if (h) { tr.className = "itp-hedef"; tr.onclick = function () { dokun(h[2], h[3]); }; }
    satir.forEach(function (h) {
      var td = el("td", null, h.m || "");
      if (h.a > 1) td.rowSpan = h.a;
      if (h.s > 1) td.colSpan = h.s;
      if (h.k) td.style.fontWeight = "700";
      if (typeof h.d === "string" && /^[0-9A-Fa-f]{6}$/.test(h.d)) td.style.backgroundColor = "#" + h.d;
      if (h.h === "center" || h.h === "right") td.style.textAlign = h.h;
      if (lg && lg.r === i + 1 && lg.c === h.c && ITP_LOGO_URL.test(lg.src)) {   // logo hücresi Excel'de boş
        var img = el("img", "itp-logo"); img.src = lg.src; img.width = lg.g; img.height = lg.y; img.alt = "";
        td.replaceChildren(img);
      }
      tr.appendChild(td);
    });
    govde.appendChild(tr);
  });
  tablo.appendChild(govde);
  sar.appendChild(tablo);
  return sar;
}
// d.sayfalar yoksa hata kutusu (sessiz boş yok); döner: çizildi mi (değilse çağıran kart önizlemesini gösterir)
function itpSayfalar(g, d, dokun) {
  if (!d.sayfalar) {
    var hata = el("div", "hata-kutu");
    hata.appendChild(el("h2", null, t("Sayfa önizlemesi oluşturulamadı")));
    hata.appendChild(el("p", null, d.sayfa_hatasi || t("Bilinmeyen neden.")));
    g.appendChild(hata);
    return false;
  }
  d.sayfalar.forEach(function (s) {
    if (d.sayfalar.length > 1) g.appendChild(el("h4", "itp-sayfa-ad", s.ad));
    g.appendChild(itpSayfaCiz(s, dokun));
  });
  return true;
}
// V-ON-10: dikey konumdaki Form / Önizleme seçimi cihazda hatırlanır (erişilemezse Form)
function itpGorunumOku() {
  try { return window.localStorage.getItem("itp_gorunum") === "onizleme" ? "onizleme" : "form"; } catch (x) { return "form"; }
}
function itpGorunumYaz(v) {
  try { window.localStorage.setItem("itp_gorunum", v); } catch (x) { /* özel pencere vb.: hatırlanmaz */ }
}

function itpExcelIndir(k, dugme, mesaj) {
  if (window.Erisim) {   // APK: dosya indirme köprüsü henüz yok (V-5d1-6)
    mesaj.textContent = t("Excel indirme uygulama içinde henüz yok. Tabletin tarayıcısında https://{host} adresini açıp oradan indirin.",
      { host: location.host });
    return;
  }
  dugme.disabled = true; mesaj.textContent = t("Excel hazırlanıyor…");
  fetch("/api/itp/" + k._id + "/excel", { headers: { "Authorization": "Bearer " + depo("jeton"), "X-Dil": DIL }, cache: "no-store" })
    .then(function (r) {
      if (r.status === 401) { oturumKapandi(); throw { tur: "oturum" }; }
      if (!r.ok) return r.json().then(function (v) { throw { mesaj: v.hata }; }, function () { throw {}; });
      var ad = (/filename=\x22([^\x22]+)\x22/.exec(r.headers.get("Content-Disposition") || "") || [])[1] || "ITP.xlsx";
      return r.blob().then(function (b) {
        var adres = URL.createObjectURL(b);
        var a = el("a"); a.href = adres; a.download = ad;
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(function () { URL.revokeObjectURL(adres); }, 10000);
        mesaj.textContent = t("İndirildi: {ad}", { ad: ad });
      });
    }, function () { throw { mesaj: t("Sunucuya ulaşılamıyor; dosya indirilemedi.") }; })
    .then(null, function (h) { if (h.tur !== "oturum") mesaj.textContent = h.mesaj || t("Excel indirilemedi."); })
    .then(function () { dugme.disabled = false; });
}

/* ── ITP: onay, yeni rev, kopya, silme (Plan 5d-3) ─────────────
   Kurallar sunucuda (rol, kilit, sürüm, revizyon zinciri, numara); burada yalnız düğme görünürlüğü ve
   panel içi formlar (window.prompt değil: APK WebView'de desteği garanti değil). Geri alınamaz adımlar
   window.confirm ile sorulur. Veri DOM'a yalnız textContent ile (el()). */
function isoGAY(iso) {   // tarih seçicinin YYYY-AA-GG değeri -> GG.AA.YYYY ("" = geçersiz)
  var p = String(iso || "").split("-");
  if (p.length !== 3 || p[0].length !== 4 || p[1].length !== 2 || p[2].length !== 2) return "";
  return p[2] + "." + p[1] + "." + p[0];
}
function bugunISO() {
  var d = new Date();
  function p(x) { return (x < 10 ? "0" : "") + x; }
  return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate());
}
function itpIslemHata(h, m, d) {
  if (!h || h.tur === "oturum") return;
  m.className = "form-mesaj";
  if (h.tur === "sunucu" && h.kod === 409 && h.cakisma === "surum") {   // başka cihazda değişti: güncel detay
    window.alert(h.mesaj || t("Kayıt başka cihazda değiştirildi."));
    itpDetay(d);
    return;
  }
  m.textContent = h.tur === "ag" ? t("Sunucuya ulaşılamıyor; işlem yapılmadı.") : (h.mesaj || t("Sunucu hatası."));
}
// Panel içi küçük form: alanlar [[ad, etiket, input türü, değer]]; gonder(değerler, mesaj) söz döner.
function itpIslemFormu(kutu, baslik, alanlar, etiket, gonder) {
  kutu.replaceChildren();
  var k = el("div", "kart itp-islem");
  k.appendChild(el("h3", null, baslik));
  var g = {};
  alanlar.forEach(function (a) {
    var l = el("label", "form-alan");
    l.appendChild(el("span", null, a[1]));
    var x = el("input"); x.type = a[2]; x.value = a[3]; g[a[0]] = x;
    l.appendChild(x); k.appendChild(l);
  });
  var m = el("p", "form-mesaj");
  var bt = el("button", "birincil", etiket); bt.type = "button";
  var bv = el("button", null, t("Vazgeç")); bv.type = "button";
  bv.onclick = function () { kutu.replaceChildren(); };
  bt.onclick = function () {
    var v = {};
    Object.keys(g).forEach(function (a) { v[a] = g[a].value; });
    bt.disabled = true; m.className = "form-mesaj"; m.textContent = t("İşleniyor…");
    Promise.resolve().then(function () { return gonder(v, m); })
      .then(function () { bt.disabled = false; }, function () { bt.disabled = false; });
  };
  var c = el("div", "islem-cubugu"); c.appendChild(bt); c.appendChild(bv);
  k.appendChild(m); k.appendChild(c);
  kutu.appendChild(k);
  if (k.scrollIntoView) k.scrollIntoView({ block: "nearest" });
}
// Müşteri onayı: sunucu "aktarımdan sonra değişti" sorusunu dönerse (V-K-4) kullanıcıya sorulur; Evet ->
// aynı istek cevapla yinelenir, Hayır -> null (hiçbir şey yazılmadı).
function itpOnayGonder(d, tarih, not_, cevap) {
  var govde = { surum: d.surum, tarih: tarih, not: not_ };
  if (cevap) govde.cevap = cevap;
  return istek("POST", "/api/itp/" + d._id + "/onay", govde).then(function (r) {
    if (r.durum !== "soru") return r;
    if (!window.confirm(r.soru.metin)) return null;
    return itpOnayGonder(d, tarih, not_, { anahtar: r.soru.anahtar, secim: "evet" });
  });
}
function itpSil(d, m) {   // yalnız taslak (V-5d3-2: kilitli silme PC'de); sürüm JSON gövdede (URL'ye girmez)
  return istek("DELETE", "/api/itp/" + d._id, { surum: d.surum }).then(function () { paneliKapat(); goster(); },
    function (h) { itpIslemHata(h, m, d); });
}
function itpIslemDugmeleri(d, islem, kutu) {   // görünürlük; sunucu rolü ve durumu yine denetler
  function dugme(metin, sinif, fn) {
    var b = el("button", sinif, metin); b.type = "button"; b.onclick = fn; islem.appendChild(b);
  }
  function mesajKutusu() { kutu.replaceChildren(); var m = el("p", "form-mesaj"); kutu.appendChild(m); return m; }
  if (d.durum === "taslak") {
    dugme(t("Müşteri onayı"), "birincil", function () {
      itpIslemFormu(kutu, t("Müşteri onayı"), [["tarih", t("Onay tarihi"), "date", bugunISO()],
        ["not", t("Not (yazı no vb., isteğe bağlı):"), "text", ""]], t("Onayla"), function (v, m) {
        var tarih = isoGAY(v.tarih);
        if (!tarih) { m.textContent = t("Onay tarihini seçin."); return; }
        return itpOnayGonder(d, tarih, v.not).then(function (r) {
          if (!r) { m.textContent = t("Onaylanmadı; hiçbir şey değişmedi."); return; }
          goster(); itpDetay(d);   // liste ve detay yenilenir; kilitli kayıt düzenlenmez
        }, function (h) { itpIslemHata(h, m, d); });
      });
    });
  }
  if (d.en_yuksek) {
    dugme(t("Yeni rev"), null, function () {
      function gonder(rev, m) {
        var govde = { surum: d.surum };
        if (rev !== null) govde.rev = rev;
        return istek("POST", "/api/itp/" + d._id + "/yeni-rev", govde)
          .then(function (r) { goster(); itpDuzenle(r.id); }, function (h) { itpIslemHata(h, m, d); });
      }
      if (d.rev_sorulur) {
        itpIslemFormu(kutu, t("Yeni rev"), [["rev", t("Rev '{d}' sayısal değil; yeni rev:", { d: d.rev }), "text", ""]],
          t("Yeni rev"), function (v, m) { return gonder(v.rev, m); });
      } else if (window.confirm(t("{d} Rev.{d2} için yeni rev açılsın mı? Taslaksa bu revizyon kilitlenir (revize).", { d: d.no, d2: d.rev }))) {
        gonder(null, mesajKutusu());
      }
    });
  }
  dugme(t("Kopyala"), null, function () {
    itpIslemFormu(kutu, t("Kopyala"), [["no", t("Yeni doküman no:"), "text", ""]], t("Kopyala"), function (v, m) {
      return istek("POST", "/api/itp/" + d._id + "/kopya", { no: v.no })
        .then(function (r) { goster(); itpDuzenle(r.id); }, function (h) { itpIslemHata(h, m, d); });
    });
  });
  if (d.durum === "taslak") {
    dugme(t("Sil"), "tehlike", function () {
      if (!window.confirm(t("{d} Rev.{d2} taslağı silinsin mi?", { d: d.no, d2: d.rev }) + " " + t("Bu işlem geri alınamaz (değişiklik kaydında kalır)."))) return;
      itpSil(d, mesajKutusu());
    });
  }   // kilitli revizyon tablette silinmez (V-5d3-2: yalnız PC'de, Yönetici + gerekçe; sunucu 403)
}

function itpDetay(k) {
  paneliAc(k.no + "  Rev. " + k.rev, el("div", "yukleniyor", t("Yükleniyor…")));
  getir("/api/itp/" + k._id).then(function (d) {
    var g = el("div", "itp-detay");
    var mesaj = el("p", "form-mesaj");
    var islemKutu = el("div");   // 5d-3 panel içi formlar
    if (d.indirebilir) {
      var islem = el("div", "islem-cubugu");
      var indir = el("button", "birincil", t("Excel indir"));
      if (d.excel) indir.onclick = function () { itpExcelIndir(d, indir, mesaj); };
      else {
        indir.disabled = true;
        mesaj.textContent = t("Bu taslak henüz Excel'e aktarılmamış; tabletten yalnız müşteriye giden son aktarım indirilir.");
      }
      islem.appendChild(indir);
      if (d.durum === "taslak") {   // 5d-2: taslak tablette düzenlenir
        var duz = el("button", "birincil", t("Düzenle"));
        duz.onclick = function () { itpDuzenle(d._id); };
        islem.appendChild(duz);
      }
      itpIslemDugmeleri(d, islem, islemKutu);
      g.appendChild(islem);
    }
    g.appendChild(mesaj);
    g.appendChild(islemKutu);
    var dl = el("dl");
    var ust = el("div", "alan");
    ust.appendChild(el("dt", null, t("Durum")));
    var dd = el("dd"); dd.appendChild(el("span", "rozet " + (ITP_DURUM[d.durum] || ""), d.durum_metni));
    ust.appendChild(dd); dl.appendChild(ust);
    itpAlan(dl, t("Belge"), d.sablon_adi || d.format);
    ITP_BASLIK.forEach(function (a) { itpAlan(dl, t(a[0]), a[1] === "musteri" ? itpMusteri(d) : d.baslik[a[1]]); });
    itpAlan(dl, t("Şartnameler"), d.sartnameler);
    g.appendChild(dl);
    // V-5d2-7 = V-ON-14: en son sürümün sayfası (PDF gibi salt okunur); üretilemezse kart önizlemesi
    g.appendChild(el("h3", "itp-bolum", t("Sayfa önizlemesi")));
    if (!itpSayfalar(g, d)) itpOnizleme(g, d);
    paneliAc(d.no + "  Rev. " + d.rev, g);
  }).then(null, function (h) {   // onFulfilled içindeki DOM hataları da buraya düşer
    if (h && h.tur === "oturum") return;
    var kutu = el("div", "hata-kutu");
    kutu.appendChild(el("h2", null, t("Kayıt açılamadı")));
    kutu.appendChild(el("p", null, h && h.tur === "ag" ? t("Sunucuya ulaşılamıyor.") : (h && h.mesaj) || t("Sunucu hatası.")));
    paneliAc(k.no + "  Rev. " + k.rev, kutu);
  });
}

/* ── ITP / Kalite Planı: düzenleme (Plan 5d-2) ─────────────────
   Kurallar sunucuda (app/itp/duzenleme.py); burada yalnız form, soru paneli ve önizleme. Soru döngüsü
   durumsuzdur: form + o turun siparis_ozel'i her istekte gider, cevap aynı isteğe eklenir. Sayılar
   metin gider; yazıldıkları dil formun sayi_dili alanında (form okuması ?sayi_dili= ile bu dilde ister,
   sunucu bu dille okur: arayüz dili kullanıcının kayıtlı dilinden farklı olabilir). Kayda giden seçmeli
   değerler Türkçe kalır. */
// 2026-12-07 (V-5d2-23): her şartname tek müşteriye aittir; siparişte yalnız seçili müşterininki
// seçilebilir (sunucu ayrıca 400 verir). Müşteri seçilmemişse hiçbiri.
function itpMusteriSartnameleri(sartnameler, musteriId) {
  if (musteriId === null || musteriId === undefined) return [];
  return sartnameler.filter(function (r) { return r.musteri_id === musteriId; });
}
// Seçimde listede olup siparişin müşterisine ait OLMAYAN şartname satırları (listede olmayan id
// "yürürlükte değil" satırıyla gösterilir; sunucu onu da denetler).
function itpYabanciSecim(secim, sartnameler, musteriId) {
  var kendi = itpMusteriSartnameleri(sartnameler, musteriId);
  return sartnameler.filter(function (r) {
    return secim.some(function (x) { return x.id === r.id; }) &&
      !kendi.some(function (k) { return k.id === r.id; });
  });
}
var ITP_FORM_ALANLARI = ["sablon", "baslik", "musteri_id", "belge_adi", "kalemler", "onek_duzelt", "sartnameler",
  "kararlari_temizle", "siparis_ozel", "sayi_dili"];
var ITP_BASLIK_FORM = [[N_("Doküman No"), "dokuman_no"], [N_("Rev"), "rev"], ["IDC", "idc"], [N_("Tarih"), "tarih"],
  [N_("Proje"), "proje"], [N_("Sipariş No"), "siparis_no"], [N_("Hazırlayan"), "hazirlayan"],
  [N_("İnceleyen"), "inceleyen"], [N_("Onaylayan"), "onaylayan"]];
var ITP_SAYI = [["D (mm)", "D", "mm"], ["t (mm)", "t", "mm"], [N_("Boy (m)"), "boy_m", "m"],
  [N_("Miktar (m)"), "miktar_m", "m"]];

function kopya(x) { return structuredClone(x); }
function bugunGAY() {
  var d = new Date();
  function p(x) { return (x < 10 ? "0" : "") + x; }
  return p(d.getDate()) + "." + p(d.getMonth() + 1) + "." + d.getFullYear();
}
function itpBosKalem(s, no) {
  var psl = s.psl[0][0];
  var k = { no: String(no), psl: psl, grade: s.kaliteler[psl][0], D: "", t: "", boy_m: "", miktar_m: "",
    amac: s.amaclar[0][0], dis_kaplama: s.dis_kaplamalar[0][0], ic_kaplama: s.ic_kaplamalar[0][0],
    kaplama_sinifi: null, kaplama_kalinligi: "", dis_kaplama_standardi: null, dn: "", kat_kalinliklari: "" };
  var st = (s.kaplama_standartlari || {})[k.dis_kaplama] || [];   // ilk standart varsayılan
  k.dis_kaplama_standardi = st.length ? st[0] : null;
  return k;
}
// Kod partisi G (V-P7-1, Plan 7 G10): dış kaplama / standart değişince standart (ilki varsayılan),
// sınıf (ilki), DN, kalınlık ve epoksi kat alanları sıfırlanır (masaüstü kalem tablosu gibi)
function itpStandartlar(s, dis) { return (s.kaplama_standartlari || {})[dis] || []; }
function itpSiniflar(s, k) {
  if (!s.standart_siniflari) return s.kaplama_siniflari[k.dis_kaplama] || [];   // eski sunucu
  return s.standart_siniflari[k.dis_kaplama + "|" + k.dis_kaplama_standardi] || [];
}
function itpKaplamaSifirla(s, k, standartKalsin) {
  if (!standartKalsin) {
    var st = itpStandartlar(s, k.dis_kaplama);
    k.dis_kaplama_standardi = st.length ? st[0] : null;
  }
  var sn = itpSiniflar(s, k);
  k.kaplama_sinifi = sn.length ? sn[0] : null;
  k.kaplama_kalinligi = ""; k.dn = ""; k.kat_kalinliklari = "";
}
function itpBosForm(s) {
  var b = {};
  ITP_BASLIK_FORM.forEach(function (a) { b[a[1]] = ""; });
  b.tarih = bugunGAY();
  return { sablon: s.sablonlar[0].id, baslik: b, musteri_id: null, belge_adi: "", kalemler: [itpBosKalem(s, 1)],
    onek_duzelt: false, sartnameler: [], kararlari_temizle: false, siparis_ozel: [], sayi_dili: DIL };
}
function itpFormAyir(v) {   // GET form yanıtından yalnız form alanları
  var f = {};
  ITP_FORM_ALANLARI.forEach(function (a) { f[a] = kopya(v[a]); });
  return f;
}
// Önizleme bu formla mı üretildi: soru turunun kendi yazdığı alanlar (kararlar, önek, temizleme) sayılmaz.
function itpAyniForm(a, b) {
  var x = kopya(a), y = kopya(b);
  ["siparis_ozel", "onek_duzelt", "kararlari_temizle"].forEach(function (k) { delete x[k]; delete y[k]; });
  return JSON.stringify(x) === JSON.stringify(y);
}
// 409 sonrası (V-5d2-4 a): güncel forma kullanıcının DEĞİŞTİRDİĞİ başlık alanları tek tek, müşteri,
// şablon, kalemler ve şartname seçimi bütün olarak taşınır; soru cevapları taşınmaz (güncel kayıttaki geçerli).
function itpTasi(guncel, ilk, benim) {
  var f = kopya(guncel);
  Object.keys(benim.baslik).forEach(function (a) { if (benim.baslik[a] !== ilk.baslik[a]) f.baslik[a] = benim.baslik[a]; });
  ["musteri_id", "belge_adi", "sablon", "kalemler", "sartnameler"].forEach(function (a) {
    if (JSON.stringify(benim[a]) !== JSON.stringify(ilk[a])) f[a] = kopya(benim[a]);
  });
  return f;
}

var URETIM_VARSAYILAN = "API 5L";   // dokuman.URETIM_STANDARTLARI[0]
function itpSecim(etiket, deger, secenekler, degisince) {   // secenekler: [[değer, etiket]]
  var k = el("label", "form-alan");
  k.appendChild(el("span", null, etiket));
  var s = el("select");
  if (deger === "" || deger === null || !secenekler.some(function (x) { return x[0] === deger; })) {
    var bos = el("option", null, deger ? String(deger) : t("— seçin —")); bos.value = deger || ""; s.appendChild(bos);
  }
  secenekler.forEach(function (x) { var o = el("option", null, x[1]); o.value = x[0]; s.appendChild(o); });
  s.value = deger === null ? "" : deger;
  s.onchange = function () { degisince(s.value); };
  k.appendChild(s);
  return k;
}
// sayi === "ondalik": ayar.dil (formun sayı dili; yoksa arayüz dili) ile okunur, altında okunan değer canlı
// görünür ("= 1500 mm"; V-5c4c-5), okunamayan yazım kırmızı uyarı. ayar.birim: metin ya da işlev.
function itpMetin(etiket, deger, degisince, sayi, ayar) {
  var k = el("label", "form-alan");
  k.appendChild(el("span", null, etiket));
  var g = el("input"); g.type = "text"; g.value = deger === null || deger === undefined ? "" : deger;
  if (sayi) g.inputMode = "decimal";
  var hata = null, dil = (ayar && ayar.dil) || DIL;
  function okunan() {
    var m = g.value.trim(), x = m ? sayiOku(m, dil) : null, b = ayar && ayar.birim;
    var gs = x === null ? null : sayiGoster(x, dil);
    b = typeof b === "function" ? b() : (b || "");
    hata.className = m && gs === null ? "form-mesaj" : "form-mesaj okunan";
    hata.textContent = !m ? "" : x === null
      ? t("'{d}' sayı olarak okunamadı: {kural}", { d: m, kural: sayiKurali(dil) })
      : gs === null ? t("Sayı sonsuz, geçersiz ya da çok büyük; yuvarlanamaz ({x}).", { x: m })
      : ("= " + gs + " " + b).trim();
  }
  if (sayi === "ondalik") { hata = el("span", "form-mesaj okunan"); k.okunan = okunan; }
  g.oninput = function () {
    degisince(g.value);
    if (hata) okunan();
  };
  k.appendChild(g);
  if (hata) { k.appendChild(hata); okunan(); }
  return k;
}

// Form sayı alanı: formun sayı diliyle okunur (arayüz dili farklı olabilir; YÜKSEK-2 / DÜŞÜK-3)
function itpSayiAlani(etiket, deger, degisince, birim, f) {
  return itpMetin(etiket, deger, degisince, "ondalik", { dil: f.sayi_dili, birim: birim });
}

function itpDuzenle(kid) {
  paneliAc(kid ? t("ITP / KP düzenle") : t("Yeni ITP / KP"), el("div", "yukleniyor", t("Yükleniyor…")));
  Promise.all([getir("/api/itp/secenekler"), kid ? getir("/api/itp/" + kid + "/form?sayi_dili=" + DIL) : Promise.resolve(null)])
    .then(function (r) { itpEditor(r[0], kid, r[1]); })
    .then(null, function (h) {
      if (h && h.tur === "oturum") return;
      var kutu = el("div", "hata-kutu");
      kutu.appendChild(el("h2", null, t("Kayıt açılamadı")));
      kutu.appendChild(el("p", null, h && h.tur === "ag" ? t("Sunucuya ulaşılamıyor.") : (h && h.mesaj) || t("Sunucu hatası.")));
      paneliAc(t("ITP / KP düzenle"), kutu);
    });
}

function itpEditor(s, kid, v, tasinan) {
  var e = { id: kid, surum: v ? v.surum : null, f: v ? itpFormAyir(v) : itpBosForm(s), oto: v ? v.kalinlik_oto : [],
    cevap: !!(v && v.ad_tazelendi), tur: null, kaydedildi: false, onizlemeVar: false, guncel: false };
  e.ilk = JSON.stringify(e.f);
  if (tasinan) e.f = itpTasi(e.f, JSON.parse(tasinan.ilk), tasinan.f);
  function kirli() { return JSON.stringify(e.f) !== e.ilk || e.cevap; }

  var g = el("div", "itp-duzen");
  g.setAttribute("data-gorunum", itpGorunumOku());   // V-ON-10 (yalnız dikey konumda etkili; CSS)
  var formKutu = el("div");
  var bayat = el("div", "itp-bayat", t("Önizleme güncel değil — «Oluştur»a basın."));
  bayat.hidden = true;
  var soruKutu = el("div");
  var onizleme = el("div");   // satır kartları (V-ON-13 «Hücreyi düzelt»)
  var sayfa = el("div");      // sayfa önizlemesi
  sayfa.appendChild(el("p", "itp-soru-ek", t("Önizleme için «Oluştur»a basın.")));
  var gecis = el("div", "islem-cubugu itp-gorunum-cubugu");
  var bForm = el("button", null, t("Form")), bOniz = el("button", null, t("Önizleme"));
  [bForm, bOniz].forEach(function (b) { b.type = "button"; gecis.appendChild(b); });
  var formPane = el("div", "itp-form-panesi"), sayfaPane = el("div", "itp-sayfa-panesi");
  var panes = el("div", "itp-panes");
  var cubuk = el("div", "islem-cubugu itp-yapiskan");
  var bOlustur = el("button", "birincil", t("Oluştur"));
  var bKaydet = el("button", "birincil", t("Kaydet"));
  // V-5d2-7: müşteriye aktarım yalnız PC'den; tablette aktarım düğmesi yok (sunucu da 403)
  [bOlustur, bKaydet].forEach(function (b) { b.type = "button"; cubuk.appendChild(b); });
  var mesaj = el("p", "form-mesaj");
  // V-ON-10: yatayda iki bölme yan yana, dikeyde geçiş düğmesiyle biri; soru kartı ve çubuk ikisinde de
  formPane.appendChild(formKutu);
  sayfaPane.appendChild(el("h3", "itp-bolum", t("Sayfa önizlemesi")));
  sayfaPane.appendChild(sayfa); sayfaPane.appendChild(onizleme);
  panes.appendChild(formPane); panes.appendChild(sayfaPane);
  g.appendChild(gecis); g.appendChild(soruKutu); g.appendChild(bayat); g.appendChild(panes);
  g.appendChild(cubuk); g.appendChild(mesaj);

  function dugmeler(acik) { [bOlustur, bKaydet].forEach(function (b) { b.disabled = !acik; }); }
  function gorunum(v) {
    g.setAttribute("data-gorunum", v); itpGorunumYaz(v);
    bForm.setAttribute("aria-pressed", String(v === "form")); bOniz.setAttribute("aria-pressed", String(v === "onizleme"));
    // V-ON-11: Önizleme'ye geçince güncel değilse bir kez otomatik Oluştur (yazarken istek yok; soru açıksa yok)
    if (v === "onizleme" && !e.guncel && !e.tur && !bOlustur.disabled) olustur(null);
  }
  bForm.onclick = function () { gorunum("form"); };
  bOniz.onclick = function () { gorunum("onizleme"); };
  function degisti() { bayat.hidden = !e.onizlemeVar; e.guncel = false; }
  function tamam(m) { mesaj.className = "form-mesaj tamam"; mesaj.textContent = m; }   // başarı: yeşil
  function hataYaz(h) {
    mesaj.className = "form-mesaj";
    mesaj.textContent = h && h.tur === "ag" ? t("Sunucuya ulaşılamıyor; değişiklik kaydedilmedi.") : (h && h.mesaj) || t("Sunucu hatası.");
  }

  function formCiz() {
    formKutu.replaceChildren();
    var f = e.f;
    // ── başlık
    formKutu.appendChild(el("h3", "itp-bolum", t("Başlık")));
    var aktif = s.musteriler.filter(function (m) { return m.durum !== "pasif" || m.id === f.musteri_id; });
    if (!s.musteriler.some(function (m) { return m.durum !== "pasif"; })) {
      formKutu.appendChild(el("p", "form-mesaj", t("Aktif müşteri yok. Önce masaüstünden müşteri ekleyin.")));
    }
    formKutu.appendChild(itpSecim(t("Müşteri"), f.musteri_id === null ? "" : String(f.musteri_id),
      aktif.map(function (m) { return [String(m.id), m.durum === "pasif" ? t("{ad} (pasif)", { ad: m.ad }) : m.ad]; }),
      function (deger) {
        var kart = s.musteriler.filter(function (m) { return String(m.id) === deger; })[0];
        f.musteri_id = kart ? kart.id : null;
        f.belge_adi = kart ? kart.ad : "";
        if (kart && kart.varsayilan.length && JSON.stringify(kart.varsayilan.map(function (x) { return x.id; }))
            !== JSON.stringify(f.sartnameler.map(function (x) { return x.id; })) &&
            window.confirm(t("{ad} müşterisinin varsayılan şartnameleri seçilsin mi?", { ad: kart.ad }))) {
          f.sartnameler = kart.varsayilan.map(function (x) {
            var eski = f.sartnameler.filter(function (y) { return y.id === x.id; })[0];
            return { id: x.id, gruplar: eski ? eski.gruplar : [] };
          });
        }
        degisti(); formCiz();
      }));
    formKutu.appendChild(itpMetin(t("Belgede yazacak ad"), f.belge_adi, function (x) { f.belge_adi = x; degisti(); }));
    ITP_BASLIK_FORM.forEach(function (a) {
      formKutu.appendChild(itpMetin(t(a[0]), f.baslik[a[1]], function (x) { f.baslik[a[1]] = x; degisti(); }));
    });
    // ── üretim standardı (2026-12-15; şimdilik tek veri, kayda yazılmaz: dokuman.URETIM_STANDARTLARI)
    formKutu.appendChild(itpSecim(t("Üretim standardı"), URETIM_VARSAYILAN, s.uretim_standartlari, function () {}));
    // ── şablon
    formKutu.appendChild(itpSecim(t("Şablon"), f.sablon, s.sablonlar.map(function (x) { return [x.id, x.ad]; }),
      function (x) { f.sablon = x; degisti(); }));
    // ── kalemler (kalem başına kart; V-5d2-17 a)
    formKutu.appendChild(el("h3", "itp-bolum", t("Kalemler")));
    f.kalemler.forEach(function (k, i) {
      var kart = el("div", "kart itp-kalem");
      var ust = el("div", "itp-kalem-ust");
      ust.appendChild(el("b", null, t("Kalem {no}", { no: k.no })));
      var sil = el("button", "tehlike", t("Sil")); sil.type = "button";
      sil.disabled = f.kalemler.length < 2;
      sil.onclick = function () {
        if (!window.confirm(t("Kalem {no} silinsin mi?", { no: k.no }))) return;
        f.kalemler.splice(i, 1); e.oto.splice(i, 1); degisti(); formCiz();
      };
      ust.appendChild(sil); kart.appendChild(ust);
      var izgara = el("div", "itp-izgara");
      izgara.appendChild(itpMetin(t("Kalem no"), k.no, function (x) { k.no = x; degisti(); }, true));
      izgara.appendChild(itpSecim("PSL", k.psl, s.psl, function (x) {
        k.psl = x;
        if (s.kaliteler[x].indexOf(k.grade) < 0) k.grade = "";   // listede yoksa ilkine düşmez: seçilsin
        degisti(); formCiz();
      }));
      izgara.appendChild(itpSecim(t("Kalite"), k.grade, (s.kaliteler[k.psl] || []).map(function (x) { return [x, x]; }),
        function (x) { k.grade = x; degisti(); }));
      ITP_SAYI.forEach(function (a) {
        izgara.appendChild(itpSayiAlani(t(a[0]), k[a[1]], function (x) { k[a[1]] = x; degisti(); }, a[2], f));
      });
      izgara.appendChild(itpSecim(t("Amaç"), k.amac, s.amaclar, function (x) { k.amac = x; degisti(); }));
      izgara.appendChild(itpSecim(t("Dış kaplama"), k.dis_kaplama, s.dis_kaplamalar, function (x) {
        k.dis_kaplama = x;
        itpKaplamaSifirla(s, k); e.oto[i] = "";
        degisti(); formCiz();
      }));
      var standartlar = itpStandartlar(s, k.dis_kaplama);
      if (standartlar.length) {
        izgara.appendChild(itpSecim(t("Kaplama standardı"), k.dis_kaplama_standardi || "",
          standartlar.map(function (x) { return [x, x]; }), function (x) {
            k.dis_kaplama_standardi = x;
            itpKaplamaSifirla(s, k, true); e.oto[i] = "";
            degisti(); formCiz();
          }));
      }
      var din = k.dis_kaplama_standardi === "DIN 30670-1";
      var siniflar = itpSiniflar(s, k);
      if (siniflar.length) {
        izgara.appendChild(itpSecim(t("Kaplama sınıfı"), k.kaplama_sinifi || "",
          siniflar.map(function (x) { return [x, x]; }), function (x) { k.kaplama_sinifi = x; degisti(); }));
        if (din) {
          izgara.appendChild(itpSayiAlani("DN", k.dn, function (x) { k.dn = x; degisti(); }, "", f));
        }
        var kal = itpSayiAlani(t("Kaplama kalınlığı (mm)"), k.kaplama_kalinligi,
          function (x) { k.kaplama_kalinligi = x; degisti(); }, "mm", f);
        kal.querySelector("input").placeholder = din
          ? (e.oto[i] ? t("boş = standart en düşük (Tablo 3 n): {mm} mm", { mm: e.oto[i] })
            : t("boş = standart en düşük (Tablo 3 n; DN girin)"))
          : (e.oto[i] ? t("boş = standart en düşük (sınıf 1): {mm} mm", { mm: e.oto[i] })
            : t("boş = standart en düşük (sınıf 1)"));
        izgara.appendChild(kal);
      }
      if ((s.epoksi_kaplamalar || []).indexOf(k.dis_kaplama) >= 0) {
        var kat = itpMetin(t("Epoksi kat kalınlıkları (µm)"), k.kat_kalinliklari || "",
          function (x) { k.kat_kalinliklari = x; degisti(); });
        kat.querySelector("input").placeholder = t("boş = standart (ISO 21809-2 Tablo 4); ör. 50 + 300");
        izgara.appendChild(kat);
      }
      var ic = itpSecim(t("İç kaplama"), k.ic_kaplama, s.ic_kaplamalar, function (x) { k.ic_kaplama = x; degisti(); });
      if (s.ic_kaplamalar.length < 2) ic.querySelector("select").disabled = true;
      izgara.appendChild(ic);
      kart.appendChild(izgara);
      formKutu.appendChild(kart);
    });
    var ekle = el("button", "birincil", t("+ Kalem ekle")); ekle.type = "button";
    ekle.onclick = function () {
      var no = f.kalemler.reduce(function (m, k) { var n = parseInt(k.no, 10); return n > m ? n : m; }, 0) + 1;
      f.kalemler.push(itpBosKalem(s, no)); e.oto.push(""); degisti(); formCiz();
    };
    formKutu.appendChild(ekle);
    // ── şartnameler (yalnız yürürlükteki revizyonlar; aynı ailenin iki revizyonu sunucuda reddedilir)
    formKutu.appendChild(el("h3", "itp-bolum", t("Şartnameler")));
    var kendi = itpMusteriSartnameleri(s.sartnameler, f.musteri_id);
    var yabanci = itpYabanciSecim(f.sartnameler, s.sartnameler, f.musteri_id);
    if (yabanci.length) {
      formKutu.appendChild(el("p", "form-mesaj", t("Bu siparişin müşterisine ait olmayan şartname seçili: {liste}. Seçimden çıkarın; kayıt bu haliyle kaydedilemez.",
        { liste: yabanci.map(function (r) { return r.etiket; }).join("; ") })));
    }
    if (f.musteri_id === null) formKutu.appendChild(el("p", null, t("Önce müşteriyi seçin: siparişte yalnız müşterinin şartnameleri seçilebilir.")));
    else if (!kendi.length) formKutu.appendChild(el("p", null, t("Bu müşterinin yürürlükte şartnamesi yok.")));
    yabanci.forEach(function (r) {   // başka müşterinin / müşterisiz: işaretli, yalnız kaldırılabilir
      var satir = el("label", "secim-satir");
      var kutu = el("input"); kutu.type = "checkbox"; kutu.checked = true;
      kutu.onchange = function () { f.sartnameler = f.sartnameler.filter(function (y) { return y.id !== r.id; }); degisti(); formCiz(); };
      satir.appendChild(kutu);
      satir.appendChild(el("span", null, t("⚠ {ad} (bu siparişin müşterisine ait değil; kaldırın)", { ad: r.etiket })));
      formKutu.appendChild(satir);
    });
    kendi.forEach(function (r) {
      var secili = f.sartnameler.filter(function (x) { return x.id === r.id; })[0];
      var satir = el("label", "secim-satir");
      var kutu = el("input"); kutu.type = "checkbox"; kutu.checked = !!secili;
      kutu.onchange = function () {
        if (kutu.checked) f.sartnameler.push({ id: r.id, gruplar: [] });
        else f.sartnameler = f.sartnameler.filter(function (x) { return x.id !== r.id; });
        degisti(); formCiz();
      };
      satir.appendChild(kutu);
      satir.appendChild(el("span", null, r.etiket + (r.yeni_rev ? "  " + t("⚠ daha yeni: {rev}", { rev: r.yeni_rev }) : "")));
      formKutu.appendChild(satir);
      if (secili) {
        r.gruplar.forEach(function (gr) {
          var gs = el("label", "secim-satir alt");
          var gk = el("input"); gk.type = "checkbox"; gk.checked = secili.gruplar.indexOf(gr[0]) >= 0;
          gk.onchange = function () {
            secili.gruplar = gk.checked ? secili.gruplar.concat([gr[0]])
              : secili.gruplar.filter(function (x) { return x !== gr[0]; });
            degisti();
          };
          gs.appendChild(gk); gs.appendChild(el("span", null, gr[1]));
          formKutu.appendChild(gs);
        });
      }
    });
    f.sartnameler.forEach(function (x) {   // seçili ama artık yürürlükte değil: görünür kalır, kaldırılabilir
      if (s.sartnameler.some(function (r) { return r.id === x.id; })) return;
      var satir = el("label", "secim-satir");
      var kutu = el("input"); kutu.type = "checkbox"; kutu.checked = true;
      kutu.onchange = function () { f.sartnameler = f.sartnameler.filter(function (y) { return y.id !== x.id; }); degisti(); formCiz(); };
      satir.appendChild(kutu); satir.appendChild(el("span", null, t("Şartname kaydı {id} (yürürlükte değil)", { id: x.id })));
      formKutu.appendChild(satir);
    });
    var tem = el("label", "secim-satir");
    var tk = el("input"); tk.type = "checkbox"; tk.checked = !!f.kararlari_temizle;
    tk.onchange = function () { f.kararlari_temizle = tk.checked; degisti(); };
    tem.appendChild(tk);
    tem.appendChild(el("span", null, t("Sipariş kararlarını (çakışma ve mandrel cevaplarını) temizle")));
    formKutu.appendChild(tem);
  }

  function soruGoster(q) {
    soruKutu.replaceChildren();
    var k = el("div", "kart itp-soru");
    k.appendChild(el("h3", null, q.baslik));
    k.appendChild(el("p", "itp-soru-metin", q.metin));
    if (q.ek) k.appendChild(el("p", "itp-soru-ek", q.ek));
    var secili = q.varsayilan;
    var ser = q.serbest, girdi = null, alanlar = {}, birim = null, okunanlar = [];
    q.secenekler.forEach(function (o) {
      var satir = el("label", "secim-satir");
      var r = el("input"); r.type = "radio"; r.name = "itp-soru"; r.value = o.id; r.checked = o.id === secili;
      r.onchange = function () { secili = o.id; serbestDurum(); };
      satir.appendChild(r); satir.appendChild(el("span", null, o.etiket));
      k.appendChild(satir);
    });
    if (ser) {
      var sk = el("div", "form-alan");
      if (ser.tur === "sayi_birim") {
        ser.alanlar.forEach(function (a) {
          var x = itpSayiAlani(ser.alan_adlari[a] || a, "", function () {},
            function () { return birim ? birim.value : ""; }, e.f);
          alanlar[a] = x.querySelector("input"); okunanlar.push(x.okunan); sk.appendChild(x);
        });
        var bs = itpSecim(t("Birim"), ser.birimler[0], ser.birimler.map(function (b) { return [b, b]; }),
          function () { okunanlar.forEach(function (f) { f(); }); });
        birim = bs.querySelector("select"); sk.appendChild(bs);
      } else {
        sk.appendChild(el("span", null, ser.etiket || ""));
        girdi = el(ser.tur === "metin" ? "textarea" : "input");
        if (ser.tur === "metin") { girdi.rows = 3; girdi.value = ser.varsayilan || ""; }
        else { girdi.type = "number"; girdi.min = ser.en_az; girdi.max = ser.en_cok; girdi.step = 1; }
        sk.appendChild(girdi);
        if (ser.tur === "metin" && q.belge_dili && q.belge_dili !== DIL) {
          sk.appendChild(el("span", "itp-soru-ek", t("Bu dokümanın dili: {dil} — cevabı bu dilde yazın.",
            { dil: q.belge_dili === "en" ? t("İngilizce") : t("Türkçe") })));
        }
      }
      k.appendChild(sk);
    }
    function serbestDurum() {
      var acik = !ser || !ser.secenek || secili === ser.secenek;
      if (girdi) girdi.disabled = !acik;
      Object.keys(alanlar).forEach(function (a) { alanlar[a].disabled = !acik; });
      if (birim) birim.disabled = !acik;
    }
    serbestDurum();
    var sm = el("p", "form-mesaj");
    var bc = el("button", "birincil", t("Cevapla")); bc.type = "button";
    var bv = el("button", "tehlike", t("Vazgeç")); bv.type = "button";
    bc.onclick = function () {
      var c = { anahtar: q.anahtar, secim: secili || null };
      if (ser && (!ser.secenek || secili === ser.secenek)) {
        if (ser.tur === "metin") c.serbest = girdi.value;
        else if (ser.tur === "tam_sayi") {
          if (!/^\d+$/.test(girdi.value.trim())) { sm.textContent = t("Tam sayı girin."); return; }
          c.serbest = parseInt(girdi.value, 10);
        } else {
          c.serbest = { birim: birim.value };
          Object.keys(alanlar).forEach(function (a) { c.serbest[a] = alanlar[a].value; });
        }
      }
      olustur(c);
    };
    bv.onclick = function () {   // bu turun cevapları atılır; form Oluştur öncesine döner
      e.tur = null; soruKutu.replaceChildren();
      mesaj.textContent = t("Soru cevaplanmadı; doküman oluşturulmadı.");
    };
    var dc = el("div", "islem-cubugu"); dc.appendChild(bc); dc.appendChild(bv);
    k.appendChild(sm); k.appendChild(dc);
    soruKutu.appendChild(k);
    k.scrollIntoView({ block: "start" });
  }

  function olustur(cevap) {   // söz: true = doküman oluştu (soru / hata: false)
    // temizle: tur başında "kararları temizle" işaretli miydi (yalnız o zaman bu tur onu uygular)
    var tur = e.tur || { form: kopya(e.f), sorulan: [], temizle: !!e.f.kararlari_temizle };
    var govde = { form: tur.form, sorulan: tur.sorulan };
    if (cevap) govde.cevap = cevap;
    tamam(t("Oluşturuluyor…")); dugmeler(false);
    return istek("POST", "/api/itp/olustur", govde).then(function (r) {
      dugmeler(true);
      if (cevap) tur.sorulan.push(cevap.anahtar);
      if (r.durum === "soru") {
        tur.form.siparis_ozel = r.siparis_ozel; tur.form.onek_duzelt = r.onek_duzelt;
        tur.form.kararlari_temizle = false;   // sunucu bu turda uyguladı; dönen siparis_ozel temizlenmiş
        e.tur = tur; mesaj.textContent = "";
        soruGoster(r.soru);
        return false;
      }
      if (JSON.stringify(e.f.siparis_ozel) !== JSON.stringify(r.siparis_ozel) || e.f.onek_duzelt !== r.onek_duzelt) e.cevap = true;
      e.f.siparis_ozel = r.siparis_ozel; e.f.onek_duzelt = r.onek_duzelt;
      // soru sırasında işaretlenen kutu bu turda uygulanmadı: sıfırlanmaz, önizleme bayat kalır
      if (e.f.kararlari_temizle && tur.temizle) { e.f.kararlari_temizle = false; formCiz(); }
      e.tur = null; soruKutu.replaceChildren();
      onizleme.replaceChildren();
      var duzeltAc = itpOnizleme(onizleme, { onizleme: r.onizleme }, function (kutu, x, hedef, o) {
        itpDuzeltFormu(kutu, x, o, function (sutun, metin, yok, m) { return duzeltIste(hedef, sutun, metin, yok, m); });
      });
      // sayfa önizlemesinde satıra dokununca o satırın kartındaki «Hücreyi düzelt» formu açılır (uygulanmazda yok)
      sayfa.replaceChildren();
      itpSayfalar(sayfa, r, function (bi, si) { var f = duzeltAc[bi + "," + si]; if (f) f(); });
      e.onizlemeVar = true;   // soru sırasında form değiştiyse önizleme eski
      bayat.hidden = itpAyniForm(e.f, tur.form) && !e.f.kararlari_temizle;
      e.guncel = bayat.hidden;   // V-5d2-10: Kaydet yalnız güncel önizlemeyle
      tamam(t("Doküman oluşturuldu."));
      if (r.uyarilar.length) window.alert(r.uyarilar.join("\n\n"));
      return true;
    }, function (h) {
      dugmeler(true);
      if (h.tur === "oturum") return false;
      if (!(h.kod === 400 && cevap)) { e.tur = null; soruKutu.replaceChildren(); }   // geçersiz cevapta soru açık kalır
      hataYaz(h);
      return false;
    });
  }

  // V-5d2-10: Kaydet için önce Oluştur şart. Önizleme güncel değilse önce Oluştur çalışır; soru gelirse
  // kaydedilmez (cevaplayıp yeniden Kaydet). Sunucu da denetler (soru sormadan oluşmayan form 409).
  // V-KP-74 (karar 2026-12-09, kp-k0): Oluştur sonrası kaydedilmez; önizleme gösterilir (dikeyde Önizleme
  // görünümüne geçilir, yatayda zaten görünür), kullanıcı kontrol edip ikinci kez Kaydet'e basar.
  function kaydetIste() {
    if (e.guncel) { kaydet().then(null, function () { /* mesajda gösterildi */ }); return; }
    e.tur = null; soruKutu.replaceChildren();
    olustur(null).then(function (oldu) {
      if (oldu && e.guncel) {
        gorunum("onizleme");
        tamam(t("Önizlemeyi kontrol edip yeniden «Kaydet»e basın."));
      } else if (e.tur) {
        mesaj.className = "form-mesaj";
        mesaj.textContent = t("Kaydetmek için soruyu cevaplayın, sonra «Kaydet»e yeniden basın.");
      }
    });
  }

  // V-ON-13: hücre düzeltmesi (masaüstü «Hücreyi düzelt» kuralı; sunucu /api/itp/duzelt denetler, kaydetmez).
  // Yalnız güncel önizlemede (hedef satır o dokümandadır). Başarıda formun siparis_ozel'i değişir ve
  // Oluştur yeniden çalışır; Oluştur hata verirse düzeltme geri alınır. Kayıt Kaydet ile.
  function duzeltIste(hedef, sutun, metin, yok, m) {
    if (!e.guncel) { m.textContent = t("Önizleme güncel değil — «Oluştur»a basın."); return Promise.resolve(false); }
    var eski = e.f.siparis_ozel;
    return istek("POST", "/api/itp/duzelt", { form: kopya(e.f), hedef: hedef, sutun: sutun, metin: metin, yok: yok })
      .then(function (r) {
        if (JSON.stringify(r.siparis_ozel) === JSON.stringify(eski)) return true;   // değişiklik yok
        e.f.siparis_ozel = r.siparis_ozel; degisti();
        e.tur = null; soruKutu.replaceChildren();
        return olustur(null).then(function (oldu) {
          if (!oldu && !e.tur) { e.f.siparis_ozel = eski; degisti(); }   // oluşmadı: düzeltme geri alınır
          return oldu;
        });
      }, function (h) {
        if (h.tur !== "oturum") {
          m.textContent = h.tur === "ag" ? t("Sunucuya ulaşılamıyor; değişiklik kaydedilmedi.") : (h.mesaj || t("Sunucu hatası."));
        }
        return false;
      });
  }

  function kaydet() {   // başarıda güncel form sunucudan yeniden okunur (sürüm, temizlenen kararlar)
    tamam(t("Kaydediliyor…")); dugmeler(false);
    var gonderilen = JSON.stringify(e.f), yazildi = false;
    var p = e.id ? istek("PUT", "/api/itp/" + e.id, { form: e.f, surum: e.surum }) : istek("POST", "/api/itp", { form: e.f });
    return p.then(function (r) {
      if (!e.id) e.id = r.id;
      e.surum = r.surum;   // form okuması kopsa da sonraki yazma doğru sürümle gider
      e.kaydedildi = true; yazildi = true;
      e.ilk = gonderilen; e.cevap = false;   // yazılan hal kayıtlı: form okuması kopsa da kirli sayılmaz
      return getir("/api/itp/" + e.id + "/form?sayi_dili=" + (e.f.sayi_dili || DIL));
    }).then(function (v2) {
      dugmeler(true);
      e.f = itpFormAyir(v2); e.surum = v2.surum; e.oto = v2.kalinlik_oto; e.ilk = JSON.stringify(e.f); e.cevap = false;
      formCiz();
      tamam(t("Kaydedildi."));
    }, function (h) {
      dugmeler(true);
      if (yazildi) {   // kayıt yazıldı, yalnız güncel form okunamadı ("kaydedilmedi" denmez)
        if (h.tur !== "oturum") {
          mesaj.className = "form-mesaj"; mesaj.textContent = t("Kaydedildi; güncel form okunamadı, düzenleyiciyi yeniden açın.");
        }
      } else if (h.tur !== "oturum" && h.kod === 409 && h.cakisma === "surum" && e.id) {
        cakisma(h);   // yalnız sürüm çakışmasında güncel hal yüklenir; kilit vb. mesajda
      } else if (h.tur !== "oturum") hataYaz(h);
      throw h;
    });
  }

  function cakisma(h) {   // 409: güncel kayıt yüklenir, değiştirdiğim alanlar taşınır (§3.5)
    getir("/api/itp/" + e.id + "/form?sayi_dili=" + (e.f.sayi_dili || DIL)).then(function (v2) {
      itpEditor(s, e.id, v2, { ilk: e.ilk, f: e.f });
      window.alert((h.mesaj || t("Kayıt başka cihazda değiştirildi.")) + " " +
        t("Güncel kayıt yüklendi; değiştirdiğiniz alanlar korundu, soru cevaplarınız yeniden sorulabilir."));
    }, function (h2) {
      if (h2.tur === "oturum") return;
      e.kaydedildi = true;
      paneliKapat();
      window.alert((h.mesaj || "") + " " + ((h2 && h2.mesaj) || t("Güncel kayıt alınamadı; bağlantıyı kontrol edip yeniden deneyin.")));
    });
  }

  bOlustur.onclick = function () { e.tur = null; soruKutu.replaceChildren(); olustur(null); };
  bKaydet.onclick = kaydetIste;
  formCiz();
  paneliAc(e.id ? t("{no} — düzenle", { no: e.f.baslik.dokuman_no || "—" }) : t("Yeni ITP / KP"), g);
  durum.form = { degisti: kirli, kapaninca: function () { if (e.kaydedildi) { durum.onbellek.itp = null; goster(); } } };
}

/* ── çevrimdışı kopya: saklama ve şifreleme (spec 2026-12-15 §4.3) ──
   Son eşitlemedeki veriler tablette yalnız şifreli durur: IndexedDB "kalite_cevrimdisi", depo "kopya"
   (anahtarlar: veri = şifreli kayıt, katalog = şifresiz arayüz sözlüğü, saat = görülen en büyük zaman).
   Veri anahtarı (DEK, AES-GCM 256) her çevrimiçi girişte yeni üretilir, jetonla aynı ömürde
   sessionStorage'da durur; kalıcı olan yalnız Android Keystore ile sarılmış hali (Erisim.anahtarSar;
   açmak tablet kilidi ister: Erisim.anahtarAc → erisimSonucu). Hesap şifresi bu akışa hiç girmez. */
var CEVRIMDISI_SURUM = 1;
var KOPYA_SINIR = 50 * 1024 * 1024;   // sıkışmış boyut sınırı: düşük bellekli tablet koruması
var KOPYA_OMUR = 30 * 86400000;   // cihaz eşlemesinin 30 gün kuralıyla aynı
var KOPYA_DEPO = null;   // IndexedDB sarmalayıcı (kopyaDeposu); testlerde sahtesi atanır
var cevrimdisi = { acik: false, nesil: 0, veri: null, boyut: 0, sira: Promise.resolve() };
var erisimBekleyen = null;   // anahtarAc sözü: Java sonucu erisimSonucu ile verir
function apkYeni() { return typeof window !== "undefined" && !!window.Erisim && !!window.Erisim.anahtarSar; }
function cevrimdisiDestekli() {   // APK 0.3 + WebCrypto + IndexedDB + gzip akışları
  return apkYeni() && !!(window.crypto && window.crypto.subtle) && typeof indexedDB !== "undefined"
    && typeof CompressionStream === "function" && typeof DecompressionStream === "function";
}
function kopyaDeposu() {
  if (KOPYA_DEPO) return KOPYA_DEPO;
  function ac() {
    return new Promise(function (ok, red) {
      var q = indexedDB.open("kalite_cevrimdisi", 1);
      q.onupgradeneeded = function () { q.result.createObjectStore("kopya"); };
      q.onsuccess = function () { ok(q.result); };
      q.onerror = function () { red(q.error); };
    });
  }
  function islem(kip, fn) {
    return ac().then(function (db) {
      return new Promise(function (ok, red) {
        var tx = db.transaction("kopya", kip), r = fn(tx.objectStore("kopya"));
        tx.oncomplete = function () { db.close(); ok(r ? r.result : undefined); };
        tx.onerror = tx.onabort = function () { db.close(); red(tx.error); };   // yazılamadı: eski kayıt kalır
      });
    });
  }
  KOPYA_DEPO = {
    oku: function (ad) { return islem("readonly", function (s) { return s.get(ad); }); },
    yaz: function (ad, v) { return islem("readwrite", function (s) { s.put(v, ad); }); },
    sil: function (ad) { return islem("readwrite", function (s) { s.delete(ad); }); }
  };
  return KOPYA_DEPO;
}
function kopyaOku() { return kopyaDeposu().oku("veri").then(function (v) { return v || null; }); }
function kopyaYaz(kayit) { return kopyaDeposu().yaz("veri", kayit); }
function kopyaSil() { return kopyaDeposu().sil("veri"); }
// Arayüz sözlüğü kişisel/kurumsal veri içermez: şifresiz, çevrimdışı giriş ekranı doğru dilde açılsın
function katalogSakla(dil, katalog) {
  if (!cevrimdisiDestekli()) return;
  kopyaDeposu().yaz("katalog", { dil: dil, katalog: katalog || {} })
    .then(null, function () { esitlemeYaz(t("Çevrimdışı giriş ekranının dili kaydedilemedi.")); });
}
function saatGordu(ms) {   // görülen en büyük zaman: tablet saati geri alınırsa kopya açılmaz
  var d = kopyaDeposu();
  return d.oku("saat").then(function (s) { if (!(s >= ms)) return d.yaz("saat", ms); });   // hata çağırana gider
}
function kopyaDurumu(kayit, simdi, gorulen) {
  if (!kayit) return "yok";
  if (kayit.surum !== CEVRIMDISI_SURUM) return "surum";
  if (simdi + 5 * 60000 < (gorulen || 0)) return "saat";   // 5 dk: saat eşitlemesinin küçük geri kaymaları
  if (simdi - kayit.zaman > KOPYA_OMUR) return "eski";
  return "tamam";
}
function b64(bayt) {
  var s = "", b = new Uint8Array(bayt);
  for (var i = 0; i < b.length; i++) s += String.fromCharCode(b[i]);
  return btoa(s);
}
function b64Coz(s) {
  var h = atob(s), b = new Uint8Array(h.length);
  for (var i = 0; i < h.length; i++) b[i] = h.charCodeAt(i);
  return b;
}
function dekUret() { var b = new Uint8Array(32); crypto.getRandomValues(b); return b64(b); }
function akis(veri, donusum) { return new Response(new Blob([veri]).stream().pipeThrough(donusum)); }
function kopyaAAD(ad) { return new TextEncoder().encode(ad + "\n" + CEVRIMDISI_SURUM); }
function sifrele(dek, ad, nesne) {   // gzip'li JSON → AES-GCM (her yazışta yeni 12 bayt IV)
  return akis(JSON.stringify(nesne), new CompressionStream("gzip")).arrayBuffer().then(function (gz) {
    if (gz.byteLength > KOPYA_SINIR) throw { tur: "buyuk" };
    var iv = new Uint8Array(12);
    crypto.getRandomValues(iv);
    return crypto.subtle.importKey("raw", b64Coz(dek), "AES-GCM", false, ["encrypt"]).then(function (k) {
      return crypto.subtle.encrypt({ name: "AES-GCM", iv: iv, additionalData: kopyaAAD(ad) }, k, gz);
    }).then(function (s) { return { iv: b64(iv), sifreli: s }; });
  });
}
function coz(dek, kayit) {   // DEK açıldı ama veri açılamadı = kopya bozuk
  return Promise.resolve().then(function () {
    return crypto.subtle.importKey("raw", b64Coz(dek), "AES-GCM", false, ["decrypt"]);
  }).then(function (k) {
    return crypto.subtle.decrypt({ name: "AES-GCM", iv: b64Coz(kayit.iv), additionalData: kopyaAAD(kayit.kullanici_adi) },
                                 k, kayit.sifreli);
  }).then(function (gz) { return akis(gz, new DecompressionStream("gzip")).text(); })
    .then(function (m) { return JSON.parse(m); })
    .then(null, function () { throw { tur: "bozuk" }; });
}
function erisimSonucu(json) {   // MainActivity anahtarAc sonucunu buraya verir (evaluateJavascript)
  var b = erisimBekleyen;
  erisimBekleyen = null;
  if (b) b(JSON.parse(json));
}
function anahtarAc(sarili) {   // kilit ekranı açıkken ikinci istek: Java da "hata" verir; ilk söz kaybolmasın
  if (erisimBekleyen) return Promise.resolve({ durum: "hata" });
  return new Promise(function (ok) { erisimBekleyen = ok; window.Erisim.anahtarAc(sarili); });
}

/* ── çevrimdışı kopya: eşitleme (spec 2026-12-15 §4.2) ─────────
   Var olan GET uçları SIRAYLA çağrılır (yeni sunucu ucu yok). 404 → kayıt düşer, 409 → hata olarak
   saklanır; ağ / 5xx / 401 → iptal, eski kopya aynen kalır. Nesil sayacı: Çıkış ya da kullanıcı
   değişimi süren eşitlemeyi durdurur, kopya geri yazılmaz. «Yenile» tam eşitleme yapmaz. */
var ESITLEME_YOLLARI = ["/api/ben", "/api/etiketler", "/api/ozet", "/api/wps", "/api/pqr", "/api/std", "/api/cert", "/api/itp"];
function sirayla(liste, fn) {
  return liste.reduce(function (p, x, i) { return p.then(function () { return fn(x, i); }); }, Promise.resolve());
}
function kopyaGetir(yol, yanitlar) {
  return istek("GET", yol).then(function (v) { yanitlar[yol] = v; }, function (h) {
    if (h && h.tur === "sunucu" && h.kod === 404) { delete yanitlar[yol]; return; }   // bu arada silindi
    if (h && h.tur === "sunucu" && h.kod === 409) { yanitlar[yol] = { _hata: h }; return; }   // bozuk kayıt
    throw h;
  });
}
function itpKayitYollari(yanitlar) {
  return (((yanitlar["/api/itp"] || {}).kayitlar) || []).map(function (k) { return "/api/itp/" + k._id; });
}
function kuyruk(is) {   // tam ve kayıt sonrası eşitlemeler üst üste binmez
  var p = cevrimdisi.sira.then(function () { return is(); });
  cevrimdisi.sira = p.then(null, function () {});
  return p;
}
function esitle(ilerleme) {
  var nesil = cevrimdisi.nesil, k = depo("kullanici"), dek = depo("dek"), yanitlar = {};
  var toplam = ESITLEME_YOLLARI.length;
  function adim(yol, sira) {
    if (nesil !== cevrimdisi.nesil) throw { tur: "iptal" };   // Çıkış: sonraki istek atılmaz
    ilerleme(sira, toplam);
    return kopyaGetir(yol, yanitlar);
  }
  return sirayla(ESITLEME_YOLLARI, function (yol, i) { return adim(yol, i + 1); }).then(function () {
    var idler = itpKayitYollari(yanitlar);
    toplam += idler.length;
    return sirayla(idler, function (yol, i) { return adim(yol, ESITLEME_YOLLARI.length + i + 1); });
  }).then(function () { return kopyaKaydet(nesil, k, dek, yanitlar); });
}
function kopyaKaydet(nesil, k, dek, yanitlar) {
  var zaman = Date.now();
  var anlik = { surum: CEVRIMDISI_SURUM, zaman: zaman, kullanici: k, dil: DIL, yanitlar: yanitlar };
  return sifrele(dek, k.ad, anlik).then(function (s) {
    if (nesil !== cevrimdisi.nesil) return "iptal";
    var sarili = window.Erisim.anahtarSar(dek);
    if (!sarili) throw { tur: "anahtar" };
    return kopyaYaz({ kullanici_adi: k.ad, sarili_dek: sarili, iv: s.iv, sifreli: s.sifreli,
                      surum: CEVRIMDISI_SURUM, zaman: zaman, nesil: nesil })
      .then(null, function () { throw { tur: "yazilamadi" }; })
      .then(function () {
        if (nesil !== cevrimdisi.nesil) return kopyaSil().then(function () { return "iptal"; });   // yazarken Çıkış
        cevrimdisi.boyut = s.sifreli.byteLength;
        return saatGordu(zaman).then(function () { return "tamam"; });   // yazılamazsa «Son eşitleme başarısız»
      });
  });
}
function esitlemeYaz(m) { document.getElementById("esitleme").textContent = m; }
function zamanYaz(ms) {
  return new Date(ms).toLocaleString(yerel(), { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
}
function esitleBaslat() {
  if (cevrimdisi.acik || !apkYeni() || !depo("jeton")) return Promise.resolve("yok");   // eski APK / tarayıcı: sessiz
  if (!cevrimdisiDestekli()) { esitlemeYaz(t("Bu cihazda çevrimdışı kopya desteklenmiyor.")); return Promise.resolve("desteksiz"); }
  if (!window.Erisim.kilitVar()) { esitlemeYaz(t("Çevrimdışı kopya için tablete ekran kilidi koyun.")); return Promise.resolve("kilitYok"); }
  if (!depo("dek")) depo("dek", dekUret());
  return kuyruk(function () {
    return esitle(function (i, n) { esitlemeYaz(t("Eşitleniyor {i}/{n}", { i: i, n: n })); });
  }).then(function (s) {
    if (s === "tamam") esitlemeYaz(t("Son eşitleme: {zaman} ({kb} KB)", { zaman: zamanYaz(Date.now()), kb: Math.round(cevrimdisi.boyut / 1024) }));
    return s;
  }, function (h) {
    if (h && h.tur === "iptal") return "iptal";
    esitlemeYaz(h && h.tur === "buyuk" ? t("Çevrimdışı kopya çok büyük (50 MB üstü); eşitlenmedi.")
      : h && h.tur === "yazilamadi" ? t("Eşitleme kaydedilemedi; eski kopya korunuyor.") : t("Son eşitleme başarısız"));
    return "hata";
  });
}
function cevrimdisiOturum(k) {   // her başarılı çevrimiçi girişte yeni DEK; tablette tek kopya (son giren)
  if (!cevrimdisiDestekli()) return Promise.resolve();
  depo("dek", dekUret());
  return kopyaOku().then(function (kayit) {
    if (kayit && kayit.kullanici_adi !== k.ad) {
      cevrimdisi.nesil++;
      // silinemezse görünür ileti; sonraki başarılı eşitleme aynı kaydın üstüne yeni kullanıcıyla yazar
      return kopyaSil().then(null, function () { esitlemeYaz(t("Önceki kullanıcının çevrimdışı kopyası silinemedi.")); });
    }
  }).then(null, function () {});
}
function kayitYollari(yol) {   // saf: yazma ucu → kopyada tazelenecek GET yolları (null: kopyayı etkilemez)
  var p = String(yol).split("?")[0];
  if (/^\/api\/itp\/(olustur|duzelt)$/.test(p)) return null;
  var m = /^\/api\/(wps|pqr|std|cert|itp)(?:\/(\d+))?(?:\/[a-z-]+)?$/.exec(p);
  if (!m) return null;
  if (m[1] !== "itp") return ["/api/ozet", "/api/" + m[1]];
  return ["/api/ozet", "/api/itp"].concat(m[2] ? ["/api/itp/" + m[2]] : []);
}
function kayitSonrasi(yol) {   // yazma başarılı: kayıt ve listeler tazelenir (tam eşitleme değil)
  var yollar = kayitYollari(yol);
  if (!yollar || cevrimdisi.acik || !depo("dek") || !cevrimdisiDestekli() || !window.Erisim.kilitVar()) return;
  kuyruk(function () { return kopyaKismi(yollar); })
    .then(null, function () { esitlemeYaz(t("Son eşitleme başarısız")); });
}
function kopyaKismi(yollar) {
  var nesil = cevrimdisi.nesil, k = depo("kullanici"), dek = depo("dek");
  return kopyaOku().then(function (kayit) {
    if (!kayit || !k || kayit.kullanici_adi !== k.ad) return "yok";   // tam eşitleme yoksa kısmi yapılmaz
    return coz(dek, kayit).then(function (anlik) {
      var y = anlik.yanitlar;
      return sirayla(yollar, function (yol) { return kopyaGetir(yol, y); }).then(function () {
        var gerekli = itpKayitYollari(y);
        Object.keys(y).forEach(function (a) { if (/^\/api\/itp\/\d+$/.test(a) && gerekli.indexOf(a) < 0) delete y[a]; });
        return sirayla(gerekli.filter(function (a) { return !(a in y); }), function (yol) { return kopyaGetir(yol, y); });
      }).then(function () { return kopyaKaydet(nesil, k, dek, y); });
    });
  });
}

/* ── çevrimdışı mod (spec 2026-12-15 §4.4) ──────────────────────
   Yalnız AÇILIŞTA girilir: kopya varsa ve /api/katalog 5 sn'de yanıt vermezse. Sayfa kabuk kopyasından
   gelse de (Erisim.cevrimdisi) yoklama yapılır: kabuk indirmesi 4 sn'de düşüp sunucu yine ulaşılabilir
   olabilir (Görev 3 kapı sonucu); yanıt gelirse çevrimiçi kalınır. Çevrimiçi oturumdaki ağ hataları
   bugünkü gibi ileti verir; arayüz kendiliğinden çevrimdışına dönmez (açık form kaybolmaz).
   Giriş: tablet kilidi (şifre yok). */
function sunucuYoklamasi() {   // true = 5 sn içinde yanıt yok (çevrimdışı)
  var ac = new AbortController(), z = setTimeout(function () { ac.abort(); }, 5000);
  return fetch("/api/katalog?dil=tr", { cache: "no-store", signal: ac.signal })
    .then(function () { return false; }, function () { return true; })
    .then(function (c) { clearTimeout(z); return c; });
}
function cevrimdisiMi() {
  if (!cevrimdisiDestekli()) return Promise.resolve(false);
  return kopyaOku().then(function (kayit) {
    return kayit ? sunucuYoklamasi() : false;
  }, function () { return false; });
}
function acilis() {   // önce katalog (son kullanılan dil; oturum varsa kullanıcının kendi dili), sonra ekran
  return cevrimdisiMi().then(function (c) {
    if (c) return cevrimdisiGirisGoster().then(null, function () { girisGoster(t("Kopya okunamadı; bağlanın.")); });
    return katalogYukle(dilOku()).then(function () { kullaniciGoster(); goster(); if (depo("jeton")) yoneticiYoklamaBaslat(); });
  });
}
function cevrimdisiGirisGoster() {
  var d = kopyaDeposu();
  return Promise.all([kopyaOku(), d.oku("saat"), d.oku("katalog")]).then(function (a) {
    var kayit = a[0], durumu = kopyaDurumu(kayit, Date.now(), a[1]);
    if (a[2]) dilUygula(a[2].dil, a[2].katalog);   // şifresiz katalog: kilit sorulmadan doğru dil
    return (durumu === "eski" ? kopyaSil() : Promise.resolve()).then(function () {
      if (durumu === "eski" || durumu === "yok") {
        girisGoster(t("Sunucuya ulaşılamıyor. Bilgisayarda tablet sunucusunun açık ve tabletin aynı Wi-Fi ağında olduğunu kontrol edin."));
        return;
      }
      girisGoster("");
      document.getElementById("giris-formu").hidden = true;
      document.getElementById("giris-cevrimdisi").hidden = false;
      document.getElementById("cevrimdisi-bilgi").textContent =
        t("{ad} · son eşitleme: {zaman}", { ad: kayit.kullanici_adi, zaman: zamanYaz(kayit.zaman) });
      document.getElementById("cevrimdisi-mesaj").textContent = durumu === "saat"
        ? t("Tablet saati geri alınmış görünüyor; kopya açılmadı. Saati düzeltin ya da bağlanın.")
        : durumu === "surum" ? t("Bağlanıp yeniden eşitleyin.") : "";
      document.getElementById("cevrimdisi-ac").hidden = durumu !== "tamam";
    });
  });
}
function cevrimdisiAc() {   // «Çevrimdışı aç»: Android kilit ekranı → DEK → kopya
  var dugme = document.getElementById("cevrimdisi-ac"), mesaj = document.getElementById("cevrimdisi-mesaj");
  dugme.disabled = true; mesaj.textContent = "";
  return kopyaOku().then(function (kayit) {
    if (!kayit) return cevrimdisiGirisGoster();
    return anahtarAc(kayit.sarili_dek).then(function (s) {
      if (s.durum === "iptal") return;   // kilit ekranı kapatıldı: bu ekranda kalınır, kopya durur
      if (s.durum === "gecersiz" || s.durum === "kilitYok") {
        return kopyaSil().then(function () { cevrimdisiKapandi(t("Tablet kilidi değişti; bağlanıp yeniden eşitleyin.")); });
      }
      if (s.durum !== "tamam") { mesaj.textContent = t("Tablet kilidi açılamadı."); return; }
      return coz(s.dek, kayit).then(cevrimdisiBasla, function () {
        return kopyaSil().then(function () { cevrimdisiKapandi(t("Kopya okunamadı; bağlanın.")); });
      });
    });
  }).then(function () { dugme.disabled = false; },
          function () { dugme.disabled = false; mesaj.textContent = t("Tablet kilidi açılamadı."); });
}
function cevrimdisiKapandi(m) {   // kopya silindi: açma düğmesi gider, ileti kalır
  document.getElementById("cevrimdisi-ac").hidden = true;
  document.getElementById("cevrimdisi-mesaj").textContent = m;
}
function cevrimdisiBasla(anlik) {
  cevrimdisi.acik = true;
  cevrimdisi.veri = anlik.yanitlar;
  saatGordu(Date.now()).then(null, function () {   // yazılamazsa saat geri alma koruması eski değerde kalır
    document.getElementById("cevrimdisi-serit").textContent += " " + t("Tablet saati kaydedilemedi.");
  });
  depo("kullanici", anlik.kullanici);   // jeton yazılmaz
  ["dil", "yenile", "esitle"].forEach(function (id) { document.getElementById(id).hidden = true; });
  document.getElementById("baglan").hidden = false;
  seritGoster(0);   // cihaz şeridi; yönetici yoklaması hiç başlatılmaz
  var serit = document.getElementById("cevrimdisi-serit");
  serit.textContent = t("Çevrimdışı — son eşitleme: {zaman}", { zaman: zamanYaz(anlik.zaman) });
  serit.hidden = false;
  document.getElementById("giris").hidden = true;
  document.body.classList.remove("girissiz");
  kullaniciGoster(); goster();
}
function kopyadanGetir(yol) {   // sessiz boş yok: kopyada olmayan yol açık iletiyle reddedilir
  var y = cevrimdisi.veri[String(yol).split("?")[0]];
  if (y === undefined) return Promise.reject({ tur: "sunucu", kod: 0, mesaj: t("Bu veri çevrimdışı kopyada yok.") });
  if (y && y._hata) return Promise.reject(y._hata);
  var v = kopya(y);
  v.duzenleyebilir = false; v.indirebilir = false;   // Okuyucu yolu: Yeni / Düzenle / Sil / Excel / Onay … gizlenir
  return Promise.resolve(v);
}

/* ── gezinme ─────────────────────────────────────────────────── */
function git(bolum) { location.hash = "#" + bolum; }
function goster() {
  if (!depo("jeton") && !cevrimdisi.acik) { girisGoster(); return; }
  var bolum = (location.hash || "#ana").slice(1);
  if (!BOLUM_ADI[bolum]) bolum = "ana";
  durum.bolum = bolum;
  Array.prototype.forEach.call(document.querySelectorAll(".menu-dugme[data-bolum]"), function (b) {
    if (b.getAttribute("data-bolum") === bolum) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  });
  durum.form = null; paneliKapat();   // goster zaten tazeler: düzenleyicinin kapaninca'sı tetiklenmesin
  icerik.replaceChildren(); icerik.appendChild(el("div", "yukleniyor", t("Yükleniyor…")));
  var hazir = durum.etiketler ? Promise.resolve()
    : getir("/api/etiketler").then(function (e) { durum.etiketler = e; });
  hazir.then(function () {
    return bolum === "ana" ? anaSayfa() : bolum === "itp" ? itpSayfasi() : listeSayfasi(bolum);
  })
    .then(function () {
      document.getElementById("baglanti").textContent = cevrimdisi.acik ? t("Çevrimdışı")
        : t("Bağlı: {host}", { host: location.host }) + "  ·  " +
          new Date().toLocaleTimeString(yerel(), { hour: "2-digit", minute: "2-digit" });
      icerik.scrollTop = 0;
    }, hataGoster);
}
// Sayfanın tamamı yeniden yüklenir: veri + güncellenmiş arayüz dosyaları (sunucu no-store)
function yenile() { location.reload(); }

Array.prototype.forEach.call(document.querySelectorAll(".menu-dugme[data-bolum]"), function (b) {
  b.onclick = function () { git(b.getAttribute("data-bolum")); };
});
document.getElementById("yenile").onclick = function () {
  if (kaybiOnayla()) { durum.form = null; yenile(); }   // onaylandı: beforeunload ikinci kez sormasın
};
document.getElementById("cikis").onclick = function () { if (kaybiOnayla()) { paneliKapat(); cikisYap(); } };
document.getElementById("dil").onclick = dilDegistir;
document.getElementById("ayarlar").onclick = function () {
  if (window.Erisim && window.Erisim.ayarlar) window.Erisim.ayarlar();
};
if (!(window.Erisim && window.Erisim.ayarlar)) document.getElementById("ayarlar").hidden = true;
document.getElementById("giris-formu").onsubmit = girisYap;
document.getElementById("bekleme-vazgec").onclick = beklemeVazgec;
document.getElementById("cihaz-serit").onclick = cihazPaneli;
document.getElementById("esitle").onclick = function () { esitleBaslat(); };
document.getElementById("esitle").hidden = !apkYeni();   // eski APK / tarayıcı: çevrimdışı kopya yok
// Menü düğmeleri, geri/ileri ve elle hash değişimi buradan geçer: kaydedilmemiş değişiklikte İptal ->
// adres eski bölüme geri alınır (replaceState hashchange tetiklemez, döngü olmaz), form açık kalır.
window.addEventListener("hashchange", function () {
  if (!kaybiOnayla()) { history.replaceState(null, "", "#" + durum.bolum); return; }
  goster();
});
document.getElementById("cevrimdisi-ac").onclick = cevrimdisiAc;
document.getElementById("cevrimdisi-dene").onclick = yenile;
document.getElementById("baglan").onclick = yenile;   // «Bağlanmayı dene»: APK sunucuyu yeniden dener
// Açılış: çevrimdışı mı (kopya var + sunucuya ulaşılamıyor), değilse bugünkü akış
acilis();
