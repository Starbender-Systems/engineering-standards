using Example.Hosting;
using Microsoft.Extensions.DependencyInjection;

var services = new ServiceCollection();
services.AddFormatter(options => options.Upper = true);
using var provider = services.BuildServiceProvider();
Console.WriteLine(provider.GetRequiredService<Example.Text.IFormatter>().Format(" label "));

// consumer-example {"package":"Fixture.Text","symbol":"M:Example.Text.IFormatter.Format(System.String)","frameworks":["net10.0","netstandard2.1"]}
internal static class LabelExample
{
    internal static string PrepareForDisplay(Example.Text.IFormatter formatter, string label) =>
        formatter.Format(label);
}
// end-consumer-example
