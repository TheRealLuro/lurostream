"""Run: uv run --no-project --with pytest pytest workers/test_spoken.py"""
import pytest

from spoken import spoken


@pytest.mark.parametrize("written, said", [
    ("I have 32GB of DDR5 RAM.", "I have thirty two gigs of ddr five ram."),
    ("It's a 5070, bro.", "It's a fifty seventy, bro."),
    ("You liked it 10,000 times!", "You liked it ten thousand times!"),
    ("My number is 911. Call it!", "My number is nine one one. Call it!"),
    ("I could take on 100, real talk.", "I could take on one hundred, real talk."),
    ("I'm 21 and it's 2026", "I'm twenty one and it's twenty twenty six"),
    ("1v1 me at 3:30, or 5:00", "One v one me at three thirty, or five o'clock"),
    ("That's $5, not $1.", "That's five dollars, not one dollar."),
    ("$10k and 99% of 144 fps", "Ten thousand dollars and ninety nine percent of one hundred forty four frames per second"),
    ("1st, 2nd, 20th and 21st", "First, second, twentieth and twenty first"),
    ("It costs 3.5 million, 24/7.", "It costs three point five million, twenty four seven."),
    ("LET'S GO!!! THAT is my PC", "Let's go! That is my PC"),
    ("ok all right, Ws in chat 🔥🔥", "Okay alright, W's in chat"),
    ("waking up early is goaded", "Waking up early is goated"),
    ("Bro, bro, um, shut the fu- I'm- I'm kidding...", "Bro, bro, um, shut the fu- I'm- I'm kidding..."),
    ("It’s fine — really", "It's fine, really"),
    ("We got 2000 likes in 1905 and 007", "We got two thousand likes in nineteen oh five and zero zero seven"),
    ("", ""),
])
def test_said_the_way_it_sounds(written, said):
    assert spoken(written) == said


def test_doing_it_twice_changes_nothing():
    for text in ("I have 32GB at 3 AM, $5 for the 1st 10,000!", "Um, so, I'm- W's, a 5070."):
        assert spoken(spoken(text)) == spoken(text)
