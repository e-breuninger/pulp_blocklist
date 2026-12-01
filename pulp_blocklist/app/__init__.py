from pulpcore.plugin import PulpPluginAppConfig


class PulpBlocklistPluginAppConfig(PulpPluginAppConfig):
    """Entry point for the blocklist plugin."""

    name = "pulp_blocklist.app"
    label = "blocklist"
    version = "0.2.0.dev"
    python_package_name = "pulp-blocklist"
    # Content and registry paths are matched without a domain segment
    domain_compatible = False
