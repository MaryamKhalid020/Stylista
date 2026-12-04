import sys
import unittest
from pathlib import Path

import numpy as np

ML_DIR = Path(__file__).resolve().parents[1]
if str(ML_DIR) not in sys.path:
    sys.path.insert(0, str(ML_DIR))

from inference.category_inference import resolve_categories  # noqa: E402
from inference.recommendation import (  # noqa: E402
    FeedbackProfile,
    WardrobeItem,
    generate_candidates,
    match_inspiration,
    recommend_outfits,
    zero_shot_category,
)
from inference.structural_validation import validate_outfit_structure  # noqa: E402


def _check(names, complete=False):
    return validate_outfit_structure(
        names, resolve_categories(names), require_complete=complete
    )


def _vec(index: int) -> np.ndarray:
    v = np.zeros(512, dtype=np.float32)
    v[index] = 1.0
    return v


def _item(item_id, category, index=None, color="#224488"):
    return WardrobeItem(
        item_id=item_id,
        category_name=category,
        label=f"{category} {item_id}",
        embedding=_vec(index if index is not None else item_id),
        color_hex=color,
    )


def _fake_predict(features):
    # Deterministic stand-in for LightGBM: higher clip similarity -> higher score.
    score = float(np.clip(0.5 + 0.5 * (features["clip_cosine_mean"] or 0.0), 0, 1))
    return {"compatibility_class": int(score >= 0.5), "score": score}


class StructuralValidationTests(unittest.TestCase):
    INVALID = [
        ["Saree", "Tops"],
        ["Saree", "Bottoms"],
        ["Gown", "Kurti", "Shalwar"],
        ["Lehenga", "Palazzo", "Saree Blouse"],
        ["Khussa", "Shoes", "Kurti", "Shalwar"],
        ["Dresses", "Bottoms"],
        ["Dresses", "Tops"],
        ["Dresses", "Dresses"],
        ["Shalwar Kameez", "Shalwar"],
        ["Shalwar Kameez", "Bottoms"],
        ["Shalwar Kameez", "Kurti"],
        ["Shalwar Kameez", "Dresses"],
        ["Tops", "Kurti", "Bottoms"],
        ["Kameez", "Tops"],
        ["Shalwar", "Bottoms", "Tops"],
        ["Shoes", "Shoes", "Tops", "Bottoms"],
        ["Shoes", "Bags"],
        ["Shoes"],
        ["Outerwear", "Outerwear", "Tops", "Bottoms"],
        ["Dupatta", "Dupatta", "Kameez", "Shalwar"],
        ["Bags", "Bags", "Dresses"],
    ]
    VALID = [
        ["Saree", "Saree Blouse"],
        ["Saree", "Saree Blouse", "Petticoat"],
        ["Gown", "Shalwar", "Dupatta"],
        ["Sherwani", "Shalwar", "Khussa"],
        ["Lehenga", "Saree Blouse", "Dupatta"],
        ["Kurta (Men)", "Shalwar", "Waistcoat"],
        ["Suit", "Tops"],
        ["Kurti", "Palazzo"],
        ["Tops", "Bottoms"],
        ["Tops", "Bottoms", "Shoes"],
        ["Tops", "Bottoms", "Outerwear"],
        ["Dresses", "Shoes"],
        ["Dresses", "Outerwear"],
        ["Shalwar Kameez", "Dupatta"],
        ["Shalwar Kameez", "Shoes"],
        ["Kurti", "Shalwar"],
        ["Kameez", "Shalwar", "Dupatta"],
        ["Kurti", "Bottoms", "Shoes"],
        ["Tops", "Shalwar"],
    ]

    def test_invalid_combinations_are_rejected(self):
        for names in self.INVALID:
            with self.subTest(names=names):
                self.assertFalse(_check(names)["is_valid"])

    def test_valid_combinations_pass(self):
        for names in self.VALID:
            with self.subTest(names=names):
                result = _check(names, complete=True)
                self.assertTrue(result["is_valid"], result["issues"])

    def test_partial_outfits_fail_only_when_complete_required(self):
        for names in (["Tops", "Shoes"], ["Bottoms", "Shoes"], ["Tops", "Outerwear"]):
            with self.subTest(names=names):
                self.assertTrue(_check(names)["is_valid"])
                self.assertFalse(_check(names, complete=True)["is_valid"])


