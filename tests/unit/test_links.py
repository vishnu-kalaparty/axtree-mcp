from axtree_mcp.core.links import is_local, risk, site_name
from support import every, read_csv


def _link_asks_or_not(url: str, asks: str):
    assert (risk(url, "example.com") is not None) == (asks == "yes")


def test_link_asks_or_not():
    every(("url", "asks"), read_csv("links.csv"), _link_asks_or_not)


def test_a_link_with_no_page_in_front_asks():
    assert risk("https://example.com/", None) == "it opens another site than the page in front"


def test_reasons():
    assert risk("https://example.com/a?b=1", "example.com") == "it carries a query or fragment"
    assert (
        risk("http://localhost/", "example.com")
        == "it points at this computer or a private network"
    )
    assert risk("https://example.com/" + "x/" * 40, "example.com") == (
        "its path is long or looks encoded"
    )


def test_an_unreadable_address_asks():
    assert risk("http://[::1/", "example.com") is not None


def _local_hosts(host: str):
    assert is_local(host)


def test_local_hosts():
    every(
        "host",
        [
            "localhost",
            "app.localhost",
            "printer.local",
            "127.0.0.1",
            "127.9.9.9",
            "10.1.2.3",
            "172.16.0.1",
            "172.31.255.1",
            "192.168.0.1",
            "169.254.1.1",
            "0.0.0.0",
            "::1",
            "::",
            "fe80::1",
            "fc00::1",
            "fd12::1",
            "::ffff:127.0.0.1",
            "::ffff:10.0.0.1",
            "2130706433",
            "0x7f.1",
            "0177.0.0.1",
            "[::1]",
            "10.1",
        ],
        _local_hosts,
    )


def _public_hosts(host: str):
    assert not is_local(host)


def test_public_hosts():
    every(
        "host",
        [
            "example.com",
            "172.32.0.1",
            "172.15.0.1",
            "192.169.0.1",
            "93.184.216.34",
            "2001:db8::1",
            "::ffff:8.8.8.8",
            "",
            "1.2.3.4.5",
            "300.1.1.1",
            "-1",
            "localhostx",
            "8.8.8.8",
        ],
        _public_hosts,
    )


def _the_main_name_of_a_site(url: str, name: str | None):
    assert site_name(url) == name


def test_the_main_name_of_a_site():
    every(
        ("url", "name"),
        [
            ("https://slack.com/", "slack"),
            ("https://app.slack.com/client/T1", "slack"),
            ("https://www.notion.so/page", "notion"),
            ("https://news.example.co.uk/", "example"),
            ("http://localhost:8080/", None),
            ("http://192.168.1.4/", None),
            ("http://8.8.8.8/", None),
            ("https://intranet/", None),
            ("not an address", None),
        ],
        _the_main_name_of_a_site,
    )
