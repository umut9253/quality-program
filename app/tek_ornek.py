# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""Masaüstü programın tek örnek kilidi (kullanıcı kararı 2026-11-23, Antigravity A-O1).

Aynı bilgisayarda ikinci bir masaüstü örneği veritabanını hiç açmadan çıkar. Kilit dosyası
veritabanı klasöründedir (data/kalite.lock). Çökmeden kalan bayat kilit kendiliğinden temizlenir
(QLockFile: kilidi tutan işlem yoksa kilit düşer). Tablet sunucusu (app/sunucu.py) ayrı bir
işlemdir ve bu kilidi KULLANMAZ: yalnız main.py çağırır.
"""
import os

from PySide6.QtCore import QLockFile

from app import database

KILIT_ADI = "kalite.lock"
_BASARISIZ = QLockFile.LockError.LockFailedError   # başka işlem tutuyor


def kilit_yolu(klasor=None):
    """Kilit dosyasının yolu; klasör verilmezse veritabanı klasörü (testler klasör verir)."""
    return os.path.join(klasor if klasor is not None else database.DATA_DIR, KILIT_ADI)


def kilit_al(klasor=None):
    """Kilidi almaya çalışır. Döner: alınırsa QLockFile (programın ömrü boyunca tutulmalı),
    başka örnek tutuyorsa None. Klasör yoksa oluşturulur (veritabanı henüz açılmamış olabilir).
    Kilit dosyası yazılamıyorsa (yetki yok vb.) "zaten açık" denmez: OSError atılır."""
    yol = kilit_yolu(klasor)
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    kilit = QLockFile(yol)
    # Qt belgesi: uzun süre tutulan kilitlerde yaş sınırıyla bayatlatma kapatılır (varsayılan 30 sn:
    # kilit dosyası bu süreden eskiyse, sahibi yaşasa bile bayat sayılıp çalınabilir). 0 = yalnız
    # kilidi tutan işlem ölmüşse (PID yok) bayat; masaüstü programı saatlerce açık kalır.
    kilit.setStaleLockTime(0)
    if kilit.tryLock(0):
        return kilit
    if kilit.error() == _BASARISIZ:
        return None
    raise OSError(f"Tek örnek kilit dosyası alınamadı ({yol}): {kilit.error().name}")
