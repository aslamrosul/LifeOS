# Panduan Multi-Platform LifeOS (Windows, Linux, macOS, Android, iOS)

LifeOS mendukung **5 platform** melalui dua lapis yang saling terhubung:

1. **Core Host (Windows, Linux, macOS)** — Python stdlib (`lifeos.py`, daemon HTTP/API, vault Obsidian, agent detector, Bluey Companion WebSocket).
2. **Klien Native & PWA (Android, iOS, macOS, Windows, Linux)** — aplikasi native Flutter di folder [`app/`](../app/) dan dashboard PWA mobile di [`web/`](../web/).

---

## Ringkasan Dukungan OS

| Platform | Core CLI & Daemon | Dashboard Web / PWA | Aplikasi Native (`app/`) | Bluey Companion |
|---|---|---|---|---|
| **Windows 10/11** | ✅ `lifeos.exe` / Python | ✅ Browser & PWA | ✅ `flutter build windows` | ✅ Win32 tracker + overlay |
| **Linux** | ✅ Python 3.10+ (`install.sh`) | ✅ Browser & PWA | ✅ `flutter build linux` | ✅ X11 / xdotool tracker |
| **macOS** | ✅ Python 3.10+ (`install.sh`) | ✅ Browser & PWA | ✅ `flutter build macos` | ✅ CoreGraphics tracker |
| **Android** | via Host LAN / Telegram | ✅ Chrome Install App (PWA) | ✅ `flutter build apk` | ✅ WebSocket + PWA / Flutter |
| **iOS / iPadOS** | via Host LAN / Telegram | ✅ Safari Add to Home Screen | ✅ `flutter build ios` | ✅ WebSocket + PWA / Flutter |

---

## 1. Menyalakan Host di Komputer (Windows / Linux / macOS)

Untuk menerima koneksi dari HP Android, iPhone/iPad, atau komputer lain di Wi-Fi lokal:

```bash
# 1. Buat atau tampilkan alamat LAN + API token pairing (disimpan aman di ~/.lifeos/secrets.json)
lifeos mobile pair

# 2. Jalankan daemon dengan akses LAN ber-token
lifeos serve --lan

# 3. (Opsional) Jalankan Bluey Companion (port 8135)
lifeos companion
```

Keamanan mode LAN:
- Permintaan dari `127.0.0.1` / `localhost` tetap berjalan lokal seperti biasa.
- Permintaan dari perangkat LAN lain **wajib** menyertakan `Authorization: Bearer <token>` (atau `?token=<token>` saat pairing PWA pertama kali).
- Header `Host` publik ditolak (`403 Forbidden`) untuk mencegah DNS rebinding.
- Rotasi token kapan saja dengan `lifeos mobile rotate`.

---

## 2. Pemakaian di Android & iOS Tanpa Build (PWA)

1. Pastikan HP dan komputer berada di jaringan Wi-Fi yang sama (atau Tailscale).
2. Jalankan `lifeos serve --lan` dan `lifeos mobile pair` di komputer.
3. Buka tautan pairing (`http://<IP-LAN>:8130/?token=<TOKEN>`) di:
   - **iOS (Safari)**: ketuk ikon Share > **Add to Home Screen**.
   - **Android (Chrome)**: ketuk menu titik tiga > **Install App / Add to Home Screen**.
4. Token otomatis tersimpan di perangkat dan dibersihkan dari address bar.

---

## 3. Build Aplikasi Native Flutter (`app/`) untuk 5 Platform

Prasyarat: [Flutter SDK](https://docs.flutter.dev/get-started/install) (channel `stable`, Dart 3.8+).

```bash
cd app
flutter pub get
flutter analyze --fatal-infos
flutter test
```

### Build per Platform

| Target OS | Perintah Build | Catatan |
|---|---|---|
| **Android (APK)** | `flutter build apk --release` | Output: `app/build/app/outputs/flutter-apk/app-release.apk` |
| **Android (AAB)** | `flutter build appbundle --release` | Siap unggah ke Google Play Console |
| **iOS** | `flutter build ios --release --no-codesign` | Butuh macOS + Xcode (untuk install ke iPhone aktifkan signing di `ios/Runner.xcworkspace`) |
| **macOS** | `flutter build macos --release` | Output `.app` di `app/build/macos/Build/Products/Release/` |
| **Windows** | `flutter build windows --release` | Butuh Visual Studio Desktop C++ workload |
| **Linux** | `flutter build linux --release` | Butuh `clang cmake ninja-build pkg-config libgtk-3-dev` |

Setelah aplikasi terbuka:
- Di desktop (**Windows / macOS / Linux**), aplikasi otomatis mengarah ke `http://127.0.0.1:8130`.
- Di mobile (**Android / iOS**), buka **Koneksi & Pengaturan** (ikon slider kanan atas), isi `Server URL` (`http://<IP-LAN>:8130`) dan `LAN API Token` dari `lifeos mobile pair`, lalu tekan **Uji & Simpan**.
