import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

from twitter_collector import TwitterCollector


class TimelineTest(unittest.TestCase):
    @patch.dict("os.environ", {"TWITTER_PROVIDER": "blipbird", "TWITTER_API_KEY": "old",
                               "BLIPBIRD_API_KEY": "new"})
    @patch("twitter_collector.requests.get")
    def test_pages_use_only_selected_key_and_stop_on_repeated_cursor(self, get):
        calls = []

        def page(url, *, headers, params, **kwargs):
            calls.append((url, headers["X-API-Key"], params["cursor"]))
            self.assertLessEqual(len(calls), 2)
            response = Mock(status_code=200)
            tweet = {"id": str(len(calls)), "text": "example",
                     "createdAt": datetime.now(timezone.utc).strftime("%a %b %d %H:%M:%S +0000 %Y")}
            response.json.return_value = {"status": "success", "data": {"tweets": [tweet]},
                                          "has_next_page": True, "next_cursor": "next"}
            return response

        get.side_effect = page
        rows = TwitterCollector().get_influencer_tweets("example")
        self.assertEqual(rows["id"].tolist(), ["1", "2"])
        url = "https://api.blipbird.com/twitter/user/last_tweets"
        self.assertEqual(calls, [(url, "new", ""), (url, "new", "next")])

    @patch.dict("os.environ", {"TWITTER_API_KEY": "old", "BLIPBIRD_API_KEY": "",
                               "TWITTER_PROVIDER": "blipbird"})
    @patch("twitter_collector.requests.get")
    def test_missing_key_does_not_contact_either_host(self, get):
        with self.assertRaisesRegex(ValueError, "BLIPBIRD_API_KEY"):
            TwitterCollector().get_influencer_tweets("example")
        get.assert_not_called()

    @patch.dict("os.environ", {"TWITTER_PROVIDER": "", "TWITTER_API_KEY": "old",
                               "BLIPBIRD_API_KEY": "new"})
    @patch("twitter_collector.requests.get")
    def test_legacy_gone_is_terminal(self, get):
        get.return_value.status_code = 410
        self.assertTrue(TwitterCollector().get_influencer_tweets("example").empty)
        get.assert_called_once()
        self.assertTrue(get.call_args.args[0].startswith("https://api.twitterapi.io/"))
        self.assertEqual(get.call_args.kwargs["headers"]["X-API-Key"], "old")
