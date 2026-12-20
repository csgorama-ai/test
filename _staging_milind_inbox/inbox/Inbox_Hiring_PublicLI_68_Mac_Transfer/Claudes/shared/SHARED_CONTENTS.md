# Shared content for Inbox Hiring Emailer PublicLI_68

Copied from outside `LinkedIn_Inbox_Hiring_Emailer_PublicLI_68` because that project
imports Claudes-root paths and the archived Hiring Post Emailer modules.

| Path under shared/ | Purpose |
|---|---|
| `keysai/deepseek_key.json` | DeepSeek API key (primary AI) |
| `nvidia_keys/` | HeyRoute + NVIDIA fallback keys |
| `nvidia keys2/` | NVIDIA NIM pool used by `scripts/nvidia_llm.py` |
| `scripts/nvidia_llm.py` | Shared LLM helper |
| `Job_Application_FAQs/email_config729.json` | Gmail app-password JSON (jainsandeep729) |
| `Job_Application_FAQs/Profile Sandeep Sep26.docx` | CV attachment source |
| `Brevo/Brevo/quizsandeep@gmail.com/mail_config.json` | Brevo SMTP for multi-email posts |
| `_archived_hiring_emailers/LinkedIn_Hiring_Post_Emailer/` | Zhiring_* modules + hiring settings/DB |
| `_archived_hiring_emailers/LinkedIn_Hiring_Post_Emailer_Sandeep/` | Required sibling root (import probe) |
| `LinkedIn_JobsAutomation/config/*.json` | Inclusion/exclusion keyword lists |
| `ntfy_notifier.py` | Optional run notifications |

On Mac, run `../setup_mac_links.sh` from `Claudes/` so these appear at the paths
the Python code expects.
