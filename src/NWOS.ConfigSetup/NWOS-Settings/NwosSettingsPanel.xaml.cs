using System.Collections.ObjectModel;
using System.Globalization;
using System.IO;
using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using NWOS.ConfigSetup;

namespace NWOS.DesktopShell.Ui;

public sealed class BoxAppearanceSettingsItem
{
    public string BoxId { get; init; } = string.Empty;
    public string Name { get; set; } = string.Empty;
    public double Opacity { get; set; } = 0.85;
    public string? TintColor { get; set; }
    public string IconSizeText { get; set; } = "48";
    public string DisplayMode { get; set; } = "hover";
}

public partial class NwosSettingsPanel : UserControl
{
    private readonly ConfigStore _configStore;
    private readonly ObservableCollection<BoxAppearanceSettingsItem> _boxes = new();
    private NwosConfiguration? _configuration;
    private bool _configurationLoaded;

    public event Action<NwosConfiguration>? ConfigurationChanged;
    public event EventHandler? BackRequested;
    public event Action? BoxAppearanceChanged;
    public Func<string, object, Task<JsonDocument?>>? BoxMessageRequested { get; set; }
    public Func<string?>? BoxMessageError { get; set; }

    public NwosSettingsPanel()
    {
        InitializeComponent();

        var configDirectory = Environment.GetEnvironmentVariable("NWOS_CONFIG_DIR")
            ?? Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "NWOS");
        _configStore = new ConfigStore(configDirectory);
        SmartBoxesItemsControl.ItemsSource = _boxes;
        ShowCategory("General");
    }

    public async Task LoadConfigurationAsync(bool forceReload = false)
    {
        if (_configurationLoaded && !forceReload)
        {
            return;
        }

        _configuration = null;
        _configurationLoaded = false;
        try
        {
            _configuration = await _configStore.LoadAsync(CancellationToken.None);
            DesktopShellCheckBox.IsChecked = _configuration.EnableDesktopShell;
            WidgetsCheckBox.IsChecked = _configuration.EnableWidgets;
            AliceCheckBox.IsChecked = _configuration.EnableAlice;
            MarcCheckBox.IsChecked = _configuration.EnableMarc;
            AlyaCheckBox.IsChecked = _configuration.EnableAlya;
            SystemCenterCheckBox.IsChecked = _configuration.EnableSystemCenter;
            AccentComboBox.SelectedValue = _configuration.MasterFlyoutAccent;
            FlyoutBackgroundCheckBox.IsChecked = _configuration.ShowMasterFlyoutBackground;
            _configurationLoaded = true;
            ConfigurationChanged?.Invoke(_configuration);
            await LoadSmartBoxesAsync();
        }
        catch (Exception ex)
        {
            MessageBox.Show(
                Window.GetWindow(this),
                $"NWOS-Konfiguration konnte nicht geladen werden.\n\n{ex.Message}",
                "NWOS-Einstellungen",
                MessageBoxButton.OK,
                MessageBoxImage.Error);
        }
    }

    private void GeneralCategory_Click(object sender, RoutedEventArgs e) => ShowCategory("General");

    private void DesignCategory_Click(object sender, RoutedEventArgs e) => ShowCategory("Design");

    private void ShowCategory(string category)
    {
        var isGeneral = category == "General";
        GeneralSettingsPage.Visibility = isGeneral ? Visibility.Visible : Visibility.Collapsed;
        DesignSettingsPage.Visibility = isGeneral ? Visibility.Collapsed : Visibility.Visible;
        GeneralCategoryButton.Background = isGeneral
            ? new System.Windows.Media.SolidColorBrush(System.Windows.Media.Color.FromRgb(43, 74, 105))
            : null;
        DesignCategoryButton.Background = isGeneral
            ? null
            : new System.Windows.Media.SolidColorBrush(System.Windows.Media.Color.FromRgb(43, 74, 105));
        SaveStatusText.Text = string.Empty;
    }

    private void Back_Click(object sender, RoutedEventArgs e) => BackRequested?.Invoke(this, EventArgs.Empty);

    private async Task LoadSmartBoxesAsync()
    {
        _boxes.Clear();
        BoxesStatusText.Text = string.Empty;
        if (BoxMessageRequested is null)
        {
            BoxesStatusText.Text = "Cardinal ist nicht verfügbar; Boxen können nicht geladen werden.";
            return;
        }

        using var response = await BoxMessageRequested("box.list", new { });
        if (response is null)
        {
            BoxesStatusText.Text = $"Boxen konnten nicht geladen werden. {BoxMessageError?.Invoke()}".Trim();
            return;
        }

        foreach (var box in response.RootElement.EnumerateArray())
        {
            var displayMode = box.TryGetProperty("displayMode", out var mode)
                && mode.TryGetInt32(out var modeValue)
                && modeValue == 1
                    ? "static"
                    : "hover";
            var opacity = box.TryGetProperty("opacity", out var opacityValue)
                && opacityValue.TryGetDouble(out var opacityNumber)
                    ? opacityNumber
                    : 0.85;
            var iconSize = box.TryGetProperty("iconSize", out var iconSizeValue)
                && iconSizeValue.TryGetInt32(out var iconSizeNumber)
                    ? iconSizeNumber
                    : 48;
            _boxes.Add(new BoxAppearanceSettingsItem
            {
                BoxId = box.GetProperty("boxId").GetString() ?? string.Empty,
                Name = box.GetProperty("name").GetString() ?? string.Empty,
                Opacity = opacity,
                TintColor = box.TryGetProperty("tintColor", out var tintValue)
                    && tintValue.ValueKind == JsonValueKind.String
                        ? tintValue.GetString()
                        : null,
                IconSizeText = iconSize.ToString(CultureInfo.InvariantCulture),
                DisplayMode = displayMode,
            });
        }

        if (_boxes.Count == 0)
        {
            BoxesStatusText.Text = "Noch keine Boxen vorhanden.";
        }
    }

    private async void SaveBoxAppearance_Click(object sender, RoutedEventArgs e)
    {
        if (sender is not FrameworkElement { DataContext: BoxAppearanceSettingsItem box })
        {
            return;
        }

        var name = box.Name.Trim();
        var tintColor = string.IsNullOrWhiteSpace(box.TintColor) ? null : box.TintColor.Trim();
        if (name.Length is 0 or > 100)
        {
            BoxesStatusText.Text = "Der Name muss 1 bis 100 Zeichen enthalten.";
            return;
        }
        if (!double.IsFinite(box.Opacity) || box.Opacity is < 0.2 or > 1.0)
        {
            BoxesStatusText.Text = "Die Deckkraft muss zwischen 20 % und 100 % liegen.";
            return;
        }
        if (!int.TryParse(box.IconSizeText, NumberStyles.None, CultureInfo.InvariantCulture, out var iconSize)
            || iconSize is < 16 or > 128)
        {
            BoxesStatusText.Text = "Die Symbolgröße muss eine ganze Zahl von 16 bis 128 sein.";
            return;
        }
        if (tintColor is not null
            && (tintColor.Length != 7
                || tintColor[0] != '#'
                || !tintColor.Skip(1).All(Uri.IsHexDigit)))
        {
            BoxesStatusText.Text = "Die Farbe muss im Format #RRGGBB angegeben werden.";
            return;
        }
        if (BoxMessageRequested is null)
        {
            BoxesStatusText.Text = "Cardinal ist nicht verfügbar; Änderungen wurden nicht gespeichert.";
            return;
        }

        try
        {
            using var response = await BoxMessageRequested(
                "box.update",
                new
                {
                    boxId = box.BoxId,
                    name,
                    opacity = box.Opacity,
                    tintColor,
                    iconSize,
                    displayMode = box.DisplayMode,
                });
            if (response is null)
            {
                BoxesStatusText.Text =
                    $"Boxänderung konnte nicht gespeichert werden. {BoxMessageError?.Invoke()}".Trim();
                return;
            }

            box.Name = name;
            box.TintColor = tintColor;
            box.IconSizeText = iconSize.ToString(CultureInfo.InvariantCulture);
            BoxesStatusText.Text = $"„{name}“ wurde gespeichert.";
            BoxAppearanceChanged?.Invoke();
        }
        catch (Exception error)
        {
            BoxesStatusText.Text = $"Boxänderung fehlgeschlagen: {error.Message}";
        }
    }

    private async void Save_Click(object sender, RoutedEventArgs e)
    {
        if (_configuration is null)
        {
            await LoadConfigurationAsync();
            if (_configuration is null)
            {
                return;
            }
        }

        SaveButton.IsEnabled = false;
        SaveStatusText.Text = string.Empty;
        try
        {
            _configuration.EnableDesktopShell = DesktopShellCheckBox.IsChecked == true;
            _configuration.EnableWidgets = WidgetsCheckBox.IsChecked == true;
            _configuration.EnableAlice = AliceCheckBox.IsChecked == true;
            _configuration.EnableMarc = MarcCheckBox.IsChecked == true;
            _configuration.EnableAlya = AlyaCheckBox.IsChecked == true;
            _configuration.EnableSystemCenter = SystemCenterCheckBox.IsChecked == true;
            _configuration.MasterFlyoutAccent = AccentComboBox.SelectedValue as string ?? "Blue";
            _configuration.ShowMasterFlyoutBackground = FlyoutBackgroundCheckBox.IsChecked == true;
            await _configStore.SaveAsync(_configuration, CancellationToken.None);
            ConfigurationChanged?.Invoke(_configuration);
            SaveStatusText.Text = "Einstellungen gespeichert.";
        }
        catch (Exception ex)
        {
            MessageBox.Show(
                Window.GetWindow(this),
                $"NWOS-Konfiguration konnte nicht gespeichert werden.\n\n{ex.Message}",
                "NWOS-Einstellungen",
                MessageBoxButton.OK,
                MessageBoxImage.Error);
        }
        finally
        {
            SaveButton.IsEnabled = true;
        }
    }
}
