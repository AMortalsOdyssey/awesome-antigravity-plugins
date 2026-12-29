document.documentElement.classList.add("ready");
const product = find(".product .card");
if (product) {
  trackPlugin("view_plugin", product);
  product.querySelector(".save").setAttribute("aria-pressed", saved.has(product.dataset.key));
  const copy = product.querySelector(".copy");
  if (copy) copy.append(copy.title);
  showPreview(product, find("#preview"), new AbortController().signal);
}
document.addEventListener("keydown", event => {
  if (event.key === "Escape") collapseMenus();
});
