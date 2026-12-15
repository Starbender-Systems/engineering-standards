using Microsoft.CodeAnalysis;

namespace Fixture.Generators;

[Generator]
public sealed class Generator : IIncrementalGenerator
{
    public void Initialize(IncrementalGeneratorInitializationContext context) =>
        context.RegisterPostInitializationOutput(output => output.AddSource("Generated.g.cs",
            "namespace Example.Text { public static class Generated { public const int FormatVersion = 3; } }"));
}
