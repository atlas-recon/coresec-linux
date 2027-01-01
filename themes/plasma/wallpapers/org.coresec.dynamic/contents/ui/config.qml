// CoreSec Dynamic — settings page shown in the Plasma wallpaper configuration dialog.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts

ColumnLayout {
    id: page
    spacing: 10

    property alias cfg_Style: styleBox.currentValue
    property alias cfg_Image: imageField.text
    property alias cfg_Intensity: intensitySlider.value
    property alias cfg_ShowLogo: emblemGlow.checked
    property alias cfg_Glow: glowCheck.checked
    property alias cfg_Particles: particlesCheck.checked
    property alias cfg_Letters: lettersCheck.checked
    property alias cfg_Rain: rainCheck.checked

    QQC2.Label { text: "CoreSec style"; font.bold: true }
    QQC2.ComboBox {
        id: styleBox
        Layout.fillWidth: true
        textRole: "label"
        valueRole: "value"
        model: [
            { value: "aurora", label: "Aurora — glow, floating letters and particles (orbital artwork)" },
            { value: "pulse", label: "Pulse — drifting motes and luminous pulses (neon ribbons artwork)" },
            { value: "rain", label: "Letter Rain — animated columns of letters" }
        ]
        Component.onCompleted: currentIndex = Math.max(0, indexOfValue(String(cfg_Style || "aurora")))
    }

    QQC2.Label { text: "Base artwork path or URL"; font.bold: true }
    QQC2.TextField {
        id: imageField
        Layout.fillWidth: true
        placeholderText: "file:///usr/share/backgrounds/coresec/coresec-orbital.jpg"
    }

    RowLayout {
        Layout.fillWidth: true
        QQC2.Label { text: "Motion intensity" }
        QQC2.Slider {
            id: intensitySlider
            Layout.fillWidth: true
            from: 0.0
            to: 2.0
            stepSize: 0.05
        }
        QQC2.Label { text: Number(intensitySlider.value).toFixed(2) + "×" }
    }

    QQC2.CheckBox { id: emblemGlow; text: "Pulse glow around the CoreSec emblem" }
    QQC2.CheckBox { id: glowCheck; text: "Aurora glow overlay" }
    QQC2.CheckBox { id: particlesCheck; text: "Purple and green particles" }
    QQC2.CheckBox { id: lettersCheck; text: "Floating CoreSec letters" }
    QQC2.CheckBox { id: rainCheck; text: "Letter rain (overrides floating letters)" }

    QQC2.Label {
        Layout.fillWidth: true
        wrapMode: Text.WordWrap
        opacity: 0.7
        text: "Intensity 0 pauses all animation and leaves the still artwork. For whole-desktop profiles use the CoreSec Visual Effects Manager (coresec-effects)."
    }
}
