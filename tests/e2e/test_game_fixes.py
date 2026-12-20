"""Games that used to freeze or to say the server was lost: null moves, ends and resigning."""

import json
import uuid

from playwright.sync_api import Page, expect

from tests.e2e.conftest import (
    choose_new_game_mode,
    click_move,
    moves_text,
    play,
    square,
    wait_for_ply,
    wait_for_your_move,
)

FOOLS_MATE = "1. f3 e5 2. g4 Qh4# 0-1"
# Both sides went on after the threefold repetition at ply 8.
REPETITION_PLAYED_ON = "1. Nf3 Nf6 2. Ng1 Ng8 3. Nf3 Nf6 4. Ng1 Ng8 5. e4 e5 6. d4 exd4 1-0"


def import_game(page: Page, moves: str, summary: str = "1 imported") -> str:
    """Imports a game whose White player has a unique name.

    Args:
        page (Page): The page.
        moves (str): The PGN's moves and result.
        summary (str): What the import's summary must say.

    Returns:
        str: White's name, to find the game.
    """
    name = f"Fix{uuid.uuid4().hex}"
    page.locator("#tab-import").click()
    page.locator("#import-text").fill(f'[White "{name}"]\n[Black "Bia"]\n\n{moves}')
    page.locator("#import-paste").click()
    expect(page.locator("#import-summary")).to_contain_text(summary)
    return name


def choose_position(page: Page, name: str, pace: str = "instant", level: str = "warmup") -> None:
    """Sets up New Game to play White from the position of a saved game.

    Args:
        page (Page): The page.
        name (str): White's name in the saved game.
        pace (str): `instant` or `human`.
        level (str): The bot's level key.
    """
    choose_new_game_mode(page, "saved")
    page.locator("#from-saved-search").fill(name)
    page.locator("#from-saved-list .saved-game input").first.check()
    page.locator('input[name="from-mode"][value="position"]').check()
    page.locator('input[name="color"][value="white"]').check()
    page.locator(f'input[name="pace"][value="{pace}"]').check()
    page.locator("#time-control").select_option("none")
    page.locator("#level").select_option(level)


def test_a_game_with_a_null_move_is_refused_with_its_reason(page: Page):
    """The import lists the game and why it was refused.

    Args:
        page (Page): A fresh page at 1280x720; an uncaught page error fails the test.
    """
    page.goto("/")
    name = import_game(page, "1. e4 -- 2. d4 d5 *", "0 imported, 0 already saved, 1 refused")
    expect(page.locator("#import-errors li")).to_have_text(
        f"Game 1 ({name} - Bia): invalid move or text"
    )


def test_a_saved_game_with_a_null_move_cannot_be_played_from(page: Page):
    """A game an older version imported shows why it cannot be chosen, and still opens.

    Args:
        page (Page): A fresh page at 1280x720; an uncaught page error fails the test.
    """

    def with_null_move(route) -> None:
        """Answers as if the second move of every saved game were a null move.

        Args:
            route (Route): The request for the saved games or for a review.
        """
        if route.request.method != "GET":
            route.continue_()
            return
        response = route.fetch()
        body = response.json()
        for game in body.get("games", []):
            game["sans"][1:2] = ["--"]
        for move in body.get("moves", [])[1:2]:
            move["san"] = "--"
        route.fulfill(response=response, body=json.dumps(body))

    page.route("**/api/games", with_null_move)
    page.route("**/api/games/*/review", with_null_move)
    page.goto("/")
    name = import_game(page, "1. e4 e5 2. d4 d5 *")
    choose_new_game_mode(page, "saved")
    page.locator("#from-saved-search").fill(name)
    row = page.locator("#from-saved-list .saved-game")
    expect(row).to_have_count(1)
    expect(row).to_contain_text("invalid move or text")
    expect(row.locator("input")).to_be_disabled()
    expect(page.locator("#play")).to_be_disabled()

    page.locator("#tab-saved").click()
    page.locator("#saved-search").fill(name)
    page.locator("#saved-list .view-button").click()
    expect(page.locator("#review-bar")).to_be_visible()
    expect(page.locator("#review-play")).to_be_hidden()


def test_from_position_does_not_offer_the_mate(page: Page):
    """From position starts before the mate by default; Train the line still goes to the end.

    Args:
        page (Page): A fresh page at 1280x720; an uncaught page error fails the test.
    """
    page.goto("/")
    choose_position(page, import_game(page, FOOLS_MATE))
    select = page.locator("#from-saved-ply")
    expect(select).to_have_value("3")
    expect(select.locator("option:disabled")).to_have_text(["End of game (4 plies)", "2... Qh4#"])
    page.locator('input[name="from-mode"][value="line"]').check()
    expect(select).to_have_value("4")
    expect(select.locator("option:disabled")).to_have_count(0)
    page.locator('input[name="from-mode"][value="position"]').check()
    page.locator('input[name="color"][value="black"]').check()
    play(page)
    wait_for_your_move(page)
    assert moves_text(page) == ["f3", "e5", "g4"]
    expect(page.locator("#game-error")).to_be_hidden()


def test_from_position_when_the_bots_first_move_mates(page: Page):
    """The game is over before the board shows it: the end card says so, not a lost server.

    Args:
        page (Page): A fresh page at 1280x720; an uncaught page error fails the test.
    """
    page.goto("/")
    choose_position(page, import_game(page, FOOLS_MATE), level="max")
    play(page)
    page.locator("#end-card").wait_for(state="visible")
    expect(page.locator("#end-result")).to_have_text("You lost")
    expect(page.locator("#end-termination")).to_have_text("by checkmate")
    expect(page.locator("#game-error")).to_be_hidden()
    assert moves_text(page) == ["f3", "e5", "g4", "Qh4#"]
    expect(square(page, "h4")).to_have_attribute("data-piece", "bq")


def test_play_from_here_at_the_mate_starts_before_it(page: Page):
    """The review's last position is the mate, so New Game has the move before it chosen.

    Args:
        page (Page): A fresh page at 1280x720; an uncaught page error fails the test.
    """
    page.goto("/")
    name = import_game(page, FOOLS_MATE)
    page.locator("#tab-saved").click()
    page.locator("#saved-search").fill(name)
    page.locator("#saved-list .view-button").click()
    page.locator("#review-play").click()
    expect(page.locator("#from-saved-ply")).to_have_value("3")
    expect(page.locator("#play")).to_be_enabled()


def test_from_position_after_a_repetition_that_was_played_on(page: Page):
    """Only the position of the repetition is closed; the moves after it can be played from.

    Args:
        page (Page): A fresh page at 1280x720; an uncaught page error fails the test.
    """
    page.goto("/")
    choose_position(page, import_game(page, REPETITION_PLAYED_ON))
    select = page.locator("#from-saved-ply")
    expect(select.locator("option:disabled")).to_have_text(["4... Ng8"])
    select.select_option(label="5... e5")
    play(page)
    wait_for_your_move(page)
    assert moves_text(page)[8:] == ["e4", "e5"]
    click_move(page, "d2", "d4")
    wait_for_ply(page, 12)
    expect(page.locator("#game-error")).to_be_hidden()
