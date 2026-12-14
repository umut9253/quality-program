# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""app/musteri.py: müşteri kartı kuralları (2026-11-17). Qt'siz, veritabanı yok."""
import unicodedata

import pytest

from app import kimlik as K
from app import musteri as M


def kart(ad="ÖRNEK BORU SANAYİ A.Ş.", **k):
    return dict(M.kayit_kur(ad), **k)


def test_ad_duzelt_kirpar_ve_ic_bosluklari_teke_indirir():
    assert M.ad_duzelt("  ÖRNEK   BORU \t A.Ş.  ") == "ÖRNEK BORU A.Ş."
    assert M.ad_duzelt("") == ""


@pytest.mark.parametrize("a, b", [("KURUM_AŞ", "kurum_aş"), ("IŞIK A.Ş.", "ışık a.ş."),
                                  ("İMALAT LTD.", "imalat  ltd."), ("A  B", " A B ")])
def test_anahtar_tr_fold_ve_bosluk_sadelestirme(a, b):
    assert M.anahtar(a) == M.anahtar(b)


def test_anahtar_s_katlamasi_yok_kurum_as_ve_kurum_as_ayri():
    assert M.anahtar("KURUM_AŞ") != M.anahtar("KURUM_AS")


def test_kayit_kur_alanlar_ve_duzeltme():
    v = M.kayit_kur("  ÖRNEK  A.Ş. ", [{"kurum": " KURUM_B ", "ad": "Genel "}],
                    telefon=" 0312 000 00 00 ", eposta=" satin@ornek.example ",
                    adres=" Adres 1\nAdres 2\n", yetkili=" Ad Soyad ")
    assert v == {"ad": "ÖRNEK A.Ş.", "varsayilan_sartnameler": [{"kurum": "KURUM_B", "ad": "Genel"}],
                 "telefon": "0312 000 00 00", "eposta": "satin@ornek.example",
                 "adres": "Adres 1\nAdres 2", "yetkili": "Ad Soyad", "durum": M.AKTIF}
    M.tutarlilik_kontrol(v)


def test_iletisim_alanlari_istege_bagli_bos_olabilir_ve_tek_iletisim_alani_yok():
    """V-M-1 (2026-11-20): ayrı alanlar; hepsi boş olabilir; eski tek `iletisim` alanı yok."""
    v = M.kayit_kur("X A.Ş.")
    assert M.ILETISIM_ALANLARI == ("yetkili", "telefon", "eposta", "adres")
    assert {a: v[a] for a in M.ILETISIM_ALANLARI} == dict.fromkeys(M.ILETISIM_ALANLARI, "")
    assert "iletisim" not in v
    M.tutarlilik_kontrol(v)


@pytest.mark.parametrize("eposta", ["", "a@b", "satin.alma@ornek.example"])
def test_eposta_bos_ya_da_at_isaretli_kabul(eposta):
    M.tutarlilik_kontrol(kart(eposta=eposta))


@pytest.mark.parametrize("bozuk, mesaj", [
    ({"ad": ""}, "boş"),
    ({"ad": "   "}, "boş"),
    ({"ad": None}, "boş"),
    ({"ad": " X "}, "düzeltilmemiş"),
    ({"ad": "A  B"}, "düzeltilmemiş"),
    ({"durum": "silik"}, "durum"),
    ({"telefon": None}, "metin olmalı"),
    ({"eposta": 5}, "metin olmalı"),
    ({"adres": None}, "metin olmalı"),
    ({"yetkili": ["x"]}, "metin olmalı"),
    ({"eposta": "satin.ornek.example"}, "@"),
    ({"varsayilan_sartnameler": "KURUM_B"}, "biçimi"),
    ({"varsayilan_sartnameler": [{"kurum": "KURUM_B"}]}, "biçimi"),
    ({"varsayilan_sartnameler": [{"kurum": "", "ad": "x"}]}, "biçimi"),
    ({"varsayilan_sartnameler": [{"kurum": "KURUM_B", "ad": "x"}, {"kurum": "kurum_b", "ad": "X"}]},
     "iki kez"),
])
def test_tutarlilik_kontrol_reddeder(bozuk, mesaj):
    with pytest.raises(M.MusteriHatasi, match=mesaj):
        M.tutarlilik_kontrol(dict(kart(), **bozuk))


