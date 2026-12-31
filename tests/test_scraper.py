import unittest

from scraper import normalize, plain_text

class CatalogParsingTests(unittest.TestCase):
    def test_plain_text_removes_html(self):
        self.assertEqual(plain_text("<p>ADH1B <strong>rs1229984</strong></p>"), "ADH1B rs1229984")

    def test_normalize_extracts_gene_snp_and_price(self):
        product = {
            "id": 1, "sku": "T-1", "name": "Метаболизм алкоголя",
            "short_description": "<p>ADH1B rs1229984; ALDH2 rs671</p>",
            "description": "", "permalink": "https://cerbalab.ru/product/example/",
            "prices": {"price": "150000", "regular_price": "150000",
                       "sale_price": "150000", "currency_code": "RUB",
                       "currency_minor_unit": 2},
            "categories": [{"name": "Генетика"}], "is_in_stock": True,
        }
        row = normalize(product)
        self.assertEqual(row["price"], "1500.00")
        self.assertEqual(row["genes_detected"], "ADH1B; ALDH2")
        self.assertEqual(row["rsids_detected"], "rs1229984; rs671")
        self.assertIn("alcohol_dependence_metabolism", row["topic_flags"])

if __name__ == "__main__":
    unittest.main()
