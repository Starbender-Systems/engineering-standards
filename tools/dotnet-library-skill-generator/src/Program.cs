using System.Text.Json;
using NuGet.Versioning;

namespace LibraryContracts;

public sealed record SourceFile(string Path, string? Evidence);
public sealed record Request(string Assembly, string? Xml, string[] References, string Version,
    SourceFile[]? Sources = null, string[]? Defines = null);

internal static class Program
{
    internal static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);

    private static int Main(string[] args)
    {
        using var cancellation = new CancellationTokenSource();
        Console.CancelKeyPress += (_, e) => { e.Cancel = true; cancellation.Cancel(); };
        try
        {
            if (args.Length != 1)
                throw new ArgumentException("Expected the path of an extraction request.");
            var request = JsonSerializer.Deserialize<Request>(File.ReadAllText(args[0]), Json)
                ?? throw new InvalidDataException("Empty extraction request.");
            if (!NuGetVersion.TryParse(request.Version, out _))
                throw new InvalidDataException($"Invalid evaluated NuGet package version '{request.Version}'.");
            var symbols = Surface.Read(request, cancellation.Token);
            JsonSerializer.Serialize(Console.OpenStandardOutput(), symbols, Json);
            return 0;
        }
        catch (OperationCanceledException) { return 130; }
        catch (Exception error)
        {
            Console.Error.WriteLine(error.Message);
            return 2;
        }
    }
}