def test_tutarlilik_kontrol_sozluk_degilse_reddeder():
    with pytest.raises(M.MusteriHatasi, match="biçimi"):
        M.tutarlilik_kontrol(["ad"])


def test_ekle_kontrol_tekillik_tr_fold_ve_bosluk():
    var = [kart("İMALAT BORU A.Ş.")]
    with pytest.raises(M.MusteriHatasi, match="zaten kayıtlı"):
        M.ekle_kontrol(var, kart("imalat boru a.ş."))
    with pytest.raises(M.MusteriHatasi, match="zaten kayıtlı"):
        M.ekle_kontrol(var, kart("ımalat  boru A.Ş."))        # ı/i eşdeğer; çift boşluk
    M.ekle_kontrol(var, kart("BAŞKA A.Ş."))
    M.ekle_kontrol(var, kart("KURUM_AŞ"))
    M.ekle_kontrol([kart("KURUM_AŞ")], kart("KURUM_AS"))              # ş→s katlaması yok (V-M-2)


def test_guncelle_kontrol_kendisi_sayilmaz_baskasi_sayilir():
    var = [kart("A A.Ş."), kart("B A.Ş.")]
    M.guncelle_kontrol(var, 0, kart("A A.Ş.", durum=M.PASIF))   # kendisi
    with pytest.raises(M.MusteriHatasi, match="zaten kayıtlı"):
        M.guncelle_kontrol(var, 0, kart("b a.ş."))


def test_sil_kontrol_kullanilmis_kart_silinmez():
    itp = [{"musteri_id": 3}, {"musteri_id": 3}, {"musteri_id": 4}, {}]
    with pytest.raises(M.MusteriHatasi, match="2 ITP kaydında.*pasife"):
        M.sil_kontrol(3, itp)
    M.sil_kontrol(9, itp)
    M.sil_kontrol(3, [])


def sart(i, kurum, ad, durum="yururlukte", rev_sira=0):
    return i, {"kurum": kurum, "ad": ad, "durum": durum, "rev_sira": rev_sira}


def test_varsayilan_secim_aile_en_yuksek_yururlukteki_revizyon():
    kayit = dict([sart(1, "KURUM_AŞ", "Boru", rev_sira=0), sart(2, "KURUM_AŞ", "Boru", rev_sira=1),
                  sart(3, "KURUM_AŞ", "Boru", "taslak", rev_sira=2),
                  sart(4, "KURUM_AŞ", "Kaplama"), sart(5, "KURUM_B", "Genel")])
    m = M.kayit_kur("X", [{"kurum": "kurum_as".replace("s", "ş"), "ad": "BORU"},
                          {"kurum": "KURUM_AŞ", "ad": "Kaplama"}])
    secim, yok = M.varsayilan_secim(m, kayit)
    assert secim == [{"id": 2, "gruplar": []}, {"id": 4, "gruplar": []}]
    assert yok == []


def test_varsayilan_secim_yururlukte_olmayan_aile_bulunamayan():
    kayit = dict([sart(1, "KURUM_AŞ", "Boru", "taslak"), sart(2, "KURUM_B", "Genel", "revize"),
                  sart(3, "KURUM X", "Std")])
    m = M.kayit_kur("X", [{"kurum": "KURUM_AŞ", "ad": "Boru"}, {"kurum": "KURUM_B", "ad": "Genel"},
                          {"kurum": "KURUM X", "ad": "Std"}, {"kurum": "YOK", "ad": "Hiç"}])
    secim, yok = M.varsayilan_secim(m, kayit)
    assert secim == [{"id": 3, "gruplar": []}]
    assert yok == [{"kurum": "KURUM_AŞ", "ad": "Boru"}, {"kurum": "KURUM_B", "ad": "Genel"},
                   {"kurum": "YOK", "ad": "Hiç"}]


