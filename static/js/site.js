document.addEventListener("DOMContentLoaded", () => {
  const content = document.getElementById("main-content");
  if (content && !document.querySelector("main, [role='main']")) {
    content.setAttribute("role", "main");
  }

  const toggle = document.querySelector("[data-menu-toggle]");
  const menu = document.getElementById("primary-navigation");
  if (!toggle || !menu) return;

  const closeMenu = () => {
    toggle.setAttribute("aria-expanded", "false");
    menu.classList.add("hidden");
  };

  toggle.addEventListener("click", () => {
    const expanded = toggle.getAttribute("aria-expanded") === "true";
    toggle.setAttribute("aria-expanded", String(!expanded));
    menu.classList.toggle("hidden", expanded);
    if (expanded) toggle.focus();
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && toggle.getAttribute("aria-expanded") === "true") {
      closeMenu();
      toggle.focus();
    }
  });

  document.addEventListener("click", (event) => {
    if (!menu.contains(event.target) && !toggle.contains(event.target)) closeMenu();
  });
});
