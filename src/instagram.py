"""Instagram Graph API istemcisi (Facebook Login ile, sistem kullanicisi jetonu)."""
import time
import requests


class IGHata(Exception):
    pass


class IG:
    def __init__(self, ig_id, token, surum="v25.0"):
        self.ig_id, self.token, self.surum = ig_id, token, surum
        self.base = f"https://graph.facebook.com/{surum}".rstrip("/") if surum else "https://graph.facebook.com"

    def cagri(self, yontem, yol, **p):
        p["access_token"] = self.token
        r = requests.request(yontem, f"{self.base}/{yol}",
                             params=p if yontem == "GET" else None,
                             data=p if yontem != "GET" else None, timeout=90)
        try:
            j = r.json()
        except Exception:
            raise IGHata(f"Yanit okunamadi (HTTP {r.status_code}): {r.text[:200]}")
        if isinstance(j, dict) and "error" in j:
            e = j["error"]
            raise IGHata(f"{e.get('message')} (kod {e.get('code')}/{e.get('error_subcode')})")
        return j

    def reel_yukle(self, video_url, aciklama, feed=True):
        return self.cagri("POST", f"{self.ig_id}/media", media_type="REELS", video_url=video_url,
                          caption=aciklama, share_to_feed="true" if feed else "false")["id"]

    def reel_yukle_dosya(self, yol, aciklama, feed=True):
        """Yedek yontem: videoyu dogrudan Meta'ya yukler (resumable upload)."""
        c = self.cagri("POST", f"{self.ig_id}/media", media_type="REELS", upload_type="resumable",
                       caption=aciklama, share_to_feed="true" if feed else "false")
        cid = c["id"]
        uri = c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{self.surum}/{cid}"
        veri = open(yol, "rb").read()
        r = requests.post(uri, headers={"Authorization": f"OAuth {self.token}", "offset": "0",
                                        "file_size": str(len(veri))}, data=veri, timeout=600)
        if r.status_code != 200:
            raise IGHata(f"Dogrudan yukleme basarisiz (HTTP {r.status_code}): {r.text[:200]}")
        return cid

    def gorsel_yukle(self, image_url, aciklama):
        return self.cagri("POST", f"{self.ig_id}/media", image_url=image_url, caption=aciklama)["id"]

    def hikaye_video_yukle(self, video_url):
        return self.cagri("POST", f"{self.ig_id}/media", media_type="STORIES", video_url=video_url)["id"]

    def hazir_bekle(self, container_id, azami=900):
        bitis = time.time() + azami
        while time.time() < bitis:
            d = self.cagri("GET", container_id, fields="status_code,status")
            kod = d.get("status_code")
            if kod == "FINISHED":
                return
            if kod in ("ERROR", "EXPIRED"):
                raise IGHata(f"Medya islenemedi: {d}")
            time.sleep(10)
        raise IGHata("Medya islenmesi zaman asimina ugradi")

    def yayinla(self, container_id):
        son = None
        for _ in range(6):
            try:
                return self.cagri("POST", f"{self.ig_id}/media_publish", creation_id=container_id)["id"]
            except IGHata as e:
                son = e
                if "not ready" in str(e).lower() or "2207027" in str(e):
                    time.sleep(15)
                    continue
                raise
        raise son

    def permalink(self, media_id):
        try:
            return self.cagri("GET", media_id, fields="permalink").get("permalink", "")
        except IGHata:
            return ""
