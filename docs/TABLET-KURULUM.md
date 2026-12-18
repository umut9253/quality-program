# Tablet Kurulumu (Huawei 12" — sürüm 0.2)

Tablet, bu bilgisayardaki ana veritabanına (`data/kalite.db`, SQLite) **şifreli (HTTPS)**
bağlantıyla erişir. Herkes **kendi kullanıcı adı ve şifresiyle** giriş yapar; rolüne göre
kayıtları görür ya da düzenler. Her değişiklik "kim, ne zaman, ne değiştirdi" olarak kaydedilir.

## Roller

| Rol | Görür | Ekler / düzenler / siler | Kullanıcı yönetimi, değişiklik kaydı |
|---|---|---|---|
| Okuyucu | ✓ | — | — |
| Düzenleyici | ✓ | ✓ | — |
| Yönetici | ✓ | ✓ | ✓ (yalnız masaüstü) |

**Hatalı giriş:** ilk 3 hata serbest; 4. hatada 1 dk, sonra 5, 15, 60 dk kilit; bir sonraki
hatada hesap kalıcı kilitlenir ve yalnız yönetici açar (Kullanıcılar > Kilidi aç). İstisna:
kilidi açabilecek başka yönetici yoksa yönetici kalıcı kilitlenmez, her hatada 60 dk bekler.
Yönetici yine de giremiyorsa (şifre unutuldu vb.) bu bilgisayarda **`Yonetici Kurtarma.bat`**
çalıştırılır: kilidi açar, istenirse şifreyi sıfırlar (ağdan kullanılamaz). Tabletten
gelen girişlerde aynı kural cihaza (IP) da uygulanır (en fazla 60 dk), böylece farklı
kullanıcı adları denenerek kilit atlatılamaz.

**Yeni cihaz onayı (2026-11-26):** bir kullanıcı bir tablette **ilk kez** giriş yaptığında tablet
"Bu cihaz ilk kez kullanılıyor" der ve 6 haneli bir **kod** gösterir. Onayı yalnız **Yönetici** verir:

- masaüstü program bir Yönetici oturumuyla açıksa "**ali** (Düzenleyici) yeni bir cihazdan giriş yapmak
  istiyor ... Tablette görünen kod: 482 913" penceresi çıkar; kod tablettekiyle aynıysa **Onayla**;
- ya da başka, zaten onaylı bir tablette oturum açmış Yönetici ekranın üstündeki "**1 cihaz onay
  bekliyor**" şeridine dokunup kodu karşılaştırarak onaylar.

Onaydan sonra tablet kendiliğinden açılır; o cihaz bir daha onay istemez. Aynı tablete başka biri
girerse onun ilk girişi de onay ister (Yönetici dahil herkes). **30 gün** kullanılmayan cihaz yeniden
onay ister. Masaüstünde Yönetim > **Cihazlar** sayfası bekleyen talepleri ve onaylı cihazları listeler;
kaybolan / çalınan tableti oradan **Kaldır** (o tabletteki oturum hemen kapanır). Program bu sürüme
ilk kez yükseltildiğinde bütün tablet oturumları kapanır ve her tablet bir kez onay ister.

Ek güvenlik kuralları (2026-11-26):
- Yönetici **kendi** yeni tabletini başka bir tabletten onaylayamaz; kendi talebi tablet panelinde
  görünür ama yalnız **masaüstü programından** onaylanır.
- Aynı kişi 60 sn içinde yeniden giriş yaparsa aynı tablet **aynı kodu** gösterir (yeni talep açılmaz);
  60 sn dolmadan başka bir tabletten giriş "… bekleyin" der.
- Reddedilen tablet **15 dk** yeni talep açamaz; ekranda kalan süre yazar.
- Yönetici bir kullanıcının **şifresini sıfırlarsa** o kullanıcının onaylı tabletleri de düşer; her
  tablet bir sonraki girişte yeniden onay ister. Şifre ele geçirildiyse sıfırlamak yeterlidir. Kişinin
  kendi şifresini değiştirmesi tabletlerini düşürmez.

