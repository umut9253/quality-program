# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""ITP/KP motoru: tohumlu rastgele girdi denemeleri (2026-11-10 genel kontrolünden kalıcı test).

Belirli bir beklenen çıktı yerine her girdide geçerli olması gereken kuralları sınar: beklenmeyen
istisna yok, metinde doldurulmamış yer tutucu yok, numaralar boşluksuz, anlık görüntü gidiş-dönüşü
birebir, seçilen her şartname maddesi iz ya da not bırakır, önizleme düzeltmesi tam bir satıra
yazılır. Tohum sabit: aynı girdiler, aynı sonuç."""
import copy
import dataclasses
import itertools
import json
import random
import re

import pytest

from app.firma import Firma
from app.itp import goruntu
from app.itp.aralik import EslesmeHatasi
from app.itp.dokuman import Baslik, Kalem, KalemTablosu, Metin
from app.itp.excel import excel_icin, excel_yaz
from app.itp.hesap import BoruGirdisi, boru_hesapla
from app.itp.karar import mandrel_anahtari
from app.itp.kontrol import KONTROLLER
from app.itp.olustur import SABLONLAR, ayrilmis_bolumler, olustur
from app.itp import denetim_kodu as DK
from app.itp.siparis_secim import duzeltme_yaz, hucre_metni, satir_hedefi
from app.itp.uygula import (YEDEK_SATIR, CakismaSorusu, _devam_mi, CeviriSorusu, UygulamaHatasi,
                            uygula)
from app.itp.veri import api5l_47 as API
from app.itp.yer_tutucu import MandrelSorusu

FIRMA = "ÖRNEK FİRMA"
BASLIK = Baslik("D-1", "0", "IDC", "10.11.2026", "M", "P", "S", "h", "i", "o")
KALITELER = sorted({(m["psl"], m["grade"]) for m in API.MALZEME})
CAPLAR = (219.1, 323.9, 406.4, 508, 610, 813, 1016, 1219, 1422, 1524, 2134)
ETLER = (6.35, 7.92, 8.7, 10, 12.7, 15, 19.05, 25.4)
KAPLAMALAR = (("çıplak", None, None), ("3LPE", "B", 2), ("3LPE", "A", 1), ("3LPP", "C", 3),
              ("FBE", None, None))
SUTUNLAR = ("kabul", "frekans", "sorumlu", "kayit", "denetim", "denetim_ucuncu")
KELIMELER = ("alfa", "beta", "gama", "her boru", "her vardiya", "C", "H", "min. 5 mm", "maks. 3",
             "kalibrasyon", "ISO 9001", "EN 10204 3.1")
# doldurulmamış yer tutucu / Python değeri sızıntısı ("-0°" ve "kalınlığına" gibi metinler hariç)
KOTU = re.compile(r"\bNone\b|\bnan\b|\binf\b|[{}]|\bTrue\b|\bFalse\b")


def _kalemler(r, adet):
    out = []
    for no in range(1, adet + 1):
        psl, kalite = r.choice(KALITELER)
        kap = r.choice(KAPLAMALAR)
        out.append(Kalem(no, psl, kalite, r.choice(CAPLAR), r.choice(ETLER), 12,
                         r.choice((1000, 21216, 1234.5)), r.choice(("doğalgaz", "su")),
                         kap[0], "çıplak", kap[1], kap[2]))
    return out





def _olustur(sablon, kalemler):
    """app/itp_page._olustur_cevapli'nın Qt'siz eşi (V-K-2b): mandrel sorusuna rastgele karar."""
    kararlar, sorulan = {}, set()
    while True:
        try:
            return olustur(sablon, BASLIK, kalemler, firma=FIRMA, mandrel_kararlari=kararlar)
        except MandrelSorusu as q:
            anahtar = mandrel_anahtari(q.D, q.t, q.grade)
            assert anahtar not in sorulan, f"cevaplanan mandrel sorusu yeniden geldi: {q}"
            sorulan.add(anahtar)
            rng = random.Random(f"mandrel|{anahtar}")   # soruya bağlı tohum: test sırasından bağımsız
            karar = rng.choice(("anlasma", "hesap", "deger"))
            kararlar[anahtar] = (karar, rng.randint(1, q.sinir) if karar == "deger" else None)


def _metinler(d):
    for b in d.bolumler:
        yield b.baslik
        for s in b.satirlar:
            yield from (s.no, s.aktivite, s.spec, s.sorumlu, s.karakteristik, s.frekans, s.kayit,
                        s.denetim.firma)
            for p in s.kabul:
                if isinstance(p, Metin):
                    yield p.metin
                elif isinstance(p, KalemTablosu):
                    yield from p.basliklar
                    for satir in p.satirlar:
                        yield from satir


def _numara_hatalari(d):
    ayrilmis, hatalar, beklenen = ayrilmis_bolumler(d.sablon), [], 0
    for b in d.bolumler:
        beklenen += 1
        while str(beklenen) in ayrilmis:
            beklenen += 1
        if b.no != str(beklenen):
            hatalar.append(f"bölüm no {b.no} (beklenen {beklenen})")
        sira = 0
        for s in b.satirlar:
            onek, __, ek = s.no.partition(".")
            if s.no and onek != b.no:
                hatalar.append(f"satır {s.no} bölüm {b.no} içinde")
            if ek.isdigit():
                sira += 1
                if int(ek) != sira:
                    hatalar.append(f"satır {s.no} (beklenen sıra {sira})")
    return hatalar


def test_boru_hesabi_tum_izgarada_yalniz_anlasilir_hata_verir():
    n = 0
    for (psl, kalite), D, t, amac in itertools.product(KALITELER, CAPLAR, ETLER,
                                                       ("doğalgaz", "su")):
        try:
            boru_hesapla(BoruGirdisi(psl, kalite, D, t, 12.0, amac))
            n += 1
        except EslesmeHatasi as e:       # tablo dışı ölçü: mesajlı, beklenen hata
            assert str(e)
    assert n > 1000


def test_rastgele_siparislerde_dokuman_ve_excel(tmp_path):
    r = random.Random(20261110)
    uretilen = 0
    for i in range(60):
        kalemler = _kalemler(r, r.choice((1, 1, 2, 3, 5)))
        for sablon in SABLONLAR:
            try:
                d = _olustur(sablon, kalemler)
            except EslesmeHatasi:
                continue
            uretilen += 1
            kotu = [m for m in _metinler(d) if KOTU.search(str(m))]
            assert not kotu, (sablon, kalemler, kotu[:3])
            assert _numara_hatalari(d) == [], (sablon, kalemler)
            assert goruntu.oku(json.loads(json.dumps(goruntu.yaz(d)))) == d
            if i % 10 == 0:
                excel_yaz(d, tmp_path / f"{i}-{sablon}.xlsx", Firma(FIRMA))
    assert uretilen > 100


def _metin(r, bos_en=0.4, bos=0.0):
    if r.random() < bos:
        return {"tr": "", "en": ""}
    w = " ".join(r.sample(KELIMELER, r.randint(1, 3)))
    return {"tr": w, "en": "" if r.random() < bos_en else "EN " + w}


def _yapay_sartnameler(r, kontroller):
    """1-4 yürürlükte şartname; maddeler çoğunlukla dokümanda satırı olan kontrollere."""
    kayitlar = {}
    for sid in range(1, r.randint(1, 4) + 1):
        gruplar = [{"id": f"g{j}", "ad": {"tr": f"grup{j}", "en": ""}} for j in range(r.randint(0, 2))]
        maddeler = []
        for j in range(r.randint(1, 10)):
            kontrol = r.choice(kontroller) if r.random() < .85 else r.choice(sorted(KONTROLLER))
            tur = r.choice(("metin", "metin", "ek_satir", "ek_satir", "ek_satir", "uygulanmaz"))
            m = {"id": f"m{j}", "kontrol": kontrol, "grup": r.choice([""] + [g["id"] for g in gruplar]),
                 "kaynak": f"Md. {sid}.{j}", "tur": tur}
            if tur == "metin":
                m.update(sutun=r.choice(("karakteristik", "kabul", "frekans", "kayit", "denetim")),
                         metin=_metin(r))
            elif tur == "ek_satir":
                satir = {a: _metin(r, bos=0.5)
                         for a in ("aktivite", "frekans", "sorumlu", "kayit", "denetim")}
                satir["karakteristik"], satir["kabul"] = _metin(r), _metin(r)
                m.update(satir=satir, etki=r.choice(("ek", "yerine")))
                if r.random() < .25:
                    m["yeni_bolum"] = r.choice(({"tr": "Yeni Bölüm A", "en": "New Section A"},
                                                {"tr": "Yeni Bölüm B", "en": ""}))
            else:
                m.update(gerekce=_metin(r))
            maddeler.append(m)
        kayitlar[sid] = {"kurum": f"K{sid}", "ad": f"Şart{sid}", "tur": r.choice(("genel", "ozel")),
                         "no": "N", "rev": "0", "rev_sira": 0, "durum": "yururlukte",
                         "gruplar": gruplar, "maddeler": maddeler}
    return kayitlar


def _sorulari_cevapla(r, d0, secim, kayitlar, ozel):
    """app/itp_page._sartname_uygula döngüsünün Qt'siz eşi; cevaplanan soru yeniden gelirse hata."""
    dil = d0.dil
    diger = "en" if dil == "tr" else "tr"
    sorulan = set()
    while True:
        try:
            return uygula(d0, secim, kayitlar, ozel)
        except (CakismaSorusu, CeviriSorusu) as e:
            soru = e
        anahtar = (type(soru).__name__, soru.kontrol, soru.sutun, str(getattr(soru, "madde", None)),
                   str(getattr(soru, "hedef", None)))
        assert anahtar not in sorulan, f"cevaplanan soru yeniden geldi: {soru}"
        sorulan.add(anahtar)
        if isinstance(soru, CakismaSorusu):
            cevap, madde = (r.choice(soru.adaylar)[2] if r.random() < .8 else "KENDİ METNİM"), None
        else:
            cevap, madde = "ÇEVİRİ " + soru.diger[:20], soru.madde
        if madde == [None, ""]:
            hedef = getattr(soru, "hedef", None)
            ozel[:] = [dict(o, metin=dict(o["metin"], **{dil: cevap}))
                       if (o.get("madde") is None and o["kontrol"] == soru.kontrol
                           and o["sutun"] == soru.sutun
                           and ((o.get("satir"), o.get("sira")) == hedef if hedef
                                else "satir" not in o)) else o for o in ozel]
            continue
        if madde is None:
            ozel[:] = [o for o in ozel if not (o.get("madde") is None and "satir" not in o
                                               and o["kontrol"] == soru.kontrol
                                               and o["sutun"] == soru.sutun)]
        else:
            var = next((o for o in ozel if o.get("madde") == madde and o["sutun"] == soru.sutun),
                       None)
            if var is not None:
                var["metin"] = dict(var["metin"], **{dil: cevap})
                continue
        ozel.append({"kontrol": soru.kontrol, "sutun": soru.sutun,
                     "metin": {dil: cevap, diger: ""}, "kaynak": "siparis", "madde": madde})
        if madde is None and soru.tasinan:
            ozel[-1]["tasinan"] = list(soru.tasinan)


