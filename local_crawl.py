"""Crawl from this computer the companies that failed in the last GitHub run, and publish the jobs.

Some career sites block GitHub's servers but answer a home connection. GitHub also skips scheduled runs, sometimes
for days: when its last run is over a day old, every company is crawled from here. Run daily by Windows Task Scheduler.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

if sys.stdout is None:  # started by pythonw, which has no console
    log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "local_crawl.log")
    sys.stdout = sys.stderr = open(log_path, "w", encoding="utf-8", buffering=1)
else:
    sys.stdout.reconfigure(encoding="utf-8")

import requests

import job_crawler as jc

REMOTE = "fork"
RUNS_API = "https://api.github.com/repos/leevin622-netizen/tech-job-tracker-Israel/actions/workflows/job_crawler.yml/runs?per_page=5"


def git(*args, cwd=jc.BASE_DIR):
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, encoding="utf-8",
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"},  # fail instead of waiting for a login
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ).stdout


def load_data(name):
    git("fetch", "-q", REMOTE, f"+data:refs/remotes/{REMOTE}/data")
    return json.loads(git("show", f"{REMOTE}/data:{name}"))


def merge(latest, crawled):
    """Update known jobs in place and append new ones; jobs of other companies stay untouched."""
    def key(job):
        return jc.compute_job_hash(job["company"], job["title"], job["url"])

    updates = {key(j): j for j in crawled}
    links = {(j["company"], j["url"]) for j in crawled}
    # a saved job whose link was crawled under another title was renamed: only the new title stays
    latest = [j for j in latest if key(j) in updates or (j["company"], j["url"]) not in links]
    merged = [updates.pop(key(j), j) for j in latest]
    postings = {(j["title"].strip().lower(), j["url"]) for j in latest}  # two companies can share one board
    return merged + [j for j in updates.values() if (j["title"].strip().lower(), j["url"]) not in postings]


def wait_for_github_run(minutes=45):
    """Publishing in the middle of a GitHub run would make that run's own push fail."""
    for _ in range(minutes):
        runs = requests.get(RUNS_API, timeout=15).json().get("workflow_runs", [])
        if all(run["status"] == "completed" for run in runs):
            return
        time.sleep(60)
    raise RuntimeError("A GitHub crawl is still running; trying again tomorrow")


def publish(crawled, tmp):
    tree = os.path.join(tmp, "data")
    for attempt in range(3):
        wait_for_github_run()
        latest = load_data("seen_jobs.json")
        merged = merge(latest, crawled)
        if merged == latest:
            print("[*] Nothing new to publish.")
            return
        git("worktree", "add", "-q", "--detach", tree, f"{REMOTE}/data")
        try:
            jc.save_json(os.path.join(tree, "seen_jobs.json"), merged)
            git("commit", "-qam", "Add jobs crawled from the home computer [skip ci]", cwd=tree)
            git("push", "-q", REMOTE, "HEAD:refs/heads/data", cwd=tree)
            print(f"[✓] Published: {len(merged) - len(latest)} new jobs.")
            return
        except subprocess.CalledProcessError as exc:
            print(f"[!] Publish attempt {attempt + 1} failed: {exc.stderr}")
        finally:
            git("worktree", "remove", "--force", tree)
    raise RuntimeError("Could not publish the jobs")


def select_companies(companies, last_run, now):
    if now - datetime.fromisoformat(last_run["timestamp"]) > timedelta(days=1):
        print("[!] No GitHub crawl in the last day: crawling every company from here.")
        return companies
    failed = {c["name"] for c in last_run["companies"]["failed"]}
    return [c for c in companies if c["name"] in failed]


def browser_failed(run):
    return any("Playwright stage error" in f["reason"] or "Playwright is unavailable" in f["reason"] for f in run.get("spa_failures_sample", []))


def main():
    last_run = load_data("audit_report.json")["last_run"]
    companies = select_companies(jc.load_json(jc.MASTER_FILE, []), last_run, datetime.now(timezone.utc))
    names = {c["name"] for c in companies}
    if not companies:
        print("[*] No failed companies to crawl.")
        return
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for setting in ("MASTER_FILE", "SEEN_JOBS_FILE", "AUDIT_REPORT_FILE", "CHECKPOINT_FILE", "OUTPUT_EXCEL"):
            setattr(jc, setting, os.path.join(tmp, os.path.basename(getattr(jc, setting))))
        jc.save_json(jc.MASTER_FILE, companies)
        jc.save_json(jc.SEEN_JOBS_FILE, [j for j in load_data("seen_jobs.json") if j["company"] in names])
        jc.main()
        last_run = jc.load_json(jc.AUDIT_REPORT_FILE, {})["last_run"]
        still_failed = last_run["companies"]["failed"]
        print(f"[*] Crawled {len(companies) - len(still_failed)} of {len(companies)} companies.")
        print("[*] Still failing:", ", ".join(f"{c['name']} ({c['reason']})" for c in still_failed))
        publish(jc.load_json(jc.SEEN_JOBS_FILE, []), tmp)
        if browser_failed(last_run):
            sys.exit("[!] The browser did not start: sites that need it were not read.")  # Task Scheduler shows the failure


if __name__ == "__main__":
    main()
