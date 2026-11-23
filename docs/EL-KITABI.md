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
(Windows, Python 3.13, PyQt6). Beş iş yapar:

| İş | Ekranda | Kodda |
|---|---|---|
| Kaynak prosedürleri: WPS ve PQR kayıtları, paso parametreleri, kaynak şematiği çizimi | WPS, PQR sekmeleri | `pages.py`, `dialogs.py`, `diagram.py` |
| Dış kaynaklı standartların güncelliği: ASME, API, EN ISO vb. için en son sürüm Gemini + Google aramayla bulunur | Standartlar sekmesi | `standards_check.py` |
| Sertifika takibi: geçerlilik tarihi, "yakında dolacak / doldu" uyarısı | Sertifikalar sekmesi | `pages.py`, `database.cert_status` |
| ITP (Inspection and Test Plan, İngilizce) ve Kalite Planı (KP, Türkçe) üretimi: sipariş kalemlerinden API 5L ve ISO 21809 kabul kriterleri hesaplanır, Excel'e yazılır, siparişler revizyonlu saklanır | ITP sekmesi | `app/itp/`, `itp_page.py`, `itp_sekme.py` |
| Tablet erişimi: aynı veriyi yerel ağda tabletten okuma ve yazma | tarayıcı / APK | `sunucu.py`, `tablet/web/`, `tablet/android/` |

Kullanıcı ve yetki sistemi her şeyin üstündedir: Yönetici, Düzenleyici, Okuyucu. Her kayıt
değişikliği kim, ne zaman, önce ve sonra bilgisiyle kaydedilir.

## 2. Çalıştırma ve test

```bash
pip install PyQt6 requests openpyxl
python main.py                                   # masaüstü (gerçek veriyle çalışır!)
python -m pytest tests -q -p no:cacheprovider    # bütün testler, yaklaşık 2 dakika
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
│   ├── firma.py            firma adı + logo (ayarlar tablosu; Qt'siz)
│   ├── dil.py, dil_en.py   arayüz dili (_ / N_ / deger) ve İngilizce katalog (Qt'siz)
│   ├── main_window.py      ana pencere, yan menü, sekme geçişi, 3 sn yenileme
│   ├── pages.py            Ana sayfa, WPS, PQR, Standart, Sertifika sekmeleri
│   ├── dialogs.py          ekle / düzenle / detay pencereleri
│   ├── widgets.py, theme.py, config.py   ortak arayüz parçaları, iki tema, sabitler
│   ├── itp_page.py         ITP düzenleyicisi (başlık, kalemler, önizleme, Excel)
│   ├── itp_sekme.py        ITP sipariş listesi (aç, kopyala, onay, yeni rev, sil)
│   ├── musteri.py          müşteri kartı kuralları: ad tekilliği, durum, silme, birleştirme (Qt'siz)
│   ├── musteri_page.py     Müşteriler penceresi: liste, kart, birleştirme (ITP listesinden açılır)
│   ├── musteri_soru.py     benzer müşteri sorusu (Müşteriler penceresi ve ITP ortak)
│   ├── tek_ornek.py        masaüstü tek örnek kilidi (aynı bilgisayarda ikinci açılış engeli)
│   ├── itp/tablet.py       tablet için salt okunur ITP/KP görünümü (özet, önizleme, Excel)
│   ├── sartname_sekme.py, sartname_page.py   Şartnameler: liste + düzenleyici, madde/grup pencereleri
│   ├── itp/                ITP motoru, Qt'siz (bkz. §6)
│   ├── itp/karar.py        ITP belge düzeyi kararları: KURUM_AŞ iki ondalık, mandrel (Qt'siz)
│   ├── giris_penceresi.py  giriş, ilk kurulum (yönetici) ve şifre değiştirme pencereleri
│   ├── yonetim_sayfalari.py   yalnız yönetici: Kullanıcılar, Değişiklik kaydı, Firma Bilgileri
│   ├── standards_check.py  standart sürüm kontrolü (Gemini; haftalık otomatik + elle)
│   ├── exporter.py, diagram.py   liste Excel aktarımı, WPS birleşim diyagramı çizimi
│   ├── sunucu.py           tablet sunucusu (HTTPS, port 8765)
│   ├── ozet.py             ana sayfa özeti (masaüstü ve tablet ortak)
│   └── search_utils.py     Türkçe harf katlamalı arama
├── tests/                  pytest (her modülün test_*.py dosyası)
├── tools/                  yardımcı araçlar (APK derleme, yönetici kurtarma, örnek çıktı)
│   ├── readme_ekran_goruntuleri.py   public README ekran görüntüleri (geçici DB + geçici ayar, kurgusal veri, İngilizce arayüz)
│   └── ice_aktarim/        eski data.json'a Excel içe aktarma betikleri (kalite.db varken çalışmaz)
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
  `ayarlar` (firma adı ve logo; `app/firma.py`).
- **Şema sürümü** `PRAGMA user_version` içinde, şu an `SEMA_SURUMU = 8`. Eski sürümlü dosya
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
  bölümlerine yazar (`BOLUMLER`). ITP tablette salt okunur görünür (5d-1: liste, bilgi, önizleme,
  Excel; sunucu ITP'ye yazmaz); şartname tabletten görünmez (yalnız ITP önizlemesi için iç okuma).
- Değişiklik kaydında `kaynak` sütunu yazmanın nereden geldiğini gösterir: `masaustu` ya da
  `tablet`.

## 6. ITP / Kalite Planı motoru (`app/itp/`)

Bütün klasör Qt'siz, saf Python. Bu yüzden tamamı arayüz açmadan test edilir; ileride tablet
de aynı kodu kullanacak.

### 6.1 Hat: girdi → Excel

```
Sipariş başlığı + kalemler (çap, et, kalite, PSL, kaplama...)
   │
   ▼  hesap.boru_hesapla(BoruGirdisi) → BoruSonucu       her kalem için API 5L kabul kriterleri
   │       veri: veri/api5l_47.py (API 5L 47. baskı tabloları)
   │             veri/iso21809.py (kaplama kriterleri; kaplama.py okur)
   ▼  olustur.olustur(sablon, baslik, kalemler) → Dokuman
   │       şablon: sablon/itp_en.py | kp_ciplak.py | kp_kaplama.py
   │       metindeki {yer_tutucu}'lar ve {"blok": ...}'lar yer_tutucu.py ile doldurulur
   ▼  excel.excel_yaz(dokuman, yol)                     ITP (EN, 2 sayfa) ya da KP (TR) .xlsx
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