def test_varsayilan_secim_listesiz_kart_bos():
    assert M.varsayilan_secim(M.kayit_kur("X"), {}) == ([], [])


def itp(musteri, **k):
    return dict({"baslik": {"musteri": musteri}}, **k)


def test_goc_plani_birlesme_sira_ve_ilk_yazim():
    plan = M.goc_plani([itp("KURUM_AŞ"), itp("KURUM_B  Genel"), itp(" kurum_aş "), itp("kurum_b genel"),
                        itp("KURUM_AS"), itp("KURUM_AŞ A.Ş.")])
    assert plan == {"kartlar": [{"ad": "KURUM_AŞ", "indeksler": [0, 2]},
                                {"ad": "KURUM_B Genel", "indeksler": [1, 3]},
                                {"ad": "KURUM_AS", "indeksler": [4]},
                                {"ad": "KURUM_AŞ A.Ş.", "indeksler": [5]}],
                    "bos": [], "okunamayan": []}


def test_goc_plani_bos_ve_bozuk_atlanir():
    plan = M.goc_plani([itp(""), itp("   "), {"baslik": {}}, {"baslik": "bozuk"}, "kayit",
                        {"baslik": {"musteri": None}}, {"baslik": {"musteri": 5}}, {},
                        itp("X A.Ş.")])
    assert plan["kartlar"] == [{"ad": "X A.Ş.", "indeksler": [8]}]
    assert plan["bos"] == [0, 1, 2]
    assert plan["okunamayan"] == [3, 4, 5, 6, 7]


def test_goc_plani_bagli_kayit_planlanmaz_ve_tekrar_ayni_sonuc():
    kayitlar = [itp("A A.Ş."), itp("B A.Ş.", musteri_id=7)]
    assert M.goc_plani(kayitlar) == {"kartlar": [{"ad": "A A.Ş.", "indeksler": [0]}],
                                     "bos": [], "okunamayan": []}
    assert M.goc_plani(kayitlar) == M.goc_plani(kayitlar)
    assert M.goc_plani([]) == {"kartlar": [], "bos": [], "okunamayan": []}


# ── elle birleştirme (V-M-4, 2026-11-20) ─────────────────────────────
def _itp(kid, durum="taslak"):
    return {"musteri_id": kid, "durum": durum, "baslik": {"musteri": "x"}}


def test_birlestir_plani_taslak_ve_kilitli_ayrilir_baska_kart_girmez():
    mus = {1: kart("A A.Ş."), 2: kart("B A.Ş."), 3: kart("C A.Ş.")}
    itp = [_itp(1), _itp(1, "onayli"), _itp(2), _itp(1, "revize"), _itp(3), {"durum": "taslak"}]
    assert M.birlestir_plani(1, 2, mus, itp) == {"taslak": [0], "kilitli": [1, 3]}


def test_birlestir_plani_pasif_kaynak_kabul():
    mus = {1: kart("A A.Ş.", durum=M.PASIF), 2: kart("B A.Ş.")}
    assert M.birlestir_plani(1, 2, mus, []) == {"taslak": [], "kilitli": []}


@pytest.mark.parametrize("k, h, mesaj", [(1, 1, "kendisiyle"), (9, 2, "listede yok"),
                                         (1, 9, "listede yok"), (1, 3, "pasif")])
def test_birlestir_plani_hatalari(k, h, mesaj):
    mus = {1: kart("A A.Ş."), 2: kart("B A.Ş."), 3: kart("C A.Ş.", durum=M.PASIF)}
    with pytest.raises(M.MusteriHatasi, match=mesaj):
        M.birlestir_plani(k, h, mus, [_itp(1)])


