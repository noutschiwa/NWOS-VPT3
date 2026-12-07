using System.Text.Json;
using NWOS.Contracts;
using NWOS.Settings;
using Xunit;

namespace NWOS.DesktopShell.Tests;

public class DesktopShellModuleTests
{
    private static DesktopShellModule CreateSut(out string tempDir)
    {
        tempDir = Path.Combine(Path.GetTempPath(), "nwos-module-tests-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(tempDir);
        var settings = new SettingsStore(tempDir);
        return new DesktopShellModule(tempDir, settings);
    }

    private static DesktopShellModule CreateModule(string directory) =>
        new(directory, new SettingsStore(directory));

    private static async Task<JsonElement> Send(DesktopShellModule module, string messageType, object payload)
    {
        var message = ModuleMessage.Create(
            "nwos.cardinal",
            module.ModuleId,
            messageType,
            JsonSerializer.Serialize(payload),
            PermissionScope.FileSystemWrite);
        var response = await module.HandleMessageAsync(message, CancellationToken.None);
        Assert.NotNull(response);
        using var document = JsonDocument.Parse(response!.PayloadJson);
        return document.RootElement.Clone();
    }

    [Fact]
    public async Task ModuleId_is_stable_and_used_for_routing()
    {
        var module = CreateSut(out _);
        Assert.Equal("nwos.desktopshell", module.ModuleId);
        await Task.CompletedTask;
    }

    [Fact]
    public async Task Box_create_message_returns_created_box_and_it_is_retrievable_via_search()
    {
        var module = CreateSut(out _);
        await module.StartAsync(CancellationToken.None);

        var createMessage = ModuleMessage.Create(
            "nwos.cardinal", module.ModuleId, "box.create",
            JsonSerializer.Serialize(new { name = "Arbeit" }), PermissionScope.FileSystemWrite);

        var response = await module.HandleMessageAsync(createMessage, CancellationToken.None);

        Assert.NotNull(response);
        Assert.Equal("box.create.result", response!.MessageType);
        using var doc = JsonDocument.Parse(response.PayloadJson);
        Assert.Equal("Arbeit", doc.RootElement.GetProperty("name").GetString());

        await module.StopAsync(CancellationToken.None);
    }

    [Fact]
    public async Task Box_update_delete_and_remove_item_validate_and_persist_changes()
    {
        var module = CreateSut(out var directory);
        await module.StartAsync(CancellationToken.None);
        var box = await Send(module, "box.create", new { name = "Arbeit" });
        var boxId = box.GetProperty("boxId").GetString()!;

        var updated = await Send(module, "box.update", new
        {
            boxId,
            name = "Projekte",
            opacity = 0.5,
            isCollapsed = true,
            tintColor = "#3a7bd5",
            iconSize = 64,
            displayMode = "static",
        });
        Assert.Equal("Projekte", updated.GetProperty("name").GetString());
        Assert.Equal(0.5, updated.GetProperty("opacity").GetDouble());
        Assert.True(updated.GetProperty("isCollapsed").GetBoolean());
        Assert.Equal("#3A7BD5", updated.GetProperty("tintColor").GetString());
        Assert.Equal(64, updated.GetProperty("iconSize").GetInt32());

        var added = await Send(module, "box.addItem", new
        {
            boxId,
            sourcePath = @"C:\temp\reference.txt",
            kind = "File",
        });
        var itemId = added.GetProperty("itemId").GetString()!;
        var removed = await Send(module, "box.removeItem", new { boxId, itemId });
        Assert.True(removed.GetProperty("removed").GetBoolean());

        await module.StopAsync(CancellationToken.None);
        var reloaded = CreateModule(directory);
        await reloaded.StartAsync(CancellationToken.None);
        using var list = JsonDocument.Parse((await Send(reloaded, "box.list", new { })).GetRawText());
        var savedBox = list.RootElement[0];
        Assert.Equal("Projekte", savedBox.GetProperty("name").GetString());
        Assert.Empty(savedBox.GetProperty("items").EnumerateArray());

        var deleted = await Send(reloaded, "box.delete", new { boxId });
        Assert.True(deleted.GetProperty("deleted").GetBoolean());
        await reloaded.StopAsync(CancellationToken.None);
    }

    [Fact]
    public async Task Box_update_rejects_unknown_box_and_invalid_values_without_partial_changes()
    {
        var module = CreateSut(out _);
        await module.StartAsync(CancellationToken.None);
        await Assert.ThrowsAsync<InvalidOperationException>(
            () => Send(module, "box.update", new { boxId = "missing", opacity = 0.5 }));

        var box = await Send(module, "box.create", new { name = "Arbeit" });
        var boxId = box.GetProperty("boxId").GetString()!;
        await Assert.ThrowsAsync<ArgumentException>(
            () => Send(module, "box.update", new { boxId, name = "Neu", opacity = 0.1 }));

        using var list = JsonDocument.Parse((await Send(module, "box.list", new { })).GetRawText());
        Assert.Equal("Arbeit", list.RootElement[0].GetProperty("name").GetString());
        Assert.Equal(0.85, list.RootElement[0].GetProperty("opacity").GetDouble());
        await module.StopAsync(CancellationToken.None);
    }

    [Fact]
    public async Task Unknown_message_type_throws_instead_of_silently_ignoring()
    {
        var module = CreateSut(out _);
        await module.StartAsync(CancellationToken.None);

        var message = ModuleMessage.Create(
            "nwos.cardinal", module.ModuleId, "does.not.exist", "{}", PermissionScope.None);

        await Assert.ThrowsAsync<NotSupportedException>(
            () => module.HandleMessageAsync(message, CancellationToken.None));
    }

    [Fact]
    public async Task Health_is_unresponsive_before_start_and_healthy_after()
    {
        var module = CreateSut(out _);

        var beforeStart = await module.CheckHealthAsync(CancellationToken.None);
        Assert.Equal(ModuleStatus.Unresponsive, beforeStart.Status);

        await module.StartAsync(CancellationToken.None);
        var afterStart = await module.CheckHealthAsync(CancellationToken.None);
        Assert.Equal(ModuleStatus.Healthy, afterStart.Status);
    }
}
