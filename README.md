# QUALITY PROGRAM — Kalite Yönetim Sistemi

Kaynak / kaplama / boru üretiminde kalite birimleri için masaüstü uygulaması.
*A desktop quality-management app for welding, coating and line-pipe QC teams (Turkish UI, English option).*

**Python 3.13 · PySide6 · SQLite (WAL) · çift tema · TR/EN arayüz · HTTPS tablet istemcisi**

## Ekran görüntüleri

*With fictional sample data / Kurgusal örnek verilerle.*

![Home — dark theme](docs/ekran/01-home-dark.png)

| | |
| --- | --- |
| ![Home — light theme](docs/ekran/01-home-light.png) | ![WPS management](docs/ekran/02-wps.png) |
| ![Standards tracking](docs/ekran/03-standards.png) | ![Certificate tracking](docs/ekran/04-certificates.png) |
| ![ITP / quality plan order](docs/ekran/05-itp-order.png) | ![Specification library](docs/ekran/06-specifications.png) |

![Customer list](docs/ekran/07-customers.png)

### Tablet

*Browser / Android client served by the desktop app over HTTPS on the local network.
In the ITP previews, standard-derived content is blurred (no standard data in this repository).*

| | |
| --- | --- |
| ![Tablet — login](docs/ekran/08-tablet-login.png) | ![Tablet — home](docs/ekran/09-tablet-home.png) |
| ![Tablet — WPS list](docs/ekran/10-tablet-wps.png) | ![Tablet — certificate detail](docs/ekran/11-tablet-certificate-detail.png) |
| ![Tablet — ITP list](docs/ekran/12-tablet-itp-list.png) | ![Tablet — ITP editor with page preview (landscape)](docs/ekran/13-tablet-itp-editor.png) |
| ![Tablet — ITP page preview (portrait, Form / Preview switch)](docs/ekran/14-tablet-itp-portrait.png) | ![Tablet — correct a cell](docs/ekran/15-tablet-itp-correct-cell.png) |

![Tablet — device approval by the administrator](docs/ekran/16-tablet-device-approval.png)

**Offline reading (read-only):** the tablet can show the data from when it was last online, with no
network. The copy is stored encrypted on the tablet and unlocked with the tablet's own lock
(PIN / biometrics). Making changes requires going back online and connecting to the server.

| | |
| --- | --- |
| ![Tablet — offline sign-in](docs/ekran/17-tablet-offline-login.png) | ![Tablet — offline home (read-only)](docs/ekran/18-tablet-offline-home.png) |

## Ne yapar

- **WPS / PQR takibi:** kaynak prosedürleri ve nitelendirme kayıtları, ilişkili kayıt kontrolü, kaynak şematiği.
- **Standart takibi:** standart listesi, sürüm karşılaştırması (API: Edition+Errata, diğerleri: yıl),
  isteğe bağlı Gemini + Google Search ile haftalık otomatik sürüm taraması.
- **Sertifika takibi:** bitiş tarihine göre geçerli / yakında / dolmuş durumu.
- **ITP / Kalite Planı oluşturucu:** sipariş kalemlerinden (PSL, grade, çap, et kalınlığı, kaplama)
  Excel ITP (EN) ve KP (TR) üretir; kaplama standardı kalem bazında (ISO 21809-1/-2, DIN 30670-1);
  şartname kütüphanesiyle müşteri şartnamesi farklarını uygular (şartname standardı ezer), sayısal
  çakışmaları sorar; 3rd Party / müşteri denetim kodları; taslak / onaylı / revize akışı; Excel aktarımı arka planda.
- **Kullanıcılar ve yetki:** roller, hesap kilidi, oturum; her değişiklik kim/önce/sonra ile kaydedilir.
- **Tablet:** yerel ağda HTTPS sunucu + web arayüzü + Android APK derleyici. Tablette kayıtlar
  okunur, ITP/KP oluşturulur, düzenlenir, sayfa önizlemesiyle görülür, hücre düzeltilir ve onaylanır
  (müşteriye Excel aktarımı yalnız masaüstünden). Her yeni tablet bir kez Yönetici onayıyla eşlenir.
- **Türkçe arama:** İ/I/ı/i katlamalı arama (`app/search_utils.py`).

## Standart verisi bu depoda YOK

API 5L, ISO 21809 gibi standartların tablo değerleri ve madde metinleri telif kapsamındadır ve
**bu depoya konmamıştır**. Aşağıdaki dosyalar aynı ad ve yapıda **boş iskelettir**:

| Dosya | İçerik |
| --- | --- |
| `app/itp/veri/api5l_47.py` | API 5L tablo/parametre yapısı, değerler boş |
| `app/itp/veri/iso21809.py` | ISO 21809 kriter/kalınlık yapısı, değerler boş |
| `app/itp/veri/din30670.py` | DIN 30670-1 kriter/kalınlık yapısı, değerler boş |
| `app/itp/sablon/*.py` | ITP / KP bölüm düzeni, her bölümde görünür yer tutucu satır |

Bu yüzden program açılır ve tüm modüller çalışır, ancak ITP/KP hesapları kabul kriteri üretmez
("eşleşen satır yok" hatası verir). Kendi lisanslı standardınızdan doldurduğunuz veriyi aynı
değişken adlarıyla bu dosyalara koyabilirsiniz. Standart değerlerini doğrulayan testler de bu
nedenle depoda yoktur; ITP akış testlerinden veri gerektirenler
([tests/standart_verisi_gerekir.txt](tests/standart_verisi_gerekir.txt)) `SKIPPED` olarak görünür.

## Çalıştırma

```bash
pip install PySide6 requests openpyxl
python main.py
```

İlk açılışta `data/kalite.db` örnek (kurgusal) kayıtlarla oluşturulur.
Otomatik standart taraması için isteğe bağlı: `GEMINI_API_KEY` ortam değişkeni veya
`data/api_key.txt` (depoya girmez).

```bash
pip install pytest Pillow
QT_QPA_PLATFORM=offscreen python -m pytest tests -q
```

Ayrıntılar: [docs/MIMARI.md](docs/MIMARI.md) · [docs/EL-KITABI.md](docs/EL-KITABI.md) ·
[docs/TABLET-KURULUM.md](docs/TABLET-KURULUM.md)

## Lisans

**Tüm hakları saklıdır** (© 2026 Umut Can Hocaoğlu) — [LICENSE](LICENSE). Kod yalnızca
incelemek için görünür durumdadır; kopyalama, değiştirme, dağıtma veya ticari kullanım için
yazılı izin gerekir. *All rights reserved; viewing only, no license granted.*
