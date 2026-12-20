// Read-only review of a saved game or a book line: arrows, keys, and clicking on a move.

import { api } from "./api.js";
import { t } from "./i18n.js";
import { EvalBar } from "./evalbar.js";
import { formatClock } from "./clock.js";
import { linkMoves, renderReviewList } from "./reviewlist.js";
import { levelLabel } from "./levels.js";
import { openingName } from "./opening-names.js";
import { sound } from "./sound.js";

/**
 * Finds an element by id.
 * @param {string} id  The element's id.
 * @returns {any} The element.
 */
const byId = (id) => /** @type {any} */ (document.getElementById(id));

const FIRST = 0;

/** The read-only review of a saved game or a book line, on the main board. */
export class Review {
  /**
   * Wires the review's buttons, the move list clicks and the keys.
   * @param {import("./board.js").Board} board  The board it shows positions on.
   * @param {() => void} onClose  Gives the board back when the review closes.
   * @param {(gameId: string, ply: number) => void} onPlayFromHere  Starts a new game from a saved
   *   game's move.
   */
  constructor(board, onClose, onPlayFromHere) {
    this.board = board;
    this.onClose = onClose;
    this.onPlayFromHere = onPlayFromHere;
    this.active = false;
    /** @type {any} */
    this.data = null;
    /** @type {string | null} */
    this.gameId = null;
    this.ply = FIRST;
    /** @type {import("./reviewlist.js").ReviewMove | null} The move on the board. */
    this.node = null;
    /** @type {import("./reviewlist.js").ReviewMove[]} */
    this.nodes = [];
    this.flipped = false;
    this.hasClocks = false;
    // Bumped by each open and close: an answer that arrives after a newer one, or after the
    // review closed (a new game started), is dropped.
    this.ticket = 0;
    this.evalBar = new EvalBar();

    byId("review-first").addEventListener("click", () => this.goTo(FIRST, true));
    byId("review-prev").addEventListener("click", () => this.back());
    byId("review-next").addEventListener("click", () => this.forward());
    byId("review-last").addEventListener("click", () => this.goTo(this.lastPly, true));
    byId("review-flip").addEventListener("click", () => this.flip());
    byId("review-close").addEventListener("click", () => this.close());
    byId("review-play").addEventListener("click", () => {
      if (this.gameId === null) return;
      const { gameId, ply } = this;
      this.close();
      this.onPlayFromHere(gameId, ply);
    });
    byId("movelist").addEventListener("click", (/** @type {any} */ event) => {
      if (!this.active) return;
      const cell = event.target.closest?.("[data-node]");
      if (cell) this.select(this.nodes[Number(cell.dataset.node)] ?? null, true);
    });
    document.addEventListener("keydown", (event) => this.onKey(event));
  }

  /**
   * The number of main-line moves.
   * @returns {number} The last ply, 0 with no review open.
   */
  get lastPly() {
    return this.data ? this.data.moves.length : FIRST;
  }

  /**
   * Opens a saved game, at its last move.
   * @param {string} gameId  The game's id.
   * @returns {Promise<void>}
   */
  async openGame(gameId) {
    await this.open(() => api.reviewGame(gameId), gameId);
  }

  /**
   * Opens a book line, at its last move.
   * @param {string} variantId  The line id.
   * @returns {Promise<void>}
   */
  async openLine(variantId) {
    await this.open(() => api.reviewLine(variantId), null);
  }

  /**
   * Fetches a review and shows it, unless another open or a close came first.
   * @param {() => Promise<any>} fetchReview  Asks the server for the review.
   * @param {string | null} gameId  The saved game's id, or null for a book line.
   * @returns {Promise<void>}
   */
  async open(fetchReview, gameId) {
    this.ticket += 1;
    const ticket = this.ticket;
    let data;
    try {
      data = await fetchReview();
    } catch (error) {
      console.error("review failed", error); // The list stays as it was; nothing to show.
      return;
    }
    if (ticket === this.ticket) this.show(data, gameId);
  }

