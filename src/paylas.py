"""Gunluk paylasim: once takvime bakar (yeni urun/ozel icerik), yoksa urun fotograflarindan otomatik Reel uretir.

Kullanim:
  python src/paylas.py --kuru     # sadece uret, paylasma
  python src/paylas.py            # uret ve paylas
  python src/paylas.py --zorla    # bugun paylasilmis olsa bile paylas
"""
import argparse, base64, datetime, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
import requests
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ortak import (KOK, ayar, bugun, simdi, csv_oku, csv_yaz, log_ekle, bugun_paylasildi_mi,
                   URUN_CSV, URUN_ALANLAR, TAKVIM_CSV, TAKVIM_ALANLAR, LOG, LOG_ALANLAR)
from instagram import IG, IGHata
from metin import aciklama_olustur
from reel_uret import reel_uret
import foto_indir

CIKTI = KOK / "cikti"
GIT = ["git", "-c", "user.name=auvora-bot", "-c", "user.email=auvora-bot@users.noreply.github.com"]


def calistir(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"Komut basarisiz ({cmd[0]} {cmd[min(len(cmd)-1, 4)] if len(cmd) > 4 else ''}): {r.stderr[-400:]}")
    return r.stdout


def url_bekle(url, azami=300):
    bitis = time.time() + azami
    while time.time() < bitis:
        try:
            if requests.head(url, allow_redirects=True, timeout=20).status_code == 200:
                return
        except Exception:
            pass
        time.sleep(8)
    raise RuntimeError(f"Medya adresi hazir olmadi: {url}")


def medya_yayinla(yol, ad):
    """Dosyayi 'medya' dalina (tek commit, gecmis buyumez) koyar, herkese acik adresi dondurur."""
    repo, tok = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]
    tmp = Path(tempfile.mkdtemp())
    (tmp / "medya").mkdir()
    shutil.copy(yol, tmp / "medya" / ad)
    calistir(GIT + ["init", "-q", "-b", "medya"], cwd=tmp)
    calistir(GIT + ["add", "-A"], cwd=tmp)
    calistir(GIT + ["commit", "-qm", f"medya {ad}"], cwd=tmp)
    b64 = base64.b64encode(f"x-access-token:{tok}".encode()).decode()
    print(f"::add-mask::{b64}")
    calistir(GIT + ["-c", f"http.https://github.com/.extraheader=AUTHORIZATION: basic {b64}",
                    "push", "--force", f"https://github.com/{repo}.git", "medya:medya"], cwd=tmp)
    url = f"https://raw.githubusercontent.com/{repo}/medya/medya/{ad}"
    url_bekle(url)
    return url


def git_kaydet(mesaj):
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    calistir(GIT + ["add", "veri", "urunler", "takvim"], cwd=KOK)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=KOK).returncode == 0:
        return
    calistir(GIT + ["commit", "-qm", mesaj], cwd=KOK)
    for _ in range(4):
        try:
            calistir(GIT + ["pull", "--rebase", "-q"], cwd=KOK)
            calistir(["git", "push", "-q"], cwd=KOK)
            return
        except RuntimeError as e:
            print("push yeniden denenecek:", e)
            time.sleep(5)
    raise RuntimeError("Degisiklikler depoya yazilamadi")


def takvimden_sec():
    t = bugun().isoformat()
    for s in csv_oku(TAKVIM_CSV):
        if s.get("tarih", "").strip() == t and s.get("durum", "").strip().lower() != "paylasildi":
            return s
    return None


def otomatik_sec(cfg, stil_arg):
    urunler = csv_oku(URUN_CSV)
    aktif = [u for u in urunler if (u.get("aktif") or "evet").strip().lower() in ("evet", "e", "1", "true")]
    denenen = 0
    for u in aktif:
        if not foto_indir.mevcut_fotolar(u["kod"]) and denenen < 6:
            denenen += 1
            foto_indir.indir(u["kod"], u.get("link", ""))
    hazir = [u for u in aktif if foto_indir.mevcut_fotolar(u["kod"])]
    if not hazir:
        raise SystemExit("HATA: Hic urun fotografi yok. urunler/<kod>/ klasorlerine foto koyun "
                         "(ornek: urunler/53182743/1.jpg) veya urunler.csv'de link alanlarini kontrol edin.")
    # Yeni eklenen (son 3 gun) ve hic paylasilmamis urunler once; sonra en eski paylasilan sirayla doner
    esik = (bugun() - datetime.timedelta(days=3)).isoformat()

    def oncelik(u):
        yeni = bool(u.get("eklenme")) and u["eklenme"] >= esik and not u.get("son_paylasim")
        return (0 if yeni else 1, "" if yeni else (u.get("son_paylasim") or "0000-00-00"), u["kod"])
    hazir.sort(key=oncelik)
    urun = hazir[0]
    stiller = cfg["paylasim"]["stiller"]
    otomatik_sayi = sum(1 for s in csv_oku(LOG) if s.get("durum") == "paylasildi" and s.get("urun_kodu"))
    stil = stil_arg or stiller[otomatik_sayi % len(stiller)]
    return urun, stil


