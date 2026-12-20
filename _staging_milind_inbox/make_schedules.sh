#!/bin/zsh
# One-off: helper .command files + launchd plists for Milind Naukri (15:30) and Inbox Hiring (16:30).
H=/Users/sandeepjain/Downloads/Claudes/helper_scripts
LA=/Users/sandeepjain/Library/LaunchAgents

cat > "$H/naukri_scheduled_milind.command" <<'EOF'
#!/bin/zsh
# Started by launchd via Terminal (Terminal has access to the Seagate disk; background jobs do not).
/bin/zsh /Volumes/Seagate/Launchers/scheduled_naukri.sh milind
exit $?
EOF

cat > "$H/inbox_hiring_scheduled_daily1630.command" <<'EOF'
#!/bin/zsh
# Started by launchd via Terminal (Terminal has access to the Seagate disk; background jobs do not).
/bin/zsh /Volumes/Seagate/Launchers/scheduled_inbox_hiring.sh
exit $?
EOF
chmod +x "$H/naukri_scheduled_milind.command" "$H/inbox_hiring_scheduled_daily1630.command"
chmod +x /Volumes/Seagate/Launchers/scheduled_inbox_hiring.sh /Volumes/Seagate/Claudes/Milind_62/launchers/Naukri_AutoApplyJobs_Firefox_Milind_62.command

make_plist() {  # $1 label  $2 command file  $3 hour  $4 minute  $5 log name
  sed -e "s#com.sandeep.naukri.gomathy.daily1030#$1#" \
      -e "s#/Users/sandeepjain/Downloads/Claudes/helper_scripts/naukri_scheduled_gomathy.command#$2#" \
      -e "s#naukri_gomathy_launchd#$5#g" \
      "$LA/com.sandeep.naukri.gomathy.daily1030.plist" > "$LA/$1.plist"
  /usr/libexec/PlistBuddy -c "Set :StartCalendarInterval:Hour $3" -c "Set :StartCalendarInterval:Minute $4" "$LA/$1.plist"
  plutil -lint "$LA/$1.plist"
  launchctl bootout "gui/$(id -u)/$1" 2>/dev/null
  launchctl bootstrap "gui/$(id -u)" "$LA/$1.plist" && echo "loaded $1"
}
make_plist com.sandeep.naukri.milind.daily1530 "$H/naukri_scheduled_milind.command" 15 30 naukri_milind_launchd
make_plist com.sandeep.inbox.hiring.daily1630 "$H/inbox_hiring_scheduled_daily1630.command" 16 30 inbox_hiring_launchd
