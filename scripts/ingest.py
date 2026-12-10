#!/usr/bin/env python3
"""Internship Radar - daily ingestion.

Fetches early-career AI/ML postings from public, documented endpoints,
normalises them, scores them against a resume profile and writes data/*.json.
Standard library only.
"""
import datetime as dt
import hashlib
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
UA = "InternshipRadar/1.0 (+https://github.com/sandeep-136/internship-radar)"
NOW = dt.datetime.now(dt.timezone.utc)

AI_CORE = re.compile(
    r"\b(ai|a\.i\.|artificial intelligence|machine learning|deep learning|data scien\w*|"
    r"nlp|natural language|computer vision|llm|llms|genai|generative ai|large language|"
    r"applied scientist|research scientist|research engineer|mlops|data engineer|"
    r"recommendation system|speech recognition|reinforcement learning|prompt engineer\w*|"
    r"ai engineer|ml engineer|ai/ml|analytics engineer)\b", re.I)
AI_ADJ = re.compile(
    r"\b(data analy\w*|business intelligence|analytics|python developer|research analyst|"
    r"quantitative|statistic\w*|data science|software engineer|backend|back end|full stack|"
    r"fullstack|associate engineer|graduate engineer|trainee engineer)\b", re.I)
LEVEL = re.compile(r"\b(intern|internship|trainee|apprentice|co-?op|new grad|graduate|fresher|junior|entry[- ]level)\b", re.I)
COURSE_AD = re.compile(r"\b(bootcamp|training program|training programme|course|workshop|webinar|masterclass|paid program)\b", re.I)
NON_TECH = re.compile(r"\b(sales|marketing|hr|human resources|talent acquisition|recruit\w*|content writ\w*|social media|campus ambassador|business development|accounting|finance intern|graphic design|video edit\w*|operations intern|customer support)\b", re.I)
BENGALURU = re.compile(r"\b(bengaluru|bangalore|bengaluru city|banglore)\b", re.I)
REMOTE = re.compile(r"\b(remote|wfh|work from home|anywhere|online|work-from-home)\b", re.I)
INDIA = re.compile(r"\b(india|hyderabad|pune|gurugram|gurgaon|noida|mumbai|chennai|delhi|new delhi|kolkata|ahmedabad|jaipur|kochi|coimbatore|indore|chandigarh|trivandrum|thiruvananthapuram)\b", re.I)

SOURCES_META = {
    "unstop": {"label": "Unstop", "home": "https://unstop.com/internships", "note": "Public opportunity search API"},
    "greenhouse": {"label": "Greenhouse company boards", "home": "https://boards-api.greenhouse.io", "note": "Public job-board API"},
    "lever": {"label": "Lever company boards", "home": "https://api.lever.co", "note": "Public postings API"},
    "ashby": {"label": "Ashby company boards", "home": "https://api.ashbyhq.com", "note": "Public job-board API"},
    "jobicy": {"label": "Jobicy", "home": "https://jobicy.com", "note": "Public remote jobs API"},
    "himalayas": {"label": "Himalayas", "home": "https://himalayas.app", "note": "Public remote jobs API"},
    "remotive": {"label": "Remotive", "home": "https://remotive.com", "note": "Public remote jobs API"},
    "remoteok": {"label": "Remote OK", "home": "https://remoteok.com", "note": "Public API, attribution required"},
    "arbeitnow": {"label": "Arbeitnow", "home": "https://www.arbeitnow.com", "note": "Public job board API"},
}