- Müşteri ya da idare şartnamelerinin (KURUM_AŞ, KURUM_B, KURUM_C) standarttan farklı istediği
  maddeler. Her şartname revizyonu `sartname` bölümünde bir kayıttır: `taslak` →
  "Yürürlüğe al" ile `yururlukte` (kilitli); taslaktan yeni rev açılırsa taslak `revize` olur.
- Her madde bir **kontrol anahtarına** bağlanır (`kontrol.py` içindeki `KONTROLLER`, örn.
  `hidrostatik`, `et_kalinligi`). Şablon satırları bu anahtarlara `SATIRLAR` ile eşlenir.
  Böylece madde bir kez yazılır, hangi doküman (ITP / KP) kullanılırsa onun satırına
  uygulanır. Farklı işler (ör. gösterge kalibrasyonu ile test basıncı) ayrı anahtar alır.
- Arayüz (5b-2a): "Şartnameler" sayfası (`sartname_sekme.py` liste, `sartname_page.py`
  düzenleyici + `MaddeDialog` / `GrupDialog`). Madde penceresi tam doğrular
  (`madde_dogrula(tam=True)`). Kilitli kaydı Yönetici "Gerekçeyle düzelt" ile düzeltir.
- Başlangıç taslakları (5b-2b): `tools/sartname_baslangic.py`, boş kütüphaneye KURUM_AŞ, KURUM_C, KURUM_B
  Genel ve KURUM_B Özel Teknik taslaklarını ekler (içerik `tools/sartname_baslangic/*.json`; kütüphane
  doluysa dokunmaz). Gerçek veride kullanıcı bir kez, program ve tablet sunucusu KAPALIYKEN
  çalıştırır (komut "evet" onayı ister). Belirsiz maddeler
  `docs/ACIK-SORULAR.md` V-5b-*.
- Tasarım: `docs/superpowers/specs/2026-11-01-itp-plan5b-sartname-kutuphanesi-design.md`.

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
- Tasarımlar: `specs/2026-11-06-itp-plan5c1-uygulama-motoru-design.md`,
  `specs/2026-11-08-itp-plan5c2-siparis-ekrani-design.md`. Örnek: `tools/ornek_cikti_sartnameli.py`.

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
  görür, değiştiremez. Tablet müşteri listesini görmez; tablette ITP zaten salt okunurdur.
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
- **Test notu:** `tests/_musteri_sahte.py` modal pencereyi sahteler; imzası gerçek `MusterilerDialog`
  ile aynı olmak zorundadır (`test_g4_sahte_imza_gercekle_ayni` sınar).

## 7. Arayüz

- `main_window.py` çerçevesiz pencere, yan menü ve `QStackedWidget` kurar. **Sekme
  indeksleri sabittir**: Ana=0, WPS=1, PQR=2, STD=3, CERT=4, ITP=5, Şartnameler=6; yalnız
  yöneticiye Kullanıcılar=7, Değişiklik Kaydı=8, Firma Bilgileri=9. Menüde PQR, WPS'ten önce
  görünür ama indeksler bu sırayla kalır. Ana sayfa kartları bu indekslerle gezinir.
  Kısayollar menünün görsel sırasıyla Ctrl+1…9 (onuncu öğenin kısayolu yok).
- Görünüm: `theme.py` iki palet (koyu / açık) ve QSS üretir. Renk ya da stil hücre
  widget'larına `setStyleSheet` ile verilmez; tema QSS'inde `objectName` ile verilir.
  Yüzlerce satırlı tabloda hücre başına stil ayrıştırmak 100 ms'yi geçiyordu.
- PyQt6'da QSS animasyonu çalışmaz. Animasyon gerekiyorsa `QPropertyAnimation` kullanılır.
  Çerçevesiz pencerede kalıcı `QGraphicsEffect` kullanılmaz (Windows'ta hata yağmuru yapar).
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

- `docs/README.md` kısmen eskimiş: Gemini anahtarının `standards_check.py` içinde olduğunu ve
  sekme sırasında ITP'nin olmadığını söylüyor. Doğrusu bu belgede ve `CLAUDE.md`'de. Yedekler de
  artık `.zip` değil, `.db`.
- Arayüz testleri sınırlıdır; görsel doğrulama büyük ölçüde elle yapılıyor.
- Sayısal şartname maddeleri ve sıkı/gevşek işareti (5c-4) ve
  tablette ITP'ye yazma (5d) henüz yazılmadı; tablet ITP'yi yalnız okur (5d-1).