class RecommendationTests(unittest.TestCase):
    def test_every_candidate_is_structurally_valid_and_from_wardrobe(self):
        wardrobe = [
            _item(1, "Tops"), _item(2, "Tops"), _item(3, "Bottoms"),
            _item(4, "Shalwar"), _item(5, "Dresses"), _item(6, "Shoes"),
            _item(7, "Shalwar Kameez"), _item(8, "Dupatta"), _item(9, "Outerwear"),
            _item(10, "Kurti"), _item(11, "Bags"),
        ]
        ids = {item.item_id for item in wardrobe}
        candidates, _ = generate_candidates(wardrobe)
        self.assertGreater(len(candidates), 10)
        for candidate in candidates:
            combo = candidate["items"]
            names = [item.category_name for item in combo]
            self.assertIn(len(combo), (2, 3, 4))
            self.assertTrue(set(i.item_id for i in combo) <= ids)
            self.assertTrue(_check(names, complete=True)["is_valid"], names)

    def test_not_enough_clothes_returns_helpful_message(self):
        result = recommend_outfits([_item(1, "Tops"), _item(2, "Shoes")], _fake_predict)
        self.assertEqual([], result["recommendations"])
        self.assertIn("bottom", result["message"].lower())

        result = recommend_outfits([_item(1, "Bottoms")], _fake_predict)
        self.assertIn("top", result["message"].lower())

    def test_ranking_and_dislike_exclusion(self):
        wardrobe = [_item(1, "Tops", 0), _item(2, "Bottoms", 0), _item(3, "Bottoms", 5)]
        result = recommend_outfits(wardrobe, _fake_predict, piece_counts=[2])
        top = result["recommendations"][0]
        self.assertEqual([1, 2], top["item_ids"])  # identical embeddings rank first

        feedback = FeedbackProfile(disliked={frozenset({1, 2})})
        result = recommend_outfits(
            wardrobe, _fake_predict, feedback=feedback, piece_counts=[2]
        )
        self.assertNotIn([1, 2], [r["item_ids"] for r in result["recommendations"]])

    def test_likes_boost_future_suggestions(self):
        wardrobe = [_item(1, "Tops", 0), _item(2, "Bottoms", 0), _item(3, "Bottoms", 5, color="#AA2222")]
        def rank_of(result, ids):
            return next(r["rank_score"] for r in result["recommendations"] if r["item_ids"] == ids)

        before = recommend_outfits(wardrobe, _fake_predict, piece_counts=[2])
        feedback = FeedbackProfile(liked={frozenset({1, 3})})
        after = recommend_outfits(
            wardrobe, _fake_predict, feedback=feedback, piece_counts=[2]
        )
        self.assertGreater(rank_of(after, [1, 3]), rank_of(before, [1, 3]) + 0.1)
        self.assertIn("Matches outfits you liked before.", next(
            r["reasons"] for r in after["recommendations"] if r["item_ids"] == [1, 3]
        ))

        # Close call: a like flips the order.
        close = [_item(1, "Tops", 0), _item(2, "Bottoms", 1), _item(3, "Bottoms", 2, color="#AA2222")]
        flipped = recommend_outfits(
            close, _fake_predict, feedback=FeedbackProfile(liked={frozenset({1, 3})}),
            piece_counts=[2],
        )
        self.assertEqual([1, 3], flipped["recommendations"][0]["item_ids"])

    def test_occasion_changes_ranking(self):
        wardrobe = [
            _item(1, "Tops", 0), _item(2, "Bottoms", 0),
            _item(3, "Kurti", 1), _item(4, "Shalwar", 1),
        ]

        def text_embedder(prompts):
            return np.stack([_vec(1) for _ in prompts])  # "festive" lives on axis 1

        plain = recommend_outfits(wardrobe, _fake_predict, piece_counts=[2])
        festive = recommend_outfits(
            wardrobe, _fake_predict, occasion="Festive",
            text_embedder=text_embedder, piece_counts=[2],
        )
        self.assertEqual([3, 4], festive["recommendations"][0]["item_ids"])
        self.assertNotEqual(
            [r["item_ids"] for r in plain["recommendations"]],
            [r["item_ids"] for r in festive["recommendations"]],
        )

    def test_inspiration_reports_close_match_and_alternatives(self):
        wardrobe = [_item(1, "Tops", 0), _item(2, "Tops", 3), _item(3, "Bottoms", 4)]
        result = match_inspiration(_vec(0), wardrobe)
        tops = next(g for g in result["groups"] if g["category"] == "tops")
        self.assertTrue(tops["has_close_match"])
        self.assertEqual(1, tops["matches"][0]["item_id"])
        bottoms = next(g for g in result["groups"] if g["category"] == "bottoms")
        self.assertFalse(bottoms["has_close_match"])
        self.assertEqual("alternative", bottoms["matches"][0]["match_type"])
        self.assertEqual([1, 3], result["suggested_outfit_item_ids"])

    def test_zero_shot_category_picks_closest_prompt(self):
        names = ["Tops", "Shoes", "Kurti"]

        def text_embedder(prompts):
            return np.stack([_vec(i) for i in range(len(prompts))])

        ranked = zero_shot_category(_vec(2), names, text_embedder)
        self.assertEqual("Kurti", ranked[0]["category_name"])
        self.assertAlmostEqual(1.0, sum(r["confidence"] for r in ranked), places=5)


