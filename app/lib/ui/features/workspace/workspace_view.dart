import 'package:flutter/material.dart';

import '../../core/theme.dart';
import '../../core/widgets/state_views.dart';
import '../shell/lifeos_controller.dart';

class WorkspaceView extends StatefulWidget {
  const WorkspaceView({
    super.key,
    required this.controller,
    required this.onOpenSettings,
  });

  final LifeOsController controller;
  final VoidCallback onOpenSettings;

  @override
  State<WorkspaceView> createState() => _WorkspaceViewState();
}

class _WorkspaceViewState extends State<WorkspaceView> {
  int _section = 0;
  String _query = '';

  @override
  void initState() {
    super.initState();
    if (widget.controller.agents.isEmpty &&
        widget.controller.config.normalizedBaseUrl.isNotEmpty) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        widget.controller.refreshWorkspace();
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final palette = context.palette;

    return ListenableBuilder(
      listenable: widget.controller,
      builder: (context, _) {
        if (widget.controller.config.normalizedBaseUrl.isEmpty) {
          return EmptyStateView(
            title: 'Belum terhubung',
            description:
                'Sambungkan ke host LifeOS untuk melihat daftar agent AI, repository git, dan riwayat sesi.',
            actionLabel: 'Atur koneksi',
            onAction: widget.onOpenSettings,
          );
        }

        return Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 1040),
            child: Column(
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
                  child: Column(
                    children: [
                      SegmentedButton<int>(
                        segments: [
                          ButtonSegment(
                            value: 0,
                            label: Text(
                              'Agent (${widget.controller.agents.length})',
                            ),
                          ),
                          ButtonSegment(
                            value: 1,
                            label: Text(
                              'Repo (${widget.controller.repos.length})',
                            ),
                          ),
                          ButtonSegment(
                            value: 2,
                            label: Text(
                              'Sesi (${widget.controller.sessions.length})',
                            ),
                          ),
                        ],
                        selected: <int>{_section},
                        onSelectionChanged: (s) =>
                            setState(() => _section = s.first),
                      ),
                      const SizedBox(height: 10),
                      TextField(
                        onChanged: (v) =>
                            setState(() => _query = v.trim().toLowerCase()),
                        decoration: const InputDecoration(
                          prefixIcon: Icon(Icons.search, size: 20),
                          hintText: 'Saring agent, repo, atau judul sesi...',
                        ),
                      ),
                    ],
                  ),
                ),
                Expanded(child: _buildBody(palette)),
              ],
            ),
          ),
        );
      },
    );
  }

  Widget _buildBody(LifeOsPalette palette) {
    if (widget.controller.loadingWorkspace &&
        widget.controller.agents.isEmpty &&
        widget.controller.repos.isEmpty) {
      return const LoadingStateView(message: 'Memuat data workspace...');
    }

    if (widget.controller.error != null &&
        widget.controller.agents.isEmpty &&
        widget.controller.repos.isEmpty) {
      return ErrorStateView(
        title: 'Gagal memuat workspace',
        message: widget.controller.error!,
        onRetry: widget.controller.refreshWorkspace,
        onOpenSettings: widget.onOpenSettings,
      );
    }

    return RefreshIndicator(
      onRefresh: widget.controller.refreshWorkspace,
      child: switch (_section) {
        0 => _buildAgents(palette),
        1 => _buildRepos(palette),
        _ => _buildSessions(palette),
      },
    );
  }

  Widget _buildAgents(LifeOsPalette palette) {
    final items = widget.controller.agents.where((a) {
      if (_query.isEmpty) return true;
      return '${a.name} ${a.familyLabel} ${a.kind}'.toLowerCase().contains(
        _query,
      );
    }).toList();

    if (items.isEmpty) {
      return EmptyStateView(
        title: 'Tidak ada agent cocok',
        description:
            'Coba ubah filter pencarian atau jalankan Pindai di Hari Ini.',
        actionLabel: 'Muat ulang',
        onAction: widget.controller.refreshWorkspace,
      );
    }

    return ListView.separated(
      padding: const EdgeInsets.all(16),
      itemCount: items.length,
      separatorBuilder: (_, _) => const SizedBox(height: 8),
      itemBuilder: (context, i) {
        final a = items[i];
        return Card(
          child: ListTile(
            title: Text(
              a.name,
              style: TextStyle(color: palette.fg, fontWeight: FontWeight.w600),
            ),
            subtitle: Text(
              '${a.familyLabel} · ${a.kind} · ${a.sessions >= 0 ? '${a.sessions} sesi' : 'sesi ?'}',
              style: TextStyle(color: palette.muted, fontSize: 12.5),
            ),
            trailing: Text(
              a.installed ? 'Terpasang' : 'Tidak ada',
              style: TextStyle(
                color: a.installed ? palette.ok : palette.faint,
                fontWeight: FontWeight.w600,
                fontSize: 12,
              ),
            ),
          ),
        );
      },
    );
  }

  Widget _buildRepos(LifeOsPalette palette) {
    final items = widget.controller.repos.where((r) {
      if (_query.isEmpty) return true;
      return '${r.name} ${r.branch} ${r.lastSubject}'.toLowerCase().contains(
        _query,
      );
    }).toList();

    if (items.isEmpty) {
      return EmptyStateView(
        title: 'Tidak ada repository ditemukan',
        description:
            'Jalankan Pindai di tab Hari Ini untuk mengindeks repo git.',
        actionLabel: 'Muat ulang',
        onAction: widget.controller.refreshWorkspace,
      );
    }

    return ListView.separated(
      padding: const EdgeInsets.all(16),
      itemCount: items.length,
      separatorBuilder: (_, _) => const SizedBox(height: 8),
      itemBuilder: (context, i) {
        final r = items[i];
        return Card(
          child: ListTile(
            title: Text(
              r.name,
              style: TextStyle(color: palette.fg, fontWeight: FontWeight.w600),
            ),
            subtitle: Text(
              '${r.branch.isEmpty ? 'main' : r.branch}'
              '${r.lastSubject.isNotEmpty ? ' · ${r.lastSubject}' : ''}',
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(color: palette.muted, fontSize: 12.5),
            ),
            trailing: Text(
              r.dirtyFiles > 0 ? '${r.dirtyFiles} ubah' : 'bersih',
              style: TextStyle(
                color: r.dirtyFiles > 0 ? palette.warn : palette.ok,
                fontWeight: FontWeight.w600,
                fontSize: 12,
              ),
            ),
          ),
        );
      },
    );
  }

  Widget _buildSessions(LifeOsPalette palette) {
    final items = widget.controller.sessions.where((s) {
      if (_query.isEmpty) return true;
      return '${s.agentId} ${s.title} ${s.cwd}'.toLowerCase().contains(_query);
    }).toList();

    if (items.isEmpty) {
      return EmptyStateView(
        title: 'Belum ada sesi tercatat',
        description: 'Sesi dari semua agent AI akan tampil setelah pemindaian.',
        actionLabel: 'Muat ulang',
        onAction: widget.controller.refreshWorkspace,
      );
    }

    return ListView.separated(
      padding: const EdgeInsets.all(16),
      itemCount: items.length,
      separatorBuilder: (_, _) => const SizedBox(height: 8),
      itemBuilder: (context, i) {
        final s = items[i];
        return Card(
          child: ListTile(
            title: Text(
              s.title.isEmpty ? '(tanpa judul)' : s.title,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(color: palette.fg, fontWeight: FontWeight.w600),
            ),
            subtitle: Text(
              '${s.agentId}${s.cwd.isNotEmpty ? ' · ${s.cwd}' : ''}',
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(color: palette.muted, fontSize: 12.5),
            ),
          ),
        );
      },
    );
  }
}
