import ARKit
import SwiftUI

/// The app's one screen: where Wisp is, the switch, and how tracking is going.
struct TrackingView: View {
    @Environment(Tracker.self) private var tracker
    @AppStorage("server") private var server = ""
    @AppStorage("code") private var code = ""
    @FocusState private var typing: Bool

    private var ready: Bool {
        Tracker.endpoint(for: server) != nil && !code.trimmingCharacters(in: .whitespaces).isEmpty
    }

    var body: some View {
        VStack(spacing: 0) {
            WispHeader()
            ScrollView {
                VStack(alignment: .leading, spacing: Compact.gap) {
                    fields
                    Text("Both are shown on Wisp's Router survey page when it is started with --phone.")
                        .hint()
                    BlackButton(title: tracker.running ? "Stop" : "Start", ready: tracker.running || ready) {
                        typing = false
                        if tracker.running { tracker.stop() } else { tracker.start(server: server, code: code) }
                    }
                    if let failure = tracker.failure {
                        Text(failureText(failure))
                            .compactRow()
                            .whiteBox()
                    }
                    if tracker.running { status }
                    Text("Fix the phone to the Mac with its camera uncovered, and keep this screen open while you walk.")
                        .hint()
                }
                .padding(Compact.margin)
            }
            .scrollDismissesKeyboard(.immediately)
        }
        .background(Wisp.background.ignoresSafeArea())
    }

    private var fields: some View {
        VStack(spacing: 0) {
            HStack {
                Text("Server").foregroundStyle(.secondary)
                TextField(text: $server, prompt: Text(verbatim: "192.168.0.5:8767")) { Text("Server") }
                    .keyboardType(.numbersAndPunctuation)
            }
            .compactRow()
            Divider().padding(.leading, Compact.inset)
            HStack {
                Text("Pairing code").foregroundStyle(.secondary)
                TextField(text: $code, prompt: Text(verbatim: "abcd2345")) { Text("Pairing code") }
                    .keyboardType(.asciiCapable)
            }
            .compactRow()
        }
        .multilineTextAlignment(.trailing)
        .monospaced()
        .textInputAutocapitalization(.never)
        .autocorrectionDisabled()
        .focused($typing)
        .whiteBox()
        // Where Wisp is cannot change under a run.
        .disabled(tracker.running)
        .opacity(tracker.running ? 0.5 : 1)
    }

    private var status: some View {
        VStack(alignment: .leading, spacing: Compact.gap) {
            VStack(spacing: 0) {
                row("Connection", Text(linkText))
                Divider().padding(.leading, Compact.inset)
                row("Tracking", Text(trackingText))
                Divider().padding(.leading, Compact.inset)
                row("Position", positionText)
            }
            .whiteBox()
            if tracker.link == .sending, !tracker.aligned {
                Text("On the survey page, enter where the Mac is now, face the top of the map, then click Align phone.")
                    .hint()
            }
        }
    }

    private func row(_ label: LocalizedStringKey, _ value: Text) -> some View {
        HStack {
            Text(label).foregroundStyle(.secondary)
            Spacer(minLength: 8)
            value.multilineTextAlignment(.trailing)
        }
        .compactRow()
    }

    private var linkText: LocalizedStringKey {
        switch tracker.link {
        case .idle: "Not started"
        case .connecting: "Connecting…"
        case .sending: "Sending"
        case .refused: "Wrong pairing code"
        case .throttled: "Too many wrong codes. Wait a minute."
        case .unreachable: "Cannot reach Wisp"
        }
    }

    private var trackingText: LocalizedStringKey {
        switch (tracker.quality, tracker.reason) {
        case (.normal, _): "Good"
        case (.none, _): "Unavailable"
        case (.limited, .initializing): "Starting up…"
        case (.limited, .excessiveMotion): "Moving too fast"
        case (.limited, .insufficientFeatures): "Not enough detail in view"
        case (.limited, .relocalizing): "Recovering…"
        case (.limited, _): "Limited"
        }
    }

    /// X, Y and Z on the survey's map, in metres, once the phone is aligned.
    private var positionText: Text {
        guard tracker.aligned else { return Text("Not aligned yet") }
        guard let p = tracker.position, p.count == 3 else { return Text(verbatim: "—") }
        return Text(verbatim: p.map { String(format: "%.1f", $0) }.joined(separator: " / ")).monospaced()
    }

    private func failureText(_ failure: Tracker.Failure) -> LocalizedStringKey {
        switch failure {
        case .unsupported: "This device cannot track its position."
        case .camera: "Allow camera access for Wisp in Settings, then start again."
        case .other: "Tracking stopped. Start again."
        }
    }
}

private extension Text {
    /// Said quietly under a box, as far in as what the box holds.
    func hint() -> some View {
        font(Compact.small)
            .foregroundStyle(.secondary)
            .padding(.horizontal, Compact.inset)
            .frame(maxWidth: .infinity, alignment: .leading)
    }
}