class TemplateRecommenderTests(unittest.TestCase):
    def _w(self, item_id, category, model_label=None, color="#224488", busy=0.2, formality=0, index=None):
        return WardrobeItem(
            item_id=item_id, category_name=category, label=f"{category} {item_id}",
            embedding=_vec(index if index is not None else item_id), color_hex=color,
            model_label=model_label, busy=busy, formality=formality,
        )

    def test_desi_ensembles_are_generated(self):
        wardrobe = [
            self._w(1, "Saree", "saree", "#C81E28", 0.8, 2),
            self._w(2, "Saree Blouse", "blouse", "#C8A550", 0.3, 2),
            self._w(3, "Lehenga", "lehenga", "#B01E50", 0.9, 3),
            self._w(4, "Dupatta", "dupattas", "#F5F5F0", 0.2, 2),
            self._w(5, "Kurti", "women_kurta", "#EB78A5", 0.7, 1),
            self._w(6, "Shalwar", "leggings_and_salwars", "#F5F5F0", 0.1, 1),
            self._w(7, "Khussa", "mojaris_women", "#C8A550", 0.5, 2),
        ]
        result = recommend_outfits(wardrobe, _fake_predict, max_results=20)
        templates = {r["template"] for r in result["recommendations"]}
        self.assertIn("Saree + blouse", templates)
        self.assertIn("Lehenga + blouse + dupatta", templates)
        self.assertIn("Kurta + bottom (+ dupatta)", templates)
        for r in result["recommendations"]:
            names = [i.split(" ")[0] for i in r["labels"]]
            self.assertTrue(r["reasons"])
            self.assertTrue(_check([n if n != "Saree" else "Saree" for n in
                [next(w.category_name for w in wardrobe if w.item_id == i) for i in r["item_ids"]]],
                complete=True)["is_valid"])

    def test_model_label_used_only_when_it_agrees_with_category(self):
        from inference.recommendation import role_and_label

        kurta = self._w(1, "Kurta (Men)", "kurta_men")
        self.assertEqual("m_kurta", role_and_label(kurta)[0])
        edited = self._w(2, "Shalwar", "women_kurta")  # user corrected the category
        self.assertEqual("bottom_salwar", role_and_label(edited)[0])

    def test_occasion_prefers_matching_formality(self):
        wardrobe = [
            self._w(1, "Tops", "WOMEN-Tees_Tanks", formality=0, index=0),
            self._w(2, "Bottoms", "WOMEN-Denim", formality=0, index=0),
            self._w(3, "Kurti", "women_kurta", formality=2, index=0),
            self._w(4, "Shalwar", "leggings_and_salwars", formality=2, index=0),
        ]
        casual = recommend_outfits(wardrobe, _fake_predict, occasion="University", piece_counts=[2])
        festive = recommend_outfits(wardrobe, _fake_predict, occasion="Festive", piece_counts=[2])
        self.assertEqual([1, 2], casual["recommendations"][0]["item_ids"])
        self.assertEqual([3, 4], festive["recommendations"][0]["item_ids"])