# ── V-M-2 (2026-11-20): aksan katlamalı benzer kart eşleşmesi ────────────────────────────────
@pytest.mark.parametrize("a, b", [("KURUM_AŞ", "KURUM_AS"), ("Kurum_aş A.Ş.", "kurum_as  a.s."),
                                  ("ÇAĞRI ÜLKÜ ÖZ", "CAGRI ULKU OZ"), ("IŞIK", "ISIK"),
                                  ("İŞİK", "isik"), ("ışık", "ISIK")])
def test_aksan_anahtar_turkce_aksanlari_katlar(a, b):
    assert M.aksan_anahtar(a) == M.aksan_anahtar(b)


def test_aksan_anahtar_farkli_firma_ayri_ve_kesin_anahtar_degismedi():
    assert M.aksan_anahtar("KURUM_AŞ") != M.aksan_anahtar("BOTAN")
    assert M.anahtar("KURUM_AŞ") != M.anahtar("KURUM_AS")            # kesin tekillik aynı (V-M-2)
    M.ekle_kontrol([kart("KURUM_AŞ")], kart("KURUM_AS"))             # iki ayrı kart hâlâ eklenebilir


def test_benzer_kartlar_aksan_farkli_eslesir_kesin_ayni_ve_haric_eslesmez():
    kartlar = {1: kart("KURUM_AŞ"), 2: kart("DİĞER A.Ş."), 3: kart("KURUM_AS")}
    # kesin aynı kart (3) hata yolundadır (önce ekle_kontrol); benzer olarak yalnız farklı yazımlar gelir
    assert [i for i, __ in M.benzer_kartlar("Kurum_as", kartlar)] == [1]
    assert [i for i, __ in M.benzer_kartlar("KURUM_AŞ  ", {1: kartlar[1], 2: kartlar[2]})] == []
    assert [i for i, __ in M.benzer_kartlar("KURUM_AS", {1: kartlar[1], 2: kartlar[2]})] == [1]
    assert [i for i, k in M.benzer_kartlar("diger a.s.", kartlar)] == [2]
    assert M.benzer_kartlar("KURUM_AS", {1: kartlar[1]}, haric=1) == []     # kendisi sayılmaz
    assert M.benzer_kartlar("BOTAN", kartlar) == []


def test_benzer_kartlar_pasif_kart_da_eslesir():
    assert [i for i, __ in M.benzer_kartlar("KURUM_AS", {5: kart("KURUM_AŞ", durum="pasif")})] == [5]


# ── D-7 (2026-11-20): benzer ad noktalama ve sondaki şirket eklerini yok sayar ─────────────────
@pytest.mark.parametrize("a, b", [
    ("KURUM_AŞ A.Ş.", "KURUM_AS AS"), ("KURUM_AŞ A.Ş.", "KURUM_AŞ"), ("KURUM_AŞ", "kurum_as a.s."),
    ("Örnek Metal Ltd. Şti.", "ORNEK METAL"), ("Örnek Metal LTD.ŞTİ.", "ornek metal ltd sti"),
    ("Demir-Çelik San. ve Tic. A.Ş.", "DEMIR CELIK"), ("Demir, Çelik SAN. TİC. LTD. ŞTİ.", "demir celik"),
    ("Demir Çelik Sanayi ve Ticaret Anonim Şirketi", "DEMİR ÇELİK A.Ş."),
    ("Boru A.O.", "BORU"), ("Boru Limited Şirketi", "BORU AS"), ("Boru A Ş", "BORU"),
    ("AS METAL A.Ş.", "as metal"), ("AS METAL A.Ş.", "AS METAL"),
    # V-M-25 (2026-11-20, kullanıcı kararı): karma unvanlar da yakalanır; ek atılınca sonda kalan "ve" da düşer
    ("Demir Sanayi ve Tic. Ltd. Şti.", "Demir"), ("Demir San. ve Ticaret A.Ş.", "Demir"),
    ("Demir Tic. ve San.", "Demir"), ("Demir Ticaret ve Sanayi", "Demir"),
    ("Demir Sanayi & Ticaret Ltd.", "Demir"), ("Demir ve Çelik A.Ş.", "DEMIR VE CELIK"),
    ("Demir & Çelik", "Demir ve Çelik"),       # "&" gövdede "ve" ile eşdeğer
    ("A&B İnşaat A.Ş.", "AB İnşaat"),          # tek harfler arasındaki "&" kısaltmanın parçası (gerileme bekçisi)
    ("A & B Boru", "AB Boru"),
])
def test_d7_benzer_anahtar_nokta_ve_sirket_eki_yok_sayilir(a, b):
    assert M.benzer_anahtar(a) == M.benzer_anahtar(b) is not None


