import 'package:flutter/material.dart';

import '../../core/theme.dart';
import '../capture/capture_chat_view.dart';
import '../companion/bluey_companion_view.dart';
import '../settings/connection_settings_view.dart';
import '../tasks/tasks_view.dart';
import '../today/today_view.dart';
import '../workspace/workspace_view.dart';
import 'lifeos_controller.dart';

const double _wideBreakpoint = 720.0;

class AdaptiveLifeOsShell extends StatefulWidget {
  const AdaptiveLifeOsShell({
    super.key,
    required this.controller,
    this.autoConnectCompanion = true,
  });

  final LifeOsController controller;
  final bool autoConnectCompanion;

  @override
  State<AdaptiveLifeOsShell> createState() => _AdaptiveLifeOsShellState();
}

class _AdaptiveLifeOsShellState extends State<AdaptiveLifeOsShell> {
  int _index = 0;

  static const _destinations =
      <({String label, IconData icon, IconData selected})>[
        (
          label: 'Hari Ini',
          icon: Icons.dashboard_outlined,
          selected: Icons.dashboard,
        ),
        (
          label: 'Tugas',
          icon: Icons.check_circle_outline,
          selected: Icons.check_circle,
        ),
        (
          label: 'Catat',
          icon: Icons.edit_note_outlined,
          selected: Icons.edit_note,
        ),
        (label: 'Workspace', icon: Icons.hub_outlined, selected: Icons.hub),
        (label: 'Bluey', icon: Icons.face_outlined, selected: Icons.face),
      ];

  void _openSettings() {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => ConnectionSettingsView(controller: widget.controller),
      ),
    );
  }

  Widget _currentPage() {
    return switch (_index) {
      0 => TodayView(
        controller: widget.controller,
        onOpenSettings: _openSettings,
      ),
      1 => TasksView(
        controller: widget.controller,
        onOpenSettings: _openSettings,
      ),
      2 => CaptureChatView(
        controller: widget.controller,
        onOpenSettings: _openSettings,
      ),
      3 => WorkspaceView(
        controller: widget.controller,
        onOpenSettings: _openSettings,
      ),
      _ => BlueyCompanionView(
        controller: widget.controller,
        autoConnect: widget.autoConnectCompanion,
      ),
    };
  }

  @override
  Widget build(BuildContext context) {
    final palette = context.palette;

    return LayoutBuilder(
      builder: (context, constraints) {
        final isWide = constraints.maxWidth >= _wideBreakpoint;
        final isDark = Theme.of(context).brightness == Brightness.dark;

        return Scaffold(
          appBar: AppBar(
            title: Row(
              children: [
                Container(
                  width: 28,
                  height: 28,
                  decoration: BoxDecoration(
                    color: palette.accent,
                    borderRadius: BorderRadius.circular(7),
                  ),
                  alignment: Alignment.center,
                  child: const Text(
                    'L',
                    style: TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.w700,
                      fontSize: 15,
                    ),
                  ),
                ),
                const SizedBox(width: 10),
                const Text(
                  'LifeOS',
                  style: TextStyle(fontWeight: FontWeight.w700, fontSize: 17),
                ),
              ],
            ),
            actions: [
              IconButton(
                tooltip: isDark
                    ? 'Ganti ke tema terang'
                    : 'Ganti ke tema gelap',
                onPressed: widget.controller.toggleTheme,
                icon: Icon(
                  isDark ? Icons.light_mode_outlined : Icons.dark_mode_outlined,
                ),
              ),
              IconButton(
                key: const Key('open_settings_btn'),
                tooltip: 'Koneksi & Pengaturan',
                onPressed: _openSettings,
                icon: const Icon(Icons.tune_outlined),
              ),
              const SizedBox(width: 4),
            ],
          ),
          body: isWide
              ? Row(
                  children: [
                    NavigationRail(
                      key: const Key('desktop_nav_rail'),
                      selectedIndex: _index,
                      extended: constraints.maxWidth >= 1020,
                      onDestinationSelected: (i) => setState(() => _index = i),
                      destinations: [
                        for (final d in _destinations)
                          NavigationRailDestination(
                            icon: Icon(d.icon),
                            selectedIcon: Icon(d.selected),
                            label: Text(d.label),
                          ),
                      ],
                    ),
                    const VerticalDivider(width: 1),
                    Expanded(child: _currentPage()),
                  ],
                )
              : _currentPage(),
          bottomNavigationBar: isWide
              ? null
              : NavigationBar(
                  key: const Key('mobile_nav_bar'),
                  selectedIndex: _index,
                  onDestinationSelected: (i) => setState(() => _index = i),
                  destinations: [
                    for (final d in _destinations)
                      NavigationDestination(
                        icon: Icon(d.icon),
                        selectedIcon: Icon(d.selected),
                        label: d.label,
                      ),
                  ],
                ),
        );
      },
    );
  }
}
