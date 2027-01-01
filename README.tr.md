<p align="center">
  <a href="README.md">English</a> | <b>Türkçe</b>
</p>

# anime-terminal

Türkçe ve İngilizce altyazılı animeleri terminalden aramak, indirmek, yönetmek ve `mpv` + Anime4K v4.0 shader'larıyla izlemek için geliştirilmiş Linux ve Windows destekli açık kaynaklı araç.

<p align="center">
  <img src="assets/screenshot.png" alt="anime-terminal ekran görüntüsü" width="850" />
</p>

## Öne Çıkanlar

- **Geniş TR + EN + DUB birleşik katalog:** Adonis Fansub, **TürkAnime Arşivi** (6.100+ Türkçe altyazılı anime; Mail.ru 1080p, Google Drive ve Yandex Disk), Anime Deposu, Anime İndir, Internet Archive (TR Altyazı/Dublaj, EN Altyazı, EN Dublaj, Dual Audio ve 1080p/4K koleksiyonlar) ve Cinnet Fansub.
- **Canlı arama ve gruplama:** Yazım hatası toleransı, `Tab` tamamlama, sürüm gruplama, kalite/ses bilgisi, `1080p+` filtresi, Archive.org canlı arama (`Ctrl+F`), favoriler, yeniler takibi, disk önbelleği ve kesinti koruması.
- **Modern yuvarlak çerçeveli TUI:** Sabit 2 satırlı alt kısayol çubuğu, yarım blok (`▀`) Unicode kapak önizlemeleri, fare + klavye desteği ve **5 tam dil desteği** (`TR`, `EN`, `ES`, `RU`, `ZH`).
- **Sağlam indirme ve USB desteği:** Tekli/çoklu/aralık/klasör indirme, SQLite kuyruğu, ayarlanabilir paralel indirme (1–3) ve otomatik yeniden deneme, `.part` devamı, FAT32 4 GiB ve boş alan kontrolü, USB çıkarılma koruması.
- **Kitaplık ve Anime4K oynatma:** Yerel ve USB klasörlerini tarar, `mpv` ile oynatır; 6 Anime4K v4.0 shader'ı (`Kapalı` / `Hafif` / `Dengeli CNN_M` / `Yüksek`), ayarlanabilir `hwdec` (`auto-safe` / `vaapi` / `nvdec`), sıkıştırmalı + taşınmaya dayanıklı izleme geçmişi ve otomatik sonraki bölüm geçişi sunar.
- **Ek özellikler:** İsteğe bağlı önbellekli AniList metadata zenginleştirme, FFprobe TV uyumluluğu inceleme, harici Türkçe `.srt`/`.ass` eşleştirme yardımcısı ve kalıcı Ayarlar ekranı (`Ctrl+P`).

## Kurulum

### Tek satırlık kurulum

- **Linux / macOS:**
  ```bash
  curl -fsSL https://raw.githubusercontent.com/yybayy/anime-terminal/main/install.sh | bash
  ```
- **Windows (PowerShell):**
  ```powershell
  irm https://raw.githubusercontent.com/yybayy/anime-terminal/main/install.ps1 | iex
  ```

### `pipx` / `pip` ile

```bash
pipx install git+https://github.com/yybayy/anime-terminal.git
```

### Hazır dosyalar

[Releases](https://github.com/yybayy/anime-terminal/releases) sayfasından `anime.exe` (Windows) veya `anime-linux` (Linux) indirilebilir.

## Kullanım

```bash
anime                    # etkileşimli katalogu aç
anime "Attack on Titan"  # doğrudan ara
anime --en               # İngilizce arşivle başlat
anime --hd               # 1080p+ etiketlerini filtrele
anime --liste "91 days"  # sonuçları yazdır ve çık
anime --inspect file.mkv # video ve TV uyumluluğunu incele
anime --attach-subs DIR  # harici Türkçe altyazıları eşleştir
anime --fetch-subs NAME  # animekalesi arşivinden TR altyazı indir
anime --update           # temiz git kurulumunu güncelle / sürüm kontrol et
```

## Kısayollar

| Ekran | Tuş | İşlev |
| --- | --- | --- |
| **Katalog** | `Tab` / `Enter` | Tamamla / aç veya sürümlere gir |
| | `F2` | Altyazı/dublaj filtresi (`TR+EN` → `TR` → `EN` → `DUB`) |
| | `Ctrl+F` | Archive.org canlı arama |
| | `Ctrl+S` / `F12` | Sıralama (`Varsayılan` → `Puan` → `4K/1080p` → `Yeni`) |
| | `F3` / `F4` / `F5` | Yeniler / `1080p+` / Yenile |
| | `F8` / `F9` | Favoriye ekle/çıkar ★ / Favoriler |
| **Genel** | `F1` / `F6` / `F7` | Yardım / Kitaplık / Dil (`TR`/`EN`/`ES`/`RU`/`ZH`) |
| | `F11` (`Ctrl+D`) / `Ctrl+P` / `F10` | Kuyruk / Ayarlar / Çıkış |
| **Bölümler** | `Boşluk` / `A` / `F2` / `Enter` | İşaretle / Klasör seç / Kaynak değiştir / Hedef |
| **Kuyruk** | `Boşluk` / `P` / `R` | Duraklat/devam / Tümünü duraklat / Sürdür |
| | `D` (`Del`) / `C` / `O` / `Enter` | Sil / Bitenleri temizle / Klasör / İncele |
| **Kitaplık** | `Enter` / `V` / `I` | Oynat/devam / Anime4K profili / İncele (`FFprobe`) |
| | `M` / `R` / `S` / `O` / `X` | İzlendi işaretle / Sıfırla / Altyazı / Klasör / Sil |

## Yapılandırma

Linux'ta `~/.config/anime-terminal/config.json`, Windows'ta `%APPDATA%\anime-terminal\config.json` altında saklanır ve uygulama içinden **`Ctrl+P`** ile düzenlenir:
- İndirme klasörü, dil, eşzamanlı indirme (`1–3`), yeniden deneme (`0–5`), `hwdec`, Anime4K seviyesi, otomatik güncelleme ve AniList zenginleştirme.

## Yasal Uyarı

Bu araç yalnızca herkese açık bağlantıları tarar; kendi bünyesinde medya dosyası barındırmaz. Yalnızca izinli olduğunuz içerikleri indirin.
