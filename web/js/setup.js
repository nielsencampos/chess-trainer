// The New Game card: how the game starts (opening lines, a saved game or Chess960), color,
// level, clock, pace and options.

import { api } from "./api.js";
import { getFormatLocale, localize, onLocaleChange, t } from "./i18n.js";
import { openingName, savedGameDate, savedGameSearchText, setDetails } from "./opening-names.js";
import { OpeningTree } from "./opening-tree.js";
import { levelLabel } from "./levels.js";
import { sanText } from "./notation.js";
import { getPref, setPref } from "./prefs.js";
import { Rules } from "./rules.js";


/**
 * @typedef {{variant_id: string, names: Record<string, string>, eco: string | null,
 *   opening: string | null, pgn: string, subgroup: Record<string, string> | null}} VariantInfo
 * @typedef {{repertoire_id: string, names: Record<string, string>, group: string,
 *   order: number | null, variants: VariantInfo[]}} RepertoireInfo
 * @typedef {{key: string, base_ms: number, increment_ms: number,
 *   periods: {after_moves: number, add_ms: number}[],
 *   delay_ms: number, delay_kind: string | null}} TimeControlInfo
 * @typedef {{key: string, items: TimeControlInfo[]}} TimeControlGroup
 * @typedef {{groups: TimeControlGroup[], no_clock: string, default: string}} TimeControls
 * @typedef {{
 *   color: "white" | "black", variant_ids: string[], level: string, pace: "human" | "instant",
 *   time_control: string, clock: TimeControlInfo | null,
 *   from_game?: {game_id: string, upto_ply: number, mode: string} | null,
 *   chess960?: {position: number, fen: string} | null,
 *   warning: boolean, premoves: boolean,
 *   deviate?: {from_move: number, chance: number} | null,
 * }} GameSetup
 */

/**
 * Finds radio buttons.
 * @param {string} selector  A CSS selector.
 * @returns {NodeListOf<HTMLInputElement>} The inputs.
 */
const radios = (selector) => /** @type {NodeListOf<HTMLInputElement>} */ (document.querySelectorAll(selector));

/**
 * Finds an element by id.
 * @param {string} id  The element's id.
 * @returns {any} The element.
 */
const byId = (id) => /** @type {any} */ (document.getElementById(id));

/** The moves the bot may start deviating from, and its chances per move (brief §6). */
const DEVIATE_FROM = [3, 4, 5, 6, 7];
const DEVIATE_CHANCE = [20, 30, 40, 50, 60, 70];

/**
 * The plies after which a game is over, so no game can start from them.
 * @param {string[]} sans  The game's moves, in English SAN.
 * @returns {Set<number>} The plies, such as a mate or a repetition nobody claimed.
 */
function endingPlies(sans) {
  const rules = new Rules();
  const plies = new Set();
  sans.forEach((san, index) => {
    rules.moveSan(san);
    if (rules.isGameOver()) plies.add(index + 1);
  });
  return plies;
}

