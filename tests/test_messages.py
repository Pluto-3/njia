import re

from app.services.messages import SIDES, TEXT


def test_both_languages_say_the_same_things_with_the_same_values():
    assert TEXT["en"].keys() == TEXT["sw"].keys() and SIDES["en"].keys() == SIDES["sw"].keys()
    for code, english in TEXT["en"].items():
        assert set(re.findall(r"{(\w+)}", english)) == set(re.findall(r"{(\w+)}", TEXT["sw"][code])), code
        assert english != TEXT["sw"][code]


def test_seed_files_are_all_or_nothing_and_every_post_is_read_by_the_tests():
    from pathlib import Path

    from tests.world import seeded_posts
    seeds = Path(__file__).resolve().parents[1] / "data" / "seed"
    for name in ("checkpoints", "risk_zones", "countries"):
        sql = (seeds / f"{name}.sql").read_text()
        cleared = min(sql.find(w) for w in ("TRUNCATE", "DELETE") if w in sql)
        assert sql.index("BEGIN;") < cleared < sql.index("COMMIT;")
    posts = seeded_posts()
    assert len(posts) == (seeds / "checkpoints.sql").read_text().count("ST_MakePoint") and all(p.notes_sw for p in posts)
