from unittest.mock import patch

import dns.exception
import dns.rdata
import dns.resolver
import pytest

from argus.modules import spf_dkim_dmarc_validator as validator


def txt(value):
    return dns.rdata.from_text("IN", "TXT", value)


def resolve_to(*records):
    return patch.object(validator.dns.resolver, "resolve", return_value=list(records))


def test_get_txt_returns_records_as_str():
    with resolve_to(txt('"v=spf1 include:_spf.example.com ~all"'), txt('"other"')):
        assert validator.get_txt("example.com") == [
            "v=spf1 include:_spf.example.com ~all",
            "other",
        ]


def test_get_txt_joins_split_strings():
    with resolve_to(txt('"v=DKIM1; k=rsa; p=AAAA" "BBBB"')):
        assert validator.get_txt("s._domainkey.example.com") == ["v=DKIM1; k=rsa; p=AAAABBBB"]


def test_get_txt_tolerates_non_utf8_bytes():
    with resolve_to(txt('"caf\\233"')):
        assert validator.get_txt("example.com") == ["caf\ufffd"]


@pytest.mark.parametrize(
    "error",
    [
        dns.resolver.NXDOMAIN,
        dns.resolver.NoAnswer,
        dns.resolver.NoNameservers,
        dns.exception.Timeout,
    ],
)
def test_get_txt_returns_empty_list_on_dns_errors(error):
    with patch.object(validator.dns.resolver, "resolve", side_effect=error):
        assert validator.get_txt("example.com") == []


def test_dmarc_record_is_parsed():
    with resolve_to(txt('"v=DMARC1; p=reject; pct=100; rua=mailto:d@example.com"')):
        record, policy, rua, ruf, pct = validator.parse_dmarc(
            validator.get_txt("_dmarc.example.com")
        )
    assert record.startswith("v=DMARC1")
    assert (policy, rua, ruf, pct) == ("reject", "mailto:d@example.com", "-", "100")


def test_dkim_selector_is_found():
    with resolve_to(txt('"v=DKIM1; k=rsa; p=AAAA"')):
        assert validator.check_dkim("example.com", ["default"]) == [
            ("default", "Y", "v=DKIM1; k=rsa; p=AAAA")
        ]
