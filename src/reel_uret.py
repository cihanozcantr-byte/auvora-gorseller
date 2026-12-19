"""Urun fotograflarindan 9:16 Reel uretir (Pillow + ffmpeg). Uc stil: klasik, cerceve, minimal."""
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps
from ortak import KOK, tl, tr_buyuk

W, H, FPS = 1080, 1920, 30
ALTIN = (198, 166, 106)
SIYAH = (16, 16, 16)
FILDISI = (250, 248, 244)
KOYU = (34, 30, 26)
CAPRAZ = 0.6  # fotograflar arasi gecis suresi (sn)


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def seg(t, a, b):
    return ease((t - a) / (b - a)) if b > a else 1.0


def yazi(boyut, agirlik="SemiBold"):
    f = KOK / "yazi" / "baslik.ttf"
    if f.exists():
        try:
            fnt = ImageFont.truetype(str(f), boyut)
            try:
                fnt.set_variation_by_name(agirlik)
            except Exception:
                pass
            return fnt
        except Exception:
            pass
    for yol in ["/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf"]:
        if Path(yol).exists():
            return ImageFont.truetype(yol, boyut)
    return ImageFont.load_default()


def aralikli(d, xy, metin, fnt, fill, aralik=6, ortala=True):
    toplam = sum(fnt.getlength(c) + aralik for c in metin) - aralik
    x, y = xy
    if ortala:
        x = x - toplam / 2
    for c in metin:
        d.text((x, y), c, font=fnt, fill=fill)
        x += fnt.getlength(c) + aralik
    return toplam


def sar(d, metin, fnt, genislik):
    kelimeler, satirlar, cur = metin.split(), [], ""
    for k in kelimeler:
        deneme = (cur + " " + k).strip()
        if d.textlength(deneme, font=fnt) <= genislik:
            cur = deneme
        else:
            if cur:
                satirlar.append(cur)
            cur = k
    if cur:
        satirlar.append(cur)
    return satirlar[:3]


def foto_yukle(yol):
    im = Image.open(yol)
    im = ImageOps.exif_transpose(im).convert("RGB")
    if max(im.size) > 2400:
        im.thumbnail((2400, 2400))
    return im


def sigdir(im, kutu_w, kutu_h):
    oran = min(kutu_w / im.width, kutu_h / im.height)
    return im.resize((max(1, int(im.width * oran)), max(1, int(im.height * oran))), Image.LANCZOS)


def bulanik_arka(im):
    oran = max(W / im.width, H / im.height)
    b = im.resize((int(im.width * oran) + 1, int(im.height * oran) + 1), Image.BILINEAR)
    x, y = (b.width - W) // 2, (b.height - H) // 2
    b = b.crop((x, y, x + W, y + H)).filter(ImageFilter.GaussianBlur(45))
    return Image.blend(b, Image.new("RGB", (W, H), SIYAH), 0.6)


STIL = {
    #            kutu (x, y, genislik, yukseklik), arka plan
    "klasik": dict(kutu=(0, 170, 1080, 1520), koyu=True),
    "cerceve": dict(kutu=(80, 250, 920, 1250), koyu=True),
    "minimal": dict(kutu=(70, 260, 940, 1150), koyu=False),
}


def sahne_tuval(foto, arka, stil, ilerleme):
    """Bir sahnenin (arka plan + hafif yaklasan foto) tam karesi."""
    ayar = STIL[stil]
    kx, ky, kw, kh = ayar["kutu"]
    tuval = arka.copy() if ayar["koyu"] else Image.new("RGB", (W, H), FILDISI)
    taban = sigdir(foto, kw, kh)
    z = 1.0 + 0.07 * ilerleme
    buyuk = taban.resize((int(taban.width * z), int(taban.height * z)), Image.BILINEAR)
    sx, sy = (buyuk.width - taban.width) // 2, (buyuk.height - taban.height) // 2
    kare = buyuk.crop((sx, sy, sx + taban.width, sy + taban.height))
    px, py = kx + (kw - taban.width) // 2, ky + (kh - taban.height) // 2
    tuval.paste(kare, (px, py))
    return tuval


