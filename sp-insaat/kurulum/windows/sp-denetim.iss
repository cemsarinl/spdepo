; SP Denetim sunucu kurulumu (Inno Setup 6). "paket" klasörünü iş akışı hazırlar: program + gömülü Python + servis.
#ifndef Surum
  #error Surum verilmeli: ISCC /DSurum=1.1.0 sp-denetim.iss
#endif

[Setup]
AppId={{6B0E5C5E-3A1D-4C0B-9B57-5D0A2C6F8E11}
AppName=SP Denetim
AppVersion={#Surum}
AppPublisher=SP İnşaat
DefaultDirName={autopf}\SP Denetim
DisableWelcomePage=no
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputBaseFilename=SP-Denetim-Sunucu-Kurulum
OutputDir=cikti
SetupIconFile=paket\simge.ico
UninstallDisplayIcon={app}\simge.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=no

[Languages]
Name: "tr"; MessagesFile: "compiler:Languages\Turkish.isl"

[Messages]
tr.WelcomeLabel2=Bu bilgisayar SP Denetim sunucusu olacak. Program bilgisayar açıldığında kendiliğinden çalışır, diğer bilgisayarlar buraya bağlanır.%n%nKurulum için İleri düğmesine basmanız yeterli.

[Files]
Source: "paket\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[INI]
Filename: "{app}\SP Denetim.url"; Section: "InternetShortcut"; Key: "URL"; String: "http://127.0.0.1:8600/"
Filename: "{app}\SP Denetim.url"; Section: "InternetShortcut"; Key: "IconFile"; String: "{app}\simge.ico"
Filename: "{app}\SP Denetim.url"; Section: "InternetShortcut"; Key: "IconIndex"; String: "0"

[Icons]
Name: "{commondesktop}\SP Denetim"; Filename: "{app}\SP Denetim.url"; IconFilename: "{app}\simge.ico"
Name: "{commonprograms}\SP Denetim"; Filename: "{app}\SP Denetim.url"; IconFilename: "{app}\simge.ico"

[Run]
Filename: "{code:IlkAdres}"; Description: "SP Denetim'i şimdi aç"; Flags: postinstall shellexec nowait skipifsilent runasoriginaluser

[UninstallRun]
Filename: "{app}\SPDenetim.exe"; Parameters: "stop"; Flags: runhidden waituntilterminated; RunOnceId: "dur"
Filename: "{app}\SPDenetim.exe"; Parameters: "uninstall"; Flags: runhidden waituntilterminated; RunOnceId: "sil"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""SP Denetim"""; Flags: runhidden waituntilterminated; RunOnceId: "duvar"

[UninstallDelete]
; Veriler (ProgramData\SP Denetim) bilerek silinmez.
Type: filesandordirs; Name: "{app}"

[Code]
var
  Acildi: Boolean;

function Calistir(const Prog, Par: String): Integer;
begin
  if not Exec(Prog, Par, '', SW_HIDE, ewWaitUntilTerminated, Result) then
    Result := -1;
  Log(Prog + ' ' + Par + ' -> ' + IntToStr(Result));
end;

procedure Sart(const Prog, Par, Ne: String);
begin
  if Calistir(Prog, Par) <> 0 then
    RaiseException(Ne + ' yapılamadı. Bilgisayarı yeniden başlatıp kurulumu tekrar çalıştırın.');
end;

function Veri: String;
begin
  Result := ExpandConstant('{commonappdata}\SP Denetim');
end;

function KurulumKodu: String;
var
  Ham: AnsiString;
begin
  Result := '';
  if LoadStringFromFile(Veri + '\KURULUM_KODU.txt', Ham) then
    Result := Trim(String(Ham));
end;

function IlkAdres(Param: String): String;
begin
  Result := 'http://127.0.0.1:8600/';
  if KurulumKodu <> '' then
    Result := Result + '#kod=' + KurulumKodu;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  { Üstüne kurulumda çalışan servis dosyaları kilitler. }
  if FileExists(ExpandConstant('{app}\SPDenetim.exe')) then begin
    Calistir(ExpandConstant('{app}\SPDenetim.exe'), 'stop');
    Calistir(ExpandConstant('{app}\SPDenetim.exe'), 'uninstall');
    Sleep(1500);
  end;
  Result := '';
end;

function Saglikli: Boolean;
var
  H: Variant;
begin
  Result := False;
  try
    H := CreateOleObject('WinHttp.WinHttpRequest.5.1');
    H.SetProxy(1);
    H.SetTimeouts(2000, 2000, 2000, 2000);
    H.Open('GET', 'http://127.0.0.1:8600/saglik', False);
    H.Send('');
    Result := H.Status = 200;
  except
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  App, Netsh, Icacls: String;
  I: Integer;
begin
  if CurStep <> ssPostInstall then
    Exit;
  App := ExpandConstant('{app}');
  Netsh := ExpandConstant('{sys}\netsh.exe');
  Icacls := ExpandConstant('{sys}\icacls.exe');
  WizardForm.StatusLabel.Caption := 'Veri klasörü hazırlanıyor...';
  ForceDirectories(Veri + '\gunluk');
  { Veriyi yalnızca sistem, yöneticiler ve servis hesabı okur: bu bilgisayarı kullanan başkası dosyaları açamaz. }
  Sart(Icacls, '"' + Veri + '" /inheritance:r /grant:r *S-1-5-18:(OI)(CI)F *S-1-5-32-544:(OI)(CI)F *S-1-5-19:(OI)(CI)M', 'Veri klasörü izni');
  Sart(Icacls, '"' + App + '" /grant *S-1-5-19:(OI)(CI)M', 'Program klasörü izni');
  WizardForm.StatusLabel.Caption := 'Servis kuruluyor...';
  Sart(App + '\SPDenetim.exe', 'install', 'Servis kurulumu');
  Sart(ExpandConstant('{sys}\sc.exe'), 'config SPDenetim obj= "NT AUTHORITY\LocalService"', 'Servis hesabı');
  { Yalnızca aynı ağ ve Tailscale; internete açılmaz. }
  Calistir(Netsh, 'advfirewall firewall delete rule name="SP Denetim"');
  Sart(Netsh, 'advfirewall firewall add rule name="SP Denetim" dir=in action=allow protocol=TCP localport=8600 remoteip=LocalSubnet,100.64.0.0/10', 'Güvenlik duvarı izni');
  Sart(App + '\SPDenetim.exe', 'start', 'Servisi başlatma');
  WizardForm.StatusLabel.Caption := 'Program ilk kez açılıyor...';
  for I := 1 to 90 do begin
    Acildi := Saglikli;
    if Acildi then
      Break;
    Sleep(1000);
  end;
  if not Acildi then
    SuppressibleMsgBox('Program kuruldu ama henüz cevap vermiyor. Bir dakika bekleyip masaüstündeki SP Denetim simgesini açın. Açılmazsa 8600 numaralı kapıyı başka bir program kullanıyor olabilir.', mbError, MB_OK, IDOK);
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpFinished) and (KurulumKodu <> '') then
    WizardForm.FinishedLabel.Caption := 'SP Denetim sunucusu çalışıyor.' + #13#10#13#10 + 'İlk kurulum kodunuz: ' + KurulumKodu + #13#10#13#10 +
      'Açılan sayfada yönetici hesabınızı oluşturun. Mac ve diğer bilgisayarların kullanacağı adres, Yönetici > Ayarlar ekranında yazar.';
end;