@pytest.mark.parametrize("a, b", [
    ("KURUM_AŞ A.Ş.", "Kurum_aş Boru Hatları ile Petrol Taşıma A.Ş."),   # farklı ad gövdesi
    ("AS METAL A.Ş.", "METAL A.Ş."),                               # ortadaki "AS" gövdedir
    ("AS METAL", "METAL"), ("Demir Çelik", "Demir Boru"), ("KURUM_AŞ", "BOTAN"),
    ("Boru Ticaret Merkezi", "Boru"),                              # ek yalnız SONDA atılır
    ("Demir ve Çelik A.Ş.", "Demir"),                              # gövdedeki "ve" korunur (V-M-25)
    ("Demir ve Çelik", "Çelik"),
])
def test_d7_benzer_anahtar_farkli_govde_eslesmez(a, b):
    assert M.benzer_anahtar(a) != M.benzer_anahtar(b)


@pytest.mark.parametrize("ad", ["A.Ş.", "LTD. ŞTİ.", "SAN. VE TİC. A.Ş.", "...", "-", "AS",
                                "Ticaret ve Sanayi", "Tic. ve San. Ltd."])
def test_d7_yalniz_eklerden_olusan_ad_bos_anahtar_uretmez_eslesmez(ad):
    assert M.benzer_anahtar(ad) is None
    assert M.benzer_kartlar(ad, {1: kart("A.S."), 2: kart("LTD")}) == []
    assert M.benzer_kartlar("KURUM_AŞ", {1: kart(ad)}) == []


def test_d7_benzer_kartlar_noktalama_ek_farkini_sorar_kesin_tekillik_degismedi():
    kartlar = {1: kart("KURUM_AŞ A.Ş."), 2: kart("Kurum_aş Boru Hatları ile Petrol Taşıma A.Ş.")}
    assert [i for i, __ in M.benzer_kartlar("KURUM_AS AS", kartlar)] == [1]
    assert [i for i, __ in M.benzer_kartlar("KURUM_AŞ", kartlar)] == [1]
    assert [i for i, __ in M.benzer_kartlar("KURUM_AŞ A.Ş.", {1: kartlar[1]})] == []   # kesin aynı: hata yolu
    assert M.anahtar("KURUM_AŞ A.Ş.") != M.anahtar("KURUM_AŞ AŞ")                       # kesin tekillik aynı
    M.ekle_kontrol([kart("KURUM_AŞ A.Ş.")], kart("KURUM_AŞ"))                           # ayrı kart eklenebilir


# ── V-M-17 değişikliği (2026-11-20): pasif kart için "Aktifleştirilsin mi?" kuralı (Qt'siz) ───────
@pytest.mark.parametrize("durum, rol, beklenen", [
    ("pasif", None, True), ("pasif", K.YONETICI, True), ("pasif", K.DUZENLEYICI, True),
    ("pasif", K.OKUYUCU, False), ("aktif", None, False), ("aktif", K.YONETICI, False)])
