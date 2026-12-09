import pytest

from app.browser.security import UnsafeTarget, normalize_url, validate_target


@pytest.mark.parametrize("url", [
    "http://localhost:8000", "http://127.0.0.1/", "http://169.254.169.254/latest/meta-data/", "http://10.0.0.5/",
    "http://192.168.1.1/", "http://[::1]/", "http://[::ffff:127.0.0.1]/", "http://0.0.0.0/", "http://foo.localhost/",
])
@pytest.mark.asyncio
async def test_internal_addresses_are_blocked(url):
    with pytest.raises(UnsafeTarget):
        await validate_target(url)


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://example.com", "javascript:alert(1)", "http://u:p@example.com", ""])
def test_bad_schemes_and_credentials(url):
    with pytest.raises(UnsafeTarget):
        normalize_url(url)


@pytest.mark.asyncio
async def test_private_allowed_only_with_flag():
    assert await validate_target("http://127.0.0.1:3000", allow_private=True) == "http://127.0.0.1:3000"


def test_scheme_is_added():
    assert normalize_url("example.com/x") == "https://example.com/x"


def test_host_port_is_not_mistaken_for_a_scheme():
    assert normalize_url("localhost:8000") == "https://localhost:8000"
    assert normalize_url("example.com:8443/x") == "https://example.com:8443/x"


@pytest.mark.parametrize("url", ["mailto:a@b.c", "data:text/html,hi", "http://example.com:99999", "http://example.com:abc"])
def test_more_rejections(url):
    with pytest.raises(UnsafeTarget):
        normalize_url(url)
