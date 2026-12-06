from robot.price_display import PriceCard, split_price_tag


def test_split_price_tag_strips_machine_line() -> None:
    spoken, card = split_price_tag(
        "Bitcoin is about forty three thousand dollars. [[PRICE|Bitcoin|$42,922]]"
    )
    assert spoken == "Bitcoin is about forty three thousand dollars."
    assert card == PriceCard(title="Bitcoin", value="$42,922")


def test_split_price_tag_none() -> None:
    spoken, card = split_price_tag("Hello there.")
    assert spoken == "Hello there."
    assert card is None


def test_split_price_tag_tolerates_spaces() -> None:
    spoken, card = split_price_tag("Gold is up. [[ PRICE | Gold | $2,340 ]]")
    assert spoken == "Gold is up."
    assert card == PriceCard(title="Gold", value="$2,340")
