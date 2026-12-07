namespace NWOS.DesktopShell;

public enum BoxDisplayMode
{
    /// <summary>Box öffnet bei Mouseover, schließt beim Verlassen (Abschnitt 18).</summary>
    Hover,

    /// <summary>Box bleibt dauerhaft geöffnet, bis der Nutzer sie manuell schließt (Abschnitt 18).</summary>
    Static,
}

public sealed record BoxItem(
    string ItemId,
    string SourcePath,
    BoxItemKind Kind,
    DateTimeOffset AddedAt);

public enum BoxItemKind
{
    File,
    Folder,
    Shortcut,
    Widget,
}

/// <summary>
/// Eine Smart Box (Architekturdokument Abschnitt 17). Für Phase 2 bewusst
/// OHNE Passwortschutz (laut Entwicklungsplan Abschnitt 13: "einfache Boxen
/// (ohne Passwortschutz zunächst)") - das Feld ist vorbereitet, aber die
/// Durchsetzung kommt erst, wenn sie auch wirklich sicher implementiert und
/// getestet werden kann (kein Fake-Passwortfeld, Abschnitt 40).
/// </summary>
public sealed class SmartBox
{
    public const double MinOpacity = 0.2;
    public const double MaxOpacity = 1.0;
    public const double DefaultOpacity = 0.85;
    public const int MinIconSize = 16;
    public const int MaxIconSize = 128;
    public const int DefaultIconSize = 48;
    public const int MaxNameLength = 100;

    public string BoxId { get; }
    public string Name { get; set; }
    public BoxDisplayMode DisplayMode { get; set; } = BoxDisplayMode.Hover;
    public int Width { get; set; } = 320;
    public int Height { get; set; } = 240;
    public int PositionX { get; set; }
    public int PositionY { get; set; }
    public double Opacity { get; set; } = DefaultOpacity;
    public bool IsCollapsed { get; set; }
    public string? TintColor { get; set; }
    public int IconSize { get; set; } = DefaultIconSize;

    public static bool IsValidOpacity(double value) =>
        !double.IsNaN(value) && !double.IsInfinity(value)
        && value >= MinOpacity && value <= MaxOpacity;

    public static bool IsValidIconSize(int value) =>
        value >= MinIconSize && value <= MaxIconSize;

    public static bool IsValidName(string? value) =>
        !string.IsNullOrWhiteSpace(value) && value.Length <= MaxNameLength;

    public static bool TryNormalizeTintColor(string? value, out string? normalized)
    {
        normalized = null;
        if (string.IsNullOrWhiteSpace(value))
        {
            return true;
        }

        var text = value.Trim();
        if (text.Length != 7 || text[0] != '#' || !text.Skip(1).All(Uri.IsHexDigit))
        {
            return false;
        }

        normalized = text.ToUpperInvariant();
        return true;
    }

    // TODO(Phase 2, nach Grundgerüst): Passwortschutz mit sicherem Hashing
    // (z. B. PBKDF2) implementieren, bevor dieses Feld über die UI gesetzt
    // werden kann. Bis dahin bleibt es ungenutzt statt eine Sicherheitsfunktion
    // vorzutäuschen, die nicht wirklich schützt.
    public string? PasswordHashPlaceholder { get; set; }

    private readonly List<BoxItem> _items = new();
    public IReadOnlyList<BoxItem> Items => _items;

    public SmartBox(string boxId, string name)
    {
        BoxId = boxId;
        Name = name;
    }

    public static SmartBox Create(string name) => new(Guid.NewGuid().ToString("N"), name);

    public BoxItem AddItem(string sourcePath, BoxItemKind kind)
    {
        var item = new BoxItem(Guid.NewGuid().ToString("N"), sourcePath, kind, DateTimeOffset.UtcNow);
        _items.Add(item);
        return item;
    }

    public bool RemoveItem(string itemId) =>
        _items.RemoveAll(i => i.ItemId == itemId) > 0;

    /// <summary>
    /// Durchsucht ausschließlich den Inhalt dieser Box (Abschnitt 19: "Die
    /// integrierte Suchfunktion durchsucht ausschließlich den Inhalt der
    /// jeweiligen Box.") - bewusst getrennt von der globalen Suche in
    /// <see cref="SearchIndex"/>.
    /// </summary>
    public IEnumerable<BoxItem> SearchContent(string query)
    {
        if (string.IsNullOrWhiteSpace(query))
        {
            return Items;
        }

        return Items.Where(i =>
            Path.GetFileName(i.SourcePath).Contains(query, StringComparison.OrdinalIgnoreCase));
    }
}
