# Wi-Fi switching (home broadband Misty_5G <-> phone hotspot Cookie), 2026-12-29

Why an app: macOS 14.4+ shows Wi-Fi names only to apps with Location permission (Terminal sees `<redacted>`,
`networksetup` says "Could not find network"), and macOS gives the saved Wi-Fi passwords to no script (error -3900).

- `~/Applications/WiFiSwitch.app` (built from `WiFiSwitch.swift` here; ad-hoc signed; on the Mac SSD because the
  Seagate cannot hold a signed app). Location permission given by Sandeep on 29 Dec. It scans for the name and joins
  with CoreWLAN, password from `~/.wifi_passwords/<name>.txt` (owner-only files, not on the Seagate, not in GitHub;
  the password is never on a command line or in a log). Usage: `open -W -n ~/Applications/WiFiSwitch.app --args <name> <result file> cw-only`
- `/Volumes/Seagate/Launchers/Switch_WiFi.command [home|mobile|status]` uses the app (double-click = toggle).
- Campus Script: `Run_Campus_Script_OnDemand.command` switches to Cookie at the start and back to Misty_5G at the end
  (`CAMPUS_DRY_RUN=1` = only the two switches + Telegrams, no searches).
- Rebuild (after changing the Swift file): `swiftc -O WiFiSwitch.swift -o ~/Applications/WiFiSwitch.app/Contents/MacOS/WiFiSwitch`,
  then `xattr -cr` + `codesign --force --deep -s -` on the app. macOS may ask for Location again: Allow.
- A new Wi-Fi password: edit the file in `~/.wifi_passwords/`.
- Tested 29 Dec 20:14-20:22: Cookie (router 172.23.97.103, IP 27.59.108.11) and back to Misty_5G (192.168.1.1,
  IP 103.133.159.156), both directions twice; Campus dry run with both Telegrams.
