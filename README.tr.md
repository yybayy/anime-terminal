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
| F6 · F7 | Kitaplık · arayüz dili |
| F8 · F9 | Favoriye ekle veya çıkar · favorileri göster |
| ← → · Esc · F10 | Sayfa · temizle veya geri dön · çık |

80×24 pencere yeterli. 135×36 boyutunda detay paneli ve uygun kaynaklarda renkli kapak önizlemesi görünür. Bazı iletiler yalnızca Türkçe veya İngilizcedir.

## Kitaplık ve mpv

**F6** veya **Ctrl+L** ile Kitaplık açılır. İndirme dizini, geçmişteki tamamlanmış hedefler ve bağlı USB'nin Anime dizini taranır. USB kökünde ve bir alt klasöründeki videolar da görünür. **F5** listeyi yeniler. Klasörde **Enter** bölümleri açar. Videoda **Enter** mpv ile oynatır. **Esc** geri döner.

**Kaldığın yer** — Kitaplık son açtığın klasörü seçer. Klasör satırında sıradaki video, kayıtlı dakika ve tamamlanan video sayısı görünür. Klasörü açınca **Enter** ile kaldığın yerden devam edebilirsin. **✓** sonuna kadar oynatılmış videoyu, **▶** yarım kalan videoyu gösterir. Atladığın bölüm tamamlanmış sayılmaz.

mpv aynı klasördeki bir sonraki videoya otomatik geçer. Dosya adları sayısal sıraya göre dizilir. Son dosyadan sonra oynatma durur. Farklı sezonları veya ekstraları ayrı klasörlere koyabilirsin.

Konum oynatma sırasında iki saniyede bir ve normal kapanışta kaydedilir. Geçmiş yalnızca Kitaplık üzerinden başlatılan oynatmalar için tutulur. Kayıtlar bu bilgisayarda dosya yoluna bağlıdır. Dosyayı taşırsan veya USB başka bir yola bağlanırsa eski konum eşleşmeyebilir. Geçmişi sıfırlamak için uygulamayı ve mpv'yi kapattıktan sonra durum dizinindeki `watch-v1.jsonl` dosyasını kaldırabilirsin.

Oynatma için mpv komutu PATH üzerinde bulunmalı. Fedora'da `sudo dnf install mpv` kullanabilirsin. **V** ile uygulama profili ve kendi mpv ayarların arasında geçebilirsin. Uygulama profili [Anime4K v4.0](https://github.com/bloc97/Anime4K) için altı filtreyi, renk bantlarını azaltma ayarını, stereo sesi ve öncelikle Türkçe altyazıyı kullanır. Oynatıcıda **F2** filtreleri açar, **F3** kapatır. Bu işlem görüntüyü oynatırken ölçekler. Dosyanın çözünürlüğü değişmez.

mpv ve Haruna ayarlarına yazılmaz. Filtreler ve Lua betiği önbellekte tutulur. Linux'ta VAAPI, diğer sistemlerde otomatik donanım hızlandırma seçilir. uosc gibi kişisel eklentiler paketlenmez.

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

Tek aramada Adonis Fansub, Anime Deposu, Anime İndir, Internet Archive ve Cinnet Fansub sonuçları görünür. TR ve EN kaynak veya yayıncı etiketidir. İngilizce aramada açıklamalar ve altyazı ekipleri de taranır. --en yalnızca İngilizce sonuçları gösterir. Yandex bağlantıları elle kontrol edilmiş bir listeden gelir. Türkçe liste yaklaşık iki dakikada, İngilizce dizin altı saatte yenilenir. F5 önbelleği atlar. Kesintide son başarılı liste kullanılabilir.

Başlık sayısı yaklaşık gruplamadır. Aynı adın farklı sürümleri olabilir. Kaynak ve dosya adı etiketleri altyazı, ses, doğal 4K veya HDR garantisi vermez. Bilinmeyen kalite F4 filtresine girmez. Bölüm boşlukları adlardan tahmin edilir. FFprobe yalnızca seçilen yerel dosyayı inceler. Görüntüye işlenmiş yazıları okuyamaz. Aynı klasördeki video.tr.srt gibi eşleşmeler listelenir.

Tek dosya indirilir. Sunucu desteklerse yarım .part dosyası sürdürülür. Uygulama kapanınca yarım işler duraklar. Süresi dolan bağlantıda kaynağı yeniden aç. FAT32 tek dosyada 4 GiB ve üzerini desteklemez. Medya barındırmayız. Yalnızca kaydetme hakkın olan içerikleri indir. Üçüncü tarafların izinleri, bağlantıları ve dosyaları doğrulanmaz.

## Yerel veriler ve kaldırma

Uygulamayı kapatıp proje klasörünü ve oluşturduğun komut kopyasını kaldır. Varsayılan olarak ev dizininde .local/state/anime-terminal altında kuyruk, bağlantılar, hedefler ve geçmiş, .cache/anime-terminal ile .cache/adonis-anime altında kataloglar, .config/anime-terminal altında tercihler saklanır. XDG değişkenleri bu yolları değiştirebilir. İstersen bu dizinleri ayrıca kaldır. İndirdiğin dosyalar ayrı kalır.
