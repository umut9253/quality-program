# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Tablet APK 0.3 çevrimdışı kopya (spec 2026-12-15-tablet-cevrimdisi-okuma-design.md): Java kaynak
düzeyi denetimleri. Java için birim test düzeni yok (Gradle'sız derleme); davranış cihaz yoklaması
(Bağlantı ayarları > Çevrimdışı yoklaması) ve elle testle doğrulanır. Burada iki tarafın
(Java ↔ app/sunucu.py, Java ↔ tablet/web) aynı kaldığı ve tasarımdaki parametreler denetlenir."""
import re
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
sys.path.insert(0, str(KOK / "tools"))
import apk_derle  # noqa: E402
from app import sunucu  # noqa: E402

SRC = KOK / "tablet" / "android" / "src" / "com" / "kalite" / "tablet"


def _java(ad):
    return (SRC / ad).read_text(encoding="utf-8")


def test_kabuk_guvenlik_basliklari_sunucu_ile_ayni_metin():
    ciftler = re.findall(r'BASLIKLAR\.put\("([^"]+)", "([^"]*)"\);', _java("Kabuk.java"))
    assert ciftler == [tuple(x) for x in sunucu.GUVENLIK_BASLIKLARI]


def test_kabuk_dosya_listesi_tablet_web_ile_ayni():
    m = re.search(r"DOSYALAR = Arrays\.asList\(([^)]*)\)", _java("Kabuk.java"))
    assert m
    assert sorted(re.findall(r'"([^"]+)"', m.group(1))) == sorted(
        p.name for p in (KOK / "tablet" / "web").iterdir())


def test_kabuk_indirmesi_sabitli_zaman_asimli_ve_yalniz_bu_baglanti():
    j = _java("Kabuk.java")
    for parca in ("Pin.SHA256", "b.setSSLSocketFactory(", "b.setHostnameVerifier(", "ZAMAN_ASIMI = 4000",
                  "setConnectTimeout(ZAMAN_ASIMI)", "setReadTimeout(ZAMAN_ASIMI)", "getResponseCode() != 200"):
        assert parca in j, parca
    assert "HttpsURLConnection.setDefault" not in j        # genel varsayılan değişmez


def test_ana_belge_istegi_kabuga_yonlenir():
    m = _java("MainActivity.java")
    for parca in ("shouldInterceptRequest", "r.isForMainFrame()", "Kabuk.indir(", "Kabuk.ULASILAMADI",
                  "public boolean cevrimdisi()"):
        assert parca in m, parca


def test_apk_surumu_0_3_1():
    assert (apk_derle.SURUM_KODU, apk_derle.SURUM_ADI) == (4, "0.3.1")


def test_kabuk_ad_dogrulayici_yalniz_ayarlardaki_sunucu():
    # Huawei taraması (0.3): her adı kabul eden HostnameVerifier işaretlendi; yalnız ayarlardaki ad
    j = _java("Kabuk.java")
    assert "HER_AD" not in j and not re.search(r"verify\([^)]*\)\s*\{\s*return true;", j)
    assert "equalsIgnoreCase(" in j and "getHost()" in j
    # Güven yöneticisinde sessiz kabul yolu yok: pin tutmazsa her zaman atar
    guven = j[j.index("public void checkServerTrusted("):j.index("getAcceptedIssuers")]
    assert "throw new CertificateException" in guven and "return" not in guven


def test_kabuk_indirmesi_sirali_ve_adres_degisimine_karsi_korumali():
    j = _java("Kabuk.java")
    indir = j[j.index("static int indir("):j.index("private static int hepsiniIndir(")]
    assert "synchronized (INDIRME)" in indir and "synchronized (KILIT)" in indir
    assert "!adres.equals(sunucu)" in indir                       # eski adresin indirmesi yazamaz
    assert "eski.renameTo(klasor)" in indir.split("hepsiniIndir")[0]   # yarım kalan değiştirme onarılır
    temizle = j[j.index("static void temizle("):]
    assert "synchronized (KILIT)" in temizle and "adres = " in temizle


def test_sar_kalici_gecersiz_anahtari_yeniden_uretir():
    a = _java("Anahtar.java")
    sar = a[a.index("static String sar("):a.index("static byte[] ac(")]
    for parca in ("Cipher.DECRYPT_MODE", "catch (KeyPermanentlyInvalidatedException", "deleteEntry(takma)",
                  "catch (UserNotAuthenticatedException", "uret(takma)"):
        assert parca in sar, parca


def test_yeniden_yuklemede_bekleyen_yoklama_temizlenir_ve_bildirilir():
    m = _java("MainActivity.java")
    devam = m[m.index("protected void onResume()"):m.index("private boolean ayniKaynak(")]
    yukle = devam[devam.index("hataEkrani) {"):devam.index("} else if (yoklamaIste)")]
    assert "yoklamaIste = false" in yukle and "Toast.makeText" in yukle
    istek = m[m.index("private void kilitliAc("):m.index("protected void onActivityResult(")]
    # Bekleyen istek varken sonHata silinmez (önceki isteğin nedeni kaybolmaz)
    assert istek.index("bekleyenSonuc != null") < istek.index("sonHata = null")


def test_keystore_anahtar_parametreleri_spec_4_1a():
    a = _java("Anahtar.java")
    for parca in ('TAKMA = "kalite_cevrimdisi"', "setKeySize(2048)", "ENCRYPTION_PADDING_RSA_OAEP",
                  "DIGEST_SHA256", '"SHA-256", "MGF1", MGF1ParameterSpec.SHA1',
                  "setUserAuthenticationRequired(true)", "setUserAuthenticationValidityDurationSeconds(30)",
                  "X509EncodedKeySpec", "isInsideSecureHardware()"):
        assert parca in a, parca
    # Süre geçerlilikli anahtarda Android bunu uygulamaz; yanlış güvence vermesin (spec §4.1a)
    assert "setInvalidatedByBiometricEnrollment" not in a


def test_kopru_kilit_ve_anahtar_arayuzu():
    m = _java("MainActivity.java")
    for parca in ("public boolean kilitVar()", "isDeviceSecure()", "public String anahtarSar(String dekB64)",
                  "public void anahtarAc(final String sariliB64)", "createConfirmDeviceCredentialIntent",
                  "startActivityForResult(i, KILIT_ISTEK)", "KeyPermanentlyInvalidatedException",
                  '"erisimSonucu("', "public void yoklamaSonucu(final String json)"):
        assert parca in m, parca


def test_anahtar_acma_her_seferinde_kilit_ekrani_sorar():
    # Son 30 sn içinde kilit açılmış olsa da sessiz açma yok: Anahtar.ac yalnız kilit ekranı RESULT_OK dönüşünde
    m = _java("MainActivity.java")
    istek = m[m.index("private void kilitliAc("):m.index("protected void onActivityResult(")]
    assert "createConfirmDeviceCredentialIntent" in istek and "Anahtar.ac(" not in istek
    assert m.count("Anahtar.ac(") == 1 and m.count("kilitDogrulandi(") == 2
    donus = m[m.index("protected void onActivityResult("):m.index("private void kilitDogrulandi(")]
    assert "RESULT_OK) kilitDogrulandi(" in donus


def test_kopru_durumlari_app_js_ile_ayni_kume():
    durumlar = set(re.findall(r'bitti\("(\w+)"', _java("MainActivity.java")))
    assert durumlar == {"tamam", "iptal", "gecersiz", "kilitYok", "hata"}


def test_adres_degisince_kabuk_depo_ve_anahtar_silinir():
    a = _java("AyarlarActivity.java")
    govde = a[a.index("private void kaydet()"):]
    for parca in ('Kabuk.temizle(new File(getFilesDir(), "kabuk"), a)', "WebStorage.getInstance().deleteAllData()",
                  "Anahtar.sil(Anahtar.TAKMA)"):
        assert parca in govde, parca


def test_cihaz_yoklamasi_tasarim_5_maddelerini_dener():
    y = _java("Yoklama.java")
    for parca in ("isSecureContext", "'AES-GCM'", "indexedDB.open", "CompressionStream", "DecompressionStream",
                  "sessionStorage", "/api/katalog", "Erisim.cevrimdisi()", "Erisim.yoklamaSonucu"):
        assert parca in y, parca
    m = _java("MainActivity.java")
    for parca in ("evaluateJavascript(Yoklama.JS", "Anahtar.donanimda(Anahtar.YOKLAMA)", "Build.VERSION.SDK_INT",
                  "Build.MANUFACTURER", "Anahtar.sil(Anahtar.YOKLAMA)", '"Kopyala"', "ClipboardManager"):
        assert parca in m, parca
    assert "MainActivity.yoklamaIste = true" in _java("AyarlarActivity.java")
