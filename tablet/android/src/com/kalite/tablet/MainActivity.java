/* © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved. */
package com.kalite.tablet;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.KeyguardManager;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.net.http.SslCertificate;
import android.net.http.SslError;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.security.keystore.KeyPermanentlyInvalidatedException;
import android.util.Base64;
import android.webkit.JavascriptInterface;
import android.webkit.SslErrorHandler;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.Arrays;
import java.util.Iterator;

/** Bilgisayardaki tablet sunucusunun arayüzünü tam ekran gösterir (QUALITY PROGRAM/app/sunucu.py).
 *  Bağlantı yalnız HTTPS; sunucunun kendinden imzalı sertifikası parmak iziyle sabitlenir
 *  (Pin.SHA256, derlemede data/tls/sunucu.crt'den üretilir): başka sertifika = bağlantı kesilir.
 *  Kimlik doğrulama web arayüzünde (kullanıcı adı + şifre); APK sır saklamaz.
 *  0.3: sunucuya ulaşılamazsa arayüz kabuğu son kopyadan verilir (Kabuk, spec 2026-12-15 §4.1);
 *  çevrimdışı kopyanın veri anahtarı tablet kilidine bağlı Keystore anahtarıyla sarılır (Anahtar, §4.1a). */
public class MainActivity extends Activity {
    static final String TERCIH = "baglanti";
    static volatile boolean yoklamaIste;   // AyarlarActivity «Çevrimdışı yoklaması»: dönüşte açık sayfada çalışır
    private static final int KILIT_ISTEK = 41;
    private WebView web;
    private volatile String sunucu;   // shouldInterceptRequest ağ iş parçacığından da okur
    private volatile boolean kopyadan;   // bu sayfa yüklemesi kabuk kopyasından (sunucuya ulaşılamadı)
    private boolean hataEkrani;   // hata sayfası açık: ayarlardan aynı adresle dönülünce de yükle
    private String sonHata;   // son kilitliAc "hata" ise nedeni (yoklama raporu)
    private String bekleyenTakma, bekleyenSarili;   // kilit ekranı dönüşünde açılacak anahtar
    private Sonuc bekleyenSonuc;