  /**
   * Shows a review: the bar, names, clocks if the PGN has them, and the last position.
   * @param {any} data  The API's review.
   * @param {string | null} gameId  The saved game's id, or null for a book line.
   * @returns {void}
   */
  show(data, gameId) {
    this.active = true;
    this.data = data;
    this.gameId = gameId;
    this.nodes = linkMoves(data.moves);
    this.flipped = false;
    byId("review-bar").hidden = false;
    // No game starts from one with no moves, or with a null move, which older versions imported.
    const unplayable =
      data.moves.length === 0 || data.moves.some((/** @type {any} */ move) => move.san === "--");
    byId("review-play").hidden = gameId === null || data.chess960 === true || unplayable;
    this.hasClocks = data.moves.some((/** @type {any} */ move) => move.clock_ms !== undefined);
    for (const id of ["top-clock", "bottom-clock"]) {
      byId(id).className = "clock"; // Read-only: no side to move, no low-time color.
      byId(id).hidden = !this.hasClocks;
    }
    byId("movelist").hidden = false;
    byId("chips").replaceChildren();
    this.renderOpening();
    this.board.setMovable(null);
    this.board.setOrientation("w");
    this.renderNames();
    this.goTo(this.lastPly);
  }

  /**
   * Writes the opening name of the game or line.
   * @returns {void}
   */
  renderOpening() {
    byId("opening-name").textContent = this.data.opening
      ? t("moves.openingName", { eco: this.data.eco ?? "", name: openingName(this.data.opening) })
      : t("moves.noOpening");
  }

  /**
   * Draws again, in the language just chosen, the review around the board.
   * @returns {void}
   */
  relocalize() {
    this.renderOpening();
    this.renderNames();
    this.select(this.node);
  }

  /**
   * Writes the players' names on the side of their color. A game played here shows "You" and the
   * bot as during the game, in the chosen language; an imported one, the names in its PGN.
   * @returns {void}
   */
  renderNames() {
    let white = this.data.white ?? t("setup.white");
    let black = this.data.black ?? t("setup.black");
    if (this.data.source === "app" && this.data.user_color) {
      const you = t("player.you");
      const bot = this.data.level
        ? t("player.bot", { level: levelLabel(this.data.level) })
        : t("player.botIdle");
      [white, black] = this.data.user_color === "white" ? [you, bot] : [bot, you];
    }
    byId("bottom-name").textContent = this.flipped ? black : white;
    byId("top-name").textContent = this.flipped ? white : black;
  }

  /**
   * Turns the board around.
   * @returns {void}
   */
  flip() {
    this.flipped = !this.flipped;
    this.board.setOrientation(this.flipped ? "b" : "w");
    this.renderNames();
    this.select(this.node);
  }

  /**
   * Shows a move of the main line.
   * @param {number} ply  A move of the main line, 0 for the start; clamped to the game.
   * @param {boolean} [audible]  Plays the move's sound: the user moved through the game.
   * @returns {void}
   */
  goTo(ply, audible = false) {
    if (!this.active) return;
    const clamped = Math.min(this.lastPly, Math.max(FIRST, ply));
    this.select(clamped === FIRST ? null : this.data.moves[clamped - 1], audible);
  }

  /**
   * Shows the move before, in the line being followed.
   * @returns {void}
   */
  back() {
    if (this.node) this.select(this.node.prev, true);
  }

  /**
   * Shows the move after, in the line being followed.
   * @returns {void}
   */
  forward() {
    const next = this.node ? this.node.next : (this.data?.moves[0] ?? null);
    if (next) this.select(next, true);
  }

