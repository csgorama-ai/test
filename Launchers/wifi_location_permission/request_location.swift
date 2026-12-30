// 2026-12-29: macOS (14.4+) hides Wi-Fi names from Terminal unless Terminal has Location permission, so
// `networksetup -setairportnetwork en0 Cookie` says "Could not find network". Run this ONCE from Terminal:
// macOS asks "Terminal would like to use your location" -> Allow. After that Switch_WiFi.command sees the names.
import CoreLocation
import Foundation

final class Delegate: NSObject, CLLocationManagerDelegate {
    func locationManagerDidChangeAuthorization(_ m: CLLocationManager) {
        switch m.authorizationStatus {
        case .authorizedAlways, .authorized:
            print("OK - Terminal may now see Wi-Fi names. You can close this window."); exit(0)
        case .denied, .restricted:
            print("Location is DENIED for Terminal. Turn it on in System Settings > Privacy & Security > Location Services > Terminal."); exit(1)
        default:
            print("Waiting for your answer in the macOS pop-up ...")
        }
    }
}

let manager = CLLocationManager()
let delegate = Delegate()
manager.delegate = delegate
if !CLLocationManager.locationServicesEnabled() {
    print("Location Services are OFF for the whole Mac. Turn them on in System Settings > Privacy & Security > Location Services, then run this again.")
    exit(1)
}
manager.requestAlwaysAuthorization()
manager.startUpdatingLocation()
RunLoop.main.run(until: Date().addingTimeInterval(120))
print("No answer within 2 minutes. Run it again, or allow Terminal in System Settings > Privacy & Security > Location Services.")
exit(2)
