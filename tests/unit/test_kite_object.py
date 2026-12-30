# coding: utf-8
import pytest
from mock import patch
import responses
import requests

from kiteconnect import KiteConnect
import kiteconnect.exceptions as ex

# Synthetic Personal Access Token: pat-<24 characters>-<32 characters>
PAT = "pat-" + "a" * 24 + "-" + "b" * 32


def get_fake_token(self, route, params=None):
    return {
        "access_token": "TOKEN",
        "login_time": None
    }


def get_fake_delete(self, route, params=None):
    return {"message": "token invalidated"}


class TestKiteConnectObject:

    def test_login_url(self, kiteconnect):
        assert kiteconnect.login_url() == "https://kite.zerodha.com/connect/login?api_key=<API-KEY>&v=3"

    def test_request_without_pooling(self, kiteconnect):
        assert isinstance(kiteconnect.reqsession, requests.Session) is True
        assert kiteconnect.reqsession.request is not None

    def test_request_pooling(self, kiteconnect_with_pooling):
        assert isinstance(kiteconnect_with_pooling.reqsession, requests.Session) is True
        assert kiteconnect_with_pooling.reqsession.request is not None
        http_adapter = kiteconnect_with_pooling.reqsession.adapters['https://']
        assert http_adapter._pool_maxsize == 10
        assert http_adapter._pool_connections == 20
        assert http_adapter._pool_block is False
        assert http_adapter.max_retries.total == 2

    @responses.activate
    def test_set_session_expiry_hook_meth(self, kiteconnect):

        def mock_hook():
            raise ex.TokenException("token expired it seems! please login again")

        kiteconnect.set_session_expiry_hook(mock_hook)

        # Now lets try raising TokenException
        responses.add(
            responses.GET,
            "{0}{1}".format(kiteconnect.root, kiteconnect._routes["portfolio.positions"]),
            body='{"error_type": "TokenException", "message": "Please login again"}',
            content_type="application/json",
            status=403
        )
        with pytest.raises(ex.TokenException) as exc:
            kiteconnect.positions()
            assert exc.message == "token expired it seems! please login again"

    def test_set_access_token_meth(self, kiteconnect):
        assert kiteconnect.access_token == "<ACCESS-TOKEN>"
        # Modify the access token now
        kiteconnect.set_access_token("<MY-ACCESS-TOKEN>")
        assert kiteconnect.access_token == "<MY-ACCESS-TOKEN>"
        # Change it back
        kiteconnect.set_access_token("<ACCESS-TOKEN>")

    @pytest.mark.parametrize("credentials,expected", [
        ({"access_token": PAT}, "token " + PAT),
        ({"api_key": "<API-KEY>", "access_token": PAT}, "token " + PAT),
        ({"api_key": PAT[:28], "access_token": PAT[29:]}, "token " + PAT[:28] + ":" + PAT[29:]),
        ({"api_key": "<API-KEY>", "access_token": "<ACCESS-TOKEN>"}, "token <API-KEY>:<ACCESS-TOKEN>"),
        ({"access_token": "<ACCESS-TOKEN>"}, None),
    ])
    @responses.activate
    def test_authorization_header(self, credentials, expected):
        kite = KiteConnect(**credentials)
        responses.add(responses.GET, kite.root + kite._routes["orders"], json={"data": []})
        kite.orders()
        assert responses.calls[0].request.headers.get("Authorization") == expected

    @responses.activate
    def test_set_access_token_switches_to_pat_and_back(self, kiteconnect):
        responses.add(responses.GET, kiteconnect.root + kiteconnect._routes["orders"], json={"data": []})
        for token in ("<ACCESS-TOKEN>", PAT, "<ACCESS-TOKEN>"):
            kiteconnect.set_access_token(token)
            kiteconnect.orders()
        assert [c.request.headers["Authorization"] for c in responses.calls] == [
            "token <API-KEY>:<ACCESS-TOKEN>", "token " + PAT, "token <API-KEY>:<ACCESS-TOKEN>"]

    @pytest.mark.parametrize("credentials", [
        {"access_token": PAT},
        {"api_key": "<API-KEY>", "access_token": PAT},
        {"api_key": PAT[:28], "access_token": PAT[29:]},
        {},
    ])
    @pytest.mark.parametrize("method,args", [
        ("login_url", ()),
        ("generate_session", ("<REQUEST-TOKEN>", "<API-SECRET>")),
        ("renew_access_token", ("<REFRESH-TOKEN>", "<API-SECRET>")),
        ("invalidate_access_token", ()),
        ("invalidate_refresh_token", ("<REFRESH-TOKEN>",)),
    ])
    def test_login_methods_need_connect_app(self, credentials, method, args):
        kite = KiteConnect(**credentials)
        with patch.object(kite, "_request") as request:
            with pytest.raises(ex.InputException, match="does not work with a PAT"):
                getattr(kite, method)(*args)
        request.assert_not_called()

    @patch.object(KiteConnect, "_post", get_fake_token)
    def test_login_flow_with_only_api_key(self):
        kite = KiteConnect(api_key="<API-KEY>")
        assert "api_key=<API-KEY>" in kite.login_url()
        kite.generate_session("<REQUEST-TOKEN>", "<API-SECRET>")
        assert kite.access_token == "TOKEN"

    def test_invalidate_access_token_rejects_pat_argument(self, kiteconnect):
        with patch.object(kiteconnect, "_request") as request:
            with pytest.raises(ex.InputException, match="does not work with a PAT"):
                kiteconnect.invalidate_access_token(PAT)
        request.assert_not_called()

    @patch.object(KiteConnect, "_post", get_fake_token)
    def test_generate_session(self, kiteconnect):
        resp = kiteconnect.generate_session(
            request_token="<REQUEST-TOKEN>",
            api_secret="<API-SECRET>"
        )
        assert resp["access_token"] == "TOKEN"
        assert kiteconnect.access_token == "TOKEN"

        # Change it back
        kiteconnect.set_access_token("<ACCESS-TOKEN>")

    @patch.object(KiteConnect, "_delete", get_fake_delete)
    def test_invalidate_token(self, kiteconnect):
        resp = kiteconnect.invalidate_access_token(access_token="<ACCESS-TOKEN>")
        assert resp["message"] == "token invalidated"
