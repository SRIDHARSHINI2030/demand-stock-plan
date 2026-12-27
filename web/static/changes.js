// Warns before a changed quantity is lost, for example by a click on Download.
const form = document.getElementById("quantities");
let changed = false;

form?.addEventListener("input", () => { changed = true; });
form?.addEventListener("submit", () => { changed = false; });
addEventListener("beforeunload", (event) => {
  if (changed) event.preventDefault();
});
