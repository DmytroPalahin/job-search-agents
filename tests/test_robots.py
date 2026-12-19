"""The rules of a host: a `robots.txt` read as RFC 9309 writes it.

The client asks this reader whether an address on the site of a company may be asked
(ADR-0027). Every file here is invented; three of them have the shape of the files
the hosts of the sources served on the day of the decision.
"""

from __future__ import annotations

import time

import pytest

from hustleops.adapters.robots import LIMIT, NO_RULES, PRODUCT, Rule, Rules, rules_of


def read(text: str) -> Rules:
    """The rules a file holds for the project."""
    return rules_of(body=text.encode())


# whom a file speaks to


def test_the_project_goes_by_the_name_of_its_user_agent() -> None:
    assert PRODUCT == "hustleops"


def test_a_file_with_no_rule_allows_every_path() -> None:
    for text in [
        "",
        "\n\n",
        "# nothing here\n",
        "Sitemap: https://acme.example/sitemap.xml",
    ]:
        rules: Rules = read(text)
        assert rules == NO_RULES
        assert rules.allows(path="/")
        assert rules.allows(path="/jobs.rss?offset=100")


def test_the_group_of_everybody_is_obeyed_when_no_group_names_the_project() -> None:
    rules: Rules = read("User-agent: *\nDisallow: /private/\n")
    assert not rules.allows(path="/private/")
    assert not rules.allows(path="/private/notes.html")
    assert rules.allows(path="/private")
    assert rules.allows(path="/jobs.rss")


def test_the_group_that_names_the_project_is_obeyed_and_not_the_one_of_everybody() -> (
    None
):
    rules: Rules = read(
        "User-agent: *\nDisallow: /\n\nUser-agent: hustleops\nDisallow: /drafts/\n"
    )
    assert rules.allows(path="/jobs.rss")
    assert not rules.allows(path="/drafts/1")


@pytest.mark.parametrize(
    argnames="line",
    argvalues=[
        "User-agent: HustleOps",
        "USER-AGENT: HUSTLEOPS",
        "user-agent:hustleops",
        "User-agent: hustleops/0.1",
        "  User-agent :  hustleops  # the job search agents",
    ],
)
def test_the_name_is_read_whatever_its_capitals_and_without_a_version(
    line: str,
) -> None:
    rules: Rules = read(f"{line}\nDisallow: /\n")
    assert not rules.allows(path="/jobs.rss")


@pytest.mark.parametrize(
    argnames="name", argvalues=["hustle", "hustleopsbot", "nothustleops", "ops"]
)
def test_a_name_that_only_looks_like_the_one_of_the_project_is_another_program(
    name: str,
) -> None:
    rules: Rules = read(f"User-agent: {name}\nDisallow: /\n")
    assert rules.allows(path="/jobs.rss")


def test_a_file_that_speaks_to_others_only_asks_nothing_of_the_project() -> None:
    rules: Rules = read("User-agent: ExampleBot\nDisallow: /\n")
    assert rules == NO_RULES


def test_several_names_above_the_same_rules_share_them() -> None:
    rules: Rules = read(
        "User-agent: ExampleBot\n"
        "User-agent: hustleops\n"
        "Disallow: /closed/\n"
        "User-agent: OtherBot\n"
        "Disallow: /\n"
    )
    assert not rules.allows(path="/closed/door")
    assert rules.allows(path="/open")


def test_two_groups_for_the_same_name_are_read_as_one() -> None:
    rules: Rules = read(
        "User-agent: *\n"
        "Disallow: /a/\n"
        "\n"
        "User-agent: ExampleBot\n"
        "Disallow: /\n"
        "\n"
        "User-agent: *\n"
        "Disallow: /b/\n"
    )
    assert not rules.allows(path="/a/1")
    assert not rules.allows(path="/b/1")
    assert rules.allows(path="/c/1")


def test_a_rule_above_the_first_name_belongs_to_nobody() -> None:
    rules: Rules = read("Disallow: /\nUser-agent: *\nDisallow: /private/\n")
    assert rules.allows(path="/jobs.rss")
    assert not rules.allows(path="/private/")


def test_a_line_that_is_no_rule_ends_no_group() -> None:
    """A `Sitemap` between two names is passed over: both names keep the rules below."""
    text: str = (
        "User-agent: ExampleBot\n"
        "Sitemap: https://acme.example/sitemap.xml\n"
        "Content-Signal: search=yes, ai-train=no\n"
        "User-agent: *\n"
        "Disallow: /closed/\n"
    )
    assert not read(text).allows(path="/closed/")
    assert not rules_of(body=text.encode(), product="ExampleBot").allows(
        path="/closed/"
    )


# which rule decides


