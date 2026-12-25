# coding: utf-8
"""Ticker tests"""
import six
import json
from mock import Mock
from base64 import b64encode
from hashlib import sha1

from autobahn.websocket.protocol import WebSocketProtocol


class TestTicker:

    def test_autoping(self, protocol):
        protocol.autoPingInterval = 1
        protocol.websocket_protocols = [Mock()]
        protocol.websocket_extensions = []
        protocol._onOpen = lambda: None
        protocol._wskey = '0' * 24
        protocol.peer = Mock()

        # usually provided by the Twisted or asyncio specific
        # subclass, but we're testing the parent here...
        protocol._onConnect = Mock()
        protocol._closeConnection = Mock()

        # set up a connection
        protocol.startHandshake()

        key = protocol.websocket_key + WebSocketProtocol._WS_MAGIC
        protocol.data = (
            b"HTTP/1.1 101 Switching Protocols\x0d\x0a"
            b"Upgrade: websocket\x0d\x0a"
            b"Connection: upgrade\x0d\x0a"
            b"Sec-Websocket-Accept: " + b64encode(sha1(key).digest()) + b"\x0d\x0a\x0d\x0a"
        )
        protocol.processHandshake()

    def test_sendclose(self, protocol):
        protocol.sendClose()

        assert protocol.transport._written is not None
        assert protocol.state == protocol.STATE_CLOSING

    def test_sendMessage(self, protocol):
        assert protocol.state == protocol.STATE_OPEN

        protocol.sendMessage(six.b(json.dumps({"message": "blah"})))


def _disconnected_factory(reconnect):
    """Build a ticker factory and simulate the server dropping the connection."""
    from kiteconnect import KiteTicker

    kws = KiteTicker("<API-KEY>", "<ACCESS-TOKEN>", reconnect=reconnect)
    kws._create_connection(kws.socket_url)
    kws.factory.clientConnectionLost(Mock(), None)
    return kws.factory


def _cancel_pending_retry(factory):
    if factory._callID is not None and factory._callID.active():
        factory._callID.cancel()
        factory._callID = None


def test_reconnect_disabled_does_not_retry_after_connection_lost():
    factory = _disconnected_factory(reconnect=False)
    try:
        assert factory._callID is None
        assert factory.continueTrying == 0
    finally:
        _cancel_pending_retry(factory)


def test_reconnect_disabled_does_not_retry_after_connection_failed():
    from kiteconnect import KiteTicker

    kws = KiteTicker("<API-KEY>", "<ACCESS-TOKEN>", reconnect=False)
    kws._create_connection(kws.socket_url)
    kws.factory.clientConnectionFailed(Mock(), None)
    try:
        assert kws.factory._callID is None
    finally:
        _cancel_pending_retry(kws.factory)


def test_reconnect_enabled_retries_after_connection_lost():
    factory = _disconnected_factory(reconnect=True)
    try:
        assert factory._callID is not None
        assert factory.retries == 1
    finally:
        _cancel_pending_retry(factory)
