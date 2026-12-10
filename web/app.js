const windowElement = document.querySelector(".window");
const sidebarToggle = document.querySelector("#sidebar-toggle");
const mobileSidebarToggle = document.querySelector("#mobile-sidebar-toggle");
const mobileQuery = window.matchMedia("(max-width: 640px)");

function updateSidebar() {
  const isMobile = mobileQuery.matches;
  const isOpen = isMobile
    ? windowElement.classList.contains("is-mobile-open")
    : !windowElement.classList.contains("is-collapsed");
  const label = isMobile
    ? "Đóng thanh bên"
    : isOpen
      ? "Thu gọn thanh bên"
      : "Mở rộng thanh bên";
  sidebarToggle.setAttribute("aria-expanded", String(isOpen));
  sidebarToggle.setAttribute("aria-label", label);
  sidebarToggle.setAttribute("title", label);
  mobileSidebarToggle.setAttribute("aria-expanded", String(isOpen));
}

sidebarToggle.addEventListener("click", () => {
  if (mobileQuery.matches) {
    windowElement.classList.remove("is-mobile-open");
  } else {
    windowElement.classList.toggle("is-collapsed");
  }
  updateSidebar();
});

mobileSidebarToggle.addEventListener("click", () => {
  windowElement.classList.add("is-mobile-open");
  updateSidebar();
  sidebarToggle.focus();
});

sidebarToggle.addEventListener("click", () => {
  if (mobileQuery.matches) {
    mobileSidebarToggle.focus();
  }
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && windowElement.classList.contains("is-mobile-open")) {
    windowElement.classList.remove("is-mobile-open");
    updateSidebar();
    mobileSidebarToggle.focus();
  }
});

mobileQuery.addEventListener("change", () => {
  windowElement.classList.remove("is-mobile-open");
  windowElement.classList.remove("is-collapsed");
  updateSidebar();
});

updateSidebar();
