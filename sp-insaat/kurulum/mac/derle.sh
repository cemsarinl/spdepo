#!/bin/bash
# macOS üzerinde çalışır: uygulamayı derler, Uygulamalar'a kendisi yerleşen .pkg üretir. Çıktı: cikti/SP-Denetim-Mac-Kurulum.pkg
set -euo pipefail
cd "$(dirname "$0")"
S=$(tr -d '[:space:]' < ../../SURUM); K="paket/SP Denetim.app/Contents"
mkdir -p "$K/MacOS" "$K/Resources" cikti ara.iconset
for m in arm64 x86_64; do swiftc -O -target $m-apple-macos12.0 SPDenetim.swift -o ara-$m; done
lipo -create ara-arm64 ara-x86_64 -output "$K/MacOS/SPDenetim"
for n in 16 32 128 256 512; do
  sips -z $n $n ../simge.png --out ara.iconset/icon_${n}x$n.png >/dev/null
  sips -z $((n*2)) $((n*2)) ../simge.png --out ara.iconset/icon_${n}x$n@2x.png >/dev/null
done
iconutil -c icns ara.iconset -o "$K/Resources/simge.icns"
cat > "$K/Info.plist" <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>SP Denetim</string>
<key>CFBundleDisplayName</key><string>SP Denetim</string>
<key>CFBundleIdentifier</key><string>com.spinsaat.denetim</string>
<key>CFBundleExecutable</key><string>SPDenetim</string>
<key>CFBundleIconFile</key><string>simge</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>$S</string>
<key>CFBundleVersion</key><string>$S</string>
<key>CFBundleDevelopmentRegion</key><string>tr</string>
<key>LSMinimumSystemVersion</key><string>12.0</string>
<key>LSApplicationCategoryType</key><string>public.app-category.finance</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSLocalNetworkUsageDescription</key><string>Ofisinizdeki SP Denetim sunucusuna bağlanmak için gerekir.</string>
<key>NSAppTransportSecurity</key><dict><key>NSAllowsArbitraryLoads</key><true/></dict>
</dict></plist>
P
codesign --force --sign - "paket/SP Denetim.app"
# Kurulum, uygulamayı diskte bulduğu başka bir kopyanın yerine değil her zaman Uygulamalar'a koysun.
pkgbuild --analyze --root paket parca.plist
/usr/libexec/PlistBuddy -c "Set :0:BundleIsRelocatable false" parca.plist
pkgbuild --root paket --component-plist parca.plist --scripts betik --install-location /Applications --identifier com.spinsaat.denetim --version "$S" ara.pkg
cat > dagitim.xml <<D
<?xml version="1.0" encoding="utf-8"?>
<installer-gui-script minSpecVersion="2">
<title>SP Denetim</title>
<welcome file="karsilama.html" mime-type="text/html"/>
<options customize="never" require-scripts="false" hostArchitectures="arm64,x86_64"/>
<domains enable_anywhere="false" enable_currentUserHome="false" enable_localSystem="true"/>
<os-version min="12.0"/>
<choices-outline><line choice="c"/></choices-outline>
<choice id="c" visible="false"><pkg-ref id="com.spinsaat.denetim"/></choice>
<pkg-ref id="com.spinsaat.denetim" version="$S">ara.pkg</pkg-ref>
</installer-gui-script>
D
productbuild --distribution dagitim.xml --package-path . --resources kaynak cikti/SP-Denetim-Mac-Kurulum.pkg
