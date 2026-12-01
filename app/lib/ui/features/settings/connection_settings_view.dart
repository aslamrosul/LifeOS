import 'package:flutter/material.dart';

import '../../../domain/models/lifeos_models.dart';
import '../../core/theme.dart';
import '../shell/lifeos_controller.dart';

class ConnectionSettingsView extends StatefulWidget {
  const ConnectionSettingsView({super.key, required this.controller});

  final LifeOsController controller;

  @override
  State<ConnectionSettingsView> createState() => _ConnectionSettingsViewState();
}

class _ConnectionSettingsViewState extends State<ConnectionSettingsView> {
  late final TextEditingController _urlController;
  late final TextEditingController _tokenController;
  late final TextEditingController _companionPortController;
  bool _testing = false;
  String? _statusMessage;
  bool _statusOk = false;

  @override
  void initState() {
    super.initState();
    final cfg = widget.controller.config;
    _urlController = TextEditingController(text: cfg.baseUrl);
    _tokenController = TextEditingController(text: cfg.apiToken);
    _companionPortController = TextEditingController(
      text: cfg.companionPort.toString(),
    );
  }

  @override
  void dispose() {
    _urlController.dispose();
    _tokenController.dispose();
    _companionPortController.dispose();
    super.dispose();
  }

  Future<void> _saveAndTest() async {
    final url = _urlController.text.trim();
    if (url.isEmpty) {
      setState(() {
        _statusOk = false;
        _statusMessage =
            'Masukkan alamat host, misalnya http://192.168.1.6:8130';
      });
      return;
    }
    final port = int.tryParse(_companionPortController.text.trim()) ?? 8135;
    final next = ConnectionConfig(
      baseUrl: url,
      apiToken: _tokenController.text.trim(),
      companionPort: port,
    );

    setState(() {
      _testing = true;
      _statusMessage = null;
    });

    try {
      final info = await widget.controller.testAndSaveConnection(next);
      if (!mounted) return;
      setState(() {
        _statusOk = true;
        _statusMessage =
            'Terhubung ke ${info.app} v${info.version} (${info.platform}).';
      });
    } catch (err) {
      if (!mounted) return;
      setState(() {
        _statusOk = false;
        _statusMessage = err.toString();
      });
    } finally {
      if (mounted) setState(() => _testing = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final palette = context.palette;

    return Scaffold(
      appBar: AppBar(title: const Text('Koneksi & Pengaturan')),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 640),
          child: ListView(
            padding: const EdgeInsets.all(16),
            children: [
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Host Daemon LifeOS',
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w600,
                          color: palette.fg,
                        ),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        'Di desktop lokal gunakan http://127.0.0.1:8130. Di iOS/Android gunakan IP LAN dari perintah "lifeos mobile pair".',
                        style: TextStyle(fontSize: 13, color: palette.muted),
                      ),
                      const SizedBox(height: 14),
                      TextField(
                        key: const Key('settings_url_field'),
                        controller: _urlController,
                        keyboardType: TextInputType.url,
                        decoration: const InputDecoration(
                          labelText: 'Server URL',
                          hintText: 'http://192.168.1.6:8130',
                        ),
                      ),
                      const SizedBox(height: 12),
                      TextField(
                        key: const Key('settings_token_field'),
                        controller: _tokenController,
                        obscureText: true,
                        decoration: const InputDecoration(
                          labelText: 'LAN API Token (opsional di localhost)',
                          hintText: 'Tempel token dari lifeos mobile pair',
                        ),
                      ),
                      const SizedBox(height: 12),
                      TextField(
                        controller: _companionPortController,
                        keyboardType: TextInputType.number,
                        decoration: const InputDecoration(
                          labelText: 'Port Bluey Companion',
                          hintText: '8135',
                        ),
                      ),
                      const SizedBox(height: 16),
                      Wrap(
                        spacing: 10,
                        runSpacing: 8,
                        children: [
                          FilledButton(
                            key: const Key('settings_save_btn'),
                            onPressed: _testing ? null : _saveAndTest,
                            child: Text(
                              _testing ? 'Menguji...' : 'Uji & Simpan',
                            ),
                          ),
                          OutlinedButton(
                            onPressed: () {
                              _urlController.text = 'http://127.0.0.1:8130';
                            },
                            child: const Text('Pakai Localhost'),
                          ),
                        ],
                      ),
                      if (_statusMessage != null) ...[
                        const SizedBox(height: 12),
                        Text(
                          _statusMessage!,
                          style: TextStyle(
                            color: _statusOk ? palette.ok : palette.danger,
                            fontSize: 13,
                            fontWeight: FontWeight.w500,
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 12),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Cara Pairing dari Komputer (Windows / macOS / Linux)',
                        style: TextStyle(
                          fontWeight: FontWeight.w600,
                          color: palette.fg,
                        ),
                      ),
                      const SizedBox(height: 8),
                      Text(
                        '1. Jalankan "lifeos mobile pair" untuk melihat IP LAN dan token.\n'
                        '2. Jalankan "lifeos serve --lan" agar daemon menerima koneksi Wi-Fi lokal.\n'
                        '3. (Opsional) Jalankan "lifeos companion" untuk fitur Bluey WebSocket.',
                        style: TextStyle(
                          color: palette.muted,
                          fontSize: 13,
                          height: 1.55,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
