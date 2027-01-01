// CoreSec Linux — liquid-glass desktop layout.
//   Top bar   : compact, clickable glass clock capsule
//   Bottom    : floating dock with the compact round CoreSec identity pill + pinned apps + running tasks
//   (the former right-side widget column was removed by request to keep the wallpaper clean)

// ---------------------------------------------------------------- top bar
var topPanel = new Panel;
topPanel.location = "top";
topPanel.height = 34;
topPanel.floating = true;
topPanel.hiding = "none";
topPanel.opacity = "translucent";
topPanel.lengthMode = "fit";
try { topPanel.alignment = "center"; } catch (e) {}

topPanel.addWidget("org.coresec.clock");

// ---------------------------------------------------------------- bottom dock
var dock = new Panel;
dock.location = "bottom";
dock.height = 48;
dock.floating = true;
dock.hiding = "none";
dock.opacity = "translucent";
dock.lengthMode = "fit";
try { dock.alignment = "center"; } catch (e) {}

dock.addWidget("org.coresec.identity");

// Pinned CoreSec applications + running window buttons (drag to reorder, drag out to unpin).
var tasks = dock.addWidget("org.kde.plasma.icontasks");
try {
    tasks.currentConfigGroup = ["General"];
    tasks.writeConfig("launchers", [
        "applications:coresec-launcher.desktop",
        "applications:coresec-tool-firefox.desktop",
        "applications:coresec-chrome-install.desktop",
        "applications:coresec-terminal.desktop",
        "applications:coresec-files.desktop",
        "applications:coresec-settings.desktop",
        "applications:coresec-customize.desktop",
        "applications:coresec-tool-zap.desktop",
        "applications:coresec-tool-wireshark.desktop",
        "applications:coresec-tool-nmap.desktop",
        "applications:coresec-tool-metasploit.desktop",
        "applications:coresec-tool-code.desktop",
        "applications:coresec-tool-obsidian.desktop",
        "applications:coresec-tool-gimp.desktop"
    ]);
    tasks.writeConfig("showOnlyMinimized", "false");
    tasks.writeConfig("hideAllTasks", "false");
    tasks.writeConfig("iconSpacing", "0");
    tasks.writeConfig("fill", "false");
    tasks.reloadConfig();
} catch (e) {}
