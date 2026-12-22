import ARKit
import Observation
import SwiftUI

/// Follows the phone with ARKit and posts where it is to Wisp on the Mac.
///
/// ARKit's frame has Y up and its origin where the session began. Wisp maps
/// that onto the survey's coordinates once the phone is aligned on the survey
/// page, and answers each post with the position in those coordinates.
@Observable
@MainActor
final class Tracker: NSObject, ARSessionDelegate {
    enum Link: Equatable {
        case idle, connecting, sending, refused, throttled, unreachable
    }

    enum Quality: String {
        case normal, limited, none
    }

    enum Failure {
        case unsupported, camera, other
    }

    private(set) var running = false
    private(set) var link = Link.idle
    private(set) var quality = Quality.none
    /// Why tracking is limited, where ARKit says.
    private(set) var reason: ARCamera.TrackingState.Reason?
    /// Whether Wisp has been told where the phone is on the survey's map.
    private(set) var aligned = false
    /// The position in the survey's coordinates, in metres: X, Y, Z.
    private(set) var position: [Double]?
    private(set) var failure: Failure?

    private let session = ARSession()
    /// Names one run of ARKit: a new run has a new origin, and Wisp then asks
    /// for the phone to be aligned again.
    private var sessionID = ""
    private var endpoint: URL?
    private var code = ""
    private var lastPost = Date.distantPast
    private var posting = false

    /// Posts a second. The survey page reads the position a little slower.
    private static let rate = 5.0

    override init() {
        super.init()
        session.delegate = self
    }

    /// The address as typed ("192.168.0.5:8767"), made into where posts go.
    static func endpoint(for server: String) -> URL? {
        let text = server.trimmingCharacters(in: .whitespaces)
        guard !text.isEmpty else { return nil }
        let full = text.contains("://") ? text : "http://" + text
        guard let url = URL(string: full), url.host != nil else { return nil }
        return url.appending(path: "api/position")
    }

    func start(server: String, code: String) {
        guard let endpoint = Self.endpoint(for: server) else { return }
        guard ARWorldTrackingConfiguration.isSupported else {
            failure = .unsupported
            return
        }
        self.endpoint = endpoint
        self.code = code.trimmingCharacters(in: .whitespaces).lowercased()
        failure = nil
        link = .connecting
        running = true
        // The screen stays on: ARKit stops when the app is not in front.
        UIApplication.shared.isIdleTimerDisabled = true
        run()
    }

    func stop() {
        session.pause()
        running = false
        link = .idle
        quality = .none
        reason = nil
        aligned = false
        position = nil
        UIApplication.shared.isIdleTimerDisabled = false
    }

    /// Begins tracking from scratch, where the phone is now.
    private func run() {
        sessionID = UUID().uuidString
        let configuration = ARWorldTrackingConfiguration()
        configuration.worldAlignment = .gravity
        session.run(configuration, options: [.resetTracking, .removeExistingAnchors])
    }

    /// Which way the phone is carried, clockwise from ARKit's −Z seen from
    /// above: the way the camera looks, or, where that is nearly straight up
    /// or down (the phone lying flat), the way its top edge points.
    private static func heading(of transform: simd_float4x4) -> Float {
        let forward = -transform.columns.2
        let top = -transform.columns.0
        let facing = hypot(forward.x, forward.z) >= 0.5 ? forward : top
        return atan2(facing.x, -facing.z)
    }

    private func received(_ transform: simd_float4x4, _ state: ARCamera.TrackingState) {
        guard running else { return }
        switch state {
        case .normal: (quality, reason) = (.normal, nil)
        case .limited(let why): (quality, reason) = (.limited, why)
        case .notAvailable: (quality, reason) = (.none, nil)
        }
        let now = Date()
        guard !posting, now.timeIntervalSince(lastPost) >= 1 / Self.rate, let endpoint else { return }
        lastPost = now
        posting = true

        let at = transform.columns.3
        let body: [String: Any] = [
            "x": Double(at.x), "y": Double(at.y), "z": Double(at.z),
            "heading": Double(Self.heading(of: transform)),
            "tracking": quality.rawValue,
            "session": sessionID,
        ]
        var request = URLRequest(url: endpoint, timeoutInterval: 2)
        request.httpMethod = "POST"
        request.setValue("Bearer \(code)", forHTTPHeaderField: "Authorization")
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try? JSONSerialization.data(withJSONObject: body)
        let sent = sessionID
        Task {
            let result = try? await URLSession.shared.data(for: request)
            posting = false
            // An answer to a run that has ended says nothing about this one.
            guard running, sent == sessionID else { return }
            answered(result)
        }
    }

    private func answered(_ result: (Data, URLResponse)?) {
        guard let (data, response) = result, let status = (response as? HTTPURLResponse)?.statusCode else {
            (link, aligned, position) = (.unreachable, false, nil)
            return
        }
        switch status {
        case 200:
            let answer = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
            link = .sending
            aligned = answer?["aligned"] as? Bool ?? false
            position = (answer?["position"] as? [NSNumber])?.map(\.doubleValue)
        case 401: (link, aligned, position) = (.refused, false, nil)
        case 429: (link, aligned, position) = (.throttled, false, nil)
        default: (link, aligned, position) = (.unreachable, false, nil)
        }
    }

    // ARKit calls these on the main queue.

    nonisolated func session(_ session: ARSession, didUpdate frame: ARFrame) {
        let transform = frame.camera.transform
        let state = frame.camera.trackingState
        MainActor.assumeIsolated { received(transform, state) }
    }

    nonisolated func sessionWasInterrupted(_ session: ARSession) {
        MainActor.assumeIsolated {
            quality = .none
            reason = nil
            position = nil
        }
    }

    /// Back in front after being away: ARKit may not know where it is any
    /// more, so it starts again and Wisp asks for a new alignment.
    nonisolated func sessionInterruptionEnded(_ session: ARSession) {
        MainActor.assumeIsolated {
            if running { run() }
        }
    }

    nonisolated func session(_ session: ARSession, didFailWithError error: Error) {
        let camera = (error as? ARError)?.code == .cameraUnauthorized
        MainActor.assumeIsolated {
            stop()
            failure = camera ? .camera : .other
        }
    }
}
