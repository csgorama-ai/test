"""Chrome DNS workaround for the home router (2026-12-09): it intermittently fails to resolve some ATS
hosts (recruiting.ultipro.com, myjobs.adp.com ...). Each host is looked up via 1.1.1.1 / 8.8.8.8 and
passed to Chrome as --host-resolver-rules, so the browser no longer depends on the router's DNS.

Usage: b = p.chromium.launch(..., args=chrome_dns_args(ADP_HOSTS))
"""
from __future__ import annotations

import re
import subprocess

ADP_HOSTS = ["myjobs.adp.com", "recruiting.adp.com", "my.adp.com", "synerg.adp.com", "online.adp.com",
             "workforcenow.adp.com", "accounts.adp.com"]
UKG_HOSTS = ["recruiting.ultipro.com", "recruiting2.ultipro.com", "recruiting.ultipro.ca"]


def _lookup(host: str) -> str | None:
    for server in ("1.1.1.1", "8.8.8.8"):
        try:
            out = subprocess.run(["dig", "+short", "+time=3", "+tries=1", host, f"@{server}"],
                                 capture_output=True, text=True, timeout=10).stdout.split()
        except Exception:
            continue
        ips = [x for x in out if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", x)]
        if ips:
            return ips[-1]
    return None


def chrome_dns_args(hosts: list[str]) -> list[str]:
    rules = []
    for h in hosts:
        ip = _lookup(h)
        if ip:
            rules.append(f"MAP {h} {ip}")
    return [f"--host-resolver-rules={', '.join(rules)}"] if rules else []
