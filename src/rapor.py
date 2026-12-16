"""Haftalik etkilesim raporu: en iyi saat/gun, sehir-ulke, kadin/erkek, yas, icerik turu, stil + otomatik oneriler.

Kullanim:  python src/rapor.py            (INSTAGRAM_TOKEN ortam degiskeni gerekir)
           python src/rapor.py --ornek    (sahte veriyle rapor sablonunu dener)
"""
import argparse, collections, datetime, html, json, os, sys
from pathlib import Path
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ortak import KOK, TZ, ayar, simdi, csv_oku, csv_yaz, LOG
from instagram import IG, IGHata

GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
CINSIYET = {"F": "Kadın", "M": "Erkek", "U": "Belirtmeyen"}
hatalar = []


def dene(f, *a, **k):
    try:
        return f(*a, **k)
    except Exception as e:
        hatalar.append(str(e)[:200])
        return None


def medyalari_cek(ig, cfg):
    sinir = simdi() - datetime.timedelta(days=cfg["rapor"]["gun_sayisi"])
    d = ig.cagri("GET", f"{ig.ig_id}/media",
                 fields="id,caption,media_type,media_product_type,timestamp,permalink,like_count,comments_count",
                 limit=50)
    sonuc = []
    while True:
        for m in d.get("data", []):
            zaman = datetime.datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z").astimezone(TZ)
            if zaman < sinir:
                return sonuc
            m["zaman"] = zaman
            sonuc.append(m)
        nxt = d.get("paging", {}).get("next")
        if not nxt:
            return sonuc
        d = requests.get(nxt, timeout=60).json()


def medya_metrikleri(ig, m):
    setler = ["reach,saved,shares,likes,comments,total_interactions,views",
              "reach,saved,shares,likes,comments,total_interactions",
              "reach,saved", "reach"]
    for s in setler:
        try:
            d = ig.cagri("GET", f"{m['id']}/insights", metric=s)
            return {x["name"]: (x.get("values") or [{}])[0].get("value", 0) for x in d.get("data", [])}
        except IGHata:
            continue
    return {}


def etkilesim(m, mt):
    if mt:
        t = sum(mt.get(k, 0) or 0 for k in ("likes", "comments", "shares", "saved"))
        if t:
            return t
    return (m.get("like_count") or 0) + (m.get("comments_count") or 0)


def demografi(ig, metrik, kirilim):
    for ek in ({"timeframe": "last_30_days"}, {}):
        try:
            d = ig.cagri("GET", f"{ig.ig_id}/insights", metric=metrik, period="lifetime",
                         metric_type="total_value", breakdown=kirilim, **ek)
            sonuc = d["data"][0]["total_value"]["breakdowns"][0]["results"]
            return {" / ".join(x["dimension_values"]): x["value"] for x in sonuc}
        except (IGHata, KeyError, IndexError):
            continue
    return None


def cevrimici_saatler(ig, kaydirma):
    d = ig.cagri("GET", f"{ig.ig_id}/insights", metric="online_followers", period="lifetime")
    v = d["data"][0]["values"][-1]["value"]
    sonuc = collections.Counter()
    for saat, n in v.items():
        sonuc[(int(saat) + kaydirma) % 24] += n
    return dict(sorted(sonuc.items()))


def hesap_ozeti(ig):
    simdi_ = int(simdi().timestamp())
    since = simdi_ - 30 * 86400
    ozet = {}
    for metrik in ("reach", "profile_views", "accounts_engaged", "total_interactions"):
        d = dene(ig.cagri, "GET", f"{ig.ig_id}/insights", metric=metrik, period="day",
                 metric_type="total_value", since=since, until=simdi_)
        if d:
            try:
                ozet[metrik] = d["data"][0]["total_value"]["value"]
            except (KeyError, IndexError):
                pass
    return ozet


def ortalama(l):
    return sum(l) / len(l) if l else 0


def grupla(kayitlar, anahtar):
    g = collections.defaultdict(list)
    for k in kayitlar:
        g[anahtar(k)].append(k)
    return g


