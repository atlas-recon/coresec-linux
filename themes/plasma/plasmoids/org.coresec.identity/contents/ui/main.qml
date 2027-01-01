// CoreSec Linux — compact liquid-glass identity pill shown at the left of the dock.
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.plasma5support as P5Support

PlasmoidItem {
    id: root

    preferredRepresentation: fullRepresentation
    property bool hovered: false

    fullRepresentation: Item {
        implicitWidth: pill.implicitWidth + 10
        implicitHeight: 34
        Layout.minimumWidth: implicitWidth
        Layout.preferredWidth: implicitWidth
        Layout.fillHeight: true

        Rectangle {
            id: pill
            anchors.centerIn: parent
            implicitWidth: bannerRow.implicitWidth + 18
            width: implicitWidth
            height: 30
            radius: 15
            gradient: Gradient {
                GradientStop { position: 0.0; color: root.hovered ? "#4dffffff" : "#33ffffff" }
                GradientStop { position: 0.55; color: root.hovered ? "#33ffffff" : "#1fffffff" }
                GradientStop { position: 1.0; color: "#14ffffff" }
            }
            border.width: 1
            border.color: root.hovered ? "#a6ffffff" : "#59ffffff"
            Behavior on border.color { ColorAnimation { duration: 160 } }

            // soft top sheen
            Rectangle {
                anchors.top: parent.top
                anchors.topMargin: 1
                anchors.horizontalCenter: parent.horizontalCenter
                width: parent.width * 0.62
                height: 1
                radius: 1
                color: "#80ffffff"
            }

            Row {
                id: bannerRow
                anchors.centerIn: parent
                spacing: 7

                Image {
                    anchors.verticalCenter: parent.verticalCenter
                    width: 16
                    height: 16
                    source: "file:///usr/share/coresec/branding/coresec-emblem-color.png"
                    fillMode: Image.PreserveAspectFit
                    sourceSize.width: 48
                    sourceSize.height: 48
                    smooth: true
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "CoreSec"
                    color: "#F8FAFC"
                    font.family: "Space Grotesk"
                    font.pixelSize: 10
                    font.bold: true
                    font.letterSpacing: 0.2
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.baseline: parent.children[1].baseline
                    text: "Linux"
                    color: "#C3CEDA"
                    font.family: "Inter"
                    font.pixelSize: 10
                    font.weight: Font.Medium
                }
            }

            MouseArea {
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onEntered: root.hovered = true
                onExited: root.hovered = false
                onClicked: exe.run("coresec-launcher")
            }
        }
    }

    P5Support.DataSource {
        id: exe
        engine: "executable"
        connectedSources: []
        onNewData: function (sourceName, data) {
            disconnectSource(sourceName);
        }
        function run(cmd) {
            connectSource(cmd);
        }
    }
}
