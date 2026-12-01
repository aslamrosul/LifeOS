import 'package:flutter/material.dart';

import '../../../domain/models/lifeos_models.dart';
import '../../core/theme.dart';
import '../../core/widgets/state_views.dart';
import '../shell/lifeos_controller.dart';

class TasksView extends StatefulWidget {
  const TasksView({
    super.key,
    required this.controller,
    required this.onOpenSettings,
  });

  final LifeOsController controller;
  final VoidCallback onOpenSettings;

  @override
  State<TasksView> createState() => _TasksViewState();
}

class _TasksViewState extends State<TasksView> {
  final TextEditingController _titleController = TextEditingController();
  final TextEditingController _whenController = TextEditingController();
  bool _submitting = false;

  @override
  void initState() {
    super.initState();
    if (widget.controller.tasks.isEmpty &&
        widget.controller.config.normalizedBaseUrl.isNotEmpty) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        widget.controller.refreshTasks();
      });
    }
  }

  @override
  void dispose() {
    _titleController.dispose();
    _whenController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final title = _titleController.text.trim();
    if (title.isEmpty) return;
    setState(() => _submitting = true);
    final messenger = ScaffoldMessenger.of(context);
    try {
      await widget.controller.addTask(title, when: _whenController.text);
      _titleController.clear();
      _whenController.clear();
      messenger.showSnackBar(
        const SnackBar(content: Text('Tugas ditambahkan.')),
      );
    } catch (err) {
      messenger.showSnackBar(
        SnackBar(content: Text('Gagal menambah tugas: $err')),
      );
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  String _formatDue(double? epoch) {
    if (epoch == null) return 'Tanpa tenggat';
    final dt = DateTime.fromMillisecondsSinceEpoch((epoch * 1000).round());
    final hh = dt.hour.toString().padLeft(2, '0');
    final mm = dt.minute.toString().padLeft(2, '0');
    return '${dt.year}-${dt.month.toString().padLeft(2, '0')}-${dt.day.toString().padLeft(2, '0')} $hh:$mm';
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
                'Sambungkan aplikasi ke host LifeOS terlebih dahulu untuk mengelola tugas dan pengingat.',
            actionLabel: 'Atur koneksi',
            onAction: widget.onOpenSettings,
          );
        }

        return Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 900),
            child: Column(
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
                  child: Card(
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Tambah tugas atau pengingat',
                            style: TextStyle(
                              fontWeight: FontWeight.w600,
                              color: palette.fg,
                            ),
                          ),
                          const SizedBox(height: 10),
                          TextField(
                            key: const Key('task_title_field'),
                            controller: _titleController,
                            textInputAction: TextInputAction.next,
                            decoration: const InputDecoration(
                              hintText: 'Contoh: Print logbook bulan ini',
                            ),
                          ),
                          const SizedBox(height: 8),
                          Row(
                            children: [
                              Expanded(
                                child: TextField(
                                  key: const Key('task_when_field'),
                                  controller: _whenController,
                                  textInputAction: TextInputAction.done,
                                  onSubmitted: (_) => _submit(),
                                  decoration: const InputDecoration(
                                    hintText:
                                        'Jadwal (opsional): besok jam 9 / setiap tanggal 25',
                                  ),
                                ),
                              ),
                              const SizedBox(width: 10),
                              FilledButton(
                                key: const Key('task_add_btn'),
                                onPressed: _submitting ? null : _submit,
                                child: _submitting
                                    ? const SizedBox(
                                        width: 18,
                                        height: 18,
                                        child: CircularProgressIndicator(
                                          strokeWidth: 2,
                                        ),
                                      )
                                    : const Text('Tambah'),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
                Expanded(child: _buildTaskList(palette)),
              ],
            ),
          ),
        );
      },
    );
  }

  Widget _buildTaskList(LifeOsPalette palette) {
    if (widget.controller.loadingTasks && widget.controller.tasks.isEmpty) {
      return const LoadingStateView(message: 'Memuat daftar tugas...');
    }

    if (widget.controller.error != null && widget.controller.tasks.isEmpty) {
      return ErrorStateView(
        title: 'Gagal memuat tugas',
        message: widget.controller.error!,
        onRetry: widget.controller.refreshTasks,
        onOpenSettings: widget.onOpenSettings,
      );
    }

    final tasks = widget.controller.tasks;
    if (tasks.isEmpty) {
      return EmptyStateView(
        title: 'Tidak ada tugas aktif',
        description:
            'Tambahkan pengingat di atas dengan format bahasa Indonesia seperti "besok jam 9".',
        actionLabel: 'Muat ulang',
        onAction: widget.controller.refreshTasks,
      );
    }

    return RefreshIndicator(
      onRefresh: widget.controller.refreshTasks,
      child: ListView.separated(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
        itemCount: tasks.length,
        separatorBuilder: (_, _) => const SizedBox(height: 8),
        itemBuilder: (context, index) => _taskCard(tasks[index], palette),
      ),
    );
  }

  Widget _taskCard(LifeOsTask task, LifeOsPalette palette) {
    return Card(
      child: ListTile(
        contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
        leading: IconButton(
          tooltip: 'Tandai selesai',
          icon: Icon(
            Icons.check_circle_outline,
            color: task.isOverdue ? palette.danger : palette.ok,
          ),
          onPressed: () async {
            final messenger = ScaffoldMessenger.of(context);
            try {
              await widget.controller.completeTask(task.taskUid);
              messenger.showSnackBar(
                SnackBar(content: Text('Selesai: ${task.title}')),
              );
            } catch (err) {
              messenger.showSnackBar(SnackBar(content: Text('Gagal: $err')));
            }
          },
        ),
        title: Text(
          task.title,
          style: TextStyle(color: palette.fg, fontWeight: FontWeight.w600),
        ),
        subtitle: Text(
          '${_formatDue(task.dueAt)}'
          '${task.rrule.isNotEmpty ? ' · berulang' : ''}'
          '${task.project.isNotEmpty ? ' · ${task.project}' : ''}',
          style: TextStyle(
            color: task.isOverdue ? palette.danger : palette.muted,
            fontSize: 12.5,
          ),
        ),
        trailing: IconButton(
          tooltip: 'Hapus tugas',
          icon: Icon(Icons.delete_outline, color: palette.faint),
          onPressed: () async {
            final messenger = ScaffoldMessenger.of(context);
            try {
              await widget.controller.dropTask(task.taskUid);
              messenger.showSnackBar(
                SnackBar(content: Text('Dihapus: ${task.title}')),
              );
            } catch (err) {
              messenger.showSnackBar(SnackBar(content: Text('Gagal: $err')));
            }
          },
        ),
      ),
    );
  }
}
