using Example.Text;
using Microsoft.Extensions.DependencyInjection;

namespace Example.Hosting;

public sealed class FormatterOptions { public bool Upper { get; set; } }

public static class Registration
{
    /// <summary>Register IFormatter with a singleton lifetime and configure formatter options.</summary>
    /// <param name="services">The application's service collection.</param>
    /// <param name="configure">An action that configures the formatter options.</param>
    /// <example><code>
    /// using Example.Hosting;
    /// using Microsoft.Extensions.DependencyInjection;
    ///
    /// internal static class Startup
    /// {
    ///     internal static void Configure(IServiceCollection services) =>
    ///         services.AddFormatter(options => options.Upper = true);
    /// }
    /// </code></example>
    public static IServiceCollection AddFormatter(this IServiceCollection services, Action<FormatterOptions> configure)
    {
        services.Configure(configure);
        return services.AddSingleton<IFormatter, Formatter>();
    }
}
