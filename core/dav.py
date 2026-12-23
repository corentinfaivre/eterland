"""The CalDAV client of Eterland. HTTP/3 stays off: iCloud announces it, then its QUIC handshake is refused
from time to time (TLS_MISSING_EXTENSION, 3 syncs lost in 3 days on the server, Dec 2026). HTTP/2 does the job."""
from __future__ import annotations


def client(url: str, username: str, password: str):
    import caldav       # only needed when a CalDAV account is linked
    import niquests

    dav = caldav.DAVClient(url=url, username=username, password=password)
    dav.session.close()
    dav.session = niquests.Session(disable_http3=True)
    return dav