/** The New Game card. Its choices are kept per browser and read into a GameSetup on Play. */
export class SetupCard {
  /**
   * Builds the card from the book, levels and clocks, restoring the stored choices.
   * @param {RepertoireInfo[]} repertoires  The book, in its order.
   * @param {string[]} levels  The level keys, weakest first.
   * @param {string} defaultLevel  The level used when none is stored.
   * @param {TimeControls} timeControls  The clock presets.
   * @param {(color: "white" | "black") => void} onColorChange  Redraws the idle board.
   * @param {(setup: GameSetup) => void} onPlay  Starts the game.
   */
  constructor(repertoires, levels, defaultLevel, timeControls, onColorChange, onPlay) {
    this.repertoires = repertoires; // Already in the book's order.
    this.onColorChange = onColorChange;
    const known = new Set(repertoires.flatMap((rep) => rep.variants.map((v) => v.variant_id)));
    this.tree = new OpeningTree(
      repertoires,
      {
        search: byId("opening-search"),
        container: byId("openings"),
        total: byId("selected-total"),
        selectAll: byId("select-all"),
        clear: byId("clear-selection"),
        noMatches: byId("no-matches"),
      },
      getPref("selected", []).filter((/** @type {string} */ id) => known.has(id)),
      (selected) => {
        setPref("selected", [...selected]);
        this.updateSelectionState();
      },
    );

    const levelSelect = byId("level");
    for (const key of levels) levelSelect.add(new Option("", key));
    levelSelect.value = getPref("level", defaultLevel);
    if (levelSelect.value === "") levelSelect.value = defaultLevel; // A removed one was saved.

    this.timeControls = timeControls;
    const timeSelect = byId("time-control");
    for (const group of timeControls.groups) {
      const optgroup = document.createElement("optgroup");
      optgroup.dataset.group = group.key;
      for (const item of group.items) optgroup.append(new Option("", item.key));
      timeSelect.append(optgroup);
    }
    timeSelect.add(new Option("", timeControls.no_clock));
    this.renderOptions();
    timeSelect.value = getPref("timeControl", timeControls.default);
    if (timeSelect.value === "") timeSelect.value = timeControls.default; // A removed one was saved.

    this.setRadio("color", getPref("color", "white"), "white");
    this.setRadio("pace", getPref("pace", "human"), "human");
    byId("opt-warning").checked = getPref("warning", true);
    byId("opt-premoves").checked = getPref("premoves", true);
    const fromSelect = byId("deviate-from");
    for (const move of DEVIATE_FROM) fromSelect.add(new Option(String(move), String(move)));
    const chanceSelect = byId("deviate-chance");
    for (const chance of DEVIATE_CHANCE) chanceSelect.add(new Option("", String(chance)));
    this.renderOptions(); // again, now that the chances are there to name
    byId("opt-deviate").checked = getPref("deviate", false);
    fromSelect.value = String(getPref("deviateFrom", 3));
    if (fromSelect.value === "") fromSelect.value = "3";
    chanceSelect.value = String(getPref("deviateChance", 30));
    if (chanceSelect.value === "") chanceSelect.value = "30";
    byId("opt-deviate").addEventListener("change", () => this.renderDeviate());
    this.renderDeviate();

    for (const radio of radios('input[name="color"]')) {
      radio.addEventListener("change", () => {
        setPref("color", this.color);
        this.onColorChange(this.color);
      });
    }
    /** @type {"opening" | "saved" | "chess960"} */
    this.mode = "opening";
    this.shown = true;
    // Disabled until here, so a choice made while the page loads is not lost.
    for (const radio of radios('input[name="new-mode"]')) {
      radio.addEventListener("change", () => void this.setMode(/** @type {any} */ (radio.value)));
      radio.disabled = false;
    }
    /** @type {any[]} */
    this.savedGames = [];
    /** @type {string | null} */
    this.savedGameId = null;
    /** The move chosen in that game; 0 is its end. */
    this.savedPly = 0;
    byId("from-saved-ply").addEventListener("change", () => {
      this.savedPly = Number(byId("from-saved-ply").value);
    });
    byId("from-saved-search").addEventListener("input", () => this.renderSavedGames());
    for (const radio of radios('input[name="from-mode"]')) {
      radio.addEventListener("change", () => {
        this.renderFromSavedHelp();
        this.renderPlyOptions();
      });
    }
    this.renderFromSavedHelp();
    /** @type {{position: number, fen: string} | null} */
    this.chess960 = null;
    byId("chess960-roll").addEventListener("click", () => void this.loadChess960());
    byId("chess960-fen-form").addEventListener("submit", (/** @type {Event} */ event) => {
      event.preventDefault();
      const fen = byId("chess960-fen").value.trim();
      if (fen) void this.loadChess960(fen);
    });
    byId("play").addEventListener("click", () => {
      const setup = this.read();
      this.save(setup);
      onPlay(setup);
    });
    this.updateSelectionState();
    onLocaleChange(() => this.relocalize());
  }

  /**
   * Writes the level and clock names, which change with the language.
   * @returns {void}
   */
  renderOptions() {
    for (const option of byId("level").options) option.text = levelLabel(option.value);
    const timeSelect = byId("time-control");
    for (const group of this.timeControls.groups) {
      const optgroup = timeSelect.querySelector(`optgroup[data-group="${group.key}"]`);
      optgroup.label = t(`setup.group.${group.key}`);
      for (const option of optgroup.querySelectorAll("option")) option.text = this.timeLabelFor(option.value);
    }
    const noClock = [...timeSelect.options].find((option) => option.value === this.timeControls.no_clock);
    if (noClock) noClock.text = t("setup.noClock");
    // In the language's own form: 30 %, %30.
    const percent = new Intl.NumberFormat(getFormatLocale(), { style: "percent" });
    for (const option of byId("deviate-chance").options) option.text = percent.format(Number(option.value) / 100);
  }

