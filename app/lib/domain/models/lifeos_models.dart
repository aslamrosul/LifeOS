import 'package:flutter/foundation.dart';

@immutable
class ConnectionConfig {
  const ConnectionConfig({
    required this.baseUrl,
    this.apiToken = '',
    this.companionPort = 8135,
  });

  final String baseUrl;
  final String apiToken;
  final int companionPort;

  String get normalizedBaseUrl {
    final trimmed = baseUrl.trim();
    if (trimmed.isEmpty) return '';
    final withScheme =
        trimmed.startsWith('http://') || trimmed.startsWith('https://')
        ? trimmed
        : 'http://$trimmed';
    return withScheme.endsWith('/')
        ? withScheme.substring(0, withScheme.length - 1)
        : withScheme;
  }

  Uri? get companionWsUri {
    final base = normalizedBaseUrl;
    if (base.isEmpty) return null;
    final parsed = Uri.tryParse(base);
    if (parsed == null || parsed.host.isEmpty) return null;
    final scheme = parsed.scheme == 'https' ? 'wss' : 'ws';
    return Uri(
      scheme: scheme,
      host: parsed.host,
      port: companionPort,
      path: '/ws',
    );
  }

  Uri? get companionHttpBase {
    final base = normalizedBaseUrl;
    if (base.isEmpty) return null;
    final parsed = Uri.tryParse(base);
    if (parsed == null || parsed.host.isEmpty) return null;
    return Uri(scheme: parsed.scheme, host: parsed.host, port: companionPort);
  }

  ConnectionConfig copyWith({
    String? baseUrl,
    String? apiToken,
    int? companionPort,
  }) {
    return ConnectionConfig(
      baseUrl: baseUrl ?? this.baseUrl,
      apiToken: apiToken ?? this.apiToken,
      companionPort: companionPort ?? this.companionPort,
    );
  }

  factory ConnectionConfig.fromJson(Map<String, dynamic> json) {
    return ConnectionConfig(
      baseUrl: (json['baseUrl'] as String?) ?? '',
      apiToken: (json['apiToken'] as String?) ?? '',
      companionPort: (json['companionPort'] as num?)?.toInt() ?? 8135,
    );
  }

  Map<String, dynamic> toJson() => {
    'baseUrl': baseUrl,
    'apiToken': apiToken,
    'companionPort': companionPort,
  };
}

@immutable
class HealthInfo {
  const HealthInfo({
    required this.ok,
    required this.app,
    required this.version,
    required this.platform,
    required this.lan,
    required this.authRequired,
    required this.companionPort,
  });

  final bool ok;
  final String app;
  final String version;
  final String platform;
  final bool lan;
  final bool authRequired;
  final int companionPort;

  factory HealthInfo.fromJson(Map<String, dynamic> json) {
    return HealthInfo(
      ok: json['ok'] == true,
      app: (json['app'] as String?) ?? 'LifeOS',
      version: (json['version'] as String?) ?? '?',
      platform: (json['platform'] as String?) ?? 'Unknown',
      lan: json['lan'] == true,
      authRequired: json['auth_required'] == true,
      companionPort: (json['companion_port'] as num?)?.toInt() ?? 8135,
    );
  }
}

@immutable
class LifeOsStatus {
  const LifeOsStatus({
    required this.version,
    required this.now,
    required this.agentsInstalled,
    required this.agentsTotal,
    required this.reposTotal,
    required this.reposDirty,
    required this.sessionsToday,
    required this.sessionsIndexed,
    required this.tasksOpen,
    required this.tasksOverdue,
    required this.tasksDoneToday,
    required this.insightsToday,
    required this.insightsStreak,
    required this.telegramConfigured,
    required this.vaultRoot,
  });

  final String version;
  final String now;
  final int agentsInstalled;
  final int agentsTotal;
  final int reposTotal;
  final int reposDirty;
  final int sessionsToday;
  final int sessionsIndexed;
  final int tasksOpen;
  final int tasksOverdue;
  final int tasksDoneToday;
  final int insightsToday;
  final int insightsStreak;
  final bool telegramConfigured;
  final String vaultRoot;

  factory LifeOsStatus.fromJson(Map<String, dynamic> json) {
    final app = _asMap(json['app']);
    final agents = _asMap(json['agents']);
    final repos = _asMap(json['repos']);
    final sessions = _asMap(json['sessions']);
    final tasks = _asMap(json['tasks']);
    final insights = _asMap(json['insights']);
    final telegram = _asMap(json['telegram']);
    final vault = _asMap(json['vault']);

    return LifeOsStatus(
      version: (app['version'] as String?) ?? '?',
      now: (json['now'] as String?) ?? '',
      agentsInstalled: _asInt(agents['installed']),
      agentsTotal: _asInt(agents['total']),
      reposTotal: _asInt(repos['total']),
      reposDirty: _asInt(repos['dirty']),
      sessionsToday: _asInt(sessions['today']),
      sessionsIndexed: _asInt(sessions['indexed']),
      tasksOpen: _asInt(tasks['open']),
      tasksOverdue: _asInt(tasks['overdue']),
      tasksDoneToday: _asInt(tasks['done_today']),
      insightsToday: _asInt(insights['today']),
      insightsStreak: _asInt(insights['streak']),
      telegramConfigured: telegram['configured'] == true,
      vaultRoot: (vault['root'] as String?) ?? '',
    );
  }
}

@immutable
class LifeOsTask {
  const LifeOsTask({
    required this.taskUid,
    required this.title,
    required this.status,
    required this.priority,
    required this.isOverdue,
    this.dueAt,
    this.rrule = '',
    this.project = '',
    this.notes = '',
  });

