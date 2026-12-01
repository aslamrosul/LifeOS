# LifeOS Native App (Android, iOS, macOS, Windows, Linux)

Aplikasi klien lintas 5 platform untuk **LifeOS** yang dibangun dengan Flutter (Dart 3, arsitektur MVVM, nol plugin native berat).

## Menjalankan & Build

```bash
flutter pub get
flutter analyze --fatal-infos
flutter test

# Target build per sistem operasi:
flutter build apk --release                 # Android
flutter build ios --release --no-codesign   # iOS (macOS + Xcode)
flutter build macos --release               # macOS
flutter build windows --release             # Windows
flutter build linux --release               # Linux
```

Lihat panduan pairing LAN dan instalasi lengkap di [`../docs/multi-platform.md`](../docs/multi-platform.md).
