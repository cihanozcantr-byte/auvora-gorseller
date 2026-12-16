"""Shopier magaza sayfasindaki yeni urunleri urunler.csv'ye ekler (en iyi caba; sayfa yapisi degisirse sessizce atlar)."""
import re
import sys
from pathlib import Path
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ortak import ayar, bugun, csv_oku, csv_yaz, URUN_CSV, URUN_ALANLAR

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
KATEGORI = [("şort", "Şort"), ("rolex", "Saat"), ("saat", "Saat"), ("takım", "Takım"), ("hoodie", "Sweat"), ("sweat", "Sweat"),
            ("rimowa", "Valiz"), ("valiz", "Valiz"), ("çanta", "Çanta")]


def tahmin(ad):
    k = ad.lower()
    for anahtar, kat in KATEGORI:
        if anahtar in k:
            return kat
    return "Genel"


def temizle(ad):
    kel = ad.split()
    n = len(kel)
    if n >= 2 and n % 2 == 0 and kel[: n // 2] == kel[n // 2:]:
        kel = kel[: n // 2]
    return " ".join(kel).strip()


def ana():
    cfg = ayar()
    try:
        html = requests.get(cfg["magaza_linki"], headers=UA, timeout=30).text
    except Exception as e:
        print("Magaza sayfasi okunamadi, atlaniyor:", e)
        return
    mevcut = {u["kod"] for u in csv_oku(URUN_CSV)}
    satirlar = csv_oku(URUN_CSV)
    yeni = 0
    for kod, ic in re.findall(r'href="(?:https?://www\.shopier\.com)?/Auvora/(\d{6,})"[^>]*>(.*?)</a>', html, flags=re.S):
        if kod in mevcut:
            continue
        metin = re.sub(r"<[^>]+>", " ", ic)
        metin = re.sub(r"\s+", " ", metin).strip()
        fy = re.search(r"([\d\.]+)\s*TL", metin)
        if not fy:
            continue
        ad = temizle(metin[: fy.start()].replace("Son ürün", "").strip())
        if not ad:
            continue
        satirlar.append({"kod": kod, "ad": ad, "fiyat": fy.group(1).replace(".", ""), "kategori": tahmin(ad),
                         "link": f"https://www.shopier.com/Auvora/{kod}", "aktif": "evet",
                         "son_paylasim": "", "eklenme": bugun().isoformat()})
        mevcut.add(kod)
        yeni += 1
        print("Yeni urun eklendi:", kod, ad)
    if yeni:
        csv_yaz(URUN_CSV, satirlar, URUN_ALANLAR)
    print(f"{yeni} yeni urun bulundu.")


if __name__ == "__main__":
    ana()
