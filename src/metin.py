"""Aciklama ve etiket uretimi."""
import random
from ortak import tl


def aciklama_olustur(urun, cfg, tohum):
    """urun: urunler.csv satiri; tohum: gun sayisi (her gun farkli ama tekrarlanabilir)."""
    rnd = random.Random(tohum)
    kanca = rnd.choice(cfg["kancalar"])
    govde = f"{urun['ad']}\n{tl(urun['fiyat'])}"
    cta = f"Sipariş ve detaylar için profilimizdeki bağlantıya tıklayın.\n🔗 {cfg['magaza_linki']}"
    genel = list(cfg["etiketler"]["genel"])
    kat = cfg["etiketler"]["kategori"].get(urun.get("kategori", ""), cfg["etiketler"]["kategori"]["Genel"])
    rnd.shuffle(genel)
    etiketler = ["#auvora"] + [e for e in genel if e != "#auvora"][:6] + list(kat)
    # tekrarlari at, en fazla 12 etiket
    gorulen, temiz = set(), []
    for e in etiketler:
        if e not in gorulen:
            gorulen.add(e)
            temiz.append(e)
    return f"{kanca}\n\n{govde}\n\n{cta}\n\n{' '.join(temiz[:12])}"[:2150]
