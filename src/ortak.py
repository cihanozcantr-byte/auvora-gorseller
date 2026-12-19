"""Ortak yardimcilar: yollar, ayarlar, CSV, gunluk."""
import csv, json, datetime, zoneinfo
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
TZ = zoneinfo.ZoneInfo("Europe/Istanbul")
LOG = KOK / "veri" / "paylasim_log.csv"
LOG_ALANLAR = ["tarih", "saat", "tur", "stil", "urun_kodu", "ig_media_id", "permalink", "baslik", "durum"]
URUN_CSV = KOK / "urunler" / "urunler.csv"
URUN_ALANLAR = ["kod", "ad", "fiyat", "kategori", "link", "aktif", "son_paylasim", "eklenme"]
TAKVIM_CSV = KOK / "takvim" / "takvim.csv"
TAKVIM_ALANLAR = ["tarih", "tur", "medya", "aciklama", "durum"]


def ayar():
    with open(KOK / "config.json", encoding="utf-8") as f:
        return json.load(f)


def simdi():
    return datetime.datetime.now(TZ)


def bugun():
    return simdi().date()


def csv_oku(yol):
    yol = Path(yol)
    if not yol.exists():
        return []
    with open(yol, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def csv_yaz(yol, satirlar, alanlar):
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    with open(yol, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=alanlar, extrasaction="ignore")
        w.writeheader()
        for s in satirlar:
            w.writerow({a: s.get(a, "") for a in alanlar})


def log_ekle(satir):
    satirlar = csv_oku(LOG)
    satirlar.append(satir)
    csv_yaz(LOG, satirlar, LOG_ALANLAR)


def bugun_paylasildi_mi():
    t = bugun().isoformat()
    return any(s.get("tarih") == t and s.get("durum") == "paylasildi" for s in csv_oku(LOG))


def tl(fiyat):
    """4500 -> '4.500 TL'"""
    try:
        n = int(float(str(fiyat).replace(".", "").replace(",", ".")))
        return f"{n:,}".replace(",", ".") + " TL"
    except Exception:
        return str(fiyat)


def tr_buyuk(metin):
    """Turkce-guvenli buyuk harf: i->İ, ı->I (Python .upper() i harfini I yapar, bu yanlistir)."""
    return (metin or "").replace("i", "İ").replace("ı", "I").upper()