def test_v_m_17_aktiflestirme_sorulur_yalniz_pasif_kartta_ve_duzenleme_yetkisiyle(durum, rol, beklenen):
    assert M.aktiflestirme_sorulur(kart("KURUM_AŞ", durum=durum), rol) is beklenen


def test_v_m_17_aktiflestirme_sorusu_metni():
    assert M.aktiflestirme_sorusu(kart("KURUM_AŞ A.Ş.")) == "'KURUM_AŞ A.Ş.' pasif. Aktifleştirilsin mi?"


@pytest.mark.parametrize("girdi, beklenen", [
    ("KURUM_AŞ A.Ş.", "KURUM_AŞ A.Ş."),
    ("KURUM_B / abc inşaat", "KURUM_B / Abc İnşaat"),
    ("örnek mühendislik ltd.", "Örnek Mühendislik Ltd."),
    ("istanbul boru", "İstanbul Boru"),
    ("ışık metal", "Işık Metal"),
    ("demir ve çelik", "Demir ve Çelik"),
    ("demir ile çelik veya boru", "Demir ile Çelik veya Boru"),
    ("demir VE çelik", "Demir VE Çelik"),
    ("ve ticaret", "Ve Ticaret"),
    ("3m türkiye", "3m Türkiye"),
    ("abc (türkiye)", "Abc (Türkiye)"),
    ("abc-def a.ş.", "Abc-Def A.Ş."),
    ("a & b çelik", "A & B Çelik"),
    ("şahin çağrı ğ ü ö", "Şahin Çağrı Ğ Ü Ö"),
    ("  abc    inşaat  ", "Abc İnşaat"),
    ("ABC iNŞAAT", "ABC iNŞAAT"),               # ORTA-1 (2026-11-22): karışık harfli kelime artık korunur
    ("iTEP", "iTEP"),                           # 2026-11-22 ORTA-1: kelime içinde büyük harf, ilk harf küçük: dokunulmaz
    ("eBay", "eBay"),
    ("iPhone servis", "iPhone Servis"),
    ("e-fatura", "E-Fatura"),
    ("e-Fatura", "e-Fatura"),                   # BÜTÜN kelime (boşlukla ayrılan) karışık harfli: dokunulmaz
    ("iTEP-test", "iTEP-test"),                 # bütün kelime karışık harfli: dokunulmaz
    ("e-Fatura hizmetleri", "e-Fatura Hizmetleri"),   # yalnız karışık kelime korunur, diğerleri büyür
    ("kurum_b/ABC boru", "kurum_b/ABC Boru"),
    ("www.abc.com", "Www.Abc.Com"),
    ("x-ray", "X-Ray"),
    ("µ-tech ltd", "µ-Tech Ltd"),               # DÜŞÜK-1: büyütülünce küçültülünce dönmeyen harfe dokunulmaz
    ("ςabc", "ςabc"),
    ("", ""),
    ("   ", ""),
])
def test_buyuk_harfle_baslat_yalniz_ilk_harf_turkce_baglaclar_kucuk(girdi, beklenen):
    assert M.buyuk_harfle_baslat(girdi) == beklenen


def test_kati_anahtar_nfc_adimi_ayristirilmis_harfi_birlestirir():
    nfd = unicodedata.normalize("NFD", "ABC İnşaat Çelik")
    assert nfd != "ABC İnşaat Çelik"
    assert M.kati_anahtar(nfd) == M.kati_anahtar("abc inşaat çelik")


def test_buyuk_harfle_baslat_saf_ve_ikinci_uygulamada_degismez():
    ilk = M.buyuk_harfle_baslat("kurum_b / abc inşaat ve ticaret a.ş.")
    assert ilk == "Kurum_b / Abc İnşaat ve Ticaret A.Ş."
    assert M.buyuk_harfle_baslat(ilk) == ilk


