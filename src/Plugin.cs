using MediaBrowser.Common.Configuration;
using MediaBrowser.Common.Plugins;
using MediaBrowser.Controller;
using MediaBrowser.Controller.Drawing;
using MediaBrowser.Controller.Library;
using MediaBrowser.Controller.Plugins;
using MediaBrowser.Controller.Trickplay;
using MediaBrowser.Controller.Configuration;
using Microsoft.Extensions.Caching.Memory;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;

namespace Jellyfin.Plugin.StrmTrickplay;

public sealed class Plugin : BasePlugin
{
    public Plugin(IApplicationPaths paths)
    {
        var assembly = typeof(Plugin).Assembly;
        SetAttributes(assembly.Location, Path.Combine(paths.PluginsPath, assembly.GetName().Name!), assembly.GetName().Version);
    }

    public override Guid Id => new("176b5893-e769-4c39-9654-e65ddae63c57");
    public override string Name => "STRM Trickplay";
    public override string Description => "Show timeline previews from Jellyfin trickplay folders beside STRM files.";
}

public sealed class ServiceRegistrator : IPluginServiceRegistrator
{
    public void RegisterServices(IServiceCollection services, IServerApplicationHost applicationHost)
    {
        var native = services.Last(d => !d.IsKeyedService && d.ServiceType == typeof(ITrickplayManager));
        services.Remove(native);
        services.Add(ServiceDescriptor.Describe(typeof(ITrickplayManager), provider =>
        {
            var inner = native.ImplementationInstance ?? native.ImplementationFactory?.Invoke(provider)
                ?? ActivatorUtilities.CreateInstance(provider, native.ImplementationType!);
            var reader = new SidecarReader(provider.GetRequiredService<IImageEncoder>(),
                provider.GetRequiredService<IServerConfigurationManager>(), provider.GetRequiredService<IMemoryCache>(),
                provider.GetRequiredService<ILogger<SidecarReader>>());
            // Library services can themselves depend on the trickplay manager during host startup.
            return new SidecarManager((ITrickplayManager)inner, reader,
                id => provider.GetRequiredService<ILibraryManager>().GetItemById(id));
        }, native.Lifetime));
    }
}
