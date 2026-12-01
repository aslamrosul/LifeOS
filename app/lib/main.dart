import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

import 'data/services/connection_store.dart';
import 'ui/core/theme.dart';
import 'ui/features/shell/adaptive_shell.dart';
import 'ui/features/shell/lifeos_controller.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(LifeOsApp(store: FileConnectionStore()));
}

class LifeOsApp extends StatefulWidget {
  const LifeOsApp({
    super.key,
    required this.store,
    this.httpClient,
    this.autoConnectCompanion = true,
  });

  final ConnectionStore store;
  final http.Client? httpClient;
  final bool autoConnectCompanion;

  @override
  State<LifeOsApp> createState() => _LifeOsAppState();
}

class _LifeOsAppState extends State<LifeOsApp> {
  late final LifeOsController _controller;

  @override
  void initState() {
    super.initState();
    _controller = LifeOsController(
      store: widget.store,
      httpClient: widget.httpClient,
    );
    _controller.initialize();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: _controller,
      builder: (context, _) {
        return MaterialApp(
          title: 'LifeOS',
          debugShowCheckedModeBanner: false,
          theme: LifeOsTheme.build(Brightness.light),
          darkTheme: LifeOsTheme.build(Brightness.dark),
          themeMode: _controller.themeMode,
          home: AdaptiveLifeOsShell(
            controller: _controller,
            autoConnectCompanion: widget.autoConnectCompanion,
          ),
        );
      },
    );
  }
}
