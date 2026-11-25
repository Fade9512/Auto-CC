"""Browser drivers for an already authenticated session."""
import base64
import json
import os
import platform
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from pathlib import Path

BRIDGE = Path(__file__).with_name('cdp_bridge.mjs')


def request_json(url, method='GET', data=None):
    payload = None if data is None else json.dumps(data).encode()
    req = urllib.request.Request(url, payload, {'Content-Type': 'application/json'}, method=method)
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.load(response)


class BaseDriver(ABC):
    def ensure_window(self):
        return self.url()

    @abstractmethod
    def new_tab(self, url): ...

    @abstractmethod
    def close_tab(self): ...

    @abstractmethod
    def navigate(self, url): ...

    @abstractmethod
    def eval_js(self, code): ...

    @abstractmethod
    def url(self): ...

    @abstractmethod
    def screenshot(self): ...

    def wait_for(self, predicate, timeout=20):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                result = self.eval_js(predicate)
                if result:
                    return result
            except (RuntimeError, urllib.error.URLError):
                pass
            time.sleep(.25)
        raise TimeoutError('Page did not become ready')


class CDPDriver(BaseDriver):
    def __init__(self, port=9222, tab=None):
        self.port = port
        tabs = self._call('list')
        match = next((t for t in tabs if t['id'] == tab), None) if tab else next((t for t in tabs if 'cloudcampus' in t['url'].lower() or '/course/view.php' in t['url']), None)
        self.tab = (match or next(iter(tabs), None) or {}).get('id')
        if not self.tab:
            raise RuntimeError('No CDP page tab found')
        self.owned = False

    def _call(self, action, **kwargs):
        process = subprocess.run(['node', str(BRIDGE)], input=json.dumps({'port':self.port,'action':action,'tab':getattr(self,'tab',None),**kwargs}), text=True, encoding='utf-8', capture_output=True, timeout=25)
        try:
            result = json.loads(process.stdout)
        except ValueError as exc:
            raise RuntimeError(process.stderr or 'CDP bridge did not return JSON') from exc
        if not result['ok']:
            raise RuntimeError(result['error'])
        return result.get('value')

    def new_tab(self, url):
        # CDP HTTP endpoint requires PUT.
        req = urllib.request.Request(f'http://127.0.0.1:{self.port}/json/new?{urllib.parse.quote(url, safe="")}', method='PUT')
        with urllib.request.urlopen(req, timeout=10) as response:
            self.tab = json.load(response)['id']
        self.owned = True
        return self.tab

    def close_tab(self):
        if self.owned:
            self._call('close')
            self.owned = False

    def navigate(self, url):
        self._call('navigate', url=url)
        self.wait_for(f"location.href.startsWith({json.dumps(url)}) && document.readyState !== 'loading'")

    def eval_js(self, code):
        return self._call('eval', code=code)

    def url(self):
        return self.eval_js('location.href')

    def screenshot(self):
        return base64.b64decode(self._call('screenshot'))


class WebDriverDriver(BaseDriver):
    def __init__(self, endpoint='http://127.0.0.1:9515', tab=None):
        self.endpoint = endpoint.rstrip('/')
        capabilities = json.loads(os.getenv('SKILL_WD_CAPABILITIES', '{"browserName":"MicrosoftEdge"}'))
        response = request_json(f'{self.endpoint}/session', 'POST', {'capabilities':{'alwaysMatch':capabilities}})
        self.session = response.get('sessionId') or response['value'].get('sessionId')
        if not self.session:
            raise RuntimeError(str(response))
        self.owned = False
        if tab:
            self._call('window', 'POST', {'handle':tab})

    def _call(self, path, method='GET', data=None):
        result = request_json(f'{self.endpoint}/session/{self.session}/{path}', method, data)
        if isinstance(result.get('value'), dict) and result['value'].get('error'):
            raise RuntimeError(result['value']['message'])
        return result.get('value')

    def new_tab(self, url):
        handle = self._call('window/new', 'POST', {'type':'tab'})['handle']
        self._call('window', 'POST', {'handle':handle})
        self.owned = True
        self.navigate(url)
        return handle

    def close_tab(self):
        if self.owned:
            self._call('window', 'DELETE')
            self.owned = False

    def navigate(self, url):
        self._call('url', 'POST', {'url':url})
        self.wait_for(f"location.href.startsWith({json.dumps(url)}) && document.readyState !== 'loading'")

    def eval_js(self, code):
        return self._call('execute/sync', 'POST', {'script':f'return ({code});','args':[]})

    def url(self):
        return self._call('url')

    def screenshot(self):
        return base64.b64decode(self._call('screenshot'))


