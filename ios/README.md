Wisp for iPhone
===============

A small companion to Wisp's router survey. Fixed to the Mac, the phone follows
its own movement with ARKit and posts where it is to Wisp several times a
second, so a station's X, Y and Z need not be measured and typed.

    ios/wisp.xcodeproj         open in Xcode 16 or later; runs on iOS 17 or later
    ios/wisp/WispApp.swift     the app
    ios/wisp/Tracker.swift     ARKit tracking, and the posts to Wisp
    ios/wisp/TrackingView.swift  the one screen
    ios/wisp/Style.swift       the look: black on white, compact, as rab and stash
    ios/wisp/Localizable.xcstrings   English, Chinese, Japanese
    ios/build.sh               build it: for the simulator, or `./build.sh device` for an iPhone
    ios/deploy.sh              build, install on a connected iPhone and open it
    ios/emulate.sh             build and run it in the simulator (no camera: nothing is tracked)


Using it
--------

1. On the Mac, start Wisp with `--phone` and start a survey. The survey page
   shows a server address and a pairing code.
2. In the app, enter both and tap **Start**. Allow the camera and the local
   network when asked.
3. On the survey page, enter where the Mac is, face the top of the map and
   click **Align phone**. The app then shows the position in the survey's
   coordinates, and the page follows it.

Keep the app in front and the camera uncovered while walking. The screen stays
on while it runs. After the app has been in the background tracking starts
again, and the page asks for a new alignment.

See [Router Survey](../docs/30_Router%20Survey.md) for the survey itself.


What is sent
------------

Only numbers, to the address entered, over plain HTTP on the local network:

    POST /api/position
    Authorization: Bearer <pairing code>

    {"x": 0.42, "y": 0.03, "z": -1.20, "heading": 0.1, "tracking": "normal", "session": "<uuid>"}

`x`, `y`, `z` are metres in ARKit's frame (Y up, origin where tracking began).
`heading` is the way the phone is carried, in radians clockwise from ARKit's −Z
seen from above: the way the camera looks, or the way the phone's top edge
points when it lies flat. `tracking` is `normal`, `limited` or `none`.
`session` changes whenever tracking starts again. Wisp answers with whether the
phone is aligned and, if so, its position on the survey's map. No picture
leaves the phone.


Building
--------

    ios/deploy.sh                build, install on the connected iPhone, open it
    ios/build.sh [sim|device]    only build, into ios/build/

For an iPhone the app is signed with the team of the Apple Development
certificate in the keychain (`DEVELOPMENT_TEAM=<id>` picks another), and the
phone has to be paired, unlocked and in Developer Mode. Or open
`ios/wisp.xcodeproj`, set your team under Signing & Capabilities, and run from
Xcode.
