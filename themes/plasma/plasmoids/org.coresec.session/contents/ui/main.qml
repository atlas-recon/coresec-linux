// CoreSec Linux — top-bar glass status capsule.
// Wi-Fi, Bluetooth, Audio, Battery, Notifications and the session menu.
// Every indicator is polled from real system state (nmcli, bluetoothctl, wpctl, sysfs).
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.plasma5support as P5Support
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root

    preferredRepresentation: fullRepresentation

    property string wifiState: ""
    property bool btPowered: false
    property bool btKnown: false
    property real volume: -1
    property bool muted: false
    property int batteryLevel: -1
    property string batteryState: ""
    property int hovered: -1

    readonly property string cmdWifi: "nmcli -t -f TYPE,STATE device status 2>/dev/null | awk -F: '$1==\"wifi\"{print $2; exit}'"
    readonly property string cmdBt: "bluetoothctl show 2>/dev/null | awk '/Powered:/{print $2; exit}'"
    readonly property string cmdAudio: "wpctl get-volume @DEFAULT_AUDIO_SINK@ 2>/dev/null | head -1"
    readonly property string cmdBat: "cat /sys/class/power_supply/BAT*/capacity /sys/class/power_supply/BAT*/status 2>/dev/null | head -2"

    readonly property var model: [
        { key: "wifi", action: "kcmshell6 kcm_networkmanagement" },
        { key: "bt", action: "kcmshell6 kcm_bluetooth" },
        { key: "audio", action: "pavucontrol" },
        { key: "battery", action: "sh -c 'kcmshell6 kcm_powerdevilprofilesconfig 2>/dev/null || systemsettings'" },
        { key: "notifications", action: "kcmshell6 kcm_notifications" },
        { key: "user", action: "sh -c 'qdbus6 org.kde.LogoutPrompt /LogoutPrompt promptAll 2>/dev/null || qdbus6 org.kde.LogoutPrompt /LogoutPrompt promptLogout 2>/dev/null || loginctl lock-session'" }
    ]

    function pollAll() {
        exe.disconnectSource(cmdWifi);
        exe.disconnectSource(cmdBt);
        exe.disconnectSource(cmdAudio);
        exe.disconnectSource(cmdBat);
        exe.connectSource(cmdWifi);
        exe.connectSource(cmdBt);
        exe.connectSource(cmdAudio);
        exe.connectSource(cmdBat);
    }

    function handle(source, out) {
        if (source === cmdWifi) {
            root.wifiState = out;
        } else if (source === cmdBt) {
            root.btKnown = out.length > 0;
            root.btPowered = (out === "yes");
        } else if (source === cmdAudio) {
            var m = /Volume:\s*([0-9.]+)/.exec(out);
            if (m) {
                root.volume = parseFloat(m[1]);
                root.muted = out.indexOf("MUTED") >= 0;
            } else {
                root.volume = -1;
            }
        } else if (source === cmdBat) {
            var lines = out.split("\n");
            if (lines.length > 0 && /^[0-9]+$/.test(lines[0].trim())) {
                root.batteryLevel = parseInt(lines[0], 10);
                root.batteryState = lines.length > 1 ? lines[1].trim() : "";
            } else {
                root.batteryLevel = -1;
                root.batteryState = "";
            }
        }
    }

    function iconFor(key) {
        switch (key) {
        case "wifi":
            return root.wifiState === "connected" ? "network-wireless" : "network-wireless-disconnected";
        case "bt":
            return root.btPowered ? "network-bluetooth-activated" : "network-bluetooth";
        case "audio":
            if (root.muted || root.volume === 0) return "audio-volume-muted";
            if (root.volume < 0) return "audio-volume-muted";
            if (root.volume < 0.34) return "audio-volume-low";
            if (root.volume < 0.67) return "audio-volume-medium";
            return "audio-volume-high";
        case "battery":
            if (root.batteryLevel < 0) return "ac-adapter";
            if (root.batteryLevel <= 10) return "battery-empty";
            if (root.batteryLevel <= 30) return "battery-caution";
            return "battery-good";
        case "notifications":
            return "notifications";
        default:
            return "user-identity";
        }
    }

    function activeFor(key) {
        switch (key) {
        case "wifi": return root.wifiState === "connected";
        case "bt": return root.btPowered;
        case "audio": return root.volume > 0 && !root.muted;
        case "battery": return root.batteryLevel >= 0;
        case "notifications": return true;
        default: return true;
        }
    }

    function textFor(key) {
        switch (key) {
        case "audio": return (root.volume >= 0) ? Math.round(root.volume * 100) + "%" : "";
        case "battery": return (root.batteryLevel >= 0) ? root.batteryLevel + "%" : "";
        case "wifi": return root.wifiState === "connected" ? "Wi-Fi" : "";
        case "bt": return root.btPowered ? "BT" : "";
        default: return "";
        }
    }

    Timer {
        interval: 5000
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: root.pollAll()
    }

    P5Support.DataSource {
        id: exe
        engine: "executable"
        connectedSources: []
        onNewData: function (sourceName, data) {
            exe.disconnectSource(sourceName);
            root.handle(sourceName, (data["stdout"] || "").trim());
        }
        function run(cmd) {
            connectSource(cmd);
        }
    }

    fullRepresentation: Item {
        implicitWidth: capsule.width
        implicitHeight: 28
        Layout.minimumWidth: implicitWidth
        Layout.preferredWidth: implicitWidth
        Layout.fillHeight: true

        Rectangle {
            id: capsule
            anchors.verticalCenter: parent.verticalCenter
            width: row.implicitWidth + 12
            height: 24
            radius: 12
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#42222933" }
                GradientStop { position: 0.55; color: "#4a141a24" }
                GradientStop { position: 1.0; color: "#580c1017" }
            }
            border.width: 1.2
            border.color: "#66ffffff"

            Rectangle {
                anchors.top: parent.top
                anchors.topMargin: 1
                anchors.horizontalCenter: parent.horizontalCenter
                width: parent.width * 0.5
                height: 1
                radius: 1
                color: "#73ffffff"
            }

            Row {
                id: row
                anchors.centerIn: parent
                spacing: 2

                Repeater {
                    model: root.model
                    delegate: Rectangle {
                        id: cell
                        required property var modelData
                        required property int index
                        width: cellRow.implicitWidth + 10
                        height: 20
                        radius: 10
                        color: root.hovered === index ? "#3dffffff" : "transparent"
                        border.width: 1
                        border.color: root.hovered === index ? "#66ffffff" : "transparent"
                        Behavior on color { ColorAnimation { duration: 130 } }

                        Row {
                            id: cellRow
                            anchors.centerIn: parent
                            spacing: 5

                            Kirigami.Icon {
                                anchors.verticalCenter: parent.verticalCenter
                                source: root.iconFor(cell.modelData.key)
                                implicitWidth: 14
                                implicitHeight: 14
                                color: root.activeFor(cell.modelData.key) ? "#f5f8fb" : "#93a0b0"
                            }
                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                visible: text.length > 0
                                text: root.textFor(cell.modelData.key)
                                color: "#dfe7f0"
                                font.family: "Inter"
                                font.pixelSize: 10
                                font.weight: Font.Medium
                            }
                        }

                        MouseArea {
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onEntered: root.hovered = cell.index
                            onExited: { if (root.hovered === cell.index) root.hovered = -1; }
                            onClicked: exe.run(cell.modelData.action)
                        }
                    }
                }
            }
        }
    }
}
