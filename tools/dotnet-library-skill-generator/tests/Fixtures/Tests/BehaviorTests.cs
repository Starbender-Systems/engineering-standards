using Example.Hosting;
using Example.Text;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Options;
using Xunit;

namespace Fixture.Behavior;

public class BehaviorTests
{
    [Fact]
    public void FormatTrimsWhitespace() => Assert.Equal("label", new Formatter().Format(" label "));

    [Fact]
    public void HostResolvesRegisteredFormatterAndConfiguredOptions()
    {
        var services = new ServiceCollection();
        services.AddFormatter(options => options.Upper = true);
        using var provider = services.BuildServiceProvider();
        Assert.Same(provider.GetRequiredService<IFormatter>(), provider.GetRequiredService<IFormatter>());
        Assert.True(provider.GetRequiredService<IOptions<FormatterOptions>>().Value.Upper);
    }
}
