import 'package:flutter/material.dart';

import '../../core/theme.dart';
import '../../core/widgets/state_views.dart';
import '../shell/lifeos_controller.dart';

class CaptureChatView extends StatefulWidget {
  const CaptureChatView({
    super.key,
    required this.controller,
    required this.onOpenSettings,
  });

  final LifeOsController controller;
  final VoidCallback onOpenSettings;

  @override
  State<CaptureChatView> createState() => _CaptureChatViewState();
}

class _CaptureChatViewState extends State<CaptureChatView> {
  final TextEditingController _insightText = TextEditingController();
  final TextEditingController _insightTags = TextEditingController();
  final TextEditingController _chatInput = TextEditingController();
  final TextEditingController _searchInput = TextEditingController();
  int _tab = 0;
  bool _savingInsight = false;

  @override
  void dispose() {
    _insightText.dispose();
    _insightTags.dispose();
    _chatInput.dispose();
    _searchInput.dispose();
    super.dispose();
  }

  Future<void> _saveInsight() async {
    final text = _insightText.text.trim();
    if (text.isEmpty) return;
    setState(() => _savingInsight = true);
    final messenger = ScaffoldMessenger.of(context);
    final tags = _insightTags.text
        .split(',')
        .map((e) => e.trim())
        .where((e) => e.isNotEmpty)
        .toList();
    try {
      await widget.controller.captureInsight(text: text, tags: tags);
      _insightText.clear();
      _insightTags.clear();
      messenger.showSnackBar(
        const SnackBar(content: Text('Insight tersimpan ke vault Obsidian.')),
      );
    } catch (err) {
      messenger.showSnackBar(SnackBar(content: Text('Gagal menyimpan: $err')));
    } finally {
      if (mounted) setState(() => _savingInsight = false);
    }
  }

  Future<void> _sendChat() async {
    final text = _chatInput.text.trim();
    if (text.isEmpty) return;
    _chatInput.clear();
    await widget.controller.sendChat(text);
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
                'Hubungkan ke host LifeOS untuk menyimpan insight, chat lintas perangkat, dan mencari isi vault.',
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
                  child: SegmentedButton<int>(
                    segments: const [
                      ButtonSegment(value: 0, label: Text('Catat Insight')),
                      ButtonSegment(value: 1, label: Text('Chat LifeOS')),
                      ButtonSegment(value: 2, label: Text('Cari Vault')),
                    ],
                    selected: <int>{_tab},
                    onSelectionChanged: (sel) =>
                        setState(() => _tab = sel.first),
                  ),
                ),
                Expanded(
                  child: switch (_tab) {
                    0 => _buildCapture(palette),
                    1 => _buildChat(palette),
                    _ => _buildSearch(palette),
                  },
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  Widget _buildCapture(LifeOsPalette palette) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Insight atau link baru',
                  style: TextStyle(
                    fontWeight: FontWeight.w600,
                    color: palette.fg,
                  ),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: _insightText,
                  minLines: 3,
                  maxLines: 6,
                  decoration: const InputDecoration(
                    hintText:
                        'Tulis ide, catatan, atau tempel URL YouTube / GitHub...',
                  ),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: _insightTags,
                  decoration: const InputDecoration(
                    hintText: 'Tag dipisah koma (opsional): ai, ide, flutter',
                  ),
                ),
                const SizedBox(height: 12),
                FilledButton(
                  onPressed: _savingInsight ? null : _saveInsight,
                  child: Text(
                    _savingInsight ? 'Menyimpan...' : 'Simpan ke Vault',
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildChat(LifeOsPalette palette) {
    final entries = widget.controller.chat;
    return Column(
      children: [
        Expanded(
          child: entries.isEmpty
              ? const EmptyStateView(
                  title: 'Percakapan tersinkron',
                  description:
                      'Pesan yang dikirim dari sini masuk ke riwayat yang sama dengan desktop dan Telegram.',
                )
              : ListView.separated(
                  padding: const EdgeInsets.all(16),
                  itemCount: entries.length,
                  separatorBuilder: (_, _) => const SizedBox(height: 8),
                  itemBuilder: (context, index) {
                    final item = entries[index];
                    return Align(
                      alignment: item.isUser
                          ? Alignment.centerRight
                          : Alignment.centerLeft,
                      child: ConstrainedBox(
                        constraints: const BoxConstraints(maxWidth: 560),
                        child: Container(
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            color: item.isUser
                                ? palette.accent.withValues(alpha: 0.16)
                                : palette.surface,
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(
                              color: item.isUser
                                  ? palette.accent.withValues(alpha: 0.5)
                                  : palette.border,
                            ),
                          ),
                          child: SelectableText(
                            item.text,
                            style: TextStyle(color: palette.fg, fontSize: 13.5),
                          ),
                        ),
                      ),
                    );
                  },
                ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 16),
          child: Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _chatInput,
                  onSubmitted: (_) => _sendChat(),
                  decoration: const InputDecoration(
                    hintText: 'Tanya atau kirim perintah ke otak LifeOS...',
                  ),
                ),
              ),
              const SizedBox(width: 10),
              FilledButton(
                onPressed: widget.controller.sendingChat ? null : _sendChat,
                child: Text(widget.controller.sendingChat ? '...' : 'Kirim'),
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _buildSearch(LifeOsPalette palette) {
    final hits = widget.controller.searchHits;
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
          child: Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _searchInput,
                  onSubmitted: widget.controller.searchVault,
                  decoration: const InputDecoration(
                    hintText: 'Cari kata kunci di seluruh vault Obsidian...',
                  ),
                ),
              ),
              const SizedBox(width: 10),
              FilledButton(
                onPressed: () =>
                    widget.controller.searchVault(_searchInput.text),
                child: const Text('Cari'),
              ),
            ],
          ),
        ),
        Expanded(
          child: hits.isEmpty
              ? const EmptyStateView(
                  title: 'Pencarian vault',
                  description:
                      'Ketik kata kunci lalu tekan Cari untuk menemukan catatan dari seluruh folder vault.',
                )
              : ListView.separated(
                  padding: const EdgeInsets.all(16),
                  itemCount: hits.length,
                  separatorBuilder: (_, _) => const SizedBox(height: 8),
                  itemBuilder: (context, index) {
                    final hit = hits[index];
                    return Card(
                      child: ListTile(
                        title: Text(
                          hit.title.isEmpty ? hit.path : hit.title,
                          style: TextStyle(
                            color: palette.fg,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                        subtitle: Text(
                          hit.snippet.isEmpty ? hit.path : hit.snippet,
                          maxLines: 3,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                            color: palette.muted,
                            fontSize: 12.5,
                          ),
                        ),
                      ),
                    );
                  },
                ),
        ),
      ],
    );
  }
}