## 1. Bilgisayar (bir kez)

1. Masaüstü programı açın. İlk açılışta **yönetici hesabı** oluşturulur (şifre en az 8
   karakter). Veritabanı yeni sürüme yükseltilir; önce `yedek/kalite_SEMA1_YEDEK_*.db` alınır.
2. Yönetim > **Kullanıcılar** sayfasından tableti kullanacak kişileri ekleyin (rol seçerek).
   Tablet arayüzü, kullanıcının kayıtlı dilinde (Türkçe / İngilizce) açılır; menünün altındaki
   dil düğmesi ("English" / "Türkçe") kullanıcının kendi dilini değiştirir (masaüstünde de geçerli).
   Kayıt tarihleri dile göre gösterilir (Türkçe GG.AA.YYYY, İngilizce 25 Nov 2026). Giriş ekranı o cihazda en son kullanılan dille açılır.
3. Wi-Fi ağını **Özel** yapın: Ayarlar > Ağ ve İnternet > Wi-Fi > *ağ adı* > Ağ profili türü: Özel.
4. PowerShell'i **Yönetici olarak çalıştır** ile açıp:
   `powershell -ExecutionPolicy Bypass -File "D:\PROGRAMLARIM\QUALITY PROGRAM\tools\tablet_guvenlik_duvari.ps1"`

## 2. Sunucuyu başlatma (her kullanımda)

`QUALITY PROGRAM\Tablet Sunucusu.bat` dosyasına çift tıklayın:

```
Tablette sunucu adresi : https://192.168.1.23:8765
Sertifika parmak izi   : ca111efb2932e64e…e862c1053bec9e26
```

İlk çalıştırmada sunucu sertifikası `data/tls/` altında üretilir (Git ile gelen OpenSSL).
Pencere açık kaldığı sürece tablet bağlanabilir.

## 3. Tablete kurulum (bir kez; sertifika değişirse tekrar)

1. APK'yı tablete aktarın: `tablet\android\cikti\KaliteYS.apk` dosyasını USB kablosuyla kopyalayın
   (sunucu artık HTTPS olduğundan tarayıcıdan indirme sertifika uyarısı verir; kablo önerilir).
2. Dosyaya dokunup kurun ("bilinmeyen kaynaklar" iznini verin). Eski 0.1 sürümü varsa üzerine kurulur.
3. **Kalite YS**'yi açın > sunucu adresini `https://…` olarak girin > **Kaydet ve bağlan**.
4. Giriş ekranında kendi kullanıcı adınız ve şifrenizle girin. İlk girişte görünen kodu Yöneticiye
   onaylatın (yukarıdaki "Yeni cihaz onayı").

**Sertifika sabitleme:** APK yalnızca bu bilgisayarın sertifikasına güvenir (parmak izi APK'ya
derlemede gömülür). `data/tls/` silinir ya da sertifika yenilenirse `python tools/apk_derle.py`
ile APK yeniden derlenip tablete kurulmalıdır; aksi halde tablet "sertifika doğrulanamadı" der.
Bu, ağdaki birinin araya girip kendini sunucu gibi göstermesini engeller.

## Çevrimdışı okuma (sürüm 0.3.1)

Sunucuya ulaşılamasa da (ağ yok, bilgisayar kapalı) tablette son eşitlenen kayıtlar **salt okunur**
açılabilir. Kopya tablette şifreli durur; anahtarı tabletin kendi ekran kilidi korur.

**Kurulum:** APK 0.3.1 (versionCode 4) eski sürümün **üzerine** kurulur. Önce kaldırmayın:
kaldırırsanız cihaz anahtarı ve sunucu adresi silinir, yeniden onay gerekir.

**Ön koşul:** tablette ekran kilidi (PIN, desen ya da şifre) olmalı. Kilit yoksa çevrimdışı kopya
alınmaz; uygulama bunu bir kez bildirir ("Çevrimdışı kopya için tablete ekran kilidi koyun.").
Huawei BKY-W09'da kilit sorulduğunda **tablet PIN'i** istenir; yüz tanıma bu anahtar için kabul
edilmez (zayıf biyometri).

