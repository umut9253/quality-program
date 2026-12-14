# Geliştirici El Kitabı: Kalite Yönetim Sistemi (QUALITY PROGRAM)

Bu belge programın kodunu ilk kez okuyacak biri içindir. Amaç iki gün içinde şu sorulara
cevap verebilmek: "Program ne yapar, veri nerede durur, bir değişikliği nereye yaparım, neyi
asla yapmam?" Modül modül liste için `docs/MIMARI.md`, değişikliklerin geçmişi için
`docs/DEGISIKLIK-GUNLUGU.md` okunur. Bu belge onların yerine geçmez, okuma sırasını verir.

Kodda adlar Türkçedir (`kayit_ekle`, `yeniden_yukle`, `surum`). Sona eklenen §11 sözlüğü sık
geçen kelimeleri açıklar.

---

## 1. Program ne yapar?

Spiral kaynaklı çelik boru üreten bir fabrikanın kalite birimi için masaüstü uygulaması
(Windows, Python 3.13, PySide6). Beş iş yapar:

| İş | Ekranda | Kodda |
|---|---|---|
| Kaynak prosedürleri: WPS ve PQR kayıtları, paso parametreleri, kaynak şematiği çizimi | WPS, PQR sekmeleri | `pages.py`, `dialogs.py`, `diagram.py` |
| Dış kaynaklı standartların güncelliği: ASME, API, EN ISO vb. için en son sürüm Gemini + Google aramayla bulunur | Standartlar sekmesi | `standards_check.py` |
| Sertifika takibi: geçerlilik tarihi, "yakında dolacak / doldu" uyarısı | Sertifikalar sekmesi | `pages.py`, `database.cert_status` |
| ITP (Inspection and Test Plan, İngilizce) ve Kalite Planı (KP, Türkçe) üretimi: sipariş kalemlerinden API 5L, ISO 21809 ve DIN 30670-1 kabul kriterleri hesaplanır, Excel'e (arka planda) yazılır, siparişler revizyonlu saklanır | ITP sekmesi | `app/itp/`, `itp_page.py`, `itp_sekme.py` |
| Tablet erişimi: aynı veriyi yerel ağda tabletten okuma ve yazma | tarayıcı / APK | `sunucu.py`, `tablet/web/`, `tablet/android/` |

Kullanıcı ve yetki sistemi her şeyin üstündedir: Yönetici, Düzenleyici, Okuyucu. Her kayıt
değişikliği kim, ne zaman, önce ve sonra bilgisiyle kaydedilir.

## 2. Çalıştırma ve test

```bash
pip install PySide6 requests openpyxl
python main.py                                   # masaüstü (gerçek veriyle çalışır!)
python -m pytest tests -q -p no:cacheprovider    # bütün testler (tek süreçte uzun sürer; -n auto ile yaklaşık 3 dakika)
```

- Testler her zaman `tests` yolu verilerek çalıştırılır. Kök klasörde `arsiv/` altında eski
  deneme betikleri var, pytest onları toplamamalı.
- Testler gerçek veriye dokunmaz. Her test kendi geçici klasöründe veritabanı kurar.
  `tests/conftest.py` buna bir güvenlik ağı ekler: bir test gerçek `data/` ya da `yedek/`
  klasörüne SQLite bağlantısı açmaya kalkarsa bağlantı kurulmadan `GercekVeriHatasi` verir.
- `python main.py` ve `Tablet Sunucusu.bat` **gerçek veriyi** açar. Deneme için önce
  `data/` klasörünün kopyasını alın ya da aşağıdaki güvenli kalıbı kullanın.

**Güvenli deneme kalıbı** (programı gerçek veri olmadan açmak için):

```python
import os, sys, tempfile
sys.path.insert(0, r"D:\PROGRAMLARIM\QUALITY PROGRAM")
from app import database
g = tempfile.mkdtemp(); os.makedirs(g + r"\data")
database.DATA_DIR, database.DATA_FILE, database.BACKUP_DIR = g + r"\data", g + r"\data\data.json", g + r"\yedek"
db = database.Database()     # geçici klasörde, örnek veriyle kurulur
```

Masaüstü programın tek örnek kilidi (`app/tek_ornek.py`): aynı bilgisayarda ikinci kez açılamaz;
"Program zaten açık" uyarısı verir. Tablet sunucusu bundan etkilenmez.

## 3. Klasör haritası

```
QUALITY PROGRAM/
├── main.py                 giriş noktası: veritabanını açar, giriş penceresi, ana pencere
├── app/                    uygulama
│   ├── database.py         veri katmanı (SQLite): HER YAZMA BURADAN GEÇER
│   ├── kimlik.py           kullanıcı, şifre, rol, kilit, oturum, güvenlik kaydı (Qt'siz)
│   ├── cihaz.py            tablet cihaz eşleme kuralları: talep, onay / ret, kaldırma (Qt'siz)
│   ├── firma.py            firma adı + logo (ayarlar tablosu; Qt'siz)
│   ├── dil.py, dil_en.py   arayüz dili (_ / N_ / deger) ve İngilizce katalog (Qt'siz)
│   ├── main_window.py      ana pencere, yan menü, sekme geçişi, 3 sn yenileme
│   ├── pages.py            Ana sayfa, WPS, PQR, Standart, Sertifika sekmeleri
│   ├── dialogs.py          ekle / düzenle / detay pencereleri
│   ├── widgets.py, theme.py, config.py   ortak arayüz parçaları, iki tema, sabitler
│   ├── itp_page.py         ITP düzenleyicisi (başlık, kalemler, önizleme, Excel)
│   ├── itp_sekme.py        ITP sipariş listesi (aç, kopyala, onay, yeni rev, sil)
│   ├── itp_arka.py         Excel aktarımını arka plan iş parçacığında (QThread) yazar; pencere donmaz
│   ├── sayi_yazim.py       kullanıcı sayı girişinin tek okuyucusu / yazıcısı: TR virgül ondalık, nokta binlik (Qt'siz)
│   ├── sayisal_dialog.py   sayısal şartname çakışma penceresi
│   ├── musteri.py          müşteri kartı kuralları: ad tekilliği, durum, silme, birleştirme (Qt'siz)
│   ├── musteri_page.py     Müşteriler penceresi: liste, kart, birleştirme (ITP listesinden açılır)
│   ├── musteri_soru.py     benzer müşteri sorusu (Müşteriler penceresi ve ITP ortak)
│   ├── tek_ornek.py        masaüstü tek örnek kilidi (aynı bilgisayarda ikinci açılış engeli)
│   ├── itp/tablet.py       tablet için ITP/KP görünümü (özet, önizleme, Excel indirme)
│   ├── itp/onizleme.py     Excel kitabından sayfa modeli (hücre, birleşim, dolgu, logo): tablet sayfa önizlemesi
│   ├── sartname_sekme.py, sartname_page.py   Şartnameler: liste + düzenleyici, madde/grup pencereleri
│   ├── itp/                ITP motoru, Qt'siz (bkz. §6)
│   ├── itp/karar.py        ITP belge düzeyi kararları: KURUM_AŞ iki ondalık, mandrel (Qt'siz)
│   ├── giris_penceresi.py  giriş, ilk kurulum (yönetici) ve şifre değiştirme pencereleri
│   ├── yonetim_sayfalari.py   yalnız yönetici: Kullanıcılar, Değişiklik kaydı, Firma Bilgileri
│   ├── cihaz_sayfasi.py    yalnız yönetici: Cihazlar sayfası (stacked 10) + cihaz onay penceresi
│   ├── standards_check.py  standart sürüm kontrolü (Gemini; haftalık otomatik + elle)
│   ├── exporter.py, diagram.py   liste Excel aktarımı, WPS birleşim diyagramı çizimi
│   ├── sunucu.py           tablet sunucusu (HTTPS, port 8765)
│   ├── ozet.py             ana sayfa özeti (masaüstü ve tablet ortak)
│   └── search_utils.py     Türkçe harf katlamalı arama
├── tests/                  pytest (her modülün test_*.py dosyası)
├── tools/                  yardımcı araçlar (APK derleme, yönetici kurtarma, örnek çıktı, public kopya)
│   └── readme_ekran_goruntuleri.py   public README ekran görüntüleri (geçici DB + geçici ayar, kurgusal veri, İngilizce arayüz)
├── tablet/
│   ├── web/                tablet web arayüzü (HTML/CSS/JS, bağımlılıksız)
│   └── android/            tablet için WebView kabuğu (APK)
├── data/                   GERÇEK VERİ: kalite.db, TLS anahtarı, API anahtarı (git'e girmez)
├── yedek/                  otomatik yedekler (git'e girmez)
├── docs/                   el kitabı, mimari, kurulum, açık sorular, değişiklik günlüğü
│   ├── denetim/            Antigravity denetim talepleri ve raporları
│   ├── kaynak/             kaynak Excel/PDF listeleri (standart, sertifika)
│   ├── ornek-cikti/        örnek ITP/KP çıktıları
│   └── superpowers/        tasarım (specs) ve uygulama planları (plans)
└── arsiv/                  eski deneme betikleri ve .bak kopyalar (programın parçası değil)
    └── ice_aktarim/        eski data.json'a Excel içe aktarma betikleri (kalite.db varken çalışmaz; 2026-11-25'te tools/'tan taşındı)
```

## 3.1 Arayüz metni eklerken (TR/EN)

Program Türkçe ve İngilizce çalışır (`app/dil.py`). Kullanıcıya görünen her yeni metin:

- Fonksiyon içinde `_("Kaydet")`; değişkenli metin `_("{n} kayıt").format(n=n)` (f-string
  değil: katalog anahtarı sabit olmalı).
- Modül / sınıf sabitinde `N_("Durum")`, kullanıldığı yerde `_(sabit)` (dil program
  çalışırken değişir; içe aktarmada dondurulmaz).
- Veritabanına yazılan seçmeli değerler ("Aktif", "Geçti"…) Türkçe kalır; ekranda
  `dil.deger(v)`; açılır listede `addItem(dil.deger(v), v)` ve okuma `currentData()`.
- İngilizce karşılığı `app/dil_en.py`'ye eklenir. Unutulursa `tests/test_dil_katalog.py`
  kırmızı olur; İngilizce kip duman testi ekranda kalan Türkçe metni de yakalar.
- `_` bir fonksiyon/çağrı adıdır: "kullanılmayan değişken" için `__` kullanın (`_`
  ataması aynı fonksiyondaki `_()` çağrısını bozar).
