// CoreSec Linux — SDDM login / lock screen theme "coresec" (Qt 6 Quick, Plasma 6).
// Pure Qt Quick + Qt Quick Controls only (no KDE imports) so the greeter always starts.
//
// Layout (from the CoreSec lock-screen brief):
//   * cinematic Earth-from-space scene with a person on a mountain ridge, rendered as
//     two parallax layers (background + segmented foreground) for a real depth effect
//   * large upper-middle frosted-glass clock and date
//   * left translucent notification stack (real OS notifications via the feed helper)
//   * right glass weather card (live weather via the feed helper)
//   * bottom glass control bar: battery, Wi-Fi, profile, date, time and an unlock slider
//     that performs real SDDM/PAM authentication (sddm.login) — no auth bypass of any kind
//
// Settings are read (world-readable) from /var/lib/coresec/lockscreen/settings.json and are
// written only by the root helper `coresec-lockscreen-apply` (see CoreSec Customization Center).
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls

Rectangle {
    id: root
    width: 1920
    height: 1080
    color: "#06080c"

    // ------------------------------------------------------------------ state
    property bool loggingIn: false
    property bool failed: false
    property string message: ""
    property string userName: "coresec"
    property string hostName: "CoreSec Linux"

    // lock-screen settings (persisted under /var/lib/coresec/lockscreen)
    property string wallpaperSource: "background.jpg"
    property string foregroundSource: "foreground.png"
    property bool depthEnabled: true
    property real parallax: 0.6
    property real posX: 50
    property real focusY: 50
    // watery glass clock bubble (user adjustable: width, transparency, frost)
    property int clockWidth: 560
    property real bubbleAlpha: 0.14
    property real bubbleFrost: 0.30

    // live feed (notifications / weather / battery / wifi)
    property var notifications: []
    property bool weatherOk: false
    property string wTemp: ""
    property string wFeels: ""
    property string wDesc: ""
    property string wHumidity: ""
    property string wWind: ""
    property string wArea: ""
    property string wGlyph: "☁"
    property int batteryLevel: -1
    property bool batteryCharging: false
    property string wifiName: ""
    property bool wifiConnected: false

    // parallax pointer (0..1 range, 0.5 = centre)
    property real pointerX: 0.5
    property real pointerY: 0.5

    readonly property real layerShift: (depthEnabled ? 1 : 0.25) * parallax * 20

    // ------------------------------------------------------------------ credentials
    function currentSessionIndex() {
        var idx = -1;
        try { idx = sessionModel.lastIndex; } catch (e) { idx = -1; }
        return idx;
    }

    function completeUnlock() {
        if (root.loggingIn) return;
        var user = root.userName;
        if (!user || user.length === 0) {
            var u = "";
            try { u = userModel.lastUser || ""; } catch (e) { u = ""; }
            user = (u && u.length > 0) ? u : "coresec";
        }
        if (passwordField.text.length === 0) {
            root.message = "Enter your password to unlock";
            root.failed = true;
            shakeAnim.restart();
            passwordField.forceActiveFocus();
            sliderKnob.resetKnob();
            return;
        }
        root.loggingIn = true;
        root.failed = false;
        root.message = "Unlocking…";
        sddm.login(user, passwordField.text, root.currentSessionIndex());
    }

    function showError(text) {
        root.loggingIn = false;
        root.failed = true;
        root.message = text;
        passwordField.text = "";
        sliderKnob.resetKnob();
        shakeAnim.restart();
        passwordField.forceActiveFocus();
    }

    // ------------------------------------------------------------------ file helpers
    function readJson(url, cb) {
        try {
            var xhr = new XMLHttpRequest();
            xhr.onreadystatechange = function () {
                if (xhr.readyState === XMLHttpRequest.DONE) {
                    if (xhr.status === 0 || xhr.status === 200) {
                        try { cb(JSON.parse(xhr.responseText)); } catch (e) { cb(null); }
                    } else {
                        cb(null);
                    }
                }
            };
            xhr.open("GET", url, true);
            xhr.send();
        } catch (e) {
            cb(null);
        }
    }

    function withCacheBust(path) {
        if (!path || path.length === 0) return "";
        if (path.indexOf("file://") === 0 || path.indexOf("qrc:") === 0) return path;
        if (path.charAt(0) === "/") return "file://" + path;
        return path;
    }

    property string activeBgKey: "background.jpg"
    property string activeFgKey: "foreground.png"

    function loadSettings() {
        var url = "file:///var/lib/coresec/lockscreen/settings.json?t=" + Date.now();
        readJson(url, function (s) {
            if (!s) return;
            // An explicit empty string means "use the built-in CoreSec artwork" (restore defaults).
            var wantBg = "background.jpg";
            var wantFg = "foreground.png";
            if (typeof s.wallpaper === "string" && s.wallpaper.length > 0) wantBg = root.withCacheBust(s.wallpaper) + "?v=" + (s.rev || 1);
            if (typeof s.foreground === "string" && s.foreground.length > 0) wantFg = root.withCacheBust(s.foreground) + "?v=" + (s.rev || 1);
            root.wallpaperSource = wantBg;
            root.foregroundSource = wantFg;
            if (root.activeBgKey !== wantBg) {
                root.activeBgKey = wantBg;
                bgLayer.source = wantBg;
            }
            if (root.activeFgKey !== wantFg) {
                root.activeFgKey = wantFg;
                fgLayer.source = wantFg;
            }
            root.depthEnabled = (s.depth !== false);
            if (typeof s.parallax === "number") root.parallax = Math.max(0, Math.min(1.5, s.parallax));
            if (typeof s.pos_x === "number") root.posX = Math.max(0, Math.min(100, s.pos_x));
            if (typeof s.focus_y === "number") root.focusY = Math.max(0, Math.min(100, s.focus_y));
            if (typeof s.clock_width === "number") root.clockWidth = Math.max(320, Math.min(1100, Math.round(s.clock_width)));
            if (typeof s.bubble_alpha === "number") root.bubbleAlpha = Math.max(0.02, Math.min(0.5, s.bubble_alpha));
            if (typeof s.bubble_blur === "number") root.bubbleFrost = Math.max(0, Math.min(1, s.bubble_blur));
        });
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

    function loadFeed() {
        var url = "file:///run/coresec/lockscreen/feed.json?t=" + Date.now();
        readJson(url, function (f) {
            if (!f) return;
            root.notifications = Array.isArray(f.notifications) ? f.notifications.slice(0, 6) : [];
            if (f.weather && f.weather.ok) {
                root.weatherOk = true;
                root.wTemp = f.weather.temp || "";
                root.wFeels = f.weather.feels || "";
                root.wDesc = f.weather.desc || "";
                root.wHumidity = f.weather.humidity || "";
                root.wWind = f.weather.wind || "";
                root.wArea = f.weather.area || "";
                root.wGlyph = root.weatherGlyph(root.wDesc);
            } else {
                root.weatherOk = false;
            }
            if (typeof f.battery_level === "number") root.batteryLevel = f.battery_level;
            root.batteryCharging = !!f.battery_charging;
            root.wifiConnected = !!f.wifi_connected;
            root.wifiName = f.wifi_name || "";
        });
    }

    function refreshUserName() {
        var u = "";
        try { u = userModel.lastUser || ""; } catch (e) { u = ""; }
        if (u && u.length > 0) root.userName = u;
    }

    Component.onCompleted: {
        refreshUserName();
        loadSettings();
        loadFeed();
    }

    // parallax: smooth pointer tracking
    MouseArea {
        id: parallaxArea
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.NoButton
        onPositionChanged: function (mouse) {
            root.pointerX = Math.max(0, Math.min(1, mouse.x / root.width));
            root.pointerY = Math.max(0, Math.min(1, mouse.y / root.height));
        }
    }

    // ------------------------------------------------------------------ scene: background layer
    Item {
        id: scene
        anchors.fill: parent
        clip: true

        Image {
            id: bgLayer
            width: root.width * 1.07
            height: root.height * 1.07
            source: "background.jpg"
            fillMode: Image.PreserveAspectCrop
            asynchronous: false
            smooth: true
            cache: true
            onStatusChanged: {
                if (status === Image.Error && String(source).indexOf("background.jpg") < 0) {
                    root.activeBgKey = "background.jpg";
                    source = "background.jpg";
                }
            }
            x: (root.width - width) / 2 + (root.pointerX - 0.5) * -2 * root.layerShift * 0.55
            y: (root.height - height) / 2 + (root.pointerY - 0.5) * -2 * root.layerShift * 0.4
            Behavior on x { NumberAnimation { duration: 650; easing.type: Easing.OutCubic } }
            Behavior on y { NumberAnimation { duration: 650; easing.type: Easing.OutCubic } }
        }

        // Dark cinematic gradient: keeps the glass legible while preserving the artwork.
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#99070a10" }
                GradientStop { position: 0.28; color: "#33070a10" }
                GradientStop { position: 0.62; color: "#22070a10" }
                GradientStop { position: 1.0; color: "#b8070a10" }
            }
        }

        // ------------------------------------------------------------------ scene: foreground depth layer
        // The foreground cut-out (person + ridge) moves with a larger amplitude than the
        // background, producing real parallax separation between subject and Earth.
        Image {
            id: fgLayer
            width: root.width * 1.07
            height: root.height * 1.07
            source: "foreground.png"
            fillMode: Image.PreserveAspectCrop
            asynchronous: false
            smooth: true
            cache: true
            opacity: root.depthEnabled ? 1.0 : 0.0
            onStatusChanged: {
                if (status === Image.Error && String(source).indexOf("foreground.png") < 0) {
                    root.activeFgKey = "foreground.png";
                    source = "foreground.png";
                }
            }
            x: (root.width - width) / 2 + (root.pointerX - 0.5) * -2 * root.layerShift * 1.35
            y: (root.height - height) / 2 + (root.pointerY - 0.5) * -2 * root.layerShift * 1.0
            Behavior on x { NumberAnimation { duration: 450; easing.type: Easing.OutCubic } }
            Behavior on y { NumberAnimation { duration: 450; easing.type: Easing.OutCubic } }
            Behavior on opacity { NumberAnimation { duration: 500; easing.type: Easing.InOutQuad } }
        }

        // soft pearl atmosphere glow behind the clock
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            y: root.height * 0.02
            width: root.width * 0.62
            height: root.height * 0.34
            radius: height / 2
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#00ffffff" }
                GradientStop { position: 0.5; color: "#1fffffff" }
                GradientStop { position: 1.0; color: "#00ffffff" }
            }
            opacity: 0.55
        }
    }

    // ------------------------------------------------------------------ entrance animation state
    property bool uiReady: false
    Component.onCompleted: uiReady = true

    // ================================================================== watery glass clock bubble
    // A capsule-shaped, highly transparent bubble: smoky tint for legibility, adjustable frost,
    // slow moving water sheen and a soft inner ripple. Width, transparency and frost are set
    // from the Customization Center (settings.json: clock_width / bubble_alpha / bubble_blur).
    Item {
        id: clockWrap
        anchors.horizontalCenter: parent.horizontalCenter
        y: root.height * 0.085
        width: Math.min(root.clockWidth, root.width * 0.82)
        height: Math.max(150, Math.min(206, width * 0.35))
        opacity: 0
        scale: 0.96

        // faint outer halo, like light caught in water
        Rectangle {
            anchors.centerIn: parent
            width: parent.width + 46
            height: parent.height + 34
            radius: height / 2
            color: "transparent"
            border.width: 10
            border.color: Qt.rgba(1, 1, 1, 0.035 + root.bubbleFrost * 0.03)
        }

        // the bubble itself (clipped to the capsule)
        Rectangle {
            id: clockBubble
            anchors.fill: parent
            radius: height / 2
            clip: true
            color: Qt.rgba(0.05, 0.07, 0.10, 0.08 + root.bubbleAlpha * 0.85)
            border.width: 1.3
            border.color: Qt.rgba(1, 1, 1, 0.34 + root.bubbleFrost * 0.22)

            // water-like vertical light falloff
            Rectangle {
                anchors.fill: parent
                radius: parent.radius
                gradient: Gradient {
                    GradientStop { position: 0.0; color: Qt.rgba(1, 1, 1, 0.22 + root.bubbleAlpha * 0.55) }
                    GradientStop { position: 0.28; color: Qt.rgba(1, 1, 1, 0.05 + root.bubbleAlpha * 0.25) }
                    GradientStop { position: 0.62; color: Qt.rgba(1, 1, 1, 0.0) }
                    GradientStop { position: 1.0; color: Qt.rgba(1, 1, 1, 0.07 + root.bubbleAlpha * 0.2) }
                }
            }

            // frosted veil (the "soft blur" level the user chooses)
            Rectangle {
                anchors.fill: parent
                radius: parent.radius
                color: "#dfe7ef"
                opacity: root.bubbleFrost * 0.26
            }

            // slow watery caustic shimmer drifting across the glass
            Rectangle {
                id: shimmer
                width: clockBubble.width * 0.42
                height: clockBubble.height * 2.4
                y: -clockBubble.height * 0.7
                rotation: 22
                opacity: 0.55 + root.bubbleFrost * 0.25
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0.0; color: Qt.rgba(1, 1, 1, 0.0) }
                    GradientStop { position: 0.5; color: Qt.rgba(1, 1, 1, 0.16) }
                    GradientStop { position: 1.0; color: Qt.rgba(1, 1, 1, 0.0) }
                }
                NumberAnimation on x {
                    from: -clockBubble.width * 0.6
                    to: clockBubble.width * 1.25
                    duration: 8200
                    loops: Animation.Infinite
                    easing.type: Easing.InOutSine
                }
            }

            // gentle ripple rings near the bottom edge
            Rectangle {
                width: clockBubble.width * 0.52
                height: 22
                radius: 11
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom
                anchors.bottomMargin: -8
                color: "transparent"
                border.width: 1
                border.color: Qt.rgba(1, 1, 1, 0.16)
                SequentialAnimation on opacity {
                    loops: Animation.Infinite
                    NumberAnimation { from: 0.25; to: 0.9; duration: 2600; easing.type: Easing.InOutSine }
                    NumberAnimation { from: 0.9; to: 0.25; duration: 2600; easing.type: Easing.InOutSine }
                }
            }

            // three little droplets caught on the upper rim
            Repeater {
                model: [ [0.78, 5, 5], [0.83, 12, 3], [0.72, 13, 2.5] ]
                delegate: Rectangle {
                    required property var modelData
                    x: clockBubble.width * modelData[0]
                    y: modelData[1]
                    width: modelData[2]
                    height: modelData[2]
                    radius: modelData[2] / 2
                    color: Qt.rgba(1, 1, 1, 0.42)
                }
            }
        }

        // crisp specular line along the top rim
        Rectangle {
            anchors.top: parent.top
            anchors.topMargin: 3
            anchors.horizontalCenter: parent.horizontalCenter
            width: parent.width * 0.58
            height: 1.4
            radius: 1
            color: Qt.rgba(1, 1, 1, 0.72)
        }

        Column {
            anchors.centerIn: parent
            spacing: -8

            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 8
                Text {
                    id: clockText
                    text: "00:00"
                    color: "#F8FAFC"
                    font.family: "Space Grotesk"
                    font.pixelSize: Math.round(Math.min(clockWrap.height * 0.50, clockWrap.width * 0.235))
                    font.weight: Font.Bold
                    font.letterSpacing: 2.5
                }
                Text {
                    id: clockSeconds
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: Math.round(clockWrap.height * 0.115)
                    text: "00"
                    color: "#E7EEF5"
                    font.family: "Space Grotesk"
                    font.pixelSize: Math.round(clockWrap.height * 0.155)
                    font.weight: Font.DemiBold
                }
            }
            Text {
                id: clockDate
                anchors.horizontalCenter: parent.horizontalCenter
                text: ""
                color: "#DCE5EE"
                font.family: "Inter"
                font.pixelSize: Math.round(Math.min(clockWrap.height * 0.105, clockWrap.width * 0.034))
                font.weight: Font.Medium
                font.letterSpacing: 1.2
            }
        }
    }

    Timer {
        interval: 1000
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: {
            var d = new Date();
            var days = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
            var months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
            var hh = d.getHours();
            var mm = d.getMinutes();
            var ss = d.getSeconds();
            clockText.text = (hh < 10 ? "0" : "") + hh + ":" + (mm < 10 ? "0" : "") + mm;
            clockSeconds.text = (ss < 10 ? "0" : "") + ss;
            clockDate.text = days[d.getDay()] + ", " + d.getDate() + " " + months[d.getMonth()] + " " + d.getFullYear();
            barTime.text = (hh < 10 ? "0" : "") + hh + ":" + (mm < 10 ? "0" : "") + mm;
            barDate.text = days[d.getDay()].substring(0, 3) + " " + d.getDate() + " " + months[d.getMonth()].substring(0, 3);
        }
    }

    // ================================================================== password / unlock field
    Item {
        id: unlockWrap
        anchors.horizontalCenter: parent.horizontalCenter
        y: root.height * 0.60
        width: Math.min(430, root.width * 0.34)
        height: 56
        opacity: 0

        Rectangle {
            anchors.fill: parent
            radius: 28
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#73222a34" }
                GradientStop { position: 0.5; color: "#66171d26" }
                GradientStop { position: 1.0; color: "#8c0c1016" }
            }
            border.width: passwordField.activeFocus ? 1.8 : 1.1
            border.color: passwordField.activeFocus ? "#b3ffffff" : "#40ffffff"
            Behavior on border.color { ColorAnimation { duration: 180 } }

            TextField {
                id: passwordField
                anchors.fill: parent
                anchors.leftMargin: 24
                anchors.rightMargin: 24
                horizontalAlignment: TextInput.AlignHCenter
                verticalAlignment: TextInput.AlignVCenter
                color: "#f8fafc"
                selectionColor: "#e8eef5"
                selectedTextColor: "#FFFFFF"
                placeholderText: "Enter password to unlock"
                placeholderTextColor: "#9aa7b5"
                echoMode: TextInput.Password
                passwordCharacter: "●"
                font.family: "Inter"
                font.pixelSize: 16
                background: Item {}
                onAccepted: root.completeUnlock()
            }
        }

        Text {
            id: messageText
            anchors.top: parent.bottom
            anchors.topMargin: 10
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.message
            color: root.failed ? "#FF8199" : "#dfe8f1"
            font.family: "Inter"
            font.pixelSize: 14
            font.weight: Font.Medium
        }
    }

    // shake animation for wrong password / empty field
    SequentialAnimation {
        id: shakeAnim
        NumberAnimation { target: unlockWrap; property: "x"; to: unlockWrap.x + 14; duration: 50 }
        NumberAnimation { target: unlockWrap; property: "x"; to: unlockWrap.x - 14; duration: 80 }
        NumberAnimation { target: unlockWrap; property: "x"; to: unlockWrap.x + 9; duration: 80 }
        NumberAnimation { target: unlockWrap; property: "x"; to: unlockWrap.x - 5; duration: 70 }
        NumberAnimation { target: unlockWrap; property: "x"; to: unlockWrap.x; duration: 70 }
    }

    // ================================================================== left: notifications
    Rectangle {
        id: notifyCard
        x: root.width * 0.045
        y: root.height * 0.335
        width: Math.min(372, root.width * 0.26)
        height: notifyCol.implicitHeight + 40
        radius: 26
        color: "#66131922"
        border.width: 1.2
        border.color: "#40ffffff"
        opacity: 0

        Rectangle {
            anchors.top: parent.top
            anchors.topMargin: 1.2
            anchors.horizontalCenter: parent.horizontalCenter
            width: parent.width * 0.55
            height: 1.2
            radius: 1
            color: "#73ffffff"
        }

        Column {
            id: notifyCol
            x: 20
            y: 20
            width: parent.width - 40
            spacing: 12

            Row {
                spacing: 8
                Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 7; height: 7; radius: 3.5; color: "#f3f7fb" }
                Text {
                    text: "NOTIFICATIONS"
                    color: "#dfe8f1"
                    font.family: "JetBrains Mono"
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                    font.letterSpacing: 2.2
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: root.notifications.length > 0 ? ("· " + root.notifications.length) : ""
                    color: "#8e9aa8"
                    font.family: "JetBrains Mono"
                    font.pixelSize: 12
                }
            }

            Text {
                visible: root.notifications.length === 0
                width: parent.width
                text: "No new notifications"
                color: "#c6d1de"
                font.family: "Inter"
                font.pixelSize: 14
            }

            Repeater {
                model: root.notifications
                delegate: Rectangle {
                    id: notifRow
                    required property var modelData
                    width: notifyCol.width
                    height: notifText.implicitHeight + 26
                    radius: 16
                    color: "#66171c24"
                    border.width: 1
                    border.color: "#33ffffff"

                    Rectangle {
                        id: notifAccent
                        x: 0
                        anchors.verticalCenter: parent.verticalCenter
                        width: 3
                        height: parent.height - 20
                        radius: 1.5
                        color: "#f3f7fb"
                    }
                    Column {
                        id: notifText
                        x: 16
                        y: 13
                        width: parent.width - 30
                        spacing: 3
                        Row {
                            width: parent.width
                            spacing: 8
                            Text {
                                text: (notifRow.modelData.app || "System").toUpperCase()
                                color: "#ffffff"
                                font.family: "JetBrains Mono"
                                font.pixelSize: 10
                                font.weight: Font.DemiBold
                                font.letterSpacing: 1.2
                            }
                            Item { width: 1; height: 1 }
                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                text: notifRow.modelData.time || ""
                                color: "#8e9aa8"
                                font.family: "Inter"
                                font.pixelSize: 10
                            }
                        }
                        Text {
                            width: parent.width
                            text: notifRow.modelData.summary || ""
                            color: "#f7fafc"
                            font.family: "Space Grotesk"
                            font.pixelSize: 15
                            font.weight: Font.DemiBold
                            elide: Text.ElideRight
                        }
                        Text {
                            width: parent.width
                            visible: text.length > 0
                            text: notifRow.modelData.body || ""
                            color: "#C9D3DF"
                            font.family: "Inter"
                            font.pixelSize: 12
                            wrapMode: Text.WordWrap
                            maximumLineCount: 2
                            elide: Text.ElideRight
                        }
                    }
                }
            }
        }
    }

    // ================================================================== right: weather
    Rectangle {
        id: weatherCard
        anchors.right: parent.right
        anchors.rightMargin: root.width * 0.045
        y: root.height * 0.335
        width: Math.min(310, root.width * 0.22)
        height: weatherBody.implicitHeight + 40
        radius: 26
        color: "#66131922"
        border.width: 1.2
        border.color: "#40ffffff"
        opacity: 0

        Rectangle {
            anchors.top: parent.top
            anchors.topMargin: 1.2
            anchors.horizontalCenter: parent.horizontalCenter
            width: parent.width * 0.55
            height: 1.2
            radius: 1
            color: "#73ffffff"
        }

        ColumnLayout {
            id: weatherBody
            x: 20
            y: 20
            width: parent.width - 40
            spacing: 8

            Text {
                text: "WEATHER"
                color: "#dfe8f1"
                font.family: "JetBrains Mono"
                font.pixelSize: 12
                font.weight: Font.DemiBold
                font.letterSpacing: 2.2
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Text {
                    text: root.weatherOk ? root.wGlyph : "◌"
                    color: "#F2F6FA"
                    font.family: "Noto Color Emoji"
                    font.pixelSize: 52
                }
                ColumnLayout {
                    spacing: -2
                    Text {
                        text: root.weatherOk ? (root.wTemp + "°C") : "—"
                        color: "#f8fafc"
                        font.family: "Space Grotesk"
                        font.pixelSize: 40
                        font.weight: Font.Bold
                    }
                    Text {
                        visible: root.weatherOk
                        text: root.wFeels.length > 0 ? ("Feels like " + root.wFeels + "°C") : ""
                        color: "#A9B4C2"
                        font.family: "Inter"
                        font.pixelSize: 12
                    }
                }
            }
            Text {
                Layout.fillWidth: true
                text: root.weatherOk ? root.wDesc : "Weather unavailable"
                color: root.weatherOk ? "#EEF3F8" : "#A9B4C2"
                font.family: "Inter"
                font.pixelSize: 15
                font.weight: Font.Medium
                elide: Text.ElideRight
            }
            Text {
                Layout.fillWidth: true
                visible: root.weatherOk
                text: root.wArea
                color: "#A9B4C2"
                font.family: "Inter"
                font.pixelSize: 12
                elide: Text.ElideRight
            }
            Rectangle {
                Layout.fillWidth: true
                Layout.topMargin: 2
                height: 1
                color: "#33ffffff"
            }
            RowLayout {
                Layout.fillWidth: true
                visible: root.weatherOk
                Text {
                    text: "Humidity"
                    color: "#9aa7b5"
                    font.family: "Inter"
                    font.pixelSize: 12
                }
                Item { Layout.fillWidth: true }
                Text {
                    text: root.wHumidity.length > 0 ? (root.wHumidity + "%") : "—"
                    color: "#EEF3F8"
                    font.family: "JetBrains Mono"
                    font.pixelSize: 12
                }
            }
            RowLayout {
                Layout.fillWidth: true
                visible: root.weatherOk
                Text {
                    text: "Wind"
                    color: "#9aa7b5"
                    font.family: "Inter"
                    font.pixelSize: 12
                }
                Item { Layout.fillWidth: true }
                Text {
                    text: root.wWind.length > 0 ? root.wWind : "—"
                    color: "#EEF3F8"
                    font.family: "JetBrains Mono"
                    font.pixelSize: 12
                }
            }
        }
    }

    // ================================================================== bottom control bar
    Rectangle {
        id: bottomBar
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: root.height * 0.045
        width: Math.min(1320, root.width * 0.80)
        height: 76
        radius: 38
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#a62a3038" }
            GradientStop { position: 0.5; color: "#a6181d25" }
            GradientStop { position: 1.0; color: "#b80b0e13" }
        }
        border.width: 1.3
        border.color: "#59ffffff"
        opacity: 0

        Rectangle {
            anchors.top: parent.top
            anchors.topMargin: 1.5
            anchors.horizontalCenter: parent.horizontalCenter
            width: parent.width * 0.60
            height: 1.4
            radius: 1
            color: "#73ffffff"
        }

        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 28
            anchors.rightMargin: 12
            spacing: 16

            // ---- battery
            Row {
                spacing: 7
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    width: 26
                    height: 14
                    radius: 4
                    color: "transparent"
                    border.width: 1.5
                    border.color: root.batteryLevel >= 0 ? "#eef3f8" : "#8A97A6"
                    Rectangle {
                        x: 2; y: 2
                        width: Math.max(0, Math.min(1, (root.batteryLevel < 0 ? 0 : root.batteryLevel) / 100)) * 19
                        height: 7
                        radius: 1.5
                        color: root.batteryLevel <= 15 ? "#FF8199" : (root.batteryCharging ? "#79E3A0" : "#f3f7fb")
                        Behavior on width { NumberAnimation { duration: 400 } }
                    }
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.left: parent.right
                        anchors.leftMargin: 1.5
                        width: 2.5; height: 6; radius: 1
                        color: "#eef3f8"
                    }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: root.batteryLevel >= 0 ? (root.batteryLevel + "%" + (root.batteryCharging ? " ⚡" : "")) : "AC"
                    color: "#E2E8F0"
                    font.family: "Inter"
                    font.pixelSize: 13
                    font.weight: Font.Medium
                }
            }

            // ---- wi-fi
            Text {
                text: root.wifiConnected ? ("Wi-Fi · " + (root.wifiName.length > 0 ? root.wifiName : "Connected")) : "Wi-Fi · Offline"
                color: root.wifiConnected ? "#E2E8F0" : "#9aa7b5"
                font.family: "Inter"
                font.pixelSize: 13
                font.weight: Font.Medium
                elide: Text.ElideRight
                Layout.maximumWidth: 190
            }

            // ---- profile
            Row {
                spacing: 6
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    width: 26; height: 26; radius: 13
                    color: "#33ffffff"
                    border.width: 1; border.color: "#66ffffff"
                    Text {
                        anchors.centerIn: parent
                        text: root.userName.length > 0 ? root.userName.charAt(0).toUpperCase() : "C"
                        color: "#F2F6FA"
                        font.family: "Space Grotesk"
                        font.pixelSize: 13
                        font.weight: Font.Bold
                    }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: root.userName
                    color: "#F3F6FA"
                    font.family: "Space Grotesk"
                    font.pixelSize: 14
                    font.weight: Font.DemiBold
                }
            }

            // ---- date + time
            Text {
                id: barDate
                text: ""
                color: "#A9B4C2"
                font.family: "Inter"
                font.pixelSize: 13
            }
            Text {
                id: barTime
                text: ""
                color: "#E2E8F0"
                font.family: "JetBrains Mono"
                font.pixelSize: 13
                font.weight: Font.DemiBold
            }

            Item { Layout.fillWidth: true }

            // ---- unlock slider
            Rectangle {
                id: sliderTrack
                Layout.preferredWidth: 330
                Layout.preferredHeight: 50
                radius: 25
                color: "#66171c24"
                border.width: 1.2
                border.color: sliderMouse.containsMouse || sliderMouse.pressed ? "#b3ffffff" : "#66ffffff"
                Behavior on border.color { ColorAnimation { duration: 150 } }

                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 4
                    radius: 21
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0.0; color: "#00ffffff" }
                        GradientStop { position: 0.55; color: "#55ffffff" }
                        GradientStop { position: 1.0; color: "#aaffffff" }
                    }
                }

                Text {
                    anchors.centerIn: parent
                    anchors.horizontalCenterOffset: 18
                    text: root.loggingIn ? "Unlocking…" : "Slide to unlock"
                    color: "#E6ECF3"
                    font.family: "Inter"
                    font.pixelSize: 14
                    font.weight: Font.Medium
                    opacity: 1.0 - Math.min(0.75, Math.max(0, (sliderKnob.x - 4) / (sliderTrack.width - sliderKnob.width - 8)) * 0.7)
                }

                Rectangle {
                    id: sliderKnob
                    x: 4
                    anchors.verticalCenter: parent.verticalCenter
                    width: 58
                    height: 42
                    radius: 21
                    gradient: Gradient {
                        GradientStop { position: 0.0; color: "#ffffff" }
                        GradientStop { position: 1.0; color: "#e8eef5" }
                    }
                    border.width: 1
                    border.color: "#ffffff"
                    scale: sliderMouse.pressed ? 1.06 : 1.0
                    Behavior on scale { NumberAnimation { duration: 120 } }
                    Behavior on x {
                        enabled: !sliderMouse.pressed
                        NumberAnimation { duration: 240; easing.type: Easing.OutCubic }
                    }
                    Text {
                        anchors.centerIn: parent
                        text: "→"
                        color: "#FFFFFF"
                        font.family: "Inter"
                        font.pixelSize: 20
                        font.weight: Font.Bold
                    }
                    function resetKnob() {
                        x = 4;
                    }
                }

                MouseArea {
                    id: sliderMouse
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    preventStealing: true
                    drag.target: sliderKnob
                    drag.axis: Drag.XAxis
                    drag.minimumX: 4
                    drag.maximumX: sliderTrack.width - sliderKnob.width - 4
                    onReleased: {
                        var maxX = sliderTrack.width - sliderKnob.width - 4;
                        if (sliderKnob.x >= maxX - 8) {
                            root.completeUnlock();
                        } else {
                            sliderKnob.x = 4;
                        }
                    }
                }
            }
        }
    }

    // ================================================================== power controls (bottom-left)
    Row {
        anchors.left: parent.left
        anchors.bottom: parent.bottom
        anchors.leftMargin: root.width * 0.045
        anchors.bottomMargin: root.height * 0.052
        spacing: 10

        Rectangle {
            width: 46; height: 46; radius: 23
            color: rebootMouse.containsMouse ? "#55ffffff" : "#66131922"
            border.width: 1.1
            border.color: rebootMouse.containsMouse ? "#b3ffffff" : "#40ffffff"
            Behavior on color { ColorAnimation { duration: 150 } }
            Text {
                anchors.centerIn: parent
                text: "⟳"
                color: "#E6ECF3"
                font.family: "Inter"
                font.pixelSize: 19
                font.weight: Font.DemiBold
            }
            MouseArea {
                id: rebootMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: sddm.reboot()
            }
        }
        Rectangle {
            width: 46; height: 46; radius: 23
            color: powerMouse.containsMouse ? "#55ffffff" : "#66131922"
            border.width: 1.1
            border.color: powerMouse.containsMouse ? "#b3ffffff" : "#40ffffff"
            Behavior on color { ColorAnimation { duration: 150 } }
            Text {
                anchors.centerIn: parent
                text: "⏻"
                color: "#E6ECF3"
                font.family: "Inter"
                font.pixelSize: 19
                font.weight: Font.DemiBold
            }
            MouseArea {
                id: powerMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: sddm.powerOff()
            }
        }
    }

    // ================================================================== brand caption (top-left)
    Row {
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.leftMargin: root.width * 0.045
        anchors.topMargin: root.height * 0.05
        spacing: 10
        Image {
            source: "logo.png"
            sourceSize.height: 34
            width: 34
            height: 34
            fillMode: Image.PreserveAspectFit
        }
        Column {
            spacing: -1
            Text {
                text: "CoreSec Linux"
                color: "#F2F8FF"
                font.family: "Space Grotesk"
                font.pixelSize: 17
                font.weight: Font.Bold
            }
            Text {
                text: "Hack  •  Secure  •  Innovate"
                color: "#e3ebf3"
                font.family: "Inter"
                font.pixelSize: 11
                font.weight: Font.Medium
                font.letterSpacing: 0.8
            }
        }
    }

    // ================================================================== timers
    Timer { interval: 3000; running: true; repeat: true; onTriggered: root.loadFeed() }
    Timer { interval: 4000; running: true; repeat: true; onTriggered: root.loadSettings() }

    // ================================================================== entrance
    SequentialAnimation {
        running: true
        ParallelAnimation {
            NumberAnimation { target: clockWrap; property: "opacity"; from: 0; to: 1; duration: 900; easing.type: Easing.OutCubic }
            NumberAnimation { target: clockWrap; property: "scale"; from: 0.94; to: 1.0; duration: 900; easing.type: Easing.OutCubic }
        }
        ParallelAnimation {
            NumberAnimation { target: notifyCard; property: "opacity"; from: 0; to: 1; duration: 900; easing.type: Easing.OutCubic }
            NumberAnimation { target: weatherCard; property: "opacity"; from: 0; to: 1; duration: 900; easing.type: Easing.OutCubic }
            NumberAnimation { target: unlockWrap; property: "opacity"; from: 0; to: 1; duration: 900; easing.type: Easing.OutCubic }
        }
        NumberAnimation { target: bottomBar; property: "opacity"; from: 0; to: 1; duration: 900; easing.type: Easing.OutCubic }
        ScriptAction { script: passwordField.forceActiveFocus() }
    }

    // ================================================================== SDDM signals
    Connections {
        target: sddm
        function onLoginFailed() {
            root.showError("Incorrect password. Try again.");
        }
        function onLoginSucceeded() {
            root.loggingIn = false;
        }
    }

    Connections {
        target: userModel
        function onUserChanged() {
            root.refreshUserName();
        }
        function onLastUserChanged() {
            root.refreshUserName();
        }
    }
}
