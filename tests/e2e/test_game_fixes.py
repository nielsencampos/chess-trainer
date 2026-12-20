"""Games that used to freeze or to say the server was lost: null moves, ends and resigning."""

import json
import uuid

from playwright.sync_api import Page, expect

from tests.e2e.conftest import (
    choose_new_game_mode,
)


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
