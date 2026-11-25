"""Self-check for ATS sources. Offline asserts always run; `python test_ats.py --live` also hits the real APIs."""
import sys
import job_crawler as jc

# embedded-board detection (offline)
cases = {
    '<iframe src="https://boards.greenhouse.io/embed/job_board?for=acme&b=x">': "https://boards.greenhouse.io/acme",
    '<script src="https://boards.greenhouse.io/embed/job_board/js?for=acme"></script>': "https://boards.greenhouse.io/acme",
    '<a href="https://www.comeet.com/jobs/morning/67.000">jobs</a>': "https://www.comeet.com/jobs/morning/67.000",
    '<a href="https://marvell.wd1.myworkdayjobs.com/en-US/MarvellCareers">': "https://marvell.wd1.myworkdayjobs.com/en-US/MarvellCareers",
    '<a href="https://jobs.lever.co/acme">': "https://jobs.lever.co/acme",
    '<p>no ats here</p>': None,
}
for html, want in cases.items():
    got = jc.find_embedded_ats_url(html)
    assert got == want, (html, got, want)
print("offline: embedded ATS detection OK")

if "--live" in sys.argv:
    live = [
        ("Comeet", "https://www.comeet.com/jobs/morning/67.000"),
        ("Workday", "https://marvell.wd1.myworkdayjobs.com/MarvellCareers"),
        ("SmartRecruiters", "https://jobs.smartrecruiters.com/WesternDigital"),
    ]
    for label, url in live:
        handled, cands = jc.try_ats_api_scrape({"name": label}, url)
        assert handled, f"{label} not handled"
        assert all(len(c["requirements_text"]) > 200 for c in cands), f"{label}: missing descriptions"
        with_text = sum(1 for c in cands if len(c["requirements_text"]) > 200)
        print(f"live {label}: {len(cands)} candidates, {with_text} with description",
              [c["title"] for c in cands[:3]])
