// CoreSec Linux — right-side glass widget column.
// Large clock · Weather · CPU / RAM / Disk · live performance graph · media player.
// All values come from live system sources (system clock, coresec-sysinfo,
// coresec-weather, playerctl); nothing here is hardcoded.
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.plasma5support as P5Support
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root

    preferredRepresentation: fullRepresentation

    // ---------------- clock ----------------
    property string timeText: "00:00"
    property string secondsText: ""
    property string dateText: ""
    property string dayText: ""

    // ---------------- system ----------------
    property real cpu: 0
    property real memPct: 0
    property real diskPct: 0
    property string memText: "—"
    property string diskText: "—"
    property string loadText: ""
    property string uptimeText: ""
    property var history: []

    // ---------------- weather ----------------
    property bool weatherOk: false
    property string wTemp: ""
    property string wFeels: ""
    property string wDesc: ""
    property string wHumidity: ""
    property string wWind: ""
    property string wArea: ""
    property string wGlyph: "☁"

    // ---------------- media ----------------
    property string mStatus: ""
    property string mArtist: ""
    property string mTitle: ""
    property string mAlbum: ""
    property bool mHasPlayer: false

    readonly property string cmdSys: "coresec-sysinfo"
    readonly property string cmdWeather: "coresec-weather"
    readonly property string cmdMedia: "playerctl metadata --format '{{status}}|{{artist}}|{{title}}|{{album}}'"

    function poll(source) {
        exe.disconnectSource(source);
        exe.connectSource(source);
    }

    function tick() {
        var d = new Date();
        var days = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
        var months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
        var hh = d.getHours();
        var mm = d.getMinutes();
        var ss = d.getSeconds();
        root.timeText = (hh < 10 ? "0" : "") + hh + ":" + (mm < 10 ? "0" : "") + mm;
        root.secondsText = (ss < 10 ? "0" : "") + ss;
        root.dayText = days[d.getDay()];
        root.dateText = d.getDate() + " " + months[d.getMonth()] + " " + d.getFullYear();
    }

    function weatherGlyph(desc) {
        var s = (desc || "").toLowerCase();
        if (s.indexOf("thunder") >= 0 || s.indexOf("storm") >= 0) return "⛈";
        if (s.indexOf("snow") >= 0 || s.indexOf("sleet") >= 0 || s.indexOf("blizzard") >= 0) return "❄";
        if (s.indexOf("rain") >= 0 || s.indexOf("drizzle") >= 0 || s.indexOf("shower") >= 0) return "🌧";
        if (s.indexOf("fog") >= 0 || s.indexOf("mist") >= 0 || s.indexOf("haze") >= 0) return "🌫";
        if (s.indexOf("overcast") >= 0 || s.indexOf("cloud") >= 0) return "☁";
        if (s.indexOf("partly") >= 0) return "⛅";
        return "☀";
    }

    function handle(source, out) {
        if (source === cmdSys) {
            try {
                var j = JSON.parse(out);
                root.cpu = j.cpu;
                root.memPct = j.mem_pct;
                root.diskPct = j.disk_pct;
                root.memText = j.mem_used_gb.toFixed(1) + " / " + j.mem_total_gb.toFixed(1) + " GiB";
                root.diskText = j.disk_used_gb.toFixed(0) + " / " + j.disk_total_gb.toFixed(0) + " GiB";
                root.loadText = j.load;
                root.uptimeText = j.uptime;
                var h = root.history.slice(0);
                h.push(Math.max(0, Math.min(100, root.cpu)));
                if (h.length > 30) h.shift();
                root.history = h;
                graph.requestPaint();
            } catch (e) { }
        } else if (source === cmdWeather) {
            var p = out.split("|");
            if (p.length >= 7 && p[0] === "ok") {
                root.weatherOk = true;
                root.wTemp = p[1];
                root.wFeels = p[2];
                root.wDesc = p[3];
                root.wHumidity = p[4];
                root.wWind = p[5];
                root.wArea = p[6];
                root.wGlyph = weatherGlyph(p[3]);
            } else {
                root.weatherOk = false;
            }
        } else if (source === cmdMedia) {
            if (out.length === 0) {
                root.mHasPlayer = false;
                root.mStatus = "";
                return;
            }
            var m = out.split("|");
            root.mHasPlayer = (m[0] === "Playing" || m[0] === "Paused");
            root.mStatus = m[0] || "";
            root.mArtist = m[1] || "";
            root.mTitle = m[2] || "";
            root.mAlbum = m[3] || "";
        }
    }

    Timer {
        interval: 1000
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: root.tick()
    }

    Timer {
        interval: 2000
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: { root.poll(root.cmdSys); root.poll(root.cmdMedia); }
    }

    Timer {
        interval: 600000
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: root.poll(root.cmdWeather)
    }

    P5Support.DataSource {
        id: exe
        engine: "executable"
        connectedSources: []
        onNewData: function (sourceName, data) {
            exe.disconnectSource(sourceName);
            root.handle(sourceName, (data["stdout"] || "").trim());
        }
    }

    // ------------------------------------------------------------------
    // Reusable pieces
    // ------------------------------------------------------------------
    component GlassCard: Rectangle {
        id: card
        radius: 20
        property real gradTop: 0.72
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#a61c232d" }
            GradientStop { position: 0.45; color: "#a6141921" }
            GradientStop { position: 1.0; color: "#bf0b0f15" }
        }
        border.width: 1.2
        border.color: "#40ffffff"

        Rectangle {
            anchors.top: parent.top
            anchors.topMargin: 1
            anchors.horizontalCenter: parent.horizontalCenter
            width: parent.width * 0.55
            height: 1
            radius: 1
            color: "#66ffffff"
        }
    }

    component MeterBar: Item {
        id: bar
        property real value: 0
        property string title: ""
        property string detail: ""
        property color from: "#e8eef5"
        property color to: "#f3f7fb"
        implicitHeight: 44

        RowLayout {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            spacing: 6
            Text {
                text: bar.title
                color: "#c0cbd8"
                font.family: "JetBrains Mono"
                font.pixelSize: 10
                font.weight: Font.DemiBold
                font.letterSpacing: 1.6
            }
            Item { Layout.fillWidth: true }
            Text {
                text: bar.detail
                color: "#f3f7fb"
                font.family: "Inter"
                font.pixelSize: 11
                font.weight: Font.Medium
            }
        }
        Rectangle {
            id: track
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 12
            height: 7
            radius: 3.5
            color: "#2a323c"
            border.width: 1
            border.color: "#3f4a57"
            Rectangle {
                width: Math.max(0, Math.min(1, bar.value / 100)) * (track.width - 2)
                height: parent.height - 2
                x: 1
                y: 1
                radius: 3
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0.0; color: bar.from }
                    GradientStop { position: 1.0; color: bar.to }
                }
                Behavior on width { NumberAnimation { duration: 420; easing.type: Easing.OutCubic } }
            }
        }
    }

    component RoundButton: Rectangle {
        id: rb
        property string glyph: ""
        property var action: null
        width: 66
        height: 32
        radius: 16
        color: rbMouse.pressed ? "#4dffffff" : (rbMouse.containsMouse ? "#33ffffff" : "#1affffff")
        border.width: 1
        border.color: rbMouse.containsMouse ? "#8cffffff" : "#40ffffff"
        Behavior on color { ColorAnimation { duration: 130 } }
        Text {
            anchors.centerIn: parent
            text: rb.glyph
            color: "#f5f8fb"
            font.family: "Inter"
            font.pixelSize: 11
            font.weight: Font.DemiBold
            font.letterSpacing: 0.4
        }
        MouseArea {
            id: rbMouse
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: if (rb.action) exe.connectSource(rb.action)
        }
    }

    // ------------------------------------------------------------------
    // Column of widgets
    // ------------------------------------------------------------------
    fullRepresentation: Item {
        implicitWidth: 288
        implicitHeight: 600
        Layout.minimumWidth: 284
        Layout.preferredWidth: 288
        Layout.fillHeight: true
        Layout.fillWidth: true

        ColumnLayout {
            anchors.fill: parent
            anchors.leftMargin: 12
            anchors.rightMargin: 12
            anchors.topMargin: 12
            anchors.bottomMargin: 12
            spacing: 9

            // ============ large digital clock ============
            GlassCard {
                Layout.fillWidth: true
                Layout.preferredHeight: 104
                Column {
                    anchors.centerIn: parent
                    spacing: -3
                    Row {
                        anchors.horizontalCenter: parent.horizontalCenter
                        spacing: 5
                        Text {
                            text: root.timeText
                            color: "#f8fafc"
                            font.family: "Space Grotesk"
                            font.pixelSize: 50
                            font.bold: true
                            font.letterSpacing: 1.5
                        }
                        Text {
                            anchors.bottom: parent.bottom
                            anchors.bottomMargin: 11
                            text: root.secondsText
                            color: "#f3f7fb"
                            font.family: "Space Grotesk"
                            font.pixelSize: 19
                            font.bold: true
                        }
                    }
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: root.dayText + ", " + root.dateText
                        color: "#c6d1de"
                        font.family: "Inter"
                        font.pixelSize: 12
                        font.weight: Font.Medium
                        font.letterSpacing: 0.3
                    }
                }
            }

            // ============ weather ============
            GlassCard {
                Layout.fillWidth: true
                Layout.preferredHeight: 86
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 16
                    anchors.rightMargin: 16
                    spacing: 10
                    Text {
                        text: root.weatherOk ? root.wGlyph : "◌"
                        font.family: "Noto Color Emoji"
                        font.pixelSize: 34
                        color: "#eef3f8"
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: -1
                        Text {
                            text: root.weatherOk ? (root.wTemp + "°C") : "Weather unavailable"
                            color: "#f7fafc"
                            font.family: "Space Grotesk"
                            font.pixelSize: root.weatherOk ? 24 : 15
                            font.bold: true
                        }
                        Text {
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                            text: root.weatherOk ? (root.wDesc + " · " + root.wArea) : "Waiting for network connection"
                            color: "#c6d1de"
                            font.family: "Inter"
                            font.pixelSize: 11
                        }
                    }
                    ColumnLayout {
                        visible: root.weatherOk
                        spacing: -1
                        Text {
                            text: root.weatherOk ? ("Feels " + root.wFeels + "°") : ""
                            color: "#b9c5d3"
                            font.family: "Inter"
                            font.pixelSize: 10
                            horizontalAlignment: Text.AlignRight
                            Layout.alignment: Qt.AlignRight
                        }
                        Text {
                            text: root.weatherOk ? (root.wHumidity + "% · " + root.wWind + " km/h") : ""
                            color: "#b9c5d3"
                            font.family: "Inter"
                            font.pixelSize: 10
                            horizontalAlignment: Text.AlignRight
                            Layout.alignment: Qt.AlignRight
                        }
                    }
                }
            }

            // ============ performance ============
            GlassCard {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: 226
                ColumnLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 16
                    anchors.rightMargin: 16
                    anchors.topMargin: 13
                    anchors.bottomMargin: 12
                    spacing: 5

                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            text: "SYSTEM"
                            color: "#e2eaf2"
                            font.family: "JetBrains Mono"
                            font.pixelSize: 10
                            font.weight: Font.DemiBold
                            font.letterSpacing: 1.8
                        }
                        Item { Layout.fillWidth: true }
                        Text {
                            text: "CPU " + Math.round(root.cpu) + "%"
                            color: "#f3f7fb"
                            font.family: "Space Grotesk"
                            font.pixelSize: 15
                            font.bold: true
                        }
                    }

                    MeterBar {
                        Layout.fillWidth: true
                        title: "CPU"
                        detail: root.loadText.length > 0 ? ("load " + root.loadText) : ""
                        value: root.cpu
                    }
                    MeterBar {
                        Layout.fillWidth: true
                        title: "MEMORY"
                        detail: root.memText
                        value: root.memPct
                        from: "#3b7bff"
                        to: "#ffffff"
                    }
                    MeterBar {
                        Layout.fillWidth: true
                        title: "DISK"
                        detail: root.diskText
                        value: root.diskPct
                        from: "#1f6fe0"
                        to: "#f3f7fb"
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        Layout.topMargin: 2
                        Text {
                            text: "LIVE PERFORMANCE"
                            color: "#b9c5d3"
                            font.family: "JetBrains Mono"
                            font.pixelSize: 9
                            font.weight: Font.DemiBold
                            font.letterSpacing: 1.5
                        }
                        Item { Layout.fillWidth: true }
                        Text {
                            text: root.uptimeText.length > 0 ? ("up " + root.uptimeText) : ""
                            color: "#b9c5d3"
                            font.family: "JetBrains Mono"
                            font.pixelSize: 9
                        }
                    }

                    Canvas {
                        id: graph
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.minimumHeight: 44
                        onWidthChanged: requestPaint()
                        onHeightChanged: requestPaint()
                        onPaint: {
                            var ctx = getContext("2d");
                            ctx.clearRect(0, 0, width, height);
                            var vals = root.history;
                            if (vals.length < 2) return;
                            var w = width, h = height, pad = 5;
                            ctx.strokeStyle = "rgba(255,255,255,0.14)";
                            ctx.lineWidth = 1;
                            for (var g = 1; g < 4; g++) {
                                var gy = pad + (h - 2 * pad) * g / 4;
                                ctx.beginPath();
                                ctx.moveTo(0, gy);
                                ctx.lineTo(w, gy);
                                ctx.stroke();
                            }
                            var n = vals.length;
                            var slot = w / 29;
                            var pts = [];
                            for (var i = 0; i < n; i++) {
                                var x = w - (n - 1 - i) * slot;
                                var y = (h - pad) - (h - 2 * pad) * Math.min(100, Math.max(0, vals[i])) / 100;
                                pts.push([x, y]);
                            }
                            var grad = ctx.createLinearGradient(0, 0, 0, h);
                            grad.addColorStop(0, "rgba(76,201,255,0.40)");
                            grad.addColorStop(1, "rgba(76,201,255,0.02)");
                            ctx.beginPath();
                            ctx.moveTo(pts[0][0], h - pad);
                            for (i = 0; i < n; i++) ctx.lineTo(pts[i][0], pts[i][1]);
                            ctx.lineTo(pts[n - 1][0], h - pad);
                            ctx.closePath();
                            ctx.fillStyle = grad;
                            ctx.fill();
                            ctx.beginPath();
                            ctx.moveTo(pts[0][0], pts[0][1]);
                            for (i = 1; i < n; i++) ctx.lineTo(pts[i][0], pts[i][1]);
                            ctx.strokeStyle = "#f3f7fb";
                            ctx.lineWidth = 2;
                            ctx.lineJoin = "round";
                            ctx.lineCap = "round";
                            ctx.stroke();
                            ctx.beginPath();
                            ctx.arc(pts[n - 1][0], pts[n - 1][1], 3, 0, Math.PI * 2);
                            ctx.fillStyle = "#eef4fa";
                            ctx.fill();
                        }
                    }
                }
            }

            // ============ media player ============
            GlassCard {
                Layout.fillWidth: true
                Layout.preferredHeight: 118
                ColumnLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 16
                    anchors.rightMargin: 16
                    anchors.topMargin: 11
                    anchors.bottomMargin: 11
                    spacing: 4

                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            text: "NOW PLAYING"
                            color: "#e2eaf2"
                            font.family: "JetBrains Mono"
                            font.pixelSize: 10
                            font.weight: Font.DemiBold
                            font.letterSpacing: 1.8
                        }
                        Item { Layout.fillWidth: true }
                        Text {
                            text: root.mStatus
                            color: "#b9c5d3"
                            font.family: "Inter"
                            font.pixelSize: 10
                        }
                    }

                    Text {
                        Layout.fillWidth: true
                        text: root.mHasPlayer ? (root.mTitle.length > 0 ? root.mTitle : "Unknown title") : "No media playing"
                        color: root.mHasPlayer ? "#f7fafc" : "#8FA7CC"
                        font.family: "Space Grotesk"
                        font.pixelSize: 15
                        font.bold: true
                        elide: Text.ElideRight
                    }
                    Text {
                        Layout.fillWidth: true
                        text: root.mHasPlayer ? ((root.mArtist.length > 0 ? root.mArtist : "Unknown artist") + (root.mAlbum.length > 0 ? " · " + root.mAlbum : "")) : "Start a track in any player"
                        color: "#c6d1de"
                        font.family: "Inter"
                        font.pixelSize: 11
                        elide: Text.ElideRight
                    }
                    RowLayout {
                        Layout.alignment: Qt.AlignHCenter
                        Layout.topMargin: 4
                        spacing: 14
                        RoundButton { glyph: "Prev"; action: "playerctl previous" }
                        RoundButton {
                            glyph: root.mStatus === "Playing" ? "Pause" : "Play"
                            action: "playerctl play-pause"
                        }
                        RoundButton { glyph: "Next"; action: "playerctl next" }
                    }
                }
            }
        }
    }
}
