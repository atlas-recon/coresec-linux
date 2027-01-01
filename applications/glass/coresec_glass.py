#!/usr/bin/env python3
"""CoreSec Glass: liquid glass desktop shell (wallpaper, island, banners, dock).

Run:  python coresec_glass.py --windowed     Quit: Ctrl+Q
Needs PySide6 (Qt 6) and the Qt shader compiler `qsb` for refraction.
"""
import hashlib, shutil, subprocess, sys, tempfile
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QUrl, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

SHADER = r"""#version 440
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix; float qt_Opacity;
    float w; float h; float radius; float lx; float ly;
};
layout(binding = 1) uniform sampler2D source;

float sdf(vec2 p) {
    vec2 q = abs(p) - vec2(w, h) * 0.5 + radius;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - radius;
}
void main() {
    vec2 size = vec2(w, h);
    vec2 p = qt_TexCoord0 * size - size * 0.5;
    float d = sdf(p);
    float alpha = 1.0 - smoothstep(-1.0, 0.5, d);
    vec2 n = normalize(vec2(sdf(p + vec2(1, 0)) - sdf(p - vec2(1, 0)),
                            sdf(p + vec2(0, 1)) - sdf(p - vec2(0, 1))) + 1e-5);
    float edge = pow(1.0 - clamp(-d / 30.0, 0.0, 1.0), 2.2);
    vec2 bend = -n * edge * 46.0;                       // lens refraction
    vec3 col = vec3(0.0);
    for (int i = 0; i < 32; i++) {                      // soft frost (golden spiral)
        float a = float(i) * 2.39996;
        float r = sqrt((float(i) + 0.5) / 32.0) * mix(7.0, 2.0, edge);
        vec2 o = p + size * 0.5 + vec2(cos(a), sin(a)) * r;
        col.r += texture(source, (o + bend * 1.18) / size).r;  // colour dispersion
        col.g += texture(source, (o + bend) / size).g;
        col.b += texture(source, (o + bend * 0.82) / size).b;
    }
    col /= 32.0;
    float lum = dot(col, vec3(0.299, 0.587, 0.114));
    col = mix(vec3(lum), col, 1.6) * 1.06 + 0.055;      // vibrancy + lift
    vec2 light = normalize(vec2(lx, ly) - size * 0.5 + 1e-3);
    float rim = smoothstep(-2.6, -0.4, d);
    col += rim * (0.18 + 0.75 * pow(abs(dot(n, light)), 3.0));
    col += edge * 0.07;
    col += 0.13 * exp(-distance(qt_TexCoord0 * size, vec2(lx, ly)) / 110.0);
    fragColor = vec4(col * alpha, alpha) * qt_Opacity;
}
"""

