// our own dropdown for the drug fields. the native datalist gave tiny rows, no ATC code and nothing we could
// style, and on a phone it sat under the keyboard.
//
// rows are at least as tall as --touch, the list keeps itself inside the part of the screen the keyboard leaves
// over (visualViewport), and it flips above the field when there is more room up there.

import { matchList } from "./resolve.js";

const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const MIN_ROOM = 120; // below this the list would be two rows, better to flip it above the field

/** Grow a field to its own text.
 *
 *  The two drug fields are textareas, because FDA's table holds combination entries and the
 *  longest of them is four times the width of the box at no zoom at all. A textarea wraps where
 *  an input can only scroll, but it does not grow by itself, so anything that sets the value has
 *  to say so: picker.js on every keystroke and every pick, lab.js after it fills a pair in from
 *  the address or swaps the two over. `field-sizing: content` would do this in CSS and is not in
 *  Safari, which is the browser this is read in. */
export function fitField(field) {
  field.style.height = "auto";
  field.style.height = `${field.scrollHeight}px`;
}

export function createPicker(input, { drugs, label = () => "", onPick = () => {}, onType = () => {} }) {
  const list = document.createElement("ul");
  list.className = "picker-list";
  list.id = `${input.id}-list`;
  list.setAttribute("role", "listbox");
  list.hidden = true;
  input.after(list);
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-expanded", "false");
  input.setAttribute("aria-controls", list.id);
  input.setAttribute("aria-autocomplete", "list");

  let items = [];
  let at = -1;
  let open = false;

  // how much of the screen is left under and over the field. visualViewport is the part the keyboard leaves
  function room() {
    const view = window.visualViewport;
    const edge = view ? view.height + view.offsetTop : innerHeight;
    const box = input.getBoundingClientRect();
    return { below: edge - box.bottom, above: box.top };
  }

  function place() {
    let { below, above } = room();
    // too little room under the field, usually because the keyboard is up: bring the field up first.
    // the answer above the fields also changes height as you type, which pushes the field down again
    if (below < MIN_ROOM) {
      input.scrollIntoView({ block: "center" });
      ({ below, above } = room());
    }
    const flip = below < MIN_ROOM && above > below;
    // hang off the input itself, never off the label or the message, so it never covers the Swap button
    const field = list.offsetParent ?? input.parentElement;
    if (flip) {
      list.style.top = "auto";
      list.style.bottom = `${field.clientHeight - input.offsetTop + 4}px`;
    } else {
      list.style.bottom = "auto";
      list.style.top = `${input.offsetTop + input.offsetHeight + 4}px`;
    }
    list.style.maxHeight = `${Math.max(MIN_ROOM, (flip ? above : below) - 16)}px`;
  }

  function highlight(next) {
    at = next;
    [...list.children].forEach((li, i) => {
      li.classList.toggle("on", i === at);
      li.setAttribute("aria-selected", String(i === at));
    });
    input.setAttribute("aria-activedescendant", at < 0 ? "" : list.children[at].id);
    if (at >= 0) list.children[at].scrollIntoView({ block: "nearest" });
  }

  function close() {
    open = false;
    list.hidden = true;
    input.setAttribute("aria-expanded", "false");
    input.setAttribute("aria-activedescendant", "");
    at = -1;
  }

  function pick(name) {
    input.value = name;
    fitField(input);
    close();
    onPick(name);
  }

  function show() {
    items = matchList(input.value, drugs);
    if (!items.length) return close();
    list.replaceChildren(...items.map((name, i) => {
      const li = document.createElement("li");
      li.id = `${list.id}-${i}`;
      li.setAttribute("role", "option");
      li.setAttribute("aria-selected", "false");
      const main = document.createElement("span");
      main.className = "picker-name";
      main.textContent = cap(name);
      li.append(main);
      const extra = label(name);
      if (extra) {
        const tag = document.createElement("span");
        tag.className = "picker-tag";
        tag.textContent = extra;
        li.append(tag);
      }
      // pointerdown, because a click would come after the field already lost focus
      li.addEventListener("pointerdown", (e) => { e.preventDefault(); pick(name); });
      return li;
    }));
    open = true;
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
    highlight(-1);
    place();
  }

  input.addEventListener("input", () => {
    // a paste can carry a newline, and this field is one line that wraps rather than many lines
    if (input.value.includes("\n")) input.value = input.value.replace(/\s*\n\s*/g, " ");
    fitField(input);
    show();
    onType();
    // the answer above the fields changes height as you type, so the list has to look again
    if (open) requestAnimationFrame(place);
  });
  input.addEventListener("focus", () => {
    show();
    // the keyboard slides up after the focus event, so look again once it is there
    setTimeout(() => { if (open) place(); }, 350);
  });
  input.addEventListener("blur", () => setTimeout(close, 120)); // a tap on a row needs to land first
  input.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && open) { e.stopPropagation(); return close(); }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!open) return show();
      const step = e.key === "ArrowDown" ? 1 : -1;
      highlight((at + step + items.length + (at < 0 && step < 0 ? 1 : 0)) % items.length);
      return;
    }
    if (e.key === "Enter") {
      // always, not only when a row is highlighted: this is a textarea, so the default is a
      // newline, and a newline in a drug name is never what anybody meant
      e.preventDefault();
      if (open && at >= 0) pick(items[at]);
      else close();
    }
  });
  window.visualViewport?.addEventListener("resize", () => { if (open) place(); });

  return { close, refresh: () => { if (open) show(); } };
}