def ana():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kuru", action="store_true")
    ap.add_argument("--zorla", action="store_true")
    ap.add_argument("--stil", choices=["klasik", "cerceve", "minimal", "luks"])
    a = ap.parse_args()
    cfg = ayar()
    kuru = a.kuru
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and not cfg.get("otomatik_paylasim"):
        print("NOT: config.json'da otomatik_paylasim=false, bu yuzden sadece KURU calistirma yapiliyor.")
        kuru = True
    if not kuru and not a.zorla and bugun_paylasildi_mi():
        print("Bugun zaten paylasim yapilmis, cikiliyor.")
        return
    CIKTI.mkdir(exist_ok=True)
    tarih = bugun().isoformat()
    paylasim = cfg["paylasim"]

    takvim = takvimden_sec()
    urun = stil = None
    if takvim:
        tur = (takvim.get("tur") or "reel").strip().lower()
        medya = (takvim.get("medya") or "").strip()
        aciklama = (takvim.get("aciklama") or "").replace("\\n", "\n").strip() or f"{cfg['slogan']}\n🔗 {cfg['magaza_linki']}"
        if medya.startswith("http"):
            yol, url = None, medya
        else:
            yol = KOK / medya
            if not yol.exists():
                raise SystemExit(f"HATA: takvimdeki medya dosyasi yok: {medya}")
            if tur == "gorsel" and yol.suffix.lower() not in (".jpg", ".jpeg"):
                yeni = CIKTI / f"{tarih}.jpg"
                Image.open(yol).convert("RGB").save(yeni, quality=95)
                yol = yeni
            url = None
        kaynak = "takvim"
        stil_adi = "takvim"
        print(f"Takvimden icerik: {tur} / {medya}")
    else:
        urun, stil = otomatik_sec(cfg, a.stil)
        fotolar = foto_indir.mevcut_fotolar(urun["kod"])
        yol = CIKTI / f"{tarih}.mp4"
        print(f"Otomatik Reel: {urun['ad']} ({urun['kod']}), stil={stil}, {len(fotolar)} foto")
        reel_uret(fotolar, urun, stil, yol, magaza_slogan=cfg["slogan"],
                  ana_sure=paylasim["reel_suresi_ana"], kapanis_sure=paylasim["reel_suresi_kapanis"])
        aciklama = aciklama_olustur(urun, cfg, bugun().toordinal())
        tur, url, kaynak, stil_adi = "reel", None, "otomatik", stil
    print("---- ACIKLAMA ----\n" + aciklama + "\n------------------")
    # Onay panelinin okuyabilmesi icin aciklama videonun yanina yazilir (artifact'a girer).
    (CIKTI / f"{tarih}.txt").write_text(aciklama, encoding="utf-8")
    if yol:
        print(f"Medya dosyasi: {yol}")
    if kuru:
        print("KURU CALISTIRMA: paylasim yapilmadi. Video 'cikti' klasorunde.")
        return

    token = os.environ.get("INSTAGRAM_TOKEN", "").strip()
    if not token:
        raise SystemExit("HATA: INSTAGRAM_TOKEN tanimli degil (GitHub Secrets).")
    ig = IG(cfg["ig_id"], token, cfg.get("graph_surumu", ""))
    if url is None:
        ad = f"{tarih}-{int(time.time())}{yol.suffix.lower()}"
        url = medya_yayinla(yol, ad)
        print("Medya adresi:", url)

    if tur == "gorsel":
        kap = ig.gorsel_yukle(url, aciklama)
        ig.hazir_bekle(kap)
    else:
        try:
            kap = ig.reel_yukle(url, aciklama)
            ig.hazir_bekle(kap)
        except IGHata as e:
            print("Adresten yukleme olmadi, dogrudan yukleme denenecek:", e)
            if not yol:
                raise
            kap = ig.reel_yukle_dosya(yol, aciklama)
            ig.hazir_bekle(kap)
    medya_id = ig.yayinla(kap)
    perma = ig.permalink(medya_id)
    print("PAYLASILDI:", medya_id, perma)

    if paylasim.get("hikaye_de_paylas") and tur != "gorsel":
        try:
            h = ig.hikaye_video_yukle(url)
            ig.hazir_bekle(h)
            ig.yayinla(h)
            print("Hikaye de paylasildi.")
        except Exception as e:  # hikaye hatasi ana paylasimi bozmasin
            print("Hikaye paylasilamadi (onemli degil):", e)

    log_ekle({"tarih": tarih, "saat": simdi().strftime("%H:%M"), "tur": tur, "stil": stil_adi,
              "urun_kodu": urun["kod"] if urun else "", "ig_media_id": medya_id, "permalink": perma,
              "baslik": (urun["ad"] if urun else aciklama.split("\n")[0])[:80], "durum": "paylasildi"})
    if urun:
        satirlar = csv_oku(URUN_CSV)
        for s in satirlar:
            if s["kod"] == urun["kod"]:
                s["son_paylasim"] = tarih
        csv_yaz(URUN_CSV, satirlar, URUN_ALANLAR)
    if takvim:
        satirlar = csv_oku(TAKVIM_CSV)
        for s in satirlar:
            if s.get("tarih") == takvim["tarih"] and s.get("medya") == takvim.get("medya"):
                s["durum"] = "paylasildi"
        csv_yaz(TAKVIM_CSV, satirlar, TAKVIM_ALANLAR)
    git_kaydet(f"Paylasim kaydi {tarih}")


if __name__ == "__main__":
    ana()
