# Mimari — Modül Yapısı

Uygulama tek bir giriş noktası (`main.py`) ve `app/` paketinden oluşur.
Tüm UI metinleri ve sabitler tek kaynaktan (`app/config.py`) beslenir.

## Akış

```
main.py
  └── app.main_window.MainWindow
         ├── app.database.Database        (veri katmanı, SQLite)
         ├── app.theme.STYLESHEET         (görünüm / QSS)
         └── app.pages.*                  (sekme sayfaları)
                ├── app.widgets.*         (paylaşılan UI yapı taşları)
                ├── app.dialogs.*         (ekle/düzenle/detay pencereleri)
                └── app.standards_check.* (Gemini + Google arama, arka plan iş parçacığı)
```

## Modüller

| Dosya | Sorumluluk |
|-------|------------|
| `main.py` | Giriş noktası. QApplication kurar, fontu (Segoe UI 10) ayarlar, `MainWindow`'u açar. |
| `app/__init__.py` | Paket meta verisi (`__app_name__`). |
| `app/config.py` | Sabitler: seçim listeleri, tablo sütunları (`COLS_*`), Türkçe etiketler, detay alanları. (Durum renkleri tema bağımlı olduğundan `theme.py`'dedir.) |
| `app/theme.py` | Çift tema sistemi: `_DARK`/`_LIGHT` paletleri, durum/aksan sözlükleri, `build_stylesheet()` (QSS üretimi), `set_theme/current/t/status/accent/badge_*` API. Tek tıkla koyu↔açık geçiş. |
| `app/database.py` | SQLite (`data/kalite.db`, WAL). `Database` sınıfı: bellek içi listeler + her yazma tek işlemde DB'ye (sıra indeksli API aynı: `update_wps(i, r)`). Tablo başına `id, sira, veri` (kaydın tam JSON'u) + `veri`'den türetilmiş sütunlar (`TURETILMIS`: no, durum, status, bitis…). İlk açılışta `data.json` → DB doğrulamalı taşıma (geçici dosya + os.replace). Günlük yedek `yedek/auto_kalite_*.db` (sqlite backup API, son 14); bozuk DB `kalite_BOZUK_*.db` olarak kopyalanır, `VeritabaniHatasi`. `tum_veri(yol)` salt okunur okuma (tablet sunucusu). `SAMPLE_DATA`, `cert_status()`. Şema sürümü `SEMA_SURUMU = 12`: 9 `cihazlar`, 10 eski ITP görüntüsünde `Denetim` alan adı, 11 şartname `musteri_id`, 12 kalem kaplama standardı + sayısal karar sınıf anahtarı (her göç önce yedek, tek işlem). |
| `app/standards_check.py` | Gemini + Google Search ile standart sürüm sorgulama. `query_gemini`, `compare_std_status`, `fetch_latest_versions_bulk`, `CheckWorker(QThread)`. API anahtarı kodda tutulmaz: `GEMINI_API_KEY` ortam değişkeni veya `data/api_key.txt` (gizli dosya); istekte `x-goog-api-key` başlığı kullanılır. |
| `app/exporter.py` | Excel (.xlsx) dışa aktarma: `export_xlsx()` — biçimli başlık, zebra satırlar, otomatik sütun genişliği, filtre. openpyxl yoksa kullanıcıya kurulum mesajı. |
| `app/widgets.py` | Paylaşılan UI: `badge_item`, `ro_item`, `page_header`, `make_action_cell`, `stat_card`, `animate_count`, `attach_pulse`, `HoverCard`, `apply_col_widths`, `parse_range`, `ro_table`, `EditableTable`. |
| `app/dialogs.py` | `WPSDialog`, `PQRDialog`, `STDDialog`, `CertDialog`, `DetailDialog`. |
| `app/pages.py` | `HomePage`, `WPSPage`, `PQRPage`, `STDPage`, `CertPage`. |
| `app/main_window.py` | `MainWindow`: sekme düzeni, tema uygulaması, otomatik standart kontrol zamanlayıcıları. |
| `app/itp/aralik.py` | ITP: aralık eşleme (`alt/üst dahil` bayrakları) ve `tek_satir` (0 veya 2+ eşleşmede `EslesmeHatasi`). |
| `app/itp/veri/api5l_47.py` | ITP: API 5L 47 SAWH verisi (Table 2, 4–11, 14, 16, 18 No. 3–5, 22, 23, 26; 9.8.3.1, 9.14.1, Figure 9 + parametreler). Public depoda boş iskelet. |
| `app/itp/veri/iso21809.py` | ITP: ISO 21809-1/-2 kaplama kriterleri, Table 2 kalınlık, sınıflar (public depoda boş iskelet). |
| `app/itp/veri/din30670.py` | ITP: DIN 30670-1 (PE kaplama) kriterleri (`KRITERLER`), Tabelle 3 kalınlık (`KALINLIK`, DN aralığı × n / v), sınıflar (`SINIFLAR`). Tek kaynak; değişiklik iki ajanla PDF'e karşı doğrulanır (Plan 7 G11 GO 2026-12-07). Public kopyada boş iskelet. |
| `app/itp/hesap.py` | ITP: boru kabul kriterleri (`boru_hesapla(BoruGirdisi) -> BoruSonucu`). Excel ROUND uyumlu `excel_round`; Pm yuvarlanmaz. Plan 2b: `charpy`, `mandrel` (Agb + çene açıklığı B), `lot`, `kutle_toleransi`; `BoruSonucu`'nda `charpy/mandrel/lot/kutle`. |
| `app/itp/kaplama.py` | ITP: kaplama kuralları. ISO 21809-1 `min_kalinlik(sinif, kalinlik_sinifi, pm)`; DIN 30670-1 `din_kalinlik("n"/"v", dn)`; `standartlar` / `varsayilan_standart` / `siniflar` (dış kaplamaya göre seçilebilen kaplama standardı); `toplam_kalinlik`, `kalinlik_dayanagi` (iso_tablo2 / din_n / din_v / siparis), `standart_alti`, `kalinlik_uyarilari` (masaüstü ve tablet ortak, engellemez); epoksi kat µm (`epoksi_katlari`, `kat_oku`, `kat_metni`); `atif_dili` (TR «Tablo», EN «Table»); `ekstruzyon_dogrula`; `kriterler(standart, sinif)`, `tum_kriterler`. |
| `app/itp/denetim_kodu.py` | ITP: 3rd Party / müşteri (Company) denetim kodları (Qt'siz): DENETIM_SUTUNLARI, KODLAR (lejantla aynı), normalle (tek biçim; birden çok kod eğik çizgiyle «W/R», "W x 10%"; eski ", " kayıtlar geçerli), gecerli, ipucu. Pencere, kayıt denetimi ve motor kullanır. |
| `app/itp/karar.py` | ITP belge düzeyi kararları (Qt'siz): KURUM_AŞ iki ondalık (`IKI_ONDALIK_KURUMLAR`, `basinc_iki_ondalik`), mandrel kararı (`mandrel_*`), sayısal sipariş kararı anahtarı `sayisal_anahtari(D, t, grade, sinif)` (sınıf yalnız kaplama kriterlerinde: `sinif_anahtarli`) ve eski kayıt göçü `sinif_gocu`. |
| `app/itp/dokuman.py` | ITP: ortak doküman modeli (`Dokuman`, `Bolum`, `Satir`, `Kalem`, `Sartname`, `KalemTablosu`, `ElleGirilecek`); `Kalem` PSL/amaç doğrular, `elle_girilecekler()` tekrarsız listeler. `Kalem`: `dis_kaplama_standardi` (`DIS_KAPLAMA_STANDARTLARI`; None = eski kayıt, varsayılan), `dn` (yalnız DIN 30670-1), `kat_kalinliklari_um` (epoksi), sınıf `DIN_SINIFLARI` (N / S). `Dokuman`: `ekstruzyon` (DIN soyulma yöntemi), `kp_denetim_sutunlari` (KP 3rd Party / müşteri sütunları). |
| `app/itp/yer_tutucu.py` | ITP: şablon yer tutucuları, blokları ve üreticileri; `sayi` biçimleme, `grupla` (karar C). Sayıları Plan 1'den alır, standart sayısı yazmaz. |
| `app/itp/olustur.py` | ITP: `olustur(sablon, baslik, kalemler, *, firma)` kurulum motoru (`{firma}` belge geneli yer tutucu); satır/bölüm koşulları (`dis_kaplama`, `ic_kaplama`, `psl`); hesap hataları kalem no ile (`EslesmeHatasi`), şablon hataları şablon yeriyle (`SablonHatasi`). |
| `app/itp/sablon/` | ITP: Python veri şablonları — `itp_en.py` (ITP EN), `kp_ciplak.py` (KP çıplak boru TR), `kp_kaplama.py` (KP kaplama TR); yalnız standart değerleri taşır. |
| `app/itp/excel.py` | ITP: `excel_yaz(dokuman, yol, firma)` — ITP (EN, örnek proje düzeni, 3 çalışma sayfası: Document Information, General Information, ITP; kabul G:N 8 alt sütun, 18 sütun; logo A1:B1) ve KP (TR, KURUM_AŞ KP düzeni, kabul D:K 8 alt sütun, 14 sütun, 3rd party varsa 15; logo A1:B3) Excel yazıcısı. `kitap(dokuman, firma)` bellekte çalışma kitabını kurar (tablet sayfa önizlemesi de bunu kullanır); `excel_yaz` = kitap + kaydet. Kat kalınlığı girilmiş FBE kalemi Genel Bilgi'de «FBE(350µm)». |
| `app/itp/kabul_izgara.py` | ITP: kabul parçaları → Excel ızgara satırları (`izgara`, `dagit`; 8 alt sütun). Saf düzen, openpyxl'siz (2026-11-03). |
| `app/dil.py` | Arayüz dili (Qt'siz): `_` (çevir), `N_` (modül sabitini işaretle; kullanımda `_`), `deger` (veritabanında Türkçe duran seçmeli değerin gösterimi), `ayarla` / `etkin`. Masaüstünde süreç geneli tek dil: kullanıcının dilini (`kullanicilar.dil`, şema 7) `ayarla` etkinleştirir. `istek_dili(dil)` (contextvars bağlam yöneticisi) tablet isteğine kendi dilini verir; `_` / `etkin` önce bunu, yoksa süreç dilini kullanır; iş parçacıkları birbirinin dilini görmez. |
| `app/dil_en.py` | İngilizce katalog: Türkçe kaynak metin → İngilizce. Eksik girdi `tests/test_dil_katalog.py`'de yakalanır. |
| `app/firma.py` | Firma kimliği (Qt'siz, şema 6 `ayarlar` tablosu): `Firma(ad, logo, ekstruzyon)`, `oku`, `oku_gevsek` (bozuk `uretim_yontemleri` kaydında Firma Bilgileri sayfası açılsın: yöntem varsayılana düşer + uyarı), `yaz` (yalnız Yönetici; çakışma denetimli), `ad_dogrula`, `logo_turu` (PNG/JPEG, ≤1 MB), `ekstruzyon_dogrula` (DIN 30670-1 soyulma yöntemi). |
| `tools/ornek_cikti.py` | `docs/ornek-cikti/` altına 4 örnek sipariş xlsx'i üretir (KP kaplama örneği DIN 30670-1, DN 400, sınıf N; V-KP-33). |
| `tools/ornek_cikti_sartnameli.py` | Başlangıç şartname taslaklarını (+ kurgusal sayısal şartname) örneklere uygular: 4 xlsx + `.notlar.txt`. |
| `tools/readme_ekran_goruntuleri.py` | Public README ekran görüntüleri (`tools/public_kopya/ekran/`): geçici DB + geçici ayar, kurgusal veri, İngilizce arayüz. |
| `tools/tablet_ekran_goruntuleri.py` | Public README tablet görüntüleri (`tools/public_kopya/ekran/08-16`): readme verisiyle geçici DB, 127.0.0.1'de geçici tablet sunucusu, headless Edge/Chrome (geçici profil, CDP + websocket-client); ITP önizlemesindeki standart / şablon içeriği bulanık. |
| `tools/public_kopya.py` | Public kopya: standart verisi / firma adları olmadan ayrı klasöre dışa aktarım (`tools/public_kopya/iskelet/` boş iskeletleri, sızıntı denetimi). |
| `app/itp_page.py` | ITP / Kalite Planı sekmesi (stacked indeks 5): başlık formu, şablon seçimi, kalem tablosu, önizleme ağacı, Excel'e aktarma (arka planda, `app/itp_arka.py`), «Denetim kodları…» ve «Hücreyi düzelt…» pencereleri; kalem tablosunda Kaplama Standardı ve DN sütunları; veri kaydetmez. |
| `tools/itp_ekran_goruntusu.py` | Sekmenin offscreen ekran görüntülerini (`docs/ornek-cikti/itp-sekmesi*.png`) üretir. |
| `tools/itp_goc.py` | Tek seferlik Database.xlsx → `api5l_47.py` göçü (çıktı varsa durur). |
| `app/kimlik.py` | Kimlik/yetki (Qt'siz): kullanıcılar (scrypt), roller (`YONETICI/DUZENLEYICI/OKUYUCU`, `yetkili`), kademeli kilit (hesap + ağdan girişte cihaz), oturum jetonu (özet saklanır), `guvenlik` olay kaydı. |
| `app/giris_penceresi.py` | İlk kurulum (yönetici), giriş, şifre değiştirme pencereleri; `oturum_ac(db)` main.py akışı. |
| `app/yonetim_sayfalari.py` | Yönetici sayfaları: Kullanıcılar (stacked 7), Değişiklik Kaydı + giriş/güvenlik olayları (stacked 8), Firma Bilgileri (stacked 9). |
| `app/cihaz.py` | Tablet cihaz eşleme kuralları (Qt'siz, şema 9 `cihazlar` tablosu): `giris_sonrasi` (onaylı cihaz → oturum, aksi talep: kod + bekleme jetonu), `bekleme_sorgula`, `karar_ver` (yalnız Yönetici; hâlâ bekliyor + aynı kod, `BEGIN IMMEDIATE`), `kaldir` (oturumlarıyla), `bekleyenler`, `liste`; 30 gün, 5 talep sınırı; anahtar ve jeton yalnız SHA-256 özetiyle. |
| `app/cihaz_sayfasi.py` | Cihazlar sayfası (stacked 10, yalnız Yönetici: Onayla / Reddet / Kaldır) ve kipli olmayan `CihazOnayDialog` (MainWindow 3 sn yoklamasında, talep başına bir kez). |
| `app/itp_sekme.py` | ITP sipariş listesi + düzenleyici (stacked 5): aç, kopyala, müşteri onayı, yeni rev, sil; kayıt kuralları `itp/kayit.py`. |
| `app/itp/kayit.py`, `app/itp/goruntu.py` | ITP sipariş kaydı kuralları (Qt'siz; taslak / onaylı / revize) ve kilitli revizyonun JSON anlık görüntüsü. |
| `app/itp_arka.py` | Excel aktarımını arka plan iş parçacığında (QThread) yazar (`baslat`, `isleri_bekle`); sonuç / hata arayüz iş parçacığında, çalışan iş parçacıkları sayfadan bağımsız tutulur. |
| `app/sayi_yazim.py` | Kullanıcı sayı girişinin tek okuyucusu / yazıcısı (Qt'siz): `sayi_oku`, `sayi_yaz`; TR virgül ondalık nokta binlik, EN tersi; `SayiHatasi`. |
| `app/itp/onizleme.py` | Tablet sayfa önizlemesi: `excel.kitap` çalışma kitabından `sayfa_modeli` (hücre metni, birleşim, kalın, dolgu, hizalama, sütun genişliği, logo data URL). |
| `app/itp/kontrol.py` | Ortak kontrol listesi (`KONTROLLER`; sayısal kriterleri katalogdan), şablon satırı eşlemesi (`SATIRLAR`), `sablonlari(anahtar)`. |
| `app/itp/kriter_katalog.py` | Sayısal şartname maddesi kriter kataloğu (Qt'siz, Plan 5c-4a): kriter → kontrol, tür (sıkı yön), birimler + çevirme, standart değer yolu, gösterim, dayanak; `kriterleri`, `standart_birime`. Yönler iki ajanla PDF'e karşı doğrulandı. ISO 21809 kriterleri `k1_*`, DIN 30670-1 `d1_*` (KURUM_AŞ 5410 maddeleri `d1_*`). |
| `app/itp/sartname.py` | Şartname kütüphanesi kuralları (Qt'siz): kayıt, madde doğrulama (sayısal: yapı + yürürlüğe almada katalog denetimi, 5c-4a), `sayi_oku`, yürürlüğe alma, yeni rev, kopyala, sil, kilitli düzeltme (B6). Şartname `musteri_id` (şema 11): `musteri_kontrol`, `musteri_ata_plani`, `musteri_goc_plani`, `musteri_suz`, `yabanci_secim`. |
| `app/itp/siparis_secim.py` | Sipariş ekranı şartname seçimi ve önizleme yardımcıları (Qt'siz, Plan 5c-2): `secim_satirlari`, `secim_kontrol`, `ozel_temizle`, `secim_ozeti`, `iz_metni`, `isaret`; hücre düzeltme kuralı `duzeltme_sutunlari`, `duzeltme_sonucu` (masaüstü penceresi ve tablet ortak). |
| `app/itp/duzenleme.py` | Tablette ITP / KP düzenlemenin Qt'siz çekirdeği (Plan 5d-2): form sözleşmesi (`form_oku`, `kalem_oku`, `form_uret`; istemci durum / görüntü / onay gönderemez), `kayit_kur` / `taslak_guncelle` (5c-3 hedefli düzeltmeler alt küme), `Soru` + `ISLEYICILER` (çakışma, çeviri, mandrel, numara öneki, sayısal çakışma), durumsuz `hazirla` döngüsü (`SoruGerekli`, `SoruDegisti`), `sartname_cevabi_yaz` (masaüstüyle ortak cevap yazma kuralı), `kalinlik_uyarisi`, `kaydet_denetimi` (Kaydet için Oluştur şartı), `duzelt`, `onay_hazirla`, `yeni_rev_hazirla`, `kopya_hazirla`, `sil_gerekcesi` (5d-3). |
| `app/itp/uygula.py` | Şartname uygulama motoru (Qt'siz, Plan 5c-1): `uygula(dokuman, secim, kayitlar, siparis_ozel)`; akış `olustur → uygula → excel_icin` (`kayit.dokuman_uret`). Birleştirme (ek / yerine geçer), katman, `CakismaSorusu`, `CeviriSorusu`, `Not`; sayısal maddelerin izi / atfı / notları (5c-4b). |
| `app/itp/sayisal.py` | Sayısal madde motoru (Qt'siz, Plan 5c-4b boru, 5c-4d kaplama): `coz` (K10, katman, birim / çarpan, Table 11 dipnot a, Charpy alt boy ölçeği 9.8.1.1, K5 `kiyasla`; kaplama: standart değer ISO 21809 KRITERLER satırından kalemin kaplama standardı / sınıfıyla, `kaplama_standardi`), `hazirla` (olustur kancası: değerler metinden ÖNCE `BoruSonucu.sartname_degerleri`'ne), `SayisalCakismaSorusu`, `karar_yaz`, `karar_kapsami` (pencerede kararın kapsamı), `kutle_artisi` (API 5L 9.14.2). Madde alanları `kesin`, `tavan`, `yalniz_tam_kalinlik` (kod partisi E1). uygula çözümü yeniden hesaplayıp doğrular. |
| `app/itp/sayisal_arayuz.py` | Sayısal madde arayüzünün Qt'siz yardımcıları (Plan 5c-4c): kriter türü adları, türe göre açık değer alanları (`deger_alanlari`), standart değer örneği (`standart_ornegi`: katalog dayanağı / ISO 21809 KRITERLER satırı, değer uydurmaz), sayı gösterimi ve okunan değer (`sayi_oku_goster`), "kendi değerim" cevabının kaydı (`ozel_deger_yaz`; `sayisal.karar_yaz` + değer değişimi). Motor değişmez. |
| `app/sayisal_dialog.py` | Sayısal çakışma penceresi (Plan 5c-4c): adaylar ✔ / ⚠ işaretli, sıkı olan seçili + "Kendi değerim"; sonuç aday indeksi ya da değer sözlüğü (`itp_page._sayisal_sor` kullanır). |
| `app/sartname_sekme.py`, `app/sartname_page.py` | Şartnameler sayfası (stacked 6, herkes): liste (yürürlüğe al, yeni rev, klasörü aç) + düzenleyici, madde ve grup pencereleri. |
| `app/ozet.py` | Ana sayfa özeti (Qt'siz): kaynak (WPS/PQR) + belge (standart/sertifika) grupları ve öncelik sıralı "dikkat gerektirenler" (`seviye`, `metin`, `sekme`). Masaüstü ana sayfa ve tablet API'si ortak kullanır. |
| `app/sunucu.py` | Tablet sunucusu (`python -m app.sunucu`, port 8765): HTTPS (sertifika `data/tls/`); `POST /api/giris` (ad, şifre, `cihaz` anahtarı zorunlu; yoksa 400) → onaylı cihazda Bearer jeton, yeni cihazda 202 + kod + bekleme jetonu (`GET /api/cihaz/bekleme`, `X-Bekleme`); Yönetici için `GET /api/cihazlar`, `POST /api/cihazlar/<id>/onayla|reddet` (`app/cihaz.py`); okuma (`/api/ozet`, `/api/{wps,pqr,std,cert}`, `/api/etiketler`, `/api/ben` (dil alanıyla), `PUT /api/ben/dil` (kullanıcının kendi dilini değiştirir, her rol, `kimlik.dil_ayarla`), `/api/katalog` (arayüz çeviri sözlüğü; jetonsuz yalnız `?dil=`)) ve Düzenleyici+ için yazma (`POST /api/{b}`, `PUT/DELETE /api/{b}/{id}`, `surum` ile 409). Yazma `database.kayit_ekle/guncelle/sil` ile (değişiklik kaydı kaynak=tablet); rol kontrolü sunucu ucunda. ITP / KP (Plan 5d-2, Düzenleyici+): `GET /api/itp/secenekler`, `GET /api/itp/{id}/form`, `POST /api/itp/olustur` (durumsuz soru döngüsü), `POST /api/itp`, `PUT /api/itp/{id}` (`surum`), `POST /api/itp/duzelt` (hücre düzeltme, kaydetmez), Plan 5d-3: `POST /api/itp/{id}/onay`, `{id}/yeni-rev`, `{id}/kopya`, `DELETE {id}` (kilitli kayıt silme Yönetici dahil 403: yalnız masaüstü); `POST {id}/aktar` her role 403 (müşteriye aktarım yalnız masaüstü; dosya `GET {id}/excel` yerinde); kalem sayısı sınırı yok (1 MB istek sınırı, 413); Oluştur yanıtı `sayfalar` (sayfa önizlemesi) taşır; yazma `database.itp_ekle_yaz` / `itp_guncelle_yaz` (kurallar işlem içinde taze okumayla). Her istek `dil.istek_dili` içinde: dil kullanıcının kayıtlı dili, jetonsuzda `X-Dil` başlığı (geçersizse Türkçe); `etiketler()` isteğin dilinde kurulur (`secenekler` değerleri Türkçe, etiketleri çevrilmiş). `tablet/web/` arayüzünü ve `/indir/KaliteYS.apk`'yı sunar; CSP `base-uri 'none'` ve `require-trusted-types-for 'script'` içerir. |
| `tablet/web/` | Tablet web arayüzü (HTML/CSS/JS, bağımlılıksız; eski WebView uyumlu). |
| `tools/yonetici_kurtar.py` (+ `Yonetici Kurtarma.bat`) | Yalnız bu bilgisayarda: yöneticiyi etkinleştirir, kilidini açar, istenirse şifresini sıfırlar; güvenlik kaydına "kurtarma". |
| `tablet/android/`, `tools/apk_derle.py` | WebView kabuğu APK (Gradle'sız derleme). Kurulum: `docs/TABLET-KURULUM.md`. |

## Önemli teknik kararlar

- **Sekme indeksleri**: Ana=0, WPS=1, PQR=2, Standartlar=3, Sertifikalar=4, ITP=5,
  Şartnameler=6; yalnız yöneticide Kullanıcılar=7, Değişiklik Kaydı=8, Firma Bilgileri=9, Cihazlar=10
  (görsel sırada PQR, WPS'ten önce gösterilir ama stacked indeksler budur).
  `HomePage` kartları bu indekslerle gezinir (`_card(..., tab_index)`).
- **Tablo aksiyon butonları** (`make_action_cell`): `padding:0` ZORUNLU (global
  QPushButton padding'i ikonu kırpar); sabit 26px boyut, satır yüksekliği 42.
  `QTableWidget::item` padding'i hücre alanını kısalttığından buton bundan büyük olmamalı.
- **Sütun genişliği** (`apply_col_widths`): başlık metnine göre, sabit Segoe UI 11px bold
  referansıyla deterministik hesaplanır → başlık kırpılması olmaz.
- **Hız (2026-10-29)**: pencere opak (saydam/layered pencere yok); sayfa geçişi, menü ve
  kartlarda sürekli çizim yapan efekt/animasyon yok (`QGraphicsEffect` yalnız geçici toast'ta).
  Tablo hücresi widget'larına `setStyleSheet` verilmez — stil tema QSS'inde objectName ile
  (satır başına QSS ayrıştırma yüzlerce satırda 100+ ms). Arama kutuları
  `widgets.gecikmeli_arama` (200 ms) ile bağlanır.
- **Sayı yazımı (2026-12-04)**: kullanıcı sayı girişleri yalnız `app/sayi_yazim.py` ile okunur (TR virgül ondalık,
  nokta binlik; EN tersi); tablet JS eşi `sayiOku`. Kayıttan alana yüklenen sayı arayüz dilinde yazılır.
- **Excel aktarımı** (2026-12-04): çalışma kitabı arka plan iş parçacığında yazılır; aktarım sürerken sayfa salt
  okunur, liste / onay / dil-tema değişimi / kapanış engellenir, sonuç aktarım BAŞLARKEN alınan kayıt anahtarına yazılır.
- **PySide6** (LGPL): sinyal `Signal`; testlerde silinmiş nesne denetimi `not shiboken6.isValid`.
- **Standart sürümleme**: API kuruluşları baskı (Edition) + Errata/Addendum ile; diğerleri
  4 haneli yıl ile. Karşılaştırma `compare_std_status` içinde.
