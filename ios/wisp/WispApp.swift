import SwiftUI

@main
struct WispApp: App {
    @State private var tracker = Tracker()

    var body: some Scene {
        WindowGroup {
            TrackingView()
                .environment(tracker)
                .wispLook()
        }
    }
}
