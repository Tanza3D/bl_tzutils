class TzModule:
    id = ""
    label = ""
    description = ""

    # short lines shown under the toggle, where to find it and how to use it
    usage = ()
    default_enabled = True

    # a PropertyGroup class, stored in the addon preferences
    settings = None

    def register(self):
        pass

    def unregister(self):
        pass

    def has_settings_ui(self):
        return self.settings is not None

    def draw_settings(self, layout, settings):
        for name in self.settings.__annotations__:
            layout.prop(settings, name)
