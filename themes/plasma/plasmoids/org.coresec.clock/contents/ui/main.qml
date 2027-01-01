// CoreSec Linux — slim centre glass clock capsule (real system time and date).
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.plasma5support as P5Support

PlasmoidItem {
    id: root

    preferredRepresentation: fullRepresentation

    property string timeText: "00:00"
    property string dateText: ""
    property bool hovered: false

    function tick() {
        var d = new Date();
        var days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
        var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
        var hh = d.getHours();
        var mm = d.getMinutes();
        root.timeText = (hh < 10 ? "0" : "") + hh + ":" + (mm < 10 ? "0" : "") + mm;
        root.dateText = days[d.getDay()] + ", " + d.getDate() + " " + months[d.getMonth()];
    }

    Timer {
        interval: 1000
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: root.tick()
    }

    fullRepresentation: Item {
        implicitWidth: Math.max(138, clockRow.implicitWidth + 24)
        implicitHeight: 28
        Layout.minimumWidth: implicitWidth
        Layout.preferredWidth: implicitWidth
        Layout.fillHeight: true

        Rectangle {
            anchors.fill: parent
            anchors.topMargin: 2
            anchors.bottomMargin: 2
            radius: 14
            gradient: Gradient {
                GradientStop { position: 0.0; color: root.hovered ? "#48ffffff" : "#30242c38" }
                GradientStop { position: 0.55; color: "#4a141a24" }
                GradientStop { position: 1.0; color: "#580c1017" }
            }
            border.width: 1
            border.color: root.hovered ? "#b8ffffff" : "#55ffffff"
            Behavior on border.color { ColorAnimation { duration: 150 } }

            Row {
                id: clockRow
                anchors.centerIn: parent
                spacing: 7

                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    width: 5
                    height: 5
                    radius: 2.5
                    color: "#f3f7fb"
                    SequentialAnimation on opacity {
                        loops: Animation.Infinite
                        NumberAnimation { from: 1.0; to: 0.35; duration: 1400; easing.type: Easing.InOutSine }
                        NumberAnimation { from: 0.35; to: 1.0; duration: 1400; easing.type: Easing.InOutSine }
                    }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: root.timeText
                    color: "#f8fafc"
                    font.family: "Space Grotesk"
                    font.pixelSize: 12
                    font.bold: true
                    font.letterSpacing: 0.5
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "·"
                    color: "#9aa8b8"
                    font.pixelSize: 11
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: root.dateText
                    color: "#d4dde8"
                    font.family: "Inter"
                    font.pixelSize: 10
                    font.weight: Font.Medium
                }
            }

            MouseArea {
                id: clockMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onEntered: root.hovered = true
                onExited: root.hovered = false
                onClicked: executable.exec("coresec-launcher")
            }
        }
    }

    P5Support.DataSource {
        id: executable
        engine: "executable"
        connectedSources: []
        onNewData: function (sourceName, data) {
            disconnectSource(sourceName);
        }
        function exec(cmd) {
            connectSource(cmd);
        }
    }
}
