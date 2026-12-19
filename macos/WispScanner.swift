import AppKit
import CoreLocation
import CoreWLAN

// Opening the bundle itself should never ask for permission or initiate a scan.
guard CommandLine.arguments.dropFirst().first == "--scan" else { exit(0) }
let interfaceName = CommandLine.arguments.dropFirst(2).first

func finish(_ response: [String: Any]) -> Never {
    guard let data = try? JSONSerialization.data(withJSONObject: response) else { exit(1) }
    FileHandle.standardOutput.write(data)
    exit(0)
}

func scanOnce() {
    let client = CWWiFiClient.shared()
    guard let adapter = client.interface(withName: interfaceName), adapter.powerOn() else {
        finish(["error": "Wi-Fi is off or the interface is unavailable."])
    }
    do {
        let networks = try adapter.scanForNetworks(withName: nil)
        let rows: [[String: Any]] = networks.map {
            ["id": $0.bssid ?? "", "name": $0.ssid ?? "",
             "rssi": $0.rssiValue, "channel": $0.wlanChannel?.channelNumber ?? 0]
        }
        finish(["networks": rows])
    } catch {
        finish(["error": "CoreWLAN scan failed. Check Wi-Fi and try again."])
    }
}

final class Scanner: NSObject, NSApplicationDelegate, CLLocationManagerDelegate {
    private let manager = CLLocationManager()
    private var requested = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        manager.delegate = self
        locationManagerDidChangeAuthorization(manager)
    }

    func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        switch manager.authorizationStatus {
        case .notDetermined:
            guard !requested else { return }
            requested = true
            if #available(macOS 14, *) {
                NSApp.activate()
            } else {
                NSApp.activate(ignoringOtherApps: true)
            }
            // Only check authorization. Never start a location update.
            manager.requestWhenInUseAuthorization()
            DispatchQueue.main.asyncAfter(deadline: .now() + 40) {
                if manager.authorizationStatus == .notDetermined { finish(["error": "permission"]) }
            }
        case .authorizedAlways:
            manager.delegate = nil
            DispatchQueue.main.asyncAfter(deadline: .now() + 15) {
                finish(["error": "Wi-Fi scan timed out."])
            }
            DispatchQueue.global().async { scanOnce() }
        default:
            finish(["error": "permission"])
        }
    }
}

let app = NSApplication.shared
let scanner = Scanner()
app.delegate = scanner
app.run()
