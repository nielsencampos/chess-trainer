// The site's root: opens Help in the browser's language, or in English (US).
// Runs in the head, after the `hreflang` links that list the site's languages.

const codes = [...document.querySelectorAll("link[hreflang]")]
  .map((link) => /** @type {HTMLLinkElement} */ (link).hreflang)
  .filter((code) => code !== "x-default");

/**
 * The language part of a code, with Norwegian in any form as the site's `nb`.
 * @param {string} code  A language code, such as `pt-BR`.
 * @returns {string} Its language, such as `pt`.
 */
function languageOf(code) {
  const language = code.toLowerCase().split("-")[0];
  return language === "no" || language === "nn" ? "nb" : language;
}

/**
 * The site's language for a reader: for each language the reader wants, in order, the same
 * code, else the first one of that language (`es-MX` gets `es-419`, `pt` gets `pt-BR`).
 * @param {readonly string[]} wanted  The browser's languages.
 * @returns {string} One of the site's codes.
 */
function pick(wanted) {
  for (const code of wanted) {
    const found =
      codes.find((known) => known.toLowerCase() === code.toLowerCase()) ??
      codes.find((known) => languageOf(known) === languageOf(code));
    if (found) return found;
  }
  return "en-US";
}

location.replace(`${pick(navigator.languages)}/`);
