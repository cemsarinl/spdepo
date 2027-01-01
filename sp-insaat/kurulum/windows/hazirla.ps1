# paket klasörünü hazırlar: program dosyaları, gömülü Python, bağımlılıklar, servis sarmalayıcı, simge.
param([Parameter(Mandatory)][string]$PythonSurum)
$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'
$burada = $PSScriptRoot; $kok = Resolve-Path "$burada\..\.."; $p = "$burada\paket"
New-Item -ItemType Directory -Force $p, "$p\python" | Out-Null
Copy-Item "$kok\app", "$kok\web", "$kok\baslat.py", "$kok\requirements.txt", "$kok\SURUM" $p -Recurse -Force
Invoke-WebRequest "https://www.python.org/ftp/python/$PythonSurum/python-$PythonSurum-embed-amd64.zip" -OutFile "$burada\py.zip"
Expand-Archive "$burada\py.zip" "$p\python" -Force
if ((Get-AuthenticodeSignature "$p\python\python.exe").Status -ne 'Valid') { throw 'Python imzası geçersiz' }
$pth = Get-ChildItem "$p\python\python*._pth"
@((Get-ChildItem "$p\python\python3*.zip").Name, '.', 'Lib\site-packages', 'import site') | Set-Content $pth.FullName -Encoding ascii
# pip de konur: içerden güncelleme yeni bileşen isterse gerekir.
python -m pip install -q --target "$p\python\Lib\site-packages" --only-binary=:all: pip -r "$kok\requirements.txt"
if ($LASTEXITCODE) { throw 'Bileşenler kurulamadı' }
Invoke-WebRequest 'https://github.com/winsw/winsw/releases/download/v2.12.0/WinSW.NET461.exe' -OutFile "$p\SPDenetim.exe"
if ((Get-FileHash "$p\SPDenetim.exe").Hash -ne 'B5066B7BBDFBA1293E5D15CDA3CAAEA88FBEAB35BD5B38C41C913D492AADFC4F') { throw 'Servis dosyası beklenen dosya değil' }
Copy-Item "$burada\SPDenetim.xml" $p
python -m pip install -q pillow
python -c "from PIL import Image; import sys; Image.open(sys.argv[1]).save(sys.argv[2], sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])" "$kok\kurulum\simge.png" "$p\simge.ico"
if ($LASTEXITCODE) { throw 'Simge üretilemedi' }
