// CoreSec Linux — Glass splash screen (ksplashqml, Plasma 6)
// Smoky neutral liquid glass with the pearl CoreSec emblem, wordmark and tagline.
import QtQuick
import QtQuick.Window

Rectangle {
    id: root
    color: "#05070b"
    property int stage: 0

    function startIntro() {
        content.opacity = 1;
        progressAnim.restart();
    }
    onStageChanged: if (stage >= 5) content.opacity = 0;
    Component.onCompleted: startIntro()

    // ---------- background artwork ----------
    Image {
        anchors.fill: parent
        source: "images/coresec-splash-bg.png"
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        opacity: 0.55
        NumberAnimation on scale {
            from: 1.0; to: 1.07; duration: 16000; loops: Animation.Infinite
            running: true
            easing.type: Easing.InOutSine
        }
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#cc070a10" }
            GradientStop { position: 0.45; color: "#730c1017" }
            GradientStop { position: 1.0; color: "#e6070a10" }
        }
    }

    Item {
        id: content
        anchors.fill: parent
        opacity: 0
        Behavior on opacity { NumberAnimation { duration: 600; easing.type: Easing.InOutQuad } }

        // soft pearl atmosphere glow around the emblem
        Canvas {
            anchors.fill: parent
            opacity: 0.9
            onPaint: {
                var ctx = getContext("2d");
                ctx.reset();
                var cx = width * 0.5, cy = height * 0.42, r = height * 0.62;
                var g = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
                g.addColorStop(0.0, "rgba(226,235,245,0.34)");
                g.addColorStop(0.32, "rgba(200,212,226,0.15)");
                g.addColorStop(0.66, "rgba(170,184,200,0.05)");
                g.addColorStop(1.0, "rgba(7,10,15,0)");
                ctx.fillStyle = g;
                ctx.fillRect(0, 0, width, height);
            }
            onWidthChanged: requestPaint()
            onHeightChanged: requestPaint()
        }

        // rising pearl light particles
        Repeater {
            model: 26
            delegate: Rectangle {
                property real px: Math.random()
                property real py: 0.40 + Math.random() * 0.60
                property real sz: 2 + Math.random() * 5
                x: px * root.width
                y: root.height * py
                width: sz; height: sz; radius: sz / 2
                color: index % 3 === 0 ? "#f3f7fb" : (index % 3 === 1 ? "#e8eef5" : "#eef3f8")
                opacity: 0.35
                SequentialAnimation on y {
                    loops: Animation.Infinite
                    NumberAnimation { from: root.height * py; to: root.height * (py - 0.28); duration: 5200 + Math.random() * 6000; easing.type: Easing.InOutSine }
                    NumberAnimation { from: root.height * (py - 0.28); to: root.height * py; duration: 5200 + Math.random() * 6000; easing.type: Easing.InOutSine }
                }
                SequentialAnimation on opacity {
                    loops: Animation.Infinite
                    NumberAnimation { from: 0.10; to: 0.80; duration: 1600 + Math.random() * 1400; easing.type: Easing.InOutSine }
                    NumberAnimation { from: 0.80; to: 0.10; duration: 1600 + Math.random() * 1400; easing.type: Easing.InOutSine }
                }
            }
        }

        // frosted glass emblem card
        Item {
            id: logoWrap
            anchors.horizontalCenter: parent.horizontalCenter
            y: parent.height * 0.40 - height / 2
            width: Math.min(root.width, root.height) * 0.34
            height: width

            Rectangle {
                anchors.centerIn: parent
                width: parent.width * 0.82
                height: width
                radius: width / 2
                gradient: Gradient {
                    GradientStop { position: 0.0; color: "#66232931" }
                    GradientStop { position: 0.5; color: "#55161a21" }
                    GradientStop { position: 1.0; color: "#99090d13" }
                }
                border.width: 1.4
                border.color: "#59ffffff"
            }
            Image {
                anchors.centerIn: parent
                width: parent.width * 0.56
                height: width
                source: "images/coresec-emblem-color.png"
                fillMode: Image.PreserveAspectFit
                smooth: true
                SequentialAnimation on scale {
                    loops: Animation.Infinite
                    NumberAnimation { from: 0.98; to: 1.05; duration: 2200; easing.type: Easing.InOutSine }
                    NumberAnimation { from: 1.05; to: 0.98; duration: 2200; easing.type: Easing.InOutSine }
                }
            }
        }

        // wordmark
        Column {
            anchors.horizontalCenter: parent.horizontalCenter
            y: logoWrap.y + logoWrap.height + root.height * 0.015
            spacing: Math.max(4, root.height * 0.006)
            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: root.height * 0.012
                Text {
                    text: "CoreSec"
                    color: "#f8fafc"
                    font.family: "Space Grotesk"
                    font.pixelSize: Math.round(root.height * 0.075)
                    font.bold: true
                    font.letterSpacing: root.height * 0.004
                }
                Text {
                    anchors.baseline: parent.children[0].baseline
                    text: "Linux"
                    color: "#e3ebf3"
                    font.family: "Inter"
                    font.pixelSize: Math.round(root.height * 0.034)
                    font.weight: Font.Medium
                }
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Hack  •  Secure  •  Innovate"
                color: "#dfe8f1"
                font.family: "Inter"
                font.pixelSize: Math.round(root.height * 0.021)
                font.weight: Font.Medium
                font.letterSpacing: root.height * 0.004
            }
        }

        // glass progress bar
        Item {
            anchors.horizontalCenter: parent.horizontalCenter
            y: parent.height * 0.885
            width: Math.min(root.width * 0.34, 560)
            height: 14
            Rectangle {
                anchors.fill: parent
                radius: 7
                color: "#66131820"
                border.color: "#40ffffff"
                border.width: 1
            }
            Rectangle {
                id: progress
                anchors.left: parent.left
                anchors.leftMargin: 3
                anchors.verticalCenter: parent.verticalCenter
                height: parent.height - 6
                width: 0
                radius: 4
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0.0; color: "#e8eef5" }
                    GradientStop { position: 1.0; color: "#f3f7fb" }
                }
            }
            NumberAnimation {
                id: progressAnim
                target: progress
                property: "width"
                from: 0
                to: parent ? parent.width - 6 : 0
                duration: 9000
                easing.type: Easing.InOutCubic
                running: false
            }
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            y: parent.height * 0.885 + 28
            text: "Starting CoreSec Linux"
            color: "#b9c5d3"
            font.family: "Inter"
            font.pixelSize: Math.max(11, Math.round(root.height * 0.016))
            font.letterSpacing: 1.6
        }
    }
}
