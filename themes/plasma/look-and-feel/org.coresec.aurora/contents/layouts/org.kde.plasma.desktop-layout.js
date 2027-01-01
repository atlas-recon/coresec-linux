// CoreSec Linux — default desktop layout for the CoreSec Glass global theme.
// Builds the floating top bar and bottom dock, and sets the CoreSec Landscape
// wallpaper (the CoreSec Landscape wallpaper)
// on every virtual desktop.

loadTemplate("org.coresec.aurora.desktop");

var desktopsArray = desktopsForActivity(currentActivity());
for (var j = 0; j < desktopsArray.length; j++) {
    var d = desktopsArray[j];
    d.wallpaperPlugin = 'org.kde.image';
    d.currentConfigGroup = ['Wallpaper', 'org.kde.image', 'General'];
    d.writeConfig('Image', '/usr/share/wallpapers/CoreSec/coresec-landscape.jpg');
    d.reloadConfig();
}
