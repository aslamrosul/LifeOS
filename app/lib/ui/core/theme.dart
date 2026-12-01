import 'package:flutter/material.dart';

/// Exact LifeOS quiet instrument-panel design tokens (matching web/style.css).
class LifeOsPalette extends ThemeExtension<LifeOsPalette> {
  const LifeOsPalette({
    required this.bg,
    required this.surface,
    required this.inset,
    required this.border,
    required this.fg,
    required this.muted,
    required this.faint,
    required this.accent,
    required this.ok,
    required this.warn,
    required this.danger,
    required this.info,
  });

  final Color bg;
  final Color surface;
  final Color inset;
  final Color border;
  final Color fg;
  final Color muted;
  final Color faint;
  final Color accent;
  final Color ok;
  final Color warn;
  final Color danger;
  final Color info;

  static const dark = LifeOsPalette(
    bg: Color(0xFF0B0F17),
    surface: Color(0xFF121826),
    inset: Color(0xFF0E1420),
    border: Color(0xFF1E2A3D),
    fg: Color(0xFFE6EDF7),
    muted: Color(0xFF8B9AB1),
    faint: Color(0xFF6B7C96),
    accent: Color(0xFF5B8CFF),
    ok: Color(0xFF3ECF8E),
    warn: Color(0xFFF0B429),
    danger: Color(0xFFF2545B),
    info: Color(0xFF37B8D6),
  );

  static const light = LifeOsPalette(
    bg: Color(0xFFF6F8FC),
    surface: Color(0xFFFFFFFF),
    inset: Color(0xFFEEF1F7),
    border: Color(0xFFDDE3ED),
    fg: Color(0xFF16202F),
    muted: Color(0xFF4A5B73),
    faint: Color(0xFF667790),
    accent: Color(0xFF2F5FD8),
    ok: Color(0xFF1A8754),
    warn: Color(0xFFB4690E),
    danger: Color(0xFFC9313B),
    info: Color(0xFF127A96),
  );

  @override
  LifeOsPalette copyWith({
    Color? bg,
    Color? surface,
    Color? inset,
    Color? border,
    Color? fg,
    Color? muted,
    Color? faint,
    Color? accent,
    Color? ok,
    Color? warn,
    Color? danger,
    Color? info,
  }) {
    return LifeOsPalette(
      bg: bg ?? this.bg,
      surface: surface ?? this.surface,
      inset: inset ?? this.inset,
      border: border ?? this.border,
      fg: fg ?? this.fg,
      muted: muted ?? this.muted,
      faint: faint ?? this.faint,
      accent: accent ?? this.accent,
      ok: ok ?? this.ok,
      warn: warn ?? this.warn,
      danger: danger ?? this.danger,
      info: info ?? this.info,
    );
  }

  @override
  LifeOsPalette lerp(ThemeExtension<LifeOsPalette>? other, double t) {
    if (other is! LifeOsPalette) return this;
    return LifeOsPalette(
      bg: Color.lerp(bg, other.bg, t)!,
      surface: Color.lerp(surface, other.surface, t)!,
      inset: Color.lerp(inset, other.inset, t)!,
      border: Color.lerp(border, other.border, t)!,
      fg: Color.lerp(fg, other.fg, t)!,
      muted: Color.lerp(muted, other.muted, t)!,
      faint: Color.lerp(faint, other.faint, t)!,
      accent: Color.lerp(accent, other.accent, t)!,
      ok: Color.lerp(ok, other.ok, t)!,
      warn: Color.lerp(warn, other.warn, t)!,
      danger: Color.lerp(danger, other.danger, t)!,
      info: Color.lerp(info, other.info, t)!,
    );
  }
}

class LifeOsTheme {
  static ThemeData build(Brightness brightness) {
    final isDark = brightness == Brightness.dark;
    final palette = isDark ? LifeOsPalette.dark : LifeOsPalette.light;
    final scheme = ColorScheme(
      brightness: brightness,
      primary: palette.accent,
      onPrimary: Colors.white,
      secondary: palette.ok,
      onSecondary: isDark ? const Color(0xFF062015) : Colors.white,
      error: palette.danger,
      onError: Colors.white,
      surface: palette.surface,
      onSurface: palette.fg,
      outline: palette.border,
      surfaceContainerHighest: palette.inset,
    );

    return ThemeData(
      useMaterial3: true,
      brightness: brightness,
      colorScheme: scheme,
      scaffoldBackgroundColor: palette.bg,
      extensions: <ThemeExtension<dynamic>>[palette],
      appBarTheme: AppBarTheme(
        backgroundColor: palette.surface,
        foregroundColor: palette.fg,
        elevation: 0,
        scrolledUnderElevation: 0,
        shape: Border(bottom: BorderSide(color: palette.border)),
      ),
      cardTheme: CardThemeData(
        color: palette.surface,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(10),
          side: BorderSide(color: palette.border),
        ),
      ),
      dividerTheme: DividerThemeData(color: palette.border, thickness: 1),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: palette.inset,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 12,
          vertical: 12,
        ),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(8),
          borderSide: BorderSide(color: palette.border),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(8),
          borderSide: BorderSide(color: palette.border),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(8),
          borderSide: BorderSide(color: palette.accent, width: 1.5),
        ),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: palette.surface,
        indicatorColor: palette.accent.withValues(alpha: 0.16),
        height: 64,
      ),
      navigationRailTheme: NavigationRailThemeData(
        backgroundColor: palette.surface,
        indicatorColor: palette.accent.withValues(alpha: 0.16),
        selectedIconTheme: IconThemeData(color: palette.accent),
        selectedLabelTextStyle: TextStyle(
          color: palette.accent,
          fontWeight: FontWeight.w600,
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          minimumSize: const Size(44, 44),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          minimumSize: const Size(44, 44),
          side: BorderSide(color: palette.border),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
        ),
      ),
    );
  }
}

extension LifeOsPaletteContext on BuildContext {
  LifeOsPalette get palette =>
      Theme.of(this).extension<LifeOsPalette>() ?? LifeOsPalette.dark;
}
