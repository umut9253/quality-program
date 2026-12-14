# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""app/itp/duzenleme.py (Plan 5d-2): tablet ITP / KP düzenlemesinin Qt'siz çekirdeği — form
ayrıştırma, soru soyutlaması, durumsuz soru döngüsü; masaüstüyle eşdeğerlik."""
import copy
import inspect
import json

import pytest

from app.itp import duzenleme as DZ
from app.itp import goruntu, kaplama as KAPL, kayit as R, olustur as OL, sartname as S
from app.itp import sayisal as SY, uygula as UY, yer_tutucu as YT
from app.itp.hesap import pm as boru_pm
from app.itp.uygula import UygulamaHatasi
from app.sayi_yazim import sayi_yaz

FIRMA = "ÖRNEK FİRMA"
KARTLAR = {7: {"ad": "ÖRNEK MÜHENDİSLİK LTD.", "durum": "aktif"},
           8: {"ad": "Pasif Müşteri", "durum": "pasif"}}


def kalem(**kw):
    k = {"no": "1", "psl": "PSL 2", "grade": "X65M", "D": "406,4", "t": "8,7", "boy_m": "12",
         "miktar_m": "650", "amac": "doğalgaz", "dis_kaplama": "çıplak", "ic_kaplama": "çıplak",
         "kaplama_sinifi": None, "kaplama_kalinligi": ""}
    k.update(kw)
    return k


def form(**kw):
    f = {"sablon": "kp_ciplak",
         "baslik": {"dokuman_no": "KP-1", "rev": "0", "idc": "B", "tarih": "01.12.2026",
                    "proje": "P", "siparis_no": "S", "hazirlayan": "H", "inceleyen": "I",
                    "onaylayan": "O"},
         "musteri_id": 7, "belge_adi": "ÖRNEK MÜHENDİSLİK LTD.", "kalemler": [kalem()],
         "onek_duzelt": False, "sartnameler": [], "kararlari_temizle": False, "siparis_ozel": []}
    f.update(kw)
    return f


def ortam(sartnameler=None):
    return DZ.Ortam(firma=FIRMA, sartnameler=sartnameler or {}, musteriler=KARTLAR)


def oku(f, sartnameler=None):
    return DZ.form_oku(f, KARTLAR, sartnameler or {})


def _madde(id_, kontrol, kabul, etki="ek", en=None):
    satir = {a: {"tr": "", "en": ""} for a in S.SATIR_ALANLARI}
    satir["karakteristik"] = {"tr": "Kar", "en": "Char"}
    satir["kabul"] = {"tr": kabul, "en": kabul if en is None else en}
    return {"id": id_, "kontrol": kontrol, "grup": "", "kaynak": "Md. 5.2", "tur": "ek_satir",
            "satir": satir, "yeni_bolum": None, "etki": etki}


def _sayisal(id_, eksi, kaynak="Md. 5.2"):
    return {"id": id_, "kontrol": "et_kalinligi", "grup": "", "kaynak": kaynak, "tur": "sayisal",
            "kriter": "et", "birim": "mm", "eksi": eksi}


def _sartname(maddeler, ad="Test Şartnamesi", rev="1", rev_sira=0, musteri_id=7):
    # 2026-12-07 (V-5d2-23): formun müşterisi (7) — siparişte yalnız onun şartnameleri seçilir
    v = dict(S.kayit_kur("KURUM", ad, "genel", musteri_id=musteri_id), rev=rev, rev_sira=rev_sira,
             durum=S.YURURLUKTE, maddeler=list(maddeler))
    S.tutarlilik_kontrol(v)
    return v


def _iki_cakisan():
    return {1: _sartname([_madde("m1", "et_kalinligi", "A", etki="yerine")]),
            2: _sartname([_madde("m1", "et_kalinligi", "B", etki="yerine")], ad="İkinci")}


IKI_SECIM = [{"id": 1, "gruplar": []}, {"id": 2, "gruplar": []}]


def soru_al(g, o, **kw):
    with pytest.raises(DZ.SoruGerekli) as e:
        DZ.hazirla(g, o, **kw)
    return e.value


def cevap(soru, secim=None, serbest=None):
    c = {"anahtar": list(soru.soru.anahtar), "secim": secim}
    if serbest is not None:
        c["serbest"] = serbest
    return json.loads(json.dumps(c))         # istemciden gelen gibi (liste, JSON türleri)


# ── kalem_oku: masaüstü kalemleri_oku ile aynı kural ve mesaj ───────
def test_kalem_virgul_ve_nokta():
    k = DZ.kalem_oku(1, kalem(D="406,4", t="8,7"))
    assert (k.no, k.D, k.t, k.boy_m, k.miktar_m) == (1, 406.4, 8.7, 12.0, 650.0)


def test_kalem_sayi_kurali_tr_ve_en_ile_json_sayisi():
    """V-5c4-25 / V-KP-1: istek diline göre; JSON sayısı (metin değil) dile bakmaz."""
    from app import dil
    k = DZ.kalem_oku(1, kalem(D="1.219,2", t="8,7", boy_m="1.200", miktar_m="650"))
    assert (k.D, k.t, k.boy_m) == (1219.2, 8.7, 1200.0)
    with pytest.raises(ValueError, match="D sayı değil"):
        DZ.kalem_oku(1, kalem(D="114.3"))
    assert DZ.kalem_oku(1, kalem(D=114.3, t=8.7)).D == 114.3
    with dil.istek_dili("en"):
        k = DZ.kalem_oku(1, kalem(D="1,219.2", t="8.7", boy_m="1,200"))
        assert (k.D, k.t, k.boy_m) == (1219.2, 8.7, 1200.0)
        with pytest.raises(ValueError, match="Row 1: D is not a number"):
            DZ.kalem_oku(1, kalem(D="114,3"))


def test_form_uret_degerleri_istek_dilinde_yazar_ve_gidis_donus():
    from app import dil
    v = DZ.kayit_kur(oku(form(kalemler=[kalem(D="1.219,2", t="8,7")])))
    f_tr = DZ.form_uret(v, KARTLAR)
    assert (f_tr["kalemler"][0]["D"], f_tr["kalemler"][0]["t"]) == ("1219,2", "8,7")
    with dil.istek_dili("en"):
        f_en = DZ.form_uret(v, KARTLAR)
        assert (f_en["kalemler"][0]["D"], f_en["kalemler"][0]["t"]) == ("1219.2", "8.7")
        g = DZ.form_oku({a: f_en[a] for a in DZ.FORM_ALANLARI if a in f_en}, KARTLAR, {})
        assert (g.kalemler[0].D, g.kalemler[0].t) == (1219.2, 8.7)


# ── bağımsız inceleme YÜKSEK-2: sayılar formun yazıldığı dille okunur (istek / kayıtlı dil değil) ──
def test_form_uret_sayi_dili_verilince_o_dilde_yazar_ve_bildirir():
    from app import dil
    v = DZ.kayit_kur(oku(form(kalemler=[kalem(D="1.219,2", t="7,925", miktar_m="12.000")])))
    with dil.istek_dili("en"):                       # kullanıcının kayıtlı dili EN, tablet TR
        f = DZ.form_uret(v, KARTLAR, sayi_dili="tr")
        assert f["sayi_dili"] == "tr"
        assert [f["kalemler"][0][a] for a in ("D", "t", "miktar_m")] == ["1219,2", "7,925", "12000"]
        assert DZ.form_uret(v, KARTLAR)["sayi_dili"] == "en"     # verilmezse istek dili
        g = DZ.form_oku({a: f[a] for a in DZ.FORM_ALANLARI if a in f}, KARTLAR, {})
    k = g.kalemler[0]
    assert (k.D, k.t, k.miktar_m) == (1219.2, 7.925, 12000)


@pytest.mark.parametrize("istek, sayi_dili, t, miktar", [("en", "tr", "7,925", "12.000"),
                                                        ("tr", "en", "7.925", "12,000")])
def test_form_sayi_dili_istek_dilini_ezer(istek, sayi_dili, t, miktar):
    from app import dil
    with dil.istek_dili(istek):
        g = oku(form(sayi_dili=sayi_dili, kalemler=[kalem(D="406", t=t, miktar_m=miktar)]))
    assert (g.kalemler[0].t, g.kalemler[0].miktar_m) == (7.925, 12000)


@pytest.mark.parametrize("deger", ["de", "TR", "", None, 1, ["tr"]])
def test_form_sayi_dili_gecersiz(deger):
    with pytest.raises(DZ.FormHatasi):
        oku(form(sayi_dili=deger))


def test_kendi_degerim_form_sayi_diliyle_okunur():
    from app import dil
    k = _iki_sayisal()
    with dil.istek_dili("en"):
        g = oku(form(sartnameler=IKI_SECIM, sayi_dili="tr"), k)
        e = soru_al(g, ortam(k))
        r = DZ.hazirla(g, ortam(k), cevap=cevap(e, "kendi", {"eksi": "0,05", "birim": "mm"}))
    assert r.siparis_ozel[0]["deger"] == {"eksi": 0.05, "birim": "mm"}


@pytest.mark.parametrize("alan, deger, mesaj", [
    ("D", "", "Satır 2: D boş"),
    ("t", "abc", "Satır 2: t sayı değil ('abc')"),
    ("boy_m", "  ", "Satır 2: boy boş"),
    ("no", "1.5", "Satır 2: kalem no tam sayı olmalı ('1.5')"),
    ("D", "-5", "pozitif"),
    ("psl", "PSL 3", "psl"),
])
def test_kalem_hatalari(alan, deger, mesaj):
    with pytest.raises(ValueError, match=mesaj.replace("(", r"\(").replace(")", r"\)")):
        DZ.kalem_oku(2, kalem(**{alan: deger}))


def test_kalem_bilinmeyen_alan_ve_tur():
    with pytest.raises(DZ.FormHatasi):
        DZ.kalem_oku(1, dict(kalem(), fazla="x"))
    with pytest.raises(DZ.FormHatasi):
        DZ.kalem_oku(1, kalem(D=True))
    with pytest.raises(DZ.FormHatasi):
        DZ.kalem_oku(1, "kalem")


def test_kalem_bos_kaplama_kalinligi_sinif1_degeri():
    k = DZ.kalem_oku(1, kalem(dis_kaplama="3LPE", kaplama_sinifi="B", kaplama_kalinligi=""))
    assert k.kaplama_kalinligi == KAPL.min_kalinlik("B", 1, boru_pm(406.4, 8.7)).deger
    k = DZ.kalem_oku(1, kalem(dis_kaplama="3LPE", kaplama_sinifi="B", kaplama_kalinligi="9,5"))
    assert k.kaplama_kalinligi == 9.5


# ── form_oku: istemciye güvenilmeyen alanlar, müşteri, seçim ────────
@pytest.mark.parametrize("alan", ["durum", "rev_sira", "son_aktarim", "goruntu", "onay"])
def test_form_yasak_alan_400(alan):
    with pytest.raises(DZ.FormHatasi, match=alan):
        oku(form(**{alan: None}))


def test_form_bilinmeyen_alan_ve_baslikta_musteri():
    with pytest.raises(DZ.FormHatasi):
        oku(form(baska=1))
    f = form()
    f["baslik"]["musteri"] = "X"
    with pytest.raises(DZ.FormHatasi):
        oku(f)
    with pytest.raises(DZ.FormHatasi):
        oku(form(sablon="yok"))
    with pytest.raises(DZ.FormHatasi):
        oku(form(onek_duzelt="evet"))


def test_form_kalem_sinirlari():
    with pytest.raises(DZ.FormHatasi):
        oku(form(kalemler=[]))
    # V-5d2-11 (kod partisi I): sabit 100 kalem sınırı kalktı; yalnız istek boyutu sınırı (sunucu 413)
    assert len(oku(form(kalemler=[kalem(no=str(i + 1)) for i in range(101)])).kalemler) == 101


def test_form_belge_adi():
    g = oku(form())
    assert g.baslik.musteri == "ÖRNEK MÜHENDİSLİK LTD." and g.ozel_ad is None
    g = oku(form(belge_adi="KURUM_B / ABC İnşaat"))
    assert g.ozel_ad == g.baslik.musteri == "KURUM_B / ABC İnşaat"
    g = oku(form(belge_adi=""))                     # boş: kartın adı
    assert g.baslik.musteri == "ÖRNEK MÜHENDİSLİK LTD." and g.ozel_ad is None


def test_form_baska_musterinin_ya_da_musterisiz_sartnamesi_form_hatasi():
    """2026-12-07 (V-5d2-23): form_oku siparişin müşterisine (7) ait olmayan seçimi reddeder."""
    m = [_madde("m1", "et_kalinligi", "A")]
    k = {1: _sartname(m, ad="Kendi"), 2: _sartname(m, ad="Başka", musteri_id=8),
         3: _sartname(m, ad="Bağsız", musteri_id=None)}
    assert oku(form(sartnameler=[{"id": 1, "gruplar": []}]), k)
    for sid, ad in ((2, "Başka"), (3, "Bağsız")):
        with pytest.raises(DZ.FormHatasi, match=f"KURUM / {ad} Rev.1"):
            oku(form(sartnameler=[{"id": 1, "gruplar": []}, {"id": sid, "gruplar": []}]), k)


def test_form_musteri_yok_ya_da_bozuk():
    with pytest.raises(R.KayitHatasi):
        oku(form(musteri_id=99))
    with pytest.raises(DZ.FormHatasi):
        oku(form(musteri_id="7"))


def test_form_kararlari_temizle_ve_secim():
    karar = {"kontrol": "et_kalinligi", "sutun": "kabul", "metin": {"tr": "B", "en": ""},
             "kaynak": "siparis", "madde": None}
    g = oku(form(siparis_ozel=[karar]))
    assert g.siparis_ozel == (karar,)
    g = oku(form(siparis_ozel=[karar], kararlari_temizle=True))
    assert g.siparis_ozel == ()
    with pytest.raises(R.KayitHatasi):
        oku(form(siparis_ozel=[{"bozuk": 1}]))
    m = [_madde("m1", "et_kalinligi", "x")]
    aile = {1: _sartname(m), 2: _sartname(m, rev="2", rev_sira=1)}
    with pytest.raises(UygulamaHatasi):
        oku(form(sartnameler=IKI_SECIM), aile)


def test_form_kayit_gidis_donus():
    f = form(kalemler=[kalem(), kalem(no="2", dis_kaplama="3LPE", kaplama_sinifi="A",
                                      kaplama_kalinligi="4,2")])
    g = oku(f)
    v = DZ.kayit_kur(g)
    R.tutarlilik_kontrol(v)
    R.musteri_kontrol(v, KARTLAR)
    geri = DZ.form_uret(v, KARTLAR)
    assert geri["ad_tazelendi"] is False
    assert oku({a: geri[a] for a in DZ.FORM_ALANLARI if a in geri}) == g
    assert geri["kalinlik_oto"][1] == sayi_yaz(
        KAPL.min_kalinlik("A", 1, boru_pm(406.4, 8.7)).deger)


def test_form_uret_kilitli_reddedilir_ve_ad_tazelenir():
    v = DZ.kayit_kur(oku(form()))
    kartlar = {7: {"ad": "YENİ AD", "durum": "aktif"}}
    f = DZ.form_uret(v, kartlar)
    assert f["belge_adi"] == "YENİ AD" and f["ad_tazelendi"] is True
    with pytest.raises(R.KayitHatasi):
        DZ.form_uret(dict(v, durum=R.ONAYLI, goruntu="x", onay={"tarih": "1"}), KARTLAR)


def test_eski_kalinlik_sinifi_mm_ye_cevrilir():
    v = DZ.kayit_kur(oku(form(kalemler=[kalem(dis_kaplama="3LPE", kaplama_sinifi="B",
                                              kaplama_kalinligi="5")])))
    v["kalemler"][0].update(kaplama_kalinligi=None, kalinlik_sinifi=2)
    f = DZ.form_uret(v, KARTLAR)
    assert f["kalemler"][0]["kaplama_kalinligi"] == sayi_yaz(
        KAPL.min_kalinlik("B", 2, boru_pm(406.4, 8.7)).deger)
    assert "kalinlik_sinifi" not in f["kalemler"][0]


def test_taslak_guncelle_hedefli_duzeltme_serbest():
    """Kod partisi I (V-ON-13): tablette hücre düzeltilir; eski alt küme kuralı (V-5d2-18) kalktı."""
    hedefli = {"kontrol": "et_kalinligi", "sutun": "kabul", "metin": {"tr": "X", "en": ""},
               "kaynak": "siparis", "madde": None, "satir": "Et kalınlığı", "sira": 0}
    eski = dict(DZ.kayit_kur(oku(form())), siparis_ozel=[hedefli])
    ayni = DZ.taslak_guncelle(eski, oku(form(siparis_ozel=[hedefli])))
    assert ayni["siparis_ozel"] == [hedefli]
    assert DZ.taslak_guncelle(eski, oku(form()))["siparis_ozel"] == []      # silmek serbest
    degisen = dict(hedefli, metin={"tr": "Y", "en": ""})
    assert DZ.taslak_guncelle(eski, oku(form(siparis_ozel=[degisen])))["siparis_ozel"] == [degisen]
    assert DZ.kayit_kur(oku(form(siparis_ozel=[hedefli])))["siparis_ozel"] == [hedefli]


def test_taslak_guncelle_kilitli_reddedilir():
    eski = dict(DZ.kayit_kur(oku(form())), durum=R.ONAYLI)
    with pytest.raises(R.KayitHatasi):
        DZ.taslak_guncelle(eski, oku(form()))


# ── soru döngüsü ────────────────────────────────────────────────────
def test_sorusuz_dokuman():
    s = DZ.hazirla(oku(form()), ortam())
    assert s.dokuman.baslik.dokuman_no == "KP-1" and s.siparis_ozel == () and not s.onek_duzelt


def test_cakisma_sorusu_ve_cevabi():
    k = _iki_cakisan()
    g = oku(form(sartnameler=IKI_SECIM), k)
    e = soru_al(g, ortam(k))
    s = e.soru
    assert s.tur == "cakisma" and [i for i, __ in s.secenekler] == ["a0", "a1", "kendi"]
    assert s.serbest["tur"] == "metin" and e.siparis_ozel == ()
    json.dumps(s.json())
    sonuc = DZ.hazirla(g, ortam(k), cevap=cevap(e, "a1"))
    assert list(sonuc.siparis_ozel) == [{"kontrol": "et_kalinligi", "sutun": "kabul",
                                         "metin": {"tr": "B", "en": ""}, "kaynak": "siparis",
                                         "madde": None}]
    assert g.siparis_ozel == ()                       # girdi değişmez
    kendi = DZ.hazirla(g, ortam(k), cevap=cevap(e, "kendi", "  Benim  "))
    assert kendi.siparis_ozel[0]["metin"]["tr"] == "Benim"


@pytest.mark.parametrize("secim, serbest", [("a9", None), ("kendi", "   "), ("kendi", 5),
                                             (None, None), ("anlasma", None)])
def test_cakisma_gecersiz_cevap(secim, serbest):
    k = _iki_cakisan()
    g = oku(form(sartnameler=IKI_SECIM), k)
    e = soru_al(g, ortam(k))
    with pytest.raises(DZ.CevapHatasi):
        DZ.hazirla(g, ortam(k), cevap=cevap(e, secim, serbest))


def test_eski_soruya_cevap_409():
    k = _iki_cakisan()
    g = oku(form(sartnameler=IKI_SECIM), k)
    e = soru_al(g, ortam(k))
    c = cevap(e, "a0")
    c["anahtar"][-1] = "baska"
    with pytest.raises(DZ.SoruDegisti):
        DZ.hazirla(g, ortam(k), cevap=c)
    with pytest.raises(DZ.SoruDegisti):              # soru kalmadı ama cevap geldi
        DZ.hazirla(oku(form()), ortam(), cevap=cevap(e, "a0"))
    with pytest.raises(DZ.CevapHatasi):
        DZ.hazirla(g, ortam(k), cevap={"anahtar": "x"})


def test_ayni_anahtar_yeniden_gelirse_program_hatasi():
    k = _iki_cakisan()
    g = oku(form(sartnameler=IKI_SECIM), k)
    e = soru_al(g, ortam(k))
    with pytest.raises(UygulamaHatasi, match="yeniden"):
        DZ.hazirla(g, ortam(k), sorulan=[list(e.soru.anahtar)])


def test_ceviri_sorusu_belge_dili():
    k = {1: _sartname([_madde("m1", "et_kalinligi", "Yalnız TR", en="")])}
    g = oku(form(sablon="itp_en", sartnameler=[{"id": 1, "gruplar": []}]), k)
    e = soru_al(g, ortam(k))
    assert e.soru.tur == "ceviri" and e.soru.belge_dili == "en"
    assert e.soru.serbest["varsayilan"] == "Yalnız TR" and e.soru.secenekler == ()
    s = DZ.hazirla(g, ortam(k), cevap=cevap(e, None, "Only EN"))
    assert s.siparis_ozel[0]["madde"] == [1, "m1"]
    assert s.siparis_ozel[0]["metin"] == {"en": "Only EN", "tr": ""}


def _mandrel_formu():
    return oku(form(kalemler=[kalem(D="114,3", t="8")]))


def test_mandrel_sorusu_ve_cevaplari():
    g = _mandrel_formu()
    e = soru_al(g, ortam())
    s = e.soru
    assert s.tur == "mandrel" and [i for i, __ in s.secenekler] == ["anlasma", "hesap", "deger"]
    assert s.serbest == dict(s.serbest, tur="tam_sayi", en_cok=313)
    for secim, serbest, beklenen in (("anlasma", None, ("anlasma", None)),
                                     ("hesap", None, ("hesap", None)),
                                     ("deger", 100, ("deger", 100)),
                                     ("deger", 313, ("deger", 313))):
        r = DZ.hazirla(g, ortam(), cevap=cevap(e, secim, serbest))
        o = r.siparis_ozel[0]
        assert (o["karar"], o["deger"]) == beklenen and o["kalem"]["D"] == 114.3


@pytest.mark.parametrize("serbest", [0, 314, 1.5, True, "100", None])
def test_mandrel_gecersiz_deger(serbest):
    g = _mandrel_formu()
    e = soru_al(g, ortam())
    with pytest.raises(DZ.CevapHatasi):
        DZ.hazirla(g, ortam(), cevap=cevap(e, "deger", serbest))


def test_numara_oneki_sorusu(monkeypatch):
    gercek = DZ.olustur

    def sahte(*a, onek_duzelt=False, **k):
        if not onek_duzelt:
            raise OL.NumaraOnekiHatasi(["bölüm 4 satır '1.1'"])
        return gercek(*a, onek_duzelt=onek_duzelt, **k)
    monkeypatch.setattr(DZ, "olustur", sahte)
    g = oku(form())
    e = soru_al(g, ortam())
    assert e.soru.tur == "numara_oneki" and [i for i, __ in e.soru.secenekler] == ["evet"]
    assert "bölüm 4" in e.soru.metin
    s = DZ.hazirla(g, ortam(), cevap=cevap(e, "evet"))
    assert s.onek_duzelt is True


def _iki_sayisal():
    return {1: _sartname([_sayisal("a", 0.1)]),
            2: _sartname([_sayisal("b", 0.04, "Md. 3")], ad="İkinci")}


def test_sayisal_cakisma_sorusu():
    k = _iki_sayisal()
    g = oku(form(sartnameler=IKI_SECIM), k)
    e = soru_al(g, ortam(k))
    s = e.soru
    assert s.tur == "sayisal_cakisma" and s.varsayilan == "a1"
    assert s.serbest["alanlar"] == ["eksi", "arti"] and "mm" in s.serbest["birimler"]
    r = DZ.hazirla(g, ortam(k), cevap=cevap(e, "a1"))
    assert r.siparis_ozel[0]["deger"] == {"madde": [2, "b"]}
    r = DZ.hazirla(g, ortam(k), cevap=cevap(e, "kendi", {"eksi": "0,05", "birim": "mm"}))
    assert r.siparis_ozel[0]["deger"] == {"eksi": 0.05, "birim": "mm"}


@pytest.mark.parametrize("serbest", [{"eksi": "1.5", "birim": "mm"}, {"ust": "1", "birim": "mm"},
                                     {"eksi": "0,05", "birim": "parsek"}, "0,05",
                                     {"eksi": 5, "birim": "mm"}])
def test_sayisal_gecersiz_kendi_deger(serbest):
    k = _iki_sayisal()
    g = oku(form(sartnameler=IKI_SECIM), k)
    e = soru_al(g, ortam(k))
    with pytest.raises(DZ.CevapHatasi):
        DZ.hazirla(g, ortam(k), cevap=cevap(e, "kendi", serbest))


def test_iki_soru_art_arda_siparis_ozel_tur_boyunca_tasinir():
    k = _iki_cakisan()
    g = oku(form(kalemler=[kalem(D="114,3", t="8")], sartnameler=IKI_SECIM), k)
    e1 = soru_al(g, ortam(k))
    assert e1.soru.tur == "mandrel"
    e2 = soru_al(g, ortam(k), cevap=cevap(e1, "anlasma"))
    assert e2.soru.tur == "cakisma" and len(e2.siparis_ozel) == 1   # mandrel cevabı yanıtta
    g2 = oku(form(kalemler=[kalem(D="114,3", t="8")], sartnameler=IKI_SECIM,
                  siparis_ozel=list(e2.siparis_ozel)), k)
    s = DZ.hazirla(g2, ortam(k), cevap=cevap(e2, "a0"), sorulan=[list(e1.soru.anahtar)])
    assert [o["sutun"] for o in s.siparis_ozel] == ["mandrel", "kabul"]


def test_uyarilar_kalinlik_ve_pasif_musteri():
    g = oku(form(musteri_id=8, belge_adi="", kalemler=[kalem(
        dis_kaplama="3LPE", kaplama_sinifi="B", kaplama_kalinligi="0,5")], sablon="kp_kaplama"))
    s = DZ.hazirla(g, ortam())
    assert len(s.uyarilar) == 2 and any("pasif" in u for u in s.uyarilar)


def test_isleyici_kayit_defteri_motorun_butun_sorulari():
    """Motorun yükseltebildiği her *Sorusu / NumaraOnekiHatasi sınıfının işleyicisi olmalı (§2.2):
    yeni soru türü işleyicisiz gelirse bu test kırmızı olur; tablet 500 görmez."""
    sorular = {obj for mod in (UY, YT, SY, OL) for ad, obj in vars(mod).items()
               if inspect.isclass(obj) and issubclass(obj, Exception)
               and (ad.endswith("Sorusu") or obj is OL.NumaraOnekiHatasi)}
    assert sorular and sorular <= set(DZ.ISLEYICILER)


def test_isleyicisi_olmayan_soru_anlasilir_hata(monkeypatch):
    class YeniSoru(Exception):
        pass

    def sahte(*a, **k):
        raise YeniSoru("yeni")
    monkeypatch.setattr(DZ, "olustur", sahte)
    monkeypatch.setattr(DZ, "SORU_SINIFLARI", DZ.SORU_SINIFLARI + (YeniSoru,))
    with pytest.raises(DZ.SoruDesteklenmiyor):
        DZ.hazirla(oku(form()), ortam())


# ── masaüstüyle eşdeğerlik (aynı başlangıç + aynı cevaplar → aynı kayıt ve belge) ──
@pytest.fixture(scope="module")
def qapp():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _sayfa(kayitlar):
    from app.firma import Firma
    from app.itp_page import ITPPage
    p = ITPPage(mesaj=lambda *a: True, firma=lambda: Firma(FIRMA),
                sartname_kayitlari=lambda: kayitlar)
    p.ornek_yukle("kurum_as")
    p.cmb_sablon.setCurrentIndex(p.cmb_sablon.findData("kp_ciplak"))
    return p


def _form_sayfadan(p, secim, sablon="kp_ciplak"):
    sablon_, baslik, kalemler, onek = p.girdi_verisi()
    b = {a: getattr(baslik, a) for a in DZ.BASLIK_ALANLARI}
    kl = [{"no": str(k.no), "psl": k.psl, "grade": k.grade, "D": sayi_yaz(k.D),
           "t": sayi_yaz(k.t), "boy_m": sayi_yaz(k.boy_m),
           "miktar_m": sayi_yaz(k.miktar_m), "amac": k.amac, "dis_kaplama": k.dis_kaplama,
           "ic_kaplama": k.ic_kaplama, "kaplama_sinifi": k.kaplama_sinifi,
           "kaplama_kalinligi": "" if k.kaplama_kalinligi is None
           else sayi_yaz(k.kaplama_kalinligi)} for k in kalemler]
    return form(sablon=sablon, baslik=b, kalemler=kl, sartnameler=secim,
                belge_adi=baslik.musteri)


def _cevapla_hepsi(g, o, cevaplar):
    """Çekirdek döngüsünü istemci gibi sürer: soru → cevap; dönen siparis_ozel forma yazılır."""
    sorulan, cevap_ = [], None
    f = dict(g)
    while True:
        try:
            return DZ.hazirla(oku(f, o.sartnameler), o, cevap=cevap_, sorulan=sorulan)
        except DZ.SoruGerekli as e:
            if cevap_ is not None:
                sorulan.append(cevap_["anahtar"])
            f = dict(f, siparis_ozel=list(e.siparis_ozel), onek_duzelt=e.onek_duzelt)
            cevap_ = cevap(e, *cevaplar.pop(0))


def test_esdeger_cakisma_ve_mandrel(qapp):
    from app.itp_page import C_D, C_T
    k = _iki_cakisan()
    p = _sayfa(k)
    p.table.item(0, C_D).setText("114,3")
    p.table.item(0, C_T).setText("8")
    p._sartname_sec = lambda satirlar, mevcut: (IKI_SECIM, False)
    p.sartname_sec()
    p._mandrel_sor = lambda s: ("deger", 200)
    p._cakisma_sor = lambda s: "B"
    d_masa = p.olustur()
    o = DZ.Ortam(firma=FIRMA, sartnameler=k,
                 musteriler={7: {"ad": p.baslik_oku().musteri, "durum": "aktif"}})
    s = _cevapla_hepsi(_form_sayfadan(p, IKI_SECIM), o, [("deger", 200), ("a1", None)])
    assert list(s.siparis_ozel) == p.siparis_ozel
    assert goruntu.yaz(s.dokuman) == goruntu.yaz(d_masa)


def test_esdeger_ceviri_itp_en(qapp):
    k = {1: _sartname([_madde("m1", "et_kalinligi", "Yalnız TR", en="")])}
    p = _sayfa(k)
    p.cmb_sablon.setCurrentIndex(p.cmb_sablon.findData("itp_en"))
    p._sartname_sec = lambda satirlar, mevcut: ([{"id": 1, "gruplar": []}], False)
    p.sartname_sec()
    p._ceviri_sor = lambda s: "Only EN"
    d_masa = p.olustur()
    o = DZ.Ortam(firma=FIRMA, sartnameler=k,
                 musteriler={7: {"ad": p.baslik_oku().musteri, "durum": "aktif"}})
    s = _cevapla_hepsi(_form_sayfadan(p, [{"id": 1, "gruplar": []}], "itp_en"), o,
                       [(None, "Only EN")])
    assert list(s.siparis_ozel) == p.siparis_ozel
    assert goruntu.yaz(s.dokuman) == goruntu.yaz(d_masa)


@pytest.mark.parametrize("masa, tablet", [(1, ("a1", None)),
                                           ({"eksi": 0.05, "birim": "mm"},
                                            ("kendi", {"eksi": "0,05", "birim": "mm"}))])
def test_esdeger_sayisal_cakisma(qapp, masa, tablet):
    """Doğrulama DÜŞÜK-8: sayısal çakışma (aday seçimi / kendi değer) iki yolda aynı kayıt + belge."""
    k = _iki_sayisal()
    p = _sayfa(k)
    p._sartname_sec = lambda satirlar, mevcut: (IKI_SECIM, False)
    p.sartname_sec()
    sorulan = []
    p._sayisal_sor = lambda s: sorulan.append(s) or masa
    d_masa = p.olustur()
    assert sorulan and d_masa is not None
    o = DZ.Ortam(firma=FIRMA, sartnameler=k,
                 musteriler={7: {"ad": p.baslik_oku().musteri, "durum": "aktif"}})
    s = _cevapla_hepsi(_form_sayfadan(p, IKI_SECIM), o, [tablet])
    assert list(s.siparis_ozel) == p.siparis_ozel
    assert goruntu.yaz(s.dokuman) == goruntu.yaz(d_masa)


def test_esdeger_numara_oneki(qapp, monkeypatch):
    """Doğrulama DÜŞÜK-8: numara öneki onayı iki yolda aynı belge, onek_duzelt kayda geçer."""
    from app import itp_page
    gercek = OL.olustur

    def sahte(*a, onek_duzelt=False, **kw):
        if not onek_duzelt:
            raise OL.NumaraOnekiHatasi(["bölüm 4 satır '1.1'"])
        return gercek(*a, onek_duzelt=onek_duzelt, **kw)
    monkeypatch.setattr(itp_page, "olustur", sahte)
    monkeypatch.setattr(DZ, "olustur", sahte)
    p = _sayfa({})
    d_masa = p.olustur()
    assert d_masa is not None and p.onek_duzelt is True
    o = DZ.Ortam(firma=FIRMA, sartnameler={},
                 musteriler={7: {"ad": p.baslik_oku().musteri, "durum": "aktif"}})
    s = _cevapla_hepsi(_form_sayfadan(p, []), o, [("evet", None)])
    assert s.onek_duzelt is True and list(s.siparis_ozel) == p.siparis_ozel
    assert goruntu.yaz(s.dokuman) == goruntu.yaz(d_masa)


def test_sartname_cevabi_yaz_girdiyi_degistirmez():
    oz = [{"kontrol": "et_kalinligi", "sutun": "kabul", "metin": {"tr": "", "en": "x"},
           "kaynak": "siparis", "madde": [1, "m1"]}]
    once = copy.deepcopy(oz)
    soru = UY.CeviriSorusu("et_kalinligi", "kabul", 1, "m1", "Ş.4", "x")
    yeni = DZ.sartname_cevabi_yaz(oz, soru, "y", "tr")
    assert oz == once and yeni[0]["metin"] == {"tr": "y", "en": "x"}


def test_form_uret_durum_alani_eksik_kayit_bozuk_hatasi_ve_iz(capsys):
    """Adım 0 c (5d-2 yeniden doğrulama): durum alanı eksik kayıt 500 değil anlamlı KayitHatasi;
    yakalanan programlama hatası iz bırakır (stderr). Kilitli kayıt yine KilitliHatasi (409)."""
    v = DZ.kayit_kur(oku(form()))
    del v["durum"]
    with pytest.raises(R.KayitHatasi, match="bozuk") as h:
        DZ.form_uret(v, KARTLAR)
    assert not isinstance(h.value, DZ.KilitliHatasi)
    assert "KeyError" in capsys.readouterr().err
    with pytest.raises(DZ.KilitliHatasi):
        DZ.form_uret(dict(DZ.kayit_kur(oku(form())), durum=R.ONAYLI), KARTLAR)


# ── Plan 5d-3: onay, yeni rev, kopya, silme çekirdek akışları ──
def _taslak(sn=None, **kw):
    return DZ.kayit_kur(oku(form(**kw), sn))


def _aktarilmis(v, sartnameler=None):
    return R.aktarim_kaydi(v, R.dokuman_uret(v, FIRMA, sartnameler or {}, KARTLAR))


def _kilitli(v):
    return R.onayla(v, "01.12.2026", "", "ali", FIRMA, {}, KARTLAR)


def test_onay_hazirla_aktarilmamis_taslak_onaylanir():
    v = _taslak()
    o = DZ.onay_hazirla(v, 5, 0, " 02.12.2026 ", "yazı 1", "ali", ortam())
    assert o["durum"] == R.ONAYLI and o["goruntu"]
    assert o["onay"] == {"tarih": "02.12.2026", "not": "yazı 1", "kaydeden": "ali"}
    assert v["durum"] == R.TASLAK                                  # girdi değişmez


def test_onay_hazirla_aktarim_farki_sorusu_ve_cevap():
    v = _aktarilmis(_taslak())
    v = dict(v, baslik=dict(v["baslik"], proje="Değişti"))
    with pytest.raises(DZ.SoruGerekli) as e:
        DZ.onay_hazirla(v, 5, 3, "02.12.2026", "", "ali", ortam())
    s = e.value.soru
    assert (s.tur, s.anahtar, s.metin, s.varsayilan) == (
        "aktarim_farki", ("aktarim_farki", "5", "3"), R.AKTARIM_FARKI, "evet")
    assert [i for i, __ in s.secenekler] == ["evet"]
    o = DZ.onay_hazirla(v, 5, 3, "02.12.2026", "", "ali", ortam(),
                        cevap={"anahtar": list(s.anahtar), "secim": "evet"})
    assert o["durum"] == R.ONAYLI and o["goruntu"] == v["son_aktarim"]   # kilitlenen = son aktarım


@pytest.mark.parametrize("cevap, hata", [
    ({"anahtar": ["aktarim_farki", "5", "2"], "secim": "evet"}, DZ.SoruDegisti),   # eski sürüm
    ({"anahtar": ["aktarim_farki", "6", "3"], "secim": "evet"}, DZ.SoruDegisti),   # başka kayıt
    ({"anahtar": ["aktarim_farki", "5", "3"], "secim": "hayir"}, DZ.CevapHatasi),
    ({"anahtar": ["aktarim_farki", "5", "3"], "secim": "evet", "serbest": "x"}, DZ.CevapHatasi),
    ({"anahtar": "aktarim_farki", "secim": "evet"}, DZ.CevapHatasi),
    ("evet", DZ.CevapHatasi)])
def test_onay_hazirla_gecersiz_ya_da_eski_cevap(cevap, hata):
    v = _aktarilmis(_taslak())
    v = dict(v, baslik=dict(v["baslik"], proje="Değişti"))
    with pytest.raises(hata):
        DZ.onay_hazirla(v, 5, 3, "02.12.2026", "", "ali", ortam(), cevap=cevap)


def test_onay_hazirla_fark_yoksa_soru_yok():
    v = _aktarilmis(_taslak())
    o = DZ.onay_hazirla(v, 5, 0, "02.12.2026", "", "ali", ortam())
    assert o["goruntu"] == v["son_aktarim"]
    o = DZ.onay_hazirla(v, 5, 0, "02.12.2026", "", "ali", ortam(),
                        cevap={"anahtar": ["aktarim_farki", "5", "0"], "secim": "evet"})
    assert o["durum"] == R.ONAYLI


@pytest.mark.parametrize("tarih, not_, hata", [
    (5, "", DZ.FormHatasi), (None, "", DZ.FormHatasi), ("2026-12-02", "", R.KayitHatasi),
    ("02.12.2026", 3, DZ.FormHatasi)])
def test_onay_hazirla_girdi_hatalari(tarih, not_, hata):
    with pytest.raises(hata):
        DZ.onay_hazirla(_taslak(), 5, 0, tarih, not_, "ali", ortam())


def test_onay_hazirla_not_yoksa_bos():
    assert DZ.onay_hazirla(_taslak(), 5, 0, "02.12.2026", None, "ali", ortam())["onay"]["not"] == ""


def test_onay_hazirla_on_denetimler():
    with pytest.raises(DZ.KilitliHatasi):
        DZ.onay_hazirla(_kilitli(_taslak()), 5, 1, "02.12.2026", "", "ali", ortam())
    v = dict(_taslak(), musteri_id=8, baslik=dict(_taslak()["baslik"], musteri="Pasif Müşteri"))
    with pytest.raises(DZ.OnDenetimHatasi, match="pasif"):
        DZ.onay_hazirla(v, 5, 0, "02.12.2026", "", "ali", ortam())
    sn = _iki_cakisan()                                            # cevapsız çakışma sorusu
    with pytest.raises(DZ.OnDenetimHatasi, match="Cevaplanmamış"):
        DZ.onay_hazirla(_taslak(sn, sartnameler=IKI_SECIM), 5, 0, "02.12.2026", "", "ali",
                        ortam(sn))


def test_yeni_rev_hazirla_sayisal_rev():
    v = _taslak()
    eski, yeni = DZ.yeni_rev_hazirla([v], v, None, ortam())
    assert eski["durum"] == R.REVIZE and (yeni["rev"], yeni["rev_sira"]) == ("1", 1)
    assert DZ.yeni_rev_hazirla([v], v, "  ", ortam())[1]["rev"] == "1"
    with pytest.raises(DZ.FormHatasi) as e:                        # sayısal rev elle verilmez
        DZ.yeni_rev_hazirla([v], v, "7", ortam())
    assert not isinstance(e.value, DZ.RevGerekli)


def test_yeni_rev_hazirla_sayisal_olmayan_rev_istenir():
    v = _taslak(baslik=dict(form()["baslik"], rev="A"))
    for rev in (None, "", "  "):
        with pytest.raises(DZ.RevGerekli):
            DZ.yeni_rev_hazirla([v], v, rev, ortam())
    assert DZ.yeni_rev_hazirla([v], v, " B ", ortam())[1]["rev"] == "B"
    with pytest.raises(DZ.FormHatasi):
        DZ.yeni_rev_hazirla([v], v, 2, ortam())


def test_yeni_rev_hazirla_kurallar_ve_on_denetimler():
    v = _taslak()
    eski, yeni = DZ.yeni_rev_hazirla([v], v, None, ortam())
    with pytest.raises(R.KayitHatasi, match="en son"):             # en son revizyon değil
        DZ.yeni_rev_hazirla([eski, yeni], eski, None, ortam())
    p = dict(v, musteri_id=8, baslik=dict(v["baslik"], musteri="Pasif Müşteri"))
    with pytest.raises(DZ.OnDenetimHatasi, match="pasif"):
        DZ.yeni_rev_hazirla([p], p, None, ortam())
    sn = _iki_cakisan()
    c = _taslak(sn, sartnameler=IKI_SECIM)
    with pytest.raises(DZ.OnDenetimHatasi, match="Cevaplanmamış"):
        DZ.yeni_rev_hazirla([c], c, None, ortam(sn))
    k = _kilitli(v)                                                # kilitli kaynak: görüntü üretilmez
    assert DZ.yeni_rev_hazirla([k], k, None, ortam())[0] is None


def test_kopya_hazirla():
    v = _kilitli(_taslak())
    y = DZ.kopya_hazirla([v], v, " KP-2 ", ortam())
    assert (y["no"], y["rev"], y["durum"], y["goruntu"]) == ("KP-2", "0", R.TASLAK, None)
    assert v["no"] == "KP-1"
    with pytest.raises(R.KayitHatasi):
        DZ.kopya_hazirla([v], v, "kp-1", ortam())
    with pytest.raises(R.KayitHatasi):
        DZ.kopya_hazirla([v], v, "  ", ortam())
    with pytest.raises(DZ.FormHatasi):
        DZ.kopya_hazirla([v], v, None, ortam())
    p = dict(v, musteri_id=8)
    with pytest.raises(DZ.OnDenetimHatasi):
        DZ.kopya_hazirla([p], p, "KP-3", ortam())


def test_sil_gerekcesi():
    v = _taslak()
    assert DZ.sil_gerekcesi(v, None) == "" and DZ.sil_gerekcesi(v, "  ") == "  "
    with pytest.raises(DZ.FormHatasi):
        DZ.sil_gerekcesi(v, "neden")                               # taslakta gerekçe istenmez
    with pytest.raises(DZ.FormHatasi):
        DZ.sil_gerekcesi(_kilitli(v), 5)
    assert DZ.sil_gerekcesi(_kilitli(v), "neden") == "neden"


# ── denetim_ayar tablette eklenemez / değiştirilemez / silinemez (inceleme ORTA-2) ──
def _ayar_girdisi(ucuncu="W"):
    from app.itp import denetim_kodu as DK
    return DK.ayar_yaz([], ucuncu, "", False)[0]


def test_denetim_ayar_tablette_eklenemez_degistirilemez_silinemez():
    a = _ayar_girdisi("W")
    with pytest.raises(DZ.FormHatasi):                  # yeni kayıtta olmaz
        DZ.kayit_kur(oku(form(siparis_ozel=[a])))
    eski = dict(DZ.kayit_kur(oku(form())), siparis_ozel=[a])
    assert DZ.taslak_guncelle(eski, oku(form(siparis_ozel=[a])))["siparis_ozel"] == [a]   # aynen geri
    with pytest.raises(DZ.FormHatasi):                  # değiştirme
        DZ.taslak_guncelle(eski, oku(form(siparis_ozel=[_ayar_girdisi("R")])))
    with pytest.raises(DZ.FormHatasi):                  # silme
        DZ.taslak_guncelle(eski, oku(form()))
    bos = DZ.kayit_kur(oku(form()))
    with pytest.raises(DZ.FormHatasi):                  # ekleme
        DZ.taslak_guncelle(bos, oku(form(siparis_ozel=[a])))


def test_birden_cok_denetim_ayar_girdisi_gecersiz():
    a = _ayar_girdisi("W")
    with pytest.raises(R.KayitHatasi):
        R._siparis_ozel_kontrol([a, dict(a, ucuncu="R")])
