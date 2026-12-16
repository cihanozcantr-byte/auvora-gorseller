"""Urun fotograflari yoksa Shopier urun sayfasindan indirmeyi dener (en iyi caba)."""
import os
import re
import io
import requests
from PIL import Image
from ortak import KOK

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
FOTO_KLASOR = KOK / "urunler"


def mevcut_fotolar(kod):
    k = FOTO_KLASOR / str(kod)
    if not k.exists():
        return []
    return sorted([p for p in k.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")])


def sayfadan_adaylar(link):
    r = requests.get(link, headers=UA, timeout=30)
    r.raise_for_status()
    html = r.text
    adaylar = re.findall(r'https://cdn\.shopier\.app/[^"\'\s<>)\\]+?\.(?:jpg|jpeg|png|webp)', html, flags=re.I)
    og = re.findall(r'property=["\']og:image["\']\s+content=["\']([^"\']+)', html, flags=re.I)
    tum = og + adaylar
    gorulen, temiz = set(), []
    for u in tum:
        # logo, banner gibi urun olmayanlari ele
        if any(x in u for x in ("/logo_", "/banner", "/avatar")):
            continue
        anahtar = u.split("/")[-1]
        if anahtar not in gorulen:
            gorulen.add(anahtar)
            temiz.append(u)
    return temiz[:4]


def liste_adaylari(kod):
    """Shopier sayfasi GitHub sunucularina kapaliysa: urunler/foto_listesi.txt (kod hash1,hash2)."""
    try:
        satirlar = (FOTO_KLASOR / "foto_listesi.txt").read_text(encoding="utf-8").splitlines()
    except Exception:
        return []
    for s in satirlar:
        p = s.split()
        if len(p) == 2 and p[0] == str(kod):
            return ["https://cdn.shopier.app/pictures_large/Auvora_%s.webp" % h for h in p[1].split(",")]
    return []


def indir(kod, link, azami=3):
    if mevcut_fotolar(kod):
        return True
    if not link or os.environ.get("FOTO_INDIR_KAPALI"):
        return False
    adaylar = []
    try:
        adaylar = sayfadan_adaylar(link)
    except Exception as e:
        print(f"  [{kod}] sayfa okunamadi: {e}")
    if not adaylar:
        adaylar = liste_adaylari(kod)
        if not adaylar:
            return False
    klasor = FOTO_KLASOR / str(kod)
    klasor.mkdir(parents=True, exist_ok=True)
    sayac = 0
    for u in adaylar:
        try:
            veri = requests.get(u, headers=UA, timeout=30).content
            im = Image.open(io.BytesIO(veri)).convert("RGB")
            if min(im.size) < 500:
                continue
            sayac += 1
            im.save(klasor / f"{sayac}.jpg", quality=92)
            if sayac >= azami:
                break
        except Exception as e:
            print(f"  [{kod}] foto indirilemedi: {e}")
    print(f"  [{kod}] {sayac} fotograf indirildi")
    return sayac > 0