def analiz(kayitlar, log_stil):
    for k in kayitlar:
        k["stil"] = log_stil.get(k["id"], "—")
    saat = {h: (ortalama([k["etk"] for k in v]), len(v)) for h, v in grupla(kayitlar, lambda k: k["zaman"].hour).items()}
    gun = {g: (ortalama([k["etk"] for k in v]), len(v)) for g, v in grupla(kayitlar, lambda k: k["zaman"].weekday()).items()}
    tur = {t: (ortalama([k["etk"] for k in v]), ortalama([k["erisim"] for k in v]), len(v))
           for t, v in grupla(kayitlar, lambda k: k.get("media_product_type") or k["media_type"]).items()}
    stil = {s: (ortalama([k["etk"] for k in v]), ortalama([k["erisim"] for k in v]), len(v))
            for s, v in grupla(kayitlar, lambda k: k["stil"]).items() if s != "—"}
    return saat, gun, tur, stil


def oneriler(cfg, hesap, kayitlar, saat, gun, tur, stil, demo, online):
    o = []
    takipci = hesap.get("followers_count", 0)
    min_t = cfg["rapor"]["demografi_icin_min_takipci"]
    if takipci < min_t:
        o.append(f"Takipçi sayısı {takipci}. Instagram kadın/erkek, yaş, şehir ve çevrimiçi saat verisini en az {min_t} takipçiden sonra veriyor. "
                 "O zamana kadar rapor yalnızca kendi paylaşımlarının performansına bakar. Hızlandırmak için: profildeki bağlantıyı ve sloganı netleştir, "
                 "tanıdıklarına ve ortaklarına hesabı takip ettir, her Reel'e ortak kodunu/mağaza linkini ekle.")
    if len(kayitlar) < 7:
        o.append(f"Şimdilik yalnızca {len(kayitlar)} paylaşım var. En iyi saat/gün/stil sonuçları en az 2-3 haftalık düzenli paylaşımdan sonra güvenilir olur; "
                 "o zamana kadar tek bir paylaşımın sonucuna göre karar verme.")
    iyi_saat = sorted([(h, v) for h, v in saat.items() if v[1] >= 2], key=lambda x: -x[1][0])
    if iyi_saat:
        h, (e, n) = iyi_saat[0]
        o.append(f"Paylaşımların en çok etkileşim aldığı saat {h:02d}:00 civarı (ortalama {e:.1f} etkileşim, {n} paylaşım). "
                 "Paylaşım saatini buna yaklaştırmak için .github/workflows/gunluk-paylasim.yml içindeki cron saatini değiştir.")
    iyi_gun = sorted([(g, v) for g, v in gun.items() if v[1] >= 2], key=lambda x: -x[1][0])
    if iyi_gun:
        g, (e, n) = iyi_gun[0]
        o.append(f"En iyi gün {GUNLER[g]} (ortalama {e:.1f} etkileşim). Yeni ürün duyurularını bu güne denk getir.")
    if "REELS" in tur and len(tur) > 1:
        r = tur["REELS"][1]
        diger = ortalama([v[1] for t, v in tur.items() if t != "REELS"])
        if diger and r > diger * 1.3:
            o.append("Reels erişimi görsel paylaşımlardan belirgin yüksek: yeni ürün dışında da videoya ağırlık vermeye devam et.")
        elif diger and r < diger * 0.8:
            o.append("Reels erişimi görsel paylaşımların altında. Videonun ilk 2 saniyesini güçlendir (ürünün en çarpıcı karesi ve kısa başlık).")
    if len(stil) >= 2:
        en = max(stil.items(), key=lambda x: x[1][0])
        if en[1][2] >= 3:
            o.append(f"'{en[0]}' stili ortalama {en[1][0]:.1f} etkileşimle önde. config.json içindeki stiller listesinde bu stili 2 kez yazarak sıklığını artırabilirsin.")
    if demo.get("gender"):
        toplam = sum(demo["gender"].values()) or 1
        k = demo["gender"].get("F", 0) / toplam
        e = demo["gender"].get("M", 0) / toplam
        if k > 0.3:
            o.append(f"Takipçilerin %{k*100:.0f}'i kadın. Hediye alan ve kadın müşterilere yönelik içerikleri dene "
                     "(örneğin 'sevdiğinize hediye' temalı bir Reel) ve sonuçlarını bir sonraki raporda karşılaştır.")
        elif e > 0.8:
            o.append(f"Takipçilerin %{e*100:.0f}'i erkek: içerik dili ve ürün seçimi hedef kitleyle uyumlu görünüyor.")
    if demo.get("city"):
        en_sehir = max(demo["city"].items(), key=lambda x: x[1])
        o.append(f"En yoğun şehir: {en_sehir[0]}. Reklam hedeflemesini bu şehir ve çevresiyle başlat.")
    if online:
        en = max(online.items(), key=lambda x: x[1])[0]
        o.append(f"Takipçilerin en çok çevrimiçi olduğu saat yaklaşık {en:02d}:00 (İstanbul saatine çevrilmiş tahmin). Meta saat dilimini belgelerinde sabit bir bölgeye göre veriyor; ilk raporlarda kendi paylaşım saat sonuçlarınla karşılaştır.")
    gec = [k for k in kayitlar if (k["erisim"] or 0) > 0]
    if gec:
        kayit = sorted(gec, key=lambda k: k["etk"] / max(k["erisim"], 1))
        if len(gec) >= 5:
            en_iyi = kayit[-1]
            satirlar_ = [x for x in (en_iyi.get("caption") or "").splitlines() if x.strip()]
            baslik_ = satirlar_[1] if len(satirlar_) > 1 else (satirlar_[0] if satirlar_ else "başlıksız")
            o.append(f"Erişime göre en verimli paylaşım: «{baslik_[:50]}» ({en_iyi['permalink']}). Benzer ürün/stilde daha fazla içerik üret.")
    if not o:
        o.append("Henüz yeterli veri yok. Sistem her hafta kendiliğinden güncellenir.")
    return o


