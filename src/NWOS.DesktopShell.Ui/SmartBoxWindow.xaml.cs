using System.Windows;
using System.Windows.Input;
using System.Windows.Media;
using NWOS.DesktopShell.Ui.ViewModels;

namespace NWOS.DesktopShell.Ui;

public partial class SmartBoxWindow : Window
{
    private readonly Func<string, bool, Task<bool>> _saveCollapsedState;

    public SmartBoxWindow(
        BoxViewModel viewModel,
        Func<string, bool, Task<bool>> saveCollapsedState)
    {
        InitializeComponent();
        DataContext = viewModel;
        _saveCollapsedState = saveCollapsedState;
        ApplyBackground(viewModel);
        viewModel.PropertyChanged += (_, args) =>
        {
            if (args.PropertyName is nameof(BoxViewModel.Opacity) or nameof(BoxViewModel.TintColor))
            {
                ApplyBackground(viewModel);
            }
        };
    }

    private void ApplyBackground(BoxViewModel viewModel)
    {
        var color = Colors.SlateGray;
        if (!string.IsNullOrWhiteSpace(viewModel.TintColor))
        {
            try
            {
                color = (Color)ColorConverter.ConvertFromString(viewModel.TintColor);
            }
            catch (FormatException)
            {
                color = Colors.SlateGray;
            }
        }

        var alpha = (byte)Math.Round(viewModel.Opacity * byte.MaxValue);
        color.A = alpha;
        BoxBorder.Background = new SolidColorBrush(color);
    }

    private async void Header_MouseLeftButtonDown(object sender, MouseButtonEventArgs e)
    {
        if (e.ClickCount != 2 || DataContext is not BoxViewModel viewModel)
        {
            return;
        }

        var previousValue = viewModel.IsCollapsed;
        viewModel.IsCollapsed = !previousValue;
        try
        {
            if (!await _saveCollapsedState(viewModel.BoxId, viewModel.IsCollapsed))
            {
                viewModel.IsCollapsed = previousValue;
                MessageBox.Show(
                    this,
                    "Der Box-Zustand konnte nicht in NWOS gespeichert werden.",
                    "NWOS Box",
                    MessageBoxButton.OK,
                    MessageBoxImage.Warning);
            }
        }
        catch (Exception error)
        {
            viewModel.IsCollapsed = previousValue;
            MessageBox.Show(
                this,
                $"Der Box-Zustand konnte nicht gespeichert werden.\n\n{error.Message}",
                "NWOS Box",
                MessageBoxButton.OK,
                MessageBoxImage.Error);
        }
    }
}