  final String taskUid;
  final String title;
  final String status;
  final int priority;
  final bool isOverdue;
  final double? dueAt;
  final String rrule;
  final String project;
  final String notes;

  factory LifeOsTask.fromJson(
    Map<String, dynamic> json, {
    Set<String> overdueUids = const <String>{},
  }) {
    final uid = (json['task_uid'] as String?) ?? '';
    return LifeOsTask(
      taskUid: uid,
      title: (json['title'] as String?) ?? '',
      status: (json['status'] as String?) ?? 'open',
      priority: _asInt(json['priority'], fallback: 2),
      isOverdue: overdueUids.contains(uid),
      dueAt: (json['due_at'] as num?)?.toDouble(),
      rrule: (json['rrule'] as String?) ?? '',
      project: (json['project'] as String?) ?? '',
      notes: (json['notes'] as String?) ?? '',
    );
  }
}

@immutable
class LifeOsInsight {
  const LifeOsInsight({
    required this.title,
    required this.text,
    required this.source,
    required this.tags,
    this.createdAt,
  });

  final String title;
  final String text;
  final String source;
  final List<String> tags;
  final double? createdAt;

  factory LifeOsInsight.fromJson(Map<String, dynamic> json) {
    final rawTags = json['tags'];
    final tagList = rawTags is List
        ? rawTags.map((Object? e) => '$e').where((s) => s.isNotEmpty).toList()
        : <String>[];
    return LifeOsInsight(
      title: (json['title'] as String?) ?? (json['name'] as String?) ?? '',
      text:
          (json['summary'] as String?) ??
          (json['text'] as String?) ??
          (json['snippet'] as String?) ??
          '',
      source: (json['source'] as String?) ?? 'vault',
      tags: tagList,
      createdAt:
          (json['created_at'] as num?)?.toDouble() ??
          (json['mtime'] as num?)?.toDouble(),
    );
  }
}

@immutable
class LifeOsAgent {
  const LifeOsAgent({
    required this.id,
    required this.name,
    required this.familyLabel,
    required this.kind,
    required this.installed,
    required this.health,
    required this.sessions,
    required this.blurb,
  });

  final String id;
  final String name;
  final String familyLabel;
  final String kind;
  final bool installed;
  final String health;
  final int sessions;
  final String blurb;

  factory LifeOsAgent.fromJson(Map<String, dynamic> json) {
    return LifeOsAgent(
      id: (json['id'] as String?) ?? '',
      name: (json['name'] as String?) ?? (json['id'] as String?) ?? 'Agent',
      familyLabel:
          (json['family_label'] as String?) ??
          (json['family'] as String?) ??
          '',
      kind: (json['kind'] as String?) ?? '',
      installed: json['installed'] == true || json['installed'] == 1,
      health: (json['health'] as String?) ?? 'missing',
      sessions: _asInt(json['sessions']),
      blurb: (json['blurb'] as String?) ?? '',
    );
  }
}

@immutable
class LifeOsRepo {
  const LifeOsRepo({
    required this.name,
    required this.path,
    required this.branch,
    required this.dirtyFiles,
    required this.lastSubject,
    this.lastCommitAt,
  });

  final String name;
  final String path;
  final String branch;
  final int dirtyFiles;
  final String lastSubject;
  final double? lastCommitAt;

  factory LifeOsRepo.fromJson(Map<String, dynamic> json) {
    final meta = _asMap(json['meta']);
    return LifeOsRepo(
      name: (json['name'] as String?) ?? '',
      path: (json['path'] as String?) ?? '',
      branch: (json['branch'] as String?) ?? '',
      dirtyFiles: _asInt(json['dirty_files']),
      lastSubject: (meta['subject'] as String?) ?? '',
      lastCommitAt: (json['last_commit_at'] as num?)?.toDouble(),
    );
  }
}

@immutable
class LifeOsSession {
  const LifeOsSession({
    required this.agentId,
    required this.title,
    required this.cwd,
    required this.model,
    this.updatedAt,
  });

  final String agentId;
  final String title;
  final String cwd;
  final String model;
  final double? updatedAt;

  factory LifeOsSession.fromJson(Map<String, dynamic> json) {
    return LifeOsSession(
      agentId: (json['agent_id'] as String?) ?? '',
      title: (json['title'] as String?) ?? '',
      cwd: (json['cwd'] as String?) ?? '',
      model: (json['model'] as String?) ?? '',
      updatedAt: (json['updated_at'] as num?)?.toDouble(),
    );
  }
}

@immutable
class VaultSearchHit {
  const VaultSearchHit({
    required this.path,
    required this.title,
    required this.snippet,
  });

  final String path;
  final String title;
  final String snippet;

  factory VaultSearchHit.fromJson(Map<String, dynamic> json) {
    return VaultSearchHit(
      path: (json['path'] as String?) ?? '',
      title: (json['title'] as String?) ?? (json['name'] as String?) ?? '',
      snippet: (json['snippet'] as String?) ?? (json['match'] as String?) ?? '',
    );
  }
}

@immutable
class ChatEntry {
  const ChatEntry({
    required this.isUser,
    required this.text,
    required this.timestamp,
  });

  final bool isUser;
  final String text;
  final DateTime timestamp;
}

Map<String, dynamic> _asMap(Object? raw) {
  if (raw is Map<String, dynamic>) return raw;
  if (raw is Map) {
    return raw.map((Object? k, Object? v) => MapEntry('$k', v));
  }
  return const <String, dynamic>{};
}

int _asInt(Object? raw, {int fallback = 0}) {
  if (raw is int) return raw;
  if (raw is num) return raw.toInt();
  if (raw is String) return int.tryParse(raw) ?? fallback;
  return fallback;
}