class OccasionLearningTests(unittest.TestCase):
    def _w(self, item_id, category, label, color, formality=1, index=None):
        return WardrobeItem(item_id, category, f"{category} {item_id}",
                            _vec(index if index is not None else item_id), color,
                            model_label=label, formality=formality)

    def _wardrobe(self):
        return [
            self._w(1, "Tops", "WOMEN-Blouses_Shirts", "#1E5096", 0, index=0),
            self._w(2, "Bottoms", "WOMEN-Pants", "#202020", 0, index=0),
            self._w(3, "Kurti", "women_kurta", "#C81E28", 2, index=1),
            self._w(4, "Shalwar", "leggings_and_salwars", "#F5F5F0", 2, index=1),
            self._w(5, "Tops", "WOMEN-Tees_Tanks", "#F5F5F0", 0, index=2),
        ]

    def test_festive_custom_occasion_prefers_desi_only(self):
        from inference.recommendation import occasion_kind

        self.assertEqual("desi", occasion_kind("Mehndi night"))
        self.assertEqual("casual", occasion_kind("Travel"))
        for occasion in ("Festive", "Mehndi night", "Eid"):
            result = recommend_outfits(self._wardrobe(), _fake_predict, occasion=occasion, piece_counts=[2])
            self.assertTrue(result["recommendations"])
            self.assertTrue(all(r["style"] != "western" for r in result["recommendations"]), occasion)

    def test_not_for_occasion_generalises_to_similar_outfits(self):
        from inference.recommendation import OccasionVote

        wardrobe = self._wardrobe()
        before = recommend_outfits(wardrobe, _fake_predict, occasion="Brunch", piece_counts=[2])
        western = [r for r in before["recommendations"] if r["style"] == "western"]
        self.assertGreaterEqual(len(western), 2)
        rejected = western[0]
        votes = [OccasionVote("Brunch", frozenset(rejected["item_ids"]), False,
                              rejected["template"], rejected["style"], rejected["category_key"])]
        after = recommend_outfits(wardrobe, _fake_predict, occasion="Brunch", piece_counts=[2],
                                  feedback=FeedbackProfile(occasion_votes=votes))
        ids = [r["item_ids"] for r in after["recommendations"]]
        self.assertNotIn(rejected["item_ids"], ids)  # that exact outfit is gone
        self.assertEqual("desi", after["recommendations"][0]["style"])  # similar ones sink
        # Other occasions are unaffected.
        other = recommend_outfits(wardrobe, _fake_predict, occasion="Travel", piece_counts=[2],
                                  feedback=FeedbackProfile(occasion_votes=votes))
        self.assertIn(rejected["item_ids"], [r["item_ids"] for r in other["recommendations"]])


class GarmentClassifierTests(unittest.TestCase):
    def setUp(self):
        try:
            import torchvision  # noqa: F401
        except ImportError:
            self.skipTest("torchvision not installed")

    def test_model_loads_and_returns_valid_categories(self):
        import tempfile
        from PIL import Image
        from inference.garment_classifier import CLASS_TO_CATEGORY, classify, pad_to_square

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "x.png"
            Image.new("RGB", (120, 300), (200, 30, 60)).save(path)
            prediction = classify([path])[0]
            square = pad_to_square(Image.open(path))
        self.assertEqual((224, 224), square.size)
        self.assertEqual(square.getpixel((0, 0)), (255, 255, 255))
        self.assertIn(prediction.model_label, CLASS_TO_CATEGORY)
        self.assertEqual(CLASS_TO_CATEGORY[prediction.model_label][0], prediction.category_name)
        self.assertTrue(0 < prediction.category_confidence <= 1.0001)
        total = sum(c for _, c in prediction.category_alternatives)
        self.assertLessEqual(total, 1.0001)

    def test_every_model_category_validates(self):
        from inference.category_inference import resolve_category
        from inference.garment_classifier import MODEL_CATEGORIES

        for name in MODEL_CATEGORIES:
            with self.subTest(name=name):
                resolve_category(name)


if __name__ == "__main__":
    unittest.main()
