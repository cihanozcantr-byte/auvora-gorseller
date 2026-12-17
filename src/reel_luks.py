"""'luks' stili: tam ekran sinematik foto, yavas zoom/kaydirma, sirali yazi animasyonu,
altin cizgi, muzik. Sade ve luks."""
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from ortak import KOK, tl
from reel_uret import (W, H, FPS, ALTIN, SIYAH, FILDISI, yazi, aralikli, sar, foto_yukle,
                       bulanik_arka, seg, ease)
from muzik import muzik_dosyasi


def kapla(im, zoom_oran):
    """Foto portre/dikeyse tam kapla; yatay ise bulanik arka plan + genis kutu."""
    oran = im.width / im.height
    if oran <= 0.85:
        s = max(W / im.width, H / im.height)
        b = im.resize((int(im.width * s) + 2, int(im.height * s) + 2), Image.LANCZOS)
        return b
    # yatay/kare: bulanik arka + one cikan foto (genislik 1080)
    arka = bulanik_arka(im)
    s = W / im.width
    on = im.resize((W, int(im.height * s)), Image.LANCZOS)
    # ust/alt kenarlari yumusat
    maske = np.ones((on.height, 1))
    f = min(90, on.height // 4)
    maske[:f, 0] = np.linspace(0, 1, f)
    maske[-f:, 0] = np.linspace(1, 0, f)
    m = Image.fromarray((np.broadcast_to(maske, (on.height, W)) * 255).astype("uint8"), "L")
    arka.paste(on, (0, (H - on.height) // 2 - 60), m)
    return arka


def kare_al(taban, ilerleme, yon):
    """taban buyuk resimden, zoom+kaydirma ile WxH kare keser."""
    z = 1.0 + 0.12 * ease(ilerleme)
    cw, ch = W / z, H / z
    # kayma: yavasca yukari/yana
    cx = taban.width / 2 + yon[0] * 40 * (ilerleme - 0.5)
    cy = taban.height / 2 + yon[1] * 60 * (ilerleme - 0.5)
    x0 = min(max(cx - cw / 2, 0), taban.width - cw)
    y0 = min(max(cy - ch / 2, 0), taban.height - ch)
    return taban.resize((W, H), Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))


def vinyet():
    """Alt ve ustte yumusak karartma + hafif genel vinyet (RGBA)."""
    y = np.arange(H)[:, None] / H
    alt = np.clip((y - 0.52) / 0.48, 0, 1) ** 1.6 * 0.88
    ust = np.clip((0.2 - y) / 0.2, 0, 1) ** 1.5 * 0.55
    a = np.clip(alt + ust, 0, 1) * np.ones((1, W))
    xs = (np.arange(W)[None, :] / W - 0.5) * 2
    ys = (np.arange(H)[:, None] / H - 0.5) * 2
    v = np.clip((xs ** 2 + ys ** 2 - 0.55) / 1.2, 0, 1) * 0.35
    a = np.clip(a + v, 0, 1)
    arr = np.zeros((H, W, 4), dtype=np.uint8)
    arr[..., 3] = (a * 255).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def metin_katmani(cizim):
    k = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(k)
    cizim(d, k)
    return k


def hazirla_katmanlar(urun, logo):
    ad, fiyat = urun["ad"], tl(urun["fiyat"])
    kat = (urun.get("kategori") or "").upper()
    kat = "" if kat == "GENEL" else kat
    fn_ad = yazi(70)
    tmp = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    satirlar = sar(tmp, ad, fn_ad, 880)
    y_ad = 1500
    katmanlar = {}

    def kategori(d, k):
        if kat:
            aralikli(d, (W // 2, 1388), kat, yazi(30), ALTIN, 10)
    katmanlar["kategori"] = metin_katmani(kategori)

    def adlar(d, k):
        y = y_ad
        for s in satirlar:
            d.text((W // 2, y), s, font=fn_ad, fill=FILDISI, anchor="ma")
            y += 88
    katmanlar["ad"] = metin_katmani(adlar)
    y_fiyat = y_ad + len(satirlar) * 88 + 34

    def fiyat_(d, k):
        d.text((W // 2, y_fiyat), fiyat, font=yazi(84, "Bold"), fill=ALTIN, anchor="ma")
    katmanlar["fiyat"] = metin_katmani(fiyat_)
    lg = logo.resize((190, 190), Image.LANCZOS)
    kl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    kl.paste(lg, ((W - 190) // 2, 50), lg)
    katmanlar["logo"] = kl
    katmanlar["cizgi_y"] = y_ad - 22
    return katmanlar


def alfa(img, a):
    if a >= 0.999:
        return img
    c = img.copy()
    c.putalpha(img.split()[3].point(lambda v: int(v * a)))
    return c


def kaydir(img, dy):
    if dy == 0:
        return img
    c = Image.new("RGBA", img.size, (0, 0, 0, 0))
    c.paste(img, (0, int(dy)))
    return c


def kapanis(logo, slogan, cta):
    t = Image.new("RGB", (W, H), SIYAH)
    d = ImageDraw.Draw(t)
    s = 820
    lg = logo.resize((s, s), Image.LANCZOS)
    t.paste(lg, ((W - s) // 2, 340), lg)
    d.line([(W // 2 - 140, 1290), (W // 2 + 140, 1290)], fill=ALTIN, width=2)
    aralikli(d, (W // 2, 1330), slogan.upper(), yazi(34), ALTIN, 9)
    d.text((W // 2, 1470), cta, font=yazi(42), fill=FILDISI, anchor="ma")
    return t


def reel_luks(fotolar, urun, cikis, slogan="A Little More Depth.", ana_sure=9.0,
              kapanis_sure=3.0, cta="Sipariş için profildeki bağlantı"):
    fotolar = [Path(f) for f in fotolar][:3]
    if not fotolar:
        raise ValueError("En az bir fotograf gerekli")
    cikis = Path(cikis)
    cikis.parent.mkdir(parents=True, exist_ok=True)
    logo = Image.open(KOK / "brand" / "logo_siyah.png").convert("RGBA")
    taban = [kapla(foto_yukle(f), 1.0) for f in fotolar]
    n = len(taban)
    CAPRAZ = 0.9
    L = (ana_sure + (n - 1) * CAPRAZ) / n
    yonler = [(1, -1), (-1, 1), (1, 1)]
    vin = vinyet()
    kt = hazirla_katmanlar(urun, logo)
    son = kapanis(logo, slogan, cta)
    toplam = ana_sure + kapanis_sure
    kare_say = int(toplam * FPS)

    tmpd = tempfile.mkdtemp()
    muz, kendi = muzik_dosyasi(toplam, Path(tmpd) / "muzik.wav")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(muz),
           "-af", f"afade=t=in:st=0:d=0.8,afade=t=out:st={toplam - 2.0}:d=2.0,loudnorm=I=-18:TP=-2:LRA=7",
           "-t", f"{toplam}",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-movflags", "+faststart", str(cikis)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cizgi_y = kt["cizgi_y"]
    for i in range(kare_say):
        t = i / FPS
        tt = min(t, ana_sure)
        akt = []
        for k in range(n):
            bas = k * (L - CAPRAZ)
            if bas - 1e-6 <= tt <= bas + L + 1e-6:
                akt.append((k, (tt - bas) / L, bas))
        k0, i0, b0 = akt[0]
        kare = kare_al(taban[k0], i0, yonler[k0 % 3])
        if len(akt) > 1:
            k1, i1, b1 = akt[1]
            kare = Image.blend(kare, kare_al(taban[k1], i1, yonler[k1 % 3]), seg(tt, b1, b1 + CAPRAZ))
        kare = kare.convert("RGBA")
        kare.alpha_composite(vin)
        # sirali giris: logo -> cizgi -> kategori -> ad -> fiyat
        kare.alpha_composite(alfa(kt["logo"], seg(t, 0.4, 1.2)))
        cz = seg(t, 0.9, 1.7)
        if cz > 0:
            d = ImageDraw.Draw(kare)
            yarim = int(110 * cz)
            d.line([(W // 2 - yarim, cizgi_y), (W // 2 + yarim, cizgi_y)], fill=ALTIN + (255,), width=2)
        for ad_, a0, a1 in (("kategori", 1.1, 1.8), ("ad", 1.4, 2.3), ("fiyat", 2.0, 2.9)):
            a = seg(t, a0, a1)
            if a > 0:
                kare.alpha_composite(kaydir(alfa(kt[ad_], a), (1 - a) * 28))
        kare = kare.convert("RGB")
        gec = seg(t, ana_sure - 0.5, ana_sure + 0.5)
        if gec > 0:
            kare = Image.blend(kare, son, gec)
        ac = 1 - seg(t, 0.0, 0.6)
        if ac > 0:
            kare = Image.blend(kare, Image.new("RGB", (W, H), SIYAH), ac)
        p.stdin.write(kare.tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg hata verdi")
    return cikis