def _maddeler_iz_ya_da_not(d, secim, kayitlar):
    n0 = len(d.sartnameler) - len(secim)
    izler = {(iz.sartname, iz.kaynak) for b in d.bolumler for s in b.satirlar for iz in s.izler}
    notlar = " ".join(n.metin for n in d.notlar)
    for j, s in enumerate(secim, 1):
        etiket = f"Spec. {n0 + j}" if d.dil == "en" else f"Ş.{n0 + j}"
        for m in kayitlar[s["id"]]["maddeler"]:
            if m["grup"] and m["grup"] not in s["gruplar"]:
                continue
            assert ((etiket, m["kaynak"]) in izler or f"{etiket} {m['kaynak']}:" in notlar), \
                (etiket, m["kaynak"], m["kontrol"], m["tur"])


@pytest.mark.parametrize("tohum", (11, 23))
def test_rastgele_sartnamelerde_uygulama_kurallari(tohum, tmp_path):
    r = random.Random(tohum)
    tamam = 0
    for i in range(70):
        sablon = r.choice(SABLONLAR)
        kalemler = _kalemler(r, r.choice((1, 1, 2, 3)))
        try:
            d0 = _olustur(sablon, kalemler)
        except EslesmeHatasi:
            continue
        kayitlar = _yapay_sartnameler(
            r, sorted({s.kontrol for b in d0.bolumler for s in b.satirlar if s.kontrol}))
        secim = [{"id": sid, "gruplar": r.sample([g["id"] for g in kayitlar[sid]["gruplar"]],
                                                 r.randint(0, len(kayitlar[sid]["gruplar"])))}
                 for sid in r.sample(sorted(kayitlar), r.randint(0, len(kayitlar)))]
        ozel = []
        baglam = (tohum, i, sablon, [dataclasses.astuple(k) for k in kalemler], secim)
        try:
            d = _sorulari_cevapla(r, d0, secim, kayitlar, ozel)
            for __ in range(r.randint(0, 3)):        # önizlemede hücre düzeltme (5c-3)
                bi = r.randrange(len(d.bolumler))
                if not d.bolumler[bi].satirlar:
                    continue
                si = r.randrange(len(d.bolumler[bi].satirlar))
                s = d.bolumler[bi].satirlar[si]
                if s.uygulanmaz or not s.kontrol:
                    continue
                sutun, yeni = r.choice(SUTUNLAR), f"DÜZELTME-{i}-{bi}-{si}"
                beklenen = [(bi, si)]
                if sutun in DK.DENETIM_SUTUNLARI:    # V-3P-5: denetim kodu kalem / PSL devam satırlarına yayılır
                    sat, j = d.bolumler[bi].satirlar, si + 1
                    while j < len(sat) and _devam_mi(sat[si], sat[j]):
                        if sat[j].karakteristik and not sat[j].uygulanmaz:
                            beklenen.append((bi, j))
                        j += 1
                ozel = duzeltme_yaz(ozel, satir_hedefi(d, bi, si), sutun, d.dil, yeni)
                d = _sorulari_cevapla(r, d0, secim, kayitlar, ozel)
                yerler = [(b_i, s_i) for b_i, b in enumerate(d.bolumler)
                          for s_i, x in enumerate(b.satirlar) if yeni in (hucre_metni(x, sutun) or "")]
                assert yerler == beklenen, baglam
        except UygulamaHatasi as e:          # ör. gerekçesi iki dilde de boş uygulanmaz maddesi
            assert str(e), baglam
            continue
        assert _sorulari_cevapla(r, d0, secim, kayitlar, copy.deepcopy(ozel)) == d, baglam
        assert _numara_hatalari(d) == [], baglam
        _maddeler_iz_ya_da_not(d, secim, kayitlar)
        assert goruntu.oku(json.loads(json.dumps(goruntu.yaz(d)))) == d, baglam
        e = excel_icin(d)
        assert _numara_hatalari(e) == [], baglam
        assert not any(s.uygulanmaz for b in e.bolumler for s in b.satirlar), baglam
        if i % 10 == 0:
            excel_yaz(d, tmp_path / f"{i}.xlsx", Firma(FIRMA))
        tamam += 1
    assert tamam > 40
