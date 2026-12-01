import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

import '../../../data/services/connection_store.dart';
import '../../../data/services/lifeos_api_client.dart';
import '../../../domain/models/lifeos_models.dart';

class LifeOsController extends ChangeNotifier {
  LifeOsController({required ConnectionStore store, http.Client? httpClient})
    : _store = store,
      _httpClient = httpClient;

  final ConnectionStore _store;
  final http.Client? _httpClient;

  ConnectionConfig _config = FileConnectionStore.defaultConfigForPlatform();
  ConnectionConfig get config => _config;

  ThemeMode _themeMode = ThemeMode.dark;
  ThemeMode get themeMode => _themeMode;

  bool _initialized = false;
  bool get initialized => _initialized;

  HealthInfo? _health;
  HealthInfo? get health => _health;

  LifeOsStatus? _status;
  LifeOsStatus? get status => _status;

  String _digest = '';
  String get digest => _digest;

  List<LifeOsTask> _tasks = const <LifeOsTask>[];
  List<LifeOsTask> get tasks => _tasks;

  List<LifeOsInsight> _insights = const <LifeOsInsight>[];
  List<LifeOsInsight> get insights => _insights;

  List<LifeOsAgent> _agents = const <LifeOsAgent>[];
  List<LifeOsAgent> get agents => _agents;

  List<LifeOsRepo> _repos = const <LifeOsRepo>[];
  List<LifeOsRepo> get repos => _repos;

  List<LifeOsSession> _sessions = const <LifeOsSession>[];
  List<LifeOsSession> get sessions => _sessions;

  List<VaultSearchHit> _searchHits = const <VaultSearchHit>[];
  List<VaultSearchHit> get searchHits => _searchHits;

  final List<ChatEntry> _chat = <ChatEntry>[];
  List<ChatEntry> get chat => List<ChatEntry>.unmodifiable(_chat);

  bool _loadingOverview = false;
  bool get loadingOverview => _loadingOverview;

  bool _loadingTasks = false;
  bool get loadingTasks => _loadingTasks;

  bool _loadingWorkspace = false;
  bool get loadingWorkspace => _loadingWorkspace;

  bool _sendingChat = false;
  bool get sendingChat => _sendingChat;

  String? _error;
  String? get error => _error;

  LifeOsApiClient get client =>
      LifeOsApiClient(config: _config, httpClient: _httpClient);

  Future<void> initialize() async {
    _config = await _store.loadConfig();
    _themeMode = await _store.loadThemeMode();
    _initialized = true;
    notifyListeners();
    if (_config.normalizedBaseUrl.isNotEmpty) {
      await refreshOverview();
    }
  }

  Future<void> toggleTheme() async {
    _themeMode = _themeMode == ThemeMode.dark
        ? ThemeMode.light
        : ThemeMode.dark;
    notifyListeners();
    await _store.saveThemeMode(_themeMode);
  }

  Future<HealthInfo> testAndSaveConnection(ConnectionConfig next) async {
    final probe = LifeOsApiClient(config: next, httpClient: _httpClient);
    final info = await probe.checkHealth();
    _config = next;
    _health = info;
    _error = null;
    await _store.saveConfig(next);
    notifyListeners();
    await refreshOverview();
    return info;
  }

  Future<void> refreshOverview() async {
    if (_config.normalizedBaseUrl.isEmpty) {
      _error = 'Belum terhubung ke host LifeOS.';
      notifyListeners();
      return;
    }
    _loadingOverview = true;
    _error = null;
    notifyListeners();
    try {
      final results = await Future.wait<Object?>([
        client.checkHealth(),
        client.fetchStatus(),
        client.fetchActivityDigest(),
      ]);
      _health = results[0] as HealthInfo;
      _status = results[1] as LifeOsStatus;
      _digest = results[2] as String;
    } catch (err) {
      _error = err.toString();
    } finally {
      _loadingOverview = false;
      notifyListeners();
    }
  }

  Future<void> refreshTasks() async {
    if (_config.normalizedBaseUrl.isEmpty) return;
    _loadingTasks = true;
    _error = null;
    notifyListeners();
    try {
      _tasks = await client.fetchTasks(status: 'open');
    } catch (err) {
      _error = err.toString();
    } finally {
      _loadingTasks = false;
      notifyListeners();
    }
  }

  Future<void> addTask(String title, {String when = ''}) async {
    final trimmed = title.trim();
    if (trimmed.isEmpty) return;
    await client.createTask(title: trimmed, when: when.trim());
    await refreshTasks();
    await refreshOverview();
  }

  Future<void> completeTask(String taskUid) async {
    await client.completeTask(taskUid);
    await refreshTasks();
    await refreshOverview();
  }

  Future<void> dropTask(String taskUid) async {
    await client.dropTask(taskUid);
    await refreshTasks();
    await refreshOverview();
  }

  Future<void> refreshWorkspace() async {
    if (_config.normalizedBaseUrl.isEmpty) return;
    _loadingWorkspace = true;
    _error = null;
    notifyListeners();
    try {
      final results = await Future.wait<Object?>([
        client.fetchAgents(),
        client.fetchRepos(),
        client.fetchSessions(),
        client.fetchInsights(),
      ]);
      _agents = results[0] as List<LifeOsAgent>;
      _repos = results[1] as List<LifeOsRepo>;
      _sessions = results[2] as List<LifeOsSession>;
      _insights = results[3] as List<LifeOsInsight>;
    } catch (err) {
      _error = err.toString();
    } finally {
      _loadingWorkspace = false;
      notifyListeners();
    }
  }

  Future<void> captureInsight({
    required String text,
    String title = '',
    List<String> tags = const <String>[],
  }) async {
    final trimmed = text.trim();
    if (trimmed.isEmpty) return;
    await client.createInsight(text: trimmed, title: title.trim(), tags: tags);
    await refreshWorkspace();
    await refreshOverview();
  }

  Future<void> searchVault(String query) async {
    final q = query.trim();
    if (q.isEmpty) {
      _searchHits = const <VaultSearchHit>[];
      notifyListeners();
      return;
    }
    _searchHits = await client.searchVault(q);
    notifyListeners();
  }

  Future<void> sendChat(String text) async {
    final trimmed = text.trim();
    if (trimmed.isEmpty) return;
    _chat.add(
      ChatEntry(isUser: true, text: trimmed, timestamp: DateTime.now()),
    );
    _sendingChat = true;
    notifyListeners();
    try {
      final answer = await client.sendChat(trimmed);
      _chat.add(
        ChatEntry(
          isUser: false,
          text: answer.isEmpty ? 'Tidak ada balasan dari server.' : answer,
          timestamp: DateTime.now(),
        ),
      );
    } catch (err) {
      _chat.add(
        ChatEntry(
          isUser: false,
          text: 'Gagal mengirim pesan: $err',
          timestamp: DateTime.now(),
        ),
      );
    } finally {
      _sendingChat = false;
      notifyListeners();
    }
  }

  Future<bool> triggerScan() => client.triggerScan();

  Future<String> sendCompanionCommand(String query) =>
      client.sendCompanionCommand(query);
}
