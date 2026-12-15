from unittest.mock import patch

import pytest
import responses

import pandas as pd

import numerapi
from numerapi import base_api


@patch("numerapi.base_api.Api.raw_query")
def test_public_user_profile(mocked, api):
    mocked.return_value = {
        "data": {"v3UserProfile": {
            "id": "49962e16-6bc9-4a78-a751-09c20c99bcb3",
            "username": "floury_kerril_moodle",
            "startDate": "2020-05-12T01:23:00Z",
            "bio": None, "nmrStaked": None}}}

    profile = api.public_user_profile("floury_kerril_moodle")

    assert profile["id"] == "49962e16-6bc9-4a78-a751-09c20c99bcb3"
    args, _ = mocked.call_args
    # signals models must be resolved within the signals tournament (11)
    assert args[1]["tournament"] == api.tournament_id == 11


@pytest.fixture(scope='function', name="api")
def api_fixture():
    api = numerapi.SignalsAPI(verbosity='DEBUG')
    return api


@pytest.mark.live_api
def test_get_leaderboard(api):
    lb = api.get_leaderboard(1)
    assert len(lb) == 1


@responses.activate
def test_upload_predictions(api, tmpdir):
    api.token = ("", "")
    # we need to mock 3 network calls: 1. auth 2. file upload and 3. submission
    data = {"data": {"submissionUploadSignalsAuth":
            {"url": "https://uploadurl", "filename": "filename"}}}
    responses.add(responses.POST, base_api.API_TOURNAMENT_URL, json=data)
    responses.add(responses.PUT, "https://uploadurl")
    data = {"data": {"createSignalsSubmission": {"id": "1234"}}}
    responses.add(responses.POST, base_api.API_TOURNAMENT_URL, json=data)

    path = tmpdir.join("somefilepath")
    path.write("content")
    submission_id = api.upload_predictions(str(path))

    assert submission_id == "1234"
    assert len(responses.calls) == 3

#Test pandas.DataFrame version of upload_predictions
@responses.activate
def test_upload_predictions_df(api):
    api.token = ("", "")
    # we need to mock 3 network calls: 1. auth 2. file upload and 3. submission
    data = {"data": {"submissionUploadSignalsAuth":
            {"url": "https://uploadurl", "filename": "predictions.csv"}}}
    responses.add(responses.POST, base_api.API_TOURNAMENT_URL, json=data)
    responses.add(responses.PUT, "https://uploadurl")
    data = {"data": {"createSignalsSubmission": {"id": "12345"}}}
    responses.add(responses.POST, base_api.API_TOURNAMENT_URL, json=data)

    df = pd.DataFrame.from_dict({"bloomberg_ticker":[],"signal":[]})
    submission_id = api.upload_predictions(df = df)

    assert submission_id == "12345"
    assert len(responses.calls) == 3


@responses.activate
def test_signals_get_models_before_and_after_rehoming(api):
    api.token = ("", "")
    models_list = [
        {
            "name": "classic_model",
            "id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
            "tournament": 8,
            "sourceTournament": 8,
        },
        {
            "name": "signals_before",
            "id": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
            "tournament": 11,
            "sourceTournament": 11,
        },
        {
            "name": "signals_after_rehome",
            "id": "cccccccc-cccc-cccc-cccc-cccccccccccc",
            "tournament": 8,
            "sourceTournament": 11,
        },
        {
            "name": "signals_fallback",
            "id": "dddddddd-dddd-dddd-dddd-dddddddddddd",
            "tournament": 11,
        },
    ]
    responses.add(
        responses.POST,
        base_api.API_TOURNAMENT_URL,
        json={"data": {"account": {"models": models_list}}},
    )

    assert api.get_models() == {
        "signals_before": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
        "signals_after_rehome": "cccccccc-cccc-cccc-cccc-cccccccccccc",
        "signals_fallback": "dddddddd-dddd-dddd-dddd-dddddddddddd",
    }
