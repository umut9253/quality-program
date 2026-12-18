# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""tablet/web/app.js ITP düzenleyicisi (Plan 5d-2): saf işlevler node varsa birim testiyle (409 alan
taşıma), yoksa atlanır; form kaybı onayının düzenleyiciyi de kapsadığı kaynak taramasıyla."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

JS = (Path(__file__).resolve().parent.parent / "tablet" / "web" / "app.js").read_text(encoding="utf-8")


def _islev(ad):
    m = re.search(r"^function %s\(.*?^}" % ad, JS, re.S | re.M)
    assert m, ad
    return m.group(0)


def _node(kod):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node yok (gerçek tablette elle denenir)")
    r = subprocess.run([node, "-e", kod], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_409_tasima_degistirdigim_alanlar_tasinir_cevaplar_tasinmaz():
    ilk = {"baslik": {"proje": "P", "siparis_no": "S"}, "musteri_id": 1, "belge_adi": "A", "sablon": "kp_ciplak",
           "kalemler": [{"no": "1", "D": "100"}], "sartnameler": [], "siparis_ozel": [{"x": 1}]}
    benim = json.loads(json.dumps(ilk))
    benim["baslik"]["proje"] = "Benim"
    benim["kalemler"][0]["D"] = "200"
    benim["siparis_ozel"] = [{"x": 2}]                      # bu turun cevabı: taşınmaz
    guncel = json.loads(json.dumps(ilk))
    guncel["baslik"]["siparis_no"] = "Öbür cihaz"
    guncel["sartnameler"] = [{"id": 4, "gruplar": []}]
    guncel["siparis_ozel"] = [{"x": 3}]
    kod = (_islev("kopya") + "\n" + _islev("itpTasi") + "\nprocess.stdout.write(JSON.stringify(itpTasi("
           + json.dumps(guncel) + "," + json.dumps(ilk) + "," + json.dumps(benim) + ")));")
    f = _node(kod)
    assert f["baslik"] == {"proje": "Benim", "siparis_no": "Öbür cihaz"}
    assert f["kalemler"][0]["D"] == "200"
    assert f["sartnameler"] == [{"id": 4, "gruplar": []}]   # ben değiştirmedim: güncel kalır
    assert f["siparis_ozel"] == [{"x": 3}]


def test_sartnameler_siparisin_musterisine_suzulur_yabanci_secim_bulunur():
    """2026-12-07 (V-5d2-23): tablet listesi yalnız seçili müşterinin şartnameleri; seçimdeki
    başka müşterinin / müşterisiz şartname ayrı (uyarı + kaldırılabilir satır)."""
    satirlar = [{"id": 1, "etiket": "Bir", "musteri_id": 7}, {"id": 2, "etiket": "İki", "musteri_id": 8},
                {"id": 3, "etiket": "Bağsız", "musteri_id": None}]
    secim = [{"id": 2, "gruplar": []}, {"id": 1, "gruplar": []}, {"id": 3, "gruplar": []},
             {"id": 99, "gruplar": []}]
    kod = (_islev("itpMusteriSartnameleri") + "\n" + _islev("itpYabanciSecim")
           + "\nvar s = " + json.dumps(satirlar) + ", secim = " + json.dumps(secim) + ";"
           + "\nprocess.stdout.write(JSON.stringify(["
           + "itpMusteriSartnameleri(s, 7).map(function (r) { return r.id; }),"
           + "itpMusteriSartnameleri(s, null), itpMusteriSartnameleri(s, undefined),"
           + "itpYabanciSecim(secim, s, 7).map(function (r) { return r.id; }),"
           + "itpYabanciSecim(secim, s, null).map(function (r) { return r.id; })]));")
    assert _node(kod) == [[1], [], [], [2, 3], [1, 2, 3]]


def test_form_sartname_listesi_suzulmus_listeden_cizilir():
    """formCiz şartname bölümü tam listeyi (s.sartnameler) değil, müşterinin listesini dolaşır."""
    i = JS.index('formKutu.appendChild(el("h3", "itp-bolum", t("Şartnameler")));')
    bolum = JS[i:i + 3000]
    assert "itpMusteriSartnameleri(s.sartnameler, f.musteri_id)" in bolum
    assert "itpYabanciSecim(f.sartnameler, s.sartnameler, f.musteri_id)" in bolum
    assert "s.sartnameler.forEach" not in bolum


def test_bos_form_gun_ay_yil():
    kod = (_islev("bugunGAY") + "\nprocess.stdout.write(JSON.stringify(bugunGAY()));")
    assert re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", _node(kod))


def test_form_kaybi_onayi_itp_duzenleyicisini_kapsar():
    """V-TE-22: kaybiOnayla / beforeunload / dil düğmesi formKirli() ile ITP düzenleyicisinin degisti()
    işlevine de bakar; düzenleyici durum.form'a degisti verir."""
    assert "function formKirli()" in JS
    assert JS.count("formKirli()") >= 4
    assert "durum.form.girdiler, durum.form.ilkler)" not in JS.replace(
        "formDegisti(durum.form.girdiler, durum.form.ilkler)", "")
    assert "durum.form = { degisti: kirli" in JS


def test_tablette_excel_e_aktar_yok():
    """V-5d2-7 (kod partisi I): müşteriye aktarım yalnız PC'den; tablette (APK ve tarayıcı) aktar
    düğmesi ve /aktar isteği yok (önce: APK'da kapalı, tarayıcıda vardı)."""
    govde = _islev("itpEditor")
    assert "function aktar()" not in govde and "Excel'e aktar" not in govde
    assert "/aktar" not in JS


def test_kalem_siniri_yok():
    """V-5d2-11: «Kalem ekle» sabit sınırla kapanmaz (yalnız sunucunun istek boyutu sınırı)."""
    assert "en_cok_kalem" not in JS


@pytest.mark.parametrize("guncel, olustu, tur, beklenen", [
    (True, None, None, ["kaydet"]),                      # önizleme güncel: doğrudan kaydet
    # V-KP-74 kararı (2026-12-09, kp-k0) «Önce önizleme göster»: Oluştur sonrası KAYDETMEZ;
    # önizleme görünümüne geçer (dikeyde) ve bilgi verir; ikinci Kaydet (güncel) kaydeder
    (False, True, None, ["olustur", "gorunum:onizleme", "tamam"]),
    (False, False, {"x": 1}, ["olustur", "mesaj"]),      # soru geldi: kaydedilmez
    (False, False, None, ["olustur"]),                   # Oluştur hatası (mesaj olusturda)
])
def test_kaydet_icin_once_olustur(guncel, olustu, tur, beklenen):
    """V-5d2-10: Kaydet için önce Oluştur şart; önizleme güncel değilse önce Oluştur çalışır."""
    kod = (_SAHTE + "var e = { guncel: " + json.dumps(guncel) + ", tur: null };\n"
           "function gorunum(v) { log.push('gorunum:' + v); }\n"
           "function tamam(m) { log.push('tamam'); }\n"
           "function kaydet() { log.push('kaydet'); return Promise.resolve(); }\n"
           "function olustur() { log.push('olustur'); e.guncel = " + json.dumps(bool(olustu))
           + "; e.tur = " + json.dumps(tur) + "; return Promise.resolve(" + json.dumps(olustu) + "); }\n"
           + _ic("kaydetIste") + "\nkaydetIste(); bitince(function () {"
           " return log.concat(mesaj.textContent ? ['mesaj'] : []); });")
    assert _node(kod) == beklenen


def test_form_degisince_onizleme_guncel_degil():
    assert "e.guncel = false" in _ic("degisti")
    assert "e.guncel = bayat.hidden" in _ic("olustur")
    assert "bKaydet.onclick = kaydetIste" in _islev("itpEditor")


# ── doğrulama bulguları (2026-12-02): düzenleyici içi işlevler sahte ortamda sürülür ──
def _ic(ad):
    """itpEditor kapanışı içindeki işlev (iki boşluk girintili)."""
    m = re.search(r"^  function %s\(.*?^  }" % ad, _islev("itpEditor"), re.S | re.M)
    assert m, ad
    return m.group(0)


_SAHTE = """
var log = [], window = { alert: function (m) { log.push("alert"); } };
var mesaj = {}, bayat = { hidden: true }, soruKutu = { replaceChildren: function () {} }, onizleme = { replaceChildren: function () {} };
var sayfa = { replaceChildren: function () {} }; function itpSayfalar() {}   // kod partisi I sayfa önizlemesi
function t(x) { return x; }
function dugmeler() {} function tamam() {} function formCiz() {} function soruGoster() { log.push("soru"); }
function itpOnizleme() {} function itpFormAyir(v) { return {}; }
function hataYaz(h) { log.push("hataYaz"); } function cakisma(h) { log.push("cakisma"); }
function itpExcelIndir() { log.push("indir"); }
function bitince(f) { setTimeout(function () { process.stdout.write(JSON.stringify(f())); }, 30); }
"""


def test_istek_409_cakisma_alanini_tasir():
    """ORTA-1: sunucunun sürüm çakışması işareti istemci hata nesnesine geçer."""
    kod = (_SAHTE + "var DIL = 'tr'; function depo() { return null; } function oturumKapandi() {}\n"
           "function fetch() { return Promise.resolve({ status: 409, json: function () {"
           " return Promise.resolve({ hata: 'm', cakisma: 'surum' }); } }); }\n"
           + _islev("istek") + "\nistek('POST', '/api/itp/1/aktar', {}).then(null, function (h) {"
           " process.stdout.write(JSON.stringify(h)); });")
    h = _node(kod)
    assert h["kod"] == 409 and h["cakisma"] == "surum"


# V-5d2-7 (kod partisi I): tablette aktar() yok; aktar sürüm çakışması testi kaldırıldı


@pytest.mark.parametrize("id_, yanit, surum", [(3, {"surum": 2}, 2), (None, {"id": 9, "surum": 0}, 0)])
def test_kaydet_surum_post_yanitindan_alinir(id_, yanit, surum):
    """DÜŞÜK-6: yazma başarılı, ardından GET form ağ hatası: sürüm yine de güncel olmalı."""
    kod = (_SAHTE + "var e = { id: " + json.dumps(id_) + ", surum: 1, f: {} };\n"
           "function istek() { return Promise.resolve(" + json.dumps(yanit) + "); }\n"
           "function getir() { return Promise.reject({ tur: 'ag' }); }\n"
           + _ic("kaydet") + "\nkaydet().then(null, function () {});"
           " bitince(function () { return e.surum; });")
    assert _node(kod) == surum


@pytest.mark.parametrize("tur_proje, gizli", [("ESKİ", False), ("Güncel", True)])
def test_olustur_bayat_uyarisi_form_degistiyse_kalir(tur_proje, gizli):
    """DÜŞÜK-5: soru paneli açıkken form değiştiyse önizleme eski formdan: uyarı kalkmaz. Soru
    turunun kendi alanları (siparis_ozel, onek_duzelt, kararlari_temizle) farkı sayılmaz."""
    f = {"baslik": {"proje": "Güncel"}, "siparis_ozel": [], "onek_duzelt": False,
         "kararlari_temizle": False}
    tur = dict(f, baslik={"proje": tur_proje}, siparis_ozel=[{"x": 1}], onek_duzelt=True,
               kararlari_temizle=True)
    kod = (_SAHTE + _islev("kopya") + "\n" + _islev("itpAyniForm") + "\n"
           + "var e = { f: " + json.dumps(f) + ", tur: { form: " + json.dumps(tur)
           + ", sorulan: [] }, cevap: false };\n"
           "function istek() { return Promise.resolve({ durum: 'tamam', onizleme: {}, "
           "siparis_ozel: [], onek_duzelt: false, uyarilar: [] }); }\n"
           "bayat.hidden = false;\n"
           + _ic("olustur") + "\nolustur({ anahtar: ['x'], secim: 'a0' });"
           " bitince(function () { return bayat.hidden; });")
    assert _node(kod) is gizli


# ── 5d-2 yeniden doğrulama DÜŞÜK'leri (Plan 5d-3 adım 0) ──
KAYDEDILDI_OKUNAMADI = "Kaydedildi; güncel form okunamadı, düzenleyiciyi yeniden açın."


def test_kaydet_yazma_basarili_form_okunamazsa_kirli_degil_ve_dogru_mesaj():
    """Adım 0 a: yazma başarılı + GET form ağ hatası: "kaydedilmedi" denmez, form kirli sayılmaz."""
    kod = (_SAHTE + "var e = { id: 3, surum: 1, f: { baslik: { proje: 'P' } }, ilk: '{}', cevap: true };\n"
           "function istek() { return Promise.resolve({ surum: 2 }); }\n"
           "function getir() { return Promise.reject({ tur: 'ag' }); }\n"
           + _ic("kaydet") + "\nkaydet().then(null, function () {});"
           " bitince(function () { return [JSON.stringify(e.f) === e.ilk, e.cevap, mesaj.textContent,"
           " log]; });")
    temiz, cevap, metin, log = _node(kod)
    assert temiz is True and cevap is False
    assert metin == KAYDEDILDI_OKUNAMADI and "hataYaz" not in log


@pytest.mark.parametrize("hata, beklenen", [
    ({"tur": "sunucu", "kod": 409, "mesaj": "m", "cakisma": "surum"}, ["cakisma"]),
    ({"tur": "sunucu", "kod": 409, "mesaj": "kilitli"}, ["hataYaz"]),
    ({"tur": "sunucu", "kod": 400, "mesaj": "x"}, ["hataYaz"]),
])
def test_kaydet_yalniz_surum_cakismasinda_guncel_hal_yuklenir(hata, beklenen):
    """Adım 0 b: kaydet() 409'da yalnız sürüm çakışmasında cakisma()."""
    kod = (_SAHTE + "var e = { id: 3, surum: 1, f: {} };\n"
           "function istek() { return Promise.reject(" + json.dumps(hata) + "); }\n"
           + _ic("kaydet") + "\nkaydet().then(null, function () {});"
           " bitince(function () { return log; });")
    assert _node(kod) == beklenen


@pytest.mark.parametrize("tur_temizle, f_sonra, gizli", [(False, True, False), (True, False, True)])
def test_olustur_soru_sirasinda_isaretlenen_temizle_kutusu_kalir(tur_temizle, f_sonra, gizli):
    """Adım 0 d: soru paneli açıkken "kararları temizle" işaretlendiyse bu tur onu uygulamadı: kutu
    sıfırlanmaz, bayat uyarısı açık kalır. Tur başında işaretliyse (uygulandı) sıfırlanır."""
    f = {"baslik": {"proje": "P"}, "siparis_ozel": [], "onek_duzelt": False,
         "kararlari_temizle": True}
    tur = dict(f, kararlari_temizle=False)                 # ilk soru yanıtında false yapılır
    kod = (_SAHTE + _islev("kopya") + "\n" + _islev("itpAyniForm") + "\n"
           + "var e = { f: " + json.dumps(f) + ", tur: { form: " + json.dumps(tur)
           + ", sorulan: [], temizle: " + json.dumps(tur_temizle) + " }, cevap: false };\n"
           "function istek() { return Promise.resolve({ durum: 'tamam', onizleme: {}, "
           "siparis_ozel: [], onek_duzelt: false, uyarilar: [] }); }\n"
           "bayat.hidden = false;\n"
           + _ic("olustur") + "\nolustur({ anahtar: ['x'], secim: 'a0' });"
           " bitince(function () { return [e.f.kararlari_temizle, bayat.hidden]; });")
    assert _node(kod) == [f_sonra, gizli]


# ── Plan 5d-3: onay, yeni rev, kopya, silme düğmeleri ──
@pytest.mark.parametrize("iso, beklenen", [("2026-12-02", "02.12.2026"), ("", ""), ("2026-1-2", ""),
                                           (None, ""), ("02.12.2026", "")])
def test_iso_tarih_gg_aa_yyyy(iso, beklenen):
    """V-5d3-5 a: tarih seçicinin ISO değeri GG.AA.YYYY'ye çevrilir (sunucu yine denetler)."""
    kod = (_islev("isoGAY") + "\nprocess.stdout.write(JSON.stringify(isoGAY(" + json.dumps(iso) + ")));")
    assert _node(kod) == beklenen


def test_bugun_iso_tarih_seciciye_uyar():
    kod = (_islev("bugunISO") + "\n" + _islev("isoGAY")
           + "\nprocess.stdout.write(JSON.stringify(isoGAY(bugunISO())));")
    assert re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", _node(kod))


@pytest.mark.parametrize("onay, beklenen_cagri, sonuc", [(True, 2, {"surum": 5}), (False, 1, None)])
def test_onay_aktarim_farki_sorusu_confirm_ile_cevaplanir(onay, beklenen_cagri, sonuc):
    """V-K-4 tablette: sunucu soru dönerse kullanıcıya sorulur; Evet ise aynı istek cevapla yinelenir,
    Hayır ise hiçbir şey yazılmaz (ikinci istek yok)."""
    kod = ("var cagrilar = [], window = { confirm: function () { return " + json.dumps(onay) + "; } };\n"
           "function istek(y, yol, g) { cagrilar.push([y, yol, g]);"
           " return Promise.resolve(g.cevap ? { surum: 5 } : { durum: 'soru', soru: { metin: 'm',"
           " anahtar: ['aktarim_farki', '3', '4'] } }); }\n"
           + _islev("itpOnayGonder") + "\nitpOnayGonder({ _id: 3, surum: 4 }, '02.12.2026', 'n')"
           ".then(function (r) { process.stdout.write(JSON.stringify([r, cagrilar])); });")
    r, cagrilar = _node(kod)
    assert r == sonuc and len(cagrilar) == beklenen_cagri
    assert cagrilar[0] == ["POST", "/api/itp/3/onay", {"surum": 4, "tarih": "02.12.2026", "not": "n"}]
    if onay:
        assert cagrilar[1][2]["cevap"] == {"anahtar": ["aktarim_farki", "3", "4"], "secim": "evet"}


def test_sil_istegi_govdeli_surum():
    """Sürüm URL'ye girmez (JSON gövde); kilitli silme tablette yok (V-5d3-2): gerekçe gönderilmez."""
    kod = ("var cagrilar = []; function istek(y, yol, g) { cagrilar.push([y, yol, g]);"
           " return Promise.resolve({ tamam: true }); }\n"
           "function paneliKapat() {} function goster() {} function itpIslemHata() {}\n"
           + _islev("itpSil") + "\nitpSil({ _id: 3, surum: 1 }, {}).then(function () {"
           " process.stdout.write(JSON.stringify(cagrilar)); });")
    assert _node(kod) == [["DELETE", "/api/itp/3", {"surum": 1}]]


def test_detay_dugmeleri_rol_ve_duruma_gore():
    """Detay düğmeleri: onay ve taslak silme yalnız taslakta, yeni rev en son revizyonda; kilitli
    silme tablette yok (V-5d3-2, kod partisi I); taslak silme window.confirm ile (geri alınamaz)."""
    f = _islev("itpIslemDugmeleri")
    assert 'if (d.durum === "taslak")' in f and "if (d.en_yuksek)" in f
    assert "yoneticiMi" not in f and "gerekce" not in f
    assert f.count("window.confirm(") >= 2
    assert "replaceChildren()" in f and "innerHTML" not in f
    assert "itpIslemDugmeleri(d, islem, islemKutu)" in _islev("itpDetay")
    assert "if (d.indirebilir)" in _islev("itpDetay")      # Okuyucu düğme görmez (sunucu yine 403)


@pytest.mark.parametrize("durum, yonetici", [("taslak", False)])
@pytest.mark.parametrize("onay", [False, True])
def test_sil_confirm_hayir_ise_istek_yok(durum, yonetici, onay):
    """Doğrulama DÜŞÜK-3: taslak Sil geri alınamaz; window.confirm Hayır dönerse sunucuya istek
    gitmez (Evet ise tek DELETE gider). Kilitli Sil tablette yok (V-5d3-2)."""
    kod = ("var cagrilar = [], window = { confirm: function () { return " + json.dumps(onay) + "; } };\n"
           "function istek(y, yol, g) { cagrilar.push([y, yol, g]); return Promise.resolve({}); }\n"
           "function t(x) { return x; } function paneliKapat() {} function goster() {}"
           " function itpIslemHata() {}\n"
           "function el(e, s, m) { return { metin: m, cocuk: [], appendChild: function (c) {"
           " this.cocuk.push(c); }, replaceChildren: function () { this.cocuk = []; } }; }\n"
           "function yoneticiMi() { return " + json.dumps(yonetici) + "; }\n"
           "function itpIslemFormu(kutu, baslik, alanlar, dugme, gonder) {"
           " gonder({ gerekce: 'neden' }, {}); }\n"
           + _islev("itpSil") + "\n" + _islev("itpIslemDugmeleri") + "\n"
           "var islem = el('div'), kutu = el('div');\n"
           "itpIslemDugmeleri({ _id: 7, surum: 2, no: 'KP', rev: '0', durum: " + json.dumps(durum)
           + ", en_yuksek: false, rev_sorulur: false }, islem, kutu);\n"
           "islem.cocuk.filter(function (b) { return b.metin === 'Sil'; })[0].onclick();\n"
           "setTimeout(function () { process.stdout.write(JSON.stringify(cagrilar)); }, 0);")
    assert _node(kod) == ([["DELETE", "/api/itp/7", {"surum": 2}]] if onay else [])


@pytest.mark.parametrize("durum, en_yuksek, yonetici, beklenen", [
    ("taslak", True, False, ["Müşteri onayı", "Yeni rev", "Kopyala", "Sil"]),
    ("onayli", True, False, ["Yeni rev", "Kopyala"]),
    ("onayli", True, True, ["Yeni rev", "Kopyala"]),          # V-5d3-2: kilitli Sil yalnız PC'de
    ("revize", False, True, ["Kopyala"]),
    ("revize", False, False, ["Kopyala"])])
def test_detay_dugme_kumesi(durum, en_yuksek, yonetici, beklenen):
    kod = ("function t(x) { return x; }\n"
           "function el(e, s, m) { return { metin: m, cocuk: [], appendChild: function (c) {"
           " this.cocuk.push(c); }, replaceChildren: function () { this.cocuk = []; } }; }\n"
           "function yoneticiMi() { return " + json.dumps(yonetici) + "; }\n"
           + _islev("itpIslemDugmeleri") + "\nvar islem = el('div'), kutu = el('div');\n"
           "itpIslemDugmeleri({ _id: 1, surum: 0, no: 'KP', rev: '0', durum: " + json.dumps(durum)
           + ", en_yuksek: " + json.dumps(en_yuksek) + ", rev_sorulur: false }, islem, kutu);\n"
           "process.stdout.write(JSON.stringify(islem.cocuk.map(function (b) { return b.metin; })));")
    assert _node(kod) == beklenen


# ── Tablet web modernleştirme (legacy-scan, kod partisi A) ──────────
_WEB = Path(__file__).resolve().parent.parent / "tablet" / "web"
_HTML = (_WEB / "index.html").read_text(encoding="utf-8")
_CSS = (_WEB / "style.css").read_text(encoding="utf-8")


def test_appjs_innerhtml_yok_replacechildren_var():
    assert "innerHTML" not in JS
    assert JS.count(".replaceChildren()") >= 19


def test_kopya_structuredclone_kullanir():
    assert "structuredClone(x)" in _islev("kopya")
    assert "JSON.parse" not in _islev("kopya")


def test_sifre_alani_hatirlanmaz():
    m = re.search(r'<input id="giris-sifre"[^>]*>', _HTML)
    assert m and 'autocomplete="off"' in m.group(0)


def test_perde_native_dialog():
    assert re.search(r'<dialog[^>]*id="perde"', _HTML)
    assert "perde.showModal()" in JS and "perde.close()" in JS
    assert "perde.hidden" not in JS
    assert ".perde::backdrop" in _CSS
    assert "=>" not in JS.replace("=>=", "")  # ES5 stili korunur


def test_perde_escape_yerel_kapanisi_onleyip_kaybi_sorar():
    assert re.search(r'perde\.addEventListener\("cancel"', JS)


# ── Fix turu: native dialog köşe durumları ──────────────────────────
_DIALOG = """
var log = [], durum = { form: null };
var perde = { open: false,
  showModal: function () { if (this.open) throw new Error("InvalidStateError"); this.open = true; log.push("show"); },
  close: function () { this.open = false; log.push("close"); } };
var els = {};
var document = { getElementById: function (i) { return els[i] || (els[i] = { textContent: "", focus: function () {},
  appendChild: function () {}, replaceChildren: function () {} }); } };
function kaybiOnayla() { return true; }
"""


def test_paneliac_iki_kez_showmodal_tek_kez():
    kod = (_DIALOG + _islev("paneliAc") + "\npaneliAc('a', {}); paneliAc('b', {});"
           "\nprocess.stdout.write(JSON.stringify(log));")
    assert _node(kod) == ["show"]


def test_yerel_kapanista_form_temizlenir_ve_kapaninca_bir_kez():
    kod = (_DIALOG + _islev("perdeTemizle") + "\n" + _islev("paneliKapat") + "\n" + _islev("perdeKapandi") + "\n"
           "var n = 0; perde.open = true; durum.form = { kapaninca: function () { n++; } };\n"
           "perde.open = false; perdeKapandi();      /* yerel kapanış (ikinci Escape) */\n"
           "var a = [n, durum.form];\n"
           "durum.form = { kapaninca: function () { n++; } }; perde.open = true;\n"
           "paneliKapat(); perdeKapandi();           /* paneliKapat + gelen close olayı: tekrar çalışmaz */\n"
           "durum.form = { kapaninca: function () { n += 10; } }; perde.open = true; /* yeniden açıldı */\n"
           "perdeKapandi();                          /* açıkken close olayı: dokunmaz */\n"
           "process.stdout.write(JSON.stringify([a, n, durum.form !== null]));")
    assert _node(kod) == [[1, None], 2, True]


@pytest.mark.parametrize("acik", [True, False])
def test_escape_acikken_preventdefault_ve_kayip_onayina_gider(acik):
    kod = (_DIALOG + _islev("escTusu") + "\nvar pd = 0, istek = 0;"
           "function paneliKapatIste() { istek++; }\nperde.open = " + json.dumps(acik) + ";\n"
           "escTusu({ key: 'Escape', preventDefault: function () { pd++; } });\n"
           "escTusu({ key: 'a', preventDefault: function () { pd += 100; } });\n"
           "process.stdout.write(JSON.stringify([pd, istek]));")
    assert _node(kod) == ([1, 1] if acik else [0, 1])


def test_cancel_olayi_preventdefault_eder():
    assert re.search(r'perde\.addEventListener\("cancel", function \(e\) \{ e\.preventDefault\(\); \}\)', JS)
    assert 'perde.addEventListener("close", perdeKapandi)' in JS
    assert 'document.addEventListener("keydown", escTusu)' in JS


def test_oturum_kapaninca_acik_panel_kapanir_onay_sormadan():
    f = _islev("oturumKapandi")
    assert "durum.form = null; paneliKapat();" in f
    kod = (_DIALOG + _islev("oturumKapandi") + "\nvar sordu = 0;\n"
           "function kaybiOnayla() { sordu++; return false; }\n"
           "function yoneticiYoklamaDurdur() {} function depo() {} function t(x) { return x; } var cevrimdisi = { nesil: 0 };\n"
           "function girisGoster() { log.push('giris'); }\n"
           + _islev("perdeTemizle") + "\n" + _islev("paneliKapat") + "\n"
           "durum.onbellek = {}; perde.open = true; var k = 0; durum.form = { kapaninca: function () { k++; } };\n"
           "oturumKapandi();\nprocess.stdout.write(JSON.stringify([log, sordu, perde.open, k, durum.form]));")
    assert _node(kod) == [["close", "giris"], 0, False, 0, None]   # form atılır: kapaninca (liste tazeleme) çalışmaz

# ── kod partisi B bağımsız inceleme (2026-12-04) ──
_SAHTE_DOM = r"""
function el(etiket, sinif, metin) {
  var e = { etiket: etiket, className: sinif || "", textContent: metin === undefined ? "" : metin, cocuk: [],
    appendChild: function (c) { this.cocuk.push(c); return c; },
    querySelector: function (s) { return this.cocuk.filter(function (c) { return c.etiket === s; })[0]; } };
  return e;
}
function t(x, a) { return String(x).replace(/\{(\w+)\}/g, function (m, k) { return a && k in a ? a[k] : m; }); }
var DIL = "tr", KATALOG = {};
"""


def _metin_kodu(dil, deger):
    return (_SAHTE_DOM + "\n".join(_islev(a) for a in ("sayiOku", "sayiGoster", "sayiKurali", "itpMetin"))
            + "\nvar k = itpMetin('D', " + json.dumps(deger) + ", function () {}, 'ondalik', { dil: "
            + json.dumps(dil) + ", birim: 'mm' });\nvar g = k.querySelector('input'), s = k.cocuk[2];\n")


@pytest.mark.parametrize("x, dil, beklenen", [(1500, "tr", "1500"), (1.5, "tr", "1,5"), (7.925, "en", "7.925"),
                                              (0.12345, "tr", "0,1235"), (-0.00001, "en", "0"),
                                              (12000, "en", "12000")])
def test_sayi_goster_python_sayi_goster_gibi(x, dil, beklenen):
    """ORTA-1: okunan değer gösterimi (SA.sayi_goster ile aynı: en çok 4 ondalık, binliksiz)."""
    from app.itp import sayisal_arayuz as SA
    assert SA.sayi_goster(x, dil) == beklenen
    kod = (_islev("sayiGoster") + "\nprocess.stdout.write(JSON.stringify(sayiGoster(" + json.dumps(x) + ", "
           + json.dumps(dil) + ")));")
    assert _node(kod) == beklenen


@pytest.mark.parametrize("dil, metin, beklenen, hata", [
    ("tr", "1.500", "= 1500 mm", False), ("tr", "7,925", "= 7,925 mm", False),
    ("en", "12,000", "= 12000 mm", False), ("tr", "1.5", "'1.5' sayı olarak okunamadı", True),
    ("en", "", "", False)])
def test_itp_metin_okunan_deger_satiri(dil, metin, beklenen, hata):
    """ORTA-1 (V-5c4c-5): sayı alanının altında okunan değer canlı gösterilir ("= 1500 mm"); okunamayan
    yazım kırmızı hata. Okuma formun sayı diliyle (arayüz dili TR olsa da)."""
    kod = (_metin_kodu(dil, "") + "g.value = " + json.dumps(metin) + "; g.oninput();\n"
           "process.stdout.write(JSON.stringify([s.textContent, s.className]));")
    metin_, sinif = _node(kod)
    assert metin_.startswith(beklenen) if hata else metin_ == beklenen
    assert ("okunan" not in sinif) is hata


def test_itp_metin_yuklenen_deger_hemen_okunur():
    """Yüklenen formdaki değerin okunan hâli de görünür (1000 kat kayma alan açılır açılmaz fark edilir)."""
    assert _node(_metin_kodu("tr", "7,925") + "process.stdout.write(JSON.stringify(s.textContent));") \
        == "= 7,925 mm"


def test_sayi_goster_js_python_ile_ayni_tablo(tmp_path):
    """Yeniden inceleme DÜŞÜK-2: yarımda yukarı ondalık yuvarlama (excel_round), üstel gösterim yok;
    gösterilemeyecek kadar büyük değer iki tarafta da gösterilmez (Python ValueError, JS null)."""
    import random
    from app.itp import sayisal_arayuz as SA
    random.seed(11)
    xs = [2.00005, -2.00005, 0.00005, 1e21, -1e21, 1.23456789012345e20, 9.99999999999999e21, 1e22, 0.1 + 0.2,
          1 / 3, 1234.56785, 0.0, -0.0, 5e-324, 123456789.00005, 999999.99995]
    xs += [round(random.uniform(-1e4, 1e4), random.randint(0, 7)) for _ in range(400)]
    xs += [10 ** random.uniform(-6, 21.9) * random.choice([1, -1]) for _ in range(400)]
    girdiler = [[x, d] for x in xs for d in ("tr", "en")]
    beklenen = []
    for x, d in girdiler:
        try:
            beklenen.append(SA.sayi_goster(x, d))
        except ValueError:
            beklenen.append(None)
    betik = tmp_path / "goster.js"           # tablo komut satırına sığmaz (Windows sınırı): dosyadan
    betik.write_text(_islev("sayiGoster") + "\nvar g = " + json.dumps(girdiler) + ";\nprocess.stdout.write("
                     "JSON.stringify(g.map(function (x) { return sayiGoster(x[0], x[1]); })));", encoding="utf-8")
    js = _node("require(" + json.dumps(str(betik)) + ");")
    farklar = [(g, b, j) for g, b, j in zip(girdiler, beklenen, js) if b != j]
    assert not farklar, farklar[:10]


def test_kalem_sayi_alani_formun_diliyle_okunur():
    """Yeniden inceleme DÜŞÜK-3: arayüz EN, form TR yazımlı: "7,925" kırmızı değil "= 7,925 mm" (çağrı yerinde
    formun dili verilmezse arayüz diliyle okunup kırmızı olurdu)."""
    kod = (_SAHTE_DOM + "DIL = 'en';\n"
           + "\n".join(_islev(a) for a in ("sayiOku", "sayiGoster", "sayiKurali", "itpMetin", "itpSayiAlani"))
           + "\nvar k = itpSayiAlani('t (mm)', '7,925', function () {}, 'mm', { sayi_dili: 'tr' });\n"
           "process.stdout.write(JSON.stringify([k.cocuk[2].textContent, k.cocuk[2].className]));")
    assert _node(kod) == ["= 7,925 mm", "form-mesaj okunan"]
    govde = _ic("formCiz")
    # kod partisi G (Plan 7 G10): DIN kaleminde DN alanı üçüncü sayı alanı; o da formun dilini (f) alır
    assert govde.count("itpSayiAlani(") == 3 and '"ondalik"' not in govde
    assert govde.count(", f)") >= 3
    assert "itpSayiAlani(" in _ic("soruGoster")


def test_form_sayi_dili_tasinir_ve_form_okumasi_isterken_gonderilir():
    """YÜKSEK-2: form sayılarının yazıldığı dil formla gider (sunucu onunla okur); form okuması bu dili
    ister. Boş form arayüz dilinde; «Kendi değerim» alanları formun diliyle denetlenir."""
    m = re.search(r"var ITP_FORM_ALANLARI = \[(.*?)\];", JS, re.S)
    assert '"sayi_dili"' in m.group(1)
    kod = (_islev("bugunGAY") + "\nvar DIL = 'en', ITP_BASLIK_FORM = [];\n" + _islev("itpBosKalem") + "\n"
           + _islev("itpBosForm") + "\nprocess.stdout.write(JSON.stringify(itpBosForm({ sablonlar: [{ id: 'x' }],"
           " psl: [['PSL 2']], kaliteler: { 'PSL 2': ['X65M'] }, amaclar: [['a']], dis_kaplamalar: [['c']],"
           " ic_kaplamalar: [['c']] }).sayi_dili));")
    assert _node(kod) == "en"
    assert JS.count('"/form?sayi_dili="') >= 3
    assert "itpSayiAlani(" in _ic("soruGoster")      # «Kendi değerim» da formun diliyle


def test_kaydet_sonrasi_form_formun_diliyle_istenir():
    kod = (_SAHTE + "var DIL = 'en', yollar = [];\nvar e = { id: 3, surum: 1, f: { sayi_dili: 'tr' } };\n"
           "function istek() { return Promise.resolve({ surum: 2 }); }\n"
           "function getir(y) { yollar.push(y); return Promise.reject({ tur: 'ag' }); }\n"
           + _ic("kaydet") + "\nkaydet().then(null, function () {});"
           " bitince(function () { return yollar; });")
    assert _node(kod) == ["/api/itp/3/form?sayi_dili=tr"]


# ── Kod partisi I, V-ON-13: tablette hücre düzeltme ─────────────────
_DOM_AGAC = r"""
function el(etiket, sinif, metin) {
  return { etiket: etiket, className: sinif || "", textContent: metin === undefined ? "" : metin, cocuk: [],
    value: "", hidden: false, disabled: false, checked: false,
    appendChild: function (c) { this.cocuk.push(c); return c; },
    replaceChildren: function () { this.cocuk = []; } };
}
function bul(k, f) {
  if (f(k)) return k;
  for (var i = 0; i < (k.cocuk || []).length; i++) { var x = bul(k.cocuk[i], f); if (x) return x; }
  return null;
}
function t(x) { return x; }
"""


def test_hucre_duzelt_dugmesi_yalniz_duzeltme_bilgili_satirda():
    """V-ON-13: «Hücreyi düzelt» düğmesi yalnız düzenleyicinin önizlemesinde (satırda düzeltme bilgisi
    varsa; detay önizlemesinde ve uygulanmaz satırda yok)."""
    f = _islev("itpSatir")
    assert "if (duzelt && s.duzeltme)" in f and 't("Hücreyi düzelt")' in f
    assert "itpOnizleme(onizleme, { onizleme: r.onizleme }, " in _islev("itpEditor")


def test_hucre_duzelt_formu():
    s = {"duzeltme": {"kabul": {"ilk": "İlk kabul", "mevcut": None},
                      "denetim_ucuncu": {"ilk": "W", "mevcut": ""}}}
    o = {"duzeltme_sutunlari": [["kabul", "kabul kriteri"], ["denetim_ucuncu", "3rd Party"]],
         "kod_ipucu": "ipucu", "denetim_sutunlari": ["denetim_ucuncu", "denetim_musteri"]}
    kod = (_DOM_AGAC + _islev("itpDuzeltFormu") + "\nvar S = " + json.dumps(s) + ", O = " + json.dumps(o)
           + r""";
var kutu = el("div"), cagri = [], sonuc = {};
itpDuzeltFormu(kutu, S, O, function (c, m, y) { cagri.push([c, m, y]); return Promise.resolve(false); });
function tur(x) { return bul(kutu, function (k) { return k.etiket === x; }); }
function dug(ad) { return bul(kutu, function (k) { return k.etiket === "button" && k.textContent === ad; }); }
var sec = tur("select"), alan = tur("textarea"), yok = tur("input");
var yokSatir = bul(kutu, function (k) { return k.cocuk && k.cocuk.indexOf(yok) >= 0; });
sonuc.ilk = [sec.value, alan.value, yokSatir.hidden, dug("Düzeltmeyi kaldır").hidden];
alan.value = "Yeni"; dug("Uygula").onclick();
sec.value = "denetim_ucuncu"; sec.onchange();
sonuc.denetim = [alan.value, yok.checked, yokSatir.hidden, alan.disabled, dug("Düzeltmeyi kaldır").hidden];
dug("Uygula").onclick(); dug("Düzeltmeyi kaldır").onclick();
dug("Vazgeç").onclick();
setTimeout(function () { sonuc.cagri = cagri; sonuc.bos = kutu.cocuk.length === 0;
  process.stdout.write(JSON.stringify(sonuc)); }, 30);""")
    r = _node(kod)
    assert r["ilk"] == ["kabul", "İlk kabul", True, True]          # önceki düzeltme yok: ilk metin
    assert r["denetim"] == ["", True, False, True, False]         # açık «Denetim yok» düzeltmesi
    assert r["cagri"] == [["kabul", "Yeni", False], ["denetim_ucuncu", "", True],
                          ["denetim_ucuncu", None, False]]
    assert r["bos"]


@pytest.mark.parametrize("guncel, istek_, oldu, beklenen_log, beklenen_oz, sonuc", [
    (False, None, None, [], ["eski"], False),                                     # önce Oluştur
    (True, {"siparis_ozel": ["yeni"]}, True, ["duzelt", "degisti", "olustur"], ["yeni"], True),
    (True, {"siparis_ozel": ["yeni"]}, False, ["duzelt", "degisti", "olustur", "degisti"], ["eski"], False),
    (True, {"hata": "sunucu"}, None, ["duzelt"], ["eski"], False),                # 400: mesaj
    (True, {"siparis_ozel": ["eski"]}, None, ["duzelt"], ["eski"], True),         # değişiklik yok
])
def test_duzelt_istegi(guncel, istek_, oldu, beklenen_log, beklenen_oz, sonuc):
    """V-ON-13: düzeltme yalnız güncel önizlemede; başarıda siparis_ozel değişir ve Oluştur yeniden
    çalışır; Oluştur hata verirse düzeltme geri alınır; sunucu hatası mesajda."""
    yanit = ("Promise.reject({ tur: 'sunucu', kod: 400, mesaj: 'geçersiz' })" if "hata" in istek_
             else "Promise.resolve(" + json.dumps(istek_) + ")") if istek_ else "null"
    kod = (_SAHTE + "var e = { guncel: " + json.dumps(guncel) + ", tur: null, f: { siparis_ozel: ['eski'] } };\n"
           "function kopya(x) { return JSON.parse(JSON.stringify(x)); }\n"
           "function degisti() { e.guncel = false; log.push('degisti'); }\n"
           "function istek(y, yol, g) { log.push(yol.split('/').pop()); return " + yanit + "; }\n"
           "function olustur() { log.push('olustur'); return Promise.resolve(" + json.dumps(oldu) + "); }\n"
           + _ic("duzeltIste") + "\nvar m = {}, r = null;"
           " duzeltIste([0, 1], 'kabul', 'x', false, m).then(function (x) { r = x; });"
           " bitince(function () { return [log, e.f.siparis_ozel, r, !!m.textContent]; });")
    log, oz, r, mesajli = _node(kod)
    assert (log, oz, r) == (beklenen_log, beklenen_oz, sonuc)
    assert mesajli == (not sonuc and beklenen_log != ["duzelt", "degisti", "olustur", "degisti"])


# ── Kod partisi I: sayfa önizlemesi (V-5d2-7 = V-ON-14, V-ON-10, V-ON-11, V-ON-2) ─────
_DOM_SAYFA = r"""
function el(etiket, sinif, metin) {
  return { etiket: etiket, className: sinif || "", textContent: metin === undefined ? "" : metin, cocuk: [],
    style: {}, rowSpan: 1, colSpan: 1,
    appendChild: function (c) { this.cocuk.push(c); return c; },
    replaceChildren: function (c) { this.cocuk = c ? [c] : []; this.textContent = ""; } };
}
function t(x) { return x; }
"""


def test_sayfa_ciz_birlesim_bicim_logo():
    """Hücre modeli tablo olarak çizilir: birleşim, kalın, dolgu (yalnız 6 haneli onaltılık), hizalama,
    sütun genişliği; logo yalnız data:image URL ise img (V-ON-2 b)."""
    sayfa = {"ad": "ITP", "genislikler": [50, 70, 30],
             "satirlar": [[{"c": 1, "s": 2}, {"c": 3, "m": "Rev", "k": True, "d": "1F4E79", "h": "center"}],
                          [{"c": 1, "m": "a\nb", "a": 2, "d": "red;x"}, {"c": 2}, {"c": 3}],
                          [{"c": 2, "m": "son", "h": "sol"}, {"c": 3}]],
             "logo": {"r": 1, "c": 1, "src": "data:image/png;base64,QUJD", "g": 100, "y": 25}}
    kod = (_DOM_SAYFA + "var ITP_LOGO_URL = " + re.search(r"^var ITP_LOGO_URL = (.*);$", JS, re.M).group(1)
           + ";\n" + _islev("itpSayfaCiz") + "\nvar S = " + json.dumps(sayfa) + r""";
function oz(s) {
  var tablo = itpSayfaCiz(s).cocuk[0], cg = tablo.cocuk[0], tb = tablo.cocuk[1];
  return { gen: cg.cocuk.map(function (c) { return c.style.width; }), top: tablo.style.width,
    satir: tb.cocuk.map(function (tr) { return tr.cocuk.map(function (td) {
      var img = td.cocuk[0];
      return [td.textContent, td.rowSpan, td.colSpan, td.style.fontWeight || "", td.style.backgroundColor || "",
              td.style.textAlign || "", img ? [img.etiket, img.src, img.width, img.height] : null]; }); }) };
}
var a = oz(S); S.logo.src = "javascript:alert(1)"; var b = oz(S);
S.logo.src = "data:image/svg+xml;base64,PHN2Zy8+"; var c = oz(S);
process.stdout.write(JSON.stringify([a, b.satir[0][0][6], c.satir[0][0][6]]));""")
    a, kotu_logo, svg_logo = _node(kod)
    assert a["gen"] == ["50px", "70px", "30px"] and a["top"] == "150px"
    assert a["satir"][0] == [["", 1, 2, "", "", "", ["img", "data:image/png;base64,QUJD", 100, 25]],
                             ["Rev", 1, 1, "700", "#1F4E79", "center", None]]
    assert a["satir"][1][0] == ["a\nb", 2, 1, "", "", "", None]      # geçersiz dolgu yazılmaz
    assert a["satir"][2][0][5] == ""                                 # bilinmeyen hizalama yok sayılır
    assert kotu_logo is None
    assert svg_logo is None                                          # data:image/svg+xml reddedilir


def test_sayfa_yoksa_hata_ve_kart_onizlemesi():
    """Sayfa üretilemezse hata kutusu + kart önizlemesi (sessiz boş yok); detay ekranı sayfa
    önizlemesine geçti (V-ON-14), kalem tablosu ve kart önizlemesi yalnız yedek."""
    f = _islev("itpSayfalar")
    assert "if (!d.sayfalar)" in f and "d.sayfa_hatasi" in f and "return false;" in f
    detay = _islev("itpDetay")
    assert "if (!itpSayfalar(g, d)) itpOnizleme(g, d);" in detay
    assert "ITP_KALEM" not in JS


@pytest.mark.parametrize("depodaki, hata, beklenen", [
    ("onizleme", False, "onizleme"), ("form", False, "form"), (None, False, "form"), ("x", False, "form"),
    ("onizleme", True, "form")])
def test_gorunum_secimi_hatirlanir(depodaki, hata, beklenen):
    """V-ON-10: dikey konumdaki Form / Önizleme seçimi localStorage itp_gorunum'da; erişilemezse Form."""
    kod = ("var yazilan = [], window = { localStorage: { getItem: function (k) { "
           + ("throw new Error('x');" if hata else "return k === 'itp_gorunum' ? " + json.dumps(depodaki) + " : null;")
           + " }, setItem: function (k, v) { " + ("throw new Error('x');" if hata else "yazilan.push([k, v]);")
           + " } } };\n" + _islev("itpGorunumOku") + "\n" + _islev("itpGorunumYaz")
           + "\nvar o = itpGorunumOku(); itpGorunumYaz('onizleme');"
           " process.stdout.write(JSON.stringify([o, yazilan]));")
    o, yazilan = _node(kod)
    assert o == beklenen and yazilan == ([] if hata else [["itp_gorunum", "onizleme"]])


@pytest.mark.parametrize("v, guncel, tur, olustur_", [
    ("onizleme", False, None, True), ("onizleme", True, None, False), ("form", False, None, False),
    ("onizleme", False, {"x": 1}, False)])
def test_onizlemeye_gecince_guncel_degilse_olustur(v, guncel, tur, olustur_):
    """V-ON-11: Önizleme görünümüne geçince güncel değilse bir kez otomatik Oluştur (soru açıksa yok)."""
    kod = (_SAHTE + "var attr = {}, e = { guncel: " + json.dumps(guncel) + ", tur: " + json.dumps(tur) + " };\n"
           "var g = { setAttribute: function (k, x) { attr[k] = x; } };\n"
           "var bForm = { setAttribute: function () {} }, bOniz = { setAttribute: function () {} },"
           " bOlustur = { disabled: false };\n"
           "function itpGorunumYaz(x) { log.push('yaz:' + x); }\n"
           "function olustur() { log.push('olustur'); return Promise.resolve(true); }\n"
           + _ic("gorunum") + "\ngorunum(" + json.dumps(v) + ");"
           " bitince(function () { return [attr['data-gorunum'], log]; });")
    a, log = _node(kod)
    assert a == v and log == ["yaz:" + v] + (["olustur"] if olustur_ else [])


def test_yatay_yan_yana_dikey_gecis_css():
    """V-ON-10: yatay konumda Form ve Önizleme yan yana, dikeyde geçiş düğmesi; döndürünce anında
    (orientation media query, JS dinleyicisi yok)."""
    css = (Path(__file__).resolve().parent.parent / "tablet" / "web" / "style.css").read_text(encoding="utf-8")
    yatay = css[css.index("@media (orientation: landscape)"):]
    assert ".itp-panes" in yatay[:400] and "grid-template-columns" in yatay[:400]
    dikey = css[css.index("@media (orientation: portrait)"):]
    assert 'data-gorunum="onizleme"] .itp-form-panesi' in dikey[:500]
    f = _islev("itpEditor")
    assert 'g.setAttribute("data-gorunum", itpGorunumOku())' in f
    assert "bOniz.onclick" in f and "bForm.onclick" in f


def test_sinifsiz_dugme_tema_zemini_alir():
    """Sınıfsız düğmeler (Hücreyi düzelt, Vazgeç, Form/Önizleme) tarayıcının açık gri zeminini almasın:
    koyu temada açık yazı okunmuyordu (2026-12-14 tablet ekran görüntüleri)."""
    assert 'el("button", null' in JS
    m = re.search(r"button:not\(\[class\]\)\s*\{([^}]*)\}", _CSS)
    assert m and "background: var(--yuzey2)" in m.group(1) and "border:" in m.group(1)



def test_sayfa_onizlemesinde_satira_dokununca_duzeltme_acilir():
    """2026-12-15: düzenleyicide sayfa önizlemesinin aktivite satırına dokunmak o satırın «Hücreyi
    düzelt» formunu açar (sayfa.hedefler [ilk, son, bölüm, satır]); hedef dışı satır ve detay ekranı
    (dokun verilmez) tıklanmaz."""
    kod = r"""
    function Oge(e) { this.tagName = e; this.children = []; this.style = {}; this.className = ""; this.onclick = null; }
    Oge.prototype.appendChild = function (c) { this.children.push(c); return c; };
    Oge.prototype.replaceChildren = function () { this.children = []; };
    var document = { createElement: function (e) { return new Oge(e); } };
    var ITP_LOGO_URL = /^$/;
    """ + _islev("el") + _islev("itpSayfaCiz") + r"""
    var sayfa = { genislikler: [10, 10], logo: null, hedefler: [[2, 3, 0, 1], [4, 4, 1, 0]],
      satirlar: [[{c: 1, m: "baslik"}], [{c: 1, m: "a"}], [{c: 1, m: "b"}], [{c: 1, m: "c"}], [{c: 1, m: "lejant"}]] };
    var cagri = [];
    var trs = itpSayfaCiz(sayfa, function (bi, si) { cagri.push([bi, si]); }).children[0].children[1].children;
    trs.forEach(function (tr) { if (tr.onclick) tr.onclick(); });
    var detay = itpSayfaCiz(sayfa).children[0].children[1].children;
    console.log(JSON.stringify({ cagri: cagri, sinif: trs.map(function (x) { return x.className; }),
      detay: detay.filter(function (x) { return x.onclick; }).length }));
    """
    r = _node(kod)
    assert r["cagri"] == [[0, 1], [0, 1], [1, 0]]
    assert r["sinif"] == ["", "itp-hedef", "itp-hedef", "itp-hedef", ""]
    assert r["detay"] == 0


def test_duzenleyici_sayfa_dokunusunu_kart_duzeltmesine_baglar():
    olustur = _islev("itpEditor")
    assert "var duzeltAc = itpOnizleme(" in olustur
    assert "itpSayfalar(sayfa, r, function (bi, si) { var f = duzeltAc[bi + \",\" + si]; if (f) f(); });" in olustur
    assert "return ac;" in _islev("itpOnizleme") and "kart.duzeltAc" in _islev("itpSatir")
