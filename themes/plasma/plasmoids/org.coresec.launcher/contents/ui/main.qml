// CoreSec Linux — top-bar brand button (globe emblem + wordmark).
// Opens the CoreSec application launcher with full search and categories.
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.plasma5support as P5Support

PlasmoidItem {
    id: root

    preferredRepresentation: fullRepresentation

    fullRepresentation: Item {
        id: button
        implicitWidth: brandRow.implicitWidth + 18
        implicitHeight: 28
        Layout.minimumWidth: implicitWidth
        Layout.preferredWidth: implicitWidth
        Layout.fillHeight: true

        Rectangle {
            anchors.fill: parent
            anchors.margins: 3
            radius: 14
            color: mouse.pressed ? "#26ffffff" : (mouse.containsMouse ? "#33ffffff" : "transparent")
            border.width: 1
            border.color: mouse.containsMouse ? "#a6ffffff" : "transparent"
            Behavior on color { ColorAnimation { duration: 150; easing.type: Easing.OutQuad } }
            Behavior on border.color { ColorAnimation { duration: 150 } }
        }

        Row {
            id: brandRow
            anchors.centerIn: parent
            spacing: 6

            Image {
                anchors.verticalCenter: parent.verticalCenter
                width: 18
                height: 18
                source: "file:///usr/share/coresec/branding/coresec-emblem-color.png"
                fillMode: Image.PreserveAspectFit
                sourceSize.width: 64
                sourceSize.height: 64
                smooth: true
                scale: mouse.pressed ? 0.92 : (mouse.containsMouse ? 1.08 : 1.0)
                Behavior on scale { NumberAnimation { duration: 150; easing.type: Easing.OutQuad } }
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: "CoreSec"
                color: "#F3F8FF"
                font.family: "Space Grotesk"
                font.pixelSize: 12
                font.bold: true
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: "Linux"
                color: "#e3ebf3"
                font.family: "Inter"
                font.pixelSize: 11
                font.weight: Font.Medium
            }
        }

        MouseArea {
            id: mouse
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: executable.exec("coresec-launcher")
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