def sayi(n):
    return f"{n:,.0f}".replace(",", ".") if isinstance(n, (int, float)) else str(n)


def cubuk_html(baslik, veri, maks=None, birim=""):
    if not veri:
        return f"<h3>{html.escape(baslik)}</h3><p class='sol'>Veri yok (Instagram bu veriyi henüz vermiyor olabilir).</p>"
    maks = maks or max(veri.values()) or 1
    satir = "".join(
        f"<div class='satir'><span class='et'>{html.escape(str(k))}</span>"
        f"<span class='cb'><i style='width:{max(2, v / maks * 100):.0f}%'></i></span><span class='dg'>{sayi(v)}{birim}</span></div>"
        for k, v in veri.items())
    return f"<h3>{html.escape(baslik)}</h3>{satir}"


def rapor_html(cfg, hesap, ozet, saat, gun, tur, stil, demo, online, kayitlar, oneri, hatalar_):
    saat_v = {f"{h:02d}:00": round(v[0], 1) for h, v in sorted(saat.items())}
    gun_v = {GUNLER[g]: round(v[0], 1) for g, v in sorted(gun.items())}
    cins = {CINSIYET.get(k.split(" / ")[0], k): v for k, v in (demo.get("gender") or {}).items()}
    yas = dict(sorted((demo.get("age") or {}).items()))
    sehir = dict(sorted((demo.get("city") or {}).items(), key=lambda x: -x[1])[:10])
    ulke = dict(sorted((demo.get("country") or {}).items(), key=lambda x: -x[1])[:10])
    online_v = {f"{h:02d}:00": v for h, v in (online or {}).items()}
    en_iyi = sorted(kayitlar, key=lambda k: -k["etk"])[:5]
    tablo = "".join(f"<tr><td>{k['zaman']:%d.%m %H:%M}</td><td>{html.escape(k.get('media_product_type') or k['media_type'])}</td>"
                    f"<td>{k['stil']}</td><td>{sayi(k['erisim'])}</td><td>{sayi(k['etk'])}</td>"
                    f"<td><a href='{k['permalink']}'>aç</a></td></tr>" for k in en_iyi)
    tur_t = "".join(f"<tr><td>{html.escape(t)}</td><td>{v[2]}</td><td>{v[1]:.0f}</td><td>{v[0]:.1f}</td></tr>" for t, v in tur.items())
    stil_t = "".join(f"<tr><td>{html.escape(s)}</td><td>{v[2]}</td><td>{v[1]:.0f}</td><td>{v[0]:.1f}</td></tr>" for s, v in stil.items())
    oner = "".join(f"<li>{html.escape(x)}</li>" for x in oneri)
    kutu = "".join(f"<div class='kutu'><b>{sayi(v)}</b><span>{ad}</span></div>" for ad, v in [
        ("Takipçi", hesap.get("followers_count", 0)), ("Paylaşım", hesap.get("media_count", 0)),
        ("30 gün erişim", ozet.get("reach", "—")), ("30 gün profil ziyareti", ozet.get("profile_views", "—")),
        ("30 gün etkileşim", ozet.get("total_interactions", "—"))])
    notlar = f"<p class='sol'>Not: {html.escape(' | '.join(hatalar_[:3]))}</p>" if hatalar_ else ""
    return f"""<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Auvora Etkileşim Raporu</title><style>
body{{background:#101010;color:#faf8f4;font:15px/1.5 Georgia,serif;margin:0;padding:24px;max-width:980px;margin:auto}}
h1{{color:#c6a66a;font-weight:600}}h2{{color:#c6a66a;border-bottom:1px solid #3a3226;padding-bottom:6px;margin-top:36px}}h3{{margin:18px 0 6px;font-size:15px}}
.kutular{{display:flex;flex-wrap:wrap;gap:12px}}.kutu{{background:#1a1814;border:1px solid #3a3226;border-radius:10px;padding:12px 16px;min-width:130px}}
.kutu b{{display:block;font-size:24px;color:#c6a66a}}.kutu span{{font-size:12px;color:#b9b2a5}}
.izgara{{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:18px}}
.satir{{display:flex;align-items:center;gap:8px;margin:3px 0;font-size:13px}}.et{{width:110px;flex:none;color:#d8d2c6}}
.cb{{flex:1;background:#1f1c17;border-radius:4px;height:12px}}.cb i{{display:block;height:12px;background:#c6a66a;border-radius:4px}}.dg{{width:60px;text-align:right}}
table{{width:100%;border-collapse:collapse;font-size:13px}}td,th{{padding:6px 8px;border-bottom:1px solid #2a251d;text-align:left}}th{{color:#c6a66a}}
a{{color:#c6a66a}}.sol{{color:#8a8376;font-size:13px}}li{{margin:8px 0}}</style>
<h1>Auvora · Etkileşim Raporu</h1><p class="sol">@{html.escape(hesap.get('username', cfg['hesap_adi']))} · {simdi():%d.%m.%Y %H:%M} · son {cfg['rapor']['gun_sayisi']} gün · {len(kayitlar)} paylaşım</p>
<div class="kutular">{kutu}</div>
<h2>Öneriler</h2><ul>{oner}</ul>
<h2>Ne zaman?</h2><div class="izgara"><div>{cubuk_html('Saate göre ort. etkileşim (paylaşım saati)', saat_v)}</div><div>{cubuk_html('Güne göre ort. etkileşim', gun_v)}</div>
<div>{cubuk_html('Takipçilerin çevrimiçi olduğu saatler (İstanbul, tahmini)', online_v)}</div></div>
<h2>Kimler? Nereden?</h2><div class="izgara"><div>{cubuk_html('Cinsiyet (takipçiler)', cins)}</div><div>{cubuk_html('Yaş', yas)}</div>
<div>{cubuk_html('Şehir (ilk 10)', sehir)}</div><div>{cubuk_html('Ülke (ilk 10)', ulke)}</div></div>
<h2>Hangi içerik?</h2><div class="izgara"><div><h3>Tür</h3><table><tr><th>Tür</th><th>Adet</th><th>Ort. erişim</th><th>Ort. etkileşim</th></tr>{tur_t}</table></div>
<div><h3>Reel stili</h3><table><tr><th>Stil</th><th>Adet</th><th>Ort. erişim</th><th>Ort. etkileşim</th></tr>{stil_t or '<tr><td colspan=4 class=sol>Henüz yeterli veri yok</td></tr>'}</table></div></div>
<h3>En iyi 5 paylaşım</h3><table><tr><th>Tarih</th><th>Tür</th><th>Stil</th><th>Erişim</th><th>Etkileşim</th><th></th></tr>{tablo}</table>
{notlar}<p class="sol">Etkileşim = beğeni + yorum + paylaşım + kaydetme. Cinsiyet, yaş, şehir ve çevrimiçi saat verileri Instagram'ın verdiği toplu verilerdir; en az 100 takipçi gerekir.</p></html>"""


