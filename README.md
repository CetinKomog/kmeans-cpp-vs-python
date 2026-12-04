# K-Means: C++ ve Python Karşılaştırması

**MTM 4661 Nesneye Yönelik İleri Programlama, Araştırma Ödevi**

Aynı K-Means kümeleme uygulaması C++17 ve Python ile nesne yönelimli olarak yazılmış, iki dil çalışma süresi, bellek, ölçeklenebilirlik, işlemci kullanımı ve derleme süresi açısından karşılaştırılmıştır.

Uygulamadaki sınıflar şunlardır: `Point`, `Cluster`, `KMeans`, soyut `DistanceMetric` ve ondan türetilen `EuclideanDistance` / `ManhattanDistance`. Mesafe hesabı sanal fonksiyonlarla (çok biçimlilik) yapılır.

Deney parametreleri: K = 8 küme, 20 iterasyon (erken durma yok), N = 10.000 / 50.000 / 100.000 / 500.000 nokta. Her ölçüm 3 kez çalıştırılır.

## Klasör yapısı

```
kmeans-cpp-vs-python/
  cpp/            C++ kaynak kodu (include/, src/) ve Makefile
  python/         Python paketi (kmeans_py/) ve komut satırı programı (main.py)
  benchmark/      veri üretimi, ölçüm, doğruluk kontrolü, özet ve grafik scriptleri
  data/           üretilen CSV veri dosyaları (git'e eklenmez, scriptle yeniden üretilir)
  results/        ölçüm sonuçları (CSV/JSON) ve grafikler (results/figures/*.png)
  report/         Word raporu, raporu üreten script, diyagramlar
  run_all.py      tüm deneyi tek komutla çalıştırır
```

## Gereksinimler

- **C++ derleyicisi:** C++17 destekleyen `g++` (ölçümlerde g++ 11.4 kullanıldı). Başka bir derleyici `CXX` ortam değişkeniyle seçilebilir (örn. `CXX=clang++`).
- **Python 3.10 veya üstü** (ölçümlerde CPython 3.10 kullanıldı).
- **Python paketleri:**
  ```
  pip install numpy pandas matplotlib psutil python-docx
  ```
- **İsteğe bağlı araçlar:**
  - Graphviz (`dot`): UML ve akış diyagramlarını yeniden çizmek için.
  - LibreOffice + Poppler (`pdftotext`): rapordaki içindekiler sayfa numaralarını otomatik doldurmak için. Bunlar yoksa Word'de içindekilere sağ tıklayıp *Alanı Güncelleştir* demek yeterlidir.

### Windows'ta kurulum

1. Python'u https://www.python.org adresinden kurun. Kurulumda "Add python.exe to PATH" kutusunu işaretleyin.
2. g++ için iki yol var:
   - **MSYS2 / MinGW-w64:** https://www.msys2.org adresinden kurun, ardından MSYS2 terminalinde `pacman -S mingw-w64-ucrt-x86_64-gcc` komutunu çalıştırın. `C:\msys64\ucrt64\bin` klasörünü PATH'e ekleyin.
   - **WSL (Ubuntu):** `sudo apt install g++ python3-pip` komutunu çalıştırın ve projeyi Linux'taki gibi çalıştırın.
3. Komut satırında `g++ --version` ve `python --version` komutlarının çalıştığını kontrol edin.

Windows'ta tepe bellek ölçümü `psutil` ile yapılır, C++ tarafında `GetProcessMemoryInfo` kullanılır.

## Tek komutla tüm deney

```bash
python run_all.py            # tam deney + grafikler + Word raporu (birkaç dakika sürer)
python run_all.py --quick    # hızlı test: 10.000 ve 50.000 nokta, 1 tekrar; results/quick_test/ klasörüne yazar, asıl sonuçlara dokunmaz
python run_all.py --no-report
```

`run_all.py` şu adımları sırayla çalıştırır:

1. Sistem bilgisini toplar.
2. Veriyi üretir.
3. C++ programını `-O2` ve `-O0` ile derler.
4. Derleme sürelerini ölçer.
5. Kod satırlarını sayar.
6. Süre, bellek ve CPU ölçümlerini 3 tekrarla yapar.
7. Doğruluk kontrolünü yapar.
8. Özet tabloları ve grafikleri üretir.
9. Raporu `report/MTM4661_KMeans_CPP_Python_Rapor.docx` dosyasına yazar.

Rapordaki **tüm sayılar** `results/` klasöründeki CSV dosyalarından otomatik alınır. Grup bilgileri (isimler, öğrenci numaraları, katkılar, GitHub bağlantısı, ölçümün nerede yapıldığı) `report/report_config.json` dosyasındadır. Bu dosyayı düzenleyip `python report/build_report.py` komutunu çalıştırmak raporu yeniden üretir.

## Elle derleme ve çalıştırma

```bash
# C++
cd cpp
make                              # build/kmeans_O2 ve build/kmeans_O0
# veya: g++ -std=c++17 -O2 -Iinclude src/main.cpp src/KMeans.cpp src/DataLoader.cpp src/ResourceUsage.cpp -o build/kmeans_O2
./build/kmeans_O2 --data ../data/points_100000.csv --metric euclidean --dispatch virtual
#   --dispatch virtual | template | direct   (sanal çağrı maliyeti deneyi)

# Python
cd python
python main.py --data ../data/points_100000.csv --variant oop --metric euclidean
#   --variant oop | slots | inline | numpy
#   --trace-mem  → yalnızca veri yüklemesinin tracemalloc bellek ölçümü
```

Her iki program da sonucu tek satırlık JSON olarak yazar. Bu satırda okuma süresi, fit süresi, inertia, merkezler, küme boyutları ve tepe bellek bulunur.

## Doğruluk

İki dil aynı başlangıç merkezlerini (iki dilde aynı yazılmış LCG, tohum 42) ve aynı toplama sırasını kullanır. Bu yüzden son merkezler **bit düzeyinde aynıdır**. `benchmark/check_correctness.py` her çalıştırmayı C++ `-O2` sonucuyla karşılaştırır ve sonucu `results/correctness.csv` dosyasına yazar.

## Çıktılar

| Dosya | İçerik |
|---|---|
| `results/raw_results.csv` | her çalıştırma bir satır (süre, okuma, duvar saati, user/sys CPU, tepe bellek) |
| `results/summary.csv` | ortalama, standart sapma, en küçük ve en büyük değer |
| `results/speedup.csv`, `scaling.csv`, `memory_model.csv` | oranlar, log-log eğimler, nokta başına bellek |
| `results/dispatch_summary.csv`, `manhattan_summary.csv` | ek deneyler |
| `results/trace_mem*.csv`, `object_sizes.json` | Python nesne belleği |
| `results/compile_times.csv`, `loc.csv`, `system_info.json` | derleme süreleri, kod satırları, deney ortamı |
| `results/figures/*.png` | grafikler (Türkçe etiketli) |

## Yapay zeka kullanımı

Bu projede kod tarafında Claude (Anthropic) yapay zeka asistanından yardım alınmıştır: C++ ve Python kodlarının yazılması, ölçüm ve grafik scriptlerinin hazırlanması, ölçümlerin çalıştırılması ve diyagramların çizilmesi. Rapor metni grup üyeleri tarafından yazılmıştır. Ayrıntılar raporun 6.2 bölümündedir.

## Ölçüm ortamı

Rapordaki ölçümler grup üyesinin kendi bilgisayarında (Intel Core i5-11400H, Windows) yapılmıştır. Ölçümler, bu bilgisayarda Claude masaüstü uygulamasının çalıştırdığı Linux sanal makinesinde yürütülmüştür (Ubuntu 22.04, g++ 11.4, CPython 3.10). Ortam bilgileri `results/system_info.json` dosyasındadır.

Komut süresi sınırlı ortamlarda ölçüm parçalara bölünerek de çalıştırılabilir. Bunun için `run_benchmarks.py` dosyasının `--only-rep`, `--append`, `--no-warmup`, `--no-trace` ve `--trace-only` seçenekleri kullanılır. Yöntem (3 tekrar, tekrar → N → yapılandırma sırası) aynı kalır.