- **Tablet** (2026-11-25): süreç dili masaüstünde `dil.ayarla` ile tek, tablet sunucusunda ise
  istek başına `with dil.istek_dili(dil):` (contextvars) ayarlanır; `_()` önce isteğin diline
  bakar. Sunucu metinleri `_()` / `N_()` ile sarılır, aynı katalogdadır. Web arayüzünde
  (`tablet/web/app.js`) metin `t("Kaydet")`, yer tutuculu `t("{d} kayıt", {d: 5})`, sabit
  sözlükte `N_("…")` (kullanıldığı yerde `t()`); `index.html` metinleri `data-t="…"`
  (aria-label için `data-t-aria`). Kayda giden seçmeli değerler yine Türkçe kalır, karşılaştırma
  ve renk eşlemesi Türkçe değerle yapılır. Kayıt tarihleri (`tarih`, `bitis`, `lastCheck`)
  ekranda dile göre biçimlenir (`tarihGoster`: tr `GG.AA.YYYY`, en `25 Nov 2026`); kayıtta ve
  sunucuya giden değer ISO kalır. Unutulursa `tests/test_dil_katalog.py` (web
  testleri: katalogda yok, yer tutucu uyuşmazlığı, sarılmamış Türkçe metin) kırmızı olur.

## 4. Önce okunacak beş dosya

Bu sırayla okumak programın iskeletini verir:

1. `main.py` (80 satır): açılış sırası. `Database()` → `oturum_ac` → `MainWindow`.
   Veritabanı hatası programı kapatmaz, mesaj gösterir.
2. `app/database.py` §5'te anlatılan kavramlarla birlikte. En önemli dosya.
3. `app/kimlik.py` yalnız üst kısmı: roller, `yetkili(rol, gereken)`, `giris`, `_olay`.
4. `app/itp/olustur.py` ve `app/itp/hesap.py`: ITP üretiminin kalbi.
5. `app/itp/kayit.py`: kayıt kuralları "Qt'siz kural dosyası" kalıbıyla yazılır. Yeni
   özellikler (`sartname.py`) aynı kalıbı izler.

## 5. Veri katmanı (`app/database.py`)

### 5.1 Dosya ve tablolar

- Veri `data/kalite.db` dosyasında, SQLite, WAL kipinde. 2026-10-30'dan önce
  `data/data.json` kullanılıyordu. İlk açılışta JSON doğrulanarak veritabanına taşındı;
  `data/kalite.db.tasindi` işareti taşımanın yapıldığını gösterir. `data.json` artık okunmaz.
- **Bölümler** (`SECTIONS`): `pqr`, `wps`, `std`, `cert`, `itp`, `sartname`, `musteri`. Her bölüm bir
  tablodur. Sütunlar: `id`, `sira`, `surum`, `veri` (kaydın tam JSON'u) ve listeleme için
  `veri`'den türetilmiş sütunlar (`TURETILMIS`). Yani **kaydın kendisi JSON'dur**: yeni bir
  alan eklemek şema değişikliği gerektirmez.
- Diğer tablolar: `degisiklikler` (her yazmanın kaydı), `kullanicilar`, `oturumlar`,
  `guvenlik` (giriş ve yetki olayları), `cihaz_kilit`, `cihaz_hata` (tablet giriş kilidi),
  `ayarlar` (firma adı, logo ve DIN 30670-1 üretim yöntemi `uretim_yontemleri`; `app/firma.py`),
  `cihazlar` (tablet cihaz eşleme; `app/cihaz.py`, şema 9).
- **Şema sürümü** `PRAGMA user_version` içinde, şu an `SEMA_SURUMU = 12` (`app/database.py`; sürüm
  geçmişi o satırın yorumundadır). Son yükseltmeler: 9 `cihazlar` tablosunu kurar ve bütün tablet
  oturumlarını siler (masaüstü bir kez "Tablet güvenliği güncellendi" der); 10 eski ITP
  görüntülerinde `Denetim` alan adını `firma` yapar; 11 şartname kaydına `musteri_id` ekler (göç
  müşteri kartlarının varsayılan şartname listesinden bağlar, belirsiz kalan müşterisiz kalır); 12 ITP
  kalemine açık kaplama standardını yazar ve sayısal karar anahtarına kaplama sınıfını ekler
  (`_kaplama_standardi_gocu`, kod partisi G / K0). Eski sürümlü dosya
  açılınca `_yukselt` önce `yedek/kalite_SEMA<n>_YEDEK_<zaman>.db` yedeğini alır, sonra
  yükseltmeyi tek işlemde yapar: ya hepsi olur ya hiçbiri.
- Her açılışta günlük yedek: `yedek/auto_kalite_<tarih>.db`, son 14 tanesi tutulur. Bozuk
  dosya ezilmez; `kalite_BOZUK_*.db` olarak kopyalanır ve `VeritabaniHatasi` verilir.

### 5.2 `Database` sınıfı: bellekte liste, diskte gerçek

- `Database()` açılınca bütün bölümleri belleğe liste olarak yükler: `db.get_wps()` bir
  `list[dict]` döndürür. Sayfalar bu listeyi gösterir.
- Yazma API'si bölüm başına aynıdır: `add_<b>(r)`, `update_<b>(i, r, anahtar=...)`,
  `delete_<b>(i, anahtar=...)`. Sıra hep aynıdır: **önce veritabanı, sonra bellek.** DB
  yazması başarısız olursa bellekteki liste değişmez.
- Her yazma, kayıt ve değişiklik kaydı satırıyla birlikte **tek SQLite işleminde** yapılır.
  Modül düzeyindeki iç fonksiyonlar `_ekle_ic`, `_guncelle_ic`, `_sil_ic`; birden fazla kaydı
  birlikte yazanlar (`rev_yaz`, `kilitli_sil`, `kilitli_duzelt_yaz`) `BEGIN IMMEDIATE` ile
  hepsini tek işlemde yapar.

### 5.3 Üç kavram: anahtar, sürüm, yenileme

Masaüstü ve tablet aynı dosyaya yazar. Bunun güvenli olması üç kavrama dayanır:

1. **Sürüm (`surum`)**: her kayıt her güncellemede 1 artar. Güncelleme ve silme "bu kaydı
   şu sürümdeyken gördüm" bilgisiyle yapılır. Arada başkası değiştirdiyse yazma reddedilir
   (`CakismaHatasi`) ve liste tazelenir. Buna iyimser kilit denir.
2. **Anahtar**: `db.anahtar(bolum, i)` kaydın kalıcı kimliğini ve sürümünü verir:
   `(id, surum)`. **Kural:** düzenleme ya da silme penceresi açılmadan önce anahtar alınır
   ve yazmaya verilir. Pencere açıkken liste 3 saniyede bir yenilenir, satır numarası (`i`)
   kayabilir; anahtar kaymaz.
3. **Yenileme**: `main_window` 3 saniyede bir `db.disaridan_degisti()` sorar. Tablet yazdıysa
   `yeniden_yukle()` listeleri tazeler. Liste nesneleri korunur, sayfalar aynı listeye
   bakmaya devam eder.

### 5.4 Yetki nerede denetlenir?

- Masaüstünde: `Database._yazma_oncesi()`. Okuyucu yazamaz (`YetkiHatasi`). Kilitli kayıt
  kuralları ilgili kural dosyasında (`itp/kayit.py`, `itp/sartname.py`) ve `Database`
  metotlarında ikinci kez denetlenir.
- Tablette: `app/sunucu.py` her istekte oturum jetonunu ve rolü denetler. Sunucu modül
  düzeyindeki `database.kayit_ekle/guncelle/sil` fonksiyonlarını çağırır. **Bu fonksiyonlar
  rol denetlemez**; denetim sunucu ucundadır. Sunucu yalnız `wps`, `pqr`, `std`, `cert`
  bölümlerine yazar (`BOLUMLER`). ITP / KP (5d-1 okuma + 5d-2 düzenleme): Okuyucu liste, bilgi ve
  önizlemeyi görür; Düzenleyici+ tablette yeni ITP / KP açar, taslağı düzenler, «Oluştur»da soruları
  cevaplar ve kaydeder (`/api/itp/secenekler`, `{id}/form`, `olustur`, `POST`, `PUT {id}`); satır
  hücrelerini düzeltir (`POST /api/itp/duzelt`, kaydetmez, kural masaüstüyle ortak). ITP yazması modül düzeyi `kayit_*` ile DEĞİL, `database.itp_ekle_yaz` /
  `itp_guncelle_yaz` ile yapılır: kurallar (`kayit.ekle_kontrol` / `guncelle_kontrol` / `musteri_kontrol`)
  yazma işleminin İÇİNDE (`BEGIN IMMEDIATE`) taze okunan listeyle denetlenir; masaüstü `add_itp` /
  `update_itp` de bu yoldan yazar. Ağır hesap (doküman, Excel) işlem dışında. İstemci `durum`,
  `rev_sira`, `son_aktarim`, `goruntu`, `onay` gönderemez (400). Onay, yeni rev, kopya ve taslak silme
  tablette vardır (5d-3: `{id}/onay`, `yeni-rev`, `kopya`, `DELETE {id}`). Müşteriye aktarım
  (`POST {id}/aktar`) ve kilitli revizyon silme yalnız masaüstündedir: sunucu Yönetici dahil herkese
  403 verir (kod partisi I); tablette «Excel indir» (`GET {id}/excel`) yerindedir. Kalem sayısı sınırı
  yoktur, yalnız 1 MB istek sınırı (413). Kaydet, önizleme güncel değilse önce Oluştur'u çalıştırır ve
  kaydetmez; sunucu formun soru sormadan oluştuğunu `duzenleme.kaydet_denetimi` ile denetler (409).
  Şartname tabletten görünmez (yalnız ITP formu için seçim satırları).
- Değişiklik kaydında `kaynak` sütunu yazmanın nereden geldiğini gösterir: `masaustu` ya da
  `tablet`.
- Tablet cihaz eşleme (spec 2026-11-26, `app/cihaz.py`): tablet ilk açılışta 32 baytlık rastgele
  **cihaz anahtarı** üretir (`localStorage["cihaz_anahtari"]`) ve girişte gönderir; sunucu yalnız
  SHA-256 özetini saklar. Şifre doğruysa ve (kullanıcı, cihaz) onaylıysa (son 30 günde kullanılmış)
  oturum açılır; değilse **202** ile 6 haneli kod + 10 dk geçerli bekleme jetonu döner, tablet
  `GET /api/cihaz/bekleme` (`X-Bekleme` başlığı) ile 3 sn'de bir sorar. Onayı yalnız **Yönetici**
  verir: masaüstünde kipli olmayan onay penceresi (3 sn yoklamada, bu oturumda talep başına bir kez)
  ya da **Cihazlar** sayfası (stacked 10; Onayla / Reddet / Kaldır), tablette onaylı cihazdaki
  Yönetici için "N cihaz onay bekliyor" şeridi (`GET /api/cihazlar`, `POST /api/cihazlar/<id>/onayla
  |reddet` gövde `{kod}`; kod farklıysa 409). Karar `BEGIN IMMEDIATE` altında, talep hâlâ bekliyor
  ve kod aynıysa yazılır (iki Yönetici yarışında yalnız biri). Kaldırma eşlemeyi ve o cihazın
  oturumlarını (`oturumlar.cihaz = "cihaz:<id>"`) siler. Şifre değişimi / sıfırlama, rol değişimi,
  devre dışı bırakma bekleyen taleplerin jetonunu da geçersiz kılar. Olaylar `guvenlik` tablosunda
  (`cihaz_onay_talebi`, `cihaz_onaylandi`, `cihaz_reddedildi`, `cihaz_kaldirildi`).
- Cihaz güvenliği sertleştirmeleri (kod partisi C, 2026-12-04): kararı verenin oturum cihazı talepteki
  cihazın aynıysa karar reddedilir (`cihaz.AyniCihaz`, 403); karar anında kararı verenin güncel rolü
  `BEGIN IMMEDIATE` altında okunur, etkin ve kilitsiz Yönetici değilse `KararYetkisiYok`; tablet
  girişinde `giris` olayı yalnız oturum açılınca yazılır (202 → `giris_onay_bekliyor`, 429 →
  `giris_bekletildi`); tablette Vazgeç `DELETE /api/cihaz/bekleme` ile talebi siler
  (`cihaz_talep_iptal`); doğrulanan şifre özeti kilit altında yeniden karşılaştırılır (`giris_iptal`);
  reddedilen karar denemeleri `cihaz_karar_reddedildi` olayıyla kaydedilir.
- Cihaz eşleme güvenlik varsayımları (V-CE-17/18/20, 2026-11-26; kullanıcıya sorulacak): Yönetici
  **kendi** yeni cihazının talebine tablet API'siyle karar veremez (403; tablet panelinde düğme yerine
  "masaüstünden onaylayın" notu, `kendi` alanı), masaüstünden onaylar. Kullanıcı başına yeni talep
  (yeni kod) en erken `cihaz.TALEP_ARALIGI_SN` = 60 sn arayla: daha erken doğru şifreli girişte aynı
  cihazın bekleyen talebi aynı kod ve kalan süreyle döner (yeni bekleme jetonu; masaüstünde yeni pencere
  açılmaz), başka cihaz 429 + `kalan_sn` alır. Reddedilen (kullanıcı, cihaz) `RET_BEKLEME_SN` = 15 dk
  yeni talep açamaz (429). Yönetici bir kullanıcının şifresini **sıfırlayınca** o kullanıcının onaylı
  cihaz eşlemeleri silinir (olay `cihaz_kaldirildi`, ayrıntıda "şifre sıfırlandı"); kullanıcının kendi
  şifresini değiştirmesi onaylı cihazları düşürmez.
