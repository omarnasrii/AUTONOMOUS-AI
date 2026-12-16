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

    // Three calm colors at most.
    property var workingColors: [
        [0.29, 0.52, 1.00],
        [0.22, 0.84, 0.98],
        [0.58, 0.42, 0.98]
    ]
    property var calmColors: failed
        ? [[1.0, 0.30, 0.42], [1.0, 0.54, 0.62]]
        : waiting
        ? [[1.0, 0.70, 0.32], [1.0, 0.84, 0.56]]
        : finished
        ? [[0.24, 0.90, 0.66], [0.38, 0.82, 1.0]]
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

    // Top edge only: one smooth gradient with a smooth vertical alpha mask,
    // plus soft elliptical sheens. No stacked bands.
    Canvas {
        id: glow
        anchors.fill: parent
        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            var speed = root.waiting || root.failed || root.finished ? 0.4 : 0.85
            var base = root.phase * speed
            var pulse = root.waiting
                ? 0.86 + 0.14 * Math.sin(root.phase * 6.283)
                : 1.0
            var H = 112

            // Horizontal color gradient, full alpha.
            ctx.globalCompositeOperation = "source-over"
            var col = ctx.createLinearGradient(0, 0, width, 0)
            col.addColorStop(0.0, root.cssColor(base, 1))
            col.addColorStop(0.5, root.cssColor(base + 0.33, 1))
            col.addColorStop(1.0, root.cssColor(base + 0.66, 1))
            ctx.fillStyle = col
            ctx.fillRect(0, 0, width, H)

            // Smooth vertical alpha falloff via destination-in.
            var mask = ctx.createLinearGradient(0, 0, 0, H)
            mask.addColorStop(0.00, "rgba(255,255,255," + (0.82 * pulse) + ")")
            mask.addColorStop(0.08, "rgba(255,255,255," + (0.66 * pulse) + ")")
            mask.addColorStop(0.20, "rgba(255,255,255," + (0.44 * pulse) + ")")
            mask.addColorStop(0.38, "rgba(255,255,255," + (0.24 * pulse) + ")")
            mask.addColorStop(0.60, "rgba(255,255,255," + (0.10 * pulse) + ")")
            mask.addColorStop(0.82, "rgba(255,255,255," + (0.03 * pulse) + ")")
            mask.addColorStop(1.00, "rgba(255,255,255,0)")
            ctx.globalCompositeOperation = "destination-in"
            ctx.fillStyle = mask
            ctx.fillRect(0, 0, width, H)
            ctx.globalCompositeOperation = "source-over"

            // Soft elliptical sheens drift back and forth along the edge.
            var travel = 0.5 + 0.5 * Math.sin(root.phase * 6.283)
            var spans = [
                {pos: travel * width, c: base + 0.15, alpha: 0.36, rx: 320, ry: 54},
                {pos: ((travel + 0.55) % 1) * width, c: base + 0.62, alpha: 0.26, rx: 240, ry: 40}
            ]
            for (var s = 0; s < spans.length; s++) {
                var sp = spans[s]
                ctx.save()
                ctx.translate(sp.pos, 4)
                ctx.scale(1, sp.ry / sp.rx)
                var sg = ctx.createRadialGradient(0, 0, 0, 0, 0, sp.rx)
                sg.addColorStop(0, root.cssColor(sp.c, sp.alpha))
                sg.addColorStop(0.55, root.cssColor(sp.c, sp.alpha * 0.35))
                sg.addColorStop(1, root.cssColor(sp.c, 0))
                ctx.fillStyle = sg
                ctx.beginPath()
                ctx.arc(0, 0, sp.rx, 0, Math.PI * 2)
                ctx.fill()
                ctx.restore()
            }

        }
    }

    // Floating text near the top edge.
    Item {
        id: label
        visible: bridge.phrase.length > 0
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: parent.top
        anchors.topMargin: 30
        width: Math.min(parent.width - 120, mainText.implicitWidth)
        height: mainText.implicitHeight

        property string line: bridge.stepText.length > 0
            ? bridge.phrase + "   ·   " + bridge.stepText
            : bridge.phrase

        Repeater {
            model: [[-2.0, 0], [2.0, 0], [0, -2.0], [0, 2.0], [-1.6, -1.4], [1.6, -1.4], [-1.6, 1.6], [1.6, 1.6], [0, 3.0]]
            Text {
                required property var modelData
                x: modelData[0] + (label.width - width) / 2
                y: modelData[1]
                text: label.line
                color: "#000000"
                opacity: 0.9
                font.pixelSize: 18
                font.weight: Font.Bold
                font.letterSpacing: 0.3
                elide: Text.ElideRight
                maximumLineCount: 1
                width: label.width
                horizontalAlignment: Text.AlignHCenter
            }
        }

        Text {
            id: mainText
            text: label.line
            color: "#ffffff"
            font.pixelSize: 18
            font.weight: Font.Bold
            font.letterSpacing: 0.3
            elide: Text.ElideRight
            maximumLineCount: 1
            width: Math.min(implicitWidth, root.width - 120)
            horizontalAlignment: Text.AlignHCenter
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.top: parent.top
        }
    }

    Timer {
        interval: 33
        running: root.visible
        repeat: true
        onTriggered: {
            root.phase = (root.phase + 0.0024) % 1.0
            glow.requestPaint()
        }
    }

    onVisibleChanged: {
        if (visible) {
            glow.requestPaint()
        }
    }
}
