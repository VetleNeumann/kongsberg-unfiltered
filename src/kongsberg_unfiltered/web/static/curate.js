// Keyboard triage for curate mode. j/k move, g/m/r/u set a Verdict, t focuses the tag field.
(() => {
  "use strict";
  const KEYS = { g: "gem", m: "maybe", r: "rejected", u: "unreviewed" };
  let index = 0;
  let advanceAfterSwap = false;

  const cards = () => Array.from(document.querySelectorAll(".curate-card"));

  function focus(i) {
    const all = cards();
    if (all.length === 0) return;
    index = Math.max(0, Math.min(i, all.length - 1));
    all.forEach((card, n) => card.classList.toggle("focused", n === index));
    all[index].scrollIntoView({ block: "center", behavior: "smooth" });
  }

  document.addEventListener("keydown", (event) => {
    const target = event.target;
    if (target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement) {
      if (event.key === "Escape") target.blur();
      return;
    }
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    const card = cards()[index];
    if (event.key === "j") focus(index + 1);
    else if (event.key === "k") focus(index - 1);
    else if (event.key === "t" && card) {
      event.preventDefault();
      card.querySelector("input[name=tag]")?.focus();
    } else if (KEYS[event.key] && card) {
      advanceAfterSwap = true;
      card.querySelector(`button[data-verdict="${KEYS[event.key]}"]`)?.click();
    }
  });

  // Clicking a card focuses it, so mouse and keyboard agree on the current card.
  document.addEventListener("click", (event) => {
    const card = event.target instanceof Element ? event.target.closest(".curate-card") : null;
    const n = cards().indexOf(card);
    if (n >= 0) focus(n);
  });

  // After a keyboard Verdict, move on to the next card; otherwise keep focus where it is.
  document.body.addEventListener("htmx:afterSwap", () => {
    focus(advanceAfterSwap ? index + 1 : index);
    advanceAfterSwap = false;
  });

  document.addEventListener("DOMContentLoaded", () => focus(0));
})();