- Tablet dili: sunucu her isteği `dil.istek_dili` içinde çalıştırır; dil geçerli oturumun
  kullanıcısının `kullanicilar.dil` değeridir (masaüstünde seçtiği dil), jetonsuz isteklerde
  (giriş) `X-Dil` başlığıdır ("tr" / "en"; yoksa ya da geçersizse Türkçe). Tablette menünün
  altındaki dil düğmesi ("English" / "Türkçe") `PUT /api/ben/dil` ile giriş yapmış kullanıcının
  kendi dilini değiştirir (her rol; masaüstünde de sonraki girişte o dil açılır). Açık düzenleme formunda kaydedilmemiş değişiklik varsa dil değişmez, "Önce değişiklikleri kaydedin ya da vazgeçin." uyarısı çıkar. `GET /api/katalog` arayüz çeviri sözlüğünü verir (jetonsuz yalnız `?dil=`).
  Belge çıktıları (ITP/KP önizleme ve Excel) dil değişmez; veritabanına Türkçe değerler yazılır.

## 6. ITP / Kalite Planı motoru (`app/itp/`)

Bütün klasör Qt'siz, saf Python. Bu yüzden tamamı arayüz açmadan test edilir; ileride tablet
de aynı kodu kullanacak.

### 6.1 Hat: girdi → Excel

```
Sipariş başlığı + kalemler (çap, et, kalite, PSL, kaplama...)
   │
   ▼  hesap.boru_hesapla(BoruGirdisi) → BoruSonucu       her kalem için API 5L kabul kriterleri
   │       veri: veri/api5l_47.py (API 5L 47. baskı tabloları)
   │             veri/iso21809.py + veri/din30670.py (kaplama kriterleri; kaplama.py okur)
   ▼  olustur.olustur(sablon, baslik, kalemler) → Dokuman
   │       şablon: sablon/itp_en.py | kp_ciplak.py | kp_kaplama.py
   │       metindeki {yer_tutucu}'lar ve {"blok": ...}'lar yer_tutucu.py ile doldurulur
   ▼  excel.excel_yaz(dokuman, yol)                     ITP (EN, 3 çalışma sayfası) ya da KP (TR) .xlsx
```

- **Veri modülleri** (`veri/`) standart tablolarının tek kaynağıdır. Bu dosyalara dokunan
  her değişiklik iki kişi (ya da iki ajan) tarafından standardın PDF metnine karşı
  doğrulanır. Kapsam bugün yalnız SAWH borudur.
- **Şablonlar** Python veri dosyalarıdır: `BOLUMLER` listesi, her bölümde `satirlar`, her
  satırda aktivite, karakteristik, kabul, frekans, kayıt, denetim alanları. Şablon yalnız
  metin ve yer tutucu taşır; **sayı yazmaz**. Sayılar `hesap.py`'den gelir.
- **Yer tutucular**: `"{et_formul}"` gibi metin içi adlar kalem başına doldurulur ve
  kalemler arasında gruplanır ("Items 1-4: <formül>"). `{"blok": "ebat"}` kalem tablosu
  basar; `{"elle": ...}` Excel'de "ELLE GİRİLECEK" olarak çıkar. Tanımsız bir ad sessizce
  geçmez, `SablonHatasi` verir.
- **Kabul kriteri hücresi (2026-11-03):** Excel'de kabul alanı 8 alt sütundur
  (`kabul_izgara.py`). Metin satırları alanın tamamına, kalem tabloları ("Nom. | Min. | Maks.",
  kimya "Element | kalite") gerçek alt hücrelere yazılır; Word ITP'lerdeki iç tabloların karşılığı.
  Çekme satırı şablonda `"kalite_basina": True` ile kalite başına satırlara açılır; uzama (Af)
  `hesap.uzama_af` ile et kalınlığı başına hesaplanır (numune genişliği 40 mm, ayar
  `api5l_47.PARAMETRELER`). Frekans hücresi yalnız kısa sıklık taşır; ek şartlar ve atıf kabul
  hücresinin altındadır.
- **Kaplama standardı ve DIN 30670-1 (Plan 7, kod partisi G / K0):** kalem kaplama standardını açıkça
  taşır (`Kalem.dis_kaplama_standardi`; seçenekler dış kaplamaya göre `dokuman.DIS_KAPLAMA_STANDARTLARI`:
  3LPE → ISO 21809-1 / DIN 30670-1, 3LPP → ISO 21809-1, FBE → ISO 21809-2, çıplak → yok; ilki
  varsayılan; alanı olmayan eski kayıt varsayılanla aynı davranır). Masaüstü kalem tablosunda
  «Kaplama Standardı» ve «DN» sütunları vardır; standart değişince sınıf / DN / kalınlık sıfırlanır.
  DIN kaleminde sınıf N / S (Tabelle 1), `dn` (1–4000, yalnız DIN kaleminde) ve kalınlık mm verilir
  (boş = Tablo 3 n değeri, `kaplama.din_kalinlik`; girilen değer standardın en düşüğünün altındaysa
  uyarı, engellemez). Epoksi (FBE) kalemde kat kalınlıkları µm girilir («50 + 300», boş = standart;
  `Kalem.kat_kalinliklari_um`). DIN referans satırı (ITP Spec. 7, KP Ş.6) yalnız DIN kalemli
  siparişte listelenir (`KOSULLU_SARTNAMELER`). DIN soyulma satırı firmanın ekstrüzyon yöntemine göre
  basılır (YÖNETİM → Firma Bilgileri, varsayılan sarma; belgede `Dokuman.ekstruzyon`). TR belgede
  ISO / DIN atıfları «Tablo», EN'de «Table» (`kaplama.atif_dili`). DN ↔ boru çapı eşlemesi için EN 10220
  PDF'i yok (V-P7-2). Excel Genel Bilgi'de kat girilmiş FBE kalemi «FBE(350µm)» yazılır.
- **Excel aktarımı arka planda (kod partisi D):** «Excel'e aktar» çalışma kitabını `itp_arka.py`'deki iş
  parçacığında yazar; aktarım sürerken düğme «Aktarılıyor…» der, sayfa salt okunurdur, listeye dönüş,
  başka kayıt açma, müşteri onayı, tema / dil değişimi ve pencere kapanışı engellenir («Excel aktarımı
  sürüyor; bitmesini bekleyin.»). Aktarım sonucu BAŞLARKEN alınan kayıt anahtarına yazılır; dosya yazıldı
  ama kayda geçmediyse yol ile birlikte tek hata gösterilir (dosyayı müşteriye göndermeyin).
- **Sayı yazımı (kod partisi B):** kullanıcı sayı girişleri `app/sayi_yazim.py` `sayi_oku` / `sayi_yaz` ile
  okunur. Türkçe arayüz: virgül ondalık, nokta binlik («1.500» = 1500, «1,5» = 1,5, «2,500» = 2,5); bozuk
  gruplama («1.5», «12.34») hatadır. İngilizce arayüz tersi. Tablet JS eşi `sayiOku`. Kayıttan alana
  yüklenen sayı arayüz dilinde yazılır; masaüstü dil geçişinde alan eski dille okunup yeni dilde yazılır.
- `hesap.excel_round` Excel'in ROUND davranışını taklit eder. Eski Excel çıktılarıyla birebir
  aynı sayılar bu yüzden çıkar; Python'un `round`'u kullanılmaz.
- Test basıncının gösterimi (V-K-1, S1): belgede yazılan hidrostatik test basıncı, seçili şartnamenin
  kurumu KURUM_AŞ ise ya da müşteri KARTININ adı (kart yoksa başlıktaki ad; V-M-31) KURUM_AŞ ile
  başlıyorsa en çok iki ondalık bar kalır
  (163,7; 180). Müşteri adında kural önek kuralıdır: Türkçe katlamadan sonra ad "KURUM_AŞ" ile
  başlar ve ardından harf/rakam gelmez ("KURUM_AŞ A.Ş.", "kurum_as" tanınır; "KURUM_AŞBORU" tanınmaz;
  "KURUM_AŞ BORU LTD." gibi adı KURUM_AŞ ile başlayan başka firma da tanınır). Şartname kurumunda tam
  eşitlik kalır; liste `app/itp/karar.py` içindeki `IKI_ONDALIK_KURUMLAR`'dır. Diğer tüm belgelerde
  bar tam sayıdır: API 5L 10.2.6.4 gereği en yakın 0,1 MPa (= 1 bar); tam yarımda ISO 80000-1
  Kural A (API 5L 4.2) ile çifte yuvarlanır (162,5 → 162; 163,5 → 164). Yuvarlama yalnız gösterimdedir
  (`hesap.basinc_yuvarla`); hesap değerleri yuvarlanmaz. "limited acc. to Table 26" notu değişmez.
  Kilitli revizyon anlık görüntüsündeki metni korur; yeni kural yalnızca yeniden oluşturulan
  taslaklara işler.

