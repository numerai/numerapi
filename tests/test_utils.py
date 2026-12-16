import gzip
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


@pytest.mark.parametrize("status,body", [(206, b"def"), (200, b"abcdef")])
@responses.activate
def test_resume_download(tmp_path, status, body):
    url = "https://example.com/data"
    path = tmp_path / "data"
    (tmp_path / "data.temp").write_bytes(b"abc")
    responses.get(url, headers={"Content-Length": "6"})
    responses.get(url, status=status, body=body,
                  headers={"Content-Range": "Bytes 3-5/6"} if status == 206 else {})

    utils.download_file(url, str(path))
    assert responses.calls[1].request.req_kwargs["verify"]
    assert responses.calls[1].request.headers["Range"] == "bytes=3-"
    assert path.read_bytes() == b"abcdef"


@pytest.mark.parametrize("status,content_range", [
    (403, ""), (206, "bytes 2-5/6"), (206, "bytes 3-5/6"),
])
@responses.activate
def test_bad_resume_preserves_destination(tmp_path, status, content_range):
    url = "https://example.com/data"
    path = tmp_path / "data"
    path.write_bytes(b"old")
    (tmp_path / "data.temp").write_bytes(b"abc")
    responses.get(url, headers={"Content-Length": "6"})
    responses.get(url, status=status, body=b"d",
                  headers={"Content-Range": content_range})

    with pytest.raises(IOError):
        utils.download_file(url, str(path))
    assert path.read_bytes() == b"old"


@responses.activate
def test_encoded_download_restarts(tmp_path):
    body = gzip.compress(b"abcdef")
    url = "https://example.com/data"
    responses.get(url, body=body, headers={
        "Content-Encoding": "gzip", "Content-Length": str(len(body)),
    })
    (tmp_path / "data.temp").write_bytes(b"abc")
    utils.download_file(url, str(tmp_path / "data"))
    assert (tmp_path / "data").read_bytes() == b"abcdef"