  /**
   * Draws again, in the language just chosen, everything the setup wrote with `t()`.
   * @returns {void}
   */
  relocalize() {
    this.renderOptions();
    this.tree.relocalize();
    this.renderFromSavedHelp();
    this.renderChess960Number();
    this.renderSavedGames();
  }

  /**
   * A time control's label, such as `90 + 30 min, +30 s` or `30 s`.
   * @param {TimeControlInfo} item  The time control.
   * @returns {string} The label in the current language.
   */
  timeLabel(item) {
    const minutes = [item.base_ms, ...item.periods.map((period) => period.add_ms)]
      .map((ms) => ms / 60_000)
      .join(" + ");
    const seconds = (item.increment_ms + item.delay_ms) / 1000;
    let extra = "";
    if (item.increment_ms > 0) extra = t("setup.tc.increment", { seconds });
    if (item.delay_kind === "bronstein") extra = t("setup.tc.delay", { seconds });
    if (item.delay_kind === "us") extra = t("setup.tc.usDelay", { seconds });
    if (item.base_ms < 60_000) return t("setup.tc.seconds", { seconds: item.base_ms / 1000 });
    return `${t("setup.tc.minutes", { minutes })}${extra}`;
  }

  /**
   * The label of a time control key.
   * @param {string} key  The key, such as `25i10`.
   * @returns {string} The label, or the key if it is unknown.
   */
  timeLabelFor(key) {
    const item = this.clockFor(key);
    return item ? this.timeLabel(item) : key;
  }

  /**
   * The time control chosen in the card.
   * @returns {TimeControlInfo | null} It, or null for no clock.
   */
  selectedClock() {
    return this.clockFor(byId("time-control").value);
  }

  /**
   * A time control by key.
   * @param {string} key  The key.
   * @returns {TimeControlInfo | null} It, or null for no clock or an unknown key.
   */
  clockFor(key) {
    return (
      this.timeControls.groups.flatMap((group) => group.items).find((item) => item.key === key) ??
      null
    );
  }

  /**
   * Checks the radio button with a value, or the fallback's when no button has it (a value
   * saved by an older version).
   * @param {string} name  The radio group.
   * @param {string} value  The value to check.
   * @param {string} fallback  The value to check instead.
   * @returns {void}
   */
  setRadio(name, value, fallback) {
    const group = [...radios(`input[name="${name}"]`)];
    const known = group.some((radio) => radio.value === value);
    for (const radio of group) radio.checked = radio.value === (known ? value : fallback);
  }

  /**
   * The value of a radio group.
   * @param {string} name  The radio group.
   * @returns {string | undefined} The checked value, if any.
   */
  radioValue(name) {
    return /** @type {HTMLInputElement | null} */ (
      document.querySelector(`input[name="${name}"]:checked`)
    )?.value;
  }

  /**
   * The color chosen.
   * @returns {"white" | "black"} The color.
   */
  get color() {
    return /** @type {"white" | "black"} */ (this.radioValue("color"));
  }

  /**
   * The position the board shows while choosing, if it is not the normal one.
   * @returns {string | undefined} The Chess960 FEN, while that mode is on screen.
   */
  previewFen() {
    return this.shown && this.mode === "chess960" ? this.chess960?.fen : undefined;
  }

  /**
   * Rolls the dice, or uses the position the user typed.
   * @param {string} [fen]  A typed starting position; none rolls the dice.
   * @returns {Promise<void>}
   */
  async loadChess960(fen) {
    byId("chess960-error").hidden = true;
    try {
      this.chess960 = await api.chess960Start(fen);
    } catch (error) {
      console.error(error);
      byId("chess960-error").hidden = false;
      return;
    }
    if (!fen) byId("chess960-fen").value = "";
    this.renderChess960Number();
    this.updateSelectionState();
    this.onColorChange(this.color);
  }

