// CoreSec Linux — top-bar navigation: Applications · Places · Terminal.
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.plasma5support as P5Support

PlasmoidItem {
    id: root

    preferredRepresentation: fullRepresentation

    readonly property var entries: [
        { label: "Applications", icon: "view-app-grid-symbolic", cmd: "coresec-launcher" },
        { label: "Places", icon: "folder-blue", cmd: "dolphin" },
        { label: "Terminal", icon: "utilities-terminal", cmd: "konsole --profile CoreSec" }
    ]

    fullRepresentation: Item {
        implicitWidth: navRow.implicitWidth + 8
        implicitHeight: 28
        Layout.minimumWidth: implicitWidth
        Layout.preferredWidth: implicitWidth
        Layout.fillHeight: true

        Row {
            id: navRow
            anchors.centerIn: parent
            spacing: 2

            Repeater {
                model: root.entries
                delegate: Item {
                    id: navItem
                    required property var modelData
                    width: label.implicitWidth + 18
                    height: 26

                    Rectangle {
                        anchors.fill: parent
                        anchors.margins: 2
                        radius: 13
                        color: navMouse.pressed ? "#26ffffff" : (navMouse.containsMouse ? "#2effffff" : "transparent")
                        border.width: 1
                        border.color: navMouse.containsMouse ? "#8affffff" : "transparent"
                        Behavior on color { ColorAnimation { duration: 140; easing.type: Easing.OutQuad } }
                        Behavior on border.color { ColorAnimation { duration: 140 } }
                    }
                    Text {
                        id: label
                        anchors.centerIn: parent
                        text: navItem.modelData.label
                        color: navMouse.containsMouse ? "#FFFFFF" : "#dfe7f0"
                        font.family: "Inter"
                        font.pixelSize: 11
                        font.weight: Font.Medium
                        Behavior on color { ColorAnimation { duration: 140 } }
                    }
                    MouseArea {
                        id: navMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: executable.exec(navItem.modelData.cmd)
                    }
                }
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
