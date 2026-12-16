import QtQuick
import QtQuick.Window
import org.kde.layershell 1.0 as LS

Window {
    id: root
    visible: bridge.visible
    color: "transparent"
    width: Screen.width
    height: Screen.height
    flags: Qt.WindowTransparentForInput | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
    LS.Window.layer: LS.Window.LayerOverlay
    LS.Window.anchors: LS.Window.AnchorTop | LS.Window.AnchorBottom | LS.Window.AnchorLeft | LS.Window.AnchorRight
    LS.Window.exclusionZone: -1
    LS.Window.keyboardInteractivity: LS.Window.KeyboardInteractivityNone

    property real phase: 0
    property bool waiting: bridge.state === "waiting"
    property bool failed: bridge.state === "error"
    property bool finished: bridge.state === "done"
    property color tint: root.paletteColor(root.phase)

    property var workingColors: [
        [0.36, 0.56, 1.00],
        [0.25, 0.88, 1.00],
        [0.66, 0.36, 0.98],
        [1.00, 0.34, 0.58],
        [1.00, 0.72, 0.30],
        [0.22, 0.92, 0.64]
    ]
    property var calmColors: failed
        ? [[1.0, 0.26, 0.36], [1.0, 0.50, 0.58]]
        : waiting
        ? [[1.0, 0.68, 0.24], [1.0, 0.82, 0.48], [0.74, 0.48, 1.0]]
        : finished
        ? [[0.22, 0.92, 0.64], [0.36, 0.82, 1.0]]
        : workingColors

    function paletteColor(t) {
        var colors = root.calmColors
        var x = ((t % 1) + 1) % 1 * colors.length
        var i = Math.floor(x)
        var f = x - i
        var a = colors[i % colors.length]
        var b = colors[(i + 1) % colors.length]
        return Qt.rgba(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f, 1)
    }

    function cssColor(t, alpha) {
        var c = root.paletteColor(t)
        return "rgba(" + Math.round(c.r * 255) + "," + Math.round(c.g * 255) + "," + Math.round(c.b * 255) + "," + alpha + ")"
    }

    Canvas {
        id: glow
        anchors.fill: parent
        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            var speed = root.waiting || root.failed || root.finished ? 0.55 : 1.5
            var base = root.phase * speed
            var pulse = root.waiting ? 0.80 + 0.20 * Math.sin(root.phase * 6.283) : 1.0
            var layers = [
                {thick: 84, alpha: 0.16},
                {thick: 42, alpha: 0.32},
                {thick: 18, alpha: 0.55},
                {thick: 3, alpha: 0.95}
            ]
            var offsets = [0.0, 0.25, 0.5, 0.75]
            for (var edge = 0; edge < 4; edge++) {
                var colorAt = base + offsets[edge]
                for (var l = 0; l < layers.length; l++) {
                    var t = layers[l].thick
                    var alpha = layers[l].alpha * pulse
                    var grad
                    if (edge === 0) {
                        grad = ctx.createLinearGradient(0, 0, 0, t)
                        grad.addColorStop(0, root.cssColor(colorAt, alpha))
                        grad.addColorStop(1, root.cssColor(colorAt, 0))
                        ctx.fillStyle = grad
                        ctx.fillRect(0, 0, width, t)
                    } else if (edge === 1) {
                        grad = ctx.createLinearGradient(width, 0, width - t, 0)
                        grad.addColorStop(0, root.cssColor(colorAt, alpha))
                        grad.addColorStop(1, root.cssColor(colorAt, 0))
                        ctx.fillStyle = grad
                        ctx.fillRect(width - t, 0, t, height)
                    } else if (edge === 2) {
                        grad = ctx.createLinearGradient(0, height, 0, height - t)
                        grad.addColorStop(0, root.cssColor(colorAt, alpha))
                        grad.addColorStop(1, root.cssColor(colorAt, 0))
                        ctx.fillStyle = grad
                        ctx.fillRect(0, height - t, width, t)
                    } else {
                        grad = ctx.createLinearGradient(0, 0, t, 0)
                        grad.addColorStop(0, root.cssColor(colorAt, alpha))
                        grad.addColorStop(1, root.cssColor(colorAt, 0))
                        ctx.fillStyle = grad
                        ctx.fillRect(0, 0, t, height)
                    }
                }
            }
            // A few soft moving accents at the corners.
            var cornerR = Math.max(120, Math.min(width, height) * 0.14)
            var corners = [[0, 0], [width, 0], [width, height], [0, height]]
            for (var c = 0; c < corners.length; c++) {
                var active = ((root.phase * speed + c * 0.22) % 1 + 1) % 1
                var alpha = 0.28 * (0.35 + 0.65 * Math.abs(Math.sin(active * 3.14159)))
                var cg = ctx.createRadialGradient(corners[c][0], corners[c][1], 0,
                                                   corners[c][0], corners[c][1], cornerR)
                cg.addColorStop(0, root.cssColor(c * 0.25 + base, alpha))
                cg.addColorStop(1, root.cssColor(c * 0.25 + base, 0))
                ctx.fillStyle = cg
                ctx.fillRect(0, 0, width, height)
            }
        }
    }

    Rectangle {
        id: halo
        visible: pill.visible
        anchors.horizontalCenter: pill.horizontalCenter
        anchors.bottom: pill.bottom
        anchors.bottomMargin: -2
        width: pill.width + 4
        height: pill.height + 4
        radius: pill.radius + 2
        color: "transparent"
        border.width: 3
        border.color: root.tint
        opacity: root.waiting ? 0.35 + 0.25 * Math.abs(Math.sin(root.phase * 6.283)) : 0.42
        scale: root.waiting ? 1.02 + 0.025 * Math.sin(root.phase * 6.283) : 1.02
    }

    Rectangle {
        id: pill
        visible: bridge.phrase.length > 0
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 46
        height: 54
        width: Math.min(parent.width - 80, pillRow.implicitWidth + 60)
        radius: 27
        color: "#0c111cf2"
        border.width: 2
        border.color: root.tint
        scale: root.waiting ? 0.985 + 0.015 * Math.sin(root.phase * 6.283) : 1.0

        Rectangle {
            anchors.fill: parent
            anchors.margins: 2
            radius: parent.radius - 2
            color: "transparent"
            border.width: 1
            border.color: "#22ffffff"
        }

        Row {
            id: pillRow
            anchors.centerIn: parent
            spacing: 14

            Canvas {
                id: spinner
                width: 22
                height: 22
                anchors.verticalCenter: parent.verticalCenter
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.clearRect(0, 0, width, height)
                    ctx.lineCap = "round"
                    ctx.lineWidth = 2.8
                    ctx.strokeStyle = root.cssColor(root.phase * 1.2, 1)
                    ctx.beginPath()
                    ctx.arc(width / 2, height / 2, 8, root.phase * 6.283, root.phase * 6.283 + 2.0)
                    ctx.stroke()
                    ctx.strokeStyle = root.cssColor(root.phase * 1.2 + 0.45, 0.75)
                    ctx.beginPath()
                    ctx.arc(width / 2, height / 2, 8, root.phase * 6.283 + Math.PI, root.phase * 6.283 + Math.PI + 1.4)
                    ctx.stroke()
                }
            }

            Text {
                text: bridge.phrase
                color: "#f8fafc"
                font.pixelSize: 15
                font.weight: Font.DemiBold
                anchors.verticalCenter: parent.verticalCenter
                elide: Text.ElideRight
                maximumLineCount: 1
                width: Math.min(implicitWidth, root.width - 340)
            }

            Rectangle {
                visible: bridge.stepText.length > 0
                height: 26
                width: stepLabel.implicitWidth + 20
                radius: 13
                color: "#182235"
                border.width: 1
                border.color: root.tint
                anchors.verticalCenter: parent.verticalCenter

                Text {
                    id: stepLabel
                    text: bridge.stepText
                    color: "#e2e8f0"
                    font.pixelSize: 12
                    font.weight: Font.Medium
                    anchors.centerIn: parent
                }
            }
        }
    }

    Timer {
        interval: 33
        running: root.visible
        repeat: true
        onTriggered: {
            root.phase = (root.phase + 0.014) % 1.0
            glow.requestPaint()
            spinner.requestPaint()
        }
    }

    onVisibleChanged: {
        if (visible) {
            glow.requestPaint()
            spinner.requestPaint()
        }
    }
}
