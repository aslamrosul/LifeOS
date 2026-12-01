import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import '../../core/theme.dart';
import '../shell/lifeos_controller.dart';

class BlueyCompanionView extends StatefulWidget {
  const BlueyCompanionView({
    super.key,
    required this.controller,
    this.autoConnect = true,
  });

  final LifeOsController controller;
  final bool autoConnect;

  @override
  State<BlueyCompanionView> createState() => _BlueyCompanionViewState();
}

class _BlueyCompanionViewState extends State<BlueyCompanionView> {
  final TextEditingController _cmdController = TextEditingController();

  WebSocketChannel? _channel;
  StreamSubscription<dynamic>? _sub;
  bool _connected = false;
  bool _eyesOpen = true;
  double _gazeX = 0.0; // -1.0 .. 1.0
  double _gazeY = 0.0; // -1.0 .. 1.0
  String _speech =
      'Gerakkan layar atau sambungkan ke Bluey Companion (port 8135).';
  bool _sending = false;

  @override
  void initState() {
    super.initState();
    if (widget.autoConnect) {
      _connect();
    }
  }

  @override
  void dispose() {
    _disconnect();
    _cmdController.dispose();
    super.dispose();
  }

  void _connect() {
    _disconnect();
    final wsUri = widget.controller.config.companionWsUri;
    if (wsUri == null) return;
    try {
      final ch = WebSocketChannel.connect(wsUri);
      _channel = ch;
      _sub = ch.stream.listen(
        (dynamic raw) {
          if (!mounted) return;
          if (!_connected) setState(() => _connected = true);
          try {
            final msg = jsonDecode('$raw');
            if (msg is Map<String, dynamic>) {
              final type = msg['type'];
              if (type == 'mouse') {
                final nx =
                    ((msg['x'] as num?)?.toDouble() ?? 500.0) / 500.0 - 1.0;
                final ny =
                    ((msg['y'] as num?)?.toDouble() ?? 500.0) / 500.0 - 1.0;
                setState(() {
                  _gazeX = nx.clamp(-1.0, 1.0);
                  _gazeY = ny.clamp(-1.0, 1.0);
                });
              } else if (type == 'speech') {
                final text = (msg['text'] as String?) ?? '';
                if (text.isNotEmpty) setState(() => _speech = text);
              }
            }
          } catch (_) {}
        },
        onError: (_) {
          if (mounted) setState(() => _connected = false);
        },
        onDone: () {
          if (mounted) setState(() => _connected = false);
        },
      );
    } catch (_) {
      if (mounted) setState(() => _connected = false);
    }
  }

  void _disconnect() {
    _sub?.cancel();
    _sub = null;
    try {
      _channel?.sink.close();
    } catch (_) {}
    _channel = null;
  }