  /**
   * Writes the Chess960 position's number.
   * @returns {void}
   */
  renderChess960Number() {
    if (!this.chess960) return;
    byId("chess960-number").textContent = t("chess960.position", { number: this.chess960.position });
  }

  /**
   * The setup is on screen, so the board can show what it is choosing.
   * @param {boolean} shown  Whether the card is on screen.
   * @returns {void}
   */
  setShown(shown) {
    if (shown === this.shown) return;
    this.shown = shown;
    this.onColorChange(this.color);
  }

  /**
   * Chooses how the game starts, and loads what that mode needs.
   * @param {"opening" | "saved" | "chess960"} mode  Opening lines, a saved game or Chess960.
   * @returns {Promise<void>}
   */
  async setMode(mode) {
    const changed = mode !== this.mode;
    this.mode = mode;
    this.setRadio("new-mode", mode, mode);
    byId("openings-field").hidden = mode !== "opening";
    byId("from-saved").hidden = mode !== "saved";
    byId("chess960").hidden = mode !== "chess960";
    this.renderDeviate();
    this.updateSelectionState();
    if (changed) this.onColorChange(this.color);
    if (mode === "chess960" && !this.chess960) await this.loadChess960();
    if (mode !== "saved") return;
    try {
      this.savedGames = (await api.savedGames()).games;
    } catch (error) {
      console.error(error);
      this.savedGames = [];
    }
    if (!this.savedGames.some((game) => game.game_id === this.savedGameId)) this.savedGameId = null;
    this.renderSavedGames();
  }

  /**
   * Picks a saved game and a move, to play from that position.
   * @param {string} gameId  The game's id.
   * @param {number} ply  The move; 0 keeps the end of the game.
   * @returns {Promise<void>}
   */
  async chooseSaved(gameId, ply) {
    await this.setMode("saved");
    // The game may have been deleted while its review was open: then nothing is picked.
    if (!this.savedGames.some((game) => game.game_id === gameId)) return;
    this.savedGameId = gameId;
    this.savedPly = ply;
    this.setRadio("from-mode", "position", "position");
    this.renderFromSavedHelp();
    this.renderSavedGames();
  }

  /**
   * Explains the chosen way to start from a saved game.
   * @returns {void}
   */
  renderFromSavedHelp() {
    const mode = this.radioValue("from-mode");
    byId("from-saved-help").textContent = t(
      mode === "position" ? "fromSaved.positionHelp" : "fromSaved.lineHelp",
    );
  }

  /**
   * Lists the saved games that match the search.
   * @returns {void}
   */
  renderSavedGames() {
    const query = byId("from-saved-search").value.trim().toLowerCase();
    const games = this.savedGames.filter((game) => !query || savedGameSearchText(game).includes(query));
    byId("from-saved-list").replaceChildren(...games.map((game) => this.savedGameRow(game)));
    byId("from-saved-empty").hidden = this.savedGames.length > 0;
    this.renderPlyOptions();
    this.updateSelectionState();
  }

  /**
   * One saved game to choose. Chess960 games cannot be chosen yet, nor can games with no moves,
   * or with a null move, which older versions imported.
   * @param {any} game  The game, as the API lists it.
   * @returns {HTMLLabelElement} The row.
   */
  savedGameRow(game) {
    const nullMove = game.sans.includes("--");
    const disabled = game.chess960 || nullMove || game.plies === 0;
    const label = document.createElement("label");
    label.className = `saved-game${disabled ? " is-disabled" : ""}`;
    const box = document.createElement("input");
    box.type = "radio";
    box.name = "from-saved-game";
    box.value = game.game_id;
    box.disabled = disabled;
    box.checked = this.savedGameId === game.game_id;
    box.addEventListener("change", () => {
      this.savedGameId = game.game_id;
      this.savedPly = 0;
      this.renderPlyOptions();
      this.updateSelectionState();
    });
    const text = document.createElement("span");
    text.className = "variant-text";
    const name = document.createElement("span");
    const eco = game.eco ? `${game.eco} · ` : "";
    name.textContent = `${eco}${game.opening ? openingName(game.opening) : t("saved.noOpening")}`;
    const details = document.createElement("span");
    details.className = "variant-moves";
    const who = game.source === "imported" ? `${game.white} - ${game.black}` : t(`setup.${game.user_color}`);
    setDetails(details, [
      savedGameDate(game, getFormatLocale(), false),
      who,
      t("saved.plies", { count: game.plies }),
      ...(game.chess960 ? [t("fromSaved.chess960")] : []),
      ...(nullMove ? [t("import.error.invalid_moves")] : []),
    ]);
    text.append(name, details);
    label.append(box, text);
    return label;
  }

