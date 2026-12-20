# shared/ — copied into this project for Mac transfer

These were previously outside this folder (`E:\Claudes\...`). Scripts and `config.json` still have old absolute Windows paths; retarget them on Mac to these local copies.

## Contents

- `ntfy_notifier.py` — push notifications to ntfy topic `Internsafar_Progress`
- `keysai/` — DeepSeek / API key JSONs (gitignored; include when zipping for Mac)
- `nvidia_keys/` — NVIDIA NIM key JSONs + `heyroute.json` (gitignored; include when zipping for Mac)
- `Brevo/Brevo/quizsandeep@gmail.com/mail_config.json` — Brevo/SMTP config from `config.json` `brevo_config_path` (gitignored; secrets; include when zipping for Mac). Note: current `report_email.py` is a no-op.
- `Mumbai_Colleges_RCS/Launchers/register_runners.py` (+ `runners_config.json`) — referenced by some Windows `.bat` files for daily-suite registration; not required to post tweets on Mac

## Source → shared map

| Original Windows path | Copy under this project |
|----------------------|-------------------------|
| `E:\Claudes\ntfy_notifier.py` | `shared/ntfy_notifier.py` |
| `E:\Claudes\keysai\` | `shared/keysai/` |
| `E:\Claudes\nvidia_keys\` | `shared/nvidia_keys/` |
| `E:\Claudes\Brevo\Brevo\quizsandeep@gmail.com\mail_config.json` | `shared/Brevo/Brevo/quizsandeep@gmail.com/mail_config.json` |
| `E:\Claudes\Mumbai_Colleges_RCS\Launchers\register_runners.py` | `shared/Mumbai_Colleges_RCS/Launchers/register_runners.py` |
