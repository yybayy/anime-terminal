[Türkçe](README.tr.md) · [English](README.md)

# Anime Terminal

Anime adını yaz, kaynakları karşılaştır ve seçtiğin bölümleri bilgisayara veya USB belleğe kaydet. Linux ve Windows için klavye ve fare destekli bir terminal uygulaması.

## İlk indirme

1. Doğrudan yazmaya başla. Örneğin `one puch` yaz, **Tab** ile tamamla. **↑ ↓** ile bir satır seç ve **Enter** ile aç.
2. Varsa sürüm, kaynak veya klasör seç. Tek bölüm için **Enter**, birkaç bölüm için **Boşluk**, açık klasörün tamamı için **A** kullan.
3. **Enter** ile hedefe geç. Bilgisayar veya USB seç, **Enter** ile özeti aç. Boyutu, olası eksikleri ve boş alanı kontrol et. **Enter** ile kuyruğa ekle. **Esc** geri döner.
4. İndirme sürerken **Esc** ile kataloğa dönebilirsin. **F11** veya **Ctrl+D** kuyruğu açar. **Boşluk** duraklatır veya yeniden dener. **P** tümünü duraklatır, **R** bekletilenleri ve hatalı işleri yeniden başlatır. Biten dosyada **Enter** TV için teknik bilgileri açar.

| Tuş | İşlev |
| --- | --- |
| F1 | Yardım ve yazılı komutlar |
| F2 | Bölüm listesinden kaynağa dön |
| F3 · F4 · F5 | Yeniler · bilinen 1080p+ etiketleri · yenile |
| F6 · F7 | Türkçe / İngilizce arşiv · arayüz dili |
| F8 · F9 | Favoriye ekle veya çıkar · favorileri göster |
| ← → · Esc · F10 | Sayfa · temizle veya geri dön · çık |

80×24 pencere yeterli. 135×36 boyutunda detay paneli ve uygun kaynaklarda renkli kapak önizlemesi görünür. Bazı iletiler yalnızca Türkçe veya İngilizcedir.

## Kurulum

Python 3.10 veya üzeri ve Git gerekir. [Yayımlanmış sürümler](https://github.com/yybayy/anime-terminal/releases) ana daldaki tüm özellikleri içermeyebilir. Güncel kod için aşağıdaki adımları kullan.

```sh
git clone https://github.com/yybayy/anime-terminal.git
cd anime-terminal
```

**Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python anime
```

**Windows PowerShell**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe anime
```

İsteğe bağlı FFmpeg paketindeki ffprobe, yerel dosyanın akışlarını ölçer. Linux'ta USB taraması lsblk kullanır. Bağlanmamış belleği dosya yöneticisinde açabilir veya udisksctl kullanabilirsin.

## Komutlar

Aşağıda python yerine yukarıdaki sanal ortamın yorumlayıcısını kullan.

```sh
python anime "One Punch"
python anime --en --hd --liste
python anime --favoriler -o "Anime"
python anime --inspect "video.mkv"
python anime --update
python -m unittest discover -s tests -v
python tools/build.py anime.pyz
```

`--update` yalnızca değişiklik yapılmamış resmi Git kopyasındaki main dalını ileri alır. Aynı işlemi her açılışta yapmak için isteğe bağlı olarak `ANIME_AUTO_UPDATE=1` ayarla. Yeni kod sonraki açılışta yüklenir. Bağımlılıklar değişirse pip adımını tekrarla. Tek dosyalık Python paketi bağımlılıkları içermez ve Git güncellemesini desteklemez.

## Kaynaklar ve sınırlar

Türkçe listede Adonis Fansub, Anime Deposu, Internet Archive ve Cinnet Fansub kayıtları birlikte aranır. İngilizce arşiv Internet Archive üst verilerini tarar. Türkçe liste yaklaşık iki dakikada, İngilizce dizin altı saatte yenilenir. F5 önbelleği atlar. Kesintide son başarılı liste kullanılabilir.

Başlık sayısı yaklaşık gruplamadır. Aynı adın farklı sürümleri olabilir. Kaynak ve dosya adı etiketleri altyazı, ses, doğal 4K veya HDR garantisi vermez. Bilinmeyen kalite F4 filtresine girmez. Bölüm boşlukları adlardan tahmin edilir. FFprobe yalnızca seçilen yerel dosyayı inceler. Görüntüye işlenmiş yazıları okuyamaz. Aynı klasördeki video.tr.srt gibi eşleşmeler listelenir.

Tek dosya indirilir. Sunucu desteklerse yarım .part dosyası sürdürülür. Uygulama kapanınca yarım işler duraklar. Süresi dolan bağlantıda kaynağı yeniden aç. FAT32 tek dosyada 4 GiB ve üzerini desteklemez. Medya barındırmayız. Yalnızca kaydetme hakkın olan içerikleri indir. Üçüncü tarafların izinleri, bağlantıları ve dosyaları doğrulanmaz.

## Yerel veriler ve kaldırma

Uygulamayı kapatıp proje klasörünü ve oluşturduğun komut kopyasını kaldır. Varsayılan olarak ev dizininde .local/state/anime-terminal altında kuyruk, bağlantılar, hedefler ve geçmiş, .cache/anime-terminal ile .cache/adonis-anime altında kataloglar, .config/anime-terminal altında tercihler saklanır. XDG değişkenleri bu yolları değiştirebilir. İstersen bu dizinleri ayrıca kaldır. İndirdiğin dosyalar ayrı kalır.
