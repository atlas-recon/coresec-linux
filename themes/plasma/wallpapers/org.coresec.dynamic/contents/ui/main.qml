// CoreSec Dynamic — living Plasma 6 wallpaper plugin.
// Layers GPU-friendly Qt Quick animations over the original CoreSec artwork:
//   • aurora glow + pulsing emblem rings
//   • floating CoreSec letters
//   • purple & neon-green particles
//   • letter-rain columns for the "rain" style
// Reads its settings from the KConfig group [Wallpaper][org.coresec.dynamic][General].
import QtQuick
import QtQuick.Window
import org.kde.plasma.plasmoid

WallpaperItem {
    id: root

    // ---------- configuration ----------
    readonly property string style: String(root.configuration.Style || "aurora")
    readonly property string baseImage: String(root.configuration.Image || "")
    readonly property real intensity: {
        var v = Number(root.configuration.Intensity);
        if (isNaN(v)) v = 1.0;
        return Math.max(0.0, Math.min(2.0, v));
    }
    function cfgBool(v, fallback) {
        if (v === undefined || v === null) return fallback;
        if (typeof v === "boolean") return v;
        var s = String(v).toLowerCase();
        if (s === "true" || s === "1" || s === "yes") return true;
        if (s === "false" || s === "0" || s === "no") return false;
        return fallback;
    }
    readonly property bool effectsOn: root.intensity > 0.01
    readonly property bool glowOn: cfgBool(root.configuration.Glow, true) && root.effectsOn
    readonly property bool particlesOn: cfgBool(root.configuration.Particles, true) && root.effectsOn
    readonly property bool lettersOn: cfgBool(root.configuration.Letters, true) && root.effectsOn
    readonly property bool rainOn: (cfgBool(root.configuration.Rain, false) || root.style === "rain") && root.effectsOn
    readonly property bool emblemOn: cfgBool(root.configuration.ShowLogo, true) && root.effectsOn

    // Position of the CoreSec emblem inside each original artwork (normalised).
    readonly property real ax: root.style === "pulse" ? 0.868
                             : (root.style === "rain" ? 0.500
                             : (root.baseImage.length > 0 ? 0.703 : 0.500))
    readonly property real ay: root.style === "pulse" ? 0.845
                             : (root.style === "rain" ? 0.470
                             : (root.baseImage.length > 0 ? 0.425 : 0.440))

    function resolveImage(s) {
        if (!s || s.length === 0) return "";
        if (s.indexOf("://") !== -1) return s;
        return "file://" + s;
    }
    function scaled(n) {
        return Math.max(1, Math.round(n * Math.max(0.25, Math.min(1.6, root.intensity))));
    }

    onStyleChanged: glowCanvas.requestPaint()
    onBaseImageChanged: glowCanvas.requestPaint()

    // Wallpaper loading handshake (delays ksplash until the artwork is ready).
    Component.onCompleted: {
        root.loading = true;
    }
    Timer {
        interval: 450; running: true; repeat: false
        onTriggered: root.loading = false
    }

    // ---------- 1. base artwork ----------
    Rectangle { anchors.fill: parent; color: "#050505" }

    Image {
        id: baseArt
        anchors.fill: parent
        visible: root.baseImage.length > 0 && status !== Image.Error
        source: root.resolveImage(root.baseImage)
        sourceSize.width: Math.min(3840, Math.ceil(root.width * 1.5))
        sourceSize.height: Math.min(2160, Math.ceil(root.height * 1.5))
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        smooth: true
        onStatusChanged: {
            if (status === Image.Ready || status === Image.Error) {
                root.loading = false;
            }
        }
        // Very slow breathing zoom keeps the still artwork alive.
        property real breath: 1.0
        scale: breath
        NumberAnimation on breath {
            from: 1.0; to: 1.035; duration: 26000; loops: Animation.Infinite
            running: root.effectsOn
            easing.type: Easing.InOutSine
        }
    }

    // Fallback when no base image is configured: CoreSec emblem on deep black.
    Item {
        anchors.fill: parent
        visible: root.baseImage.length === 0 || baseArt.status === Image.Error
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#0B0616" }
                GradientStop { position: 0.55; color: "#050505" }
                GradientStop { position: 1.0; color: "#04120A" }
            }
        }
        Image {
            anchors.centerIn: parent
            width: Math.min(root.width, root.height) * 0.34
            height: width
            source: "file:///usr/share/coresec/branding/coresec-emblem-color.png"
            fillMode: Image.PreserveAspectFit
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.top: parent.verticalCenter
            anchors.topMargin: Math.min(root.width, root.height) * 0.22
            text: "CORESEC"
            color: "#F5F3FF"
            font.family: "Space Grotesk"
            font.pixelSize: Math.round(Math.min(root.width, root.height) * 0.065)
            font.bold: true
            font.letterSpacing: 8
        }
    }

    // Readability vignette over the artwork.
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#66050505" }
            GradientStop { position: 0.22; color: "#00050505" }
            GradientStop { position: 0.78; color: "#00050505" }
            GradientStop { position: 1.0; color: "#88050505" }
        }
    }

    // ---------- 2. aurora glow ----------
    Canvas {
        id: glowCanvas
        anchors.fill: parent
        property real pulse: 0.78
        opacity: root.glowOn ? pulse : 0.0
        Behavior on opacity { NumberAnimation { duration: 700; easing.type: Easing.InOutQuad } }
        onPaint: {
            var ctx = getContext("2d");
            ctx.reset();
            var w = width, h = height;
            if (w <= 0 || h <= 0) return;
            var cx = w * root.ax;
            var cy = h * root.ay;
            var r = Math.max(w, h) * 0.44;
            var g = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
            if (root.style === "rain") {
                g.addColorStop(0.0, "rgba(57,255,20,0.16)");
                g.addColorStop(0.30, "rgba(139,92,246,0.22)");
                g.addColorStop(0.65, "rgba(57,255,20,0.06)");
                g.addColorStop(1.0, "rgba(5,5,5,0.0)");
            } else if (root.style === "pulse") {
                g.addColorStop(0.0, "rgba(57,255,20,0.22)");
                g.addColorStop(0.28, "rgba(139,92,246,0.30)");
                g.addColorStop(0.60, "rgba(185,167,255,0.10)");
                g.addColorStop(1.0, "rgba(5,5,5,0.0)");
            } else {
                g.addColorStop(0.0, "rgba(139,92,246,0.36)");
                g.addColorStop(0.32, "rgba(139,92,246,0.16)");
                g.addColorStop(0.68, "rgba(57,255,20,0.06)");
                g.addColorStop(1.0, "rgba(5,5,5,0.0)");
            }
            ctx.fillStyle = g;
            ctx.fillRect(0, 0, w, h);

            // a second soft green pocket opposite the emblem for colour balance
            var gx = w * (1.0 - root.ax);
            var gy = h * (1.0 - root.ay * 0.85);
            var r2 = Math.max(w, h) * 0.30;
            var g2 = ctx.createRadialGradient(gx, gy, 0, gx, gy, r2);
            g2.addColorStop(0.0, "rgba(57,255,20,0.10)");
            g2.addColorStop(1.0, "rgba(5,5,5,0.0)");
            ctx.fillStyle = g2;
            ctx.fillRect(0, 0, w, h);
        }
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        SequentialAnimation {
            running: root.glowOn
            loops: Animation.Infinite
            NumberAnimation { target: glowCanvas; property: "pulse"; from: 0.78; to: 1.0; duration: 3600; easing.type: Easing.InOutSine }
            NumberAnimation { target: glowCanvas; property: "pulse"; from: 1.0; to: 0.78; duration: 3600; easing.type: Easing.InOutSine }
        }
    }

    // Slowly drifting aurora ribbons (non-rain styles).
    Item {
        anchors.fill: parent
        visible: root.glowOn && root.style !== "rain"
        opacity: root.glowOn && root.style !== "rain" ? 1.0 : 0.0

        Rectangle {
            id: ribbonA
            width: root.width * 1.5
            height: root.height * 0.22
            radius: height / 2
            x: -root.width * 0.45
            y: root.height * 0.18
            rotation: -12
            opacity: 0.16
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: "#008B5CF6" }
                GradientStop { position: 0.45; color: "#558B5CF6" }
                GradientStop { position: 1.0; color: "#0039FF14" }
            }
            SequentialAnimation on x {
                loops: Animation.Infinite
                NumberAnimation { from: -root.width * 0.75; to: root.width * 0.10; duration: 22000; easing.type: Easing.InOutSine }
                NumberAnimation { from: root.width * 0.10; to: -root.width * 0.75; duration: 22000; easing.type: Easing.InOutSine }
            }
        }
        Rectangle {
            id: ribbonB
            width: root.width * 1.35
            height: root.height * 0.16
            radius: height / 2
            x: root.width * 0.10
            y: root.height * 0.72
            rotation: -9
            opacity: 0.12
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: "#0039FF14" }
                GradientStop { position: 0.5; color: "#4439FF14" }
                GradientStop { position: 1.0; color: "#008B5CF6" }
            }
            SequentialAnimation on x {
                loops: Animation.Infinite
                NumberAnimation { from: root.width * 0.18; to: -root.width * 0.45; duration: 27000; easing.type: Easing.InOutSine }
                NumberAnimation { from: -root.width * 0.45; to: root.width * 0.18; duration: 27000; easing.type: Easing.InOutSine }
            }
        }
    }

    // ---------- 3. pulsing emblem rings ----------
    Item {
        id: emblemPulse
        visible: root.emblemOn
        x: root.width * root.ax - width / 2
        y: root.height * root.ay - height / 2
        width: Math.min(root.width, root.height) * 0.34
        height: width

        Repeater {
            model: 3
            delegate: Rectangle {
                id: ring
                anchors.centerIn: parent
                width: parent.width * 0.58
                height: width
                radius: width / 2
                color: "transparent"
                border.width: Math.max(1, ring.width * 0.012)
                border.color: index % 2 === 0 ? "#8B5CF6" : "#39FF14"
                opacity: 0.0
                SequentialAnimation {
                    running: true
                    loops: Animation.Infinite
                    PauseAnimation { duration: index * 1300 }
                    ParallelAnimation {
                        NumberAnimation { target: ring; property: "scale"; from: 0.45; to: 1.55; duration: 3900; easing.type: Easing.OutCubic }
                        NumberAnimation { target: ring; property: "opacity"; from: 0.55; to: 0.0; duration: 3900; easing.type: Easing.OutCubic }
                    }
                }
            }
        }
    }

    // ---------- 4. floating letters ----------
    Item {
        anchors.fill: parent
        visible: root.lettersOn && !root.rainOn
        Repeater {
            model: root.lettersOn && !root.rainOn ? root.scaled(18) : 0
            delegate: Text {
                id: fl
                property real fx: Math.random()
                property real fy: Math.random()
                property real dur: 9000 + Math.random() * 9000
                property real rise: root.height * (0.06 + Math.random() * 0.10)
                property string letters: "CORESECOS10{}[]/#%<>*"
                text: letters.charAt(Math.floor(Math.random() * letters.length))
                x: fx * root.width
                y: root.height * (0.30 + fy * 0.62)
                color: index % 4 === 0 ? "#39FF14" : (index % 4 === 1 ? "#8B5CF6" : "#C4B5FD")
                opacity: 0.10 + Math.random() * 0.28
                font.family: "JetBrains Mono"
                font.pixelSize: 12 + Math.floor(Math.random() * 22)
                font.bold: index % 5 === 0
                SequentialAnimation on y {
                    running: true
                    loops: Animation.Infinite
                    NumberAnimation { from: root.height * (0.30 + fl.fy * 0.62); to: root.height * (0.30 + fl.fy * 0.62) - fl.rise; duration: fl.dur; easing.type: Easing.InOutSine }
                    NumberAnimation { from: root.height * (0.30 + fl.fy * 0.62) - fl.rise; to: root.height * (0.30 + fl.fy * 0.62); duration: fl.dur; easing.type: Easing.InOutSine }
                }
                SequentialAnimation on opacity {
                    running: true
                    loops: Animation.Infinite
                    NumberAnimation { from: 0.06; to: 0.42; duration: 2400 + Math.random() * 2200; easing.type: Easing.InOutSine }
                    NumberAnimation { from: 0.42; to: 0.06; duration: 2400 + Math.random() * 2200; easing.type: Easing.InOutSine }
                }
            }
        }
    }

    // ---------- 5. letter rain ----------
    Item {
        anchors.fill: parent
        visible: root.rainOn
        Repeater {
            model: root.rainOn ? Math.max(10, root.scaled(20)) : 0
            delegate: Item {
                id: col
                property real cx: (index + 0.5) / Math.max(10, root.scaled(20))
                property real spd: 5200 + (index % 5) * 1500
                property int fs: 14 + (index % 3) * 4
                property real jitter: ((index * 37) % 10) / 10.0
                x: cx * root.width - 22
                y: 0
                width: 44
                height: root.height
                clip: true
                Text {
                    id: colText
                    property string glyphs: "CORESEC01#%&{}[]/<>"
                    property string body: {
                        var s = "";
                        var n = 14 + ((index * 7) % 9);
                        for (var i = 0; i < n; i++) {
                            s += col.glyphs.charAt((index * 3 + i * 5) % col.glyphs.length);
                            if (i < n - 1) s += "\n";
                        }
                        return s;
                    }
                    x: 0
                    y: -height
                    text: body
                    textFormat: Text.PlainText
                    font.family: "JetBrains Mono"
                    font.pixelSize: col.fs
                    lineHeight: 1.05
                    color: index % 3 === 0 ? "#B9A7FF" : (index % 3 === 1 ? "#8B5CF6" : "#7C6BD6")
                    opacity: 0.42
                    SequentialAnimation on y {
                        running: true
                        loops: Animation.Infinite
                        NumberAnimation {
                            from: -colText.height - 20
                            to: root.height + 20
                            duration: col.spd
                            easing.type: Easing.Linear
                        }
                    }
                }
                // bright neon-green "head" of each rain column
                Rectangle {
                    width: 18
                    height: 4
                    radius: 2
                    color: "#39FF14"
                    opacity: 0.55
                    x: 4
                    y: root.height * col.jitter
                }
            }
        }
    }

    // ---------- 6. purple & green particles ----------
    Item {
        anchors.fill: parent
        visible: root.particlesOn
        Repeater {
            model: root.particlesOn ? root.scaled(30) : 0
            delegate: Item {
                id: dot
                property int didx: index
                property real bx: Math.random()
                property real by: Math.random()
                property real sz: 2 + Math.random() * 7
                property real dx: (Math.random() - 0.5) * 70
                property real dy: 18 + Math.random() * 54
                property int dur: 3200 + Math.random() * 5200
                x: bx * root.width
                y: (0.12 + by * 0.86) * root.height
                width: sz
                height: sz
                Rectangle {
                    anchors.fill: parent
                    radius: width / 2
                    color: dot.didx % 3 === 0 ? "#39FF14" : (dot.didx % 3 === 1 ? "#8B5CF6" : "#E9D5FF")
                    opacity: 0.8
                }
                SequentialAnimation on x {
                    running: true
                    loops: Animation.Infinite
                    NumberAnimation { from: dot.bx * root.width; to: dot.bx * root.width + dot.dx; duration: dot.dur; easing.type: Easing.InOutSine }
                    NumberAnimation { from: dot.bx * root.width + dot.dx; to: dot.bx * root.width; duration: dot.dur; easing.type: Easing.InOutSine }
                }
                SequentialAnimation on y {
                    running: true
                    loops: Animation.Infinite
                    NumberAnimation { from: (0.12 + dot.by * 0.86) * root.height; to: (0.12 + dot.by * 0.86) * root.height - dot.dy; duration: dot.dur * 0.8; easing.type: Easing.InOutSine }
                    NumberAnimation { from: (0.12 + dot.by * 0.86) * root.height - dot.dy; to: (0.12 + dot.by * 0.86) * root.height; duration: dot.dur * 0.8; easing.type: Easing.InOutSine }
                }
                SequentialAnimation on opacity {
                    running: true
                    loops: Animation.Infinite
                    NumberAnimation { from: 0.18; to: 0.78; duration: 1600 + Math.random() * 1800; easing.type: Easing.InOutSine }
                    NumberAnimation { from: 0.78; to: 0.18; duration: 1600 + Math.random() * 1800; easing.type: Easing.InOutSine }
                }
            }
        }
    }
}
