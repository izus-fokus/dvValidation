import re
import requests


def check_links(ds_description):
    if ds_description.value is not None:
        failedUrls = {}
        failedUrlsName = {}
        # https://stackoverflow.com/questions/12870178/looping-through-python-regex-matches
        pattern = re.compile(r'<a href=\"(.+?)\">(.*?)</a>')
        for m in re.finditer(pattern, ds_description.value):
            url = m.group(1)
            linkName = m.group(2)
            try:
                response = requests.get(url, timeout=10)
                status_code = response.status_code
                if status_code != 200:
                    failedUrls[url] = str(status_code)
                    failedUrlsName[url] = linkName
            except (requests.exceptions.ConnectionError, requests.exceptions.Timeout, BaseException):
                failedUrls[url] = "ERROR"
                failedUrlsName[url] = linkName

        proposals = [{"url": url, "linkName": failedUrlsName[url], "status_code": failedUrls[url]} for url in failedUrls]
        response = {"message": "The Description contains a broken link", "proposed-changes": proposals, }
        if not proposals:
            return True, None
        else:
            return False, response
