from datetime import datetime, timedelta, timezone

from django.template import Context, Engine
from django.test import SimpleTestCase
from django.utils.safestring import SafeString

from bilbyui.templatetags.gwflow_tags import (
    EMPTY_LIST,
    EMPTY_MAPPING,
    FORMATTERS,
    boolean,
    format_value,
    get_item,
    human_value,
    link,
    list_value,
    person,
    probability,
    scientific,
    sort_items,
    status,
    text,
    utc_timestamp,
)


class GwflowFormatterTests(SimpleTestCase):
    def test_text_none(self):
        self.assertEqual(text(None), "—")

    def test_text_false(self):
        self.assertEqual(text(False), "✗ False")

    def test_text_true(self):
        self.assertEqual(text(True), "✓ True")

    def test_text_zero(self):
        self.assertEqual(text(0), "0")

    def test_text_empty_string(self):
        self.assertEqual(text(""), '""')

    def test_text_empty_list(self):
        self.assertEqual(text([]), EMPTY_LIST)

    def test_text_empty_mapping(self):
        self.assertEqual(text({}), EMPTY_MAPPING)

    def test_utc_timestamp_converts_aware_values_and_adds_suffix(self):
        value = datetime(
            2026,
            8,
            21,
            0,
            32,
            tzinfo=timezone(timedelta(hours=10)),
        )
        self.assertEqual(utc_timestamp(value), "2026-08-20 14:32:00 UTC")
        self.assertEqual(
            utc_timestamp("2026-08-20T14:32:00Z"),
            "2026-08-20 14:32:00 UTC",
        )

    def test_utc_timestamp_accepts_portal_utc_suffix(self):
        self.assertEqual(
            utc_timestamp("2026-08-10 12:00:00 UTC"),
            "2026-08-10 12:00:00 UTC",
        )

    def test_utc_timestamp_identifies_malformed_and_naive_values(self):
        self.assertEqual(
            utc_timestamp("not-a-date"),
            "Invalid timestamp: not-a-date",
        )
        self.assertTrue(utc_timestamp("2026-08-20T14:32:00").startswith("Unknown timezone:"))
        self.assertEqual(utc_timestamp(None), "—")

    def test_utc_timestamp_degrades_on_out_of_range_offset(self):
        self.assertEqual(
            utc_timestamp("2023-01-01T00:00:00+24:00"),
            "Invalid timestamp: 2023-01-01T00:00:00+24:00",
        )

    def test_utc_timestamp_degrades_on_invalid_month(self):
        self.assertEqual(
            utc_timestamp("2023-13-01T00:00:00"),
            "Invalid timestamp: 2023-13-01T00:00:00",
        )

    def test_person_name(self):
        self.assertEqual(person({"name": "Ada Lovelace"}), "Ada Lovelace")

    def test_person_display_name(self):
        self.assertEqual(
            person({"display_name": "Grace Hopper"}),
            "Grace Hopper",
        )

    def test_person_given_and_family_names(self):
        self.assertEqual(
            person(
                {
                    "givenName": "Katherine",
                    "familyName": "Johnson",
                }
            ),
            "Katherine Johnson",
        )

    def test_person_partial_name(self):
        self.assertEqual(
            person({"first_name": None, "last_name": "Ng"}),
            "Ng",
        )

    def test_person_email_without_name_uses_neutral_placeholder(self):
        self.assertEqual(
            person({"email": "researcher@example.test"}),
            "Unnamed person",
        )
        self.assertEqual(
            person({"email_address": "researcher@example.test"}),
            "Unnamed person",
        )

    def test_person_scalar(self):
        self.assertEqual(person("Single Name"), "Single Name")

    def test_person_without_name_uses_neutral_placeholder(self):
        self.assertEqual(person({"some_unrelated": "value"}), "Unnamed person")

    def test_boolean_formats_both_values_and_preserves_zero(self):
        self.assertEqual(boolean(True), "✓ True")
        self.assertEqual(boolean(False), "✗ False")
        self.assertEqual(boolean(0), "0")

    def test_probability_preserves_bounds_and_formats_decimal(self):
        self.assertEqual(probability(0), "0")
        self.assertEqual(probability(1), "1")
        self.assertEqual(probability(0.125), "0.125")

    def test_probability_clamps_negative_precision(self):
        self.assertEqual(probability(0.5, -1), "5×10⁻¹")
        self.assertEqual(probability(0.5, 3), "0.5")

    def test_probability_falls_back_to_text_for_out_of_range_and_non_numeric(self):
        self.assertEqual(probability(2), "2")
        self.assertEqual(probability(-0.5), "-0.5")
        self.assertEqual(probability(float("inf")), "inf")
        self.assertEqual(probability("not-a-number"), "not-a-number")

    def test_probability_preserves_small_nonzero_values(self):
        self.assertNotEqual(probability(0.0001), "0")
        self.assertNotEqual(probability(0.0005), "0")
        self.assertEqual(probability(0), "0")
        self.assertEqual(probability(1), "1")
        self.assertEqual(probability(0.5), "0.5")

    def test_probability_preserves_near_one_values(self):
        self.assertEqual(probability(0.9999), "0.9999")
        self.assertEqual(probability(0.999), "0.999")
        self.assertEqual(probability(1), "1")

    def test_scientific_formats_small_negative_zero_and_units(self):
        self.assertEqual(scientific(3.1e-9, "Hz"), "3.1×10⁻⁹ Hz")
        self.assertEqual(scientific(-2.5e-4, "s"), "-2.5×10⁻⁴ s")
        self.assertEqual(scientific(0, "Hz"), "0 Hz")

    def test_scientific_normalises_nonzero_subnormal_power(self):
        self.assertEqual(scientific(1e-320), "1.000e-320")
        self.assertEqual(scientific(1e-321), "9.980e-322")
        self.assertNotIn("×", scientific(1e-320))

    def test_scientific_renders_mapping_value_and_unit(self):
        self.assertEqual(
            scientific({"value": 1.2e-8, "unit": "Hz"}),
            "1.2×10⁻⁸ Hz",
        )
        self.assertEqual(
            scientific({"value": 35.2, "unit": "M_sun"}),
            "3.52×10¹ M_sun",
        )

    def test_scientific_mapping_without_unit_keeps_default_unit(self):
        self.assertEqual(
            scientific({"value": 1.2e-8}, "Hz"),
            "1.2×10⁻⁸ Hz",
        )

    def test_scientific_non_finite_value_falls_back_to_text(self):
        self.assertEqual(scientific(float("nan")), "nan")

    def test_scientific_non_numeric_value_falls_back_to_text_with_unit(self):
        self.assertEqual(
            scientific("not-a-number", "Hz"),
            "not-a-number Hz",
        )

    def test_scientific_oversized_integer_falls_back_to_text(self):
        self.assertEqual(scientific(10**400), text(10**400))

    def test_scientific_normalises_when_rounded_coefficient_reaches_ten(self):
        self.assertEqual(scientific(9.999, "", 3), "1×10¹")
        self.assertEqual(scientific(99.99, "", 3), "1×10²")
        self.assertEqual(scientific(0.9999, "", 3), "1×10⁰")
        self.assertEqual(scientific(-9.999, "", 3), "-1×10¹")
        self.assertEqual(scientific(3.1e-9, "", 3), "3.1×10⁻⁹")

    def test_list_short_long_empty_and_all_items_accessible(self):
        self.assertEqual(list_value(["H1", "L1"]), "H1, L1")
        self.assertEqual(
            list_value(["H1", "L1", "V1", "K1"], 2),
            "H1, L1, +2 more",
        )
        self.assertEqual(list_value([]), EMPTY_LIST)

    def test_probability_degrades_on_non_numeric_precision(self):
        self.assertEqual(probability(0.5, "abc"), "0.5")
        self.assertEqual(probability(0.5, None), "0.5")

    def test_scientific_degrades_on_non_numeric_precision(self):
        self.assertEqual(scientific(1234.5, "", "abc"), "1.23×10³")
        self.assertEqual(scientific(1234.5, "", 3.0), "1.23×10³")

    def test_list_value_degrades_on_non_numeric_limit(self):
        self.assertEqual(list_value(["a", "b"], "abc"), "a, b")

        rendered = str(list_value(["H1", "L1", "V1", "K1"], 2))
        self.assertEqual(rendered, "H1, L1, +2 more")

    def test_link_allows_only_http_and_https_and_escapes_values(self):
        safe = link(
            "https://example.test/?q=<script>",
            "Open <record>",
        )
        self.assertIsInstance(safe, SafeString)
        self.assertIn('rel="noopener noreferrer"', safe)
        self.assertIn('target="_blank"', safe)
        self.assertIn("&lt;script&gt;", safe)
        self.assertIn("Open &lt;record&gt;", safe)

        unsafe = link("javascript:alert(1)")
        self.assertEqual(unsafe, "javascript:alert(1)")
        template_output = (
            Engine(libraries={"gwflow_tags": ("bilbyui.templatetags.gwflow_tags")})
            .from_string("{% load gwflow_tags %}{% link value %}")
            .render(Context({"value": "<script>alert(1)</script>"}))
        )
        self.assertNotIn("<script>", template_output)
        self.assertIn("&lt;script&gt;", template_output)

    def test_link_malformed_url_degrades_to_text(self):
        self.assertEqual(link("http://[::1"), "http://[::1")

    def test_status_maps_known_and_preserves_unknown(self):
        self.assertEqual(status("running"), "Running")
        self.assertEqual(status("science-review"), "science-review")

    def test_text_is_autoescaped_by_template_engine(self):
        output = (
            Engine(libraries={"gwflow_tags": ("bilbyui.templatetags.gwflow_tags")})
            .from_string("{% load gwflow_tags %}{{ value|text }}")
            .render(Context({"value": "<strong>unsafe</strong>"}))
        )
        self.assertEqual(
            output,
            "&lt;strong&gt;unsafe&lt;/strong&gt;",
        )

    def test_human_value_never_drops_mappings_or_falsy_values(self):
        self.assertEqual(
            human_value({"count": 0, "approved": False}),
            "count: 0, approved: ✗ False",
        )
        self.assertEqual(human_value(0), "0")
        self.assertEqual(human_value(False), "✗ False")
        self.assertEqual(human_value(""), '""')
        self.assertEqual(
            human_value([0, False, ""]),
            '0, ✗ False, ""',
        )

    def test_get_item_returns_value_for_existing_key(self):
        self.assertEqual(get_item({"name": "Ada Lovelace"}, "name"), "Ada Lovelace")

    def test_get_item_returns_none_for_missing_key(self):
        self.assertIsNone(get_item({"name": "Ada Lovelace"}, "missing"))

    def test_get_item_returns_none_for_non_dict(self):
        self.assertIsNone(get_item(["name"], "name"))
        self.assertIsNone(get_item("name", "name"))
        self.assertIsNone(get_item(None, "name"))

    def test_sort_items_sorts_dict_items(self):
        self.assertEqual(
            sort_items({"b": 2, "a": 1}),
            [("a", 1), ("b", 2)],
        )

    def test_sort_items_returns_empty_list_for_non_dict(self):
        self.assertEqual(sort_items(["b", "a"]), [])
        self.assertEqual(sort_items("ab"), [])
        self.assertEqual(sort_items(None), [])

    def test_formatter_dispatch_is_explicit_and_rejects_unknown_names(self):
        self.assertEqual(
            set(FORMATTERS),
            {
                "boolean",
                "link",
                "list",
                "people",
                "person",
                "reviews",
                "probability",
                "scientific",
                "status",
                "text",
                "utc_timestamp",
            },
        )
        self.assertEqual(format_value(0, "probability"), "0")
        with self.assertRaisesRegex(
            ValueError,
            "Unknown metadata formatter",
        ):
            format_value("value", "unknown")
