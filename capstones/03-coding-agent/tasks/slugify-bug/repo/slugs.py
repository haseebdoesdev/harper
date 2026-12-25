"""URL slugs for article titles."""


def slugify(title: str) -> str:
    """Turn a title into a URL slug: "Hello World" becomes "hello-world"."""
    return title.lower().replace(" ", "-")


def article_url(title: str) -> str:
    return f"/articles/{slugify(title)}"