def test_kati_anahtar_yalniz_gercek_buyuk_kucuk_ciftleri_esit_sayar():
    assert M.kati_anahtar("DİŞ TİCARET") != M.kati_anahtar("DIŞ TİCARET")
    assert M.kati_anahtar("abc inşaat") == M.kati_anahtar("ABC İNŞAAT")
    assert M.kati_anahtar("ışık") == M.kati_anahtar("IŞIK")
    assert M.kati_anahtar("ABC INŞAAT") != M.kati_anahtar("ABC İnşaat")
    assert M.kati_anahtar("  ABC   İnşaat ") == M.kati_anahtar("abc inşaat")
    # kart tekilliği (anahtar) değişmedi: I/İ eşdeğer
    assert M.anahtar("DİŞ") == M.anahtar("DIŞ")


# ── Antigravity A-D1 (2026-11-23): karışık harfli PARÇAYA dokunulmaz; bağlaç noktalamayla da küçük ──
@pytest.mark.parametrize("girdi, beklenen", [
    ("Abc-iTEP", "Abc-iTEP"),                  # tire ile ayrılan parça kendi içinde karışık harfli
    ("abc-iTEP", "abc-iTEP"),                  # (bütün sözcük de karışık: eski kural)
    ("Abc/e-Fatura", "Abc/e-Fatura"),          # "/" ile ayrılan parça "e-Fatura" bütün olarak karışık
    ("Abc-e-Fatura", "Abc-e-Fatura"),          # en makul sonuç: bitişik tireli koşu "e-Fatura" korunur
    ("KURUM_B-iTEP boru", "KURUM_B-iTEP Boru"),
    ("Abc.iTEP", "Abc.iTEP"),                  # "." ile ayrılan parça
    ("Abc-def/iTEP-test", "Abc-Def/iTEP-test"),
    ("e-Fatura", "e-Fatura"), ("iTEP-test", "iTEP-test"), ("www.abc.com", "Www.Abc.Com"),
    ("x-ray", "X-Ray"), ("e-fatura", "E-Fatura"), ("Abc/e-fatura", "Abc/E-Fatura"),
])
def test_ag_d1_karisik_harfli_parcaya_dokunulmaz(girdi, beklenen):
    assert M.buyuk_harfle_baslat(girdi) == beklenen


@pytest.mark.parametrize("girdi, beklenen", [
    ("demir ve, çelik", "Demir ve, Çelik"),
    ("demir (ve) çelik", "Demir (ve) Çelik"),
    ("demir ve; çelik", "Demir ve; Çelik"),
    ("(ve çelik)", "(Ve Çelik)"),               # ilk kelime kuralı: "(" kelimeden sayılmaz
    ("ve, çelik", "Ve, Çelik"),
    ("demir VE, çelik", "Demir VE, Çelik"),     # tamamı küçük değilse dokunulmaz
    ("demir ile (veya) boru", "Demir ile (veya) Boru"),
])
def test_ag_d1_baglac_noktalama_yanindayken_de_kucuk_kalir(girdi, beklenen):
    assert M.buyuk_harfle_baslat(girdi) == beklenen


# ── Antigravity A-O2 / A-D2 (2026-11-23): sondaki tek harf koşusu şirket ekiyle birleşmez ─────────
@pytest.mark.parametrize("a, b", [
    ("X A.Ş.", "X"), ("3 M A.Ş.", "3M"), ("3 M A.Ş.", "3 M"), ("Boru 1 A.Ş.", "Boru 1"),
    ("J. P. A.Ş.", "JP"), ("J. P. A.Ş.", "J. P."), ("A.B. A.Ş.", "AB"), ("A B A.Ş.", "AB"),
    ("X Ltd.", "X"), ("X A.O.", "X"), ("X L.T.D. Ş.T.İ.", "X"),
    ("A. & B. Boru", "AB Boru"), ("A. & B. Boru A.Ş.", "A&B Boru"),   # A-D2
])
def test_ag_o2_sondaki_tek_harf_kosusu_sirket_ekiyle_birlesmez(a, b):
    assert M.benzer_anahtar(a) == M.benzer_anahtar(b) is not None