class ChromiumAppleScriptDriver(BaseDriver):
    def __init__(self, app='Google Chrome', tab=1):
        if platform.system() != 'Darwin':
            raise RuntimeError('AppleScript requires macOS')
        self.app, self.tab, self.owned = app, int(tab), False

    def _script(self, statement):
        result = subprocess.run(['osascript','-e',f'tell application "{self.app}" to {statement}'], text=True, capture_output=True)
        if result.returncode:
            raise RuntimeError(result.stderr.strip())
        return result.stdout.strip()

    def new_tab(self, url):
        self._script(f'tell front window to make new tab with properties {{URL:{json.dumps(url)}}}')
        self.tab = int(self._script('count tabs of front window'))
        self.owned = True
        return self.tab

    def close_tab(self):
        if self.owned:
            self._script(f'close tab {self.tab} of front window')
            self.owned = False

    def navigate(self, url):
        self._script(f'set URL of tab {self.tab} of front window to {json.dumps(url)}')
        self.wait_for(f"location.href.startsWith({json.dumps(url)}) && document.readyState !== 'loading'")

    def eval_js(self, code):
        return json.loads(self._script(f'execute tab {self.tab} of front window javascript {json.dumps("JSON.stringify("+code+")")}'))

    def url(self):
        return self._script(f'get URL of tab {self.tab} of front window')

    def screenshot(self):
        raise RuntimeError('Screenshot unavailable through AppleScript; use CDP')


class SafariDriver(ChromiumAppleScriptDriver):
    def __init__(self, tab=1):
        super().__init__('Safari', tab)

    def new_tab(self, url):
        self._script(f'tell front window to make new tab with properties {{URL:{json.dumps(url)}}}')
        self.tab = int(self._script('count tabs of front window'))
        self.owned = True
        return self.tab

    def eval_js(self, code):
        return json.loads(self._script(f'do JavaScript {json.dumps("JSON.stringify("+code+")")} in tab {self.tab} of front window'))


def create_driver(browser='auto', cdp_port=9222, webdriver_url=None, tab=None):
    browser = browser or os.getenv('SKILL_BROWSER', 'auto')
    chromium = {'edge':'Microsoft Edge','chrome':'Google Chrome','brave':'Brave Browser','arc':'Arc','opera':'Opera','vivaldi':'Vivaldi','chromium':'Chromium'}
    if browser == 'cdp':
        return CDPDriver(cdp_port, tab)
    if browser == 'webdriver':
        return WebDriverDriver(webdriver_url or 'http://127.0.0.1:9515', tab)
    if browser == 'safari':
        return SafariDriver(tab or 1)
    if browser in chromium:
        return ChromiumAppleScriptDriver(chromium[browser], tab or 1) if platform.system() == 'Darwin' else CDPDriver(cdp_port, tab)
    if browser != 'auto':
        raise ValueError(f'Unsupported browser: {browser}')
    attempts = []
    if platform.system() == 'Darwin':
        for name in chromium.values():
            try:
                driver = ChromiumAppleScriptDriver(name, tab or 1)
                if 'cloudcampus' in driver.url().lower():
                    driver.eval_js('document.readyState')
                    return driver
            except Exception as exc:
                attempts.append(str(exc))
        try:
            driver = SafariDriver(tab or 1)
            if 'cloudcampus' in driver.url().lower():
                driver.eval_js('document.readyState')
                return driver
        except Exception as exc:
            attempts.append(str(exc))
    for factory in (lambda:CDPDriver(cdp_port,tab), lambda:WebDriverDriver(webdriver_url or 'http://127.0.0.1:9515',tab)):
        try:
            return factory()
        except Exception as exc:
            attempts.append(str(exc))
    raise RuntimeError('No browser bridge available: ' + '; '.join(attempts))
