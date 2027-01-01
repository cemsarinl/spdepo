# Kurulum

İki kurulum dosyası var:

| Dosya | Nereye |
|---|---|
| `SP-Denetim-Sunucu-Kurulum.exe` | Kayıtların duracağı, sürekli açık Windows bilgisayar (Windows 10/11 ya da Server 2019 ve üstü, 64 bit) |
| `SP-Denetim-Mac-Kurulum.pkg` | Yöneticinin Mac'i (macOS 12 ve üstü) |

Diğer bilgisayarlara kurulum gerekmez, tarayıcıdan bağlanırlar.

## 1. Sunucu (Windows)

1. `SP-Denetim-Sunucu-Kurulum.exe` dosyasını açın. Windows "bilgisayarınızı korudu" derse **Ek bilgi › Yine de çalıştır**. Dosya ücretli bir sertifikayla imzalı olmadığı için sorar.
2. **İleri**, sonra **Son**. Python ve gereken her şey dosyanın içindedir.
3. Açılan sayfada kurulum kodu dolu gelir. Yönetici hesabınızı oluşturun.

Program bilgisayar açılınca kendiliğinden çalışır. Bilgisayarın uyku ayarını kapatın, uyuyan sunucuya kimse bağlanamaz.

Kayıtlar `C:\ProgramData\SP Denetim` klasöründedir ve yalnızca Windows yöneticileri açabilir. Finans müdürü sunucu bilgisayarı kullanacaksa Windows hesabı **standart kullanıcı** olsun. Programı kaldırmak kayıtları silmez.

## 2. Mac

1. `SP-Denetim-Mac-Kurulum.pkg` dosyasına çift tıklayın. Mac engellerse: **Sistem Ayarları › Gizlilik ve Güvenlik**, en altta **Yine de Aç**. Bu yalnızca ilk kurulumda olur; dosya Apple'ın ücretli geliştirici sertifikasıyla imzalı değildir.
2. **Sürdür › Yükle**. Uygulama Uygulamalar klasörüne kendisi yerleşir ve açılır.
3. Sunucunun adresini yazın (örneğin `192.168.1.20`). Adres, sunucuda Yönetici › Ayarlar › "Diğer bilgisayarlardan bağlanma" bölümünde yazar. macOS yerel ağa erişim sorarsa izin verin.

Adresi sonradan değiştirmek için menüden SP Denetim › Sunucu Adresini Değiştir.

## 3. Diğer bilgisayarlar

Tarayıcıda sunucunun adresini açıp sık kullanılanlara ekleyin. Chrome ve Edge'de menüden kısayol oluşturulabilir.

## İlk açılış

Tarayıcıda programı açın, kurulum kodunu girip yönetici hesabınızı oluşturun. Ardından:

1. Adınıza tıklayıp **iki adımlı girişi** açın.
2. Yönetici › Kullanıcılar: finans müdürü hesabını ekleyin.
3. Yönetici › Ayarlar: e-posta sunucusu, Gemini anahtarı, rapor günü.
4. Tanımlar: hesaplar (banka, kasa, kart), cariler, projeler. Açılış bakiyelerini siz girin.

## Ofis dışından bağlanmak

Windows kurulumu yalnızca aynı ağa ve Tailscale'e izin verir. **8600 numaralı kapıyı modemden internete açmayın**, şifreler şifresiz gider.

En kolayı [Tailscale](https://tailscale.com/download): sunucuya ve Mac'e kurup aynı hesapla girin, Mac uygulamasına sunucunun Tailscale adresini (`100.` ile başlar) yazın. Bağlantı şifrelenir ve sunucuyu yalnızca sizin cihazlarınız görür.

Ofis ağında trafik şifresizdir. Ağa yabancıların bağlandığı bir yerde ofis içinde de Tailscale kullanın.

## Güncelleme

Uzaktan, programın içinden (Mac'ten de): Yönetici › Ayarlar › **Paket seç ve güncelle**. Program yedek alır, yeni sürümü kurar, yeniden başlar. Yeni sürüm açılmazsa önceki sürüme ve yedeğe kendiliğinden döner.

Paket üretmek için `SURUM` dosyasındaki numarayı yükseltip `python araclar/paket_yap.py "ne değişti"` çalıştırın; dosya `paketler/` altına düşer. Yalnızca kendi ürettiğiniz paketi yükleyin: paket, sunucuda program çalıştırma yetkisi demektir.

Yeni `.exe` dosyasını eskisinin üstüne kurmak da güvenlidir, kayıtlar korunur. Kurulum dosyalarını `.github/workflows/sp-denetim-kurulum.yml` gerçek Windows ve macOS makinelerinde üretir ve dener.

## Yedek

Her gece veritabanının yedeği veri klasöründeki `yedekler/` altına alınır. Bu, disk bozulursa işe yaramaz. Haftada bir Ayarlar ekranından tam yedeği (belgelerle) indirip başka yerde saklayın ya da veri klasörünü gece başka bir makineye kopyalatın.

Geri yüklemek: programı durdurun, yedekteki dosyaları veri klasörüne koyun (`spinsaat.db-wal` ve `-shm` varsa silin), yeniden başlatın. Güvenlik için yedekte e-posta şifresi ve API anahtarı bulunmaz, Ayarlar ekranından yeniden girin.

Windows'ta programı durdurmak ve başlatmak: Hizmetler (services.msc) › SP Denetim.

## Yapay zekâ (Gemini)

1. [aistudio.google.com/apikey](https://aistudio.google.com/apikey) adresinden anahtar alın ve projeye **faturalandırma hesabı bağlayın**. Google, ücretsiz kullanımda gönderilen verileri ürünlerini geliştirmek için kullanır ve insanlar okuyabilir; ücretli kullanımda bunu yapmadığını bildirir.
2. Yönetici › Ayarlar › Yapay zekâ bölümüne yapıştırıp kaydedin, **Gemini bağlantısını dene** düğmesine basın.

Anahtar girilince PDF ekstreler, haftalık rapor özetleri ve içlerindeki kişi ve firma bilgileri Google'a gider. Program Gemini'nin oturum saklama özelliğini kapalı tutar; Google kötüye kullanım denetimi için kayıtları sınırlı süre tutabilir. Açmadan önce KVKK yönünden değerlendirin. Anahtar girilmezse hiçbir veri dışarı çıkmaz: Excel/CSV ekstreler ve kural denetimi yine çalışır.

## Linux sunucu (isteğe bağlı)

Klasörü `/opt/sp-denetim` altına açın, sonra:

```bash
sudo useradd --system --home /opt/sp-denetim spdenetim
sudo mkdir -p /var/lib/sp-denetim
cd /opt/sp-denetim
sudo python3 -m venv .venv
sudo .venv/bin/pip install -r requirements.txt
sudo chown -R spdenetim: /opt/sp-denetim /var/lib/sp-denetim
sudo chmod 700 /var/lib/sp-denetim
```

`/etc/systemd/system/sp-denetim.service`:

```ini
[Unit]
After=network-online.target

[Service]
User=spdenetim
WorkingDirectory=/opt/sp-denetim
Environment=SP_VERI=/var/lib/sp-denetim
ExecStart=/opt/sp-denetim/.venv/bin/python baslat.py
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now sp-denetim
sudo cat /var/lib/sp-denetim/KURULUM_KODU.txt
```
