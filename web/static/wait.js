const address = document.currentScript.dataset.state;

async function look() {
  try {
    const answer = await fetch(address);
    if (answer.ok && (await answer.json()).state !== "working") location.reload();
  } catch {
    // The connection may come back. The next look is in two seconds.
  }
}
setInterval(look, 2000);
