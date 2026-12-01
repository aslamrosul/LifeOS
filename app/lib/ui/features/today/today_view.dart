import 'package:flutter/material.dart';

import '../../core/theme.dart';
import '../../core/widgets/state_views.dart';
import '../shell/lifeos_controller.dart';

class TodayView extends StatelessWidget {
  const TodayView({
    super.key,
    required this.controller,
    required this.onOpenSettings,
  });

  final LifeOsController controller;
  final VoidCallback onOpenSettings;

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: controller,
      builder: (context, _) {
        if (controller.config.normalizedBaseUrl.isEmpty) {
          return EmptyStateView(
            title: 'Hubungkan ke host LifeOS',
            description:
                'Jalankan "lifeos serve --lan" di Windows, macOS, atau Linux lalu masukkan alamat IP dan token dari "lifeos mobile pair".',
            actionLabel: 'Atur koneksi',
            onAction: onOpenSettings,
          );
        }

        if (controller.loadingOverview && controller.status == null) {
          return const LoadingStateView(
            message: 'Memuat ringkasan LifeOS hari ini...',
          );
        }

        if (controller.error != null && controller.status == null) {
          return ErrorStateView(
            title: 'Gagal terhubung ke daemon LifeOS',
            message: controller.error!,
            onRetry: controller.refreshOverview,
            onOpenSettings: onOpenSettings,
          );
        }

        final status = controller.status;
        if (status == null) {
          return EmptyStateView(
            title: 'Belum ada data hari ini',
            description:
                'Muat ulang atau jalankan pemindaian untuk membaca agent, repo, dan vault.',
            actionLabel: 'Muat ulang',
            onAction: controller.refreshOverview,
          );
        }

        final palette = context.palette;
        final health = controller.health;

        return RefreshIndicator(
          onRefresh: controller.refreshOverview,
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 1080),
              child: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  Wrap(
                    alignment: WrapAlignment.spaceBetween,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    spacing: 12,
                    runSpacing: 8,
                    children: [
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Hari Ini',
                            style: TextStyle(
                              fontSize: 22,
                              fontWeight: FontWeight.w700,
                              color: palette.fg,
                            ),
                          ),
                          const SizedBox(height: 2),
                          Text(
                            'Host ${health?.platform ?? 'LifeOS'} · v${status.version}',
                            style: TextStyle(
                              fontSize: 13,
                              color: palette.muted,
                            ),
                          ),
                        ],
                      ),
                      Wrap(
                        spacing: 8,
                        children: [
                          OutlinedButton.icon(
                            onPressed: controller.refreshOverview,
                            icon: const Icon(Icons.refresh, size: 18),
                            label: const Text('Muat ulang'),
                          ),
                          FilledButton.icon(
                            onPressed: () async {
                              final messenger = ScaffoldMessenger.of(context);
                              try {
                                final started = await controller.triggerScan();
                                messenger.showSnackBar(
                                  SnackBar(
                                    content: Text(
                                      started
                                          ? 'Pemindaian latar belakang dimulai.'
                                          : 'Pemindaian sedang berjalan.',
                                    ),
                                  ),
                                );
                              } catch (err) {
                                messenger.showSnackBar(
                                  SnackBar(
                                    content: Text('Gagal memindai: $err'),
                                  ),
                                );
                              }
                            },
                            icon: const Icon(Icons.radar, size: 18),
                            label: const Text('Pindai'),
                          ),
                        ],
                      ),
                    ],
                  ),
                  const SizedBox(height: 16),
                  LayoutBuilder(
                    builder: (context, constraints) {
                      final cols = constraints.maxWidth >= 760 ? 4 : 2;
                      return GridView.count(
                        crossAxisCount: cols,
                        shrinkWrap: true,
                        physics: const NeverScrollableScrollPhysics(),
                        crossAxisSpacing: 12,
                        mainAxisSpacing: 12,
                        childAspectRatio: constraints.maxWidth >= 760
                            ? 1.6
                            : 1.45,
                        children: [
                          _MetricTile(
                            label: 'Agent terpasang',
                            value: '${status.agentsInstalled}',
                            detail: '${status.sessionsToday} sesi hari ini',
                            valueColor: palette.accent,
                          ),
                          _MetricTile(
                            label: 'Repository git',
                            value: '${status.reposTotal}',
                            detail: '${status.reposDirty} belum di-commit',
                            valueColor: status.reposDirty > 0
                                ? palette.warn
                                : palette.ok,
                          ),
                          _MetricTile(
                            label: 'Tugas aktif',
                            value: '${status.tasksOpen}',
                            detail: status.tasksOverdue > 0
                                ? '${status.tasksOverdue} lewat jadwal'
                                : '${status.tasksDoneToday} selesai hari ini',
                            valueColor: status.tasksOverdue > 0
                                ? palette.danger
                                : palette.ok,
                          ),
                          _MetricTile(
                            label: 'Insight hari ini',
                            value: '${status.insightsToday}',
                            detail: 'Streak ${status.insightsStreak} hari',
                            valueColor: palette.info,
                          ),
                        ],
                      );
                    },
                  ),
                  const SizedBox(height: 16),
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Rekap harian',
                            style: TextStyle(
                              fontSize: 13,
                              fontWeight: FontWeight.w600,
                              color: palette.muted,
                            ),
                          ),
                          const SizedBox(height: 10),
                          Container(
                            width: double.infinity,
                            padding: const EdgeInsets.all(14),
                            decoration: BoxDecoration(
                              color: palette.inset,
                              borderRadius: BorderRadius.circular(8),
                              border: Border.all(color: palette.border),
                            ),
                            child: SelectableText(
                              controller.digest.isEmpty
                                  ? 'Belum ada rekap tertulis untuk hari ini.'
                                  : controller.digest,
                              style: TextStyle(
                                color: palette.fg,
                                fontSize: 13.5,
                                height: 1.55,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 12),
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: Wrap(
                        spacing: 24,
                        runSpacing: 8,
                        children: [
                          _KeyMeta(
                            label: 'Vault',
                            value: status.vaultRoot.isEmpty
                                ? 'Belum diatur'
                                : status.vaultRoot,
                          ),
                          _KeyMeta(
                            label: 'Telegram',
                            value: status.telegramConfigured
                                ? 'Terhubung'
                                : 'Belum aktif',
                          ),
                          _KeyMeta(
                            label: 'Mode LAN',
                            value: (health?.lan ?? false)
                                ? 'Aktif (ber-token)'
                                : 'Loopback lokal',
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
      },
    );
  }
}

class _MetricTile extends StatelessWidget {
  const _MetricTile({
    required this.label,
    required this.value,
    required this.detail,
    required this.valueColor,
  });

  final String label;
  final String value;
  final String detail;
  final Color valueColor;

  @override
  Widget build(BuildContext context) {
    final palette = context.palette;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Text(
              value,
              style: TextStyle(
                fontSize: 26,
                fontWeight: FontWeight.w700,
                color: valueColor,
                fontFeatures: const [FontFeature.tabularFigures()],
              ),
            ),
            const SizedBox(height: 4),
            Text(
              label,
              style: TextStyle(
                fontSize: 12.5,
                fontWeight: FontWeight.w500,
                color: palette.fg,
              ),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
            const SizedBox(height: 2),
            Text(
              detail,
              style: TextStyle(fontSize: 11.5, color: palette.muted),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
          ],
        ),
      ),
    );
  }
}

class _KeyMeta extends StatelessWidget {
  const _KeyMeta({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    final palette = context.palette;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: TextStyle(fontSize: 11.5, color: palette.muted)),
        const SizedBox(height: 2),
        Text(value, style: TextStyle(fontSize: 13, color: palette.fg)),
      ],
    );
  }
}
