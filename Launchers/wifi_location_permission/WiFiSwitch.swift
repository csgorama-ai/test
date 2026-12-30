// 2026-12-29: tiny app that switches the Wi-Fi (macOS 14.4+ shows Wi-Fi names only to apps with Location
// permission; a plain Terminal command cannot even ask for it).
// Usage (from a script):  open -W -n WiFiSwitch.app --args <SSID> <result file>
// First run: macOS asks "WiFiSwitch would like to use your location" -> Allow (once).
// It then runs `networksetup -setairportnetwork en0 <SSID>` (password from the Mac's saved Wi-Fi networks) and
// writes "rc=<n>" plus networksetup's message to the result file.
import CoreLocation
import CoreWLAN
import Foundation

let args = CommandLine.arguments
let ssid = args.count > 1 ? args[1] : ""
let resultFile = args.count > 2 ? args[2] : "/tmp/wifiswitch_result.txt"

func finish(_ rc: Int32, _ msg: String) -> Never {
    try? "rc=\(rc)\n\(msg)\n".write(toFile: resultFile, atomically: true, encoding: .utf8)
    exit(rc)
}

func switchNow() -> Never {
    if ssid.isEmpty { finish(0, "permission check only - no network given") }
    // 2026-12-29: macOS does not give the saved Wi-Fi password to scripts (-3900), so the password comes from
    // ~/.wifi_passwords/<SSID>.txt (owner-only file, never in a log). Join with CoreWLAN (in this process: the
    // password never appears in a command line).
    let pwFile = NSHomeDirectory() + "/.wifi_passwords/" + ssid + ".txt"
    let pw = (try? String(contentsOfFile: pwFile, encoding: .utf8))?.trimmingCharacters(in: .whitespacesAndNewlines)
    guard let iface = CWWiFiClient.shared().interface() else { finish(9, "no Wi-Fi interface") }
    var nets = Set<CWNetwork>()
    for attempt in 1...3 {                                   // the phone hotspot can take a few seconds to show up
        if let n = try? iface.scanForNetworks(withName: ssid), !n.isEmpty { nets = n; break }
        if attempt < 3 { Thread.sleep(forTimeInterval: 5) }
    }
    guard let net = nets.max(by: { $0.rssiValue < $1.rssiValue }) else { finish(7, "\(ssid) not found in the Wi-Fi scan (is it switched on / in range?)") }
    do {
        try iface.associate(to: net, password: (pw?.isEmpty == false) ? pw : nil)
        finish(0, "joined \(ssid)" + ((pw?.isEmpty == false) ? " (password from ~/.wifi_passwords)" : " (no password file)"))
    } catch {
        let e = error as NSError
        if args.count > 3 && args[3] == "cw-only" { finish(6, "join failed: \(e.code) \(e.localizedDescription)") }
        FileHandle.standardError.write("CoreWLAN join failed: \(e.code) - trying networksetup\n".data(using: .utf8)!)
    }
    let p = Process()
    p.executableURL = URL(fileURLWithPath: "/usr/sbin/networksetup")
    p.arguments = ["-setairportnetwork", "en0", ssid]
    let pipe = Pipe(); p.standardOutput = pipe; p.standardError = pipe
    do { try p.run() } catch { finish(3, "networksetup could not start: \(error)") }
    p.waitUntilExit()
    let out = String(data: pipe.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
    finish(out.isEmpty ? 0 : 1, out.trimmingCharacters(in: .whitespacesAndNewlines))
}

final class Delegate: NSObject, CLLocationManagerDelegate {
    func locationManagerDidChangeAuthorization(_ m: CLLocationManager) {
        switch m.authorizationStatus {
        case .authorizedAlways, .authorized: switchNow()
        case .denied, .restricted:
            finish(4, "Location is DENIED for WiFiSwitch: System Settings > Privacy & Security > Location Services > WiFiSwitch = on")
        default: break                                   // waiting for the user's answer
        }
    }
}

let manager = CLLocationManager()
let delegate = Delegate()
manager.delegate = delegate
manager.requestAlwaysAuthorization()
RunLoop.main.run(until: Date().addingTimeInterval(120))
finish(5, "no answer to the Location question within 2 minutes")
