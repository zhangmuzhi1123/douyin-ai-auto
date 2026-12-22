import re
import sys
import urllib.parse
import urllib.robotparser

import requests

BASE = "https://www.pexels.com"
UA = "Douyin-AI-Auto-Compatibility-Test/1.1 (respectful, low-rate probe)"
QUERY = "space"
ROBOTS_URL = BASE + "/robots.txt"
SEARCH_URL = BASE + "/search/videos/" + urllib.parse.quote(QUERY) + "/"

session = requests.Session()
session.headers.update({"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"})
session.max_redirects = 5

print("Pexels public-page compatibility probe")
print("One low-rate page request only; no login, CAPTCHA, proxy rotation, or anti-bot bypass.")

# RFC 9309 treats 4xx robots responses as unavailable. A 404 therefore
# does not provide crawl rules, but it is not proof of contractual permission.
try:
    robots_response = session.get(ROBOTS_URL, timeout=20)
    status = robots_response.status_code
    print("robots.txt HTTP:", status)

    if status == 200:
        rp = urllib.robotparser.RobotFileParser()
        rp.parse(robots_response.text.splitlines())
        allowed = rp.can_fetch(UA, SEARCH_URL)
        print("robots.txt allows search path:", allowed)
        if not allowed:
            print("STOP: robots.txt disallows automated access to this search path.")
            sys.exit(0)
    elif status == 404:
        print("robots.txt is absent (404); continuing with one cautious public-page probe.")
        print("Note: this is not confirmation of Pexels terms or media reuse rights.")
    else:
        print("STOP: robots.txt returned an unexpected status; fail-closed.")
        sys.exit(2)
except requests.RequestException as exc:
    print("STOP: robots.txt request failed:", type(exc).__name__)
    sys.exit(2)

try:
    response = session.get(SEARCH_URL, timeout=25)
    print("Search page HTTP:", response.status_code)
    print("Final URL:", response.url)

    if response.status_code in (401, 403, 429, 503):
        print("STOP: access restriction / rate limit detected. No retry or bypass.")
        sys.exit(0)
    if response.status_code != 200:
        print("STOP: search page did not return HTTP 200.")
        sys.exit(2)
    if urllib.parse.urlparse(response.url).netloc.lower() not in ("pexels.com", "www.pexels.com"):
        print("STOP: search request redirected outside the Pexels domain.")
        sys.exit(0)

    html = response.text
    lower = html.lower()
    challenge_markers = (
        "captcha", "cf-chl-", "challenge-platform", "verify you are human",
        "unusual traffic", "access denied", "robot check"
    )
    found = [marker for marker in challenge_markers if marker in lower]
    if found:
        print("STOP: possible anti-bot / challenge page detected:", ", ".join(found))
        sys.exit(0)

    video_urls = set(re.findall(r'https?://[^\\s"<>]+?\\.mp4(?:\\?[^\\s"<>]*)?', html, re.I))
    pexels_video_pages = set(
        re.findall(r"""href=["']([^"']*/video/[^"']+)["']""", html, re.I)
    )
    print("HTML bytes:", len(response.content))
    print("Direct MP4 URL patterns:", len(video_urls))
    print("Public video-page links:", len(pexels_video_pages))
    print(
        "Result:",
        "POTENTIAL PUBLIC RESULTS FOUND; manual license and stability review required."
        if video_urls or pexels_video_pages
        else "No usable public video links found in returned HTML."
    )
    print("This probe does not download media and does not establish reuse/commercial rights.")
except requests.RequestException as exc:
    print("Search request failed:", type(exc).__name__)
    sys.exit(2)