def test_the_longest_rule_that_matches_decides_whatever_the_order() -> None:
    for text in [
        "User-agent: *\nAllow: /\nDisallow: /api/\nAllow: /api/offers/\n",
        "User-agent: *\nAllow: /api/offers/\nDisallow: /api/\nAllow: /\n",
    ]:
        rules: Rules = read(text)
        assert rules.allows(path="/api/offers/")
        assert not rules.allows(path="/api/candidates/")
        assert rules.allows(path="/o/a-posting")


def test_a_file_that_forbids_everything_but_one_address_allows_that_address() -> None:
    rules: Rules = read("User-agent: *\nDisallow: /\nAllow: /jobs.rss\n")
    assert rules.allows(path="/jobs.rss")
    assert rules.allows(path="/jobs.rss?offset=100&per_page=100")
    assert not rules.allows(path="/jobs")
    assert not rules.allows(path="/")


def test_allow_wins_over_a_disallow_of_the_same_length() -> None:
    rules: Rules = read("User-agent: *\nDisallow: /jobs\nAllow: /jobs\n")
    assert rules.allows(path="/jobs.rss")


def test_a_rule_with_no_path_says_nothing() -> None:
    rules: Rules = read("User-agent: *\nDisallow:\n")
    assert rules == NO_RULES
    assert read("User-agent: *\nDisallow: /\nAllow:\n").allows(path="/x") is False


def test_a_path_is_matched_with_its_capitals() -> None:
    rules: Rules = read("User-agent: *\nDisallow: /Private/\n")
    assert not rules.allows(path="/Private/x")
    assert rules.allows(path="/private/x")


def test_what_follows_the_question_mark_is_part_of_what_is_matched() -> None:
    rules: Rules = read("User-agent: *\nDisallow: /jobs.rss?offset=\n")
    assert rules.allows(path="/jobs.rss")
    assert not rules.allows(path="/jobs.rss?offset=100")


def test_the_file_itself_may_always_be_asked() -> None:
    rules: Rules = read("User-agent: *\nDisallow: /\n")
    assert rules.allows(path="/robots.txt")
    assert not rules.allows(path="/robots.txt.bak")


# the two characters that stand for something else


@pytest.mark.parametrize(
    argnames=("pattern", "path", "matches"),
    argvalues=[
        ("/*.rss", "/jobs.rss", True),
        ("/*.rss", "/en/jobs.rss?offset=1", True),
        ("/*.rss", "/jobs.xml", False),
        ("/*.rss$", "/jobs.rss", True),
        ("/*.rss$", "/jobs.rss?offset=1", False),
        ("/jobs$", "/jobs", True),
        ("/jobs$", "/jobs/1", False),
        ("/a*b*c", "/a-b-c", True),
        ("/a*b*c", "/abc/d", True),
        ("/a*b*c", "/acb", False),
        ("*/internal/", "/jobs/internal/1", True),
        ("/*", "/", True),
        ("/$", "/", True),
        ("/$", "/x", False),
        ("/a$b", "/a$b", True),
        ("/a$b", "/a", False),
        ("jobs", "/jobs", False),
    ],
)
def test_a_star_is_any_characters_and_a_dollar_at_the_end_is_the_end(
    pattern: str, path: str, matches: bool
) -> None:
    assert Rule(allow=False, pattern=pattern).matches(path=path) is matches
    rules: Rules = read(f"User-agent: *\nDisallow: {pattern}\n")
    assert rules.allows(path=path) is not matches


def test_a_rule_full_of_stars_is_read_as_fast_as_any_other() -> None:
    rule: Rule = Rule(allow=False, pattern="/" + "*a" * 200 + "$")
    started: float = time.perf_counter()
    assert not rule.matches(path="/" + "a" * 5000 + "b")
    assert time.perf_counter() - started < 5.0


# one address, one spelling


@pytest.mark.parametrize(
    argnames=("pattern", "path"),
    argvalues=[
        ("/caf%C3%A9/", "/café/menu"),
        ("/café/", "/caf%c3%a9/menu"),
        ("/%7Ejoe/", "/~joe/x"),
        ("/~joe/", "/%7ejoe/x"),
        ("/a%2fb", "/a%2Fb"),
    ],
)
def test_an_address_written_two_ways_is_one_address(pattern: str, path: str) -> None:
    rules: Rules = read(f"User-agent: *\nDisallow: {pattern}\n")
    assert not rules.allows(path=path)


def test_a_slash_written_as_an_octet_is_not_a_slash() -> None:
    rules: Rules = read("User-agent: *\nDisallow: /a/b\n")
    assert rules.allows(path="/a%2Fb")


# what a file is written with