- **Görünmez karakter (EK-1 / D-D1, 2026-11-23):** Excel'e yazılamayan kontrol karakteri (NUL, VT, FF,
  ESC vb.) bir alanda varsa `excel._yaz` anlaşılır `ValueError` verir: hücre adresi ve değerin kısa
  önizlemesiyle "Belgede Excel'e yazılamayan görünmez karakter var (<hücre> hücresi: …); alanı düzeltin."
  Masaüstünde hata kutusu çıkar; tablet Excel isteğini 409 ile yanıtlar. Sessizce atlanmaz.

### 6.2 Sipariş kaydı (Plan 5a): `kayit.py`, `goruntu.py`

- Her sipariş revizyonu `itp` bölümünde ayrı bir kayıttır. Durumlar: `taslak` → müşteri
  onayıyla `onayli` (kilitli) ya da "Yeni rev"le `revize` (kilitli).
- Kilitli revizyonun Excel'i yeniden hesaplanmaz. Kilitlenirken dokümanın JSON anlık
  görüntüsü (`goruntu.yaz`) kayda yazılır; sonradan hep o görüntüden üretilir. Böylece
  standart verisi düzeltilse bile müşteriye gitmiş doküman değişmez.
- Kilitlenen görüntü son Excel aktarımıdır (müşteriye giden). Kayıt o aktarımdan sonra
  değiştiyse "Müşteri onayı" bunu sorar (`kayit.aktarimdan_sonra_degisti`); onaylanırsa yine
  son aktarım kilitlenir, sonraki değişiklikler yeni revizyona kalır.
- Kilitli kaydı yalnız Yönetici, gerekçe yazarak silebilir; bu bir güvenlik olayıdır.

### 6.3 Şartname kütüphanesi (Plan 5b): `sartname.py`, `kontrol.py`

- Müşteri ya da idare şartnamelerinin (KURUM_AŞ, KURUM_B, örnek proje) standarttan farklı istediği
  maddeler. Her şartname revizyonu `sartname` bölümünde bir kayıttır: `taslak` →
  "Yürürlüğe al" ile `yururlukte` (kilitli); taslaktan yeni rev açılırsa taslak `revize` olur.
- Her madde bir **kontrol anahtarına** bağlanır (`kontrol.py` içindeki `KONTROLLER`, örn.
  `hidrostatik`, `et_kalinligi`). Şablon satırları bu anahtarlara `SATIRLAR` ile eşlenir.
  Böylece madde bir kez yazılır, hangi doküman (ITP / KP) kullanılırsa onun satırına
  uygulanır. Farklı işler (ör. gösterge kalibrasyonu ile test basıncı) ayrı anahtar alır.
- Arayüz (5b-2a): "Şartnameler" sayfası (`sartname_sekme.py` liste, `sartname_page.py`
  düzenleyici + `MaddeDialog` / `GrupDialog`). Madde penceresi tam doğrular
  (`madde_dogrula(tam=True)`). Kilitli kaydı Yönetici "Gerekçeyle düzelt" ile düzeltir.
- Başlangıç taslakları (5b-2b): `tools/sartname_baslangic.py`, boş kütüphaneye KURUM_AŞ (5120, 5410), KURUM_B
  Genel ve KURUM_B Özel Teknik taslaklarını ekler (içerik `tools/sartname_baslangic/*.json`; kütüphane
  doluysa dokunmaz). Gerçek veride kullanıcı bir kez, program ve tablet sunucusu KAPALIYKEN
  çalıştırır (komut "evet" onayı ister). Belirsiz maddeler
  `docs/ACIK-SORULAR.md` V-5b-*.
- **Başlangıç taslaklarındaki sayısal maddeler (Plan 5c-4e).** KURUM_AŞ 5120 (21), KURUM_AŞ 5410 (7) ve
  KURUM_B Özel (9) taslaklarında şartname belgesinde değeri açıkça yazan maddeler `sayisal` olarak da
  girilidir (id `s1`…; kaynak tablosu `docs/denetim/SAYISAL-MADDE-KAYNAK-2026-12-01.md`: şartname,
  madde, kriter, değer, sayfa, alıntı; eklenmeyenler nedenleriyle). Karşılığı olan ek satır maddeleri
  silinmedi; aynı değeri iki kez söylememek için Şartnameler sayfasında okuyup silmek kullanıcı işidir
  (ACIK-SORULAR V-5c4e-1). **Zaten 5b-2b taslaklarını yüklediyseniz:** program ve tablet sunucusu
  KAPALIYKEN `python tools/sartname_baslangic.py --sayisal` ("evet" onayı); yalnız TASLAK kayıtlara
  ekler, mevcut maddelere dokunmaz, kilitli kaydı atlayıp «Yeni rev» ister, tekrar çalıştırmak zararsızdır.
  Boş kütüphanede eski komut maddeleri zaten içerir.
- Tasarım: `docs/superpowers/specs/2026-11-01-itp-plan5b-sartname-kutuphanesi-design.md`.
- **Sayısal maddeler (Plan 5c-4a: model + katalog; motor 5c-4b'de).** Bir `sayisal` madde bir
  **kritere** değer verir; kriterin anlamı tek yerde, `app/itp/kriter_katalog.py`
  `SAYISAL_KRITERLER`'dedir (54 kriter: API 5L boru + ISO 21809-1/-2 kaplama). Her kriterde:
  kontrol anahtarı, tür (`tolerans` dar bant sıkı · `min` büyük sıkı · `maks` küçük sıkı · `aralik`
  · `yonsuz`), standart birim + izinli birimler ve çevirme katsayıları (ör. `%t`, `%D`, `%L`,
  `MPa`, `%SMYS`, `µg/cm²`), standart değerin yeri (`BoruSonucu` alanı, ISO 21809 satırı ya da
  Table 2), gösterim yeri (yer tutucu / blok / üretici) ve standart dayanağı. "Hangi yön sıkı"
  kullanıcı seçmez; kataloğun yönleri PDF'e karşı iki ajanla doğrulandı
  (`docs/denetim/KRITER-KATALOGU-PDF-DOGRULAMA-2026-11-27.md`). `KONTROLLER[k]["kriterler"]`
  katalogdan türetilir; eski `charpy` adı yalnız okunur.
- Madde alanları: `kriter`, `birim`; değer türe göre `alt` (min) / `ust` (maks) / ikisi (aralık) /
  `eksi` + `arti` (tolerans, **ikisi de işaretsiz pozitif**) ya da `carpan` (standart değerin katı,
  ör. "API değerinin %50'si" = 0,5). İsteğe bağlı: `bos_uc` (boş uç "standart" kalır | "sinirsiz"),
  `cap_aralik` / `et_aralik` (bir uç boş = açık uç) + `cap_dahil` / `et_dahil` (`[alt, üst]`
  dahil mi; eksik = dahil), `kalite` (kalite listesi), `metin` {tr, en}; kod partisi E1'den: `kesin`
  (kaplama en az / en çok maddesinde kesin eşitsizlik), `tavan` (formül + tavan), `yalniz_tam_kalinlik`
  (mandrel maddesi yalnız tam kalınlıkta).
- İki denetim katmanı: `madde_dogrula` her yazmada **yapıyı** denetler ve eski maddeyi (serbest
  birim, tolerans için alt/üst) reddetmez — kilitli eski kayıtlar yazılabilir kalır.
  `madde_dogrula(..., katalog=True)` (yürürlüğe almada; 5c-4c madde penceresinde) ayrıca birimin
  katalogda olmasını, değer alanının kriter türüne uymasını ve eski adı denetler. Sayı girişi
  `sartname.sayi_oku` (arkada `app/sayi_yazim.py`, §6.1 «Sayı yazımı»): arayüz dilinin kuralıyla okunur.
- Siparişe özel sayısal karar (aynı katmanda iki şartname farklı değer verirse cevap):
  `siparis_ozel`'de `sutun` = `karar.SAYISAL_SUTUN`, `kriter`, `kalem` {D, t, grade}, `deger`
  (kendi değeri ya da `{"madde": [şartname id, madde id]}`); biçimi `kayit._siparis_ozel_kontrol`
  denetler, "Sipariş kararlarını temizle" siler. 5c-4b gelene kadar `uygula` hem sayısal maddeyi
  hem sayısal kararı anlaşılır hatayla reddeder.
- Doküman modelinde varsayılanlı yeni alanlar: `Iz.kiyas` ("siki" / "gevsek" / "esit" /
  "karisik" / "kiyassiz"), `BoruSonucu.sartname_degerleri` (`hesap.SartnameDegeri` kayıtları).
  Eski kilitli görüntüler aynen okunur (fikstür `tests/veri/goruntu_5c4a_oncesi.json`).
- Tasarım: `docs/superpowers/specs/2026-11-26-itp-plan5c4-sayisal-maddeler-design.md`.

### 6.4 Şartnamelerin siparişe uygulanması (Plan 5c): `uygula.py`, `siparis_secim.py`

- Hat: `olustur` → `uygula(dokuman, secim, kayitlar, siparis_ozel)` → `excel_icin` (Excel'de
  uygulanmaz satırlar çıkar). Her `Satir` kontrol anahtarını (`kontrol`), uygulanmaz gerekçesini
  ve izlerini (`izler`: hangi madde ne yaptı) taşır; `Dokuman.notlar` uygulanamayanları söyler.
- Öncelik: sipariş kararı > özel teknik > genel > standart. Ek satır maddesi şablon satırıyla
  birleşir: "Ek şart" metni standart metnin arkasına, "Yerine geçer" yerine; referansa
  "Ş.n madde" eklenir. Uygulanmaz da katmana tabidir.
- Satır seçimi: madde kontrolün ilk satırına (ve devam satırlarına) yazılır; `TUM_SATIRLAR`
  kümesindeki kontrollerde kontrolün her geçişine (kalibrasyon / kalibrasyon kontrolü gibi ayrı
  anlamlı satırlar). Dokümanda kendi satırı olmayan kontrol `YEDEK_SATIR`'daki satıra yazılır
  (KP: numune alma → Lot, bobin et kalınlığı → Et kalınlığı); uygulanmaz maddeleri ve sipariş
  kararları taşınmaz, taşınan madde satırın uygulanmazını ezemez. Yedek satır çelişkisinin cevabı
  `tasinan` ile saklanır; başka şablonda o kontrolün kendi satırı varsa "kontrol edin" notu düşer.
- Motor soru sorar ama Qt bilmez: `CakismaSorusu` (aynı katmanda farklı değer) ve `CeviriSorusu`
  (doküman dilinde metin boş) istisnalarını sayfa yakalar, kullanıcıya sorar, cevabı sipariş
  kaydının `siparis_ozel` alanına yazar ve motoru yeniden çalıştırır (`itp_page._sartname_uygula`).
  Soru sayısında sınır yok; cevaplanmış soru yeniden gelirse (cevap işlenmemiş: program hatası)
  döngü hata vererek durur.
- Mandrel sorusu (V-K-2b): kılavuzlu bükme mandrel çapı (Denklem 5) boru dış çapının iki katından büyük çıkarsa (Agb > 2D; tam 2D sorulmaz)
  «Oluştur» kullanıcıya sorar: «Anlaşmaya bağlı» yaz / hesaplanan değeri yaz / değeri elle gir (en çok
  hesaplanan değer) / vazgeç. Cevap `siparis_ozel`'e (sütun `mandrel`, anahtar D-t-kalite) yazılır, aynı kalem
  için yeniden sorulmaz; D ya da t değişirse yeniden sorulur. Okuyucu ve tablet soru görmez: cevap kayıtlıysa
  cevaplı belge, değilse "kaydı açıp Oluştur'da cevaplayın" hatası. Motor tarafı `MandrelSorusu` (`yer_tutucu.py`).
  Sonuç: cevapsız mandrel sorusu olan bir taslakta tablet önizlemesi, onay ve «Yeni rev» durur
  (belge üretilemez); düzenleme yetkisi olan biri kaydı açıp «Oluştur»da cevaplayana kadar sürer.
  Onay ve «Yeni rev» belge üretimine yalnız taslağın son Excel aktarımı yoksa başvurur; aktarım
  varsa kilide o aktarım girer, ama onay ekranı "son aktarımdan sonra değişti" sorusunu sorar.
- Ekran (5c-2): ITP sayfasında "Şartnameler…" düğmesi (`SartnameSecDialog`: yürürlükteki
  revizyonlar + isteğe bağlı gruplar). Önizlemede satır no'sunun önünde işaret (`⇄` yerine geçer,
  `+` ek şart, `★` yeni satır, `⊘` uygulanmaz, gri), ipucunda izler; ağacın başında "Notlar".
  Qt'siz yardımcılar `siparis_secim.py`'de (5d tablet de kullanacak).
