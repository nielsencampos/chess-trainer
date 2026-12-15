// The language picker of the site's pages: each option's value is the same page in that language.

const picker = /** @type {HTMLSelectElement} */ (document.getElementById("locale-picker"));

picker.addEventListener("change", () => {
  location.href = picker.value;
});

// Going back may restore the page as it was left, with the other language still chosen.
addEventListener("pageshow", () => {
  for (const option of picker.options) option.selected = option.defaultSelected;
});
