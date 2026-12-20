"""Check Workable accounts via the v3 jobs API used by apply.workable.com boards; list India jobs."""
import json, re, sys, urllib.request, urllib.error

SLUGS = sys.argv[1:] or """smallcase hasura postman browserstack chargebee druva innovaccer mindtickle whatfix leadsquared
exotel haptik yellow-ai uniphore razorpay cleartax practo meesho groww upstox juspay setu signzy perfios
tide wise revolut deel remote oyster papaya-global multiplier skuad turing andela thoughtworks nagarro
happiest-minds tavant quest-global mobileum subex workable blinkit swiggy zomato paytm phonepe cred
dunzo rapido ola lenskart nykaa boat pharmeasy cars24 spinny ofbusiness zetwerk moglix infra-market
khatabook pine-labs bharatpe mobikwik policybazaar acko digit-insurance zepto unacademy vedantu upgrad
simplilearn great-learning scaler""".split()


def jobs_for(slug):
    url = f"https://apply.workable.com/api/v3/accounts/{slug}/jobs"
    body = json.dumps({"query": "", "location": [], "department": [], "worktype": [], "remote": []}).encode()
    req = urllib.request.Request(url, data=body, headers={"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


for s in SLUGS:
    try:
        d = jobs_for(s)
    except urllib.error.HTTPError as e:
        if e.code not in (404,):
            print(f"{s:20s} HTTP {e.code}", flush=True)
        continue
    except Exception as e:
        print(f"{s:20s} ERR {type(e).__name__}", flush=True); continue
    res = d.get("results", [])
    india = [j for j in res if re.search("india", json.dumps(j.get("location", {})) + json.dumps(j.get("locations", [])), re.I)]
    print(f"{s:20s} total={d.get('total', len(res)):4} page={len(res):3d} india={len(india):3d}", flush=True)
    for j in india[:8]:
        loc = j.get("location", {})
        print(f"     {j.get('title','')[:60]!r} | {loc.get('city','')}, {loc.get('country','')} | https://apply.workable.com/{s}/j/{j.get('shortcode','')}/", flush=True)
