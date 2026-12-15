# -*- coding: utf-8 -*-
# © 2026 Umut Can Hocaoğlu. Tüm hakları saklıdır / All rights reserved.
"""2026-12-15 (kullanıcı kararı): «Manuel Kontrol» rozeti turuncu; sarı «Güncelleme Var» (tablet) ve
kırmızı «Kontrol Hatası»ndan ayrılır. Tablet + masaüstü, iki tema."""
import re
from pathlib import Path

from app.theme import _STATUS

WEB = Path(__file__).resolve().parent.parent / "tablet" / "web"


def test_masaustu_manuel_turuncu_ve_digerlerinden_ayri():
    for tema, (zemin, yazi) in (("dark", ("#5a2a0c", "#fdba74")), ("light", ("#ffedd5", "#c2410c"))):
        std = _STATUS[tema]["std"]
        assert std["manuel"][1:] == (zemin, yazi)
        assert std["manuel"][1:] != std["hata"][1:] and std["manuel"][1:] != std["guncelleme"][1:]


def test_tablet_manuel_turuncu_sinifi():
    js = (WEB / "app.js").read_text(encoding="utf-8")
    css = (WEB / "style.css").read_text(encoding="utf-8")
    assert re.search(r'manuel: \[N_\("Manuel Kontrol"\), "turuncu"\]', js)
    assert "--turuncu: #f97316" in css
    assert re.search(r"\.rozet\.turuncu \{[^}]*color: var\(--turuncu\)", css)