- Önizlemede düzeltme (5c-3): satır seçilip "Hücreyi düzelt…" (düğme / sağ tık). Düzeltme
  `siparis_ozel`'e satır hedefli karar olarak yazılır (`satir` = karakteristik kökü, `sira`);
  motor bunları en son ve yalnız o satıra uygular (`_Is.hedefli_uygula`), yeniden oluşturmada kalır.
- 3rd Party / müşteri denetim kodu (2026-12-01; kod partisi H, 2026-12-07): aynı pencerede
  `denetim_ucuncu` / `denetim_musteri` sütunları; kod `app/itp/denetim_kodu.py` ile doğrulanır ve tek
  biçime getirilir (H, W, SW, R, C, I; birden çok kod eğik çizgiyle «W/R», girişte , / ; kabul; yüzde
  «W x 10%»; eski «, » kayıtlar aynen geçerli). Sipariş geneli varsayılan: ITP sayfasında «Denetim
  kodları…» düğmesi (tek `denetim_ayar` girdisi, uygulanmaz olmayan her satıra yazılır); satır
  istisnası «Hücreyi düzelt…» ile üstüne işlenir ve aynı kontrolün devam satırlarına yayılır; «Denetim
  yok (varsayılanı uygulama)» kutusu açık boş istisnadır. Kayıt denetimi yalnız hedefli kararda kabul
  eder; tablet satır istisnasını düzeltir ama sipariş geneli ayarı değiştiremez. KP'de iki sütun
  varsayılan yoktur; «Denetim kodları…»ta işaretlenince 3'RD PARTY + MÜŞTERİ DENETİMİ sütunları Excel'e
  eklenir (`Dokuman.kp_denetim_sutunlari`); sütunsuz KP'de müşteri kodu «Excel'e yansımaz» notu düşer.
- Sayısal maddeler (Plan 5c-4b, boru kriterleri): `sayisal.py` iki aşamalı çalışır. (1) `olustur(...,
  sayisal=sayisal.hazirla(secim, kayitlar, siparis_ozel))` kancası standart `BoruSonucu`'nu metin
  kurulmadan ÖNCE değiştirir: kalem başına K10 (çap / et aralığı, açık uç + dahil bayrağı, kalite
  listesi), katman (sipariş > özel > genel; ezilene not), birim çevirme (`kriter_katalog.standart_birime`,
  yalnız kanonik birim; kayıttaki birim kanonik değilse anlaşılır hata), çarpan (standart × c),
  Table 11 dipnot a (et eksi toleransı daralınca «standart kalır» artı uç bant korunacak kadar büyür),
  Charpy enerjisi tam boy J sayılır ve alt boy numuneye 9.8.1.1 ile ölçeklenir, ortalamadan tekil
  yeniden türetilir; kıyas Table 8 tam boy değerle (V-5c4-36).
  Uygulanan değer `BoruSonucu.sartname_degerleri`'ne (`SartnameDegeri`: standart, uygulanan, ifade,
  madde, kıyas) yazılır; formül yer tutucuları (`et_formul`, `cap_*_formul`, `oval_*_formul`,
  `dogrusallik`) ve bloklar (`et_min_max`, `cap_*`, `cevre_govde`, `ovallik_mm`, `test_basinci`,
  `charpy`, `mandrel`, yeni `tutma_suresi`, `cvn_sicaklik`) aynı değerden yazar (dokümanda yalnız
  şartname değeri; V-5c4-8). (2) `uygula` çözümü standart sonuçlardan yeniden hesaplar; doküman
  farklıysa (kanca verilmemiş) program hatası. Satıra `Iz(etki="sayisal", sutun=kriter, kiyas)`,
  kabul atfına "Ş.n madde" ve notlar (`aralik_disi`, `ezildi`, `karsiligi_yok`, `uyari`) eklenir.
- Motor kuralları (kod partisi E1, 2026-12-07): et eksi toleransı Table 11'den küçük verilince kütle artı
  toleransı API 5L 47 9.14.2'ye göre yüzde puanı kadar büyür (`sayisal.kutle_artisi`); şartname eksi ve
  artıyı birlikte verirse dipnot a uygulanmaz; `p_tavan` API test basıncının altındaysa iz «gevşek» ve
  not; aralık çakışmasında varsayılan aday en uçlar birleşimidir (seçilirse karara `birlesim` işareti
  yazılır); `kesin` / `tavan` / `yalniz_tam_kalinlik` alanları motorda işlenir. Madde penceresinde çarpan
  ORAN olarak girilir (0,75) ve 10 ve üstü onay ister; sayısal maddeye TR / EN açıklama metni girilir.
- Sayısal karar anahtarı (kod partisi G / K0): kaplama kriterlerinde (D, t, kalite, sınıf), API 5L
  boru kriterlerinde (D, t, kalite) (`karar.sayisal_anahtari`, `sinif_anahtarli`); aynı D / t / kalitede
  A ve B sınıflı kalemlerde boru çakışması tek kez sorulur. Kaplama kriteri için çakışma ve karar
  sınıf başınadır; pencere kararın kapsamını yazar (`sayisal.karar_kapsami`).
- Kaydet (V-KP-74, kod partisi K0): ITP sayfasında Kaydet, önizleme güncel değilse önce Oluştur'u
  çalıştırıp önizlemeyi gösterir ve KAYDETMEZ (durum satırı: «Önizleme oluşturuldu; kaydedilmedi…»);
  ikinci Kaydet kaydeder; önizleme güncelse doğrudan kaydeder. Tablet aynı kuralı izler (dikey düzende
  Önizleme görünümüne geçer).
- Kıyas (K5): standart birimde, 0,01'e yuvarlanmış; min büyük sıkı, maks / tolerans küçük sıkı;
  karışık → ⚠. Önizleme ve tablette işaret mevcut işaretin yanına (`+⚠`, `✔`); eşit ve standartta
  değer yoksa işaret yok, ipucunda yazar. Excel'de işaret YOK (test). Aynı katmanda iki şartname
  farklı değer verirse `sayisal.SayisalCakismaSorusu` (olustur'dan yükselir; sıkı aday varsayılan:
  etkin değerlerle — dipnot a uygulanmış, boş uç standartla dolu — taraf taraf baskın aday, yoksa
  dar bant, eşitse sıkı eksi):
  ekran `_sayisal_sor` ile sorar, cevap `siparis_ozel`'e (`sutun: "sayisal"`, `deger.madde`) yazılır;
  kayıt / tablet yolunda "cevaplanmamış soru" hatası.
