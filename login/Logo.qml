import QtQuick

// Neon Foundry: the lattice in place of the Omarchy wordmark, on the boot
// splash, the login screen and the startup cover. It replaces Omarchy's
// ui/Logo.qml, and nothing else changes: Splash.qml still draws the lock, the
// password field and the
// progress bar, and still lays this item out as the wordmark's box, centred,
// with the field 40px under it.
//
// The lattice sits on the bottom of that box, so the field keeps its place
// under it. It is drawn at the image's own size in scaled pixels, as Plymouth
// drew logo.png, so a 2x display doubles it, without smoothing, so its blocks
// stay sharp. `color` is the theme's accent, which Splash.qml sets; the
// lattice keeps its own colours, as it always has.
Item {
  id: logo

  property color color

  Image {
    anchors.horizontalCenter: parent.horizontalCenter
    anchors.bottom: parent.bottom
    source: Qt.resolvedUrl("logo.png")
    smooth: false
  }
}