ERRORS = []
FAST = "--fast" in sys.argv


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json, */*"})
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as exc:  # noqa: BLE001 - recorded, not raised
            if attempt == 2:
                ERRORS.append("%s: %s" % (url.split("?")[0], str(exc)[:160]))
                return None
            time.sleep(2)
    return None


def get_json(url, timeout=30):
    raw = fetch(url, timeout=timeout)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except Exception as exc:  # noqa: BLE001
        ERRORS.append("%s: bad JSON (%s)" % (url.split("?")[0], str(exc)[:80]))
        return None


def strip_tags(text, limit=4000):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()[:limit]


def iso(value):
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        try:
            return dt.datetime.fromtimestamp(value, dt.timezone.utc).isoformat()
        except (OverflowError, OSError, ValueError):
            return None
    text = str(value).strip()
    if text.isdigit():
        return iso(int(text))
    text = text.replace("Z", "+00:00")
    for fmt in (None, "%Y-%m-%d %H:%M:%S"):
        try:
            parsed = dt.datetime.fromisoformat(text) if fmt is None else dt.datetime.strptime(text, fmt)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=dt.timezone.utc)
            return parsed.astimezone(dt.timezone.utc).isoformat()
        except ValueError:
            continue
    return None


def dedupe_key(company, title, location):
    base = "%s|%s|%s" % (re.sub(r"[^a-z0-9]", "", (company or "").lower()),
                         re.sub(r"[^a-z0-9]", "", (title or "").lower()),
                         re.sub(r"[^a-z0-9]", "", (location or "").lower()))
    return hashlib.sha1(base.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- sources

def rec(source, native_id, company, title, locations, remote, url, posted_at,
        stipend=None, skills=None, text="", deadline=None):
    return {
        "source": source,
        "native_id": str(native_id),
        "company": (company or "Unknown").strip(),
        "title": re.sub(r"\s+", " ", (title or "")).strip(),
        "locations": [l for l in (locations or []) if l][:8],
        "remote": bool(remote),
        "url": url,
        "posted_at": posted_at,
        "deadline": deadline,
        "stipend": stipend,
        "skills": [s for s in (skills or []) if s][:24],
        "text": text[:3000],
    }


def unstop_fetch():
    """Unstop public opportunity search (robots.txt allows /api/public/*)."""
    out = []
    base = "https://unstop.com/api/public/opportunity/search-new?opportunity=internships&per_page=100"
    plan = [("", 6)] + [(term, 2) for term in (
        "machine learning", "artificial intelligence", "data science",
        "deep learning", "nlp", "computer vision", "python", "llm", "ai engineer")]
    if FAST:
        plan = [("", 2), ("machine learning", 1)]
    for term, pages in plan:
        for page in range(1, pages + 1):
            url = "%s&page=%d" % (base, page)
            if term:
                url += "&searchTerm=" + urllib.parse.quote(term)
            payload = get_json(url)
            if not payload:
                break
            rows = ((payload.get("data") or {}).get("data")) or []
            if not rows:
                break
            for item in rows:
                jd = item.get("jobDetail") or {}
                org = (item.get("organisation") or {}).get("name")
                locs = []
                for loc in (jd.get("locations") or []):
                    if isinstance(loc, dict):
                        locs.append(loc.get("name") or loc.get("city") or "")
                    else:
                        locs.append(str(loc))
                wfh = str(jd.get("type") or "").lower() in ("wfh", "remote", "online")
                pay = jd.get("paid_unpaid")
                lo, hi = jd.get("min_salary"), jd.get("max_salary")
                if pay == "paid" and (lo or hi):
                    stipend = "Rs %s-%s/mo" % (format(int(lo or hi), ","), format(int(hi or lo), ",")) if (lo or hi) else None
                elif pay == "paid":
                    stipend = "Paid (amount not disclosed)"
                elif pay == "unpaid":
                    stipend = "Unpaid"
                else:
                    stipend = None
                skills = [s.get("skill_name") or s.get("skill") for s in (item.get("required_skills") or [])]
                details = strip_tags(item.get("details", ""), 3000)
                out.append(rec(
                    "unstop", item.get("id"), org, item.get("title"), locs, wfh,
                    item.get("seo_url") or item.get("short_url"),
                    iso(item.get("created_at")), stipend, skills, details,
                    iso(item.get("end_date"))))
    return out


GH_BOARDS = ["stripe", "databricks", "anthropic", "gitlab", "twilio", "groww", "druva", "slice",
             "labelbox", "scaleai", "mongodb", "okta", "zscaler", "samsara", "coinbase", "affirm",
             "flexport", "fivetran", "reddit", "pinterest", "instacart", "elastic", "datadog",
             "postman", "hasura", "freshworks", "chargebee", "innovaccer", "navi", "moneyview",
             "urbancompany", "lenskart", "cars24", "smallcase", "setu", "jupiter", "zluri",
             "wingify", "cloudflare", "figma", "asana", "robinhood", "vercel", "supabase"]
LEVER_BOARDS = ["meesho", "cred", "fi", "paytm",
                "zomato", "sharechat", "unacademy", "practo", "curefit", "zerodha", "upstox",
                "dream11", "phonepe", "myntra", "nykaa", "zepto", "ola", "makemytrip", "ixigo",
                "policybazaar", "acko", "cleartax", "turtlemint", "instamojo", "payu", "quikr",
                "justdial", "vedantu", "byjus", "krutrim", "observeai", "nintee", "atlan",
                "bluecopa", "superset", "wintwealth", "hasura"]
ASHBY_BOARDS = ["sarvam", "atlan", "openai", "elevenlabs",
                "notion", "plaid", "temporal", "decagon", "sierra", "harvey", "amplitude",
                "1password", "supabase", "perplexity", "mistral", "replit", "glean", "anysphere",
                "neon", "clerk", "railway", "vercel", "cohere", "linear", "zepto", "jar", "fi",
                "swiggy", "zomato", "razorpay", "juspay", "cashfree", "postman", "freshworks",
                "chargebee", "navi", "moneyview", "urbancompany", "lenskart", "cars24",
                "smallcase", "setu", "jupiter", "zluri", "wingify", "meesho", "cred", "groww"]


def boards_fetch():
    out = []
    for org in (dict.fromkeys(GH_BOARDS) if not FAST else list(dict.fromkeys(GH_BOARDS))[:10]):
        payload = get_json("https://boards-api.greenhouse.io/v1/boards/%s/jobs?content=false" % org, timeout=25)
        for job in (payload or {}).get("jobs", []):
            loc = (job.get("location") or {}).get("name", "")
            out.append(rec("greenhouse", job.get("id"), org, job.get("title"), [loc],
                           bool(REMOTE.search(loc)), job.get("absolute_url"),
                           iso(job.get("updated_at")), None, [], ""))
    for org in (dict.fromkeys(LEVER_BOARDS) if not FAST else list(dict.fromkeys(LEVER_BOARDS))[:8]):
        payload = get_json("https://api.lever.co/v0/postings/%s?mode=json" % org, timeout=25)
        for job in (payload if isinstance(payload, list) else []):
            cats = job.get("categories") or {}
            locs = cats.get("allLocations") or [cats.get("location") or ""]
            loc = " / ".join([l for l in locs if l])
            out.append(rec("lever", job.get("id"), org, job.get("text"), locs,
                           bool(REMOTE.search(loc)), job.get("hostedUrl"),
                           iso(job.get("createdAt")), None, [], ""))
    for org in (dict.fromkeys(ASHBY_BOARDS) if not FAST else list(dict.fromkeys(ASHBY_BOARDS))[:8]):
        payload = get_json("https://api.ashbyhq.com/posting-api/job-board/%s" % org, timeout=25)
        for job in (payload or {}).get("jobs", []):
            locs = [job.get("location") or ""] + [s.get("location") or "" for s in (job.get("secondaryLocations") or [])]
            loc = " / ".join([l for l in locs if l])
            out.append(rec("ashby", job.get("id"), org, job.get("title"), locs,
                           bool(job.get("isRemote") or REMOTE.search(loc)),
                           job.get("jobUrl") or job.get("applyUrl"), iso(job.get("publishedAt")),
                           None, [], ""))
    return out


def aggregators_fetch():
    out = []
    payload = get_json("https://jobicy.com/api/v2/remote-jobs?count=50&geo=india")
    for job in (payload or {}).get("jobs", []):
        out.append(rec("jobicy", job.get("id"), job.get("companyName"), job.get("jobTitle"),
                       [job.get("jobGeo") or ""], True, job.get("url"), iso(job.get("pubDate")),
                       None, [], strip_tags(job.get("jobExcerpt", ""), 800)))
    payload = get_json("https://himalayas.app/jobs/api?limit=100") if not FAST else None
    for job in (payload or {}).get("jobs", []):
        locs = job.get("locationRestrictions") or []
        out.append(rec("himalayas", job.get("guid"), job.get("companyName"), job.get("title"),
                       locs, True, job.get("applicationLink") or job.get("guid"),
                       iso(job.get("pubDate")), None, [], strip_tags(job.get("description", ""), 1200)))
    payload = get_json("https://remotive.com/api/remote-jobs?category=software-dev&limit=60")
    for job in (payload or {}).get("jobs", []):
        out.append(rec("remotive", job.get("id"), job.get("company_name"), job.get("title"),
                       [job.get("candidate_required_location") or "Remote"], True, job.get("url"),
                       iso(job.get("publication_date")), None, job.get("tags") or [],
                       strip_tags(job.get("description", ""), 1200)))
    payload = get_json("https://remoteok.com/api")
    for job in (payload or []):
        if not isinstance(job, dict) or not job.get("id"):
            continue
        out.append(rec("remoteok", job.get("id"), job.get("company"), job.get("position"),
                       [job.get("location") or "Remote"], True, job.get("url"),
                       iso(job.get("date")), None, job.get("tags") or [],
                       strip_tags(job.get("description", ""), 800)))
    payload = get_json("https://www.arbeitnow.com/api/job-board-api") if not FAST else None
    for job in (payload or {}).get("data", []):
        locs = [job.get("location") or ""] + (["Remote"] if job.get("remote") else [])
        out.append(rec("arbeitnow", job.get("slug"), job.get("company_name"), job.get("title"),
                       locs, bool(job.get("remote")), job.get("url"), iso(job.get("created_at")),
                       None, job.get("tags") or [], strip_tags(job.get("description", ""), 1000)))
    return out


# ---------------------------------------------------------------- scoring

PROFILE = json.loads((ROOT / "scripts" / "profile.json").read_text(encoding="utf-8"))


def profile_skills():
    items = []
    for name, aliases in PROFILE["skills"].items():
        pats = [re.compile(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(a.lower()), re.I) for a in aliases]
        items.append((name, pats))
    return items


SKILL_PATTERNS = profile_skills()
KNOWN_SKILL_WORDS = re.compile(r"^(python|sql|java|javascript|react|node|excel|power bi|tableau|aws|azure|gcp|docker|kubernetes|git|linux|pandas|numpy|tensorflow|pytorch|keras|nlp|opencv|mongodb|mysql|firebase|figma|canva|seo|photoshop|html|css|typescript|django|flask|fastapi|streamlit|langchain|llm|rag|data structures|algorithms|communication|leadership)$", re.I)


def location_bucket(rec_):
    text = " ; ".join(rec_["locations"])
    if BENGALURU.search(text):
        return "Bengaluru", 1.0
    if rec_["remote"] or REMOTE.search(text) or re.search(r"worldwide|anywhere|global", text, re.I):
        return "Remote", 0.85
    if INDIA.search(text):
        return "India (other city)", 0.55
    return "Not India", 0.15


def freshness(posted_at):
    if not posted_at:
        return 0.5, "Posting date not given"
    try:
        posted = dt.datetime.fromisoformat(posted_at)
    except ValueError:
        return 0.5, "Posting date not given"
    days = max(0.0, (NOW - posted).total_seconds() / 86400.0)
    if days <= 1:
        return 1.0, "Posted in the last 24 hours"
    if days <= 3:
        return 0.9, "Posted %d days ago" % round(days)
    if days <= 7:
        return 0.75, "Posted %d days ago" % round(days)
    if days <= 14:
        return 0.5, "Posted %d days ago" % round(days)
    if days <= 30:
        return 0.3, "Posted %d days ago" % round(days)
    return 0.15, "Posted over a month ago"


def pay_fit(stipend):
    if not stipend:
        return 0.5, "Stipend not disclosed"
    if re.search(r"unpaid", stipend, re.I):
        return 0.05, "Unpaid internship"
    nums = [int(n.replace(",", "")) for n in re.findall(r"[\d,]{3,}", stipend)]
    top = max(nums) if nums else 0
    if top >= 20000:
        return 1.0, "Stipend %s" % stipend
    if top >= 10000:
        return 0.85, "Stipend %s" % stipend
    if top >= 5000:
        return 0.65, "Stipend %s" % stipend
    if top > 0:
        return 0.45, "Stipend %s" % stipend
    return 0.5, stipend


def score_posting(rec_):
    blob = " ".join([rec_["title"], " ".join(rec_["skills"]), rec_["text"]])
    matched = [name for name, pats in SKILL_PATTERNS if any(p.search(blob) for p in pats)]
    explicit = [s for s in rec_["skills"] if s]
    gaps = []
    for skill in explicit:
        clean = skill.strip()
        if not KNOWN_SKILL_WORDS.match(clean):
            continue
        if not any(any(p.search(clean) for p in pats) for _, pats in SKILL_PATTERNS):
            gaps.append(clean)
    gaps = list(dict.fromkeys(gaps))[:4]

    ai_hits = len(set(m.group(0).lower() for m in AI_CORE.finditer(blob)))
    non_ai_role = re.search(r"\b(backend|back end|frontend|front end|full ?stack|web develop\w*|mobile|android|ios|devops|qa|testing|ui|ux|design)\b", rec_["title"], re.I)
    if AI_CORE.search(rec_["title"]):
        role_fit, role_note, track = 1.0, "AI/ML role in the title", "core"
    elif AI_CORE.search(blob) and ai_hits >= 2 and not non_ai_role:
        role_fit, role_note, track = 0.75, "AI/ML work described in the posting", "core"
    elif AI_ADJ.search(rec_["title"]):
        role_fit, role_note, track = 0.55, "Adjacent engineering or analytics role", "adjacent"
    else:
        role_fit, role_note, track = 0.2, "Weak role match", "other"

    loc_name, loc_fit = location_bucket(rec_)
    fresh_fit, fresh_note = freshness(rec_["posted_at"])
    pay_score, pay_note = pay_fit(rec_["stipend"])
    demand = max(3, min(6, len(explicit) or 3))
    skill_cov = min(1.0, len(matched) / float(demand))
    gap_penalty = min(12.0, 4.0 * len(gaps))

    score = 100 * (0.40 * skill_cov + 0.25 * role_fit + 0.15 * loc_fit + 0.10 * fresh_fit + 0.10 * pay_score) - gap_penalty
    reasons = []
    if matched:
        reasons.append("Resume matches: " + ", ".join(matched[:6]))
    else:
        reasons.append("No direct resume skill match in the posting text")
    reasons.append(role_note)
    reasons.append("Location: " + loc_name)
    reasons.append(fresh_note)
    reasons.append(pay_note)
    if gaps:
        reasons.append("Wants skills not on the resume yet: " + ", ".join(gaps))

    score = max(0.0, score)
    band = "Strong fit" if score >= 78 else "Good fit" if score >= 62 else "Fair fit" if score >= 45 else "Low fit"
    return {
        "score": round(score, 1),
        "band": band,
        "track": track,
        "location_bucket": loc_name,
        "matched_skills": matched[:8],
        "gaps": gaps,
        "reasons": reasons,
        "parts": {
            "skills": round(0.40 * skill_cov, 3),
            "role": round(0.25 * role_fit, 3),
            "location": round(0.15 * loc_fit, 3),
            "freshness": round(0.10 * fresh_fit, 3),
            "pay": round(0.10 * pay_score, 3),
            "gap_penalty": round(-gap_penalty / 100.0, 3),
        },
    }


# ---------------------------------------------------------------- pipeline

def is_relevant(rec_):
    title = rec_["title"]
    if not title:
        return False
    if rec_["source"] != "unstop" and not LEVEL.search(title):
        return False
    if NON_TECH.search(title) and not AI_CORE.search(title):
        return False
    if COURSE_AD.search(title):
        return False
    blob = " ".join([title, " ".join(rec_["skills"]), rec_["text"][:500]])
    if not (AI_CORE.search(blob) or AI_ADJ.search(title)):
        return False
    loc_name, _ = location_bucket(rec_)
    if loc_name == "Not India":
        return False
    return True


def build():
    started = time.time()
    stats = {}
    raw = []
    for name, fn in (("unstop", unstop_fetch), ("boards", boards_fetch), ("aggregators", aggregators_fetch)):
        before = len(raw)
        try:
            raw.extend(fn())
        except Exception as exc:  # noqa: BLE001
            ERRORS.append("%s: %s" % (name, str(exc)[:160]))
        stats[name] = len(raw) - before

    kept = []
    for rec_ in raw:
        if not rec_.get("url"):
            continue
        if not is_relevant(rec_):
            continue
        scored = score_posting(rec_)
        if scored["track"] == "other":
            continue
        if scored["track"] == "adjacent" and scored["location_bucket"] == "India (other city)" and scored["score"] < 55:
            continue
        if rec_.get("deadline") and str(rec_["deadline"]) < NOW.isoformat():
            continue
        rec_.update(scored)
        rec_["key"] = dedupe_key(rec_["company"], rec_["title"], (rec_["locations"] or [""])[0])
        kept.append(rec_)
    return raw, kept, stats, time.time() - started


FIELDS = ("key", "source", "company", "title", "locations", "remote", "url", "posted_at",
          "deadline", "stipend", "skills", "score", "band", "track", "location_bucket",
          "matched_skills", "gaps", "reasons", "parts")


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def write_json(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main():
    DATA.mkdir(exist_ok=True)
    store = load_json(DATA / "postings.json", {"postings": []})
    prev = {p["id"]: p for p in store.get("postings", []) if p.get("id")}
    raw, kept, fetched, duration = build()

    today = NOW.date().isoformat()
    by_id = {}
    new_count = 0
    for rec_ in kept:
        pid = rec_["key"]
        old = prev.get(pid)
        if old:
            merged = dict(old)
            merged.update({f: rec_[f] for f in FIELDS if f in rec_})
            merged["last_seen"] = NOW.isoformat()
            merged["seen_count"] = int(old.get("seen_count", 1)) + 1
            merged["misses"] = 0
            merged["active"] = True
            merged["sources"] = sorted(set(list(old.get("sources") or [old.get("source")]) + [rec_["source"]]))
        else:
            merged = {f: rec_[f] for f in FIELDS if f in rec_}
            merged["sources"] = [rec_["source"]]
            merged["first_seen"] = NOW.isoformat()
            merged["last_seen"] = NOW.isoformat()
            merged["seen_count"] = 1
            merged["misses"] = 0
            merged["active"] = True
            new_count += 1
        merged["id"] = pid
        by_id[pid] = merged

    for pid, old in prev.items():
        if pid in by_id:
            continue
        carried = dict(old)
        carried["misses"] = int(old.get("misses", 0)) + 1
        if carried["misses"] >= 3:
            carried["active"] = False
        by_id[pid] = carried

    now_iso = NOW.isoformat()
    for posting in by_id.values():
        if posting.get("deadline") and str(posting["deadline"]) < now_iso:
            posting["active"] = False

    cutoff = (NOW - dt.timedelta(days=7)).isoformat()
    postings = []
    for item in by_id.values():
        expired = bool(item.get("deadline")) and str(item["deadline"]) < now_iso
        stale = str(item.get("last_seen") or "") <= cutoff
        if expired or stale:
            continue
        postings.append(item)
    postings.sort(key=lambda p: (-float(p.get("score") or 0), str(p.get("posted_at") or "")))

    per_source = {}
    for rec_ in kept:
        entry = per_source.setdefault(rec_["source"], {"fetched": 0, "kept": 0})
        entry["kept"] += 1
    for rec_ in raw:
        per_source.setdefault(rec_["source"], {"fetched": 0, "kept": 0})["fetched"] += 1

    active = [p for p in postings if p.get("active")]
    run = {
        "at": now_iso,
        "duration_s": round(duration, 1),
        "fetched": len(raw),
        "candidates": len(kept),
        "new": new_count,
        "active_total": len(active),
        "sources": per_source,
        "errors": ERRORS[:10],
    }
    runs = load_json(DATA / "runs.json", {"runs": []})
    runs["runs"] = ([run] + runs.get("runs", []))[:90]
    runs["updated_at"] = now_iso

    meta = {
        "updated_at": now_iso,
        "profile": {
            "name": PROFILE["name"],
            "headline": PROFILE["headline"],
            "graduation_year": PROFILE["graduation_year"],
            "cgpa": PROFILE["cgpa"],
            "skills": sorted(PROFILE["skills"].keys()),
            "preferences": PROFILE["location_preferences"],
        },
        "totals": {
            "active": len(active),
            "new_today": len([p for p in active if str(p.get("first_seen", ""))[:10] == today]),
            "strong": len([p for p in active if p.get("band") == "Strong fit"]),
            "good": len([p for p in active if p.get("band") == "Good fit"]),
            "bengaluru": len([p for p in active if p.get("location_bucket") == "Bengaluru"]),
            "remote": len([p for p in active if p.get("location_bucket") == "Remote"]),
            "core": len([p for p in active if p.get("track") == "core"]),
            "sources": len([s for s in per_source if per_source[s]["kept"] > 0]),
        },
        "last_run": run,
        "sources": SOURCES_META,
    }

    if not (DATA / "status.json").exists():
        write_json(DATA / "status.json", {"updated_at": now_iso, "statuses": {}})

    write_json(DATA / "postings.json", {"updated_at": now_iso, "postings": postings})
    write_json(DATA / "runs.json", runs)
    write_json(DATA / "meta.json", meta)
    print("fetched=%d kept=%d new=%d active=%d" % (len(raw), len(kept), new_count, len(active)))
    if ERRORS:
        print("errors: %d (first: %s)" % (len(ERRORS), ERRORS[0][:120]))


if __name__ == "__main__":
    main()
