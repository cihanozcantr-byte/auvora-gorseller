"""Reel icin telifsiz, sakin 'luks' ambient muzik (numpy ile sentezlenir, dis dosya gerekmez).

Kendi muziginizi kullanmak icin: muzik/ klasorune .mp3/.m4a/.wav koyun; varsa onlardan biri
(gunun tarihine gore) secilir ve sentez kullanilmaz. Muzigin telif hakki size ait olmali.
"""
import hashlib
import wave
from datetime import date
from pathlib import Path

import numpy as np

from ortak import KOK

SR = 44100

# Dolgun, sakin akor dongusu (Hz): Am9 - Fmaj7 - Cadd9 - G6
AKORLAR = [
    [110.00, 164.81, 220.00, 261.63, 329.63, 493.88],
    [87.31, 130.81, 174.61, 220.00, 261.63, 329.63],
    [130.81, 196.00, 261.63, 329.63, 392.00, 587.33],
    [98.00, 146.83, 196.00, 246.94, 293.66, 329.63],
]
ZIL_NOTALARI = [523.25, 587.33, 659.25, 783.99, 880.00, 987.77]


def _pad(sure, akor_sure):
    n = int(sure * SR)
    t = np.arange(n) / SR
    cikis = np.zeros(n)
    adet = int(np.ceil(sure / akor_sure)) + 1
    for i in range(adet):
        bas = i * akor_sure
        akor = AKORLAR[i % len(AKORLAR)]
        # her akor kendi zarfiyla, komsu akorla yumusak kesisir
        z = np.clip((t - bas) / 1.8, 0, 1) * np.clip((bas + akor_sure + 1.8 - t) / 1.8, 0, 1)
        z = z * z * (3 - 2 * z)
        ses = np.zeros(n)
        for j, f in enumerate(akor):
            for det in (-0.35, 0.0, 0.35):
                ff = f * (1 + det * 0.004)
                faz = 2 * np.pi * np.random.RandomState(i * 31 + j).rand()
                ses += np.sin(2 * np.pi * ff * t + faz) / (1 + j * 0.15)
                ses += 0.25 * np.sin(2 * np.pi * 2 * ff * t + faz) / (1 + j * 0.15)
        cikis += ses * z
    # yavas tremolo
    cikis *= 0.85 + 0.15 * np.sin(2 * np.pi * 0.11 * t)
    return cikis / np.max(np.abs(cikis))


def _zil(sure, tohum):
    """Seyrek, yumusak 'celesta' notalari."""
    n = int(sure * SR)
    cikis = np.zeros(n)
    rs = np.random.RandomState(tohum)
    zaman = 1.2
    while zaman < sure - 1.5:
        f = ZIL_NOTALARI[rs.randint(len(ZIL_NOTALARI))]
        uz = int(2.6 * SR)
        k = np.arange(uz) / SR
        nota = (np.sin(2 * np.pi * f * k) + 0.35 * np.sin(2 * np.pi * 2 * f * k + 0.5)
                + 0.12 * np.sin(2 * np.pi * 3.01 * f * k)) * np.exp(-k * 2.1)
        nota *= np.clip(k / 0.006, 0, 1)
        bas = int(zaman * SR)
        son = min(n, bas + uz)
        cikis[bas:son] += nota[: son - bas] * (0.55 + 0.45 * rs.rand())
        zaman += rs.choice([0.9, 1.35, 1.8, 2.7])
    return cikis / max(1e-9, np.max(np.abs(cikis)))


def _yanki(x, sure=2.4, karisim=0.32, tohum=7):
    rs = np.random.RandomState(tohum)
    n = int(sure * SR)
    imp = rs.randn(n) * np.exp(-np.arange(n) / SR * 2.4)
    imp[0] = 0
    L = len(x) + n
    fx = np.fft.rfft(x, L)
    yan = np.fft.irfft(fx * np.fft.rfft(imp, L), L)[: len(x)]
    yan = yan / max(1e-9, np.max(np.abs(yan)))
    return x * (1 - karisim) + yan * karisim * np.max(np.abs(x))


def sentezle(sure, tohum=1):
    sure = float(sure)
    pad = _pad(sure, 3.4)
    zil = _zil(sure, tohum)
    sol = pad * 0.62 + zil * 0.30
    sag = np.roll(pad, 90) * 0.62 + np.roll(zil, 700) * 0.30
    sol, sag = _yanki(sol, tohum=tohum), _yanki(sag, tohum=tohum + 1)
    ses = np.stack([sol, sag], axis=1)
    n = len(ses)
    t = np.arange(n) / SR
    giris = np.clip(t / 0.8, 0, 1)
    cikis = np.clip((sure - t) / 2.0, 0, 1)
    ses *= (giris * cikis)[:, None]
    ses = ses / np.max(np.abs(ses)) * 0.6
    return ses


def muzik_dosyasi(sure, yol, tarih=None):
    """Muzik dosyasini (wav/mp3...) uretir veya secer; yolunu dondurur."""
    tarih = tarih or date.today()
    klasor = KOK / "muzik"
    kendi = sorted([p for p in klasor.glob("*") if p.suffix.lower() in (".mp3", ".m4a", ".wav", ".aac")]) \
        if klasor.exists() else []
    if kendi:
        return kendi[tarih.toordinal() % len(kendi)], True
    tohum = int(hashlib.md5(tarih.isoformat().encode()).hexdigest()[:6], 16) % 9973
    ses = sentezle(sure, tohum)
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    pcm = (ses * 32767).astype("<i2")
    with wave.open(str(yol), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return yol, False