def test_comments_blank_lines_and_the_ends_of_lines_of_every_system_are_read() -> None:
    rules: Rules = read(
        "# the rules of Acme\r\n"
        "\r\n"
        "User-agent: * # everybody\r\n"
        "Disallow: /app/ # the application\r"
        "Disallow: /messages/\n"
    )
    assert not rules.allows(path="/app/x")
    assert not rules.allows(path="/messages/x")
    assert rules.allows(path="/jobs.rss")


def test_a_mark_of_byte_order_and_bytes_that_are_not_text_do_not_hide_the_rules() -> (
    None
):
    body: bytes = (
        b"\xef\xbb\xbfUser-agent: *\n"
        b"\xff\xfe a line nobody can read \xff\n"
        b"Disallow: /closed/\n"
    )
    rules: Rules = rules_of(body=body)
    assert not rules.allows(path="/closed/x")
    assert rules.allows(path="/open")


def test_a_line_without_a_colon_or_with_an_unknown_key_is_passed_over() -> None:
    rules: Rules = read(
        "User-agent: *\n"
        "Disallow /nothing\n"
        "Dissallow: /nothing\n"
        "Host: acme.example\n"
        "Disallow: /closed/\n"
    )
    assert rules == Rules(rules=(Rule(allow=False, pattern="/closed/"),))


def test_what_is_past_the_limit_of_the_reader_is_not_read() -> None:
    assert LIMIT == 500 * 1024
    head: bytes = b"User-agent: *\nDisallow: /early/\n"
    filler: bytes = b"# " + b"x" * 78 + b"\n"
    body: bytes = head + filler * (LIMIT // len(filler) + 1) + b"Disallow: /late/\n"
    rules: Rules = rules_of(body=body)
    assert not rules.allows(path="/early/x")
    assert rules.allows(path="/late/x")


# the pause a host asks for


def test_the_crawl_delay_of_the_group_is_the_pause_the_host_asks_for() -> None:
    rules: Rules = read(
        "User-agent: ExampleBot\n"
        "Crawl-delay: 30\n"
        "\n"
        "User-agent: *\n"
        "Crawl-delay: 2.5\n"
        "Disallow: /app/\n"
    )
    assert rules.delay == 2.5
    assert not rules.allows(path="/app/")


def test_a_file_without_a_crawl_delay_asks_for_no_pause() -> None:
    assert read("User-agent: *\nDisallow: /app/\n").delay is None
    assert NO_RULES.delay is None


def test_the_longest_of_two_delays_is_kept() -> None:
    rules: Rules = read(
        "User-agent: *\nCrawl-delay: 1\n\nUser-agent: *\nCrawl-delay: 10\n"
    )
    assert rules.delay == 10


@pytest.mark.parametrize(
    argnames="value", argvalues=["soon", "", "-1", "nan", "inf", "1 second"]
)
def test_a_delay_that_is_no_number_of_seconds_is_passed_over(value: str) -> None:
    rules: Rules = read(f"User-agent: *\nCrawl-delay: {value}\nDisallow: /app/\n")
    assert rules.delay is None
    assert not rules.allows(path="/app/")


def test_a_crawl_delay_closes_the_names_above_it_as_a_rule_does() -> None:
    rules: Rules = read(
        "User-agent: ExampleBot\nCrawl-delay: 30\nUser-agent: *\nDisallow: /app/\n"
    )
    assert rules.delay is None
    assert rules_of(body=b"User-agent: a\nCrawl-delay: 3\n", product="a").delay == 3


# the files of the hosts, as they stood on the day of the decision


def test_a_career_site_that_closes_its_application_leaves_its_feed_open() -> None:
    rules: Rules = read(
        "User-Agent: ExampleBot\n"
        "Disallow: /\n"
        "\n"
        "User-Agent: *\n"
        "Disallow: /app/\n"
        "Disallow: /messages/\n"
        "Disallow: /jobs/internal/\n"
        "Content-Signal: search=yes, ai-train=no, ai-input=yes\n"
        "\n"
        "Sitemap: https://career.acme.example/sitemap.xml\n"
    )
    assert rules.allows(path="/jobs.rss")
    assert rules.allows(path="/jobs.rss?offset=100")
    assert not rules.allows(path="/jobs/internal/4012")
    assert not rules.allows(path="/app/")


def test_a_career_site_that_closes_one_folder_leaves_its_offers_open() -> None:
    rules: Rules = read("User-Agent: *\n\nDisallow: /v/\n\n")
    assert rules.allows(path="/api/offers/")
    assert not rules.allows(path="/v/4012")


def test_a_host_that_opens_to_one_program_only_is_closed_to_the_project() -> None:
    rules: Rules = read(
        "User-agent: ExampleBot\nAllow: /v1/companies/\nUser-agent: *\nDisallow: /\n"
    )
    assert not rules.allows(path="/v1/companies/acme/postings")
