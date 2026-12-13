"""Loopback reader admission and bounded single-process budgets, not user authentication."""
from collections import OrderedDict
import hmac
import logging
import secrets
import time

from starlette.requests import Request
from starlette.responses import Response
from starlette.datastructures import MutableHeaders

log = logging.getLogger('uvicorn.error')
TTL = 900

class Budget:
    def __init__(self, burst, rate):
        self.burst = self.left = burst
        self.rate = rate
        self.last = time.monotonic()

    def debit(self, cost):
        now = time.monotonic()
        self.left = min(self.burst, self.left+(now-self.last)*self.rate)
        self.last = now
        if cost > self.left:
            return False
        self.left -= cost
        return True

class ReaderGuard:
    def __init__(self, app):
        self.app = app
        self.secret = secrets.token_bytes(32)
        # Shared across tabs and new cookies. This service is loopback-only.
        self.short = Budget(240, 10)
        self.long = Budget(1250, 1.0)
        self.starts = Budget(60, 1)
        self.recent = OrderedDict()
        self.last_warning = 0

    def sign(self, value):
        return hmac.digest(self.secret, value.encode(), 'sha256').hex()

    def valid(self, token):
        value, _, mac = token.rpartition('.')
        return (mac.isascii() and hmac.compare_digest(mac, self.sign(value))
                and int(value.split('.')[0]) > time.time())

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        req = Request(scope)
        path = scope['path']
        origin = str(req.base_url).rstrip('/')
        cookie = 'study_view_' + str(req.url.port or 80)
        api = path.startswith('/api/')
        renew = path == '/reader-session'
        issue = req.method=='GET' and path in ('/', '/index.html', '/reader-session')
        def reject(status):
            headers = {'Cache-Control':'no-store'}
            if status == 429:
                headers['Retry-After']='5'
                if time.monotonic()-self.last_warning>30:
                    log.warning('Reader budget reached; slowing resource delivery')
                    self.last_warning=time.monotonic()
            return Response(status_code=status,headers=headers)(scope,receive,send)
        if api or renew:
            if (req.headers.get('sec-fetch-site','same-origin') != 'same-origin'
                    or req.headers.get('origin',origin) != origin):
                return await reject(403)
            if renew and req.headers.get('x-study') != 'local':
                return await reject(403)
            if api and not self.valid(req.cookies.get(cookie,'')):
                return await reject(401)
        if issue and not self.starts.debit(1):
            return await reject(429)
        if api and path.startswith(('/api/cover/', '/api/item/', '/api/political/', '/api/outline/', '/api/svg/', '/api/drill/')):
            now=time.monotonic()
            repeated=now-self.recent.get(path,-60)<30
            cost=0.25 if repeated else (4 if path.startswith(('/api/svg/','/api/political/','/api/drill/')) else 1)
            if not self.short.debit(cost) or not self.long.debit(cost):
                return await reject(429)
            self.recent[path]=now
            self.recent.move_to_end(path)
            if len(self.recent)>512:
                self.recent.popitem(last=False)
        async def headers(message):
            if message['type']=='http.response.start':
                h=MutableHeaders(scope=message)
                if issue:
                    value=f'{int(time.time())+TTL}.{secrets.token_hex(12)}'
                    h.append('set-cookie',f'{cookie}={value}.{self.sign(value)}; Path=/api/; Max-Age={TTL}; HttpOnly; SameSite=Strict')
                    h['x-frame-options']='DENY'
                if api or issue:
                    h['cross-origin-resource-policy']='same-origin'
                    h['cache-control']='private, no-store'
            await send(message)
        if renew:
            return await Response(status_code=204)(scope,receive,headers)
        await self.app(scope,receive,headers)