    interface Sonuc { void bitti(String durum, byte[] ham); }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        web = new WebView(this);
        WebSettings ws = web.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setCacheMode(WebSettings.LOAD_NO_CACHE);
        ws.setAllowFileAccess(false);
        ws.setSaveFormData(false);
        web.addJavascriptInterface(new Kopru(), "Erisim");
        // WebChromeClient yoksa confirm/alert sessizce iptal edilir (Sil onayı çalışmaz)
        web.setWebChromeClient(new WebChromeClient());
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                return !ayniKaynak(r.getUrl());   // başka siteye gitme
            }

            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                return kabukIstegi(r);
            }

            @Override
            public void onReceivedSslError(WebView v, SslErrorHandler h, SslError e) {
                // Kendinden imzalı sertifika: zincir yerine parmak izine güven (sabitleme)
                String url = e.getUrl();   // bazı alt kaynak hatalarında null olabilir
                if (url != null && ayniKaynak(Uri.parse(url)) && sabitMi(e.getCertificate())) {
                    h.proceed();
                } else {
                    h.cancel();
                    hataSayfasi("Sunucu sertifikası doğrulanamadı. Bu tablet yalnızca kendi "
                        + "sunucunuzun sertifikasına güvenir; sertifika yenilendiyse güncel APK'yı kurun.");
                }
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame()) hataSayfasi(String.valueOf(e.getDescription()));
            }
        });
        setContentView(web);
    }

    @Override
    protected void onResume() {
        super.onResume();
        SharedPreferences t = getSharedPreferences(TERCIH, MODE_PRIVATE);
        String yeni = t.getString("sunucu", "");
        if (!yeni.startsWith("https://")) {   // ilk açılış ya da eski (http) ayar
            startActivity(new Intent(this, AyarlarActivity.class));
            return;
        }
        if (!yeni.equals(sunucu) || hataEkrani) {
            if (yoklamaIste) {   // sayfa yeniden yükleniyor: yoklama açık sayfa ister, bekletilmez
                yoklamaIste = false;
                Toast.makeText(this, "Çevrimdışı yoklaması çalışmadı: sayfa yüklenmemişti. Sayfa açılınca "
                    + "yeniden deneyin.", Toast.LENGTH_LONG).show();
            }
            sunucu = yeni;
            hataEkrani = false;
            web.loadUrl(sunucu + "/");
        } else if (yoklamaIste) {
            yoklamaIste = false;
            web.evaluateJavascript(Yoklama.JS, null);
        }
    }

    private boolean ayniKaynak(Uri u) {
        Uri s = Uri.parse(sunucu);
        return u.getHost() != null && u.getHost().equals(s.getHost()) && u.getPort() == s.getPort()
            && "https".equalsIgnoreCase(u.getScheme());
    }

    /** Spec §4.1: ana belge isteğinde kabuk kopyası sunucudan tazelenir; sunucuya ulaşılamazsa bu sayfa
     *  yüklemesi (ana belge + app.js + style.css) kopyadan verilir. null = WebView ağa gider: sertifika
     *  uyuşmazlığı, sunucu hatası ya da kopya yoksa bugünkü yükleme ve hata ekranları aynen çalışır. */
    private WebResourceResponse kabukIstegi(WebResourceRequest r) {
        String s = sunucu;
        Uri u = r.getUrl();
        if (s == null || !"GET".equals(r.getMethod()) || !ayniKaynak(u)) return null;
        String yol = u.getPath();
        String ad = yol == null || yol.equals("/") ? "index.html" : yol.substring(1);
        File klasor = new File(getFilesDir(), "kabuk");
        if (r.isForMainFrame()) {
            kopyadan = ad.equals("index.html") && Kabuk.indir(s, klasor) == Kabuk.ULASILAMADI
                && Kabuk.var(klasor);
        }
        return kopyadan && Kabuk.DOSYALAR.contains(ad) ? Kabuk.yanit(klasor, ad) : null;
    }

    static boolean sabitMi(SslCertificate sert) {
        try {
            byte[] der = SslCertificate.saveState(sert).getByteArray("x509-certificate");
            if (der == null) return false;
            byte[] o = MessageDigest.getInstance("SHA-256").digest(der);
            StringBuilder sb = new StringBuilder();
            for (byte x : o) sb.append(String.format("%02x", x));
            return MessageDigest.isEqual(sb.toString().getBytes("US-ASCII"),
                                         Pin.SHA256.getBytes("US-ASCII"));
        } catch (Exception ex) {
            return false;
        }
    }

    private void hataSayfasi(String neden) {
        hataEkrani = true;
        String html = "<html><head><meta name='viewport' content='width=device-width'><style>"
            + "body{font:18px sans-serif;background:#0b1220;color:#e6ebf5;padding:48px}"
            + "h1{color:#ef4444}button{font:inherit;padding:14px 22px;margin:8px 8px 0 0;border:0;"
            + "border-radius:12px;background:#3b82f6;color:#fff}</style></head><body>"
            + "<h1>Sunucuya bağlanılamıyor</h1><p>Adres: " + escape(sunucu) + "</p><p>"
            + escape(neden) + "</p><p>Bilgisayarda tablet sunucusunun açık olduğunu ve tabletin "
            + "aynı Wi-Fi ağında olduğunu kontrol edin.</p>"
            + "<button onclick='Erisim.tekrarDene()'>Tekrar dene</button>"
            + "<button onclick='Erisim.ayarlar()'>Bağlantı ayarları</button></body></html>";
        web.loadDataWithBaseURL(null, html, "text/html", "utf-8", null);
    }

    private static String escape(String s) {
        return s == null ? "" : s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;");
    }

    private KeyguardManager kilit() {
        return (KeyguardManager) getSystemService(Context.KEYGUARD_SERVICE);
    }

    /** Keystore anahtarıyla sarılı veriyi açar (spec §4.1a). Her açmada Android'in kendi kilit ekranı
     *  sorulur (tablette tanımlı olan: parmak izi / yüz / PIN / desen); kilit son 30 sn içinde açılmış
     *  olsa da sessiz açma yoktur. 30 sn geçerlilik yalnız doğrulamanın hemen ardından açmayı sağlar.
     *  Yanlış deneme sayacı ve bekleme Android'indir. durum: tamam | iptal | gecersiz | kilitYok | hata. */
    private void kilitliAc(String takma, String sarili, Sonuc sonuc) {
        if (bekleyenSonuc != null) {   // kilit ekranı zaten açık: önceki istek beklemede kalsın
            String onceki = sonHata;
            sonHata = "kilit ekranı zaten açık";
            sonuc.bitti("hata", null);
            sonHata = onceki;
            return;
        }
        sonHata = null;
        KeyguardManager km = kilit();
        Intent i = km.isDeviceSecure() ? km.createConfirmDeviceCredentialIntent("Kalite YS",
            "Çevrimdışı kopyayı açmak için tablet kilidini doğrulayın") : null;
        if (i == null) {   // ekran kilidi yok: anahtar kilitsiz korunamaz
            sonuc.bitti("kilitYok", null);
            return;
        }
        bekleyenTakma = takma;
        bekleyenSarili = sarili;
        bekleyenSonuc = sonuc;
        startActivityForResult(i, KILIT_ISTEK);
    }

    @Override
    protected void onActivityResult(int istek, int sonucKodu, Intent veri) {
        if (istek != KILIT_ISTEK || bekleyenSonuc == null) {
            super.onActivityResult(istek, sonucKodu, veri);
            return;
        }
        Sonuc s = bekleyenSonuc;
        bekleyenSonuc = null;
        if (sonucKodu == RESULT_OK) kilitDogrulandi(bekleyenTakma, bekleyenSarili, s);
        else s.bitti("iptal", null);
    }

    /** Yalnız kilit ekranı RESULT_OK döndükten sonra çağrılır. */
    private void kilitDogrulandi(String takma, String sarili, Sonuc sonuc) {
        try {
            sonuc.bitti("tamam", Anahtar.ac(takma, sarili));
        } catch (KeyPermanentlyInvalidatedException e) {
            Anahtar.sil(takma);   // kilit kaldırıldı / anahtar yok: sonraki eşitleme yeni anahtar üretir
            sonuc.bitti("gecersiz", null);
        } catch (Exception e) {   // UserNotAuthenticatedException dahil: doğrulama 30 sn içinde kullanılamadı
            sonHata = String.valueOf(e);
            sonuc.bitti("hata", null);
        }
    }

    /** Cihaz yoklamasının Keystore bölümü (spec §5.1): ayrı test anahtarı üretir, sarar, kilit ekranıyla
     *  açar, siler. JS bölümüyle birlikte pencerede gösterilir; hiçbir kalıcı veri değişmez. */
    private void anahtarYoklamasi(String jsSonuc) {
        final StringBuilder m = new StringBuilder();
        try {
            JSONObject j = new JSONObject(jsSonuc);
            for (Iterator<String> a = j.keys(); a.hasNext(); ) {
                String ad = a.next();
                m.append(ad).append(": ").append(j.opt(ad)).append('\n');
            }
        } catch (JSONException e) {
            m.append("JS sonucu okunamadı: ").append(jsSonuc).append('\n');
        }
        m.append("SDK_INT: ").append(Build.VERSION.SDK_INT).append('\n');
        m.append("Cihaz: ").append(Build.MANUFACTURER).append(' ').append(Build.MODEL).append('\n');
        boolean kilitli = kilit().isDeviceSecure();
        m.append("isDeviceSecure: ").append(kilitli).append('\n');
        if (!kilitli) {
            yoklamaGoster(m);
            return;
        }
        final byte[] ham = new byte[32];
        new SecureRandom().nextBytes(ham);
        String sarili;
        try {
            Anahtar.sil(Anahtar.YOKLAMA);
            long t0 = SystemClock.elapsedRealtime();
            Anahtar.uret(Anahtar.YOKLAMA);
            m.append("Anahtar üretimi: ").append(SystemClock.elapsedRealtime() - t0).append(" ms\n");
            m.append("isInsideSecureHardware: ").append(Anahtar.donanimda(Anahtar.YOKLAMA)).append('\n');
            sarili = Anahtar.sar(Anahtar.YOKLAMA, ham);
            m.append("RSA-OAEP sarma: tamam\n");
        } catch (Exception e) {
            m.append("Keystore HATA: ").append(e).append('\n');
            Anahtar.sil(Anahtar.YOKLAMA);
            yoklamaGoster(m);
            return;
        }
        kilitliAc(Anahtar.YOKLAMA, sarili, new Sonuc() {
            public void bitti(String durum, byte[] acilan) {
                m.append("Kilit ekranından sonra açma: ").append(durum);
                if ("tamam".equals(durum)) m.append(Arrays.equals(ham, acilan) ? " (veri aynı)" : " (veri FARKLI!)");
                if (sonHata != null) m.append(" (").append(sonHata).append(')');
                m.append('\n');
                Anahtar.sil(Anahtar.YOKLAMA);
                yoklamaGoster(m);
            }
        });
    }

    /** Sonuç penceresi; «Kopyala» metni panoya alır (kullanıcı sohbete yapıştırır). */
    private void yoklamaGoster(final CharSequence m) {
        new AlertDialog.Builder(this).setTitle("Çevrimdışı yoklaması").setMessage(m)
            .setNeutralButton("Kopyala", new DialogInterface.OnClickListener() {
                public void onClick(DialogInterface d, int hangi) {
                    ((ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE))
                        .setPrimaryClip(ClipData.newPlainText("Çevrimdışı yoklaması", m));
                    Toast.makeText(MainActivity.this, "Kopyalandı", Toast.LENGTH_SHORT).show();
                }
            })
            .setPositiveButton("Tamam", null).show();
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack(); else super.onBackPressed();
    }

    class Kopru {
        @JavascriptInterface
        public void ayarlar() {
            startActivity(new Intent(MainActivity.this, AyarlarActivity.class));
        }

        /** Bu sayfa yüklemesi kabuk kopyasından mı (sunucuya ulaşılamadı); app.js çevrimdışı modu buna bakar. */
        @JavascriptInterface
        public boolean cevrimdisi() { return kopyadan; }

        @JavascriptInterface
        public boolean kilitVar() { return kilit().isDeviceSecure(); }

        /** DEK'i Keystore açık anahtarıyla sarar (kilit sorulmaz). Hata (ör. ekran kilidi yok): "". */
        @JavascriptInterface
        public String anahtarSar(String dekB64) {
            try {
                return Anahtar.sar(Anahtar.TAKMA, Base64.decode(dekB64, Base64.NO_WRAP));
            } catch (Exception e) {
                return "";
            }
        }

        /** Sarılı DEK'i açar (her seferinde Android kilit ekranı); sonuç app.js erisimSonucu(json)'a gider. */
        @JavascriptInterface
        public void anahtarAc(final String sariliB64) {
            runOnUiThread(new Runnable() {
                public void run() {
                    kilitliAc(Anahtar.TAKMA, sariliB64, new Sonuc() {
                        public void bitti(String durum, byte[] ham) {
                            JSONObject j = new JSONObject();
                            try {
                                j.put("durum", durum);
                                if (ham != null) j.put("dek", Base64.encodeToString(ham, Base64.NO_WRAP));
                            } catch (JSONException e) {
                                return;   // put yalnız NaN/sonsuz sayıda atar; dizgelerde oluşmaz
                            }
                            web.evaluateJavascript("erisimSonucu(" + JSONObject.quote(j.toString()) + ")", null);
                        }
                    });
                }
            });
        }

        /** Cihaz yoklamasının JS bölümü bitti: Keystore bölümü çalışır, sonuç pencerede. */
        @JavascriptInterface
        public void yoklamaSonucu(final String json) {
            runOnUiThread(new Runnable() {
                public void run() { anahtarYoklamasi(json); }
            });
        }

        @JavascriptInterface
        public void tekrarDene() {
            web.post(new Runnable() {
                public void run() { hataEkrani = false; web.loadUrl(sunucu + "/"); }
            });
        }
    }
}
