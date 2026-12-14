# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Excel aktarımını arayüz iş parçacığının dışında yürüten küçük yardımcı (kod partisi D).

İş parçacığı yalnız `yaz(dokuman, yol, firma)` çağırır; arayüz nesnesine dokunmaz. Veri arayüz
iş parçacığında hazırlanıp (kopyalanıp) buraya verilir. Sonuç (ya da istisna) iş parçacığında
saklanır; `tamam(sonuc, hata)` ana iş parçacığında BİR KEZ çağrılır: ya `finished` sinyaliyle
(kuyruklu bağlantı; alıcı ana iş parçacığında yaşayan küçük QObject) ya da `isleri_bekle` ile
(program kapanırken olay döngüsü artık dönmez; sonuç yine kayda geçer). Sonucu sayfa değil
`tamam` işler: sayfa yok edilse de kayıt yazılır. Yalnız QThread / QObject / sinyal kullanılır
(PySide6'ya taşımada değişiklik gerekmez)."""
from PySide6.QtCore import QCoreApplication, QObject, QThread

from .dil import _


class ExcelIsParcacigi(QThread):
    def __init__(self, yaz, dokuman, yol, firma, tamam):
        super().__init__()
        self._yaz, self._dokuman, self._yol, self._firma = yaz, dokuman, yol, firma
        self._tamam = tamam
        self.sonuc = self.hata = None
        self._alici = _Alici(self)               # ana iş parçacığında oluşur ve yaşar
        self.finished.connect(self._alici.bitti)

    def run(self):
        try:
            self.sonuc = self._yaz(self._dokuman, self._yol, self._firma)
        except Exception as e:                   # noqa: BLE001 — arayüzde gösterilir
            self.hata = e


class _Alici(QObject):
    def __init__(self, t):
        super().__init__()
        self._t = t

    def bitti(self):
        _sonlandir(self._t)


_calisanlar = set()
_kapanis_bagli = False


def _sonlandir(t):
    """Ana iş parçacığında: sonucu bir kez bildirir, sonra iş parçacığını serbest bırakır.
    `finished` run() bitmeden hemen önce yayılır; wait() tamamen bittiğini garanti eder (D-1).
    İkinci çağrı (isleri_bekle'den sonra geciken sinyal) hiçbir şey yapmaz."""
    if t not in _calisanlar:
        return
    _calisanlar.discard(t)
    t.wait()
    sonuc, hata = t.sonuc, t.hata
    if sonuc is None and hata is None:   # ne sonuç ne istisna (BaseException vb.): başarı sayılmaz
        hata = RuntimeError(_("Excel yazımı tamamlanmadı; dosya yazılmamış ya da eksik olabilir."))
    try:
        t._tamam(sonuc, hata)
    finally:
        t._alici.deleteLater()
        t.deleteLater()


def baslat(yaz, dokuman, yol, firma, tamam):
    """İş parçacığını kurar (çağıran hemen `start()` eder). tamam(sonuc, hata) ana iş parçacığında
    bir kez çağrılır."""
    global _kapanis_bagli
    if not _kapanis_bagli:
        app = QCoreApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(isleri_bekle)
            _kapanis_bagli = True
    t = ExcelIsParcacigi(yaz, dokuman, yol, firma, tamam)
    _calisanlar.add(t)
    return t


def isleri_bekle():
    """Çalışan tüm aktarımların bitmesini bekler ve sonuçlarını işler (program kapanırken / testler)."""
    for t in list(_calisanlar):
        _sonlandir(t)
