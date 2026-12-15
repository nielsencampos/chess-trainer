// The language picker of the site's pages: it opens the same page in the chosen language.

const picker = /** @type {HTMLSelectElement} */ (document.getElementById("locale-picker"));

picker.addEventListener("change", () => {
  // Encoded: each part only ever names a folder or a file of the site.
  const file = encodeURIComponent(picker.dataset.file ?? "");
  location.href = `../${encodeURIComponent(picker.value)}/${file}`;
});

// Going back may restore the page as it was left, with the other language still chosen.
addEventListener("pageshow", () => {
  for (const option of picker.options) option.selected = option.defaultSelected;
});
