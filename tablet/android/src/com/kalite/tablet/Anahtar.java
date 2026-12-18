/* © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved. */
package com.kalite.tablet;

import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyInfo;
import android.security.keystore.KeyPermanentlyInvalidatedException;
import android.security.keystore.KeyProperties;
import android.security.keystore.UserNotAuthenticatedException;
import android.util.Base64;

import java.security.KeyFactory;
import java.security.KeyPairGenerator;
import java.security.KeyStore;
import java.security.PrivateKey;
import java.security.PublicKey;
import java.security.spec.MGF1ParameterSpec;
import java.security.spec.X509EncodedKeySpec;

import javax.crypto.Cipher;
import javax.crypto.spec.OAEPParameterSpec;
import javax.crypto.spec.PSource;

/** Çevrimdışı kopyanın veri anahtarını (DEK) saran Android Keystore anahtarı (spec 2026-12-15 §4.1a).
 *  RSA 2048 OAEP: özet SHA-256, MGF1 SHA-1 (Keystore yalnız bunu destekler; iki uçta da açıkça verilir,
 *  yoksa sağlayıcılar farklı MGF1 seçer ve açma başarısız olur). Açık anahtarla sarma kilit sormaz;
 *  kapalı anahtarla açma son 30 sn içinde tablet kilidinin doğrulanmasını ister. Anahtar dışarı çıkmaz.
 *  Ekran kilidi kaldırılınca Android anahtarı kalıcı geçersiz kılar. "Yeni biyometrik kayıtta geçersiz
 *  kıl" ayarı kullanılmaz: süre geçerlilikli anahtarlarda Android onu uygulamaz (yeni parmak izi anahtarı bozmaz). */
final class Anahtar {
    static final String TAKMA = "kalite_cevrimdisi";
    static final String YOKLAMA = "kalite_yoklama";   // yalnız cihaz yoklaması; iş bitince silinir
    private static final String DEPO = "AndroidKeyStore";
    private static final String DONUSUM = "RSA/ECB/OAEPWithSHA-256AndMGF1Padding";
    private static final OAEPParameterSpec OAEP = new OAEPParameterSpec(
        "SHA-256", "MGF1", MGF1ParameterSpec.SHA1, PSource.PSpecified.DEFAULT);

    private Anahtar() {}

    private static KeyStore depo() throws Exception {
        KeyStore ks = KeyStore.getInstance(DEPO);
        ks.load(null);
        return ks;
    }

    /** Ekran kilidi yoksa Android üretimi reddeder (IllegalStateException / InvalidAlgorithmParameterException). */
    static void uret(String takma) throws Exception {
        KeyPairGenerator g = KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_RSA, DEPO);
        g.initialize(new KeyGenParameterSpec.Builder(takma,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
            .setKeySize(2048)
            .setDigests(KeyProperties.DIGEST_SHA256)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_RSA_OAEP)
            .setUserAuthenticationRequired(true)
            .setUserAuthenticationValidityDurationSeconds(30)
            .build());
        g.generateKeyPair();
    }

    /** Anahtar yoksa ya da kalıcı geçersizse (ekran kilidi kaldırılıp yeniden kuruldu) üretir; DEK'i açık
     *  anahtarın yazılım kopyasıyla sarar (kilit/yetki sorulmaz). Geçersiz anahtarla sarılan DEK hiç açılamazdı. */
    static String sar(String takma, byte[] ham) throws Exception {
        KeyStore ks = depo();
        if (ks.containsAlias(takma)) {
            try {
                Cipher d = Cipher.getInstance(DONUSUM);
                d.init(Cipher.DECRYPT_MODE, (PrivateKey) ks.getKey(takma, null), OAEP);
            } catch (KeyPermanentlyInvalidatedException e) {
                ks.deleteEntry(takma);
            } catch (UserNotAuthenticatedException e) {
                // anahtar geçerli; yalnız son 30 sn içinde kilit doğrulanmamış (açmada sorulur)
            }
        }
        if (!ks.containsAlias(takma)) uret(takma);
        PublicKey ksAcik = ks.getCertificate(takma).getPublicKey();
        PublicKey acik = KeyFactory.getInstance(ksAcik.getAlgorithm())
            .generatePublic(new X509EncodedKeySpec(ksAcik.getEncoded()));
        Cipher c = Cipher.getInstance(DONUSUM);
        c.init(Cipher.ENCRYPT_MODE, acik, OAEP);
        return Base64.encodeToString(c.doFinal(ham), Base64.NO_WRAP);
    }

    /** UserNotAuthenticatedException: kilit doğrulanmalı. Anahtar yoksa ya da kalıcı geçersizse
     *  KeyPermanentlyInvalidatedException (kilit kaldırıldı / adres değişti). */
    static byte[] ac(String takma, String sariliB64) throws Exception {
        PrivateKey k = (PrivateKey) depo().getKey(takma, null);
        if (k == null) throw new KeyPermanentlyInvalidatedException();
        Cipher c = Cipher.getInstance(DONUSUM);
        c.init(Cipher.DECRYPT_MODE, k, OAEP);
        return c.doFinal(Base64.decode(sariliB64, Base64.NO_WRAP));
    }

    static void sil(String takma) {
        try {
            depo().deleteEntry(takma);
        } catch (Exception e) {
            // anahtar yok ya da depo açılamadı: silinecek bir şey yok
        }
    }

    static boolean donanimda(String takma) throws Exception {
        PrivateKey k = (PrivateKey) depo().getKey(takma, null);
        KeyInfo i = KeyFactory.getInstance(k.getAlgorithm(), DEPO).getKeySpec(k, KeyInfo.class);
        return i.isInsideSecureHardware();
    }
}
