/* © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved. */
package com.kalite.tablet;

/** Cihaz yoklamasının JS bölümü (spec 2026-12-15 §5.1): açık sayfada çevrimdışı kopyanın dayandığı web
 *  özelliklerini dener, sonucu Erisim.yoklamaSonucu ile verir. Veri yazmaz: yalnız ayrı "kalite_yoklama"
 *  IndexedDB'sine ve sessionStorage'a birer zaman damgası (kalıcılık / oturum ömrü denetimi için). */
final class Yoklama {
    private Yoklama() {}

    static final String JS = "(function () {"
        + "var r = { adres: location.origin, guvenliBaglam: window.isSecureContext,"
        + "  kopyadan: !!(window.Erisim && Erisim.cevrimdisi && Erisim.cevrimdisi()) };"
        + "try { var once = sessionStorage.getItem('yoklama_oturum');"
        + "  sessionStorage.setItem('yoklama_oturum', String(Date.now()));"
        + "  r.oturumDeposu = 'var; onceki deger: ' + (once || 'yok');"
        + "} catch (e) { r.oturumDeposu = 'HATA ' + e; }"
        + "function aes() {"
        + "  if (!window.crypto || !crypto.subtle) return Promise.resolve('YOK');"
        + "  var iv = crypto.getRandomValues(new Uint8Array(12)), m = new TextEncoder().encode('deneme');"
        + "  return crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt'])"
        + "    .then(function (k) { return crypto.subtle.encrypt({ name: 'AES-GCM', iv: iv }, k, m)"
        + "      .then(function (s) { return crypto.subtle.decrypt({ name: 'AES-GCM', iv: iv }, k, s); }); })"
        + "    .then(function (d) { return new TextDecoder().decode(d) === 'deneme' ? 'tamam' : 'UYUSMADI'; });"
        + "}"
        + "function idb() { return new Promise(function (ok) {"
        + "  if (!window.indexedDB) return ok('YOK');"
        + "  var q = indexedDB.open('kalite_yoklama', 1);"
        + "  q.onupgradeneeded = function () { q.result.createObjectStore('d'); };"
        + "  q.onerror = function () { ok('HATA ' + q.error); };"
        + "  q.onsuccess = function () {"
        + "    var db = q.result, tx = db.transaction('d', 'readwrite'), s = tx.objectStore('d'), g = s.get('z');"
        + "    g.onsuccess = function () { s.put(Date.now(), 'z'); };"
        + "    tx.oncomplete = function () { db.close(); ok('tamam; onceki deger: ' + (g.result || 'yok')); };"
        + "    tx.onerror = function () { ok('HATA ' + tx.error); };"
        + "  };"
        + "}); }"
        + "function gz() {"
        + "  if (typeof CompressionStream !== 'function' || typeof DecompressionStream !== 'function')"
        + "    return Promise.resolve('YOK');"
        + "  var a = new Blob(['x'.repeat(1000)]).stream().pipeThrough(new CompressionStream('gzip'));"
        + "  return new Response(a).arrayBuffer().then(function (b) {"
        + "    var c = new Blob([b]).stream().pipeThrough(new DecompressionStream('gzip'));"
        + "    return new Response(c).text().then(function (t) {"
        + "      return t.length === 1000 ? 'tamam (1000 -> ' + b.byteLength + ' bayt)' : 'UYUSMADI'; }); });"
        + "}"
        + "function api() { return fetch('/api/katalog?dil=tr', { cache: 'no-store' }).then("
        + "  function (x) { return 'HTTP ' + x.status; }, function () { return 'ag hatasi'; }); }"
        + "function guvenli(f) { try { return f().then(null, function (e) { return 'HATA ' + e; }); }"
        + "  catch (e) { return Promise.resolve('HATA ' + e); } }"
        + "Promise.all([guvenli(aes), guvenli(idb), guvenli(gz), guvenli(api)]).then(function (a) {"
        + "  r.aesGcm = a[0]; r.indexedDB = a[1]; r.gzip = a[2]; r.apiFetch = a[3];"
        + "  Erisim.yoklamaSonucu(JSON.stringify(r)); });"
        + "})();";
}
