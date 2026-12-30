import pytest
import datetime
import os
from dateutil.tz import tzutc
import responses
import requests
import decimal
from numerapi import utils


def test_parse_datetime_string():
    s = "2017-12-24T20:48:25.90349Z"
    t = datetime.datetime(2017, 12, 24, 20, 48, 25, 903490, tzinfo=tzutc())
    assert utils.parse_datetime_string(s) == t
    assert utils.parse_datetime_string(None) is None


def test_parse_float_string():
    assert utils.parse_float_string(None) is None
    assert utils.parse_float_string("") is None
    assert utils.parse_float_string("1.23") == decimal.Decimal("1.23")
    assert utils.parse_float_string("12") == decimal.Decimal("12.0")
    assert utils.parse_float_string("1,000.0") == decimal.Decimal("1000.0")
    assert utils.parse_float_string("0.4") == decimal.Decimal("0.4")


def test_replace():
    d = None
    assert utils.replace(d, "a", float) is None
    # empty dict
    d = {}
    assert not utils.replace(d, "a", float)
    # normal case
    d = {"a": "1"}
    utils.replace(d, "a", float)
    assert d["a"] == 1.0


@responses.activate
def test_download_file(tmpdir):
    url = "https://someurl"
    responses.add(responses.GET, url)

    # convert to string to make python<3.6 happy
    path = str(tmpdir.join("somefilepath"))
    utils.download_file("https://someurl", path)
    assert os.path.exists(path)


def resume_download(tmpdir, **resume_response):
    """Downloads a 10 byte file, of which the first 4 are already there."""
    url = "https://someurl"
    path = tmpdir.join("somefilepath")
    temp_path = tmpdir.join("somefilepath.temp")
    temp_path.write("0123")
    responses.add(responses.GET, url, body="0123456789",
                  auto_calculate_content_length=True)
    responses.add(responses.GET, url, **resume_response)
    try:
        utils.download_file(url, str(path), show_progress_bars=False)
    finally:
        assert responses.calls[1].request.headers["Range"] == "bytes=4-"
    assert path.read() == "0123456789"


@responses.activate
def test_download_file_resumes(tmpdir):
    resume_download(tmpdir, body="456789", status=206)


@responses.activate
def test_download_file_restarts_if_server_ignores_range(tmpdir):
    resume_download(tmpdir, body="0123456789", status=200)


@responses.activate
def test_download_file_resume_error(tmpdir):
    with pytest.raises(requests.HTTPError):
        resume_download(tmpdir, body="<Error>SlowDown</Error>", status=503)
    # neither finished nor damaged
    assert not tmpdir.join("somefilepath").exists()
    assert tmpdir.join("somefilepath.temp").read() == "0123"


@responses.activate
def test_post_with_err_handling(caplog):
    # unreachable
    responses.add(responses.POST, "https://someurl1", status=404)
    utils.post_with_err_handling("https://someurl1", None, None)
    assert 'Http Error' in caplog.text
    caplog.clear()

    # invalid response type
    responses.add(responses.POST, "https://someurl2")
    utils.post_with_err_handling("https://someurl2", None, None)
    assert 'Oops' in caplog.text
    caplog.clear()

    # timeout
    responses.add(responses.POST, "https://someurl3",
                  body=requests.exceptions.Timeout())
    utils.post_with_err_handling("https://someurl3", None, None)
    assert 'Timeout Error' in caplog.text
    caplog.clear()

    # API down
    responses.add(responses.POST, "https://someurl4", status=500)
    utils.post_with_err_handling("https://someurl4", None, None)
    assert 'Internal Server Error' in caplog.text
    # we don't want to try parsing the response
    assert 'Did not receive a valid JSON' not in caplog.text
    caplog.clear()