"""fetch_ad41: network half of the AD41 pipeline (NOT covered by tests).

www.archives41.fr sits behind an Anubis proof-of-work gate. get() solves the
challenge once, keeps the cookie jar, and downloads vues. Usage:

    from gwt_vueread import ad41, fetch_ad41
    vues = ad41.parse_manifest(fetch_ad41.get_json(ad41.manifest_url(ark)))
    fetch_ad41.download(ad41.vue_image_url(vues, 141), "nv_0141.jpg")

Stdlib only (urllib + hashlib).
"""
import hashlib
import http.cookiejar
import json
import os
import re
import time
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36")


class Session:
    def __init__(self, cookies_path="/tmp/ad41_cookies.txt", referer=None):
        self.cookies_path = cookies_path
        self.cj = http.cookiejar.MozillaCookieJar(cookies_path)
        if os.path.exists(cookies_path):
            try:
                self.cj.load(ignore_discard=True, ignore_expires=True)
            except Exception:
                pass
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cj))
        self.opener.addheaders = [("User-Agent", UA)]
        if referer:
            self.opener.addheaders.append(("Referer", referer))

    def _solve_anubis(self, page_url, html):
        m = re.search(r'<script id="anubis_challenge" type="application/json">(.*?)</script>',
                      html, re.S)
        if not m:
            return False
        ch = json.loads(m.group(1))["challenge"]
        rid, random_data, diff = ch["id"], ch["randomData"], ch["difficulty"]
        target = "0" * diff
        nonce, t0 = 0, time.time()
        while True:
            h = hashlib.sha256((random_data + str(nonce)).encode()).hexdigest()
            if h.startswith(target):
                break
            nonce += 1
        elapsed = int((time.time() - t0) * 1000)
        base = urllib.parse.urlsplit(page_url)
        pass_url = ("%s://%s/.within.website/x/cmd/anubis/api/pass-challenge"
                    % (base.scheme, base.netloc))
        qs = urllib.parse.urlencode({"id": rid, "response": h, "nonce": str(nonce),
                                     "redir": page_url, "elapsedTime": str(elapsed)})
        self.opener.open(pass_url + "?" + qs, timeout=60).read()
        self.cj.save(ignore_discard=True, ignore_expires=True)
        return True

    def get(self, url, timeout=90):
        r = self.opener.open(url, timeout=timeout)
        data = r.read()
        ct = r.headers.get("Content-Type", "")
        if b"anubis_challenge" in data[:200000] and "text/html" in ct:
            self._solve_anubis(url, data.decode("utf-8", "replace"))
            r = self.opener.open(url, timeout=timeout)
            data = r.read()
        return data, r.headers.get("Content-Type", "")

    def get_json(self, url):
        data, _ = self.get(url)
        return json.loads(data.decode("utf-8"))

    def download(self, url, out):
        data, ct = self.get(url)
        with open(out, "wb") as f:
            f.write(data)
        return len(data), ct
