const EVE_ID = (location.pathname.match(/^\/dashboards\/([^/]+)/) || [])[1] || "default";

function navHref(path) {
  return `/dashboards/${EVE_ID}${path}`;
}

function markNav() {
  const path = location.pathname;
  document.querySelectorAll(".side-nav a[data-nav]").forEach((link) => {
    const target = link.getAttribute("data-nav");
    const href = target === "/" ? navHref("") : navHref(target);
    link.href = href;
    const active =
      target === "/"
        ? path === "/" || path === "/index.html" || path === `/dashboards/${EVE_ID}`
        : path === href || path === `/dashboards/${EVE_ID}/instructions` && target === "/logs/instructions";
    link.classList.toggle("active", Boolean(active));
  });
}

markNav();
