# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Firma adı belgeye (spec 2026-11-02 §3): olustur(firma=), {firma} yer tutucusu, eski görüntü."""
import dataclasses
import json
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

import openpyxl
import pytest

from app import database
from app.firma import Firma
from app.itp import goruntu
from app.itp.dokuman import Denetim, Metin
from app.itp.excel import excel_yaz
from app.itp.olustur import olustur
from tools import ornek_cikti as O

FIRMA = "ÖRNEK FİRMA"
KOK = Path(__file__).resolve().parent.parent


def metinler(d):
    return [p.metin for b in d.bolumler for s in b.satirlar for p in s.kabul
            if isinstance(p, Metin)]


@pytest.mark.parametrize("ad", ["", "   "])
def test_firma_adi_bossa_olusturulmaz(ad):
    with pytest.raises(ValueError, match="Firma adı ayarlanmamış"):
        olustur("itp_en", O.ORNEK_BASLIK, O.ORNEK, firma=ad)


def test_itp_markalama_firma_adiyla():
    d = olustur("itp_en", O.ORNEK_BASLIK, O.ORNEK, firma=f"  {FIRMA} ")
    assert d.firma == FIRMA
    m = metinler(d)
    assert any(f"from the pipe end: {FIRMA}, API Spec 5L" in x for x in m)
    assert any(f"at the other end; {FIRMA} stenciled" in x for x in m)
    assert not any("{firma}" in x for x in m)


def test_kp_markalama_firma_adiyla():
    d = olustur("kp_ciplak", O.KURUM_AS_BASLIK, O.KURUM_AS, firma=FIRMA)
    assert any(f"(Ş.1 Madde 11.2.1): {FIRMA}, API Spec 5L" in x for x in metinler(d))


# ── Şema 10 göçü (2026-12-04): eski görüntülerdeki Denetim alan adı → "firma" ──────────────
ESKI = "firma_eski"   # 2026-11-02 öncesi Denetim alan adı (yalnız göç testinde)