def ornek_veri():
    import random
    r = random.Random(1)
    kayitlar = []
    for i in range(24):
        z = (simdi() - datetime.timedelta(days=i)).replace(hour=r.choice([13, 18, 20, 21]), minute=0)
        kayitlar.append({"id": str(i), "zaman": z, "media_type": "VIDEO", "media_product_type": "REELS" if i % 4 else "FEED",
                         "permalink": "https://instagram.com/p/x", "caption": "Kanca\n\nÜrün", "erisim": r.randint(200, 900),
                         "etk": r.randint(5, 60), "stil": r.choice(["klasik", "cerceve", "minimal"])})
    demo = {"gender": {"F": 38, "M": 55, "U": 7}, "age": {"18-24": 20, "25-34": 45, "35-44": 25, "45-54": 10},
            "city": {"İstanbul": 40, "Ankara": 15, "İzmir": 10}, "country": {"TR": 90, "DE": 6}}
    return {"followers_count": 340, "media_count": 24, "username": "auvora.world"}, {"reach": 5400, "profile_views": 320, "total_interactions": 610}, kayitlar, demo, {h: (h * 7) % 40 for h in range(24)}


def ana():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ornek", action="store_true")
    a = ap.parse_args()
    cfg = ayar()
    log_stil = {s.get("ig_media_id"): s.get("stil", "—") for s in csv_oku(LOG)}
    if a.ornek:
        hesap, ozet, kayitlar, demo, online = ornek_veri()
    else:
        token = os.environ.get("INSTAGRAM_TOKEN", "").strip()
        if not token:
            raise SystemExit("HATA: INSTAGRAM_TOKEN tanimli degil.")
        ig = IG(cfg["ig_id"], token, cfg.get("graph_surumu", ""))
        hesap = ig.cagri("GET", cfg["ig_id"], fields="username,followers_count,follows_count,media_count")
        ozet = hesap_ozeti(ig)
        medyalar = medyalari_cek(ig, cfg)
        kayitlar = []
        for m in medyalar:
            mt = dene(medya_metrikleri, ig, m) or {}
            m["erisim"] = mt.get("reach", 0) or 0
            m["etk"] = etkilesim(m, mt)
            m["metrikler"] = mt
            kayitlar.append(m)
        demo = {}
        if hesap.get("followers_count", 0) >= cfg["rapor"]["demografi_icin_min_takipci"]:
            for kir in ("gender", "age", "city", "country"):
                demo[kir] = dene(demografi, ig, "follower_demographics", kir)
            online = dene(cevrimici_saatler, ig, cfg["rapor"]["online_followers_saat_kaydirma"])
        else:
            online = None
    saat, gun, tur, stil = analiz(kayitlar, log_stil)
    oneri = oneriler(cfg, hesap, kayitlar, saat, gun, tur, stil, demo, online)
    (KOK / "rapor").mkdir(exist_ok=True)
    (KOK / "rapor" / "rapor.html").write_text(
        rapor_html(cfg, hesap, ozet, saat, gun, tur, stil, demo, online, kayitlar, oneri, hatalar), encoding="utf-8")
    (KOK / "rapor" / "oneriler.md").write_text(
        f"# Öneriler ({simdi():%d.%m.%Y})\n\n" + "\n".join(f"- {x}" for x in oneri) + "\n", encoding="utf-8")
    ozet_json = {"tarih": simdi().isoformat(), "hesap": hesap, "ozet30gun": ozet, "demografi": demo, "cevrimici_saat": online,
                 "saat": {str(k): v for k, v in saat.items()}, "gun": {GUNLER[k]: v for k, v in gun.items()},
                 "tur": tur, "stil": stil, "oneriler": oneri,
                 "paylasimlar": [{"zaman": k["zaman"].isoformat(), "tur": k.get("media_product_type"), "stil": k["stil"],
                                  "erisim": k["erisim"], "etkilesim": k["etk"], "link": k["permalink"]} for k in kayitlar]}
    (KOK / "rapor" / "rapor.json").write_text(json.dumps(ozet_json, ensure_ascii=False, indent=1), encoding="utf-8")
    if not a.ornek:
        gec = KOK / "veri" / "takipci_gecmisi.csv"
        satirlar = csv_oku(gec)
        satirlar.append({"tarih": simdi().date().isoformat(), "takipci": hesap.get("followers_count", ""), "paylasim": hesap.get("media_count", "")})
        csv_yaz(gec, satirlar, ["tarih", "takipci", "paylasim"])
    print("Rapor yazildi: rapor/rapor.html")
    if hatalar:
        print("Bazi veriler alinamadi:", *hatalar[:5], sep="\n  - ")


if __name__ == "__main__":
    ana()