@pytest.mark.parametrize("a, b", [("X A.Ş.", "XAS"), ("Boru 1 A.Ş.", "Boru 1AS")])
def test_ag_o2_birlesik_ek_yanlis_pozitif_uretmez(a, b):
    assert M.benzer_anahtar(a) != M.benzer_anahtar(b)


@pytest.mark.parametrize("ad", ["ve Ticaret", "A.Ş. ve", "ve", "San. ve", "ve A.Ş."])
def test_ag_d2_tek_ve_kalmaz_bos_anahtar(ad):                          # A-D2: "ve" tek başına anahtar olmaz
    assert M.benzer_anahtar(ad) is None


# ── Antigravity A-O3 (2026-11-23): NFC ───────────────────────────────────────────────────────────
def test_ag_o3_nfd_ve_nfc_ayni_kart_sayilir_ekle_kontrol_reddeder():
    nfc, nfd = "KURUM_AŞ", unicodedata.normalize("NFD", "KURUM_AŞ")
    assert nfc != nfd and M.anahtar(nfc) == M.anahtar(nfd)
    with pytest.raises(M.MusteriHatasi):
        M.ekle_kontrol([kart(nfc)], dict(kart(), ad=nfd))             # ham NFD girdi (kayit_kur'dan geçmemiş)
    with pytest.raises(M.MusteriHatasi):
        M.ekle_kontrol([dict(kart(), ad=nfd)], kart(nfc))             # eski NFD kayıt da aynı kart


def test_ag_o3_kayit_kur_adi_nfc_yapar_ad_duzelt_dokunmaz():
    nfd = unicodedata.normalize("NFD", "KURUM_AŞ  A.Ş.")
    assert M.kayit_kur(nfd)["ad"] == "KURUM_AŞ A.Ş." == unicodedata.normalize("NFC", "KURUM_AŞ A.Ş.")
    assert M.ad_duzelt(nfd) == " ".join(nfd.split())                # NFD kayıt tutarlilik_kontrol'de bozuk sayılmaz
    M.tutarlilik_kontrol(dict(kart(), ad=M.ad_duzelt(nfd)))


@pytest.mark.parametrize("girdi, beklenen", [
    ("i\u0307stanbul", "İstanbul"), ("istanbul", "İstanbul"),
    (unicodedata.normalize("NFD", "şahin çağrı"), "Şahin Çağrı"),
])
def test_ag_o3_buyuk_harfle_baslat_nfc_girdiyle_calisir(girdi, beklenen):
    sonuc = M.buyuk_harfle_baslat(girdi)
    assert sonuc == beklenen and len(sonuc) == len(beklenen)


def test_onceden_birlesik_i_ustnokta_tek_i_olur():
    """Küçük (2026-11-23): "İ" + U+0307 (önceden bileşik İ üstüne ayrı nokta) tek "İ"ye iner."""
    girdi = "İ\u0307stanbul İnşaat"
    assert M.buyuk_harfle_baslat(girdi) == "İstanbul İnşaat"
    assert M.kati_anahtar(girdi) == M.kati_anahtar("İstanbul İnşaat") == "istanbul inşaat"


def test_kati_anahtar_kucuk_i_ayrik_nokta_tek_harfe_iner():
    """AGM-19 (kullanıcı onayı 2026-11-23): ayrık 'i' noktası karşılaştırmada da tek harfe indirilir
    (buyuk_harfle_baslat ile simetri)."""
    nokta = chr(0x307)
    assert M.kati_anahtar("i" + nokta + "stanbul") == M.kati_anahtar("istanbul")
    assert M.kati_anahtar("İ" + nokta + "STANBUL") == M.kati_anahtar("istanbul")
