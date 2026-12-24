/* The parts of Nexo, as every rail shows them: the same icons, in the same order, in Nexo City and in the pages. This is
   the only list: the pages receive it from the plugin that hosts them, and Nexo City asks for it. No Obsidian API here. */

/* id, the string of its name, the folder of .nexo/config.toml that says it is set up, its icon (20 × 20, one stroke) */
const PARTS = [
  ["city", "appCity", null, "M4 17V8.5h5V17M9 17V3.5h7V17M2.5 17h15M11.5 7h2M11.5 10h2M11.5 13h2"],
  ["degree", "appDegree", "degree", "M2.5 8L10 4.5 17.5 8 10 11.5zM5.5 9.6v4c2.6 2 6.4 2 9 0v-4M17.5 8v4.5"],
  ["calendar", "appCalendar", "calendar", "M4 5h12v11H4zM4 8.5h12M7 3v3M13 3v3"],
  ["work", "appWork", "work", "M3.5 4h3.6v12H3.5zM8.2 4h3.6v8H8.2zM12.9 4h3.6v5.5h-3.6z"],
  ["timer", "appTimer", "calendar", "M10 5.5a6 6 0 1 0 0 12a6 6 0 1 0 0-12M10 8.5v3l2 1.5M8 2.5h4"],
];

/* The parts to offer: the ones that are set up in this vault, and the one that is open. A configuration that cannot be read
   hides nothing: the page of a part that is missing says how to have it. */
export function partsOf(config, { city = false, open = null, name = (key) => key } = {}) {
  const has = (key) => typeof config !== "string" || new RegExp("^\\s*" + key + "\\s*=", "m").test(config);
  return PARTS.filter(([id, , key]) => id === open || (id === "city" ? city : has(key)))
    .map(([id, label, , icon]) => ({ id, label: name(label), icon, open: id === open }));
}
