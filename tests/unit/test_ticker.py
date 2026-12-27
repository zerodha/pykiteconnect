# coding: utf-8
"""Ticker tests"""
import six
import json
import pytest
from mock import Mock
from base64 import b64encode
from hashlib import sha1

from autobahn.websocket.protocol import WebSocketProtocol

from kiteconnect import KiteTicker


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

    def test_resubscribe_retries_original_mode_after_send_failure(self):
        kiteticker = KiteTicker("api_key", "access_token")
        kiteticker.ws = Mock()
        kiteticker.subscribe([123])
        kiteticker.set_mode(kiteticker.MODE_FULL, [123])

        # The subscribe message succeeds, but the mode message fails.
        kiteticker.ws.sendMessage.side_effect = [None, IOError("disconnected")]
        with pytest.raises(IOError):
            kiteticker.resubscribe()

        kiteticker.ws = Mock()
        kiteticker.resubscribe()
        messages = [json.loads(call[0][0].decode("utf-8"))
                    for call in kiteticker.ws.sendMessage.call_args_list]
        assert messages == [
            {"a": "subscribe", "v": [123]},
            {"a": "mode", "v": [kiteticker.MODE_FULL, [123]]}
        ]
