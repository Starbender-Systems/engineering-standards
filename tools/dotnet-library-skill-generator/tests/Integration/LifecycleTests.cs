using System.Diagnostics;
using Xunit;

namespace Fixture.Integration;

public class LifecycleTests
{
    [Fact]
    public async Task GenerateUpdateValidateAndPackageFromInstalledProfile()
    {
        var directory = new DirectoryInfo(AppContext.BaseDirectory);
        while (directory is not null && !File.Exists(Path.Combine(directory.FullName, "DotNetLibrarySkillGenerator.slnx")))
            directory = directory.Parent;
        Assert.NotNull(directory);
        string? selectedPython = Environment.GetEnvironmentVariable("GENERATOR_PYTHON");
        var info = new ProcessStartInfo(selectedPython ?? (OperatingSystem.IsWindows() ? "py" : "python3"))
        {
            UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true,
            WorkingDirectory = directory.FullName
        };
        if (selectedPython is null && OperatingSystem.IsWindows()) info.ArgumentList.Add("-3");
        info.ArgumentList.Add("tests/lifecycle.py");
        using var process = Process.Start(info)!;
        var stdout = process.StandardOutput.ReadToEndAsync();
        var stderr = process.StandardError.ReadToEndAsync();
        using var timeout = new CancellationTokenSource(TimeSpan.FromMinutes(20));
        try { await process.WaitForExitAsync(timeout.Token); }
        catch (OperationCanceledException) { process.Kill(entireProcessTree: true); throw; }
        Assert.True(process.ExitCode == 0, (await stdout) + (await stderr));
    }
}