**Kopya ne zaman güncellenir:** girişten sonra, menüdeki **Çevrimdışı kopyayı güncelle** ile, dil
değişince ve her kayıttan sonra (yalnız ilgili liste). Durum, ekranda "Son eşitleme: …" olarak görünür.

**Çevrimdışı açma:** uygulama açılışta sunucuyu 5 sn dener. Sunucu yanıt verirse normal çevrimiçi
açılır (kayıtlı kopya olsa bile). Yanıt yoksa "Çevrimdışı giriş" ekranı gelir: **Çevrimdışı aç**'a
dokunup tablet PIN'inizi girin. Açılınca üstte "Çevrimdışı — son eşitleme: …" şeridi görünür;
kayıtlar yalnız okunur (yazma, Excel, onay ve düzeltme düğmeleri yoktur). Ağ gelince
**Bağlanmayı dene** ile çevrimiçine dönün.

**Kopya şu durumlarda silinir** (bağlanıp yeniden eşitlemek gerekir):
- Çıkış yapınca,
- 30 gün eşitlenmezse,
- tabletin saati geri alınırsa,
- sunucu adresi değişirse,
- tablet ekran kilidi kaldırılırsa (anahtar geçersiz olur; PIN'i değiştirmek kopyayı silmez; "Tablet kilidi değişti; bağlanıp yeniden eşitleyin.").

**Huawei AppGallery "Tehdit algılandı" derse:** bu, mağazanın otomatik tarayıcısının mağaza dışından kurulan
(sideload) APK'larda kod kalıplarına bakarak verdiği bir uyarıdır (0.3.1'de tetikleyen kalıp azaltıldı); APK bu bilgisayardan kendi imzanızla
derlenmiştir. **Yine de yükle**'ye dokunarak devam edin. APK'yı yalnız kendi kablo/aktarımınızdan
kurun.

## HarmonyOS sürümü

APK yalnızca Android uyumlu HarmonyOS'ta kurulur (2/3/4.x). **HarmonyOS NEXT (5.x)** APK
çalıştırmaz; o durumda tabletin tarayıcısından `https://192.168.1.23:8765` açılır (tarayıcı
kendinden imzalı sertifika için bir kez uyarı gösterir; parmak izini yukarıdakiyle karşılaştırın).

## Sorun giderme

| Belirti | Neden / çözüm |
|---|---|
| "Sunucuya bağlanılamıyor" | Sunucu penceresi kapalı, tablet başka ağda ya da 1. bölüm yapılmadı |
| "Sertifika doğrulanamadı" | Sertifika yenilendi → APK'yı yeniden derleyip kurun |
| "Kullanıcı adı ya da şifre hatalı" | Yazımı kontrol edin; 3 hatadan sonra kilit başlar |
| "Hesap kilitlendi; yalnız yönetici açabilir" | Yönetici: Kullanıcılar > Kilidi aç; yönetici giremiyorsa bu bilgisayarda `Yonetici Kurtarma.bat` |
| "Kayıt siz düzenlerken başka cihazda değiştirildi" | Liste yenilenir; değişikliği güncel kayıt üzerinde tekrar yapın |
| "Oturum süresi doldu" | Oturum 12 saat geçerli; yeniden giriş yapın |
| Tablet kod gösterip bekliyor | Yeni cihaz: masaüstünde Yönetici oturumu açık olmalı (onay penceresi) ya da onaylı başka tablette Yönetici şeritten onaylar. Talep 10 dk geçerli; süresi dolarsa yeniden giriş yapın (yeni kod) |
| "Cihaz onayı reddedildi" | Yönetici reddetti; yanlışlıksa 15 dk sonra yeniden giriş yapın, yeni talep açılır |
| "Az önce başka bir cihazdan onay talebi açıldı" | Aynı kullanıcı 60 sn içinde ikinci tabletten giriş yaptı; yazan süre kadar bekleyip yeniden deneyin |
| "Program güncellendi: tablet sunucusunu kapatıp yeniden açın" | Masaüstü program güncellenip veritabanını yükseltti; bilgisayarda `Tablet Sunucusu` penceresini kapatıp yeniden açın. **Program güncellemesinden sonra tablet sunucusu her zaman yeniden başlatılmalıdır** (eski sürüm açık kalırsa yeni güvenlik kuralları devreye girmez) |
| "Tablet uygulaması güncel değil" | Eski arayüz önbellekte: sayfayı yenileyin / APK'yı güncelleyin |
| Tablet birden giriş ekranına döndü | Cihaz Cihazlar sayfasından kaldırılmış olabilir; yeniden girişte onay ister |
| Masaüstünde "Ekran kilitlendi" | 5 dk işlem yapılmadı; kendi şifrenizi girin (açık düzenleme penceresi yerinde durur). "Programı kapat" açık pencereleri kaydetmeden kapatır |
| "Çevrimdışı kopya için tablete ekran kilidi koyun." | Tablette ekran kilidi (PIN/desen/şifre) tanımlayın, sonra yeniden giriş yapın |
| "Tablet kilidi değişti; bağlanıp yeniden eşitleyin." | Ekran kilidi kaldırılmış; kopya silindi. Sunucuya bağlanıp giriş yapın, kopya yeniden oluşur |
| "Tablet kilidi açılamadı." | Tablet PIN'ini girin (yüz tanıma kabul edilmez); tekrar **Çevrimdışı aç** |
| "Kopya okunamadı; bağlanın." | Kopya silindi; sunucuya bağlanıp giriş yapın |
| Çevrimdışı giriş ekranı çıkıyor ama sunucu açık | Sunucu 5 sn içinde yanıt vermedi; **Bağlanmayı dene** |

