# Shared content for the three Instagram projects

Copied from outside `Excis`, `Instagram_Automation`, and `Instagram_College_Comments` because those projects import these paths at the Claudes root.

| Folder / file | Used by | Purpose |
|---|---|---|
| `nvidia_keys/` | Excis, College Comments, Automation | HeyRoute + NVIDIA key JSON (`heyroute.json`, `keyN.json`) |
| `nvidia keys2/` | `scripts/nvidia_llm.py` | NVIDIA NIM key pool (`key-01.json` …) |
| `keysai/` | Excis, College Comments, nvidia_llm | DeepSeek key (`deepseek_key.json`) |
| `scripts/nvidia_llm.py` | All three | Shared LLM helper |
| `json/email1001.json` | Excis summary email | Gmail app-password profiles |
| `Brevo/Brevo/quizsandeep@gmail.com/mail_config.json` | Automation + College Comments | Brevo mail config |
| `register_runners.py` | Windows `.bat` launchers only | Optional; not required on Mac |

On Mac, run `../setup_mac_links.sh` from this folder’s parent (`Claudes/`) so these appear at the paths the Python code expects (`Claudes/nvidia_keys`, `Claudes/scripts`, etc.).
