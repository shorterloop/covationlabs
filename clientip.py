"""The visitor's address when the CMS runs behind proxies (Railway, Render, Fly, a load balancer, Cloudflare).

TRUST_PROXY in cms-config.py (or CMS_TRUST_PROXY in the environment) says how many proxies stand in front of the
server. Each one adds the address it got the request from to the end of X-Forwarded-For, so the visitor is the entry
that many places from the end; anything before it could have been sent by the visitor and is ignored.

    unset or 0   no proxy: the connection's own address (a proxy on this machine still counts as one)
    1            one proxy: Railway, Render, Fly, nginx or Caddy on another machine
    2            two: a Cloudflare Worker or CDN in front of one of the above

Used for sign-in and password-reset limits, form spam limits, invitations and the activity log. Never for setup:
it asks for the setup code from anywhere but the machine itself (same_computer).
"""
import ipaddress
import os

LOCAL = ('127.0.0.1', '::1')
FORWARDED = ('X-Forwarded-For', 'X-Forwarded-Host', 'X-Forwarded-Proto', 'X-Real-IP', 'Forwarded', 'Via')


def same_computer(handler):
    """True when the browser runs on this machine. Through Caddy or nginx here, every visitor connects from 127.0.0.1:
    those requests carry a proxy's header, or the public address they were sent to."""
    if handler.client_address[0] not in LOCAL or any(handler.headers.get(k) for k in FORWARDED):
        return False
    host = (handler.headers.get('Host') or '').strip().lower()
    host = host[1:].split(']')[0] if host.startswith('[') else host.split(':')[0]
    return host in LOCAL or host == 'localhost' or host.endswith('.localhost')


def hops():
    v = os.environ.get('CMS_TRUST_PROXY', '').strip().lower()
    if v in ('yes', 'true', 'on'):
        return 1
    try:
        return max(0, min(int(v or 0), 5))
    except ValueError:
        return 0


def _valid(text):
    try:
        return str(ipaddress.ip_address(text.strip().strip('[]')))
    except ValueError:
        return None


def visitor(handler):
    peer = handler.client_address[0]
    n = hops() or (1 if peer in LOCAL else 0)
    if not n:
        return peer
    chain = [x.strip() for x in (handler.headers.get('X-Forwarded-For') or '').split(',') if x.strip()]
    if len(chain) >= n:
        return _valid(chain[-n]) or peer
    if chain:                                   # fewer entries than proxies: the first is the nearest we have
        return _valid(chain[0]) or peer
    return _valid(handler.headers.get('X-Real-IP') or '') or peer
