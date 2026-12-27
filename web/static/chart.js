// Shows what is behind a bar while the pointer is on it. The same numbers are in the table of the page.
const tip = document.getElementById("tip");

for (const place of document.querySelectorAll(".hit")) {
  place.addEventListener("pointermove", (event) => {
    tip.textContent = place.dataset.words;
    tip.hidden = false;
    const left = Math.min(event.clientX + 14, document.documentElement.clientWidth - tip.offsetWidth - 8);
    tip.style.left = `${Math.max(8, left)}px`;
    tip.style.top = `${event.clientY + 18}px`;
  });
  place.addEventListener("pointerleave", () => { tip.hidden = true; });
}
