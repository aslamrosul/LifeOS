import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

import '../../domain/models/lifeos_models.dart';

class LifeOsApiException implements Exception {
  const LifeOsApiException(
    this.message, {
    this.statusCode,
    this.authRequired = false,
  });

  final String message;
  final int? statusCode;
  final bool authRequired;

  @override
  String toString() => message;
}

class LifeOsApiClient {
  LifeOsApiClient({
    required this.config,
    http.Client? httpClient,
    this.timeout = const Duration(seconds: 12),
  }) : _http = httpClient ?? http.Client();

  final ConnectionConfig config;
  final http.Client _http;
  final Duration timeout;

  Map<String, String> _headers() {
    final headers = <String, String>{
      HttpHeaders.acceptHeader: 'application/json',
      HttpHeaders.contentTypeHeader: 'application/json; charset=utf-8',
    };
    if (config.apiToken.trim().isNotEmpty) {
      headers[HttpHeaders.authorizationHeader] =
          'Bearer ${config.apiToken.trim()}';
    }
    return headers;
  }

  Uri _uri(String path, [Map<String, String>? query]) {
    final base = config.normalizedBaseUrl;
    if (base.isEmpty) {
      throw const LifeOsApiException(
        'Server URL belum diisi. Buka Pengaturan Koneksi untuk menyambungkan ke host LifeOS.',
      );
    }
    final parsed = Uri.parse('$base$path');
    return query == null ? parsed : parsed.replace(queryParameters: query);
  }

  Future<Map<String, dynamic>> _getJson(
    String path, [
    Map<String, String>? query,
  ]) async {
    try {
      final response = await _http
          .get(_uri(path, query), headers: _headers())
          .timeout(timeout);
      return _decodeResponse(response);
    } on LifeOsApiException {
      rethrow;
    } catch (err) {
      throw LifeOsApiException('Tidak bisa menghubungi server LifeOS: $err');
    }
  }

  Future<Map<String, dynamic>> _postJson(
    String path,
    Map<String, dynamic> body,
  ) async {
    try {
      final response = await _http
          .post(_uri(path), headers: _headers(), body: jsonEncode(body))
          .timeout(timeout);
      return _decodeResponse(response);
    } on LifeOsApiException {
      rethrow;
    } catch (err) {
      throw LifeOsApiException('Permintaan ke server LifeOS gagal: $err');
    }
  }

