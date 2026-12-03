import AppKit

class Delegate: NSObject, NSSharingServiceDelegate {
    func sharingService(_ s: NSSharingService, didShareItems items: [Any]) { print("shared"); exit(0) }
    func sharingService(_ s: NSSharingService, didFailToShareItems items: [Any], error: Error) { print("failed: \(error.localizedDescription)"); exit(1) }
}
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let url = URL(fileURLWithPath: CommandLine.arguments[1])
guard let service = NSSharingService(named: .sendViaAirDrop), service.canPerform(withItems: [url]) else { print("airdrop not available"); exit(2) }
let delegate = Delegate()
service.delegate = delegate
service.perform(withItems: [url])
app.activate(ignoringOtherApps: true)
DispatchQueue.main.asyncAfter(deadline: .now() + 300) { print("timeout"); exit(3) }
app.run()
