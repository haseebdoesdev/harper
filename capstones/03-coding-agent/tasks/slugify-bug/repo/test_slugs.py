from slugs import article_url, slugify


def test_simple_title():
    assert slugify("Hello World") == "hello-world"


def test_punctuation():
    assert slugify("Hello,  World!") == "hello-world"


def test_url():
    assert article_url("Top 10 Tips") == "/articles/top-10-tips"
