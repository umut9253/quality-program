# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Sayısal şartname maddesi kriter kataloğu (Plan 5c-4a). Qt'siz; kontrol.py'nin yanında.

Bir `sayisal` şartname maddesi (app/itp/sartname.py) bir KRİTERE değer verir; kriterin anlamı
burada TEK yerde tanımlıdır:
- kontrol   : ortak kontrol anahtarı (app/itp/kontrol.py KONTROLLER; o kontrolün "kriterler"i
              bu katalogla aynıdır — test denetler).
- ad        : arayüz adı (TR kaynak; İngilizcesi app/dil_en.py).
- tur       : tolerans (nominale göre − / + sapma; dar bant sıkı) · min (büyük sıkı) ·
              maks (küçük sıkı) · aralik (iki uçlu kabul aralığı; her uç kendi yönünde) ·
              yonsuz (kıyas yapılmaz, yalnız "farklı").
              "Hangi yön sıkı" TÜRDEN gelir; madde başına seçilmez (V-5c4-2 a). Yönler API 5L 47 /
              ISO 21809-1/-2 madde metnine karşı iki ajanla doğrulandı:
              docs/denetim/KRITER-KATALOGU-PDF-DOGRULAMA-2026-11-27.md.
              DIN 30670-1 (`d1_*`, Plan 7) yönleri veri modülünün yön sütunundan (test denetler);
              DIN 30670-1 yönleri PDF'e karşı doğrulandı (G2 iki ajan / G11 GO 2026-12-07, kod partisi F;
              docs/denetim/2026-12-07-standart-verisi-dogrulama.md).
- birim     : standart birim (BoruSonucu / ISO 21809 KRITERLER satırındaki birim).
- birimler  : izinli birim → (katsayı, taban). Standart birimdeki değer = değer × katsayı ×
              taban değeri (taban None → 1). Tabanlar: "t" et (mm), "D" dış çap (mm), "L" boru
              boyu (mm), "P100" %100 SMYS'deki çevresel gerilmeye karşılık basınç
              (20 · SMYS · t / D, bar). Motor (5c-4b) yalnız bu çiftleri çevirir.
- yol       : standart değerin yeri. Boru: "alan" (Tolerans; arti / eksi) ya da "alan.altalan"
              (hesap.BoruSonucu). Kaplama: ("kaplama", standart, aşama, kriter) → iso21809
              KRITERLER satırı (Plan 7: din30670 KRITERLER de); "kaplama_tablo2" →
              kaplama.toplam_kalinlik (Table 2 / sipariş); "kaplama_din_tablo3" → aynı yardımcı
              (DIN 30670-1 Tablo 3 / sipariş).
              None → standartta bu programın okuyabildiği sayısal değer yok (kıyassız; V-5c4-10).