  Map<String, dynamic> _decodeResponse(http.Response response) {
    Map<String, dynamic> data = const <String, dynamic>{};
    if (response.body.isNotEmpty) {
      final decoded = jsonDecode(response.body);
      if (decoded is Map<String, dynamic>) {
        data = decoded;
      }
    }
    if (response.statusCode == 401) {
      throw LifeOsApiException(
        (data['error'] as String?) ??
            'Token pairing LAN diperlukan atau tidak valid.',
        statusCode: 401,
        authRequired: true,
      );
    }
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw LifeOsApiException(
        (data['error'] as String?) ??
            'Server menolak permintaan (HTTP ${response.statusCode}).',
        statusCode: response.statusCode,
      );
    }
    return data;
  }

  Future<HealthInfo> checkHealth() async {
    final json = await _getJson('/api/health');
    return HealthInfo.fromJson(json);
  }

  Future<LifeOsStatus> fetchStatus() async {
    final json = await _getJson('/api/status');
    return LifeOsStatus.fromJson(json);
  }

  Future<String> fetchActivityDigest() async {
    final json = await _getJson('/api/activity', {'days': '14', 'limit': '12'});
    return (json['digest'] as String?) ?? '';
  }

  Future<List<LifeOsTask>> fetchTasks({String status = 'open'}) async {
    final json = await _getJson('/api/tasks', {
      'status': status,
      'limit': '100',
    });
    final overdueRaw = (json['overdue'] as List<dynamic>?) ?? const <dynamic>[];
    final overdueUids = overdueRaw.map((Object? e) => '$e').toSet();
    final rows = (json['tasks'] as List<dynamic>?) ?? const <dynamic>[];
    return rows
        .whereType<Map<String, dynamic>>()
        .map((row) => LifeOsTask.fromJson(row, overdueUids: overdueUids))
        .toList();
  }

  Future<LifeOsTask> createTask({
    required String title,
    String when = '',
  }) async {
    final json = await _postJson('/api/task', {'title': title, 'when': when});
    final taskMap =
        (json['task'] as Map<String, dynamic>?) ?? const <String, dynamic>{};
    return LifeOsTask.fromJson(taskMap);
  }

  Future<void> completeTask(String taskUid) async {
    await _postJson('/api/task/$taskUid/done', const <String, dynamic>{});
  }

  Future<void> dropTask(String taskUid) async {
    await _postJson('/api/task/$taskUid/drop', const <String, dynamic>{});
  }

  Future<List<LifeOsInsight>> fetchInsights() async {
    final json = await _getJson('/api/insights', {'limit': '50'});
    final rows = (json['insights'] as List<dynamic>?) ?? const <dynamic>[];
    return rows
        .whereType<Map<String, dynamic>>()
        .map(LifeOsInsight.fromJson)
        .toList();
  }

  Future<void> createInsight({
    required String text,
    String title = '',
    List<String> tags = const <String>[],
  }) async {
    await _postJson('/api/insight', {
      'text': text,
      'title': title,
      'tags': tags,
      'source': 'lifeos-app',
    });
  }

  Future<List<LifeOsAgent>> fetchAgents() async {
    final json = await _getJson('/api/agents', {'include': '1'});
    final rows = (json['agents'] as List<dynamic>?) ?? const <dynamic>[];
    return rows
        .whereType<Map<String, dynamic>>()
        .map(LifeOsAgent.fromJson)
        .toList();
  }

  Future<List<LifeOsRepo>> fetchRepos() async {
    final json = await _getJson('/api/repos', {'limit': '200'});
    final rows = (json['repos'] as List<dynamic>?) ?? const <dynamic>[];
    return rows
        .whereType<Map<String, dynamic>>()
        .map(LifeOsRepo.fromJson)
        .toList();
  }

  Future<List<LifeOsSession>> fetchSessions() async {
    final json = await _getJson('/api/sessions', {'limit': '60'});
    final rows = (json['sessions'] as List<dynamic>?) ?? const <dynamic>[];
    return rows
        .whereType<Map<String, dynamic>>()
        .map(LifeOsSession.fromJson)
        .toList();
  }

  Future<List<VaultSearchHit>> searchVault(String query) async {
    final json = await _getJson('/api/search', {'q': query, 'limit': '30'});
    final rows = (json['results'] as List<dynamic>?) ?? const <dynamic>[];
    return rows
        .whereType<Map<String, dynamic>>()
        .map(VaultSearchHit.fromJson)
        .toList();
  }

  Future<String> sendChat(String text) async {
    final json = await _postJson('/api/chat', {'text': text});
    return (json['answer'] as String?) ?? '';
  }

  Future<bool> triggerScan() async {
    final json = await _postJson('/api/scan', const <String, dynamic>{});
    return json['started'] == true;
  }

  Future<String> sendCompanionCommand(String query) async {
    final base = config.companionHttpBase;
    if (base == null) {
      throw const LifeOsApiException('Host LifeOS belum dikonfigurasi.');
    }
    try {
      final response = await _http
          .post(
            base.replace(path: '/api/ask'),
            headers: const <String, String>{
              HttpHeaders.contentTypeHeader: 'application/json; charset=utf-8',
            },
            body: jsonEncode({'query': query}),
          )
          .timeout(timeout);
      final data = _decodeResponse(response);
      return (data['reply'] as String?) ?? '';
    } on LifeOsApiException {
      rethrow;
    } catch (err) {
      throw LifeOsApiException(
        'Bluey Companion tidak aktif di port ${config.companionPort}: $err',
      );
    }
  }
}
