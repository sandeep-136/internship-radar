# Internship Radar

A daily internship radar for AI/ML roles in Bengaluru and remote work. A scheduled job reads public internship boards every morning, filters them to early-career AI/ML and adjacent engineering roles, scores each posting against a resume profile, and publishes a dashboard with the history and an application tracker.

Live: https://sandeep-136.github.io/internship-radar/

## Why it is not a demo

- The data is fetched from live public endpoints every day by a GitHub Actions job. Nothing in `data/` is typed in by hand.
- Each posting keeps `first_seen`, `last_seen` and `seen_count`, so the dashboard shows what is genuinely new and what has been on the radar for a while.
- `data/runs.json` is the scan log: how many records each source returned, how many were kept, and any errors. It is shown in the dashboard.
- Application status stays in your browser. Nothing about your applications is published: there is no issue, no committed status file and no server call. The tracker moves between devices only when you export it to a file and import that file yourself.

## How it works

```
.github/workflows/radar.yml   cron 02:30 UTC (08:00 IST) + manual run
scripts/ingest.py             fetch -> normalise -> filter -> score -> merge -> data/*.json
scripts/profile.json          the resume profile used for scoring
assets/app.js, index.html     static dashboard on GitHub Pages
data/postings.json            every posting on the radar, with score and reasons
data/runs.json                scan log
data/meta.json                totals and source list
```

The scan is idempotent: postings are de-duplicated across sources by company, title and first location, so a role that appears on two boards is one row with two sources listed.

## Sources

| Source | What is read | Access |
| --- | --- | --- |
| Unstop | Internship search API (`/api/public/*`) | Public endpoint, allowed by the site's robots.txt |
| Greenhouse, Lever, Ashby company boards | Public job-board APIs for ~90 companies | Documented public APIs |
| Jobicy, Himalayas, Remotive, Remote OK, Arbeitnow | Public remote-job APIs | Documented public APIs, attribution shown in the dashboard footer |

No site is scraped against its robots.txt or terms. Internshala and Naukri are deliberately not read: their robots.txt disallows the search and detail pages this project would need. Remote OK asks for a link back, and the dashboard footer links every source.

## Scoring

Each posting gets a 0-100 fit score:

| Part | Weight | How it is measured |
| --- | --- | --- |
| Resume skill overlap | 40% | Skills from the resume profile found in the posting's skill list, title and description |
| Role fit | 25% | AI/ML in the title, or AI/ML work described in the posting, or an adjacent engineering/analytics role |
| Location | 15% | Bengaluru, remote, other Indian city |
| Freshness | 10% | Days since the posting date |
| Stipend | 10% | Paid and how much, or not disclosed, or unpaid |
| Gap penalty | up to -12 | Skills the posting asks for that the resume does not list |

Every score is explainable: the dashboard shows the matched skills, the missing skills and the per-part breakdown for each row.

## How to run it

```bash
python3 scripts/ingest.py --fast   # smaller scan for a quick check
python3 -m http.server 8080        # then open http://localhost:8080
```

`--fast` limits the number of pages and boards so a local run finishes in about twenty seconds. The scheduled job runs the full scan.

## Limits

- It reads only public boards whose robots.txt allows it. Internshala and Naukri
  are deliberately not read, so those listings are missing.
- The score is a keyword and lexicon match against one resume profile. It ranks
  postings; it does not judge whether you would be good at the job.
- The scan runs once a morning. A posting published after that run appears the
  next day, and a posting removed upstream can stay on the page until the next
  scan.
- Application status lives in your browser only. It does not sync between
  devices unless you export and import it yourself.
- It does not apply to anything on your behalf.

## Application status

Pick a status on any row. It saves in the browser immediately, in this browser only. Nothing is sent anywhere: no issue, no committed file, no request to a server.

To move the tracker to another device, press **Export statuses**. It downloads a JSON file of the postings you have marked. On the other device, press **Import statuses** and pick that file. The file is yours to keep, and it is the only copy that leaves the browser, so keep it private. **Clear** wipes the statuses saved in this browser.

A project by Sandeep Sagar