**Bilgisayardan ayrılırken Windows oturumunu da kilitleyin (Win+L):** program kendi ekranını
kilitlese de, açık Windows oturumunda veritabanı dosyasına ve kurtarma aracına erişilebilir.

## Geliştirici notları

- Kimlik: `app/kimlik.py` (scrypt şifre özeti, kilit, oturum jetonu — yalnız özeti saklanır).
- Cihaz eşleme: `app/cihaz.py` (Qt'siz). Giriş gövdesi `{ad, sifre, cihaz, cihaz_adi}`; yeni cihazda
  202 `{durum: "onay_bekliyor", kod, bekleme, gecerlilik_sn}`, tablet `GET /api/cihaz/bekleme`
  (`X-Bekleme: <jeton>`) ile sorar (bekliyor / onayli + jeton / reddedildi, süre dolunca 410).
  Yönetici: `GET /api/cihazlar`, `POST /api/cihazlar/<id>/onayla|reddet` `{kod}` (kod farklıysa 409,
  rol 403; Yönetici kendi talebinde 403). 60 sn içinde ikinci talep / ret sonrası 15 dk: 429 + `kalan_sn`.
  Anahtar ve bekleme jetonu yalnız SHA-256 özetiyle saklanır.
- Sunucu: `app/sunucu.py` — `POST /api/giris` → jeton; diğer istekler `Authorization: Bearer`.
  Yazma: `POST /api/{bölüm}`, `PUT/DELETE /api/{bölüm}/{id}` (Düzenleyici+; `surum` ile
  iyimser kilit, eskiyse 409). Güvenlik başlıkları (CSP, nosniff, frame-ancestors), gövde ≤ 1 MB.
- Değişiklik kaydı: `degisiklikler` tablosu (masaüstü ve tablet), giriş/güvenlik olayları
  `guvenlik` tablosu; ikisi de yöneticinin **Değişiklik Kaydı** sayfasında.
- APK: `python tools/apk_derle.py` (Gradle'sız). İmza anahtarı `%USERPROFILE%\.android\kalite-tablet.jks`
  — **yedekleyin**. Sertifika ve özel anahtar `data/tls/` (git dışı) — yedekleyin; kaybolursa
  yeni sertifika üretilir ve APK yeniden kurulur.
- Eski `data/tablet_anahtar.txt` artık kullanılmaz (0.1 ortak anahtarı); silinebilir.