@pytest.fixture
def klasor(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(database, "DATA_FILE", str(tmp_path / "data" / "data.json"))
    monkeypatch.setattr(database, "BACKUP_DIR", str(tmp_path / "yedek"))
    return tmp_path


def _eski_bicim(x):
    """Şema 6 öncesi görüntü: Denetim'de "firma" yerine eski ad (aynı konumda), Dokuman'da firma yok."""
    if isinstance(x, list):
        return [_eski_bicim(v) for v in x]
    if not isinstance(x, dict):
        return x
    tur = x.get("__tur")
    return {(ESKI if tur == "Denetim" and k == "firma" else k): _eski_bicim(v)
            for k, v in x.items() if not (tur == "Dokuman" and k == "firma")}


def _yeni_bicim_firmasiz(d):
    g = goruntu.yaz(d)
    del g["firma"]
    return g


def _kilitli(goruntu_json, no="KP-1"):
    return {"no": no, "rev": "0", "rev_sira": 0, "durum": "onayli", "baslik": {"musteri": "M"},
            "musteri_id": 1, "sablon": "kp_ciplak", "kalemler": [], "onek_duzelt": False,
            "siparis_ozel": [], "son_aktarim": goruntu_json, "goruntu": goruntu_json,
            "onay": {"tarih": "01.11.2026", "not": "", "kaydeden": "x"}}


def _sema9_yap(klasor, metinler, denetimsiz=False):
    """Şema 9 benzetimi: ITP kayıtları ham metin olarak (id 1, 2, ...) yazılır. denetimsiz: itp
    tablosu JSON denetimi / türetilmiş sütunu olmadan (bozuk JSON yalnız böyle saklanabilir)."""
    database.Database()._c.close()
    with closing(sqlite3.connect(klasor / "data" / "kalite.db")) as c:
        if denetimsiz:
            c.execute("DROP TABLE itp")
            c.execute("CREATE TABLE itp (id INTEGER PRIMARY KEY, sira INTEGER NOT NULL, "
                      "veri TEXT NOT NULL, surum INTEGER NOT NULL DEFAULT 0, no TEXT)")
        for i, m in enumerate(metinler, start=1):
            c.execute("INSERT INTO itp (id, sira, veri) VALUES (?, ?, ?)", (i, i, m))
        c.execute("PRAGMA user_version = 9")
        c.commit()


def _satirlar(c):
    return c.execute("SELECT id, veri, surum FROM itp ORDER BY id").fetchall()


def test_sema_surumu_12():
    assert database.SEMA_SURUMU == 12


def test_eski_ad_goruntu_artik_dogrudan_okunmaz():
    """Uyumluluk eşlemesi kaldırıldı: eski adlı görüntü yalnız şema 10 göçüyle düzelir."""
    g = _eski_bicim(goruntu.yaz(olustur("kp_ciplak", O.KURUM_AS_BASLIK, O.KURUM_AS, firma=FIRMA)))
    with pytest.raises(goruntu.GoruntuHatasi, match="Denetim"):
        goruntu.oku(g)


def test_sema10_gocu_eski_ad_firma_olur_kalan_bayt_ayni_excel_ayni_idempotent(klasor, tmp_path):
    from app.itp import kayit as R
    d = olustur("kp_ciplak", O.KURUM_AS_BASLIK, O.KURUM_AS, firma=FIRMA)
    eski = _eski_bicim(goruntu.yaz(d))
    assert ESKI in json.dumps(eski) and '"firma"' not in json.dumps(eski)
    taslak = dict(_kilitli(None, "KP-2"), durum="taslak", onay=None)
    eski_metinler = [json.dumps(_kilitli(eski), ensure_ascii=False),
                     json.dumps(taslak, ensure_ascii=False)]
    _sema9_yap(klasor, eski_metinler)

    db = database.Database()
    c = db._c
    assert c.execute("PRAGMA user_version").fetchone()[0] == database.SEMA_SURUMU
    (i1, m1, s1), (i2, m2, s2) = _satirlar(c)
    # yalnız anahtar adı değişti, konum aynı: beklenen metin bayt bayt eşit
    beklenen = _kilitli(_yeni_bicim_firmasiz(d))
    assert m1 == json.dumps(beklenen, ensure_ascii=False) and s1 == 1
    assert m1 == eski_metinler[0].replace(f'"{ESKI}":', '"firma":')
    assert (m2, s2) == (eski_metinler[1], 0)                              # eski ad yok: dokunulmaz
    # kilitli belge aynı belge: doküman ve Excel çıktısı birebir
    okunan = R.dokuman_uret(json.loads(m1), firma="BAŞKA FİRMA")
    assert okunan == dataclasses.replace(d, firma=None)
    assert isinstance(okunan.bolumler[0].satirlar[0].denetim, Denetim)
    p1 = excel_yaz(okunan, tmp_path / "goc.xlsx", Firma(FIRMA))
    p2 = excel_yaz(dataclasses.replace(d, firma=None), tmp_path / "ozgun.xlsx", Firma(FIRMA))
    hucre = [[[x.value for x in r] for r in ws.iter_rows()]
             for p in (p1, p2) for ws in openpyxl.load_workbook(p).worksheets]
    assert hucre[:len(hucre) // 2] == hucre[len(hucre) // 2:]
    # değişiklik kaydı (göç deseni) ve göç öncesi yedek
    assert c.execute("SELECT kullanici, kaynak, bolum, kayit_id, islem FROM degisiklikler"
                     ).fetchall() == [("sistem", "goc", "itp", 1, "guncelle")]
    yedek = list((klasor / "yedek").glob("kalite_SEMA9_YEDEK_*.db"))
    assert len(yedek) == 1
    with sqlite3.connect(yedek[0]) as y:
        assert [m for __, m, __ in _satirlar(y)] == eski_metinler
    # idempotent: ikinci açılış ve doğrudan ikinci çağrı hiçbir şey değiştirmez
    assert database._firma_alani_gocu(c) == 0
    c.close()
    db2 = database.Database()
    assert _satirlar(db2._c) == [(i1, m1, s1), (i2, m2, s2)]
    assert db2._c.execute("SELECT COUNT(*) FROM degisiklikler").fetchone()[0] == 1
    db2._c.close()


def test_sema10_gocu_eski_ad_yoksa_hicbir_sey_degismez(klasor):
    d = olustur("kp_ciplak", O.KURUM_AS_BASLIK, O.KURUM_AS, firma=FIRMA)
    metinler = [json.dumps(_kilitli(goruntu.yaz(d)), ensure_ascii=False)]
    _sema9_yap(klasor, metinler)
    db = database.Database()
    assert db._c.execute("PRAGMA user_version").fetchone()[0] == database.SEMA_SURUMU
    assert _satirlar(db._c) == [(1, metinler[0], 0)]
    assert db._c.execute("SELECT COUNT(*) FROM degisiklikler").fetchone()[0] == 0
    db._c.close()


def test_sema10_gocu_bozuk_json_anlasilir_hata_dosya_degismez(klasor):
    _sema9_yap(klasor, ['{"no": "KP-1", bozuk'], denetimsiz=True)
    with pytest.raises(database.VeritabaniHatasi, match=r"ITP kaydı 1 okunamadı \(bozuk JSON"):
        database.Database()
    with sqlite3.connect(klasor / "data" / "kalite.db") as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == 9
        assert _satirlar(c) == [(1, '{"no": "KP-1", bozuk', 0)]


def test_sema10_gocu_iki_firma_alani_varsa_sessiz_kayip_yok(klasor):
    g = {"__tur": "Denetim", ESKI: "A", "firma": "B", "ucuncu_taraf": "", "musteri": ""}
    _sema9_yap(klasor, [json.dumps(_kilitli(g), ensure_ascii=False)])
    with pytest.raises(database.VeritabaniHatasi, match="ITP kaydı 1"):
        database.Database()
    with sqlite3.connect(klasor / "data" / "kalite.db") as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == 9


def test_sema10_gocu_sozluk_olmayan_kayit_hatasi_kaydi_soyler_baglanti_kapanir(klasor):
    _sema9_yap(klasor, [json.dumps([{"__tur": "Denetim", ESKI: "A"}])])
    with pytest.raises(database.VeritabaniHatasi, match="ITP kaydı 1"):
        database.Database()
    yol = klasor / "data" / "kalite.db"
    os.remove(yol)   # bağlantı kapanmamışsa Windows'ta PermissionError verir
    assert not yol.exists()


# Firma / müşteri adları kodda ve araçlarda geçmez (2026-12-04). İstisnalar: adların dışarı
# sızmasını engelleyen yasaklı-ad listesi (public_kopya) ve şema 10 göçünün eski alan adı sabiti.
_YASAK_AD = re.compile(r"no[k]sel|nobis|go[g]c|no[k]-", re.IGNORECASE)


def test_kodda_firmaya_ozgu_ad_kalmadi():
    bulunan = []
    for kok in ("app", "tools"):
        for p in sorted((KOK / kok).rglob("*")):
            if p.suffix not in (".py", ".json") or "__pycache__" in p.parts:
                continue
            yer = p.relative_to(KOK).as_posix()
            if yer == "tools/public_kopya.py":
                continue
            for n, satir in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                if _YASAK_AD.search(satir) and not (
                        yer == "app/database.py" and satir.startswith("_ESKI_FIRMA_ANAHTARI = ")):
                    bulunan.append(f"{yer}:{n}")
    assert bulunan == []
