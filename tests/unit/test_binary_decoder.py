"""Regression coverage for all binary market-data layouts."""

from datetime import datetime
import struct

import pytest
from kiteconnect import KiteTicker


def frame(*packets):
    """Build a binary frame with a packet count and length prefix."""
    return struct.pack(">H", len(packets)) + b"".join(
        struct.pack(">H", len(packet)) + packet for packet in packets
    )


def timestamp(epoch):
    try:
        return datetime.fromtimestamp(epoch)
    except Exception:
        return None


@pytest.mark.parametrize("segment,divisor", [
    (1, 100.0), (2, 100.0), (3, 10000000.0), (4, 100.0),
    (5, 100.0), (6, 10000.0), (7, 100.0), (8, 100.0),
    (9, 100.0), (12, 10000.0), (255, 100.0),
])
@pytest.mark.parametrize("close", [0, 1000])
@pytest.mark.parametrize("epoch", [0, 1760000001, 2**32 - 1])
def test_binary_modes(segment, divisor, close, epoch):
    ticker = KiteTicker("offline", "offline")
    token = (123 << 8) | segment
    last = 1200
    # Fields have distinct values so incorrect offsets cannot pass unnoticed.
    index_full = struct.pack(">8I", token, last, 1400, 900, 1100, close,
                             0xDEADBEEF, epoch)
    # Use the maximum values for unsigned quantities and depth order counts.
    full = struct.pack(">16I", token, last, 2**32 - 1, 1150, 15, 16, 17,
                       1100, 1300, 950, close, epoch, 18, 19, 20, epoch)
    full += b"".join(struct.pack(">IIHH", 100+i, 1200+i, 65535-i, 0xA55A)
                     for i in range(10))
    payload = frame(full[:8], index_full[:28], index_full, full[:44], full)
    common = {
        "tradable": segment != 9,
        "instrument_token": token,
        "last_price": last / divisor,
    }
    change = (last / divisor - close / divisor) * 100 / (close / divisor) if close else 0
    index_expected = {
        **common,
        "mode": "quote",
        "ohlc": {
            "high": 1400 / divisor,
            "low": 900 / divisor,
            "open": 1100 / divisor,
            "close": close / divisor,
        },
        "change": change,
    }
    quote_expected = {
        **common,
        "mode": "quote",
        "last_traded_quantity": 2**32 - 1,
        "average_traded_price": 1150 / divisor,
        "volume_traded": 15,
        "total_buy_quantity": 16,
        "total_sell_quantity": 17,
        "ohlc": {
            "open": 1100 / divisor,
            "high": 1300 / divisor,
            "low": 950 / divisor,
            "close": close / divisor,
        },
        "change": change,
    }
    depth = [
        {"quantity": 100+i, "price": (1200+i) / divisor, "orders": 65535-i}
        for i in range(10)
    ]
    assert ticker._parse_binary(payload) == [
        {**common, "mode": "ltp"},
        index_expected,
        {**index_expected, "mode": "full", "exchange_timestamp": timestamp(epoch)},
        quote_expected,
        {
            **quote_expected,
            "mode": "full",
            "last_trade_time": timestamp(epoch),
            "oi": 18,
            "oi_day_high": 19,
            "oi_day_low": 20,
            "exchange_timestamp": timestamp(epoch),
            "depth": {"buy": depth[:5], "sell": depth[5:]},
        },
    ]


@pytest.mark.parametrize("payload", [b"", b"\x00", b"\x00\x00trailing", frame(b"\x00" * 12)])
def test_heartbeat_and_unknown_packets(payload):
    assert KiteTicker("offline", "offline")._parse_binary(payload) == []


@pytest.mark.parametrize("payload", [b"\x00\x01", b"\x00\x01\x00", frame(b"\x00" * 3)])
def test_malformed_packet_errors_are_unchanged(payload):
    with pytest.raises(struct.error):
        KiteTicker("offline", "offline")._parse_binary(payload)


def test_packet_slicing_behavior_is_unchanged():
    ticker = KiteTicker("offline", "offline")
    quote = struct.pack(">11I", 2, 1000, 2, 1000, 15, 16, 17, 1100, 1300, 950, 1000)
    # A truncated declared full packet has always been interpreted by actual
    # packet size, including cases where the remaining bytes form a quote.
    assert ticker._parse_binary(struct.pack(">HH", 1, 184) + quote) == ticker._parse_binary(frame(quote))
    assert ticker._parse_binary(frame(quote) + b"trailing") == ticker._parse_binary(frame(quote))