QML = r"""
import QtQuick
import QtQuick.Window
import QtQuick.Shapes

    Window {
        id: win
        width: 1280; height: 760; visible: true; title: "CoreSec Glass"; color: "#050914"
        property bool fullScreen: !startWindowed
        visibility: fullScreen ? Window.FullScreen : Window.Windowed
        property real mx: width / 2
        property real my: 0
        property var now: new Date()
        Timer { interval: 1000; running: true; repeat: true; onTriggered: win.now = new Date() }
        Shortcut { sequence: "Ctrl+Q"; onActivated: Qt.quit() }
        Shortcut { sequence: "F11"; onActivated: fullScreen = !fullScreen }
        Shortcut { sequence: "Escape"; onActivated: island.open = false }

    component Glass: Item {
        id: g
        property real sx: x          // position on screen, used to sample the wallpaper
        property real sy: y
        property real radius: 30
        ShaderEffectSource {
            id: cut; sourceItem: wall; visible: false; live: true
            sourceRect: Qt.rect(g.sx, g.sy, g.width, g.height)
        }
        ShaderEffect {
            anchors.fill: parent; visible: shaderUrl != ""; blending: true
            property var source: cut
            property real w: g.width
            property real h: g.height
            property real radius: g.radius
            property real lx: win.mx - g.sx
            property real ly: win.my - g.sy
            fragmentShader: shaderUrl
        }
        Rectangle {
            anchors.fill: parent; visible: shaderUrl == ""; radius: g.radius
            color: "#26ffffff"; border.color: "#72ffffff"
        }
        Rectangle {
            anchors.fill: parent; color: "transparent"; radius: g.radius
            border.color: "#58ffffff"; border.width: 1
        }
    }

    component Blob: Shape {
        id: b
        property color tint
        property real dx: 200
        property int period: 14000
        property real bx: 0
        property real shift
        width: 900; height: 900; x: bx + shift
        SequentialAnimation on shift {
            loops: Animation.Infinite
            NumberAnimation { to: b.dx; duration: b.period; easing.type: Easing.InOutSine }
            NumberAnimation { to: 0; duration: b.period; easing.type: Easing.InOutSine }
        }
        ShapePath {
            strokeWidth: -1
            fillGradient: RadialGradient {
                centerX: 450; centerY: 450; centerRadius: 450; focalX: centerX; focalY: centerY
                GradientStop { position: 0; color: b.tint }
                GradientStop { position: 0.55; color: Qt.alpha(b.tint, 0.6) }
                GradientStop { position: 1; color: "transparent" }
            }
            PathRectangle { width: 900; height: 900 }
        }
    }

    Item {
        id: wall
        anchors.fill: parent
        Rectangle { anchors.fill: parent; color: "#050914" }
        Blob { tint: "#1657ff"; bx: -300; y: -350; dx: 260 }
        Blob { tint: "#00c8ff"; bx: win.width - 520; y: 80; dx: -300; period: 17000 }
        Blob { tint: "#6a2cff"; bx: win.width * 0.2; y: win.height - 420; dx: 320; period: 21000 }
        Text {
            anchors.centerIn: parent; text: "CoreSec"; color: "#55ffffff"
            font.pixelSize: win.width / 6; font.weight: Font.Black
        }
    }

    HoverHandler { onPointChanged: { win.mx = point.position.x; win.my = point.position.y } }
    TapHandler { onTapped: island.open = false }

    Text { id: brandButton; x: 24; y: 16; color: "white"; font.pixelSize: 14; font.bold: true; text: "CoreSec Linux" }
    MouseArea { anchors.fill: brandButton; onClicked: island.open = !island.open }
    Text {
        anchors.right: parent.right; anchors.rightMargin: 24; y: 16
        color: "white"; font.pixelSize: 14; font.bold: true
        text: Qt.formatDateTime(win.now, "ddd d MMM  HH:mm")
    }

    // ---------- Banners ----------
    ListModel { id: notes }
    function notify(title, body) {
        notes.insert(0, { title: title, body: body })
        if (notes.count > 3) notes.remove(3)
    }
    ListView {
        id: list
        width: 360; height: 260; x: (win.width - width) / 2; y: 58
        spacing: 10; interactive: false; model: notes
        add: Transition {
            NumberAnimation { property: "y"; from: -80; duration: 520; easing.type: Easing.OutBack }
            NumberAnimation { property: "scale"; from: 0.6; to: 1; duration: 520; easing.type: Easing.OutBack }
        }
        displaced: Transition { NumberAnimation { properties: "y"; duration: 300; easing.type: Easing.OutCubic } }
        delegate: Glass {
            id: note
            required property int index
            required property string title
            required property string body
            width: 360; height: 72; radius: 28
            sx: list.x + x; sy: list.y + y
            Column {
                anchors.verticalCenter: parent.verticalCenter; x: 22; spacing: 3
                Text { text: note.title; color: "white"; font.pixelSize: 15; font.bold: true }
                Text { text: note.body; color: "#e0ffffff"; font.pixelSize: 13 }
            }
            DragHandler {
                yAxis.enabled: false
                onActiveChanged: if (!active) {
                    if (Math.abs(note.x) > 90) notes.remove(note.index); else back.start()
                }
            }
            NumberAnimation { id: back; target: note; property: "x"; to: 0; duration: 350; easing.type: Easing.OutBack }
            Timer { interval: 5000; running: true; onTriggered: notes.remove(note.index) }
        }
    }

    // ---------- Dynamic island (small by default) ----------
    Glass {
        id: island
        property bool open: false
        property int secs: 0
        z: 10; y: 10; x: (win.width - width) / 2; clip: true
        sx: x; sy: y
        width: open ? 360 : (secs > 0 ? 190 : 108)
        height: open ? 172 : 34
        radius: open ? 34 : 17
        scale: press.pressed ? 0.96 : press.containsMouse ? 1.035 : 1
        Behavior on width { SpringAnimation { spring: 4; damping: 0.3; epsilon: 0.25 } }
        Behavior on height { SpringAnimation { spring: 4; damping: 0.3; epsilon: 0.25 } }
        Behavior on radius { NumberAnimation { duration: 250 } }
        Behavior on scale { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
        function clock() { return Math.floor(secs / 60) + ":" + String(secs % 60).padStart(2, "0") }
        Timer {
            interval: 1000; repeat: true; running: island.secs > 0
            onTriggered: if (--island.secs === 0) win.notify("Timer", "Time is up")
        }
        MouseArea {
            id: press; anchors.fill: parent; hoverEnabled: true
            onClicked: island.open = !island.open
        }
        Row {
            visible: island.open
            anchors.top: parent.top; anchors.topMargin: 12
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: 10
            Text { text: "CORESEC LINUX"; color: "white"; font.pixelSize: 11; font.bold: true; anchors.verticalCenter: parent.verticalCenter }
            Rectangle {
                width: 30; height: 28; radius: 14; color: minimizeArea.containsMouse ? "#60ffffff" : "#24ffffff"
                Text { anchors.centerIn: parent; text: "−"; color: "white"; font.pixelSize: 19 }
                MouseArea { id: minimizeArea; anchors.fill: parent; hoverEnabled: true; onClicked: win.visibility = Window.Minimized }
            }
            Rectangle {
                width: 30; height: 28; radius: 14; color: exitArea.containsMouse ? "#88ff6677" : "#24ffffff"
                Text { anchors.centerIn: parent; text: "×"; color: "white"; font.pixelSize: 17 }
                MouseArea { id: exitArea; anchors.fill: parent; hoverEnabled: true; onClicked: Qt.quit() }
            }
        }

        Item {
            anchors.fill: parent; visible: !island.open && island.secs > 0
            Rectangle { x: 14; y: 11; width: 8; height: 8; radius: 4; color: "#3d8bff" }
            Text { anchors.right: parent.right; anchors.rightMargin: 14; y: 6
                   text: island.clock(); color: "#3d8bff"; font.pixelSize: 13; font.bold: true }
        }
        Column {
            anchors.horizontalCenter: parent.horizontalCenter; y: island.open ? 54 : 0
            spacing: 8; opacity: island.open ? 1 : 0; visible: opacity > 0
            Behavior on opacity { NumberAnimation { duration: 180 } }
            Text { anchors.horizontalCenter: parent.horizontalCenter; color: "white"; font.pixelSize: 30; font.bold: true
                   text: island.secs > 0 ? island.clock() : Qt.formatTime(win.now, "HH:mm:ss") }
            Text { anchors.horizontalCenter: parent.horizontalCenter; color: "#99ffffff"; font.pixelSize: 12
                   text: Qt.formatDate(win.now, "dddd, d MMMM") + (shell.battery() ? "   Battery " + shell.battery() + "%" : "") }
            Rectangle {
                anchors.horizontalCenter: parent.horizontalCenter; width: 150; height: 32; radius: 16; color: "#2affffff"
                Text { anchors.centerIn: parent; color: "white"; font.pixelSize: 13; font.bold: true
                       text: island.secs > 0 ? "Cancel timer" : "Start 5 min timer" }
                MouseArea { anchors.fill: parent; onClicked: island.secs = island.secs > 0 ? 0 : 300 }
            }
        }
    }

    // ---------- Dock ----------
    Glass {
        id: dock
        width: row.width + 24; height: 88; radius: 36
        x: (win.width - width) / 2; y: win.height - height - 18
        Row {
            id: row
            anchors.centerIn: parent; spacing: 8
            Repeater {
                model: liveMode
                    ? [ ["terminal", "Terminal", ">_"], ["files", "Files", "▤"], ["browser", "Browser", "◎"],
                        ["settings", "Settings", "⚙"], ["alert", "Alerts", "✦"], ["install", "Install", "⬇"] ]
                    : [ ["terminal", "Terminal", ">_"], ["files", "Files", "▤"], ["browser", "Browser", "◎"],
                        ["settings", "Settings", "⚙"], ["alert", "Alerts", "✦"] ]
                Rectangle {
                    required property var modelData
                    width: 70; height: 68; radius: 24
                    color: area.containsMouse ? "#38ffffff" : "transparent"
                    scale: area.pressed ? 0.88 : area.containsMouse ? 1.16 : 1
                    Behavior on scale { NumberAnimation { duration: 280; easing.type: Easing.OutBack } }
                    Column {
                        anchors.centerIn: parent; spacing: 4
                        Text { anchors.horizontalCenter: parent.horizontalCenter; text: modelData[2]; color: "white"; font.pixelSize: 24; font.bold: true }
                        Text { anchors.horizontalCenter: parent.horizontalCenter; text: modelData[1]; color: "white"; font.pixelSize: 11 }
                    }
                    MouseArea {
                        id: area; anchors.fill: parent; hoverEnabled: true
                        onClicked: {
                            if (modelData[0] === "alert") win.notify("CoreSec", "Liquid glass is live")
                            else if (modelData[0] === "install") shell.launchInstaller()
                            else if (!shell.launch(modelData[0])) win.notify(modelData[1], "No supported app found")
                        }
                    }
                }
            }
        }
    }
    Component.onCompleted: notify("Welcome", "Tap the island. Swipe me away.")
}
"""

