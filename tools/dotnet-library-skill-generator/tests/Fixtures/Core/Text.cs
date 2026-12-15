namespace Example.Text;

/// <summary>Normalizes a label before storage.</summary>
public interface IFormatter
{
    /// <summary>Trim whitespace from a label.</summary>
    /// <param name="input">The original label.</param>
    /// <returns>The trimmed label.</returns>
    string Format(string input);
}

public class Formatter : IFormatter
{
    /// <inheritdoc/>
    public string Format(string input) => input.Trim();
    public string Format(string input, bool upper) => upper ? input.ToUpperInvariant() : Format(input);
    public T Echo<T>(T input) where T : class => input;
    public static Task<string?> ReadAsync(string? input, CancellationToken cancellationToken = default)
    {
        cancellationToken.ThrowIfCancellationRequested();
        return Task.FromResult(input);
    }
    [Obsolete("Use Format.")]
    public string Old(string input) => Format(input);
    protected virtual void OnFormatted() { }
    internal void Hidden() { }
    public class Nested<T> where T : new() { public T Create() => new(); }
#if NET10_0
    public string Modern(string input) => input;
#endif
}

internal class HiddenContainer { public class HiddenNested { public int Value => 0; } }
public enum TextStyle { Plain = 1, Upper = 2 }
#if NET10_0
public sealed record Label(string Value);
#endif
