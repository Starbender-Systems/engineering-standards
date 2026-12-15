using System.Text.Json;
using LibraryContracts;
using Xunit;

namespace Fixture.Unit;

public class SurfaceTests
{
    public class Generic<T> where T : class
    {
        public T Echo(T value) => value;
        public T Echo(T value, bool select = true) => value;
        internal class Inaccessible { public int Hidden => 1; }
        protected virtual void Notify() { }
    }

    [Fact]
    public void ExternalContractsKeepCompilerIdsAndExcludeInaccessibleContainers()
    {
        var assembly = typeof(SurfaceTests).Assembly.Location;
        var paths = ((string)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")!).Split(Path.PathSeparator)
            .Where(p => !string.Equals(p, assembly, StringComparison.OrdinalIgnoreCase)).ToArray();
        var data = JsonSerializer.SerializeToElement(Surface.Read(new Request(assembly, null, paths, "1.0.0"), default),
            new JsonSerializerOptions(JsonSerializerDefaults.Web));
        var ids = data.EnumerateArray().Select(s => s.GetProperty("id").GetString()!).ToArray();
        Assert.Contains("M:Fixture.Unit.SurfaceTests.Generic`1.Echo(`0,System.Boolean)", ids);
        Assert.Contains("M:Fixture.Unit.SurfaceTests.Generic`1.Notify", ids);
        Assert.DoesNotContain(ids, s => s.Contains(".Inaccessible", StringComparison.Ordinal));
        Assert.Equal(ids.Order(StringComparer.Ordinal), ids);
    }
}
