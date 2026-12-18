/* © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved. */
package com.kalite.tablet;

import android.webkit.WebResourceResponse;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URL;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import javax.net.ssl.HostnameVerifier;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSession;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/** Arayüz kabuğunun (tablet/web) son kopyası: sunucuya ulaşılamayınca WebView'e buradan verilir
 *  (spec 2026-12-15 §4.1). İndirme yalnız Pin.SHA256 sertifikasıyla ve yalnız bu bağlantıda;
 *  genel SSL varsayılanları değişmez. */
final class Kabuk {
    static final List<String> DOSYALAR = Arrays.asList("index.html", "app.js", "style.css");
    static final int TAMAM = 0, ULASILAMADI = 1, SERTIFIKA = 2, HATA = 3;
    /** app/sunucu.py GUVENLIK_BASLIKLARI ile aynı metin (tests/test_tablet_cevrimdisi_java.py denetler). */
    static final Map<String, String> BASLIKLAR = new LinkedHashMap<String, String>();
    static {
        BASLIKLAR.put("X-Content-Type-Options", "nosniff");
        BASLIKLAR.put("X-Frame-Options", "DENY");
        BASLIKLAR.put("Referrer-Policy", "no-referrer");
        BASLIKLAR.put("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; form-action 'none'; base-uri 'none'; require-trusted-types-for 'script'");
        BASLIKLAR.put("Cache-Control", "no-store");
    }
    private static final int ZAMAN_ASIMI = 4000;   // ms; bağlantı ve okuma ayrı ayrı
    private static final Object INDIRME = new Object();   // indirmeler sırayla (kabuk.yeni paylaşılır)
    private static final Object KILIT = new Object();     // klasör değiştirme ↔ adres değişimi temizliği
    private static String adres;   // KILIT altında; temizle() son kaydedilen adresi yazar (null: süreç yeni)

    private Kabuk() {}

    /** Kimlik parmak iziyle sabit (SabitGuven); ad denetimi yalnız ayarlardaki sunucunun adını kabul eder
     *  (sertifikadaki ad/IP'ye bakılmaz: sertifika kendinden imzalı, kimliği pin verir). */
    private static HostnameVerifier yalnizAd(final String beklenen) {
        return new HostnameVerifier() {
            public boolean verify(String ad, SSLSession oturum) {
                return beklenen != null && beklenen.equalsIgnoreCase(ad);
            }
        };
    }

    static boolean var(File klasor) {
        for (String ad : DOSYALAR) if (!new File(klasor, ad).isFile()) return false;
        return true;
    }

    /** Üç dosyayı indirir; üçü de 200 ise klasörü birlikte değiştirir (yarım / karışık sürüm kalmaz).
     *  Aynı anda iki ana belge yüklemesi sırayla indirir; indirme sürerken adres değiştiyse yazılmaz. */
    static int indir(String sunucu, File klasor) {
        File yeni = new File(klasor.getParentFile(), "kabuk.yeni");
        File eski = new File(klasor.getParentFile(), "kabuk.eski");
        synchronized (INDIRME) {
            synchronized (KILIT) {   // önceki süreç değiştirmenin ortasında öldüyse son tam kopya geri
                if (!klasor.exists() && var(eski)) eski.renameTo(klasor);
            }
            sil(yeni);
            if (!yeni.mkdirs()) return HATA;
            try {
                int s = hepsiniIndir(sunucu, yeni);
                if (s != TAMAM) return s;
                synchronized (KILIT) {
                    if (adres != null && !adres.equals(sunucu)) return HATA;   // eski adresin kopyası yazılmaz
                    sil(eski);
                    if (klasor.exists() && !klasor.renameTo(eski)) return HATA;
                    if (!yeni.renameTo(klasor)) {
                        eski.renameTo(klasor);   // eski kopya geri: kopyasız kalınmaz
                        return HATA;
                    }
                    return TAMAM;
                }
            } finally {
                sil(yeni);
                sil(eski);
            }
        }
    }

