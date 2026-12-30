#!/bin/zsh
# Switch the Mac's Wi-Fi between the HOME broadband and the phone's MOBILE hotspot (user 2026-12-29).
#   Double-click            -> switches to the other one (toggle)
#   Switch_WiFi.command home     /  mobile  /  status
# Uses the passwords macOS already saved for both networks (Keychain); nothing is stored in this script.
# After the switch it waits for the internet and shows the new public IP.
# macOS hides the Wi-Fi name from scripts, so "which one am I on" is told by the router address (gateway):
# home broadband = 192.168.1.1. Anything else on Wi-Fi = the phone hotspot.

HOME_SSID="Cookie"              # <- home broadband Wi-Fi name (CHECK)
MOBILE_SSID="Cookie Mobile "    # <- phone hotspot name; note: it ends with a SPACE, as saved on this Mac (CHECK)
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
echo "Switching Wi-Fi to: ${target:u} ('$ssid') ..."
networksetup -setairportpower "$IF" on
out="$(networksetup -setairportnetwork "$IF" "$ssid" 2>&1)"
[ -n "$out" ] && echo "$out"
for i in $(seq 1 30); do                      # up to 60 s for the connection
  sleep 2
  [ "$(where)" = "$target" ] && /usr/bin/curl -s -m 4 -o /dev/null https://api.ipify.org && break
done
if [ "$(where)" = "$target" ]; then
  echo "OK - switched."
else
  echo "NOT switched (still: $(where)). Is the phone hotspot on / is the network in range? Try again or pick it in the Wi-Fi menu."
fi
show
# double-clicked: keep the window open a moment
[ -t 0 ] && [ -z "$1" ] && { echo; read -r -t 15 "?Press Enter to close (closes in 15 s)..." _; }
exit 0
