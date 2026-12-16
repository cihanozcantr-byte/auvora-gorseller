# Auvora Otomasyon: Kurulum Rehberi

Bu klasör, her gün otomatik Reel üretip @auvora.world hesabında paylaşan ve her hafta etkileşim raporu çıkaran sistemin tamamıdır.
Her şey ücretsizdir (GitHub Actions ücretsiz katmanı yeterli) ve bilgisayarının açık olması gerekmez.

## 1. Dosyaları GitHub'a yükle

1. github.com/cihanozcantr-byte/auvora-gorseller deposunu aç.
2. **Add file, Upload files** de ve bu klasörün **içindekileri** (klasörün kendisini değil) sürükleyip bırak.
   `.github` klasörü gizli olabilir: Dosya Gezgini'nde **Görünüm, Göster, Gizli öğeler**'i aç.
   Sürüklemede `.github` gelmezse: **Add file, Create new file** ile dosya adına `.github/workflows/gunluk-paylasim.yml` yaz,
   dosyanın içeriğini yapıştır; aynısını `haftalik-rapor.yml` için yap.
3. **Commit changes** de.

## 2. Gizli anahtarı ekle (token.txt içindeki)

1. Depoda **Settings, Secrets and variables, Actions, New repository secret**.
2. Name: `INSTAGRAM_TOKEN`. Secret: `token.txt` dosyasındaki uzun metin. **Add secret**.
3. **Settings, Actions, General, Workflow permissions** bölümünde **Read and write permissions** seç ve kaydet.

`token.txt` dosyasını asla depoya yükleme. Depo herkese açık olduğu için anahtar yalnızca Secrets'ta durmalıdır.

## 3. İlk deneme (kuru çalıştırma, paylaşmaz)

1. Depoda **Actions, Günlük paylaşım, Run workflow** (Kuru çalıştırma işaretli kalsın) de.
2. Bitince çalışmanın sayfasında en altta **uretilen-video** dosyasını indir, zip'i aç, videoyu izle.
3. Sorun varsa çalışma günlüğünü (log) bana yapıştır.

Ürün fotoğrafları `urunler/<ürün kodu>/` klasöründe yoksa sistem Shopier ürün sayfasından indirmeyi dener.
Mağaza kapalıyken veya sayfa yapısı değişince bu başarısız olabilir. O zaman `urunler/53182743/1.jpg` gibi
kendi fotoğraflarını yükle (üründen en az 1, en fazla 3 fotoğraf kullanılır).

## 4. Otomatik paylaşımı aç

Videoyu beğendiysen `config.json` dosyasında `"otomatik_paylasim": false` satırını `true` yap.
Bundan sonra her gün 20:00'de (İstanbul) paylaşım yapılır. Güvenlik için başlangıçta kapalı gelir.

## Günlük kullanım

| Ne yapmak istiyorsun | Ne yap |
|---|---|
| Yeni ürün / özel içerik paylaşmak | `medya/` klasörüne videoyu veya görseli yükle, `takvim/takvim.csv` dosyasına o güne bir satır ekle |
| Hiçbir şey yapmasan | Sistem `urunler.csv` içindeki ürünleri sırayla Reel yapıp paylaşır |
| Bir ürünü paylaşımdan çıkarmak | `urunler.csv` içinde `aktif` sütununu `hayir` yap |
| Paylaşım saatini değiştirmek | `.github/workflows/gunluk-paylasim.yml` içindeki `cron` satırını değiştir (UTC; İstanbul = UTC+3) |
| Raporu görmek | Depoda `rapor/rapor.html` dosyası (indirip tarayıcıda aç) veya Actions, Haftalık rapor, uretilen dosyalar |

takvim.csv örnek satır (tarih YYYY-AA-GG, tur `reel` veya `gorsel`):

    2027-01-05,reel,medya/yeni-urun.mp4,"Yeni sezon geldi. Detaylar için profildeki bağlantı. #auvora",

Dikkat: `medya/` içine koyduğun dosya, depo herkese açık olduğu için yüklendiği anda görülebilir.
Henüz duyurmadığın ürünün görselini paylaşım günü sabahı yükle.

## Sorun giderme

- **Paylaşım başarısız olursa** GitHub sana e-posta atar (Actions hata bildirimi). 17:30 yedek çalışma bir kez daha dener.
- **"API access blocked" / "Invalid OAuth"**: Meta güvenlik kontrolü veya jeton sorunu. Business ayarlarından jetonu yeniden oluşturup Secret'ı güncelle.
- **Reel yüklenemedi**: sistem önce videoyu adresten, olmazsa doğrudan yüklemeyi dener. Her ikisi de olmazsa günlükteki hata mesajını bana gönder.
