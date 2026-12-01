import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import '../../domain/models/lifeos_models.dart';

abstract class ConnectionStore {
  Future<ConnectionConfig> loadConfig();
  Future<void> saveConfig(ConnectionConfig config);
  Future<ThemeMode> loadThemeMode();
  Future<void> saveThemeMode(ThemeMode mode);
}

/// Pure-Dart cross-platform JSON store working on Windows, macOS, Linux, iOS, and Android.
class FileConnectionStore implements ConnectionStore {
  FileConnectionStore({File? fileOverride}) : _fileOverride = fileOverride;

  final File? _fileOverride;

  static ConnectionConfig defaultConfigForPlatform() {
    if (kIsWeb) {
      return const ConnectionConfig(baseUrl: 'http://127.0.0.1:8130');
    }
    if (Platform.isWindows || Platform.isMacOS || Platform.isLinux) {
      return const ConnectionConfig(baseUrl: 'http://127.0.0.1:8130');
    }
    // iOS and Android connect to the desktop LifeOS host on LAN.
    return const ConnectionConfig(baseUrl: '');
  }

  File? _resolveFile() {
    if (_fileOverride != null) return _fileOverride;
    if (kIsWeb) return null;
    try {
      if (Platform.isWindows) {
        final home = Platform.environment['USERPROFILE'];
        if (home != null && home.isNotEmpty) {
          return File('$home\\.lifeos\\app_client.json');
        }
      } else if (Platform.isMacOS || Platform.isLinux) {
        final home = Platform.environment['HOME'];
        if (home != null && home.isNotEmpty) {
          return File('$home/.lifeos/app_client.json');
        }
      } else if (Platform.isIOS) {
        final home = Platform.environment['HOME'];
        if (home != null && home.isNotEmpty) {
          return File('$home/Documents/lifeos_client.json');
        }
      } else if (Platform.isAndroid) {
        final sandbox = Directory(
          '/data/user/0/com.aslamrosul.lifeos_app/files',
        );
        if (sandbox.existsSync()) {
          return File('${sandbox.path}/lifeos_client.json');
        }
      }
      return File(
        '${Directory.systemTemp.path}${Platform.pathSeparator}lifeos_client.json',
      );
    } catch (_) {
      return null;
    }
  }

  Future<Map<String, dynamic>> _readAll() async {
    final file = _resolveFile();
    if (file == null) return <String, dynamic>{};
    try {
      if (!await file.exists()) return <String, dynamic>{};
      final raw = await file.readAsString();
      final decoded = jsonDecode(raw);
      if (decoded is Map<String, dynamic>) return decoded;
    } catch (_) {}
    return <String, dynamic>{};
  }

  Future<void> _writeAll(Map<String, dynamic> data) async {
    final file = _resolveFile();
    if (file == null) return;
    try {
      if (!await file.parent.exists()) {
        await file.parent.create(recursive: true);
      }
      await file.writeAsString(jsonEncode(data));
    } catch (_) {}
  }

  @override
  Future<ConnectionConfig> loadConfig() async {
    final data = await _readAll();
    final cfg = data['connection'];
    if (cfg is Map<String, dynamic>) {
      return ConnectionConfig.fromJson(cfg);
    }
    return defaultConfigForPlatform();
  }

  @override
  Future<void> saveConfig(ConnectionConfig config) async {
    final data = await _readAll();
    data['connection'] = config.toJson();
    await _writeAll(data);
  }

  @override
  Future<ThemeMode> loadThemeMode() async {
    final data = await _readAll();
    return switch (data['themeMode']) {
      'light' => ThemeMode.light,
      'dark' => ThemeMode.dark,
      _ => ThemeMode.dark,
    };
  }

  @override
  Future<void> saveThemeMode(ThemeMode mode) async {
    final data = await _readAll();
    data['themeMode'] = mode.name;
    await _writeAll(data);
  }
}

class MemoryConnectionStore implements ConnectionStore {
  MemoryConnectionStore({
    ConnectionConfig? initialConfig,
    ThemeMode initialThemeMode = ThemeMode.dark,
  }) : _config =
           initialConfig ??
           const ConnectionConfig(baseUrl: 'http://127.0.0.1:8130'),
       _themeMode = initialThemeMode;

  ConnectionConfig _config;
  ThemeMode _themeMode;

  @override
  Future<ConnectionConfig> loadConfig() async => _config;

  @override
  Future<void> saveConfig(ConnectionConfig config) async {
    _config = config;
  }

  @override
  Future<ThemeMode> loadThemeMode() async => _themeMode;

  @override
  Future<void> saveThemeMode(ThemeMode mode) async {
    _themeMode = mode;
  }
}
