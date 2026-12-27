"""Self-check for job sources and rule-based verification.
Offline asserts always run; `python test_ats.py --live` also hits the real APIs."""
import sys
from unittest import mock

import job_crawler as jc

sys.stdout.reconfigure(encoding="utf-8")

# --- embedded-board detection
cases = {
    '<iframe src="https://boards.greenhouse.io/embed/job_board?for=acme&b=x">': ["https://boards.greenhouse.io/acme"],
    '<script src="https://boards.greenhouse.io/embed/job_board/js?for=acme"></script>': ["https://boards.greenhouse.io/acme"],
    'fetch("https://boards-api.greenhouse.io/v1/boards/acme/jobs")': ["https://boards.greenhouse.io/acme"],
    '<a href="https://www.comeet.com/jobs/morning/67.000/x/E7.37B">a</a><a href="https://www.comeet.com/jobs/morning/67.000">b</a>':
        ["https://www.comeet.com/jobs/morning/67.000"],
    '<a href="https://marvell.wd1.myworkdayjobs.com/en-US/MarvellCareers">': ["https://marvell.wd1.myworkdayjobs.com/en-US/MarvellCareers"],
    r'"url":"https:\/\/jobs.ashbyhq.com\/acme\/123"': ["https://jobs.ashbyhq.com/acme"],
    '<a href="https://jobs.lever.co/acme/1"> <a href="https://www.comeet.com/jobs/b/1A.002">': ["https://jobs.lever.co/acme", "https://www.comeet.com/jobs/b/1A.002"],
    "<p>no ats here</p>": [],
}
for html, want in cases.items():
    got = jc.find_embedded_ats_urls(html)
    assert got == want, (html, got, want)
assert jc.find_comeet_api('COMEET.init({"token": "5D51D29347D2EA828D33", "company-uid": "D5.005"})') == ("D5.005", "5D51D29347D2EA828D33")
assert jc.find_comeet_api("careers-api/2.0/company/2B.00F/positions?token=B2F4E494E4964A7165E6&details=true") == ("2B.00F", "B2F4E494E4964A7165E6")
assert jc.find_comeet_api("<p>token: abc</p>") is None

# jobs on a board owned by another company are credited to that company
position = {"name": "Backend Engineer", "company_name": "Team8", "url_comeet_hosted_page": "https://www.comeet.com/jobs/team8/61.003/x/1", "location": {"country": "IL", "city": "Haifa"}}
assert jc._comeet_candidates({"name": "Charm Security"}, [position])[0]["company"] == "Team8"
for own, board in (("commit", "CommIT"), ("Israel Discount Bank", "Discount Bank"), ("morning (Green Invoice)", "morning"), ("AI21 Labs", "AI21")):
    assert jc._comeet_candidates({"name": own}, [{**position, "company_name": board}])[0]["company"] == own

# --- Israeli cities in the spellings career sites really use
for place in ("Petach Tikva", "Ra'anana", "Rishon LeTsiyon", "ISR - Qiryat Gat", "Yokne'am Illit", "Modi'in", "קריית גת", "ראשון לציון", "Hod Hasharon", "TLV"):
    assert jc.has_explicit_target_location(place), place
for place in ("Palo Alto, CA", "Chicago, IL", "Remote - Europe", "Lodz, Poland"):
    assert not jc.has_explicit_target_location(place), place

# --- years of experience
for text, want in {
    "5+ years of experience in backend\n2+ years with AWS": 5,
    "1-3 years of experience": 1,
    "לפחות 3 שנות ניסיון בפיתוח": 3,
    "ניסיון של 4 שנים בפיתוח": 4,
    "We have been around for over 20 years. Founded 12 years ago.": None,
    "B.Sc. in Computer Science": None,
}.items():
    assert jc.extract_min_years(text) == want, (text, jc.extract_min_years(text), want)

assert jc.classify_seniority("Software Engineer Student", None) == "student"
assert jc.classify_seniority("Senior Backend Engineer", 5) == "senior"
assert jc.classify_seniority("Backend Engineer", 3) == "mid"
assert jc.classify_seniority("Backend Engineer", None) is None
assert [jc.classify_seniority(t, y) for t, y in (("Software Architect", 1), ("Software Architect", 7), ("Senior Software Architect", None), ("Lead Architect", 7))] == ["junior", "senior", "senior", "lead"]

# --- skills
skills = jc.extract_skills("Python, Java and C++; React/Node.js, Go, k8s. Going to JavaScript meetups")
assert {"Python", "Java", "JavaScript", "C++", "React", "Node.js", "Go", "Kubernetes"} <= set(skills), skills
assert jc.extract_skills("Going to digital ergonomics") == []

