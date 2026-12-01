import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:lifeos_app/data/services/lifeos_api_client.dart';
import 'package:lifeos_app/domain/models/lifeos_models.dart';

void main() {
  group('ConnectionConfig', () {
    test('normalizes URL and derives WebSocket URI', () {
      const cfg = ConnectionConfig(
        baseUrl: '192.168.1.6:8130/',
        apiToken: 'tok123',
        companionPort: 8135,
      );
      expect(cfg.normalizedBaseUrl, 'http://192.168.1.6:8130');
      expect(cfg.companionWsUri.toString(), 'ws://192.168.1.6:8135/ws');
    });

    test('uses wss for https host', () {
      const cfg = ConnectionConfig(baseUrl: 'https://lifeos.local:8443');
      expect(cfg.companionWsUri.toString(), 'wss://lifeos.local:8135/ws');
    });
  });

  group('LifeOsApiClient', () {
    test('sends Authorization Bearer token and parses status', () async {
      String? capturedAuth;
      final mockClient = MockClient((http.Request req) async {
        capturedAuth = req.headers['authorization'];
        if (req.url.path == '/api/status') {
          return http.Response(
            jsonEncode({
              'app': {'name': 'LifeOS', 'version': '1.8.0'},
              'now': '2026-12-01T15:00:00+07:00',
              'vault': {'root': 'D:/ObsidianVault', 'exists': true},
              'agents': {'total': 24, 'installed': 12},
              'repos': {'total': 70, 'dirty': 3},
              'sessions': {'indexed': 250, 'today': 5},
              'tasks': {'open': 4, 'overdue': 1, 'done_today': 2},
              'insights': {'today': 3, 'streak': 7},
              'telegram': {'configured': true},
            }),
            200,
          );
        }
        return http.Response('not found', 404);
      });

      final api = LifeOsApiClient(
        config: const ConnectionConfig(
          baseUrl: 'http://192.168.1.6:8130',
          apiToken: 'secret-pair-token',
        ),
        httpClient: mockClient,
      );

      final status = await api.fetchStatus();
      expect(capturedAuth, 'Bearer secret-pair-token');
      expect(status.version, '1.8.0');
      expect(status.agentsInstalled, 12);
      expect(status.reposTotal, 70);
      expect(status.tasksOverdue, 1);
      expect(status.insightsStreak, 7);
      expect(status.telegramConfigured, isTrue);
    });

    test('throws authRequired exception on HTTP 401', () async {
      final mockClient = MockClient((http.Request req) async {
        return http.Response(
          jsonEncode({'error': 'token diperlukan', 'auth_required': true}),
          401,
        );
      });

      final api = LifeOsApiClient(
        config: const ConnectionConfig(baseUrl: 'http://192.168.1.6:8130'),
        httpClient: mockClient,
      );

      await expectLater(
        api.fetchStatus(),
        throwsA(
          isA<LifeOsApiException>()
              .having((e) => e.statusCode, 'statusCode', 401)
              .having((e) => e.authRequired, 'authRequired', isTrue),
        ),
      );
    });
  });
}
