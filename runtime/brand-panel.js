// The brand panel in the preview: where the brand is in the video, and its name, logo, message and links.
// The server does the work (yolin/choose.py). Brands are only kept on this computer.

import { ask, element } from "./parts.js";
import { button, field } from "./save-panel.js";
import { hidden } from "./voice-panel.js";

const PLACES = [["", "Off"], ["top-left", "Top left"], ["top-right", "Top right"]];

// page.changed(answer, text) is called with the brands as they are now, and what to say meanwhile.
export function createBrandPanel(root, opener, page) {
  let known = { brands: [], usual: null, chosen: "", closing: false, corner: null };
  let editing = null; // the id of the brand in the form, or null for a new one
  let logo = "keep"; // or "new" or "none"
  let picked; // the address of a new logo's picture

  const problem = hidden(element("p", "problem"));
  problem.setAttribute("role", "alert");
  const tell = (error = "") => {
    problem.textContent = error instanceof TypeError ? "The preview server has stopped." : error.message ?? error;
    problem.hidden = !problem.textContent;
  };

  // Where it is in this video
  const closing = element("input");
  closing.type = "checkbox";
  const closingLabel = element("label", "check");
  closingLabel.append(closing, "End with a closing scene: your logo, name, message and links");
  const corner = element("select");
  corner.append(...PLACES.map(([value, text]) => new Option(text, value)));
  const noLogo = element("p", "note", "Add a logo below to show it in the corner.");
  const inVideo = element("div", "steps");
  inVideo.append(element("h3", "", "In this video"), closingLabel, field("Logo in the corner, all through the video", corner), noLogo);
  const show = async (change, text) => {
    tell();
    try {
      page.changed(await ask("/brand/show", change), text);
    } catch (error) {
      tell(error);
      drawPlaces();
    }
  };
  closing.onchange = () => show({ closing: closing.checked }, closing.checked ? "Adding the closing scene…" : "Taking out the closing scene…");
  corner.onchange = () => show({ corner: corner.value }, "Changing the logo in the corner…");

  // Its details
  const heading = element("h3");
  const text = (limit, hint = "") => Object.assign(element("input"), { type: "text", maxLength: limit, placeholder: hint });
  const name = text(60, "Your name, or your project's");
  const message = text(120, "Thanks for watching");
  const links = text(300, "example.com, @you");
  const picture = element("img", "logo");
  picture.alt = "Your logo";
  const picker = element("input");
  Object.assign(picker, { type: "file", accept: ".png,.jpg,.jpeg,.webp", hidden: true });
  picker.setAttribute("aria-label", "Logo");
  const choose = button("Choose a logo", () => picker.click());
  const drop = button("Remove the logo", () => {
    logo = "none";
    drawLogo("");
  });
  const ring = element("input");
  ring.type = "checkbox";
  const ringLabel = element("label", "check");
  ringLabel.append(ring, "A thin ring around it, for a round logo");
  const logoRow = element("div", "ways");
  logoRow.append(picture, choose, drop, picker);
  const save = button("", keep, "main");
  const another = button("Create another brand", () => edit(null));
  const back = button("Cancel", () => edit(known.chosen || known.usual));
  const last = element("div", "ways");
  last.append(save, back, another);
  const kept = element("p", "note");
  const details = element("div", "steps");
  details.append(heading, field("Name", name), logoRow, ringLabel, field("Message (optional)", message),
    field("Up to 3 links, with commas between them (optional)", links), last, kept);
  root.append(element("h2", "", "Your brand"), inVideo, details, problem);
  name.oninput = () => (save.disabled = !name.value.trim());

  function drawLogo(src) {
    picture.hidden = drop.hidden = ringLabel.hidden = !src;
    if (src) picture.src = src;
    choose.textContent = src ? "Choose another logo" : "Choose a logo";
  }

  picker.onchange = async () => {
    const [file] = picker.files;
    picker.value = "";
    if (!file) return;
    tell();
    choose.disabled = save.disabled = true;
    try {
      await ask(`/brand/logo?name=${encodeURIComponent(file.name)}`, file);
      URL.revokeObjectURL(picked);
      picked = URL.createObjectURL(file);
      logo = "new";
      drawLogo(picked);
    } catch (error) {
      tell(error);
    }
    choose.disabled = false;
    name.oninput();
  };

  function edit(which) {
    const brand = known.brands.find(({ id }) => id === which);
    editing = brand?.id ?? null;
    logo = brand ? "keep" : "none";
    tell();
    heading.textContent = brand ? `Details of ${brand.name}` : known.brands.length ? "A new brand" : "Create your brand";
    name.value = brand?.name ?? "";
    message.value = brand?.message ?? "";
    links.value = brand?.links.join(", ") ?? "";
    ring.checked = brand?.ring ?? false;
    drawLogo(brand?.logo);
    save.textContent = brand ? "Save changes" : "Create and use in this video";
    another.hidden = !brand;
    back.hidden = Boolean(brand) || !known.brands.length;
    inVideo.hidden = !brand;
    kept.textContent = (brand ? "Your other videos with this brand change too, the next time they're built. " : "") + "It's only kept on this computer, not in the plugin.";
    name.oninput();
  }

  async function keep() {
    tell();
    save.disabled = true;
    const isNew = !editing;
    try {
      const answer = await ask("/brand/save", {
        brand: editing, name: name.value, message: message.value, ring: ring.checked, logo,
        links: links.value.split(",").map((link) => link.trim()).filter(Boolean),
      });
      const now = isNew ? answer.chosen : editing;
      page.changed(answer, isNew ? "Adding your brand to the video…" : "Saving the brand…");
      edit(now);
    } catch (error) {
      tell(error);
    }
    name.oninput();
  }

  function drawPlaces() {
    const brand = known.brands.find(({ id }) => id === known.usual);
    closing.checked = known.closing;
    corner.value = known.corner ?? "";
    corner.disabled = !brand?.logo && !known.corner;
    noLogo.hidden = Boolean(brand?.logo);
  }

  function open(which) {
    root.hidden = false;
    opener.setAttribute("aria-expanded", "true");
    edit(which);
    drawPlaces();
    root.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  opener.addEventListener("click", () => {
    if (root.hidden) return open(known.chosen || known.usual);
    root.hidden = true;
    opener.setAttribute("aria-expanded", "false");
  });

  return {
    // Doesn't touch the details, since the user may be writing them.
    update(answer) {
      const moved = answer.usual !== known.usual;
      known = answer;
      opener.textContent = known.brands.length ? "Brand options" : "Create a brand";
      if (root.hidden) return;
      drawPlaces();
      if (moved && editing) edit(known.usual);
    },
    create() {
      if (root.hidden) opener.click();
      edit(null);
      name.focus();
    },
  };
}
