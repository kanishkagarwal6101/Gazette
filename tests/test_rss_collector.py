from datetime import datetime, timezone

from app.collectors.rss import TRANSFER_TITLE, parse_feed

RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <item>
      <title><![CDATA[Man City &amp; Liverpool eye Kayode - Saturday's gossip]]></title>
      <link>https://www.bbc.co.uk/sport/football/articles/example?at_medium=RSS</link>
      <description><![CDATA[<p>Kayode is a <b>target</b>.</p>]]></description>
      <pubDate>Sat, 12 Dec 2026 08:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Arsenal hit four in win over Everton</title>
      <link>https://www.skysports.com/football/news/everton-win</link>
      <description>A match report.</description>
      <pubDate>Sat, 12 Dec 2026 09:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Papers: Arsenal hold further talks over Brazilian teenager</title>
      <link>https://www.skysports.com/football/news/papers</link>
      <description>A round-up.</description>
      <pubDate>Sat, 12 Dec 2026 07:00:00 GMT</pubDate>
    </item>
    <item>
      <title>No date on this one</title>
      <link>https://example.com/missing-date</link>
      <description>Skip me.</description>
    </item>
  </channel>
</rss>
"""


def test_parse_feed_keeps_every_dated_item_when_unfiltered() -> None:
    articles = parse_feed(RSS, title_pattern=None)

    assert [article.title for article in articles] == [
        "Man City & Liverpool eye Kayode - Saturday's gossip",
        "Arsenal hit four in win over Everton",
        "Papers: Arsenal hold further talks over Brazilian teenager",
    ]
    gossip = articles[0]
    assert gossip.url == "https://www.bbc.co.uk/sport/football/articles/example"
    assert gossip.summary == "Kayode is a target."
    assert gossip.body is None
    assert gossip.published_at == datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc)


def test_parse_feed_keeps_transfer_titles_only() -> None:
    articles = parse_feed(RSS, title_pattern=TRANSFER_TITLE)

    assert [article.title for article in articles] == [
        "Man City & Liverpool eye Kayode - Saturday's gossip",
        "Papers: Arsenal hold further talks over Brazilian teenager",
    ]