  /**
   * Lists the chosen game's moves to start from, the end first. From position cannot start
   * where the game is over, so the last move before that is chosen instead.
   * @returns {void}
   */
  renderPlyOptions() {
    const select = byId("from-saved-ply");
    select.replaceChildren();
    const game = this.savedGames.find((item) => item.game_id === this.savedGameId);
    select.disabled = !game;
    if (!game) return;
    const ended = this.radioValue("from-mode") === "position" ? endingPlies(game.sans) : new Set();
    select.add(new Option(t("fromSaved.end", { count: game.plies }), String(game.plies)));
    game.sans.forEach((/** @type {string} */ san, /** @type {number} */ index) => {
      const number = Math.floor(index / 2) + 1;
      const dots = index % 2 === 0 ? "." : "...";
      select.add(new Option(`${number}${dots} ${sanText(san)}`, String(index + 1)));
    });
    for (const option of select.options) option.disabled = ended.has(Number(option.value));
    let ply = this.savedPly || game.plies;
    while (ended.has(ply)) ply -= 1; // No game is over at its first move.
    select.value = String(ply);
  }

  /**
   * Enables Play once the mode has what it needs, and says what is missing.
   * @returns {void}
   */
  updateSelectionState() {
    let ready = this.tree.selected.size > 0;
    let hint = "setup.selectOne";
    if (this.mode === "saved") {
      ready = this.savedGameId !== null;
      hint = "setup.selectGame";
    } else if (this.mode === "chess960") {
      ready = this.chess960 !== null;
    }
    byId("play").disabled = !ready;
    localize(byId("setup-hint"), () => {
      byId("setup-hint").textContent = t(hint);
    });
    byId("setup-hint").hidden = ready || this.mode === "chess960";
  }

  /**
   * Reads the card into a setup.
   * @returns {GameSetup} The setup.
   */
  read() {
    return {
      color: this.color,
      variant_ids: this.mode === "opening" ? [...this.tree.selected] : [],
      from_game:
        this.mode === "saved" && this.savedGameId
          ? {
              game_id: this.savedGameId,
              upto_ply: Number(byId("from-saved-ply").value),
              mode: this.radioValue("from-mode") ?? "line",
            }
          : null,
      chess960: this.mode === "chess960" ? this.chess960 : null,
      level: byId("level").value,
      pace: /** @type {"human" | "instant"} */ (this.radioValue("pace")),
      time_control: byId("time-control").value,
      clock: this.selectedClock(),
      warning: byId("opt-warning").checked,
      premoves: byId("opt-premoves").checked,
      // Chess960 has no book, so there is no line to leave.
      deviate:
        byId("opt-deviate").checked && this.mode !== "chess960"
          ? { from_move: Number(byId("deviate-from").value), chance: Number(byId("deviate-chance").value) }
          : null,
    };
  }

  /**
   * Shows the bot deviation option, and its two choices while it is on; not for Chess960.
   * @returns {void}
   */
  renderDeviate() {
    const available = this.mode !== "chess960";
    byId("deviate-toggle").hidden = !available;
    byId("deviate-options").hidden = !available || !byId("opt-deviate").checked;
  }

  /**
   * Stores the choices for the next visit.
   * @param {GameSetup} setup  The setup.
   * @returns {void}
   */
  save(setup) {
    setPref("color", setup.color);
    setPref("level", setup.level);
    setPref("pace", setup.pace);
    setPref("timeControl", setup.time_control);
    setPref("warning", setup.warning);
    setPref("premoves", setup.premoves);
    setPref("deviate", byId("opt-deviate").checked);
    setPref("deviateFrom", Number(byId("deviate-from").value));
    setPref("deviateChance", Number(byId("deviate-chance").value));
  }
}
