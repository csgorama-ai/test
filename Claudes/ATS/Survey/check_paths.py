"""Check that every ATS project resolves the shared files (applicant, answers, CV, Gmail config) after the move."""
import importlib.util, sys
from pathlib import Path

ATS = Path(__file__).resolve().parents[1]
checks = []


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.argv = [str(path)]
    spec.loader.exec_module(m)
    return m


for proj, script in [("OracleRecruiting", "02_Apply_Jobs/apply_oracle_job.py"), ("SuccessFactors", "02_Apply_Jobs/apply_sf_job.py"),
                     ("ZohoRecruit", "02_Apply_Jobs/apply_zoho_job.py"), ("Workable", "02_Apply_Jobs/apply_workable_job.py")]:
    p = ATS / proj / script
    sys.path.insert(0, str(p.parent)); sys.path.insert(0, str(ATS / proj))
    m = load(proj, p)
    checks += [(proj, "ATS folder", m.ATS), (proj, "CV", m.CV), (proj, "config/applicant.json", m.ATS / "config" / "applicant.json")]
    if proj == "SuccessFactors":
        checks.append((proj, "shared/common.py (credentials)", Path(m.C.__file__)))
        checks.append((proj, "ats_credentials.json", m.C.CREDS_PATH))

otp = load("orc_otp", ATS / "OracleRecruiting" / "shared" / "otp.py")
checks.append(("OracleRecruiting", "email_config (OTP)", otp.EMAIL_CONFIG))
sfo = load("sf_otp", ATS / "SuccessFactors" / "shared_otp.py")
checks.append(("SuccessFactors", "email_config (passcode)", sfo.EMAIL_CONFIG))
SRC = load("sr_common", ATS / "SmartRecruiters" / "shared" / "common.py")  # by path: several projects have a 'shared' package
a = SRC.load_applicant()
checks.append(("SmartRecruiters", "CV via applicant_source_dir", Path(a["_cv_abspath"])))

for proj, what, path in checks:
    print(f"{'OK  ' if Path(path).exists() else 'MISSING'} {proj:17s} {what:32s} {path}")
print("ALL OK" if all(Path(p).exists() for _, _, p in checks) else "SOME MISSING")