- Kaplama sayısal kriterleri (Plan 5c-4d, ISO 21809; kod partisi G: DIN 30670-1): standart değer
  `veri/iso21809.py` / `veri/din30670.py` KRITERLER satırından, kalemin kaplama standardına (3LPE / 3LPP →
  ISO 21809-1, sınıf A / B / C; FBE → ISO 21809-2; DIN 30670-1 kalemi `d1_*` kriterleri) göre; toplam kalınlık ISO Table 2 (`kaplama.toplam_kalinlik`) / DIN Tablo 3 (`kaplama.din_kalinlik`). Değer `BoruSonucu`
  alanına değil yalnız `sartname_degerleri`'ne yazılır; KP kaplama üreticisi
  (`kaplama_kriterleri`), ITP kaplama yer tutucuları (`yer_tutucu.kaplama_degeri`),
  `kaplama_kalinligi` bloğu (dayanak "Ş.n madde") ve Excel genel bilgi ("3LPE(3mm)") oradan yazar.
  Kıyas kaplama sınıfına göre; `aralik`: alt uç büyük, üst uç küçük sıkı. İz / atıf kriterin
  kendi satırına (standardın bölümü; KP'de kriter adıyla satır). Kaplaması uymayan kaleme madde
  uygulanmaz ("aralık dışı" notu); siparişte girilen toplam kalınlık (Table 2'den farklı) maddeyi
  ezer ("ezildi" notu). Varsayımlar V-5c4d-*.
- Sayısal madde girişi (Plan 5c-4c). Şartnameler sayfası → "Madde ekle / düzenle" → tür "Sayısal":
  (1) Kontrol ve kriteri seçin; pencere kriterin türünü ("Tolerans", "En az", "En çok", "Aralık")
  ve "Standart değer örneği"ni (standardın dayanağı; kaplamada ISO 21809 satırının değeri) gösterir.
  Standart değeri program uydurmaz; boru kriterinde değer kaleme göre siparişte hesaplanır.
  (2) Yalnız türe uygun alanlar açıktır: tolerans için "Eksi tolerans" ve "Artı tolerans" (işaretsiz,
  örn. 0,04), en az için "Alt sınır", en çok için "Üst sınır", aralık için ikisi. Birimi açılır
  listeden seçin (listede yalnız o kriterin birimleri vardır). Tolerans / aralıkta boş bıraktığınız
  uç için "Boş uç" seçimi: "Standart kalır" (varsayılan) ya da "Sınırsız".
  (3) "Standart değerin katı (çarpan) olarak gir" kutusu: değeri standardın katı (oran) olarak
  girersiniz (KURUM_AŞ gibi "API değerinin %50'si" için 0,5); bu durumda birim ve diğer değer alanları
  kapanır.
  (4) Çap / et aralığı isteğe bağlıdır: bir ucu boş bırakırsanız o uç açıktır; dolu uçta "dahil"
  kutusu ucun aralığa dahil olup olmadığını söyler ("T > 12,5" için ucu dahil değil yapın). Kalite
  kutusuna virgülle ayrılmış kaliteler yazarsanız madde yalnız o kalitelere uygulanır.
  (5) Sayıyı arayüz dilinin kuralıyla yazın (Türkçe: virgül ondalık, nokta binlik; "1.500" = 1500,
  "1,5" = 1,5, "1.5" hata). Yazdığınızın okunan değeri alanların altında görünür. (6) Tabloda özet ("−0.04 mm / std. artı · t ≤ 8.7"), farenin üstünde tam ifade
  ve standart değer örneği çıkar. (7) Yürürlüğe alırken aynı kriterin iki maddesi aynı çap / et /
  kalite aralığına düşüyorsa program uyarır; aralıkları ayırın.
- Sayısal çakışma penceresi (Plan 5c-4c): siparişte iki şartname aynı kriter ve kaleme farklı değer
  verirse pencere açılır: adaylar (şartname, madde, değer; ✔ sıkı, ⚠ gevşek) ve "Kendi değerim"
  (eksi/artı ya da alt/üst + birim, yalnız o kalem için). Sıkı olan hazır seçilidir. "Vazgeç"
  denirse doküman oluşmaz. Cevap siparişe kaydedilir; "Sipariş kararlarını temizle" siler.
- Tablet aynı soruları sorar (Plan 5d-2): soru soyutlaması ve durumsuz soru döngüsü Qt'siz
  `app/itp/duzenleme.py`'de. Motor soruları istisna olarak yükseltmeye devam eder; `ISLEYICILER` her
  soru sınıfını (`CakismaSorusu`, `CeviriSorusu`, `MandrelSorusu`, `NumaraOnekiHatasi`,
  `SayisalCakismaSorusu`) bir `Soru`ya (tür, kararlı anahtar, seçenekler, serbest alan) çevirir ve
  cevabı `siparis_ozel`'e yazar. `hazirla(girdi, ortam, cevap, sorulan)` masaüstü `olustur` sırasını
  izler; soru kalırsa `SoruGerekli` (o ana kadarki `siparis_ozel` ile), eski soruya cevap `SoruDegisti`,
  aynı anahtar yeniden gelirse program hatası. Çakışma / çeviri cevabının yazma kuralı
  (`sartname_cevabi_yaz`) masaüstüyle ORTAK (masaüstü `_sartname_uygula` onu çağırır). Yeni soru türü
  eklenirse `tests/test_itp_duzenleme.py` kayıt defteri testi işleyici yazılana kadar kırmızıdır.
- Tasarımlar: `specs/2026-11-06-itp-plan5c1-uygulama-motoru-design.md`,
  `specs/2026-11-08-itp-plan5c2-siparis-ekrani-design.md`,
  `specs/2026-11-26-itp-plan5c4-sayisal-maddeler-design.md`. Örnek: `tools/ornek_cikti_sartnameli.py`
  (5c-4b: kurgusal sayısal şartnameyle `KP-ciplak-sayisal-ornek`).

### 6.5 Müşteri listesi

Müşteri serbest metin değildir; listeden seçilir. Kurallar tek yerde, Qt'siz `app/musteri.py`'dedir
(ad tekilliği, durum, silme); KURUM_AŞ önek tanıması `app/itp/karar.py`'dedir; pencere `app/musteri_page.py`, ITP tarafı
`app/itp_page.py` / `app/itp_sekme.py`. Veritabanı şeması 8: `musteri` bölümü.

- **Nereden açılır:** ITP listesindeki "Müşteriler…" düğmesi (kipli pencere). Listede aktif müşteri
  yokken "Yeni" önce müşteri eklemeyi ister; müşteri eklenmeden ITP açılmaz. Yan menüde ayrı sayfa
  yoktur, sekme indeksleri değişmedi.
- **Alanlar:** Ad (zorunlu, tam unvan), varsayılan şartnameler (birden çok; şartname kütüphanesindeki
  ailelerden), iletişim alanları: yetkili kişi, telefon, e-posta, adres (hepsi isteğe bağlı metin;
  belgeye girmez; e-postada yalnız "@" denetlenir; V-M-1), durum (aktif / pasif).
  "Basınç iki ondalık" kutusu yoktur; kural müşteri adından çıkar (aşağıda).
- **Yetki:** ITP yazabilen herkes (`kimlik.DUZENLEYICI` ve üstü) ekler ve düzenler; okuyucu listeyi
  görür, değiştiremez. Tablet müşteri listesini görmez (ITP formu için yalnız seçenekler gider).
- **Pasif / silme:** Bir ITP kaydında kullanılmış müşteri silinemez, pasife alınır. Pasif müşteri
  yeni kayıt ve kopya için seçilemez; pasif müşterili kayıt açılıp okunur ama taslağı kaydedilemez,
  onaylanamaz, ondan kopya ya da yeni rev açılamaz ("Müşteri '<ad>' pasif; önce müşteri listesinden
  etkinleştirin."; V-M-9). Müşterisi boş (eski) kayıt da açılıp okunur; müşteri atanmadan
  onaylanamaz ve yeni rev açılamaz (V-M-5). Kural `kayit.musteri_kontrol` ile veritabanı katmanında
  uygulanır; arayüz hatayı mesaj kutusunda gösterir. Pasif / müşterisiz taslakta "Excel'e aktar"
  dosyayı HİÇ yazmaz: dosya yazılmadan önce aynı kural sınanır, tek hata çıkar (O-1). Kullanılmamış müşteri silinebilir (silme /
  birleştirme işlemi sırasında başka cihaz karta ITP bağlarsa işlem iptal olur).
- **Pasif müşterili taslak:** Açılınca durum satırında "Müşteri pasif; kaydetmek için aktif bir müşteri
  seçin." uyarısı görünür; kayıt düzenlenebilir, başka aktif müşteriye geçirilip kaydedilebilir (iş devri,
  D-3/D-4). Müşteri aktif birine değişince uyarı kalkar.
- **Ad düzeltme / birleştirmeden sonra kilitli kayıt (V-M-14):** ITP listesi, kayıt ekranı ve tablet
  müşterinin GÜNCEL kart adını gösterir; kayıttaki ad farklıysa yanında "(belgede: <eski ad>)" notu
  çıkar. Müşteriye giden belge (başlık, onay görüntüsü, Excel) değişmez. Kart yoksa kayıttaki ad
  görünür. Taslakta da belge adı özelse (aşağıda) aynı not çıkar. Belgede ad boşsa (O-2 ile bağlanan
  eski kayıt) "<kart adı> (belgede müşteri adı boş)" görünür (V-M-28). Tabletle yalnız kart adı ve
  belgedeki ad gider; telefon, e-posta ve adres gitmez.
- **Belgedeki müşteri adı (V-M-31):** Belgeye (başlık, önizleme, Excel, onay görüntüsü) yazılan
  müşteri adı ITP başına seçilir; kart adından farklı olabilir. Örnek: KURUM_B projelerinde kart "ABC
  İnşaat" iken QP'ye "KURUM_B / ABC İNŞAAT" yazılır. Kayıt ekranında «Seç…» ile müşteri seçilince "Belgede
  müşteri adı ne yazsın?" sorulur; kartın adı önceden doludur. Olduğu gibi bırakılırsa belge adı
  KARTI İZLER (kart adı düzeltilince / kart birleştirilince taslak yeni adı alır, kopya / yeni rev
  güncel kart adıyla açılır). Farklı yazılırsa ÖZEL AD olarak kayda (`musteri_ozel_ad`) açıkça yazılır
  ve hiçbir otomatik işlem onu ezmez: kart adı düzeltmesi, birleştirme, kopya ve yeni rev bu adı korur.
  Belge adı sonradan müşteri alanının yanındaki «Belge adı…» düğmesiyle değiştirilir; kart adına geri
  yazılırsa özel ad kalkar. Yazılan adda her kelime büyük harfle başlatılır (aşağıda "Ad yazımı"). Kart
  adından YALNIZ gerçek büyük/küçük harf çiftiyle (I↔ı, İ↔i) ayrılan ad ("abc inşaat" /
  "ABC İNŞAAT") özel sayılmaz: belgeye kartın adı yazılır (V-M-32, 2026-11-22 KATI karar); I ile İ
  FARKLI harftir ("DİŞ TİCARET" / kart "DIŞ TİCARET" özel addır). Vazgeçilirse seçim değişmez; boş ad kabul edilmez. «Örnek sipariş yükle»
  soru sormaz (belge adı = kart adı). Kart bağlantısının kuralları (`musteri_id` var, kart aktif) aynen
  geçerlidir. Kural `kayit.belge_adi_ayir` / `kayit.musteri_kontrol` (taslakta belge adı = özel ad,
  yoksa kartın adı); eski kayıtlarda alan yoktur, özel değil sayılır.
- **Ad yazımı (V-M-41, 2026-11-22):** Girilen adlarda HER KELİME BÜYÜK HARFLE BAŞLAR: müşteri kartı adı
  (Müşteriler penceresi, ad değiştirme ve «Örnek sipariş yükle»nin kart açması), belgedeki müşteri adı
  («Belgede müşteri adı ne yazsın?», «Belge adı…») ve «Müşteri bağla…» sonraki rev adı. Yalnız her
  kelimenin İLK harfi büyür, kelimenin geri kalanına dokunulmaz ("KURUM_AŞ A.Ş." aynen kalır; "KURUM_B / abc
  inşaat" → "KURUM_B / Abc İnşaat"). Türkçe büyütme yapılır (i→İ, ı→I). Kelime başı: boşluk, "/", "-",
  "(", "." ve "&" sonrası ("a.ş." → "A.Ş."). "ve", "ile", "veya" tamamı küçük yazılmışsa ve adın ilk
  kelimesi değilse küçük kalır ("Demir ve Çelik"). Rakamla başlayan kelimeye dokunulmaz ("3m").
  Müşteri kartı penceresi ad alanının üstünde bu kuralı yazar ve Tamam'da alanı dönüştürülmüş haliyle
  gösterir. Yalnız YENİ girişe uygulanır: eski kartlar, eski ITP kayıtları ve eski adlardan kart açan
  göç değişmez; eski bir kartın adı yalnız ad değiştirilirse dönüşür (telefon vb. düzenlenirken dokunulmaz).
  Karışık harfli sözcük ya da parça aynen kalır ("iTEP", "e-Fatura", "Abc-iTEP"). Noktalama yanında
  küçük bağlaç da küçük kalır ("Demir (ve) Çelik"). Büyütülünce harfi dönmeyen karakter ("µ") olduğu
  gibi kalır. Kural `musteri.buyuk_harfle_baslat` (Qt'siz).
- **Kilitli kayıttan kopya / yeni rev:** Türetilen taslak kartın GÜNCEL adını taşır (ad düzeltmesi
  ya da birleştirmeden sonra da açılabilir); kaydın özel belge adı varsa onu taşır. Kilitli kaydın
  kendisi eski adla kalır.
- **Müşterisiz kilitli kayda müşteri bağlama (O-2):** Müşteri listesinden önce onaylanmış ya da
  revize edilmiş, müşterisi BOŞ kayıt için ITP listesinde kayıt seçilince yalnız Yöneticiye "Müşteri
  bağla…" düğmesi görünür. Aktif kartlardan biri seçilir; ardından sırayla sorulur: "Belgede müşteri
  adı ne olsun? (onaylı belge değişmez; bu ad sonraki revizyon ve kopyada kullanılır; ...)" (soru ad yazım kuralını da açıklar; kartın adı
  önceden dolu; V-M-28), bağlama GEREKÇESİ (zorunlu; V-M-29) ve "Bu onaylı kayda yalnız müşteri
  bağlantısı eklenecek; belge içeriği değişmez. Devam?". Kayda yalnız `musteri_id` eklenir (ad kart
  adından farklı yazıldıysa belge DIŞI `musteri_ozel_ad` alanı da); başlık (müşteri adı kopyası boş
  kalır), onay görüntüsü, onay bilgisi ve son Excel aktarımı bayt bayt aynı kalır. Listede ve kayıt
  ekranında "<kart adı> (belgede müşteri adı boş)" görünür; bağlarken verilen ad kart adından farklıysa
  "<kart adı> (belgede müşteri adı boş; sonraki rev: <ad>)" (V-M-40); tablette yalnız kart adı. Bundan sonra bu
  kayıttan yeni rev / kopya açılabilir; taslak bağlamada verilen adı alır (kart adıyla aynı bırakıldıysa
  kartın güncel adını; KURUM_B örneği: kart "ABC İnşaat", belge adı "KURUM_B / ABC İNŞAAT"). Yalnız Yönetici
  (Düzenleyici ve Okuyucu veritabanı katmanında reddedilir); taslakta işlem yoktur (müşteri kayıt
  ekranından seçilir); pasif kart seçilemez. Tek işlem, sürüm denetimi (kayıt ya da kart arada
  değiştiyse hiçbir şey yazılmaz); iz hem `degisiklikler` tablosunda hem gerekçeyle GÜVENLİK OLAY
  KAYDINDA ("Kilitli ITP/KP'ye müşteri bağlandı"; kilitli silme / kilitli düzeltme emsali). Kural
  `kayit.musteri_bagla`, yazma `Database.itp_musteri_bagla`. Tablet bu işlemi yapamaz.
- **Yanlış karta bağlanan kaydı düzeltme (O-2b):** O-2 ile bağlanmış (belgede müşteri adı BOŞ) kilitli
  kayıt seçiliyken "Müşteri bağla…" yine görünür; Yönetici bağlantıyı başka AKTİF karta taşır. Aynı
  sorular sorulur; onay sorusunda eski ve yeni kart adı açıkça yazar ("Eski kart: … / Yeni kart: …").
  Güvenlik olay kaydı: "Kilitli ITP/KP müşteri bağlantısı değiştirildi" (gerekçeyle). Belgede müşteri
  adı DOLU kilitli kayıtta yeniden bağlama yoktur (müşteriye giden belge o adı taşır); program reddeder.
  «Birleştir…» yalnız kart gerçekten mükerrerse doğru araçtır (kaynak kartın TÜM kayıtlarını taşır,
  kartı siler); O-2 bağlantısı hatalıysa "Müşteri bağla…" ile yeniden bağlanır.
- **Benzer ad sorusu (V-M-2):** "KURUM_AŞ" ve "KURUM_AS" aynı firma sayılır. Kart eklenirken ya da adı
  değiştirilirken, Türkçe aksanları da katlayan anahtarla (ş→s, ğ→g, ü→u, ö→o, ç→c, ı/İ→i;
  `musteri.aksan_anahtar` / `benzer_kartlar`) başka bir kartla eşleşme varsa program sorar: "'<mevcut
  ad>' zaten kayıtlı. Aynı firma mı?" Seçenekler: "Mevcut kartı kullan" (yeni kart açılmaz / ad
  değişmez; kart listede seçilir, ITP'de müşteri seçiciden açıldıysa seçicide ön seçilir; kart pasifse
  soru çıkar: "'<ad>' pasif. Aktifleştirilsin mi?"; Evet → kart aktif yapılır ve kullanılır, Hayır → hiçbir şey
  seçilmez; müşteri düzenleme yetkisi yoksa soru çıkmaz, bilgi kutusu "önce Etkinleştir" der), "Yine de yeni kart aç" (adı değiştirirken "Yine de bu adla kaydet") ve "Vazgeç"
  (kart penceresi açık kalır). Kesin tekillik değişmedi (büyük/küçük harf ve boşluk dışında aynı ad
  hâlâ hata; aksan farkı olan iki kart "Yine de" ile açılabilir). Karşılaştırma noktalama / tireyi ve
  SONDAKİ şirket eklerini de yok sayar (`musteri.benzer_anahtar`; ekler `musteri.SIRKET_EKLERI`: A.Ş., AŞ,
  AS, LTD., ŞTİ., SAN., TİC., SAN. VE TİC. vb.): "KURUM_AŞ A.Ş." ~ "KURUM_AS AS" ~ "KURUM_AŞ"; "X A.Ş." ~ "X", "3 M A.Ş." ~ "3M" (A-O2: sondaki tek harf şirket ekiyle birleşmez). Ad gövdesi
  farklıysa ("Kurum_aş Boru Hatları ile Petrol Taşıma A.Ş.") sorulmaz; ortadaki "AS" gövdedir; yalnız
  eklerden oluşan adlarda eşleşme aranmaz. Soru Müşteriler penceresinde (kart ekleme / ad değiştirme) ve ITP sekmesinde örnek sipariş için kart açılırken
  sorulur; şema göçü (otomatik kartlar) soru sormaz. Pasif benzer kartta "Aktifleştirilsin mi?" sorusuna
  Hayır denirse kart penceresi girdileriyle açık kalır (A-D3). Benzer kart soru açıkken silinmişse
  "Mevcut kartı kullan" anlaşılır hata verir; kart penceresi girdilerle açık kalır ve seçilen kimlik
  atanmaz (A-O4).
- **Örnek sipariş yükle (V-M-6):** ITP düzenleyicisindeki "Örnek sipariş yükle" örneğin müşterisini
  AYARDAKİ FİRMA ADI yapar (YÖNETİM → Firma Bilgileri; örnek dosyadaki kurgusal ad kullanılmaz).
  Ayardaki firma adıyla (kesin anahtar) aktif kart varsa seçilir. Yoksa program sorar: "Firma adınız
  ('<ad>') müşteri listesinde yok. Örnek için kart açılsın mı?" Evet → kart açılır ve seçilir (aksan
  farkı olan benzer kart varsa yukarıdaki «Aynı firma mı?» sorusu da sorulur); Hayır ya da vazgeçme →
  müşteri boş kalır, durum satırında söylenir. Firma adı ayarlarda yoksa müşteri boş kalır, durum
  satırında "Firma adı ayarlarda tanımlı değil" yazar. Kart pasifse program "'<ad>' pasif. Aktifleştirilsin
  mi?" diye sorar (yetki varsa): Evet → kart aktifleşir ve seçilir; Hayır ya da yetki yoksa müşteri boş
  kalır, durum satırı etkinleştirmeyi söyler.
