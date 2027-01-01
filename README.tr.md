<p align="center">
  <a href="README.md">English</a> | <b>Türkçe</b>
</p>

# anime-terminal

Türkçe altyazılı animeleri terminalden aramak, kalite ve dosya boyutlarını görmek, bilgisayara veya doğrudan USB belleğe indirmek için geliştirilmiş etkileşimli bir komut satırı aracı (TUI).

<p align="center">
  <img src="assets/screenshot.jpg" alt="anime-terminal ekran görüntüsü" width="850" />
</p>

## Özellikler

- **Birleşik katalog ve eş zamanlı arama:** Birden fazla kaynağı (Adonis Fansub, Anime Deposu) tek listede birleştirir.
- **Yazdıkça arama ve otomatik tamamlama:** Yazım hatalarını tolere eder (örn. `one puch` → `One Punch Man`).
- **Otomatik güncelleme:** Açık katalog belirli aralıklarla yenilenir; yeni eklenen veya güncellenen içerikler işaretlenir.
- **Kalite ve boyut bilgisi:** Bölüm ve dosya bazında çözünürlük ve boyut bilgilerini gösterir.
- **Otomatik USB algılama (Linux & Windows):** Takılı USB belleği algılar; indirme sırasında bilgisayara mı yoksa doğrudan USB'ye mi indirileceğini sorar. Boş alan ve FAT32 4 GiB dosya boyutu kontrolü yapar.
- **Kaldığı yerden devam:** Destekleyen sunucularda yarım kalan indirmelere devam eder, önceden indirilen dosyaları atlar.
- **Modern terminal arayüzü:** `curses` tabanlı renkli, çerçeveli, fare destekli ve sabit ekranlı TUI.

## Gereksinimler

- Python 3.10+ (veya [Releases](https://github.com/yybayy/anime-terminal/releases) sayfasından hazır çalıştırılabilir dosya)
- Linux veya Windows
- Paketler: `requests`, `beautifulsoup4` (Windows için ayrıca `windows-curses`)

## Kurulum

### Hazır çalıştırılabilir dosya (Önerilen)

[Releases](https://github.com/yybayy/anime-terminal/releases) sayfasından sistemine uygun dosyayı indir:
- **Windows:** `anime.exe`
- **Linux:** `anime-linux`

### Kaynak koddan

```bash
git clone https://github.com/yybayy/anime-terminal.git
cd anime-terminal
python3 -m pip install -r requirements.txt
mkdir -p ~/.local/bin
cp anime ~/.local/bin/anime
chmod +x ~/.local/bin/anime
```

## Kullanım

```bash
anime
```

Doğrudan bir anime adıyla açmak için:

```bash
anime "Attack on Titan"
```

### Temel Tuşlar

| Tuş | Görev |
| --- | --- |
| `Tab` | Anime adını tamamla |
| `↑` / `↓` | Listede gezin |
| `Enter` | Aç veya devam et |
| `Boşluk` | Bölümü işaretle |
| `A` | Tüm bölümleri seç |
| `F5` | Kataloğu yenile |
| `Esc` | Geri dön |
| `F10` | Çıkış |

## Yasal Uyarı

Bu araç yalnızca herkese açık bağlantıları tarayan bir terminal arayüzüdür; kendi bünyesinde herhangi bir video dosyası barındırmaz. Üçüncü taraf kaynakların dağıtım izinleri ve dosya içerikleri bu proje tarafından doğrulanmamaktadır.
