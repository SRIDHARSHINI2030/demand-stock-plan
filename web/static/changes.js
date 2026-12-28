// Warns before a changed quantity is lost, for example by a click on Download.
const form = document.getElementById("quantities");
let changed = false;

form?.addEventListener("input", () => { changed = true; });
form?.addEventListener("submit", (event) => {
  if (navigator.onLine) {
    changed = false;
    return;
  }
  // Without a connection the browser would leave the page, and what was typed would be gone.
  event.preventDefault();
  document.getElementById("offline").hidden = false;
});
addEventListener("beforeunload", (event) => {
  if (changed) event.preventDefault();
});
