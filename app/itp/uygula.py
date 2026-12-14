# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Şartname uygulama motoru (Plan 5c-1;
spec docs/superpowers/specs/2026-11-06-itp-plan5c1-uygulama-motoru-design.md).

Qt'siz: masaüstü ve (5d) tablet aynı kodu kullanır. olustur'un kurduğu Dokuman'a siparişte
seçilen yürürlükteki şartname revizyonlarının maddelerini uygular:
- öncelik: sipariş kararı (3) > özel teknik (2) > genel (1) > standart;
- şablonda satırı olan kontrolün ek satır maddesi o satırla birleşir (C2): "ek" standart metnin
  arkasına, "yerine" yerine; kabulün atıf parçasına "<Ş.n> <kaynak>" eklenir;
- metin maddesi sütunun yerine geçer; uygulanmaz satırları gerekçeyle işaretler (Excel'de çıkar);
  yeni bölümlü ek satır kontrolün bölümünden sonra yeni bölüm açar.
- sayısal madde (Plan 5c-4b): değeri olustur'da `sayisal.hazirla` kancasıyla BoruSonucu'na yazılmış
  olmalı (burada yeniden çözülüp karşılaştırılır; değilse program hatası); satıra Iz(etki="sayisal",
  sütun = kriter, kıyas) ve kabul atıfına "<Ş.n> <kaynak>" eklenir, çözümün notları eklenir.
Uygulanamayan her madde UygulamaHatasi, soru (CakismaSorusu / CeviriSorusu) ya da Not üretir.
"""
import dataclasses
import re

from app.itp import denetim_kodu as DK
from app.itp import kaplama as KAPL
from app.itp.dokuman import Bolum, Denetim, Iz, KalemTablosu, Metin, Not, Sartname, Satir
from app.itp.karar import MANDREL_SUTUN, SAYISAL_SUTUN
from app.itp.kontrol import KONTROLLER
from app.itp.olustur import ayrilmis_bolumler, numaralari_sirala, sablon_modulu
from app.itp.sartname import (_SATIR_ADI, SATIR_ALANLARI, YURURLUKTE, SartnameHatasi,
                              madde_dogrula)
from app.search_utils import tr_fold
from app.dil import _, etkin as _arayuz_dili

KATMAN = {"genel": 1, "ozel": 2}
SIPARIS = 3
SUTUNLAR = ("karakteristik", "kabul", "frekans", "sorumlu", "kayit", "denetim")
BIRLESEN = ("kabul", "frekans", "sorumlu", "kayit", "denetim")   # ek satırın satıra birleşen sütunları
EKLENEBILIR = ("kabul", "frekans", "kayit", "denetim")           # "ek"; sorumlu yalnız yerine (C2)
KALITE_DEVAM_HARIC = ("karakteristik", "sorumlu", "kabul")       # Y-1: yalnız ilk kalite satırında
_ATIF = re.compile(r"^(Spec\. ?\d|Ş\.\d|ISO |API |EN )")
_KALEM_EKI = re.compile(r" \((?:Kalem|Item)[^()]*\)$")
_GOMULU_ATIF = re.compile(r"(?:Spec\. ?\d+|Ş\.\d+)[^;()]*")


class UygulamaHatasi(Exception):
    """Seçim uygulanamaz; mesaj kullanıcıya gösterilir."""


class CakismaSorusu(Exception):
    """Aynı katmanda aynı hücreye farklı değer (K2/B7). 5c-2 sorar; cevap siparis_ozel'e
    ("madde": None) yazılır."""

    def __init__(self, kontrol, sutun, adaylar, ad=None, tasinan=()):
        self.kontrol, self.sutun, self.adaylar = kontrol, sutun, tuple(adaylar)
        self.tasinan = tuple(tasinan)   # yedek satıra taşınan maddelerin kontrolleri (doğrulama O-2b)
        super().__init__(_("{k} / {s}: şartnameler farklı değer veriyor: {a}").format(
            k=ad or kontrol, s=_(_SATIR_ADI.get(sutun, sutun)),
            a="; ".join(f"{e} {kay}: {x}" for e, kay, x in self.adaylar)))


class CeviriSorusu(Exception):
    """Maddenin doküman dilindeki metni boş (K11/C5). 5c-2 sorar; cevap siparis_ozel'e
    ("madde": [şartname id, madde id]) yazılır."""

    def __init__(self, kontrol, sutun, sartname_id, madde_id, etiket, diger, ad=None):
        self.kontrol, self.sutun, self.madde = kontrol, sutun, [sartname_id, madde_id]
        self.etiket, self.diger = etiket, diger
        self.hedef = None          # 5c-3: satır hedefli kararın (satir, sira)'sı
        super().__init__(_("{e}: «{k}» / {s} metni bu dokümanın dilinde boş (diğer dilde: {d})")
                         .format(e=etiket, k=ad or kontrol, s=_(_SATIR_ADI.get(sutun, sutun)),
                                 d=diger))


@dataclasses.dataclass(frozen=True)
class _M:
    katman: int
    sid: object          # şartname kayıt id; sipariş kararında None
    etiket: str          # "Ş.4" / "Spec. 7"; sipariş kararında ""
    madde: dict

    @property
    def kaynak(self):
        return self.madde["kaynak"]

    @property
    def atif(self):
        return f"{self.etiket} {self.kaynak}".strip()


def sartname_etiketi(n, dil):
    """Dokümandaki n. şartnamenin etiketi; uygula ve sayısal motor (5c-4b) aynı hesabı kullanır."""
    return f"Spec. {n}" if dil == "en" else f"Ş.{n}"


def _aile(k):
    return tr_fold(k["kurum"].strip()), tr_fold(k["ad"].strip())


def _secim_dogrula(secim, kayitlar):
    out, aileler = [], set()
    for s in secim:
        k = kayitlar.get(s["id"])
        if k is None:
            raise UygulamaHatasi(_("Seçili şartname (kayıt {id}) bulunamadı; silinmiş olabilir.")
                                 .format(id=s["id"]))
        ad = f"{k['ad']} Rev. {k['rev']}"
        if k["durum"] != YURURLUKTE:
            raise UygulamaHatasi(_("{ad} yürürlükte değil; siparişte yalnız yürürlükteki revizyon "
                                   "kullanılır.").format(ad=ad))
        if _aile(k) in aileler:
            raise UygulamaHatasi(_("{ad}: aynı şartnamenin iki revizyonu birlikte seçilemez.")
                                 .format(ad=k["ad"]))
        aileler.add(_aile(k))
        yok = [g for g in s["gruplar"] if g not in {x["id"] for x in k["gruplar"]}]
        if yok:
            raise UygulamaHatasi(_("{ad}: tanımsız grup {g}.").format(ad=ad, g=", ".join(yok)))
        out.append((s["id"], k, set(s["gruplar"])))
    return out


def _yeni_rev_notlari(secilen, kayitlar):
    notlar = []
    for __, k, __ in secilen:
        yeni = [r for r in kayitlar.values() if _aile(r) == _aile(k)
                and r["durum"] == YURURLUKTE and r["rev_sira"] > k["rev_sira"]]
        if yeni:
            r = max(yeni, key=lambda r: r["rev_sira"])
            notlar.append(Not("yeni_rev_var", _("{ad}: daha yeni revizyon yürürlükte (Rev. {yeni}); "
                                                "siparişte Rev. {rev} seçili.")
                              .format(ad=k["ad"], yeni=r["rev"], rev=k["rev"])))
    return notlar


def _sartname_metni(k):
    return ", ".join(x for x in (k["ad"].strip(), k["no"].strip()) if x) + f", Rev. {k['rev']}"


def _ayir(kabul):
    """(gövde parçaları, atıf metni): son parça atıf ifadesiyse ayrılır, değilse atıf ""."""
    if kabul and isinstance(kabul[-1], Metin) and _ATIF.match(kabul[-1].metin):
        return list(kabul[:-1]), kabul[-1].metin
    return list(kabul), ""


def _kabul_metni(parcalar):
    return " ".join(p.metin if isinstance(p, Metin) else _("[tablo]")
                    if isinstance(p, KalemTablosu) else f"[{p.etiket}]" for p in parcalar)


def _ekle(std, x):
    if not std.strip():
        return x
    if tr_fold(x) in tr_fold(std):
        return std
    return f"{std}; {x}"


def _sutun(s, a):
    if a in DK.DENETIM_SUTUNLARI:
        return getattr(s.denetim, DK.ALANLAR[a])
    return s.denetim.firma if a == "denetim" else getattr(s, a)


def _devam_mi(hedef, s):
    """C6: hedefin devam satırı (kalite başına devamı ya da kalem / PSL karşılığı)."""
    return (not s.no and s.kontrol == hedef.kontrol
            and (not s.karakteristik or _KALEM_EKI.sub("", s.karakteristik)
                 == _KALEM_EKI.sub("", hedef.karakteristik)))


def _etki(m):
    if m.katman == SIPARIS:
        return "siparis"
    return "metin" if m.madde["tur"] == "metin" else "yerine"


def _dolu(x):
    return isinstance(x, dict) and any(str(x.get(d) or "").strip() for d in ("tr", "en"))


def _atif_topla(parcalar):
    """(tam atıf parçaları, gövdeye gömülü atıflar): "yerine geçer"de silinen parçalardan."""
    tam, gomulu = [], []
    for p in parcalar:
        if isinstance(p, Metin):
            if _ATIF.match(p.metin):
                tam.append(p.metin)
            else:
                gomulu += [x.strip() for x in _GOMULU_ATIF.findall(p.metin)]
    return tam, gomulu


def uygulanmaz_gecerli(uyg_katmanlari, diger_katmanlari):
    """Katman kuralı (doğrulama YÜKSEK-1; tek kaynak: uygula ve sayısal motor, Y-2): kontrolün
    uygulanmaz maddesi, aynı kontrolün diğer maddelerinin en üst katmanına eşit ya da üstteyse
    geçerlidir (üst katmandaki başka madde uygulanmazı ezer)."""
    uyg = list(uyg_katmanlari)
    return bool(uyg) and max(uyg) >= max(diger_katmanlari, default=0)


def _yeni_bolumlu(m):
    return m.madde["tur"] == "ek_satir" and bool(m.madde.get("yeni_bolum"))


# Dokümanda kendi satırı olmayan kontrolün maddesi şu satıra yazılır (KP çıplak; kullanıcı kararı
# 2026-11-09, firma kontrol planı düzeni): numune alma → "Lot" (V-5c1-7), bobin et kalınlığı → "Et kalınlığı"
# (V-5c1-6). Uygulanmaz maddeler ve sipariş kararları taşınmaz; taşınan madde satırın kendi
# uygulanmazını ezemez.
YEDEK_SATIR = {"numune_alma": "lot", "bobin_kabul": "et_kalinligi"}
# Madde kontrolün dokümandaki her geçişine yazılır (V-5c1-10; kullanıcı kararı 2026-11-09): satırlar
# ayrı şey söylüyor (ör. neye göre kalibre edilir / neye göre kontrol edilir). Diğer kontrollerde
# ikinci satırlar alt parametredir (ör. kaplama koşulları); madde yalnız ilk satıra yazılır.
TUM_SATIRLAR = frozenset({"ut_kalibrasyon", "hidrostatik_gosterge", "kaplama_hammadde"})


class _Is:
    """Uygulama sırasında değişen doküman ([no, başlık, [Satir]] listesi) ve notlar."""

    def __init__(self, dokuman, siparis_ozel):
        self.dil, self.sablon, self.siparis_ozel = dokuman.dil, dokuman.sablon, siparis_ozel
        self.format = dokuman.format
        self.bolumler = [[b.no, b.baslik, list(b.satirlar)] for b in dokuman.bolumler]
        self.notlar, self._yeni = [], 0
        self.sayisal = {}      # 5c-4b: madde anahtarı → [(kalem no, SartnameDegeri)]
        self.kalem_sayisi = len(dokuman.kalemler)
        self.ekstruzyon = dokuman.ekstruzyon

    def sonuc(self):
        return numaralari_sirala(tuple(Bolum(no, baslik, tuple(s))
                                       for no, baslik, s in self.bolumler),
                                 ayrilmis_bolumler(self.sablon))

    def metin(self, x, m, sutun):
        """Doküman dilindeki metin; boşsa siparişteki çeviri cevabı; o da yoksa CeviriSorusu.
        İki dilde de boşsa ""."""
        t = (x or {}).get(self.dil, "").strip()
        if t:
            return t
        diger = (x or {}).get("en" if self.dil == "tr" else "tr", "").strip()
        if not diger:
            return ""
        if m.katman == SIPARIS:   # karar başka dilde verilmiş (şablon değişti): kararın çevirisi
            raise CeviriSorusu(m.madde["kontrol"], sutun, None, "", _("Sipariş kararı"), diger,
                               self.ad(m.madde["kontrol"]))
        for o in self.siparis_ozel:
            if o.get("madde") == [m.sid, m.madde["id"]] and o["sutun"] == sutun:
                t = o["metin"].get(self.dil, "").strip()
                if t:
                    return t
        raise CeviriSorusu(m.madde["kontrol"], sutun, m.sid, m.madde["id"], m.atif, diger,
                           self.ad(m.madde["kontrol"]))

    def ad(self, kontrol):
        return KONTROLLER[kontrol]["en" if self.dil == "en" else "tr"]

    def _hedef_bul(self, kontrol, karakteristik, sira):
        """5c-3: kontrolü ve karakteristiği (kalem etiketi dahil; doğrulama ORTA-1) eşleşen
        satırların sira'ıncısı."""
        n = 0
        for bi, (__, __, satirlar) in enumerate(self.bolumler):
            for si, s in enumerate(satirlar):
                if s.kontrol == kontrol and s.karakteristik == karakteristik:
                    if n == sira:
                        return bi, si
                    n += 1
        return None

    def denetim_varsayilan(self, ucuncu, musteri):
        """V-3P-1 (d): sipariş geneli 3rd Party / müşteri denetim kodu, uygulanmaz olmayan her satıra
        (satır istisnaları bundan sonra, üstüne işlenir). Boş kod hücreye dokunmaz."""
        for b in self.bolumler:
            b[2] = [s if s.uygulanmaz else dataclasses.replace(s, denetim=dataclasses.replace(
                s.denetim, ucuncu_taraf=ucuncu or s.denetim.ucuncu_taraf,
                musteri=musteri or s.denetim.musteri)) for s in b[2]]

    def _kod_yay(self, bi, si, sutun, m, x):
        """V-3P-5 (kullanıcı kararı): denetim kodu istisnası aynı kontrolün kalem / PSL devam
        satırlarına ve kalite başına devam satırlarına (Y-1, kullanıcı kararı 2026-12-09) yayılır."""
        satirlar = self.bolumler[bi][2]
        j = si + 1
        while j < len(satirlar) and _devam_mi(satirlar[si], satirlar[j]):
            if not satirlar[j].uygulanmaz:
                satirlar[j] = self._satira(satirlar[j], [(sutun, [(m, x)], [])])[0]
            j += 1

    def hedefli_uygula(self, kararlar):
        """5c-3 (V-5c3-3): önizlemede yapılan satır düzeltmeleri en son ve yalnız hedef satıra
        ("yerine geçer"; atıf korunur). Denetim kodları (V-3P-5) kalem / PSL devam satırlarına da
        yayılır; devam satırının kendi istisnası yayılımı ezsin diye kod kararları satır sırasıyla,
        diğer kararlardan sonra işlenir."""
        kod = [o for o in kararlar if o["sutun"] in DK.DENETIM_SUTUNLARI]
        yer = {id(o): self._hedef_bul(o["kontrol"], o["satir"], o["sira"]) for o in kod}
        kararlar = [o for o in kararlar if o["sutun"] not in DK.DENETIM_SUTUNLARI] + sorted(
            kod, key=lambda o: yer[id(o)] if yer[id(o)] is not None else (1 << 30, 0))
        for o in kararlar:
            ad = self.ad(o["kontrol"])
            yer = self._hedef_bul(o["kontrol"], o["satir"], o["sira"])
            if yer is None:
                self.notlar.append(Not("karsiligi_yok", _(
                    "Sipariş düzeltmesi: «{ad}» / «{satir}» ({n}. satır) bu dokümanda yok; uygulanmadı.")
                    .format(ad=ad, satir=o["satir"] or "—", n=o["sira"] + 1)))
                continue
            bi, si = yer
            # Antigravity 5c-3 BULGU-02; çeviri sorusundan önce bakılır (doğrulama D-1)
            if self.bolumler[bi][2][si].uygulanmaz:
                self.notlar.append(Not("ezildi", _(
                    "Sipariş düzeltmesi: «{ad}» / «{satir}» satırı uygulanmaz ({u}); düzeltme "
                    "Excel'e yansımaz.").format(ad=ad, satir=o["satir"] or "—",
                                                u=self.bolumler[bi][2][si].uygulanmaz)))
                continue
            m = _M(SIPARIS, None, "", {"id": "", "kontrol": o["kontrol"], "grup": "", "kaynak": "",
                                       "tur": "metin", "sutun": o["sutun"], "metin": o["metin"]})
            try:
                x = self.metin(o["metin"], m, o["sutun"])
            except CeviriSorusu as e:
                e.hedef = (o["satir"], o["sira"])
                raise
            if not x and not (o.get("yok") and o["sutun"] in DK.DENETIM_SUTUNLARI):       # «Denetim yok» boş kodla uygulanır
                self.notlar.append(Not("karsiligi_yok", _(
                    "Sipariş düzeltmesi: «{ad}» / «{satir}» metni boş; uygulanmadı.")
                    .format(ad=ad, satir=o["satir"] or "—")))
                continue
            s, kayip = self._satira(self.bolumler[bi][2][si], [(o["sutun"], [(m, x)], [])])
            self.bolumler[bi][2][si] = s
            if o["sutun"] in DK.DENETIM_SUTUNLARI:
                self._kod_yay(bi, si, o["sutun"], m, x)
            if kayip:                                  # doğrulama ORTA-2: hedefsiz yolla aynı
                self.notlar.append(Not("atif_kaybi", _(
                    "{atif}: «{ad}» standart kabul metnindeki atıflar ({x}) yerine geçen metinle "
                    "kalktı; standart metin önizlemede görünür.")
                    .format(atif=_("Sipariş düzeltmesi"), ad=ad, x="; ".join(kayip))))

    def _baslar(self, kontrol):
        """Kontrolün dokümandaki her geçişinin ilk satırı (devam satırları hariç)."""
        out = []
        for bi, (__, __, satirlar) in enumerate(self.bolumler):
            bas = None
            for si, s in enumerate(satirlar):
                if s.kontrol != kontrol:
                    bas = None
                elif bas is None or not _devam_mi(satirlar[bas], s):
                    bas = si
                    out.append((bi, si))
        return out

    def uygula(self, ms, kontrol):
        ms = sorted(ms, key=lambda m: m.katman)          # kararlı: aynı katmanda seçim sırası
        ad = self.ad(kontrol)
        yerler = self._baslar(kontrol)
        if kontrol not in TUM_SATIRLAR:
            yerler = yerler[:1]
        if not yerler:
            for m in ms:
                self.notlar.append(Not("karsiligi_yok", _(
                    "{atif}: «{ad}» kontrolünün bu dokümanda satırı yok; madde uygulanmadı.")
                    .format(atif=m.atif or _("Sipariş kararı"), ad=ad)))
            return
        uyg = [m for m in ms if m.madde["tur"] == "uygulanmaz"]
        diger = [m for m in ms if m.madde["tur"] != "uygulanmaz"]
        # uygulanmaz da katmana tabi (doğrulama YÜKSEK-1): üst katmanda başka madde varsa ezilir;
        # eşit ya da üstteyse kontrolün tüm satırları (yeni bölüm satırları dahil) uygulanmaz
        # yedek satıra taşınan (başka kontrolün) maddeler satırın uygulanmazını ezemez (doğrulama O-1)
        # sayısal madde yalnız bir kaleme uygulandıysa katmana girer (aralık dışı madde ezmez)
        yerli = [m for m in diger if m.madde["kontrol"] == kontrol
                 and (m.madde["tur"] != "sayisal" or self._sayisal_anahtari(m) in self.sayisal)]
        uyg_gecerli = uygulanmaz_gecerli([m.katman for m in uyg], [m.katman for m in yerli])
        for m in (uyg if not uyg_gecerli else ()):
            self.notlar.append(Not("ezildi", _(
                "{atif}: «{ad}» uygulanmaz maddesi üst öncelikli madde yüzünden uygulanmadı.")
                .format(atif=m.atif, ad=ad)))
        # uygulanmaz geçerliyse satıra yedek satırdan taşınan (başka kontrolün) maddeler hiç uygulanmaz;
        # hücre kararı da yalnız yerli maddelerden (Antigravity 5d1-VK BULGU-01; D-2 ile aynı kural)
        hucre = [m for m in (yerli if uyg_gecerli else diger)
                 if m.madde["tur"] in ("metin", "ek_satir") and not _yeni_bolumlu(m)]
        kararlar = self._kararlar(kontrol, hucre, ad) if hucre else []
        if kararlar:
            for bi, si in reversed(yerler):      # sondan: devam satırı silinince indeks kaymasın
                self._hucreler(bi, si, kararlar, ad)
        bolum = [m for m in (yerli if uyg_gecerli else diger) if _yeni_bolumlu(m)]   # doğrulama D-2
        if bolum:
            self._yeni_bolum(yerler[0][0], bolum)
        if not uyg_gecerli:
            self._sayisal_izler([m for m in yerli if m.madde["tur"] == "sayisal"], yerler, ad,
                                self._baslar(kontrol))
        if uyg_gecerli:
            self._uygulanmaz(kontrol, uyg)
            for m in diger:
                self.notlar.append(Not("ezildi", _(
                    "{atif}: «{ad}» uygulanmaz ({u}); madde Excel'e yansımaz.")
                    .format(atif=m.atif or _("Sipariş kararı"), ad=ad, u=uyg[-1].atif)))

    @staticmethod
    def _sayisal_anahtari(m):
        return ("siparis", m.madde["kriter"]) if m.katman == SIPARIS else (m.sid, m.madde["id"])

    def _kaplama_yeri(self, kriter, baslar):
        """5c-4d: kaplama kriterinin satırı. Aynı kontrol iki standartta (ISO 21809-1 / -2) ve KP'de
        birden çok satırda (ör. katodik ayrılma) geçer: standardın bölümü (başlıkta standart adı),
        orada karakteristiği KRITERLER kriter adı olan satır (KP), yoksa bölümün ilk satırı.
        Boru kriterinde ya da bölüm bulunmazsa [] (çağıran ilk satırı kullanır)."""
        from app.itp import sayisal
        from app.itp.kriter_katalog import SAYISAL_KRITERLER
        std = sayisal.kaplama_standardi(kriter) if kriter in SAYISAL_KRITERLER else None
        if std is None:
            return []
        desen = re.compile(re.escape(std) + r"(?!\d)")
        bolumde = [(bi, si) for bi, si in baslar if desen.search(self.bolumler[bi][1])]
        yol = SAYISAL_KRITERLER[kriter]["yol"]
        adlar = {yol[3] if isinstance(yol, tuple) else None,
                 getattr(sablon_modulu(self.sablon), "KRITER_SATIRLARI", {}).get(kriter)} - {None}
        tam = [(bi, si) for bi, si in bolumde
               if self.bolumler[bi][2][si].karakteristik in adlar]
        return (tam or bolumde)[:1]

    def _sayisal_izler(self, ms, yerler, ad, baslar=()):
        """5c-4b (§3.5): değeri bir kaleme uygulanan sayısal madde satıra iz (kriter başına, kalem
        kıyasları birleşik) ve kabul atıfına "<Ş.n> <kaynak>" ekler. Kabulü "yerine geçer" metinle
        değişmiş satırda değer görünmez: iz yerine "ezildi" notu (V-5c4-14). Kaplama kriteri kendi
        satırına (5c-4d, `_kaplama_yeri`)."""
        from app.itp import sayisal
        from app.itp.yer_tutucu import grupla, kalem_etiketi
        dil = _arayuz_dili()
        for m in ms:
            uyg = self.sayisal.get(self._sayisal_anahtari(m))
            if not uyg:
                continue
            yontem = KAPL.EKSTRUZYON_KRITERI.get(m.madde["kriter"])
            if yontem is not None and self.ekstruzyon not in (None, yontem):     # V-P7-6
                n = Not("aralik_disi", _(
                    "{atif}: «{ad}» uygulanmadı: firmanın ekstrüzyon yöntemi {y}; belgede yalnız "
                    "o yöntemin soyulma satırı var (Firma Bilgileri).").format(
                        atif=m.atif or _("Sipariş kararı"), ad=sayisal.kriter_adi(m.madde["kriter"]),
                        y=_(KAPL.EKSTRUZYON_ADLARI[self.ekstruzyon])))
                if n not in self.notlar:
                    self.notlar.append(n)
                continue
            for bi, si in self._kaplama_yeri(m.madde["kriter"], baslar) or yerler:
                s = self.bolumler[bi][2][si]
                if any(i.sutun == "kabul" and i.etki in ("yerine", "metin", "siparis")
                       for i in s.izler):
                    n = Not("ezildi", _("{atif}: «{ad}» sayısal değeri kabul metni «yerine geçer» "
                                        "maddesiyle değiştiği için satırda görünmez; kalem "
                                        "tablolarındaki değerleri kontrol edin.")
                            .format(atif=m.atif or _("Sipariş kararı"), ad=ad))
                    if n not in self.notlar:
                        self.notlar.append(n)
                    continue
                izler = []
                for kr in dict.fromkeys(sd.kriter for __, sd in uyg):
                    liste = [(no, sd) for no, sd in uyg if sd.kriter == kr]
                    nolar = [no for no, __ in liste]
                    std = grupla(nolar, [sayisal.deger_metni(kr, sd.standart, dil)
                                         for __, sd in liste], dil)
                    if len(nolar) == 1 and self.kalem_sayisi > 1:     # hangi kalem olduğu görünsün
                        std = f"{kalem_etiketi(nolar, dil)}: {std}"
                    izler.append(Iz(m.etiket, m.kaynak, kr, "sayisal", std,
                                    sayisal.kiyas_birlestir([sd.kiyas for __, sd in liste])))
                s = dataclasses.replace(s, izler=s.izler + tuple(izler))
                govde, atif = _ayir(s.kabul)
                if m.atif and m.atif not in atif.split("; "):
                    atif = f"{atif}; {m.atif}" if atif else m.atif
                    s = dataclasses.replace(s, kabul=tuple(govde) + (Metin(atif),))
                self.bolumler[bi][2][si] = s

    def _kararlar(self, kontrol, ms, ad):
        """Sütun başına (sütun, kazanan [(m, metin)], ekler [(m, metin)])."""
        kararlar = []
        for sutun in SUTUNLAR:
            yerine, ekler = [], []     # (madde, ham {tr, en}); metin yalnız kullanılırsa istenir
            for m in ms:
                if m.madde["tur"] == "metin":
                    if m.madde["sutun"] == sutun and _dolu(m.madde["metin"]):
                        yerine.append((m, m.madde["metin"]))
                elif sutun in BIRLESEN and _dolu(m.madde["satir"][sutun]):
                    if m.madde.get("etki", "ek") == "yerine":
                        yerine.append((m, m.madde["satir"][sutun]))
                    elif sutun in EKLENEBILIR:
                        ekler.append((m, m.madde["satir"][sutun]))
            if not (yerine or ekler):
                continue
            ust = max((m.katman for m, __ in yerine), default=0)
            kazanan = [(m, self.metin(x, m, sutun)) for m, x in yerine if m.katman == ust]
            if len({tr_fold(x) for __, x in kazanan}) > 1:
                raise CakismaSorusu(kontrol, sutun, [(m.etiket, m.kaynak, x) for m, x in kazanan],
                                    ad, sorted({m.madde["kontrol"] for m, __ in kazanan}
                                               - {kontrol}))
            for m, __ in [p for p in yerine + ekler if p[0].katman < ust]:
                self.notlar.append(Not("ezildi", _(
                    "{atif}: «{ad}» {sutun} için üst öncelikli değer geçerli; madde uygulanmadı.")
                    .format(atif=m.atif, ad=ad, sutun=_(_SATIR_ADI[sutun]))))
            kararlar.append((sutun, kazanan, [(m, self.metin(x, m, sutun)) for m, x in ekler
                                              if m.katman >= ust]))
        return kararlar

    def _satira(self, s, kararlar, ek_atiflar=()):
        """Kararları satıra uygular. Döner: (satır, gömülü atıf kaybı listesi). "Yerine geçer"
        kabulde silinen tam atıf parçaları ve ek_atiflar (silinen devam satırlarınınki)
        referansa taşınır (doğrulama ORTA-1)."""
        govde, atif = _ayir(s.kabul)
        degerler = {a: _sutun(s, a) for a in SUTUNLAR + DK.DENETIM_SUTUNLARI
                    if a != "kabul"}
        izler, atiflar, korunan, kayip = list(s.izler), [], list(ek_atiflar), []
        for sutun, kazanan, ekler in kararlar:
            # aynı hücre daha önce değiştiyse standart, ilk izdeki metindir (Antigravity 5c-3 BULGU-03)
            # (standart "" olabilir: boş gövdeli satırda ilk izin boş standardı korunur; BULGU-09)
            std = next((i.standart for i in izler if i.sutun == sutun), None)
            if std is None:
                std = _kabul_metni(govde) if sutun == "kabul" else degerler[sutun]
            if kazanan:
                if sutun == "kabul":
                    tam, gomulu = _atif_topla(govde)
                    # hücre daha önce değiştiyse gövdede şartnamenin ek metni de olabilir; "EN …" /
                    # "ISO …" diye başlayanı standart atıf değildir, referansa taşınmaz (2026-11-10)
                    # (standart gövde boş olabilir: kabulü yalnız atıf olan satır; doğrulama ORTA-2)
                    onceki = [i for i in izler if i.sutun == "kabul"]
                    if onceki:
                        tam = [a for a in tam if a in onceki[0].standart]
                        gomulu = [a for a in gomulu if a in onceki[0].standart]   # BULGU-09
                    korunan += tam
                    kayip += gomulu
                    govde = [Metin(kazanan[0][1])]
                else:
                    degerler[sutun] = kazanan[0][1]
                for m, __ in kazanan:
                    izler.append(Iz(m.etiket, m.kaynak, sutun, _etki(m), std))
                    atiflar.append(m.atif)
            for m, x in ekler:
                if sutun == "kabul":
                    if tr_fold(x) not in tr_fold(_kabul_metni(govde)):
                        govde.append(Metin(x))
                    elif tr_fold(x) not in [tr_fold(q) for p in govde if isinstance(p, Metin)
                                            for q in [p.metin] + p.metin.split("; ")]:
                        self._zaten_var(m, s, sutun, x)    # "A; B" içindeki tam "B" parçadır (BULGU-18)
                else:
                    onceki = degerler[sutun]
                    degerler[sutun] = _ekle(onceki, x)
                    if degerler[sutun] == onceki and tr_fold(x) not in [
                            tr_fold(p) for p in [onceki] + onceki.split("; ")]:
                        self._zaten_var(m, s, sutun, x)
                izler.append(Iz(m.etiket, m.kaynak, sutun, "ek", std))   # V-5c3-10
                atiflar.append(m.atif)
        atiflar = [a for a in dict.fromkeys(korunan + atiflar) if a and a != atif]
        if atiflar:
            atif = "; ".join(([atif] if atif else []) + atiflar)
        return dataclasses.replace(
            s, kabul=tuple(govde) + ((Metin(atif),) if atif else ()),
            karakteristik=degerler["karakteristik"], frekans=degerler["frekans"],
            sorumlu=degerler["sorumlu"], kayit=degerler["kayit"],
            denetim=dataclasses.replace(s.denetim, firma=degerler["denetim"],
                                        ucuncu_taraf=degerler["denetim_ucuncu"],
                                        musteri=degerler["denetim_musteri"]),
            izler=tuple(izler)), kayip

    def _zaten_var(self, m, s, sutun, x):
        """V-K-3 (2026-11-10): ek metin hücredeki metnin bir parçası olduğu için eklenmedi (C2); tam
        aynısı değilse farklı bir şart olabilir ("maks. 3" / "maks. 3,5 mm"), sessiz kalınmaz."""
        n = Not("zaten_var", _(
            "{atif}: «{ad}» {sutun} için ek metin («{x}») hücredeki metnin içinde geçtiği için "
            "eklenmedi; farklı bir şartsa satırı kontrol edin.")
            .format(atif=m.atif or _("Sipariş kararı"), ad=self.ad(s.kontrol),
                    sutun=_(_SATIR_ADI[sutun]), x=x))
        if n not in self.notlar:          # devam satırları / TUM_SATIRLAR: bir kez
            self.notlar.append(n)

    def _hucreler(self, bi, si, kararlar, ad):
        satirlar = self.bolumler[bi][2]
        devam = []
        j = si + 1
        while j < len(satirlar) and _devam_mi(satirlar[si], satirlar[j]):
            devam.append(j)
            j += 1
        if any(sutun == "kabul" and kazanan for sutun, kazanan, __ in kararlar):
            ek_atiflar, kayip = [], []
            for j in reversed(devam):                  # C6: yerine geçen değer tüm kalemler için
                tam, gomulu = _atif_topla(satirlar[j].kabul)
                ek_atiflar[:0], kayip[:0] = tam, gomulu
                del satirlar[j]
            s, k = self._satira(satirlar[si], kararlar, ek_atiflar)
            satirlar[si] = dataclasses.replace(s, karakteristik=_KALEM_EKI.sub("", s.karakteristik))
            kayip = list(dict.fromkeys(k + kayip))
            if kayip:
                ilk = next(m for sutun, kaz, __ in kararlar if sutun == "kabul" for m, __ in kaz)
                self.notlar.append(Not("atif_kaybi", _(
                    "{atif}: «{ad}» standart kabul metnindeki atıflar ({x}) yerine geçen metinle "
                    "kalktı; standart metin önizlemede görünür.")
                    .format(atif=ilk.atif or _("Sipariş kararı"), ad=ad, x="; ".join(kayip))))
            return
        # Y-1 (kullanıcı kararı 2026-12-09): kalite başına devam satırı (karakteristiği boş) satıra
        # özel hücreleri (frekans, kayıt, denetim) ilk kalite satırıyla aynı alır; ilk satırda bir kez
        # yazılan sütunlar (karakteristik, sorumlu, genel kabul metni) tekrarlanmaz (V-KP-90)
        kalite = [k for k in kararlar if k[0] not in KALITE_DEVAM_HARIC]
        for j in [si] + devam:
            k = kararlar if j == si or satirlar[j].karakteristik else kalite
            if k:
                satirlar[j] = self._satira(satirlar[j], k)[0]

    def _uygulanmaz(self, kontrol, ms):
        gerekce = "; ".join(dict.fromkeys(
            x for x in (self.metin(m.madde["gerekce"], m, "gerekce") for m in ms) if x))
        if not gerekce:
            raise UygulamaHatasi(_("{atif}: uygulanmaz maddesinin gerekçesi boş.")
                                 .format(atif=ms[0].atif))
        iz = tuple(Iz(m.etiket, m.kaynak, "", "uygulanmaz") for m in ms)
        for b in self.bolumler:
            b[2] = [dataclasses.replace(s, uygulanmaz=gerekce, izler=s.izler + iz)
                    if s.kontrol == kontrol else s for s in b[2]]

    def _yeni_bolum(self, bi, ms):
        for m in ms:
            baslik = self.metin(m.madde["yeni_bolum"], m, "yeni_bolum")
            hedef = next((b for b in self.bolumler
                          if b[0].startswith("Y") and tr_fold(b[1]) == tr_fold(baslik)), None)
            if hedef is None:
                self._yeni += 1
                hedef = [f"Y{self._yeni}", baslik, []]
                k = bi + 1
                while k < len(self.bolumler) and self.bolumler[k][0].startswith("Y"):
                    k += 1
                self.bolumler.insert(k, hedef)
            hedef[2].append(self._ek_satir(m, f"{hedef[0]}.{len(hedef[2]) + 1}"))

    def _ek_satir(self, m, no):
        t = {a: self.metin(m.madde["satir"][a], m, a) for a in SATIR_ALANLARI}
        return Satir(no=no, aktivite=t["aktivite"], spec=m.etiket, sorumlu=t["sorumlu"],
                     karakteristik=t["karakteristik"], frekans=t["frekans"], kayit=t["kayit"],
                     denetim=Denetim(t["denetim"]), kabul=(Metin(t["kabul"]), Metin(m.atif)),
                     kontrol=m.madde["kontrol"], izler=(Iz(m.etiket, m.kaynak, "", "yeni_satir"),))


def uygula(dokuman, secim, kayitlar, siparis_ozel=()):
    """dokuman: olustur çıktısı. secim: sipariş kaydının "sartnameler" listesi. kayitlar: şartname
    kayıt id → kayıt (aynı ailenin diğer revizyonları dahil). siparis_ozel: sipariş kaydının
    "siparis_ozel" listesi. Boş seçim ve boş siparis_ozel → dokuman aynen döner. Mandrel cevapları
    (V-K-2b) olustur'un işidir; burada süzülür."""
    siparis_ozel = [o for o in siparis_ozel if o.get("sutun") != MANDREL_SUTUN]
    ayar = DK.ayar_oku(siparis_ozel)         # sipariş geneli denetim ayarı (V-3P-1 d, V-3P-6)
    siparis_ozel = [o for o in siparis_ozel if o.get("sutun") != DK.AYAR_SUTUN]
    sayisal_kararlar = [o for o in siparis_ozel if o.get("sutun") == SAYISAL_SUTUN]
    if not secim and not siparis_ozel and ayar is None:
        return dokuman
    dil = dokuman.dil
    secilen = _secim_dogrula(secim, kayitlar)
    n0 = len(dokuman.sartnameler)
    sartnameler, maddeler = list(dokuman.sartnameler), []
    for i, (sid, k, gruplar) in enumerate(secilen, 1):
        sartnameler.append(Sartname(n0 + i, _sartname_metni(k)))
        etiket = sartname_etiketi(n0 + i, dil)
        grup_idleri = [g["id"] for g in k["gruplar"]]
        for m in k["maddeler"]:
            try:                           # kayıt elle bozulmuşsa sessiz atlama yok (DÜŞÜK-2)
                madde_dogrula(m, grup_idleri, tam=True)
            except SartnameHatasi as e:
                raise UygulamaHatasi(f"{k['ad']}: {e}") from None
            if m["grup"] and m["grup"] not in gruplar:
                continue
            maddeler.append(_M(KATMAN[k["tur"]], sid, etiket, m))
    sayisal_ozel = set()
    for o in siparis_ozel:
        if o.get("sutun") == SAYISAL_SUTUN:
            # kendi değeri (5c-4 §2.4; kriter başına bir iz); madde seçimi o maddenin iziyle görünür
            if "madde" not in o["deger"] and (o["kontrol"], o["kriter"]) not in sayisal_ozel:
                sayisal_ozel.add((o["kontrol"], o["kriter"]))
                maddeler.append(_M(SIPARIS, None, "", {
                    "id": "", "kontrol": o["kontrol"], "grup": "", "kaynak": "", "tur": "sayisal",
                    "kriter": o["kriter"]}))
        elif o.get("madde") is None and "satir" not in o:
            maddeler.append(_M(SIPARIS, None, "", {
                "id": "", "kontrol": o["kontrol"], "grup": "", "kaynak": "", "tur": "metin",
                "sutun": o["sutun"], "metin": o["metin"]}))
    is_ = _Is(dokuman, siparis_ozel)
    sayisal_notlar = []
    if sayisal_kararlar or any(m.madde["tur"] == "sayisal" for m in maddeler):
        is_.sayisal, sayisal_notlar = _sayisal_dogrula(dokuman, secim, kayitlar, siparis_ozel, n0)
    var = {s.kontrol for b in dokuman.bolumler for s in b.satirlar}

    def hedef(m):
        k = m.madde["kontrol"]
        if (k not in var and m.madde["tur"] != "uygulanmaz" and m.katman != SIPARIS
                and YEDEK_SATIR.get(k) in var):          # sipariş kararı taşınmaz (doğrulama O-2)
            return YEDEK_SATIR[k]
        return k
    gruplar = {}
    for m in maddeler:
        gruplar.setdefault(hedef(m), []).append(m)
    for kontrol, ms in gruplar.items():
        is_.uygula(ms, kontrol)
    kp_sutun = ayar is not None and ayar[2] and dokuman.format == "KP"
    if ayar is not None and (dokuman.format == "ITP" or kp_sutun):   # KP'de sütunlar eklenmedikçe yok
        is_.denetim_varsayilan(ayar[0], ayar[1])
    if dokuman.format == "KP" and not kp_sutun and ayar is not None and (ayar[0] or ayar[1]):
        is_.notlar.append(Not("uyari", _(
            "Sipariş geneli 3rd Party / müşteri denetim kodu verilmiş, ancak bu Kalite Planı'nda "
            "denetim sütunları eklenmemiş; Excel'e yansımaz. «Denetim kodları…» ile sütunları ekleyin.")))
    hedefliler = [o for o in siparis_ozel if o.get("madde") is None and "satir" in o]
    is_.hedefli_uygula(hedefliler)
    if (dokuman.format == "KP" and not kp_sutun
            and any(o["sutun"] == "denetim_musteri" and not o.get("yok") for o in hedefliler)):
        is_.notlar.append(Not("uyari", _(
            "Sipariş düzeltmesi: müşteri denetimi kodu verilmiş, ancak bu Kalite Planı'nda müşteri "
            "denetimi sütunu eklenmemiş; Excel'e yansımaz. «Denetim kodları…» ile sütunları ekleyin.")))
    for o in siparis_ozel:     # doğrulama O-2b: başka şablonda yedek satır çelişkisiyle verilen karar
        if o.get("madde") is None and any(k in var for k in o.get("tasinan", ())):
            is_.notlar.append(Not("uyari", _(
                "Sipariş kararı: «{ad}» / {sutun} kararı başka şablonda «{diger}» maddeleriyle "
                "birlikte verildi; bu dokümanda doğru satırda olduğunu kontrol edin.")
                .format(ad=is_.ad(o["kontrol"]), sutun=_(_SATIR_ADI.get(o["sutun"], o["sutun"])),
                        diger=", ".join(is_.ad(k) for k in o["tasinan"]))))
    return dataclasses.replace(
        dokuman, sartnameler=tuple(sartnameler), bolumler=is_.sonuc(),
        kp_denetim_sutunlari=bool(kp_sutun),
        notlar=dokuman.notlar + tuple(_yeni_rev_notlari(secilen, kayitlar)) + tuple(sayisal_notlar)
        + tuple(is_.notlar))


def _sayisal_dogrula(dokuman, secim, kayitlar, siparis_ozel, n0):
    """5c-4b: sayısal çözüm standart sonuçlardan yeniden hesaplanır; dokümanın sonuçları aynı değilse
    olustur sayısal kancasız çağrılmış demektir (program hatası; sessiz eksik değer yok). Döner:
    ({madde anahtarı: [(kalem no, SartnameDegeri)]}, notlar)."""
    from app.itp import sayisal
    from app.itp.olustur import _hesapla
    beklenen, notlar = sayisal.coz(dokuman.kalemler, tuple(_hesapla(k) for k in dokuman.kalemler),
                                   secim, kayitlar, siparis_ozel, dokuman.dil, n0)
    if beklenen != tuple(dokuman.sonuclar):
        raise UygulamaHatasi(_("Sayısal şartname değerleri dokümana uygulanmamış (olustur sayısal "
                               "kancasız çağrıldı). Bu bir program hatasıdır, lütfen bildirin."))
    out = {}
    for k, r in zip(dokuman.kalemler, beklenen):
        for sd in r.sartname_degerleri:
            out.setdefault(sd.madde or ("siparis", sd.kriter), []).append((k.no, sd))
    return out, notlar