def katman_olustur(stil, urun, logo_k):
    """Yazi ve sus katmani (RGBA, bir kere cizilir)."""
    kat = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(kat)
    ad = urun["ad"]
    fiyat = tl(urun["fiyat"])
    kategori = tr_buyuk(urun.get("kategori"))
    if stil == "klasik":
        for y in range(1150, H):
            a = int(235 * min(1, (y - 1150) / 420))
            d.line([(0, y), (W, y)], fill=(0, 0, 0, a))
        if kategori and kategori != "GENEL":
            aralikli(d, (W // 2, 1470), kategori, yazi(30), ALTIN, 8)
        fn = yazi(66)
        y = 1530
        for s in sar(d, ad, fn, 920):
            d.text((W // 2, y), s, font=fn, fill=FILDISI, anchor="ma")
            y += 84
        d.text((W // 2, y + 14), fiyat, font=yazi(86, "Bold"), fill=ALTIN, anchor="ma")
        logo = logo_k.resize((150, 150), Image.LANCZOS)
        kat.paste(logo, ((W - 150) // 2, 36), logo)
    elif stil == "cerceve":
        d.rectangle([34, 34, W - 34, H - 34], outline=ALTIN + (255,), width=4)
        d.rectangle([48, 48, W - 48, H - 48], outline=ALTIN + (130,), width=1)
        aralikli(d, (W // 2, 120), "BUGÜNÜN SEÇİMİ", yazi(40), ALTIN, 9)
        d.line([(W // 2 - 90, 190), (W // 2 + 90, 190)], fill=ALTIN + (255,), width=2)
        fn = yazi(62)
        y = 1560
        for s in sar(d, ad, fn, 860):
            d.text((W // 2, y), s, font=fn, fill=FILDISI, anchor="ma")
            y += 80
        d.text((W // 2, y + 16), fiyat, font=yazi(80, "Bold"), fill=ALTIN, anchor="ma")
    else:  # minimal
        logo = logo_k.resize((150, 150), Image.LANCZOS)
        kat.paste(logo, ((W - 150) // 2, 60), logo)
        d.line([(90, 1460), (390, 1460)], fill=ALTIN + (255,), width=3)
        fn = yazi(60)
        y = 1495
        for s in sar(d, ad, fn, 900):
            d.text((90, y), s, font=fn, fill=KOYU + (255,))
            y += 76
        d.text((90, y + 18), fiyat, font=yazi(76, "Bold"), fill=ALTIN + (255,))
        if kategori and kategori != "GENEL":
            aralikli(d, (90, 1410), kategori, yazi(28), ALTIN, 7, ortala=False)
    return kat


def kapanis_tuval(stil, logo_k, magaza_slogan, cfg_cta):
    koyu = STIL[stil]["koyu"]
    tuval = Image.new("RGB", (W, H), SIYAH if koyu else FILDISI)
    d = ImageDraw.Draw(tuval)
    s = 860
    lg = logo_k.resize((s, s), Image.LANCZOS)
    tuval.paste(lg, ((W - s) // 2, 330), lg)
    d.line([(W // 2 - 150, 1290), (W // 2 + 150, 1290)], fill=ALTIN, width=3)
    aralikli(d, (W // 2, 1330), tr_buyuk(magaza_slogan), yazi(36), ALTIN, 8)
    d.text((W // 2, 1480), cfg_cta, font=yazi(44), fill=FILDISI if koyu else KOYU, anchor="ma")
    return tuval


def reel_uret(fotolar, urun, stil, cikis, magaza_slogan="A Little More Depth.",
              ana_sure=9.0, kapanis_sure=3.0, cta="Sipariş için profildeki bağlantı"):
    if stil == "luks":
        from reel_luks import reel_luks
        return reel_luks(fotolar, urun, cikis, magaza_slogan, ana_sure, kapanis_sure, cta)
    fotolar = [Path(f) for f in fotolar][:3]
    if not fotolar:
        raise ValueError("En az bir fotograf gerekli")
    cikis = Path(cikis)
    cikis.parent.mkdir(parents=True, exist_ok=True)
    koyu = STIL[stil]["koyu"]
    logo_yol = KOK / "brand" / ("logo_siyah.png" if koyu else "logo_fildisi.png")
    logo = Image.open(logo_yol).convert("RGBA")
    imgs = [foto_yukle(f) for f in fotolar]
    arkalar = [bulanik_arka(im) if koyu else None for im in imgs]
    n = len(imgs)
    L = (ana_sure + (n - 1) * CAPRAZ) / n
    katman = katman_olustur(stil, urun, logo)
    kapanis = kapanis_tuval(stil, logo, magaza_slogan, cta)
    toplam = ana_sure + kapanis_sure
    kare_sayisi = int(toplam * FPS)

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100", "-shortest",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(cikis)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(kare_sayisi):
        t = i / FPS
        tt = min(t, ana_sure)
        # hangi sahneler aktif
        kareler = []
        for k in range(n):
            bas = k * (L - CAPRAZ)
            if bas - 1e-6 <= tt <= bas + L + 1e-6:
                ilerleme = (tt - bas) / L
                kareler.append((k, ilerleme, bas))
        k0, ilr0, bas0 = kareler[0]
        ana = sahne_tuval(imgs[k0], arkalar[k0], stil, ilr0)
        if len(kareler) > 1:
            k1, ilr1, bas1 = kareler[1]
            ikinci = sahne_tuval(imgs[k1], arkalar[k1], stil, ilr1)
            ana = Image.blend(ana, ikinci, seg(tt, bas1, bas1 + CAPRAZ))
        # yazi katmani (0.5-1.3 sn arasinda belirir)
        a = seg(t, 0.5, 1.3)
        kt = katman
        if a < 1.0:
            kt = katman.copy()
            kt.putalpha(katman.split()[3].point(lambda v, a=a: int(v * a)))
        ana = ana.convert("RGBA")
        ana.alpha_composite(kt)
        kare = ana.convert("RGB")
        # kapanis karti gecisi
        gecis = seg(t, ana_sure - 0.4, ana_sure + 0.4)
        if gecis > 0:
            kare = Image.blend(kare, kapanis, gecis)
        # acilis: siyahtan
        acilis = 1 - seg(t, 0.0, 0.5)
        if acilis > 0:
            kare = Image.blend(kare, Image.new("RGB", (W, H), SIYAH), acilis)
        p.stdin.write(kare.tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg hata verdi")
    return cikis