APPS = {
    "terminal": ["alacritty", "kitty", "konsole", "gnome-terminal", "xfce4-terminal", "xterm"],
    "files": ["dolphin", "nautilus", "thunar", "pcmanfm"],
    "browser": ["firefox", "chromium", "brave", "google-chrome"],
    "settings": ["systemsettings", "gnome-control-center", "xfce4-settings-manager"],
}


class Shell(QObject):
    @Slot(str, result=bool)
    def launch(self, kind):
        for name in APPS.get(kind, []):          # fixed allow-list, no shell strings
            path = shutil.which(name)
            if path:
                return bool(QProcess.startDetached(path, [])[0])
        return False

    @Slot(result=bool)
    def launchInstaller(self):
        for name in ("coresec-installer", "coresec-install-core"):
            path = shutil.which(name)
            if path:
                return bool(QProcess.startDetached(path, [])[0])
        return False

    @Slot(result=str)
    def battery(self):
        for f in Path("/sys/class/power_supply").glob("BAT*/capacity"):
            try:
                return f.read_text().strip()
            except OSError:
                pass
        return ""


def build_shader(workdir):
    """Compile the GLSL to .qsb. Returns a file URL, or '' to use the fallback."""
    candidates = [shutil.which("pyside6-qsb"), shutil.which("qsb"), "/usr/lib/qt6/bin/qsb"]
    qsb = next((c for c in candidates if c and Path(c).exists()), None)
    if not qsb:
        print("qsb not found: using flat glass (install qt6-shadertools)", file=sys.stderr)
        return ""
    src = workdir / "glass.frag"
    out = workdir / f"glass-{hashlib.sha1(SHADER.encode()).hexdigest()[:8]}.qsb"
    src.write_text(SHADER)
    cmd = [qsb, "--glsl", "100 es,120,150", "--hlsl", "50", "--msl", "12", "-o", str(out), str(src)]
    if subprocess.run(cmd).returncode:
        return ""
    return QUrl.fromLocalFile(str(out)).toString()


def main():
    app = QGuiApplication(sys.argv)
    with tempfile.TemporaryDirectory() as tmp:
        engine = QQmlApplicationEngine()
        shell = Shell()
        ctx = engine.rootContext()
        ctx.setContextProperty("shell", shell)
        ctx.setContextProperty("shaderUrl", build_shader(Path(tmp)))
        ctx.setContextProperty("startWindowed", "--windowed" in sys.argv)
        ctx.setContextProperty("liveMode", Path("/etc/coresec/live").exists())
        engine.loadData(QML.encode())
        if not engine.rootObjects():
            return 1
        return app.exec()


if __name__ == "__main__":
    sys.exit(main())