assert all(jc.ISRAEL_LOCATION_REGEX.search(c) for c in ("Raanana", "Ra'anana", "Ra'ananna"))

# --- rule-based verification keeps the AI answer format
req = "Requirements: 3+ years of experience with Python. " * 5
jobs = [
    {"title": "Backend Engineer", "url": "https://x.com/jobs/1", "page_location": "Tel Aviv, Israel", "requirements_text": req},
    {"title": "Backend Engineer", "url": "https://x.com/jobs/2", "page_location": "Unspecified", "requirements_text": req},
    {"title": "Backend Engineer", "url": "https://x.com/jobs/3", "page_location": "Haifa", "requirements_text": ""},
    {"title": "Backend Engineer", "url": "https://x.com/jobs/4", "page_location": "Austin", "requirements_text": req + "Our HQ is in Tel Aviv"},
    {"title": "Backend Engineer Warsaw", "url": "https://x.com/jobs/5", "page_location": "Unspecified", "requirements_text": req + "Our HQ is in Tel Aviv"},
    {"title": "Tax Specialist", "url": "https://x.com/jobs/6", "page_location": "Tel Aviv", "requirements_text": req},
]
evs = jc.batch_verify_jobs_with_rules(jobs)
assert [jc.is_complete_ai_approval(e) for e in evs] == [True] + [False] * 5, evs
assert evs[0]["min_years_required"] == 3

# --- closed jobs: marked only on evidence, reopened when listed again
def fake_get(url, **kwargs):
    if "down" in url:
        raise jc.requests.ConnectionError()
    body = {"gone": "", "text": "<p>This job is no longer available</p>", "open": "<p>Join us. Requirements: Python</p>"}[url.rsplit("/", 1)[1]]
    return mock.Mock(status_code=404 if url.endswith("gone") else 200, url=url, text=body)

seen = [{"company": "a", "title": "t", "url": f"https://a.com/{u}"} for u in ("gone", "text", "open", "down")]
seen.append({"company": "a", "title": "back", "url": "https://a.com/back", "closed_at": "2026-01-01"})
with mock.patch.object(jc.requests, "get", fake_get):
    jc.update_known_jobs(seen, [{"company": "a", "title": "back", "url": "https://a.com/back"}])
assert [bool(j.get("closed_at")) for j in seen] == [True, True, False, False, False], seen

# --- Workday: waits as asked after a 429, then retries
replies = [mock.Mock(status_code=429, headers={"Retry-After": "7"}), mock.Mock(status_code=200)]
with mock.patch.object(jc.requests, "get", side_effect=replies), mock.patch.object(jc.time, "sleep") as sleep:
    assert jc.workday_request("get", "https://x.wd1.myworkdayjobs.com/").status_code == 200
assert 6 < sleep.call_args[0][0] <= 7, sleep.call_args
jc._workday_next, jc._workday_wait_left = 0.0, 5  # budget spent: give up instead of waiting
with mock.patch.object(jc.requests, "get", return_value=mock.Mock(status_code=429, headers={"Retry-After": "60"})) as get:
    assert jc.workday_request("get", "https://x.wd1.myworkdayjobs.com/").status_code == 429
assert get.call_count == 1

# --- home crawl: updates and adds without touching other companies or repeating a posting
import local_crawl
job = lambda company, title, **extra: {"company": company, "title": title, "url": f"https://x.com/{title}", **extra}
latest = [job("a", "t1"), job("b", "t2")]
crawled = [job("a", "t1", closed_at="2026-01-01"), job("a", "t2"), job("a", "t3")]
assert local_crawl.merge(latest, crawled) == [crawled[0], latest[1], crawled[2]]

renamed = [{**job("a", "t1"), "title": "t1 Apply Now"}, job("b", "t2")]
assert local_crawl.merge(renamed, [job("a", "t1")]) == [job("b", "t2"), job("a", "t1")]

last_run = {"timestamp": "2026-01-01T00:00:00+00:00", "companies": {"failed": [{"name": "b"}]}}
both = [{"name": "a"}, {"name": "b"}]
at = local_crawl.datetime.fromisoformat
assert local_crawl.select_companies(both, last_run, at("2026-01-01T12:00:00+00:00")) == [both[1]]
assert local_crawl.select_companies(both, last_run, at("2026-01-03T00:00:00+00:00")) == both

assert local_crawl.browser_failed({"spa_failures_sample": [{"reason": "Playwright stage error: Error: Executable doesn't exist"}]})
assert not local_crawl.browser_failed({"spa_failures_sample": [{"reason": "No job links found after rendering"}]})

