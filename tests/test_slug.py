import pytest

from tools.slug import Slugger, slugify


@pytest.mark.parametrize(
    argnames=("heading", "anchor"),
    argvalues=[
        ("🧱 Architecture", "-architecture"),
        ("🎯 Goals and non-goals", "-goals-and-non-goals"),
        ("🔀 Issues and pull requests", "-issues-and-pull-requests"),
        ("🚀 CI/CD", "-cicd"),
        ("📓 Changelog & releases", "-changelog--releases"),
        ("Île-de-France, remote", "île-de-france-remote"),
        ("Пошук роботи", "пошук-роботи"),
        ("uv_build and Python 3.14", "uv_build-and-python-314"),
    ],
)
def test_slugify_matches_github(heading: str, anchor: str) -> None:
    assert slugify(text=heading) == anchor


def test_duplicates_get_a_suffix_like_on_github() -> None:
    slugger = Slugger()
    assert [slugger.slug(text="Usage") for _ in range(3)] == [
        "usage",
        "usage-1",
        "usage-2",
    ]


def test_a_suffixed_name_that_exists_is_skipped() -> None:
    slugger = Slugger()
    assert slugger.slug(text="a-1") == "a-1"
    assert slugger.slug(text="a") == "a"
    assert slugger.slug(text="a") == "a-2"