- gosterim  : değerin yazıldığı yer tutucular / bloklar / üreticiler (yer_tutucu.py).
- dayanak   : standart madde / tablo no (doğrulama tablosundaki satır).
- eski      : yalnız eski kayıtlarda okunur, yeni maddede seçilmez (V-5c4-9).
"""
import unicodedata

from app.dil import N_

TOLERANS, MIN, MAKS, ARALIK, YONSUZ = "tolerans", "min", "maks", "aralik", "yonsuz"
TURLER = (TOLERANS, MIN, MAKS, ARALIK, YONSUZ)
TABANLAR = (None, "t", "D", "L", "P100")
BOS_UCLAR = ("standart", "sinirsiz")        # boş uç: standart kalır (varsayılan) | sınırsız
KIYASLAR = ("siki", "gevsek", "esit", "karisik", "kiyassiz")   # Iz.kiyas (5c-4b doldurur)

_MM = {"mm": (1.0, None)}
_MM_T = {"mm": (1.0, None), "%t": (0.01, "t")}
_MM_D = {"mm": (1.0, None), "%D": (0.01, "D")}
_BASINC = {"bar": (1.0, None), "MPa": (10.0, None), "%SMYS": (0.01, "P100")}
_J = {"J": (1.0, None)}
_UM = {"µm": (1.0, None), "mm": (1000.0, None)}
_N_CM = {"N/cm": (1.0, None), "N/mm": (10.0, None)}   # 1 N/mm = 10 N/cm (KURUM_AŞ 5410 7.4.4 N/mm yazar)
_TUZ = {"mg/m²": (1.0, None), "µg/cm²": (10.0, None)}     # 1 µg/cm² = 10 mg/m²


def _tek(birim):
    return {birim: (1.0, None)}


def _k(kontrol, ad, tur, birim, birimler, yol, gosterim, dayanak, eski=False):
    assert birim in birimler and birimler[birim] == (1.0, None), birim
    return {"kontrol": kontrol, "ad": ad, "tur": tur, "birim": birim, "birimler": birimler,
            "yol": yol, "gosterim": tuple(gosterim), "dayanak": dayanak, "eski": eski}


_YS, _UK = "yüzey hazırlığı", "uygulanmış kaplama"
_P1, _P2, _PD = "ISO 21809-1", "ISO 21809-2", "DIN 30670-1"

SAYISAL_KRITERLER = {
    # ── boru (API 5L 47) ──
    # su borusu tavanı (70 bar) EN 10217-1 standart değeridir, şirket değeri değil (V-5c4-23, kod partisi F)
    "p_test": _k("hidrostatik", N_("Hidrostatik test basıncı"), MIN, "bar", _BASINC,
                 "p_test.deger", ("test_basinci",),
                 "API 5L 47 10.2.6.1, 10.2.6.4, Table 26 / EN 10217-1"),
    # API 5L tavan koymaz (10.2.6.1; Table 26 dipnotları
    # gerekli basıncı kırpar, p_test'in içinde): yön yok, kıyassız (PDF doğrulaması, iki ajan)
    "p_tavan": _k("hidrostatik", N_("Hidrostatik test basıncı üst sınırı"), YONSUZ, "bar", _BASINC,
                  None, ("test_basinci",), "API 5L 47 10.2.6.1, Table 26 dipnot a-c"),
    "hidro_sure": _k("hidrostatik", N_("Hidrostatik test tutma süresi"), MIN, "s", _tek("s"),
                     None, (), "API 5L 47 10.2.6.1"),
    "cap_govde": _k("dis_cap", N_("Gövde dış çapı"), TOLERANS, "mm", _MM_D, "cap_govde",
                    ("cap_govde_formul", "cap_govde", "cevre_govde"), "API 5L 47 Table 10"),
    "cap_uc": _k("dis_cap", N_("Boru ucu dış çapı"), TOLERANS, "mm", _MM_D, "cap_uc",
                 ("cap_uc_formul", "cap_uc"), "API 5L 47 Table 10"),
    "et": _k("et_kalinligi", N_("Et kalınlığı (t)"), TOLERANS, "mm", _MM_T, "et",
             ("et_formul", "et_min_max"), "API 5L 47 Table 11"),
    "ovallik_govde": _k("ovalite", N_("Gövde ovalitesi"), MAKS, "mm", _MM_D, "ovallik_govde.mm",
                        ("oval_govde_formul", "ovallik_mm"), "API 5L 47 Table 10"),
    "ovallik_uc": _k("ovalite", N_("Boru ucu ovalitesi"), MAKS, "mm", _MM_D, "ovallik_uc.mm",
                     ("oval_uc_formul", "ovallik_mm"), "API 5L 47 Table 10"),
    "dogrusallik_toplam": _k("dogrusallik", N_("Toplam doğrusallık sapması"), MAKS, "mm",
                             {"mm": (1.0, None), "%L": (0.01, "L")}, "dogrusallik_toplam.deger",
                             ("dogrusallik",), "API 5L 47 9.11.3.4 a"),
    "dogrusallik_uc": _k("dogrusallik", N_("Boru ucu doğrusallık sapması"), MAKS, "mm", _MM,
                         "dogrusallik_uc.deger", ("dogrusallik",), "API 5L 47 9.11.3.4 b"),
    "kutle": _k("kutle", N_("Kütle toleransı"), TOLERANS, "%", _tek("%"), "kutle", ("kutle",),
                "API 5L 47 9.14.1"),
    "radyal_ofset": _k("kaynak_geometrisi", N_("Radyal kaçıklık"), MAKS, "mm", _MM_T,
                       "radyal_ofset.deger", ("radyal_ofset",), "API 5L 47 Table 14"),
    "bead_ic": _k("kaynak_geometrisi", N_("İç dikiş yüksekliği"), MAKS, "mm", _MM,
                  "bead_ic.deger", ("bead_ic",), "API 5L 47 Table 16"),
    "bead_dis": _k("kaynak_geometrisi", N_("Dış dikiş yüksekliği"), MAKS, "mm", _MM,
                   "bead_dis.deger", ("bead_dis",), "API 5L 47 Table 16"),
    "bead_uc_ic": _k("kaynak_geometrisi", N_("Boru ucu iç dikiş yüksekliği"), MAKS, "mm", _MM,
                     "bead_uc_ic.deger", ("bead_uc",), "API 5L 47 9.13.2.2 c"),
    "bead_uc_dis": _k("kaynak_geometrisi", N_("Boru ucu dış dikiş yüksekliği"), MAKS, "mm", _MM,
                      "bead_uc_dis.deger", ("bead_uc",), "API 5L 47 9.13.2.2 e"),
    "lot": _k("lot", N_("Lot büyüklüğü"), MAKS, "adet", _tek("adet"), "lot.deger", ("lot",),
              "API 5L 47 Table 18 No. 3-5"),
    "rt_rm_maks": _k("cekme", N_("En büyük akma / çekme oranı"), MAKS, "—", _tek("—"),
                     "rt_rm_maks.deger", ("mekanik",), "API 5L 47 Table 7"),
    "mandrel": _k("kilavuzlu_bukme", N_("Bükme mandrel çapı"), MAKS, "mm",
                  {"mm": (1.0, None), "×t": (1.0, "t")}, "mandrel.agb_mm", ("mandrel",),
                  "API 5L 47 10.2.4.6.2, Equation (5)"),
    "charpy_govde_ort": _k("charpy", N_("Çentik darbe enerjisi, gövde ortalama"), MIN, "J", _J,
                           "charpy.govde_ort", ("charpy",), "API 5L 47 9.8.2.1, Table 8"),
    "charpy_govde_tekil": _k("charpy", N_("Çentik darbe enerjisi, gövde tekil"), MIN, "J", _J,
                             "charpy.govde_tekil", ("charpy",), "API 5L 47 9.8.1.2"),
    "charpy_kaynak_ort": _k("charpy", N_("Çentik darbe enerjisi, kaynak ortalama"), MIN, "J", _J,
                            "charpy.kaynak_ort", ("charpy",), "API 5L 47 9.8.3.1"),
    "charpy_kaynak_tekil": _k("charpy", N_("Çentik darbe enerjisi, kaynak tekil"), MIN, "J", _J,
                              "charpy.kaynak_tekil", ("charpy",), "API 5L 47 9.8.1.2"),
    "charpy_sicaklik": _k("charpy", N_("Çentik darbe test sıcaklığı"), MAKS, "°C", _tek("°C"),
                          "charpy.sicaklik_c", ("charpy",), "API 5L 47 9.8.1.3, 9.8.2.1, 9.8.3.1"),
    # eski ad (2026-11-26 öncesi): dört enerji alanından hangisi olduğu belli değil; okunur,
    # yeni maddede seçilmez, motor reddeder (V-5c4-9 a)
    "charpy": _k("charpy", N_("Çentik darbe enerjisi"), YONSUZ, "J", _J, None, ("charpy",),
                 "API 5L 47 Table 8", eski=True),
    # ── dış kaplama (ISO 21809-1/-2); ad = yer_tutucu.KAPLAMA_YT anahtarı ──
    "k1_iletkenlik": _k("kaplama_asindirici_kirlilik",
                        N_("ISO 21809-1 aşındırıcı iletkenliği"), MAKS, "µS/cm", _tek("µS/cm"),
                        ("kaplama", _P1, _YS, "Aşındırıcının suda çözünür kirliliği (iletkenlik)"),
                        ("k1_iletkenlik", "kaplama_kriterleri"), "ISO 21809-1 Table 8"),
    "k1_tuz": _k("kaplama_cozunur_tuz", N_("ISO 21809-1 çözünür tuz"), MAKS, "mg/m²", _TUZ,
                 ("kaplama", _P1, _YS, "Kumlama sonrası çözünür tuz"), ("k1_tuz", "kaplama_kriterleri"),
                 "ISO 21809-1 Table 8"),
    "k1_puruzluluk": _k("kaplama_puruzluluk", N_("ISO 21809-1 yüzey pürüzlülüğü"), ARALIK, "µm",
                        _UM, ("kaplama", _P1, _YS, "Kumlanmış yüzey pürüzlülüğü"),
                        ("k1_puruzluluk", "kaplama_kriterleri"), "ISO 21809-1 Table 8"),
    "k1_fbe_kalinlik": _k("kaplama_kalinlik_epoksi", N_("ISO 21809-1 FBE kalınlığı"), ARALIK,
                          "µm", _UM, ("kaplama", _P1, _UK, "Epoksi kalınlığı — FBE"),
                          ("k1_fbe_kalinlik", "kaplama_kriterleri"), "ISO 21809-1 Table 9"),
    "k1_epoksi_sivi": _k("kaplama_kalinlik_epoksi", N_("ISO 21809-1 sıvı epoksi kalınlığı"), MIN,
                         "µm", _UM, ("kaplama", _P1, _UK, "Epoksi kalınlığı — sıvı epoksi"),
                         ("k1_epoksi_sivi", "kaplama_kriterleri"), "ISO 21809-1 Table 9"),
    "k1_yapistirici": _k("kaplama_kalinlik_yapistirici", N_("ISO 21809-1 yapıştırıcı kalınlığı"),
                         MIN, "µm", _UM, ("kaplama", _P1, _UK, "Yapıştırıcı kalınlığı"),
                         ("k1_yapistirici", "kaplama_kriterleri"), "ISO 21809-1 Table 9"),
    "k1_toplam_kalinlik": _k("kaplama_kalinlik_toplam",
                             N_("ISO 21809-1 toplam kaplama kalınlığı"), MIN, "mm",
                             {"mm": (1.0, None), "µm": (0.001, None)}, "kaplama_tablo2",
                             ("kaplama_kalinligi", "kaplama_kriterleri"), "ISO 21809-1 Table 2"),
    "k1_kur": _k("kaplama_kur", N_("ISO 21809-1 kür derecesi (ΔTg)"), ARALIK, "°C", _tek("°C"),
                 ("kaplama", _P1, _UK, "Kür derecesi (ΔTg)"), ("k1_kur", "kaplama_kriterleri"),
                 "ISO 21809-1 Table 7"),
    "k1_darbe": _k("kaplama_darbe", N_("ISO 21809-1 darbe dayanımı"), MIN, "J/mm",
                   _tek("J/mm"), ("kaplama", _P1, _UK, "Darbe dayanımı"),
                   ("k1_darbe", "kaplama_kriterleri"), "ISO 21809-1 Table 7"),
    "k1_soyulma_23": _k("kaplama_soyulma", N_("ISO 21809-1 soyulma mukavemeti, 23 °C"), MIN,
                        "N/mm", _tek("N/mm"), ("kaplama", _P1, _UK, "Soyulma mukavemeti"),
                        ("k1_soyulma_23", "kaplama_kriterleri"), "ISO 21809-1 Table 7"),
    "k1_soyulma_yuksek": _k("kaplama_soyulma",
                            N_("ISO 21809-1 soyulma mukavemeti, yüksek sıcaklık"), MIN, "N/mm",
                            _tek("N/mm"),
                            ("kaplama", _P1, _UK, "Soyulma mukavemeti @ yüksek sıcaklık"),
                            ("k1_soyulma_yuksek", "kaplama_kriterleri"), "ISO 21809-1 Table 7"),
    "k1_indentasyon_23": _k("kaplama_indentasyon", N_("ISO 21809-1 indentasyon, 23 °C"), MAKS,
                            "mm", _MM, ("kaplama", _P1, _UK, "Indentasyon"),
                            ("k1_indentasyon_23", "kaplama_kriterleri"), "ISO 21809-1 Table 7"),
    "k1_indentasyon_tasarim": _k("kaplama_indentasyon",
                                 N_("ISO 21809-1 indentasyon, maks. tasarım sıcaklığı"), MAKS,
                                 "mm", _MM,
                                 ("kaplama", _P1, _UK, "Indentasyon @ maks. tasarım sıcaklığı"),
                                 ("k1_indentasyon_tasarim", "kaplama_kriterleri"), "ISO 21809-1 Table 7"),
    "k1_uzama": _k("kaplama_uzama", N_("ISO 21809-1 kopmada uzama"), MIN, "%", _tek("%"),
                   ("kaplama", _P1, _UK, "PE/PP kopmada uzama"), ("k1_uzama", "kaplama_kriterleri"),
                   "ISO 21809-1 Table 7"),
    "k1_katodik_65": _k("kaplama_katodik", N_("ISO 21809-1 katodik ayrılma, 65 °C / 24 saat"),
                        MAKS, "mm", _MM,
                        ("kaplama", _P1, _UK, "Katodik ayrılma"),
                        ("k1_katodik_65", "kaplama_kriterleri"), "ISO 21809-1 Table 7"),
    "k1_katodik_23": _k("kaplama_katodik", N_("ISO 21809-1 katodik ayrılma, 23 °C / 28 gün"),
                        MAKS, "mm", _MM,
                        ("kaplama", _P1, _UK, "Katodik ayrılma"),
                        ("k1_katodik_23", "kaplama_kriterleri"), "ISO 21809-1 Table 7, Annex H"),
    "k1_katodik_isletme": _k("kaplama_katodik",
                             N_("ISO 21809-1 katodik ayrılma, maks. işletme sıcaklığı / 28 gün"),
                             MAKS, "mm", _MM,
                             ("kaplama", _P1, _UK, "Katodik ayrılma"),
                             ("k1_katodik_isletme", "kaplama_kriterleri"),
                             "ISO 21809-1 Table 7, Annex H"),
    # Table 7: iki sınır (ortalama / en büyük) iki kritere bölündü (V-5c4-21 b, kod partisi F; üç okuma):
    # k1_sicak_su en büyük değer (eski kayıtlardaki tek değer maks satırıydı), k1_sicak_su_ort ortalama
    "k1_sicak_su": _k("kaplama_sicak_su", N_("ISO 21809-1 sıcak su daldırma direnci, en büyük"), MAKS,
                      "mm", _MM, ("kaplama", _P1, _UK, "Sıcak su daldırma direnci"),
                      ("k1_sicak_su", "kaplama_kriterleri"), "ISO 21809-1 Table 7"),
    "k1_sicak_su_ort": _k("kaplama_sicak_su", N_("ISO 21809-1 sıcak su daldırma direnci, ortalama"),
                          MAKS, "mm", _MM, ("kaplama", _P1, _UK, "Sıcak su daldırma direnci — ortalama"),
                          ("k1_sicak_su_ort", "kaplama_kriterleri"), "ISO 21809-1 Table 7"),
    "k1_mfr": _k("kaplama_kararlilik", N_("ISO 21809-1 ürün kararlılığı (ΔMFR)"), MAKS, "%",
                 _tek("%"), ("kaplama", _P1, _UK, "Ürün kararlılığı — uygulama sırasında (ΔMFR)"),
                 ("k1_mfr", "kaplama_kriterleri"), "ISO 21809-1 Table 7"),
    "k2_iletkenlik": _k("kaplama_asindirici_kirlilik",
                        N_("ISO 21809-2 aşındırıcı iletkenliği"), MAKS, "µS/cm", _tek("µS/cm"),
                        ("kaplama", _P2, _YS, "Aşındırıcının suda çözünür kirliliği (iletkenlik)"),
                        ("k2_iletkenlik", "kaplama_kriterleri"), "ISO 21809-2 Table 3"),
    "k2_tuz": _k("kaplama_cozunur_tuz", N_("ISO 21809-2 çözünür tuz"), MAKS, "mg/m²", _TUZ,
                 ("kaplama", _P2, _YS, "Kumlama sonrası çözünür tuz"), ("k2_tuz", "kaplama_kriterleri"),
                 "ISO 21809-2 Table 3"),
    "k2_puruzluluk": _k("kaplama_puruzluluk", N_("ISO 21809-2 yüzey pürüzlülüğü"), ARALIK, "µm",
                        _UM, ("kaplama", _P2, _YS, "Kumlanmış yüzey pürüzlülüğü"),
                        ("k2_puruzluluk", "kaplama_kriterleri"), "ISO 21809-2 Table 3"),
    "k2_kalinlik": _k("kaplama_kalinlik_toplam", N_("ISO 21809-2 FBE kaplama kalınlığı"), ARALIK,
                      "µm", _UM, ("kaplama", _P2, _UK, "Kaplama kalınlığı"), ("k2_kalinlik", "kaplama_kriterleri"),
                      "ISO 21809-2 9.4, Table 4"),
    "k2_darbe": _k("kaplama_darbe", N_("ISO 21809-2 darbe"), MIN, "J", _J,
                   ("kaplama", _P2, _UK, "Darbe"), ("k2_darbe", "kaplama_kriterleri"), "ISO 21809-2 Table 4"),
    "k2_katodik_65": _k("kaplama_katodik", N_("ISO 21809-2 katodik ayrılma, 65 °C / 24 saat"),
                        MAKS, "mm", _MM,
                        ("kaplama", _P2, _UK, "Katodik ayrılma"),
                        ("k2_katodik_65", "kaplama_kriterleri"), "ISO 21809-2 Table 4"),
    "k2_katodik_28_65": _k("kaplama_katodik", N_("ISO 21809-2 katodik ayrılma, 65 °C / 28 gün"),
                           MAKS, "mm", _MM,
                           ("kaplama", _P2, _UK, "Katodik ayrılma"),
                           ("k2_katodik_28_65", "kaplama_kriterleri"), "ISO 21809-2 Table 4"),
    "k2_katodik_28_tasarim": _k("kaplama_katodik",
                                N_("ISO 21809-2 katodik ayrılma, maks. tasarım sıcaklığı / 28 gün"),
                                MAKS, "mm", _MM,
                                ("kaplama", _P2, _UK, "Katodik ayrılma"),
                                ("k2_katodik_28_tasarim", "kaplama_kriterleri"),
                                "ISO 21809-2 Table 4, A.10"),
    "k2_arayuz": _k("kaplama_arayuz_kirlilik", N_("ISO 21809-2 arayüz kirliliği"), MAKS, "%",
                    _tek("%"), ("kaplama", _P2, _UK, "Arayüz kirliliği"), ("k2_arayuz", "kaplama_kriterleri"),
                    "ISO 21809-2 Table 4"),
    # 10.3.2.1: ayar değeri, min/maks yok (iki ajan; V-5c4-22);
    # veri satırı yönü "metin" (V-5c4-24, kod partisi F)
    "k2_sureklilik": _k("kaplama_sureklilik", N_("ISO 21809-2 süreklilik test gerilimi"), YONSUZ,
                        "V/µm", _tek("V/µm"), ("kaplama", _P2, _UK, "Süreklilik — test gerilimi"),
                        ("k2_sureklilik", "kaplama_kriterleri"), "ISO 21809-2 10.3.2.1"),
    # ── dış kaplama DIN 30670-1 (Plan 7; spec §4.5, V-P7-21); ad = yer_tutucu.KAPLAMA_YT anahtarı.
    # Yönler veriden (din30670 KRITERLER yön sütunu; test denetler); PDF doğrulaması: G11 GO 2026-12-07 ──
    "d1_tuz": _k("kaplama_cozunur_tuz", N_("DIN 30670-1 çözünür tuz"), MAKS, "mg/m²", _TUZ,
                 ("kaplama", _PD, _YS, "Kumlama sonrası çözünür tuz"), ("d1_tuz", "kaplama_kriterleri"),
                 "DIN 30670-1 Table 4"),
    "d1_puruzluluk": _k("kaplama_puruzluluk", N_("DIN 30670-1 yüzey pürüzlülüğü"), ARALIK, "µm",
                        _UM, ("kaplama", _PD, _YS, "Kumlanmış yüzey pürüzlülüğü"),
                        ("d1_puruzluluk", "kaplama_kriterleri"), "DIN 30670-1 Table 4"),
    "d1_epoksi_kalinlik": _k("kaplama_kalinlik_epoksi", N_("DIN 30670-1 epoksi kalınlığı"), MIN,
                             "µm", _UM, ("kaplama", _PD, _UK, "Epoksi kalınlığı — astar"),
                             ("d1_epoksi_kalinlik", "kaplama_kriterleri"), "DIN 30670-1 Table 5"),
    "d1_yapistirici": _k("kaplama_kalinlik_yapistirici", N_("DIN 30670-1 yapıştırıcı kalınlığı"),
                         MIN, "µm", _UM, ("kaplama", _PD, _UK, "Yapıştırıcı kalınlığı"),
                         ("d1_yapistirici", "kaplama_kriterleri"), "DIN 30670-1 Table 5"),
    "d1_toplam_kalinlik": _k("kaplama_kalinlik_toplam",
                             N_("DIN 30670-1 toplam kaplama kalınlığı"), MIN, "mm",
                             {"mm": (1.0, None), "µm": (0.001, None)}, "kaplama_din_tablo3",
                             ("kaplama_kalinligi", "kaplama_kriterleri"), "DIN 30670-1 Table 3"),
    "d1_katodik_65": _k("kaplama_katodik", N_("DIN 30670-1 katodik ayrılma, 65 °C / 24 saat"),
                        MAKS, "mm", _MM,
                        ("kaplama", _PD, _UK, "Katodik ayrılma"),
                        ("d1_katodik_65", "kaplama_kriterleri"), "DIN 30670-1 Table 5"),
    "d1_soyulma_hortum_20": _k("kaplama_soyulma",
                               N_("DIN 30670-1 soyulma mukavemeti, hortum ekstrüzyonu, 20 °C"), MIN,
                               "N/cm", _N_CM,
                               ("kaplama", _PD, _UK,
                                "Soyulma mukavemeti — hortum ekstrüzyonu"),
                               ("d1_soyulma_hortum_20", "kaplama_kriterleri"), "DIN 30670-1 Table 5"),
    "d1_soyulma_sarma_20": _k("kaplama_soyulma",
                              N_("DIN 30670-1 soyulma mukavemeti, sarma ekstrüzyonu, 20 °C"), MIN,
                              "N/cm", _N_CM,
                              ("kaplama", _PD, _UK, "Soyulma mukavemeti — sarma ekstrüzyonu"),
                              ("d1_soyulma_sarma_20", "kaplama_kriterleri"), "DIN 30670-1 Table 5"),
    "d1_darbe": _k("kaplama_darbe", N_("DIN 30670-1 darbe dayanımı"), MIN, "J/mm", _tek("J/mm"),
                   ("kaplama", _PD, _UK, "Darbe dayanımı"),
                   ("d1_darbe", "kaplama_kriterleri"), "DIN 30670-1 Table 5"),
    "d1_indentasyon_23": _k("kaplama_indentasyon", N_("DIN 30670-1 indentasyon, 23 °C"), MAKS,
                            "mm", _MM, ("kaplama", _PD, _UK, "Indentasyon"),
                            ("d1_indentasyon_23", "kaplama_kriterleri"), "DIN 30670-1 Table 5"),
    "d1_indentasyon_tasarim": _k("kaplama_indentasyon",
                                 N_("DIN 30670-1 indentasyon, maks. tasarım sıcaklığı"), MAKS,
                                 "mm", _MM,
                                 ("kaplama", _PD, _UK, "Indentasyon @ maks. tasarım sıcaklığı"),
                                 ("d1_indentasyon_tasarim", "kaplama_kriterleri"), "DIN 30670-1 Table 5"),
    "d1_uzama": _k("kaplama_uzama", N_("DIN 30670-1 kopmada uzama"), MIN, "%", _tek("%"),
                   ("kaplama", _PD, _UK, "PE kopmada uzama"),
                   ("d1_uzama", "kaplama_kriterleri"), "DIN 30670-1 Table 5"),
    "d1_mfr": _k("kaplama_kararlilik", N_("DIN 30670-1 ürün kararlılığı (ΔMFR)"), MAKS, "%",
                 _tek("%"), ("kaplama", _PD, _UK, "Ürün kararlılığı (ΔMFR)"),
                 ("d1_mfr", "kaplama_kriterleri"), "DIN 30670-1 Table 5"),
}


def kesin_olabilir(kriter):
    """V-5c4d-13 / V-5c4e-6 (karar 2026-12-02): kesin sınır (> / <) yalnız kaplama KRITERLER
    satırından okunan en az / en çok kriterinde; metin "< 2" / "> 5" yazılır. Boru kriterlerinin
    metni "maks." yazar (kesinliği gösteremez), aralık / tolerans uçları ≤ / ≥ kalır."""
    t = SAYISAL_KRITERLER[kriter]
    return isinstance(t["yol"], tuple) and t["tur"] in (MIN, MAKS)


def tavan_olabilir(kriter, birim):
    """V-5c4e-7 (karar 2026-12-02): «formül + tavan» ("0,125 × t, en çok 3,2 mm"): en çok türündeki
    kriterde, tabanlı (formül) birimle; tavan kriterin standart biriminde."""
    t = SAYISAL_KRITERLER[kriter]
    return t["tur"] == MAKS and birim in t["birimler"] and t["birimler"][birim][1] is not None


def kriterleri(kontrol, eski=False):
    """Kontrolün kriterleri katalog sırasıyla; eski=True eski adları da verir (okuma yolu)."""
    return tuple(ad for ad, k in SAYISAL_KRITERLER.items()
                 if k["kontrol"] == kontrol and (eski or not k["eski"]))


def _nfkc(birim):
    """NFKC: aynı karakterin farklı kod noktaları (µ U+00B5 = μ U+03BC; ² = 2). Boşluk atılmaz."""
    return unicodedata.normalize("NFKC", birim)


def _katlanabilir(birim):
    """Harf büyüklüğü yalnız yazım TAMAMEN küçük ya da TAMAMEN büyük ve birden çok harfliyse
    katlanır ("mpa", "MPA", "MM"). Karışık yazımda ("mPa" milipaskal, "Mm" megametre) ya da tek
    harfte ("S" siemens, "%T") önek / sembol anlam taşır: tahmin yapılmaz (doğrulama ORTA-A)."""
    harfler = [ch for ch in birim if ch.isalpha()]
    return len(harfler) > 1 and (birim == birim.lower() or birim == birim.upper())


def birim_esle(kriter, birim):
    """Yazılan birimi kriterin izinli biriminin yazımına eşler ("mpa" → "MPa", "mg/m2" →
    "mg/m²", μm → µm); yalnız açık eşdeğerler, tahmin yok. Eşleşme yoksa (ya da katalogda iki
    birim aynı anahtara düşüyorsa) None. Yalnız GİRİŞ / DOĞRULAMA noktasında kullanılır; kayda
    kanonik yazım girer, motor (`standart_birime`) eşleme yapmaz."""
    if not isinstance(birim, str):
        return None
    izinli = SAYISAL_KRITERLER[kriter]["birimler"]
    if birim in izinli:
        return birim
    yazilan = _nfkc(birim)
    bulunan = [b for b in izinli if _nfkc(b) == yazilan]
    if not bulunan and _katlanabilir(yazilan):
        bulunan = [b for b in izinli if _nfkc(b).casefold() == yazilan.casefold()]
    return bulunan[0] if len(bulunan) == 1 else None


def standart_birime(deger, birim, kriter, tabanlar):
    """Değeri kriterin standart birimine çevirir (5c-4b motoru kullanır). tabanlar: {"t", "D",
    "L", "P100": sayı}. Katalogda olmayan birim ya da eksik taban: KeyError."""
    # Eşdeğer yazım bile çevrilmez: kayıttaki birim kanonik olmalı; değilse KeyError (V-5c4-9 a)
    katsayi, taban = SAYISAL_KRITERLER[kriter]["birimler"][birim]
    return deger * katsayi * (1.0 if taban is None else tabanlar[taban])