  /**
   * Shows the position after a move, and updates the list, clocks, bar and buttons.
   * @param {import("./reviewlist.js").ReviewMove | null} node  The move, or null for the start.
   * @param {boolean} [audible]  Plays the move's sound: the user moved through the game. A review
   *   has no clock sound and no bot.
   * @returns {void}
   */
  select(node, audible = false) {
    if (!this.active) return;
    if (audible && node && node !== this.node) sound.playMove(node.san);
    this.node = node;
    this.ply = node ? node.ply : FIRST;
    const fen = node ? node.fen : this.data.start_fen;
    this.evalBar.show(fen, this.data.chess960 === true, this.flipped ? "b" : "w", node?.eval);
    this.board.setPosition(fen, {
      lastMove: node ? [node.uci.slice(0, 2), node.uci.slice(2, 4)] : [],
    });
    renderReviewList(byId("movelist"), this.data.moves, node, true);
    if (this.hasClocks) this.renderClocks(node);
    const last = this.data.moves[this.lastPly - 1] ?? null;
    // The position shown, for tests: there is no visible counter.
    const bar = byId("review-bar");
    bar.dataset.ply = String(this.ply);
    bar.dataset.total = String(this.lastPly);
    byId("review-first").disabled = node === null;
    byId("review-prev").disabled = node === null;
    byId("review-next").disabled = node ? node.next === null : last === null;
    byId("review-last").disabled = node === last;
    // A game can only be continued from its own moves, not from a variation, and not from before
    // its first move: ply 0 means "the end of the game" to New Game and to the server.
    byId("review-play").disabled = node === null || !node.main;
  }

  /**
   * Each side's clock after its last move up to here. In a variation, the clocks are those of the
   * main-line move it branches from; before a side's first move, its first clock.
   * @param {import("./reviewlist.js").ReviewMove | null} node  The move on the board.
   * @returns {void}
   */
  renderClocks(node) {
    let at = node;
    while (at && !at.main) at = at.prev;
    /** @type {Record<"w" | "b", number | undefined>} */
    const clocks = { w: undefined, b: undefined };
    for (const move of this.data.moves.slice(0, at ? at.ply : 0)) {
      if (move.clock_ms !== undefined) clocks[move.ply % 2 === 1 ? "w" : "b"] = move.clock_ms;
    }
    for (const side of /** @type {const} */ (["w", "b"])) {
      if (clocks[side] !== undefined) continue;
      const first = this.data.moves.find(
        (/** @type {any} */ move) => move.clock_ms !== undefined && (move.ply % 2 === 1) === (side === "w"),
      );
      clocks[side] = first?.clock_ms;
    }
    const top = this.flipped ? "w" : "b";
    const bottom = this.flipped ? "b" : "w";
    byId("top-clock").textContent = clocks[top] === undefined ? "" : formatClock(clocks[top]);
    byId("bottom-clock").textContent =
      clocks[bottom] === undefined ? "" : formatClock(clocks[bottom]);
  }

  /**
   * Arrows, Home and End move through the review; Escape closes it.
   * @param {KeyboardEvent} event  The key pressed, ignored in form fields.
   * @returns {void}
   */
  onKey(event) {
    if (!this.active || event.defaultPrevented) return; // e.g. an arrow key on a bar's resizer
    const target = /** @type {HTMLElement} */ (event.target);
    if (["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
    if (event.key === "ArrowLeft") this.back();
    else if (event.key === "ArrowRight") this.forward();
    else if (event.key === "Home") this.goTo(FIRST, true);
    else if (event.key === "End") this.goTo(this.lastPly, true);
    else if (event.key === "Escape") this.close();
    else return;
    event.preventDefault();
  }

  /**
   * Closes the review and gives the board back.
   * @returns {void}
   */
  close() {
    this.ticket += 1;
    if (!this.active) return;
    this.active = false;
    this.evalBar.hide();
    this.data = null;
    byId("review-bar").hidden = true;
    for (const id of ["top-clock", "bottom-clock"]) byId(id).hidden = true;
    this.onClose();
  }
}