- **Elle birleştirme (V-M-4):** "Birleştir…" seçili kartı (kaynak) seçilen aktif karta (hedef)
  birleştirir. Onay sorusu iki kartın özetini, etkilenecek taslak / kilitli ITP sayısını ve geri
  alınamazlığı gösterir. Tek işlemde: kaynağa bağlı tüm ITP kayıtları hedefe bağlanır (taslak hedefin
  adını alır, özel belge adlı taslak adını korur; onaylı / revize belge ve üzerindeki ad değişmez),
  kaynak kart silinir; hedefin alanları
  korunur, kaynağınkiler aktarılmaz. Kurallar `musteri.birlestir_plani`, yazma
  `Database.musteri_birlestir`; denetim izi `degisiklikler` tablosundadır. Müşteri birleştirme:
  kaynak karta bağlı onaylı / revize (kilitli) ITP kaydı varsa birleştirmeyi yalnız Yönetici yapabilir.
  Program önce birleştirme gerekçesini sorar, gerekçe güvenlik olay kaydına ('Onaylı kayıt içeren
  müşteri kartı birleştirildi') yazılır. Düzenleyici bu durumda 'Onaylı kayıt içeren kartı yalnız
  Yönetici birleştirebilir' uyarısını görür. Yalnız taslak kaydı olan (ya da hiç kaydı olmayan) kartları
  Düzenleyici eskisi gibi gerekçesiz birleştirir.
- **Ad düzeltmenin etkisi:** Müşteri adı düzeltilince ona bağlı taslaklar yeni adı alır (özel belge
  adlı taslaklar hariç, V-M-31); onaylı ve
  revize edilmiş (kilitli) belgeler eski adla kalır. Ad değişikliği ve taslakların güncellenmesi
  aynı işlemde yazılır; açık düzenleyici kaydedilmemiş girdiyi koruyarak yeni ada eşitlenir.
- **Varsayılan şartname önerisi:** ITP'de müşteri seçilince kartın varsayılan şartnameleri Evet/Hayır
  sorusuyla önerilir. Yürürlükte revizyonu olmayan aile önerilmez, durum satırında bildirilir.
- **İlk açılışta göç ve özet kutusu:** Şema 7'den 8'e geçişte eski ITP kayıtlarındaki müşteri adları
  otomatik kartlara dönüşür (yalnız harf büyüklüğü / boşluk farkı olan adlar tek kart olur) ve
  kayıtlara `musteri_id` yazılır. Sonuç yalnız göçün çalıştığı açılışta, bir kez bilgi kutusuyla
  gösterilir (kaç kart, kaç kayıt bağlandı, kaç kayıtta müşteri boş, kaç kayıt okunamadı); sayıların
  altında EŞLEŞME LİSTESİ vardır: her eski ad → bağlandığı kart adı (kayıt sayısıyla; aynı karta
  birden çok eski ad bağlandıysa hepsi satır satır görünür; V-M-10). Uzun liste sabit yükseklikli,
  kaydırılabilir alandadır.
  Müşterisi boş eski kayıt açılabilir; ilk kaydetmede müşteri seçilmelidir. Adlar farklı yazılmışsa
  ayrı kart olur; fazlasını «Birleştir…» ile tek karta toplayın, pasife alın ya da silin.
- **KURUM_AŞ tanıma:** Müşteri KARTININ adı "KURUM_AŞ" ile başlayıp ardından harf/rakam gelmiyorsa test
  basıncı iki ondalık (yukarıdaki test basıncı gösterimi maddesi). Belge adı serbest olduğundan
  (V-M-31) kural belge adına değil kart adına bakar (`kayit.iki_ondalik_adi`); kart bulunamazsa
  (müşterisiz eski kayıt) belgedeki ad. Masaüstü, onay, «Müşteri onayı» karşılaştırması ve tablet
  önizlemesi aynı kuralı kullanır. ITP kaydının müşteri denetimi
  `kayit.musteri_kontrol`'dür.
- **Şartname müşteri bağı (kod partisi E2b, şema 11):** her şartname tek müşteriye aittir
  (`musteri_id`). Şartnameler sayfasında «Müşteri» sütunu, müşterisizde «⚠ Müşteri yok» ve «Müşteriyi
  ata» (bütün aile); yeni kayıtta müşteri zorunludur. Siparişte (masaüstü, tablet, müşteri kartının
  varsayılan listesi) yalnız siparişin müşterisinin şartnameleri seçilir; başka müşterinin ya da
  müşterisiz şartnameli eski sipariş açılır, ⚠ ile işaretlenir, seçimden çıkarılmadan kaydedilemez
  (masaüstü hata, tablet 400, veritabanı reddi). Şartnamesi olan müşteri kartı silinemez; birleştirmede
  şartnameler hedefe geçer. Başlangıç taslakları (`tools/sartname_baslangic/*.json`) müşterisiz yüklenir.
- **Test notu:** `tests/_musteri_sahte.py` modal pencereyi sahteler; imzası gerçek `MusterilerDialog`
  ile aynı olmak zorundadır (`test_g4_sahte_imza_gercekle_ayni` sınar).

## 7. Arayüz

- `main_window.py` çerçevesiz pencere, yan menü ve `QStackedWidget` kurar. **Sekme
  indeksleri sabittir**: Ana=0, WPS=1, PQR=2, STD=3, CERT=4, ITP=5, Şartnameler=6; yalnız
  yöneticiye Kullanıcılar=7, Değişiklik Kaydı=8, Firma Bilgileri=9, Cihazlar=10. Menüde PQR, WPS'ten önce
  görünür ama indeksler bu sırayla kalır. Ana sayfa kartları bu indekslerle gezinir.
  Kısayollar menünün görsel sırasıyla Ctrl+1…9 (onuncu öğenin kısayolu yok).
- Görünüm: `theme.py` iki palet (koyu / açık) ve QSS üretir. Renk ya da stil hücre
  widget'larına `setStyleSheet` ile verilmez; tema QSS'inde `objectName` ile verilir.
  Yüzlerce satırlı tabloda hücre başına stil ayrıştırmak 100 ms'yi geçiyordu.
- PySide6'da QSS animasyonu çalışmaz. Animasyon gerekiyorsa `QPropertyAnimation` kullanılır.
  Çerçevesiz pencerede kalıcı `QGraphicsEffect` kullanılmaz (Windows'ta hata yağmuru yapar).
- Tablet web arayüzü (kod partisi A): panel yerel `<dialog>` (`showModal`), DOM temizliği
  `replaceChildren()`; `app.js`'de `innerHTML` yoktur (statik testle sabit); sunucu CSP'si `base-uri 'none'`
  ve `require-trusted-types-for 'script'` içerir; şifre alanı `autocomplete="off"`.
- Arama kutularında `.lower()` kullanılmaz; `search_utils.matches_query` ya da `tr_fold`
  kullanılır. Türkçe "I/ı/İ/i" ancak böyle doğru eşleşir.

## 8. Değişiklik yaparken: tarifler

**Bir kayda yeni alan eklemek (ör. sertifikaya "veren kurum"):**
`dialogs.py` içindeki pencereye alanı ekleyin, `config.py`'de sütun ya da etiket
gerekiyorsa ekleyin. Veri JSON olduğu için veritabanında değişiklik gerekmez. Alana göre
listelemek ya da sorgu yapmak gerekiyorsa `TURETILMIS`'e eklemek şema değişikliğidir;
`SEMA_SURUMU` artırılır ve `_yukselt` güncellenir.

**Yeni bir bölüm (tablo) eklemek:** `SECTIONS`, `TURETILMIS`, `SAMPLE_DATA`'ya ekleyin,
`SEMA_SURUMU`'nu artırın, `Database`'e `get/add/update/delete_<b>` yazın. Örnek olarak
şema 5'te eklenen `sartname`'e bakın (`git show 91c40e8`). Eski yedeklerin okunduğunu
ve yükseltmenin önce yedek aldığını test edin (`tests/test_veritabani.py`).

**Kilit, revizyon ya da onay kuralı eklemek:** kuralı Qt'siz kural dosyasına yazın
(`itp/kayit.py` ya da `itp/sartname.py`). Arayüz yalnız çağırır. `Database` metodu
kuralı yazmadan önce bir kez daha çağırır, çünkü tablet arayüzü atlayabilir.

**Bir şablon satırını değiştirmek:** `itp/sablon/*.py` içinde metni değiştirin. Satırın
karakteristik metni değiştiyse `itp/kontrol.py` içindeki `SATIRLAR` eşlemesini de
güncelleyin; `tests/test_itp_kontrol.py` eksik ya da eskimiş eşlemeyi yakalar. Örnek
Excel çıktıları `python tools/ornek_cikti.py` ile yeniden üretilir.

**Standart verisini değiştirmek (`itp/veri/`):** yalnız standardın kendi metnine dayanarak.
Değişiklik ikinci bir kişiye PDF madde metnine karşı doğrulatılır.

## 9. Değişmez kurallar

1. **Gerçek veri kutsaldır.** `data/` ve `yedek/` altında elle dosya oluşturulmaz,
   değiştirilmez ya da silinmez. `data/tls/sunucu.key`, `data/api_key.txt`,
   `data/tablet_anahtar.txt` gizlidir; okunmaz, paylaşılmaz, git'e girmez.
2. **Önce test.** Her değişiklikte önce hatayı gösteren test yazılır (kırmızı), sonra kod
   (yeşil). Bütün takım geçmeden iş bitmiş sayılmaz.
3. **Testlerde `monkeypatch.undo()` kullanılmaz.** Fikstürün veritabanı yolu yamalarını da
   geri alır ve test gerçek veriyi açar. 2026-11-01'de bu oldu: veri kaybı yok, ama gerçek
   veritabanı test sırasında yükseltildi. Tek bir yamayı geri almak için eski değer saklanır
   ve `monkeypatch.setattr` ile geri konur.
4. **Her davranış değişikliği** `docs/DEGISIKLIK-GUNLUGU.md`'ye yazılır: en üste, tarihli,
   ne yapıldı, etkilenen dosyalar, test sonucu.
5. **Sessiz hata yok.** Başarısızlık ya anlamlı bir mesajla kullanıcıya gösterilir ya da
   görünür biçimde ele alınır. Örnek veriyle sessizce devam etmek yasaktır.
6. **API anahtarları koda yazılmaz.** Gemini anahtarı `GEMINI_API_KEY` ortam değişkeninden
   ya da `data/api_key.txt` dosyasından okunur ve HTTP başlığıyla (`x-goog-api-key`)
   gönderilir, URL'de gönderilmez.
7. **Türkçe arama** her yerde `tr_fold` ya da `matches_query` ile yapılır.

## 10. Süreç: tasarım → plan → uygulama → denetim

Büyük işler dört adımda yürür; belgeleri `docs/` altında:

| Adım | Belge |
|---|---|
| Kararlar ve tasarım (kullanıcıyla) | `docs/superpowers/specs/<tarih>-<konu>-design.md` |
| Uygulama planı (görev görev, test kodlarıyla) | `docs/superpowers/plans/<tarih>-<konu>.md` |
| Uygulama ve iç doğrulama (ayrı bir inceleyici) | commit'ler + `DEGISIKLIK-GUNLUGU.md` |
| Bağımsız denetim | `docs/denetim/DENETIM-TALEBI-*.md` → `docs/denetim/DENETIM-RAPORU-*.md` |

Yol haritası: `docs/superpowers/plans/2026-10-23-itp-generator-yol-haritasi.md`. Kullanıcıdan
cevap bekleyen sorular: `docs/ACIK-SORULAR.md`.

## 11. Sözlük

| Kodda | Anlamı |
|---|---|
| `bolum` (`b`) | veri bölümü / tablo: `wps`, `pqr`, `std`, `cert`, `itp`, `sartname`, `musteri` |
| `kayit`, `veri` | bir satırın JSON içeriği (dict) |
| `surum` | kaydın sürüm sayacı (iyimser kilit) |
| `anahtar` | `(id, surum)`: kaydın kalıcı kimliği |
| `degisiklikler` | değişiklik kaydı tablosu (kim, kaynak, önce, sonra) |
| `guvenlik` | giriş ve yetki olayları tablosu |
| `yeniden_yukle` | listeleri veritabanından tazelemek |
| `tek işlem` | tek SQLite transaction: ya hepsi yazılır ya hiçbiri |
| `kalem` | sipariş satırı (bir boru ebadı) |
| `sablon` | ITP / KP doküman şablonu (`itp_en`, `kp_ciplak`, `kp_kaplama`) |
| `yer_tutucu`, `blok` | şablon metnindeki hesapla doldurulan alanlar |
| `goruntu` | kilitli dokümanın JSON anlık görüntüsü |
| `taslak`, `onayli`, `revize`, `yururlukte` | kayıt durumları; taslak dışındakiler kilitli |
| `rev`, `rev_sira` | gösterilen revizyon adı ("0", "A") ve zincirdeki sıra numarası |
| `aile` | aynı dokümanın / şartnamenin revizyonları (şartnamede kurum + ad) |
| `kontrol` (anahtar) | şartname maddesinin hedefi olan ortak muayene adı |
| `tr_fold` | Türkçe harf katlama (İ/I/ı/i eşdeğer) |
| `Yonetici`, `Duzenleyici`, `Okuyucu` | roller |

## 12. Bilinen eksikler ve eskimiş yerler

- `docs/README.md` 2026-11-24'te güncellendi (Gemini anahtarı yeri, ITP / Şartnameler sekmeleri,
  `.db` yedekler, eskimiş içe aktarma betikleri).
- Arayüz testleri sınırlıdır; görsel doğrulama büyük ölçüde elle yapılıyor.
- Gerçek tablette elle deneme yapılmadı (panel, Escape, sayfa önizlemesi, dikey / yatay düzen).
- Beklenen PDF'ler: DN ↔ çap eşlemesi için EN 10220 (V-P7-2), AWWA C210 / C205 (V-P7-11); ayrıntı
  `docs/ACIK-SORULAR.md`.