    /** Sunucu adresi değişti (AyarlarActivity): kopya silinir; sürmekte olan eski adres indirmesi yazamaz. */
    static void temizle(File klasor, String yeniAdres) {
        synchronized (KILIT) {
            adres = yeniAdres;
            sil(klasor);
            sil(new File(klasor.getParentFile(), "kabuk.eski"));
        }
    }

    private static int hepsiniIndir(String sunucu, File hedef) {
        boolean[] pinUyusmadi = {false};
        try {
            SSLContext ssl = SSLContext.getInstance("TLS");
            ssl.init(null, new TrustManager[] {new SabitGuven(pinUyusmadi)}, new SecureRandom());
            HostnameVerifier adDogrula = yalnizAd(new URL(sunucu).getHost());
            for (String ad : DOSYALAR) {
                HttpsURLConnection b = (HttpsURLConnection) new URL(sunucu + "/" + ad).openConnection();
                b.setSSLSocketFactory(ssl.getSocketFactory());
                b.setHostnameVerifier(adDogrula);
                b.setConnectTimeout(ZAMAN_ASIMI);
                b.setReadTimeout(ZAMAN_ASIMI);
                b.setUseCaches(false);
                try {
                    if (b.getResponseCode() != 200) return HATA;
                    InputStream g = b.getInputStream();
                    OutputStream c = new FileOutputStream(new File(hedef, ad));
                    try {
                        kopyala(g, c);
                    } finally {
                        c.close();
                        g.close();
                    }
                } finally {
                    b.disconnect();
                }
            }
            return TAMAM;
        } catch (IOException e) {
            return pinUyusmadi[0] ? SERTIFIKA : ULASILAMADI;
        } catch (GeneralSecurityException e) {
            return HATA;
        }
    }

    /** Kopyadaki dosya, sunucunun güvenlik başlıklarıyla. Okunamazsa null (WebView ağa gider). */
    static WebResourceResponse yanit(File klasor, String ad) {
        String tur = ad.endsWith(".html") ? "text/html" : ad.endsWith(".js") ? "application/javascript" : "text/css";
        try {
            return new WebResourceResponse(tur, "utf-8", 200, "OK", BASLIKLAR,
                                           new FileInputStream(new File(klasor, ad)));
        } catch (IOException e) {
            return null;
        }
    }

    static void sil(File f) {
        File[] ic = f.listFiles();
        if (ic != null) for (File x : ic) sil(x);
        f.delete();
    }

    private static void kopyala(InputStream g, OutputStream c) throws IOException {
        byte[] tampon = new byte[16384];
        int n;
        while ((n = g.read(tampon)) != -1) c.write(tampon, 0, n);
    }

    static String izi(byte[] der) throws GeneralSecurityException {
        StringBuilder sb = new StringBuilder();
        for (byte x : MessageDigest.getInstance("SHA-256").digest(der)) sb.append(String.format("%02x", x));
        return sb.toString();
    }

    /** Yalnız sabitlenen sertifika (MainActivity.sabitMi ile aynı kural); uyuşmazlık işaretlenir. */
    private static final class SabitGuven implements X509TrustManager {
        private final boolean[] uyusmadi;

        SabitGuven(boolean[] uyusmadi) { this.uyusmadi = uyusmadi; }

        public void checkClientTrusted(X509Certificate[] zincir, String tur) throws CertificateException {
            throw new CertificateException("istemci sertifikası kullanılmaz");
        }

        public void checkServerTrusted(X509Certificate[] zincir, String tur) throws CertificateException {
            boolean tamam;
            try {
                tamam = zincir != null && zincir.length > 0 && Pin.SHA256.equals(izi(zincir[0].getEncoded()));
            } catch (GeneralSecurityException e) {
                tamam = false;
            }
            if (!tamam) {
                uyusmadi[0] = true;
                throw new CertificateException("sunucu sertifikası sabitlenen parmak izi değil");
            }
        }

        public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
    }
}
