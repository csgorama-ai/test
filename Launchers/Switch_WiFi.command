#!/bin/zsh
# Switch the Mac's Wi-Fi between the HOME broadband and the phone's MOBILE hotspot (user 2026-12-29).
#   Double-click            -> switches to the other one (toggle)
#   Switch_WiFi.command home     /  mobile  /  status
# Joins through ~/Applications/WiFiSwitch.app with the passwords in ~/.wifi_passwords/ (owner-only files,
# not on the Seagate, not in GitHub); nothing is stored in this script.
# After the switch it waits for the internet and shows the new public IP.
# Exit code: 0 = on the wanted network with internet, 1 = not switched (e.g. the hotspot is off / not found).
# Used by the Campus Script launcher (start: mobile, end: home).
# macOS hides the Wi-Fi name from scripts, so "which one am I on" is told by the router address (gateway):
# home broadband = 192.168.1.1. Anything else on Wi-Fi = the phone hotspot.

HOME_SSID="Misty_5G"            # home broadband (user 2026-12-29)
MOBILE_SSID="Cookie"            # phone hotspot (user 2026-12-29)
HOME_GATEWAY="192.168.1.1"
IF="$(networksetup -listallhardwareports | awk '/Wi-Fi/{getline; print $2}')"; IF="${IF:-en0}"

gateway() { route -n get default 2>/dev/null | awk '/gateway:/{print $2}'; }
public_ip() { /usr/bin/curl -s -m 8 https://api.ipify.org || echo "?"; }
where() {
  local g; g="$(gateway)"
  if [ -z "$g" ]; then echo "none"; elif [ "$g" = "$HOME_GATEWAY" ]; then echo "home"; else echo "mobile"; fi
}
show() {
  local w; w="$(where)"
  echo "Now on: $( [ "$w" = home ] && echo "HOME broadband" || { [ "$w" = mobile ] && echo "MOBILE hotspot" || echo "no network"; } )  (router $(gateway))"
  echo "Public IP: $(public_ip)"
}

target="${1:-toggle}"
case "$target" in
  status) show; exit 0 ;;
  toggle) [ "$(where)" = "home" ] && target=mobile || target=home ;;
  home|mobile) ;;
  *) echo "Usage: $0 [home|mobile|status]"; exit 2 ;;
esac

if [ -f /Volumes/Seagate/Launchers/MOBILE_DATA_RUN.flag ] && [ "$target" = home ]; then
  echo "NOTE: a mobile-data run (e.g. the Campus Script) is still marked as running."
fi
ssid="$HOME_SSID"; [ "$target" = mobile ] && ssid="$MOBILE_SSID"
if [ "$(where)" = "$target" ] && /usr/bin/curl -s -m 6 -o /dev/null https://api.ipify.org; then   # 2026-12-29
  echo "Already on ${target:u} ('$ssid') - nothing to switch."; show; exit 0
fi
echo "Switching Wi-Fi to: ${target:u} ('$ssid') ..."
networksetup -setairportpower "$IF" on
# 2026-12-29: switched through ~/Applications/WiFiSwitch.app (it has the Location permission macOS needs to see Wi-Fi
# names, and joins with the password in ~/.wifi_passwords/<name>.txt - macOS gives the saved one to no script).
APP="$HOME/Applications/WiFiSwitch.app"
res="$(mktemp -t wifiswitch)"
if [ -d "$APP" ]; then
  open -W -n "$APP" --args "$ssid" "$res" cw-only
  out="$(tail -n +2 "$res" 2>/dev/null)"
else
  out="$(networksetup -setairportnetwork "$IF" "$ssid" 2>&1)"
fi
rm -f "$res"
[ -n "$out" ] && echo "$out"
if print -r -- "$out" | grep -q "Could not find network" && ipconfig getsummary "$IF" 2>/dev/null | grep -q "<redacted>"; then
  # 2026-12-29: macOS hides Wi-Fi names from Terminal without Location permission - the network cannot be found
  echo "macOS hides the Wi-Fi names from Terminal. Allow it once:"
  echo "  /Volumes/Seagate/Launchers/wifi_location_permission/request_location   (then click Allow)"
  echo "  or System Settings > Privacy & Security > Location Services > Terminal = on"
fi
for i in $(seq 1 30); do                      # up to 60 s for the connection
  sleep 2
  [ "$(where)" = "$target" ] && /usr/bin/curl -s -m 4 -o /dev/null https://api.ipify.org && break
done
rc=0
if [ "$(where)" = "$target" ] && /usr/bin/curl -s -m 6 -o /dev/null https://api.ipify.org; then
  echo "OK - switched."
else
  echo "NOT switched (now: $(where)). Is the phone hotspot on / is the network in range? Try again or pick it in the Wi-Fi menu."
  rc=1
fi
show
# double-clicked: keep the window open a moment
[ -t 0 ] && [ -z "$1" ] && { echo; read -r -t 15 "?Press Enter to close (closes in 15 s)..." _; }
exit $rc
