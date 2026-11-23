# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""app/itp/karar.py: belge düzeyi kararlar (V-K-1: test basıncı yazımı)."""
import pytest

from app.itp.karar import IKI_ONDALIK_KURUMLAR, basinc_iki_ondalik

KAYITLAR = {1: {"kurum": "KURUM_AŞ"}, 2: {"kurum": "KURUM_B"}, 3: {"kurum": "kurum_aş"},
            4: {"kurum": " KURUM_AS "}}


def sec(*idler):
    return [{"id": i, "gruplar": []} for i in idler]


def test_sabit_liste():
    assert IKI_ONDALIK_KURUMLAR == ("KURUM_AŞ",)


@pytest.mark.parametrize("secim, musteri, beklenen", [
    ([], None, False),
    (None, None, False),
    (sec(1), None, True),
    (sec(3), None, True),            # küçük harf
    (sec(4), None, True),            # KURUM_AS, boşluklu
    (sec(2), None, False),
    (sec(1, 2), None, True),
    (sec(99), None, False),          # silinmiş id yok sayılır
    ([], "KURUM_AŞ", True),
    ([], "KURUM_AS", True),
    ([], " kurum_aş ", True),
    ([], "KURUM_B", False),
    ([], "KURUM_AŞ BORU LTD.", True),   # G2/S1: müşteri adı önek kuralı
    ([], "KURUM_AŞ A.Ş.", True),
    ([], "KURUM_AŞ Boru Hatları ile Petrol Taşıma A.Ş.", True),
    ([], "kurum_as", True),
    ([], "KURUM_AŞ-X", True),
    ([], "KURUM_AŞ" + "LI", False),          # hemen ardından harf
    ([], "KURUM_AŞ" + "2", False),           # hemen ardından rakam
    ([], "X" + "KURUM_AŞ", False),
    ([], "ABC KURUM_AŞ", False),
    (sec(2), "KURUM_AŞ" + "LI", False),
    (sec(2), "KURUM_AŞ", True),
])
def test_basinc_iki_ondalik(secim, musteri, beklenen):
    assert basinc_iki_ondalik(secim, KAYITLAR, musteri) is beklenen


def test_sartname_kurumu_tam_esitlik_kalir():
    # şartname kurumu yolu değişmez: önek kuralı yalnız müşteri adına uygulanır
    kayitlar = {1: {"kurum": "KURUM_AŞ BORU LTD."}, 2: {"kurum": "KURUM_AŞ" + "LI"}}
    assert basinc_iki_ondalik(sec(1), kayitlar) is False
    assert basinc_iki_ondalik(sec(2), kayitlar) is False


def test_kayitlar_none_ve_musterisiz():
    assert basinc_iki_ondalik(sec(1), None) is False
    assert basinc_iki_ondalik(sec(1), {}, "KURUM_B") is False


# ── V-K-2b: mandrel kararları ──
def _ozel(D=114.3, t=6.0, grade="X65M", karar="anlasma", deger=None):
    return {"kontrol": "kilavuzlu_bukme", "sutun": "mandrel", "kaynak": "siparis", "madde": None,
            "kalem": {"D": D, "t": t, "grade": grade}, "karar": karar, "deger": deger}


def test_mandrel_karari_yaz_ve_oku():
    from app.itp.karar import MANDREL_SUTUN, mandrel_kararlari, mandrel_karari_yaz
    assert MANDREL_SUTUN == "mandrel"
    diger = {"kontrol": "et_kalinligi", "sutun": "kabul", "metin": {"tr": "x", "en": ""},
             "kaynak": "siparis", "madde": None}
    oz = mandrel_karari_yaz([diger], 114.3, 6.0, "X65M", "anlasma", None)
    assert oz[0] == diger and oz[1]["karar"] == "anlasma" and oz[1]["deger"] is None
    assert mandrel_kararlari(oz) == {(114.3, 6.0, "X65M"): ("anlasma", None)}   # yalnız mandrel girdileri


def test_mandrel_karari_yaz_ayni_anahtari_ezer_digerine_dokunmaz():
    from app.itp.karar import mandrel_kararlari, mandrel_karari_yaz
    oz = mandrel_karari_yaz([], 114.3, 6.0, "X65M", "anlasma", None)
    oz = mandrel_karari_yaz(oz, 219.1, 19.0, "X65M", "hesap", None)
    oz = mandrel_karari_yaz(oz, 114.3, 6.0, "X65M", "deger", 100)
    assert len(oz) == 2
    assert mandrel_kararlari(oz) == {(114.3, 6.0, "X65M"): ("deger", 100),
                                     (219.1, 19.0, "X65M"): ("hesap", None)}


def test_mandrel_kararlari_tam_sayi_ve_ondalik_ayni_anahtar():
    from app.itp.karar import mandrel_kararlari
    assert mandrel_kararlari([_ozel(D=219, t=6)]) == {(219.0, 6.0, "X65M"): ("anlasma", None)}