# --- sites with a JSON list: inactive and foreign jobs are dropped, an unreadable list is a failure, unlisted means closed
haat = {"departments": [{"departmentID": 3, "numOfJobs": 1}], "3": [
    {"jobID": 1, "isActive": 1, "jobName": "Backend Engineer", "location": "", "jobDesc": "d"},
    {"jobID": 2, "isActive": 0, "jobName": "Data Engineer", "location": "", "jobDesc": "d"},
    {"jobID": 3, "isActive": 1, "jobName": "Backend Developer", "location": "India ", "jobDesc": "d"}]}
with mock.patch.object(jc, "_get_json", lambda url: haat[url.rsplit("/", 1)[1]]):
    ok, cands = jc.try_ats_api_scrape({"name": "Haat"}, "https://careers.haat.delivery/open-positions")
assert ok and [(c["title"], c["page_location"]) for c in cands] == [("Backend Engineer", "Israel")], cands
with mock.patch.object(jc, "_get_json", side_effect=jc.requests.ConnectionError()), mock.patch.object(jc.time, "sleep") as sleep:
    assert jc.scrape_single_company({"name": "Haat", "career_url": "https://careers.haat.delivery/open-positions"})[1] is False
    assert sleep.call_args_list == [mock.call(60)]  # tried twice
seen = [{"company": "Haat", "title": "Gone", "url": "https://careers.haat.delivery/open-positions?departmetID=3#job-9"}]
jc.update_known_jobs(seen, cands)
assert seen[0].get("closed_at")

# --- jobs written in the page without links; two companies share a host, so one's list does not close the other's jobs
page = mock.Mock(encoding="utf-8", text="".join(
    f'<article class="job-card" data-job-id="{n}"><button class="job-title-button">{t}</button><div class="job-meta"><span>{n}</span><span>פתח תקוה</span></div><form>Android</form></article>'
    for n, t in ((1, "מפתח/ת BI"), (2, "נציג/ת שירות"))))
board = "https://career.adamtotal.co.il/?token=a"
with mock.patch.object(jc.requests, "get", return_value=page):
    ok, cands = jc.try_ats_api_scrape({"name": "Harel"}, board)
assert ok and [(c["title"], c["url"]) for c in cands] == [("מפתח/ת BI", f"{board}#job-1")], cands
assert jc.has_explicit_target_location(cands[0]["page_location"]) and "Android" not in cands[0]["requirements_text"], cands
gone = [{"company": c, "title": "BI", "url": f"{board}#job-9"} for c in ("Harel", "CBC")]
with mock.patch.object(jc, "is_job_closed", return_value=False):
    jc.update_known_jobs(gone, cands)
assert [bool(j.get("closed_at")) for j in gone] == [True, False], gone
with mock.patch.object(jc.requests, "get", return_value=page) as get:
    assert "שירות" not in jc.fetch_job_details(dict(cands[0]))["requirements_text"] and not get.called  # not the whole list
page.text = "<p>new design</p>"
with mock.patch.object(jc.requests, "get", return_value=page), mock.patch.object(jc.time, "sleep"):
    assert jc.scrape_single_company({"name": "Harel", "career_url": board})[1] is False

card = '<a href="/job/1"><h2>Software Engineer</h2><span>Haifa, Israel</span> Category: Engineering Posted: 1/1/2026</a>'
assert jc.extract_candidates_from_soup(jc.BeautifulSoup(card, "html.parser"), "https://x.com", {"name": "x"})[0]["title"] == "Software Engineer"
card = '<a href="/careers/{0}"><span>{1}</span><span>Engineering</span><span>{2}</span><span>Apply Now</span></a>'
page = "".join(card.format(*c) for c in ((1, "*Data Engineer", "Tel Aviv"), (2, "Data Engineer", "Netanya"), (3, "Analytics", "Data Engineer Haifa")))
titles = [c["title"] for c in jc.extract_candidates_from_soup(jc.BeautifulSoup(page, "html.parser"), "https://x.com", {"name": "x"})]
assert titles == ["Data Engineer", "Data Engineer", "Analytics Engineering Data Engineer Haifa Apply Now"], titles
for title in ("Developer Community Manager", "People and Training Programs Support Student", "Internal Audit Manager (AI & Technology)"):
    assert not jc.is_software_title(title, []), title
assert jc.is_software_title("ML Training Engineer", [])
for title, software in (("Software Quality Engineer", True), ("Quality Engineer", False), ("Aerodynamics Engineer", False)):
    assert jc.is_software_title(title, []) is software, title
# --- data and BI roles are kept, look-alikes are not
link = "https://x.com/careers/1"
for title in ("DBA", "BI Manager", "Business Analyst", "Data Platform Engineer", "Data Warehouse Developer", "Head of BI & Analytics", "אנליסט/ית דאטה", "ראש צוות BI", "מפתח/ת BI", "מנתח/ת מערכות", "מנתח.ת מערכות בכיר/ה"):
    assert jc.is_title_candidate(title, link) and jc.is_software_title(title, []), title
