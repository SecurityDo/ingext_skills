"""Unit tests for the Defender source and the edition-less support rule.

  FLUENCY_BRAND_DIR=<fluency-report>/scripts python3 -m unittest test_build_report   (run inside scripts/)
"""
import datetime
import unittest

import build_report as br

AS_OF = datetime.date(2026, 12, 10)


def defender(**kw):
    rec = {"id": "a", "computerDnsName": "h1", "osPlatform": "Windows11", "osBuild": 26200, "version": "25H2",
           "lastSeen": "2026-12-01T05:04:46.7182646Z", "onboardingStatus": "Onboarded"}
    rec.update(kw)
    return br.norm_defender(rec)


def status(rec):
    return br.support(dict(rec), AS_OF)


class DefenderNormaliser(unittest.TestCase):
    def test_seven_digit_fractional_seconds_parse(self):
        self.assertEqual(defender()["last"], datetime.datetime(2026, 12, 1, 5, 4, 46, 718264))

    def test_platform_separates_client_from_server_on_shared_builds(self):
        self.assertEqual(status(defender(osPlatform="WindowsServer2019", osBuild=17763))[:2], ("supported", "Windows Server 2019"))
        self.assertEqual(status(defender(osPlatform="WindowsServer2025", osBuild=26100))[:2], ("supported", "Windows Server 2025"))
        self.assertEqual(status(defender(osPlatform="Windows10", osBuild=17763))[0], "eol")   # a Windows 10 1809 client

    def test_named_release_supplies_a_missing_build(self):
        r = defender(osPlatform="WindowsServer2012R2", osBuild=None, version="Other")
        self.assertEqual((r["build"], status(r)[0]), (9600, "eol"))
        self.assertEqual(defender(osPlatform="WindowsServer2016", osBuild=0)["build"], 14393)

    def test_plain_windows_without_a_build_is_unknown_never_supported(self):
        for plat in ("Windows", "Windows10"):
            r = defender(osPlatform=plat, osBuild=None, version="Other")
            self.assertEqual(status(r)[0], "unknown", plat)

    def test_pre_windows_7_is_end_of_support(self):
        self.assertEqual(status(defender(osPlatform="WindowsXp", osBuild=None))[0], "eol")
        self.assertEqual(status(defender(osPlatform="Windows2003", osBuild=3790))[0], "eol")

    def test_non_windows_families(self):
        for plat, fam in (("Android", "mobile"), ("AppleiOS", "mobile"), ("Ubuntu", "linux"), ("RedHatEnterpriseLinux", "linux"),
                          ("macOS", "mac"), ("WindowsCE", "other"), ("CiscoMeraki", "other"), ("Other", "other")):
            self.assertEqual(defender(osPlatform=plat, osBuild=None)["fam"], fam, plat)

    def test_mac_major_version_from_named_releases(self):
        self.assertEqual(status(defender(osPlatform="macOS", osBuild=None, version="Tahoe 26.6"))[0], "supported")
        self.assertEqual(status(defender(osPlatform="MacOs", osBuild=None, version="12.0"))[0], "eol")
        self.assertEqual(status(defender(osPlatform="MacOs", osBuild=None, version="Other"))[0], "not_assessed")


class EditionLessSources(unittest.TestCase):
    def test_pro_ended_enterprise_running_is_verify_not_eol(self):
        # Windows 11 24H2: Home/Pro ended 2026-10-13, Enterprise runs to 2027-10-12.
        st, _, _, note = status(defender(osPlatform="Windows11", osBuild=26100))
        self.assertEqual(st, "verify")
        self.assertIn("2027-10-12", note)

    def test_both_ended_is_eol(self):
        self.assertEqual(status(defender(osPlatform="Windows11", osBuild=22631))[0], "eol")   # Enterprise ended 2026-11-10

    def test_a_source_with_the_edition_keeps_the_date_for_it(self):
        pro = dict(defender(osPlatform="Windows11", osBuild=26100), ed=True, product="Windows 11 Pro")
        ent = dict(pro, product="Windows 11 Enterprise")
        self.assertEqual(status(pro)[0], "eol")
        self.assertEqual(status(ent)[0], "supported")


class Misc(unittest.TestCase):
    def test_onboarding_is_kept(self):
        self.assertEqual(defender(onboardingStatus="CanBeOnboarded")["onboarding"], "CanBeOnboarded")


if __name__ == "__main__":
    unittest.main()