  Future<void> _sendCommand([String? preset]) async {
    final query = (preset ?? _cmdController.text).trim();
    if (query.isEmpty) return;
    if (preset == null) _cmdController.clear();
    setState(() => _sending = true);
    try {
      final reply = await widget.controller.sendCompanionCommand(query);
      if (mounted) {
        setState(() {
          _speech = reply.isEmpty ? 'Perintah dikirim ke desktop.' : reply;
        });
      }
    } catch (err) {
      if (mounted) {
        setState(() => _speech = err.toString());
      }
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  void _updateGazeFromLocalPosition(Offset local, Size size) {
    if (size.width <= 0 || size.height <= 0) return;
    final nx = ((local.dx / size.width) * 2 - 1).clamp(-1.0, 1.0);
    final ny = ((local.dy / size.height) * 2 - 1).clamp(-1.0, 1.0);
    setState(() {
      _gazeX = nx;
      _gazeY = ny;
    });
  }

  @override
  Widget build(BuildContext context) {
    final palette = context.palette;

    return Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 880),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            children: [
              Row(
                children: [
                  Expanded(
                    child: Align(
                      alignment: Alignment.centerLeft,
                      child: Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 10,
                          vertical: 6,
                        ),
                        decoration: BoxDecoration(
                          color: palette.surface,
                          borderRadius: BorderRadius.circular(20),
                          border: Border.all(color: palette.border),
                        ),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Container(
                              width: 8,
                              height: 8,
                              decoration: BoxDecoration(
                                shape: BoxShape.circle,
                                color: _connected ? palette.ok : palette.warn,
                              ),
                            ),
                            const SizedBox(width: 8),
                            Flexible(
                              child: Text(
                                _connected
                                    ? 'Bluey live (WebSocket)'
                                    : 'Mode lokal (geser layar)',
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(
                                  fontSize: 12.5,
                                  color: palette.fg,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  IconButton(
                    tooltip: _eyesOpen ? 'Mode mata senyum' : 'Mode mata melek',
                    onPressed: () => setState(() => _eyesOpen = !_eyesOpen),
                    icon: Icon(
                      _eyesOpen
                          ? Icons.visibility_outlined
                          : Icons.sentiment_satisfied_outlined,
                    ),
                  ),
                  IconButton(
                    tooltip: 'Sambungkan ulang WebSocket',
                    onPressed: _connect,
                    icon: const Icon(Icons.sync),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              Expanded(
                child: Card(
                  color: const Color(0xFF030712),
                  clipBehavior: Clip.antiAlias,
                  child: LayoutBuilder(
                    builder: (context, constraints) {
                      final boxSize = Size(
                        constraints.maxWidth,
                        constraints.maxHeight,
                      );
                      return GestureDetector(
                        onPanUpdate: (d) => _updateGazeFromLocalPosition(
                          d.localPosition,
                          boxSize,
                        ),
                        onTapDown: (d) => _updateGazeFromLocalPosition(
                          d.localPosition,
                          boxSize,
                        ),
                        onDoubleTap: () =>
                            setState(() => _eyesOpen = !_eyesOpen),
                        child: Stack(
                          fit: StackFit.expand,
                          children: [
                            CustomPaint(
                              key: const Key('bluey_canvas_paint'),
                              painter: BlueyFacePainter(
                                gazeX: _gazeX,
                                gazeY: _gazeY,
                                eyesOpen: _eyesOpen,
                              ),
                            ),
                            Positioned(
                              left: 16,
                              right: 16,
                              bottom: 16,
                              child: Container(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 14,
                                  vertical: 10,
                                ),
                                decoration: BoxDecoration(
                                  color: const Color(0xCC0F172A),
                                  borderRadius: BorderRadius.circular(10),
                                  border: Border.all(
                                    color: const Color(0xFF1E3A5F),
                                  ),
                                ),
                                child: Text(
                                  _speech,
                                  style: const TextStyle(
                                    color: Color(0xFFE6EDF7),
                                    fontSize: 13,
                                  ),
                                  textAlign: TextAlign.center,
                                ),
                              ),
                            ),
                          ],
                        ),
                      );
                    },
                  ),
                ),
              ),
              const SizedBox(height: 12),
              SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Row(
                  children: [
                    _QuickChip(
                      label: 'Buka YouTube',
                      onTap: () => _sendCommand('buka youtube'),
                    ),
                    const SizedBox(width: 8),
                    _QuickChip(
                      label: 'Lihat Layar',
                      onTap: () => _sendCommand('lihat layar'),
                    ),
                    const SizedBox(width: 8),
                    _QuickChip(
                      label: 'Kursor Tengah',
                      onTap: () => _sendCommand('gerak ke tengah layar'),
                    ),
                    const SizedBox(width: 8),
                    _QuickChip(
                      label: 'Sapa Bluey',
                      onTap: () => _sendCommand('halo bluey'),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _cmdController,
                      onSubmitted: (_) => _sendCommand(),
                      decoration: const InputDecoration(
                        hintText:
                            'Kirim perintah ke desktop (contoh: buka github)...',
                      ),
                    ),
                  ),
                  const SizedBox(width: 10),
                  FilledButton(
                    onPressed: _sending ? null : () => _sendCommand(),
                    child: Text(_sending ? '...' : 'Kirim'),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _QuickChip extends StatelessWidget {
  const _QuickChip({required this.label, required this.onTap});

  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return OutlinedButton(onPressed: onTap, child: Text(label));
  }
}

class BlueyFacePainter extends CustomPainter {
  BlueyFacePainter({
    required this.gazeX,
    required this.gazeY,
    required this.eyesOpen,
  });

  final double gazeX;
  final double gazeY;
  final bool eyesOpen;

  @override
  void paint(Canvas canvas, Size size) {
    final cx = size.width / 2;
    final cy = size.height / 2 - 14;
    final radius = math.min(size.width, size.height) * 0.30;
    final leanX = gazeX * radius * 0.14;
    final leanY = gazeY * radius * 0.10;
    final bodyCenter = Offset(cx + leanX, cy + leanY);

    // Volumetric sphere body
    final bodyRect = Rect.fromCircle(center: bodyCenter, radius: radius);
    final bodyPaint = Paint()
      ..shader = RadialGradient(
        center: Alignment(-0.35 + gazeX * 0.25, -0.4 + gazeY * 0.2),
        radius: 1.05,
        colors: const [
          Color(0xFF93C5FD),
          Color(0xFF3B82F6),
          Color(0xFF1D4ED8),
          Color(0xFF0B1329),
        ],
        stops: const [0.0, 0.38, 0.72, 1.0],
      ).createShader(bodyRect);
    canvas.drawCircle(bodyCenter, radius, bodyPaint);

    // Subtle rim border
    final rimPaint = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.0
      ..color = const Color(0x6638BDF8);
    canvas.drawCircle(bodyCenter, radius, rimPaint);

    // Eyes with 3D parallax
    final eyeSpacing = radius * 0.42;
    final eyeY = bodyCenter.dy - radius * 0.08 + gazeY * radius * 0.12;
    final eyeShiftX = gazeX * radius * 0.16;
    final eyeR = radius * 0.25;

    final leftCenter = Offset(bodyCenter.dx - eyeSpacing + eyeShiftX, eyeY);
    final rightCenter = Offset(bodyCenter.dx + eyeSpacing + eyeShiftX, eyeY);

    if (eyesOpen) {
      _drawOpenEye(canvas, leftCenter, eyeR);
      _drawOpenEye(canvas, rightCenter, eyeR);
    } else {
      _drawSmilingEye(canvas, leftCenter, eyeR);
      _drawSmilingEye(canvas, rightCenter, eyeR);
    }

    // Cheek highlights
    final cheekPaint = Paint()..color = const Color(0x4060A5FA);
    canvas.drawOval(
      Rect.fromCenter(
        center: Offset(
          leftCenter.dx - eyeR * 0.3,
          bodyCenter.dy + radius * 0.24,
        ),
        width: eyeR * 0.9,
        height: eyeR * 0.45,
      ),
      cheekPaint,
    );
    canvas.drawOval(
      Rect.fromCenter(
        center: Offset(
          rightCenter.dx + eyeR * 0.3,
          bodyCenter.dy + radius * 0.24,
        ),
        width: eyeR * 0.9,
        height: eyeR * 0.45,
      ),
      cheekPaint,
    );
  }

  void _drawOpenEye(Canvas canvas, Offset center, double r) {
    final scleraPaint = Paint()
      ..shader = RadialGradient(
        center: const Alignment(-0.25, -0.3),
        colors: const [Color(0xFFFFFFFF), Color(0xFFE2E8F0)],
      ).createShader(Rect.fromCircle(center: center, radius: r));
    canvas.drawCircle(center, r, scleraPaint);

    final maxOffset = r * 0.52;
    final pupilCenter = Offset(
      center.dx + gazeX * maxOffset,
      center.dy + gazeY * maxOffset,
    );
    final pupilR = r * 0.50;
    canvas.drawCircle(
      pupilCenter,
      pupilR,
      Paint()..color = const Color(0xFF020617),
    );

    // Dual studio specular highlights
    canvas.drawCircle(
      Offset(pupilCenter.dx - pupilR * 0.32, pupilCenter.dy - pupilR * 0.32),
      pupilR * 0.24,
      Paint()..color = Colors.white,
    );
    canvas.drawCircle(
      Offset(pupilCenter.dx + pupilR * 0.28, pupilCenter.dy + pupilR * 0.26),
      pupilR * 0.11,
      Paint()..color = const Color(0xB3FFFFFF),
    );
  }

  void _drawSmilingEye(Canvas canvas, Offset center, double r) {
    final arcPaint = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = math.max(3.0, r * 0.18)
      ..strokeCap = StrokeCap.round
      ..color = Colors.white;
    final rect = Rect.fromCenter(
      center: center,
      width: r * 1.4,
      height: r * 0.9,
    );
    canvas.drawArc(rect, math.pi, math.pi, false, arcPaint);
  }

  @override
  bool shouldRepaint(covariant BlueyFacePainter oldDelegate) {
    return oldDelegate.gazeX != gazeX ||
        oldDelegate.gazeY != gazeY ||
        oldDelegate.eyesOpen != eyesOpen;
  }
}
