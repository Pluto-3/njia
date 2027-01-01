import re

from app.services.messages import SIDES, TEXT


def test_both_languages_say_the_same_things_with_the_same_values():
    assert TEXT["en"].keys() == TEXT["sw"].keys() and SIDES["en"].keys() == SIDES["sw"].keys()
    for code, english in TEXT["en"].items():
        assert set(re.findall(r"{(\w+)}", english)) == set(re.findall(r"{(\w+)}", TEXT["sw"][code])), code
        assert english != TEXT["sw"][code]
