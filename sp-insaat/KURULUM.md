# Kurulum

Gereken: Python 3.11 veya üstü, sürekli açık bir bilgisayar ya da kiralık sunucu. 2 GB bellek yeter.

## Linux sunucu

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

## Windows

1. python.org'dan Python kurun ("Add to PATH" işaretli), klasörü `C:\sp-denetim` altına açın.
2. Komut satırında: `cd C:\sp-denetim`, `python -m venv .venv`, `.venv\Scripts\pip install -r requirements.txt`
3. Görev Zamanlayıcı'da yeni görev: "Bilgisayar açılınca", "Kullanıcı oturum açmasa da çalıştır". Program `C:\sp-denetim\.venv\Scripts\python.exe`, bağımsız değişken `baslat.py`, başlangıç yeri `C:\sp-denetim`. "Görevi şu süreden sonra durdur" kutusunu kaldırın.
4. Kurulum kodu `C:\sp-denetim\data\KURULUM_KODU.txt` dosyasındadır. `data` klasörünü yalnızca yönetici hesabının açabilmesini sağlayın.

## İlk açılış

Tarayıcıda programı açın, kurulum kodunu girip yönetici hesabınızı oluşturun. Ardından:

1. Adınıza tıklayıp **iki adımlı girişi** açın.
2. Yönetici › Kullanıcılar: finans müdürü hesabını ekleyin.
3. Yönetici › Ayarlar: e-posta sunucusu, Claude API anahtarı, rapor günü.
4. Tanımlar: hesaplar (banka, kasa, kart), cariler, projeler. Açılış bakiyelerini siz girin.

## Uzaktan erişim

Program başlangıçta yalnızca kendi bilgisayarından açılır. **8600 numaralı kapıyı doğrudan internete açmayın**, şifreler şifresiz gider. İki güvenli yol var:

- **Alan adı + HTTPS:** aynı sunucuya [Caddy](https://caddyserver.com/docs/install) kurun. `/etc/caddy/Caddyfile` içine aşağıdakini yazıp `sudo systemctl reload caddy` çalıştırın. Sertifikayı kendisi alır.

  ```
  denetim.firmaniz.com {
      reverse_proxy 127.0.0.1:8600
  }
  ```

- **VPN (Tailscale, WireGuard):** program yalnızca sizin cihazlarınıza görünür. Ofis bilgisayarı sunucu olacaksa en kolayı budur. `SP_ADRES` değişkenine sunucunun VPN adresini yazın.

Yalnızca ofis ağında kullanılacaksa `SP_ADRES=0.0.0.0` yeterlidir.

## Güncelleme

Uzaktan, programın içinden: Yönetici › Ayarlar › **Paket seç ve güncelle**. Program yedek alır, yeni sürümü kurar, yeniden başlar. Yeni sürüm 90 saniye içinde açılmazsa önceki sürüme ve yedeğe kendiliğinden döner.

Paket üretmek için `SURUM` dosyasındaki numarayı yükseltip `python araclar/paket_yap.py "ne değişti"` çalıştırın; dosya `paketler/` altına düşer. Yalnızca kendi ürettiğiniz paketi yükleyin: paket, sunucuda program çalıştırma yetkisi demektir. `baslat.py` paketle güncellenmez.

## Yedek

Her gece veritabanının yedeği veri klasöründeki `yedekler/` altına alınır. Bu, disk bozulursa işe yaramaz. Haftada bir Ayarlar ekranından tam yedeği (belgelerle) indirip başka yerde saklayın ya da veri klasörünü gece başka bir makineye kopyalatın.

Geri yüklemek: programı durdurun, yedekteki dosyaları veri klasörüne koyun (`spinsaat.db-wal` ve `-shm` varsa silin), yeniden başlatın. Güvenlik için yedekte e-posta şifresi ve API anahtarı bulunmaz, Ayarlar ekranından yeniden girin.

## Yapay zekâ ve kişisel veri

Anahtar girilince PDF ekstreler, haftalık rapor özetleri ve içlerindeki kişi ve firma bilgileri Anthropic'e gönderilir. Anahtar girilmezse hiçbir veri dışarı çıkmaz: Excel/CSV ekstreler ve kural denetimi yine çalışır. Açmadan önce KVKK yönünden değerlendirin.
