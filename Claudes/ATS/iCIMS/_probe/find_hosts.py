"""Check which iCIMS career hosts exist and list job links (plain HTTP, no browser)."""
import re, urllib.request, urllib.error

HOSTS = ["jobs-mckesson", "careers-ust", "careers-genpact", "careers-hcltech", "careers-conduent", "careers-mphasis",
         "careers-ntt", "careers-fis", "careers-ttec", "careers-sutherland", "careers-wns", "careers-exlservice",
         "careers-virtusa", "careers-hexaware", "careers-ihg", "careers-mckinsey", "careers-uhg", "careers-amd"]
for h in HOSTS:
    url = f"https://{h}.icims.com/jobs/search?ss=1&searchKeyword=manager&in_iframe=1"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            body = r.read().decode("utf-8", "ignore")
            jobs = re.findall(r'href="(https://[^"]+/jobs/\d+/[^"]+/job[^"]*)"', body)
            print(f"{h:22s} {r.status} len={len(body):6d} jobs={len(set(jobs))} captcha={'yes' if re.search('recaptcha|hcaptcha|turnstile', body, re.I) else 'no'}", flush=True)
    except urllib.error.HTTPError as e:
        print(f"{h:22s} HTTP {e.code}", flush=True)
    except Exception as e:
        print(f"{h:22s} ERR {type(e).__name__}", flush=True)