for title in ("Data Center Technician Manager", "Data Entry Specialist", "Data Protection Counsel", "Marketing Analyst", "You will build data pipelines with our engineers every day."):
    assert not (jc.is_title_candidate(title, link) and jc.is_software_title(title, [])), title

# --- the summary holds the requirements section only; known jobs get it, and a renamed title is not a new job
posting = "\n".join(["Menu", "We build a data platform that serves thousands of analysts, and we need someone to own the warehouse.", "What you'll do", "Build ETL",
                     "Requirements:", "5+ years of experience in SQL", "Power BI - an advantage", "Benefits", "Free lunch"])
assert jc.job_summary(posting)["requirements"] == "5+ years of experience in SQL\nPower BI - an advantage"
assert jc.job_summary(posting)["about"].startswith("We build")
known = [{"company": "x", "title": "Data Engineer Tel Aviv Apply Now", "url": link, "min_yoe": None}]
jc.update_known_jobs(known, [{"company": "x", "title": "Data Engineer", "url": link, "requirements_text": posting + " " * 5}])
assert (known[0]["title"], known[0]["min_yoe"], known[0]["skills"]) == ("Data Engineer", 5, ["SQL", "Power BI", "ETL"]), known
saved = [{"company": "x", "title": "Software Architect", "url": link, "min_yoe": 2, "seniority": "lead"}]
jc.update_known_jobs(saved, [{"company": "x", "title": "Software Architect", "url": link}])
assert saved[0]["seniority"] == "mid", saved  # saved jobs follow the current rule
# years read from other vacancies on the page are replaced once the posting itself is read; a page without years keeps them
stale = {"title": "Data Engineer", "min_yoe": 9, "experience": "9+ שנות ניסיון", "seniority": "senior"}
jc.add_job_details(stale, posting.replace("5+", "3+"))
assert (stale["min_yoe"], stale["experience"], stale["seniority"]) == (3, "3+ שנות ניסיון", "mid"), stale
jc.add_job_details(stale, "Requirements:\nSQL")
assert (stale["min_yoe"], stale["seniority"]) == (3, "mid"), stale
assert jc.extract_skills("ניסיון ב-#C וב-++C, PySpark, שילוב מודלי שפה, דוחות בPBI") == ["C++", "C#", "Spark", "LLM", "Power BI"]
assert jc.extract_skills("#careers #cpp") == []
assert jc.job_summary("We are hiring\n– שליטה ב-SQL ברמה גבוהה\n– שנתיים ניסיון")["requirements"].count("\n") == 1  # no heading
assert len(jc.job_summary("Qualifications\n" + "SQL " * 400)["requirements"]) > 800  # one very long line is cut, not lost
page = "<ul class='jobsmenu'><li>RT Embedded</li></ul><select><option>Android</option></select><p>" + posting.replace("\n", "</p><p>") + "x" * 500 + "</p><h2>משרות נוספות:</h2><p>Java developer</p>"
assert jc.extract_skills(jc.extract_clean_text_from_soup(jc.BeautifulSoup(page, "html.parser"))[0]) == ["SQL", "Power BI", "ETL"]
for title in ("אנליסט/ית סייבר SOC", "מנתח/ת מערכות סייבר", "אנליסט.ית אשראי מומחה.ית", "Data Center Engineer"):
    assert not jc.is_data_title(title), title
for text, years in (("– שנתיים ניסיון כאנליסט/ית", 2), ("– ניסיון של שנה בפיתוח BI", 1), ("At least three years of experience", 3), ("לפחות חמש שנות ניסיון", 5), ("השנה גייסנו 40 עובדים", None)):
    assert jc.extract_min_years(text) == years, (text, jc.extract_min_years(text))
print("offline: OK")

if "--live" in sys.argv:
    live = [
        ("Comeet board", lambda: jc.try_ats_api_scrape({"name": "x"}, "https://www.comeet.com/jobs/morning/67.000")[1]),
        ("Workday", lambda: jc.try_ats_api_scrape({"name": "x"}, "https://marvell.wd1.myworkdayjobs.com/MarvellCareers")[1]),
        ("SmartRecruiters", lambda: jc.try_ats_api_scrape({"name": "x"}, "https://jobs.smartrecruiters.com/WesternDigital")[1]),
        ("Comeet widget on a company site", lambda: jc.scrape_single_company({"name": "x", "career_url": "https://www.zenity.io/company-overview/careers"})[2]),
    ]
    for label, run in live:
        cands = run()
        assert all(len(c["requirements_text"]) > 200 for c in cands), f"{label}: missing descriptions"
        print(f"live {label}: {len(cands)} candidates", [c["title"] for c in cands[:3]])
