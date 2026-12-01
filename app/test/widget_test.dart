import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:lifeos_app/data/services/connection_store.dart';
import 'package:lifeos_app/domain/models/lifeos_models.dart';
import 'package:lifeos_app/main.dart';

MockClient _buildFakeLifeOsServer(List<Map<String, dynamic>> tasks) {
  return MockClient((http.Request req) async {
    final path = req.url.path;
    if (path == '/api/health') {
      return http.Response(
        jsonEncode({
          'ok': true,
          'app': 'LifeOS',
          'version': '1.8.0',
          'platform': 'Windows',
          'lan': true,
          'auth_required': false,
          'companion_port': 8135,
        }),
        200,
      );
    }
    if (path == '/api/status') {
      return http.Response(
        jsonEncode({
          'app': {'name': 'LifeOS', 'version': '1.8.0'},
          'now': '2026-12-01T15:00:00+07:00',
          'vault': {'root': '/vault', 'exists': true},
          'agents': {'total': 24, 'installed': 14},
          'repos': {'total': 42, 'dirty': 2},
          'sessions': {'indexed': 120, 'today': 4},
          'tasks': {'open': tasks.length, 'overdue': 0, 'done_today': 1},
          'insights': {'today': 2, 'streak': 5},
          'telegram': {'configured': true},
        }),
        200,
      );
    }
    if (path == '/api/activity') {
      return http.Response(
        jsonEncode({'digest': 'Ringkasan harian terverifikasi.'}),
        200,
      );
    }
    if (path == '/api/tasks') {
      return http.Response(
        jsonEncode({'tasks': tasks, 'overdue': const <String>[]}),
        200,
      );
    }
    if (path == '/api/task' && req.method == 'POST') {
      final body = jsonDecode(req.body) as Map<String, dynamic>;
      final created = <String, dynamic>{
        'task_uid': 't-${tasks.length + 1}',
        'title': body['title'],
        'status': 'open',
        'priority': 2,
      };
      tasks.add(created);
      return http.Response(jsonEncode({'task': created}), 200);
    }
    if (path == '/api/agents') {
      return http.Response(
        jsonEncode({
          'agents': [
            {
              'id': 'opencode',
              'name': 'OpenCode',
              'family_label': 'CLI Agent',
              'kind': 'cli',
              'installed': true,
              'health': 'ok',
              'sessions': 21,
              'blurb': 'Coding agent',
            },
          ],
        }),
        200,
      );
    }
    if (path == '/api/repos') {
      return http.Response(
        jsonEncode({
          'repos': [
            {
              'name': 'LifeOS',
              'path': 'D:/01_Development/LifeOS',
              'branch': 'main',
              'dirty_files': 0,
              'meta': {'subject': 'Multi-platform release'},
            },
          ],
        }),
        200,
      );
    }
    if (path == '/api/sessions') {
      return http.Response(jsonEncode({'sessions': const <Object>[]}), 200);
    }
    if (path == '/api/insights') {
      return http.Response(jsonEncode({'insights': const <Object>[]}), 200);
    }
    return http.Response(jsonEncode({'ok': true}), 200);
  });
}

void main() {
  testWidgets('Desktop viewport uses NavigationRail and renders live status', (
    WidgetTester tester,
  ) async {
    tester.view.physicalSize = const Size(1280, 800);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);

    final tasks = <Map<String, dynamic>>[
      {
        'task_uid': 't-1',
        'title': 'Print logbook',
        'status': 'open',
        'priority': 2,
      },
    ];
    final app = LifeOsApp(
      store: MemoryConnectionStore(
        initialConfig: const ConnectionConfig(baseUrl: 'http://127.0.0.1:8130'),
      ),
      httpClient: _buildFakeLifeOsServer(tasks),
      autoConnectCompanion: false,
    );

    await tester.pumpWidget(app);
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('desktop_nav_rail')), findsOneWidget);
    expect(find.byKey(const Key('mobile_nav_bar')), findsNothing);
    expect(find.text('14'), findsOneWidget);
    expect(find.text('Ringkasan harian terverifikasi.'), findsOneWidget);
  });

  testWidgets(
    'Mobile viewport uses NavigationBar, adds task, and renders Bluey',
    (WidgetTester tester) async {
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      final tasks = <Map<String, dynamic>>[];
      final app = LifeOsApp(
        store: MemoryConnectionStore(
          initialConfig: const ConnectionConfig(
            baseUrl: 'http://127.0.0.1:8130',
          ),
        ),
        httpClient: _buildFakeLifeOsServer(tasks),
        autoConnectCompanion: false,
      );

      await tester.pumpWidget(app);
      await tester.pumpAndSettle();

      expect(find.byKey(const Key('mobile_nav_bar')), findsOneWidget);
      expect(find.byKey(const Key('desktop_nav_rail')), findsNothing);

      // Navigate to Tugas and create a task
      await tester.tap(find.text('Tugas'));
      await tester.pumpAndSettle();
      await tester.enterText(
        find.byKey(const Key('task_title_field')),
        'Review rilis multiplatform',
      );
      await tester.tap(find.byKey(const Key('task_add_btn')));
      await tester.pumpAndSettle();
      expect(find.text('Review rilis multiplatform'), findsOneWidget);

      // Navigate to Catat and Workspace to prove zero overflow on 390px phone
      await tester.tap(find.text('Catat'));
      await tester.pumpAndSettle();
      expect(find.text('Insight atau link baru'), findsOneWidget);

      await tester.tap(find.text('Workspace'));
      await tester.pumpAndSettle();
      expect(find.text('OpenCode'), findsOneWidget);

      // Navigate to Bluey companion canvas
      await tester.tap(find.text('Bluey'));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('bluey_canvas_paint')), findsOneWidget);

      // Open connection settings screen
      await tester.tap(find.byKey(const Key('open_settings_btn')));
      await tester.pumpAndSettle();
      expect(find.text('Host Daemon LifeOS'), findsOneWidget);
    },
  );
}
